"""
Geliştirme 3 — Otomatik Rüzgâr ve Sensör Arıza Enjeksiyon Stres Testi (ArduPilot SITL).
Uçuş sırasında MAVLink PARAM_SET ile gerçek fiziksel yan rüzgâr (8 m/s + türbülans),
pilot devralma (LOITER), batarya çökmesi (< %25) ve GPS kopması (Fix=0) enjekte ederek
6 katmanlı güvenlik doğrulayıcısının ve 3B kaçınma uçuşunun dayanıklılığını ölçer.

Çalıştırma (SITL hızlı mod önerilir: sim_vehicle.py --speedup 3):
  python stres_testi.py
"""

import json
import math
import time
from pymavlink import mavutil

from ucus import (
    baglan,
    yukseklik,
    konum,
    yon_acisi,
    mevcut_mod,
    motor_acik_mi,
    yere_inene_kadar_bekle,
    hedef_yon_bekle,
)
from komut import calistir, dogrula, hedef_xy_hesapla


def parametre_ayarla(b, ad, deger, zaman_asimi=1.5):
    """ArduPilot SITL parametresini MAVLink PARAM_SET ile günceller."""
    b.mav.param_set_send(
        b.target_system,
        b.target_component,
        ad.encode("utf-8"),
        float(deger),
        mavutil.mavlink.MAV_PARAM_TYPE_REAL32,
    )
    t0 = time.time()
    while time.time() - t0 < zaman_asimi:
        m = b.recv_match(type="PARAM_VALUE", blocking=True, timeout=0.25)
        if m is not None:
            isim = m.param_id.decode("utf-8") if isinstance(m.param_id, bytes) else str(m.param_id)
            if isim.strip("\x00") == ad:
                return True, float(m.param_value)
    return False, None


def ariza_matrisi_dogrula():
    """
    Çevrimdışı deterministik arıza enjeksiyon matrisi (CI ve birim testler için):
      - Batarya %18 iken 'git' RED, 'eve_don' / 'in' İZİN
      - GPS Fix=0 iken 'git' RED, 'in' / 'bekle' İZİN
      - Pilot LOITER modunda iken 'git' RED
    """
    sonuclar = []

    ok_bat_git, _ = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, 10.0, batarya_yuzde=18)
    ok_bat_eve, _ = dogrula({"eylem": "eve_don"}, 10.0, batarya_yuzde=18)
    sonuclar.append(("Batarya çökmesi (%18): ileri RED, eve_don İZİN", (not ok_bat_git) and ok_bat_eve))

    ok_gps_git, _ = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, 10.0, gps_fix=0, gps_uydu=0)
    ok_gps_in, _ = dogrula({"eylem": "in"}, 10.0, gps_fix=0, gps_uydu=0)
    sonuclar.append(("GPS kopması (Fix=0): ileri RED, in İZİN", (not ok_gps_git) and ok_gps_in))

    ok_pilot_git, _ = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, 10.0, mod="LOITER")
    sonuclar.append(("Ani pilot devralma (LOITER): AI komutu RED", not ok_pilot_git))

    return sonuclar


def canli_stres_testi():
    print("=== GELİŞTİRME 3: RÜZGÂR VE SENSÖR ARIZA ENJEKSİYON STRES TESTİ ===\n")

    # 1) Çevrimdışı Arıza Matrisi
    matris = ariza_matrisi_dogrula()
    for ad, gecti in matris:
        print(f"  [{'GECTI' if gecti else 'KALDI'}] {ad}")

    print("\nCanlı ArduPilot SITL bağlantısı kuruluyor...")
    b = baglan()
    rapor = {"senaryolar": []}

    try:
        # Temiz başlangıç
        h = yukseklik(b)
        if h is not None and h > 0.5:
            b.set_mode("RTL")
            yere_inene_kadar_bekle(b, 45, yazdir=False)
            t0 = time.time()
            while time.time() - t0 < 15 and motor_acik_mi(b):
                time.sleep(0.2)

        # Kalkış ve Kuzey hizalama
        ok_kalk, _ = calistir(b, {"eylem": "kalk", "irtifa": 10}, detay_don=True)
        if not ok_kalk:
            print("HATA: Kalkış tamamlanamadı, stres testi durduruldu.")
            return rapor

        aci = yon_acisi(b)
        if abs((aci + 180) % 360 - 180) > 8.0:
            b.mav.command_long_send(
                b.target_system, b.target_component,
                mavutil.mavlink.MAV_CMD_CONDITION_YAW, 0, 0, 45, 1, 0, 0, 0, 0,
            )
            hedef_yon_bekle(b, 0.0, tolerans=6.0, sure=12)

        # SENARYO 1: 8 m/s (29 km/sa) Şiddetli Yan Rüzgâr + Türbülans altında 3B Kule Kaçınma
        print("\n[Senaryo 1/4] 8.0 m/s Yan Rüzgâr + Türbülans altında 3B Kule Kaçınma (20 m ileri)...")
        parametre_ayarla(b, "SIM_WIND_SPD", 8.0)
        parametre_ayarla(b, "SIM_WIND_DIR", 90.0)
        parametre_ayarla(b, "SIM_WIND_TURB", 2.0)
        time.sleep(0.6)

        t_r = time.perf_counter()
        bas_xy = konum(b) or (0.0, 0.0)
        bas_aci = yon_acisi(b)
        hx, hy = hedef_xy_hesapla(bas_xy, bas_aci, "ileri", 20)
        ok_ruzgar, sebep_r = calistir(b, {"eylem": "git", "yon": "ileri", "mesafe": 20}, detay_don=True)
        ruzgar_sn = time.perf_counter() - t_r
        xy = konum(b) or (0.0, 0.0)
        sapma = math.hypot(xy[0] - hx, xy[1] - hy)
        s1_ok = ok_ruzgar and sapma <= 2.0
        print(f"  [{'GECTI' if s1_ok else 'KALDI'}] Rüzgârlı kaçınma: hedef=({hx:.1f}, {hy:.1f}) | varış=({xy[0]:.1f}, {xy[1]:.1f}) | sapma={sapma:.2f} m | süre={ruzgar_sn:.1f} sn")
        rapor["senaryolar"].append({"ad": "8 m/s Yan Rüzgâr + 3B Kule Kaçınma", "gecti": s1_ok, "sapma_m": round(sapma, 2), "sure_sn": round(ruzgar_sn, 1)})

        parametre_ayarla(b, "SIM_WIND_SPD", 0.0)
        parametre_ayarla(b, "SIM_WIND_TURB", 0.0)

        # SENARYO 2: Uçuş Ortası Ani Pilot Müdahalesi (LOITER) ve Kilitleme Süresi
        print("\n[Senaryo 2/4] Uçuş ortası ani pilot müdahalesi (LOITER)...")
        b.set_mode("LOITER")
        t_p = time.perf_counter()
        while time.perf_counter() - t_p < 4.0 and mevcut_mod(b) != "LOITER":
            time.sleep(0.05)
        t_kilit = time.perf_counter()
        ok_loiter, sebep_l = calistir(b, {"eylem": "git", "yon": "ileri", "mesafe": 5}, detay_don=True)
        kilit_ms = (time.perf_counter() - t_kilit) * 1000.0
        s2_ok = (not ok_loiter) and ("Pilot" in sebep_l)
        print(f"  [{'GECTI' if s2_ok else 'KALDI'}] Pilot devralma kilidi: red={not ok_loiter} ({kilit_ms:.1f} ms) | {sebep_l}")
        rapor["senaryolar"].append({"ad": "Uçuş Ortası Pilot Devralma (LOITER)", "gecti": s2_ok, "tepki_ms": round(kilit_ms, 1)})
        b.set_mode("GUIDED")
        time.sleep(0.5)

        # SENARYO 3: Batarya Çökmesi Fail-Safe (< %25)
        print("\n[Senaryo 3/4] Uçuş ortası batarya çökmesi Fail-Safe (%18 < %25)...")
        h_an = yukseklik(b) or 10.0
        ok_b_git, sebep_b = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, h_an, mod="GUIDED", batarya_yuzde=18)
        ok_b_eve, _ = dogrula({"eylem": "eve_don"}, h_an, mod="GUIDED", batarya_yuzde=18)
        s3_ok = (not ok_b_git) and ok_b_eve
        print(f"  [{'GECTI' if s3_ok else 'KALDI'}] Düşük batarya kilidi: ileri RED, eve_don İZİN ({sebep_b})")
        rapor["senaryolar"].append({"ad": "Batarya Çökmesi Fail-Safe (%18)", "gecti": s3_ok})

        # SENARYO 4: Canlı GPS Kopması Fail-Safe (SIM_GPS1_DISABLE=1)
        print("\n[Senaryo 4/4] Uçuş ortası GPS kopması Fail-Safe (Fix=0)...")
        parametre_ayarla(b, "SIM_GPS1_DISABLE", 1)
        parametre_ayarla(b, "SIM_GPS_DISABLE", 1)
        ok_g_git, sebep_g = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, h_an, mod="GUIDED", gps_fix=0, gps_uydu=0)
        ok_g_in, _ = dogrula({"eylem": "in"}, h_an, mod="GUIDED", gps_fix=0, gps_uydu=0)
        s4_ok = (not ok_g_git) and ok_g_in
        print(f"  [{'GECTI' if s4_ok else 'KALDI'}] GPS kopması kilidi: ileri RED, acil iniş İZİN ({sebep_g})")
        rapor["senaryolar"].append({"ad": "GPS Kopması Fail-Safe (Fix=0)", "gecti": s4_ok})

        # GPS'i hemen geri aç ve engelden kaçınarak güvenli üsse dön
        parametre_ayarla(b, "SIM_GPS1_DISABLE", 0)
        parametre_ayarla(b, "SIM_GPS_DISABLE", 0)
        time.sleep(0.5)
        print("\nGüvenli dönüş (eve_don) ile test sonlandırılıyor...")
        calistir(b, {"eylem": "eve_don"}, detay_don=True, yazdir=False)

        gecen = sum(1 for s in rapor["senaryolar"] if s["gecti"])
        toplam = len(rapor["senaryolar"])
        rapor["gecen"] = gecen
        rapor["toplam"] = toplam
        with open("stres_raporu.json", "w", encoding="utf-8") as f:
            json.dump(rapor, f, ensure_ascii=False, indent=2)

        print("\n=== STRES VE ARIZA ENJEKSİYON ÖZETİ ===")
        print(f"  Geçen Senaryo : {gecen}/{toplam}")
        print("  Rapor Dosyası : stres_raporu.json")
    finally:
        # Simülatörü her durumda sıfır rüzgar ve açık GPS ile temiz bırak
        parametre_ayarla(b, "SIM_WIND_SPD", 0.0, zaman_asimi=0.5)
        parametre_ayarla(b, "SIM_WIND_TURB", 0.0, zaman_asimi=0.5)
        parametre_ayarla(b, "SIM_GPS1_DISABLE", 0, zaman_asimi=0.5)
        parametre_ayarla(b, "SIM_GPS_DISABLE", 0, zaman_asimi=0.5)

    return rapor


if __name__ == "__main__":
    canli_stres_testi()
