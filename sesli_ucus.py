import argparse
import csv
import datetime
import os
import re
import time
from ucus import baglan, yukseklik, mevcut_mod, konum, yon_acisi, batarya, gps_durumu, motor_acik_mi, ayar_yukle, git
from komut import calistir
from onnx_motor import tahmin_guvenli, ses_tahmin_c, ayristir, duzelt
from planlayici import zincir_coz, on_ucus_dogrula, zincir_plan_yazdir
from ses_test import akilli_kaydet, yaziya_cevir
from sesli_yanit import konus, plani_okunusa_cevir, tts_hazir_mi, tts_motoru

SAYI_IPUCU = "bir, iki, üç, dört, beş, altı, yedi, sekiz, dokuz, on, on beş, yirmi, 5, 10, 15, 20 metre."
ONAY_IPUCU = "onayla, onaylıyorum, evet, tamam, iptal, hayır."
ONAY_KELIMELERI = ("onayla", "onaylıyorum", "onayliyorum", "onay", "evet", "tamam")
IPTAL_KELIMELERI = ("iptal", "hayır", "hayir", "vazgeç", "vazgec", "dur", "yok")
KOMUT_DISI_TEK = {"onayla", "onaylıyorum", "onay", "evet", "hayır", "hayir", "iptal", "tamam"}
ACIL_KOMUTLAR = {"in", "bekle", "eve_don"}

GUVEN_ESIGI = 0.85
ONAY_ESIGI = 0.60
ONAY_DESTEK_ESIGI = 0.35
ACIL_ESIGI = 0.88
LOG_DOSYASI = "ucus_kaydi.csv"

TR_SAYI = {
    "bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5,
    "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9,
    "on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50,
    "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90, "yüz": 100,
}


def kara_kutu_yaz(yol, metin, cikti, guven, gecikme_ms, onay_durumu, guvenlik_sonucu, uygulandi, dosya=LOG_DOSYASI):
    """Her uçuş komutunu kara kutu günlüğüne (ucus_kaydi.csv) kaydeder."""
    yeni = not os.path.exists(dosya)
    with open(dosya, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if yeni:
            w.writerow(["zaman", "yol", "duyulan_metin", "model_cikti", "guven", "gecikme_ms", "onay", "guvenlik", "uygulandi"])
        w.writerow([
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            yol, metin, cikti, f"{guven:.3f}", f"{gecikme_ms:.1f}",
            onay_durumu, guvenlik_sonucu, uygulandi,
        ])


def metinden_sayi(metin):
    m = duzelt(metin)
    rakam = re.search(r"\d+", m)
    if rakam:
        return int(rakam.group())
    toplam, bulundu = 0, False
    for k in m.split():
        if k in TR_SAYI:
            toplam += TR_SAYI[k]
            bulundu = True
    return toplam if bulundu else None


def sesli_sayi_sor(dosya="sayi.wav", tts=True):
    konus("Kaç metre?", aktif=tts)
    print("  >>> Kaç metre? Şimdi söyle (örn. 'on' veya 'beş metre')")
    if not akilli_kaydet(dosya, maks_sure=3.5, bekleme_suresi=6.0, sessizlik_sn=0.65):
        return None
    yanit = yaziya_cevir(dosya, ipucu=SAYI_IPUCU)
    print("  Duyulan sayı  :", yanit)
    return metinden_sayi(yanit)


def sesli_onay(dosya="onay.wav", ozet="", tts=True):
    anons = f"{ozet}. Onaylıyor musunuz?" if ozet else "Onaylıyor musunuz?"
    konus(anons, aktif=tts)
    print("  >>> Şimdi söyle: 'onayla' / 'onaylıyorum' / 'evet' / 'iptal'")
    if not akilli_kaydet(dosya, maks_sure=2.8, bekleme_suresi=6.0, sessizlik_sn=0.55):
        return False, "ZAMAN_ASIMI"
    sinif, guven, sure_ms = ses_tahmin_c(dosya)
    print(f"  Model C onay  : {sinif} (güven: %{guven * 100:.1f}, {sure_ms:.0f} ms)")
    if sinif == "onay" and guven >= ONAY_ESIGI:
        return True, f"onay(%{guven*100:.0f})"
    # Model C orta guvenle 'onay' derse (orn. 'onayliyorum') whisper.cpp ile hizli cift kontrol
    if sinif == "onay" and guven >= ONAY_DESTEK_ESIGI:
        yazi = duzelt(yaziya_cevir(dosya, ipucu=ONAY_IPUCU))
        print(f"  Onay doğrulama: '{yazi}'")
        iptal_var = any(k in yazi for k in IPTAL_KELIMELERI)
        onay_var = any(k in yazi for k in ONAY_KELIMELERI)
        if onay_var and not iptal_var:
            return True, f"onay+whisper(%{guven*100:.0f})"
    return False, f"{sinif}(%{guven*100:.0f})"


if __name__ == "__main__":
    ayar = ayar_yukle()
    p = argparse.ArgumentParser(description="Türkçe Sesli Komutla İHA Kontrolü (Sim-to-Real + TTS)")
    p.add_argument("--baglanti", default=ayar.get("baglanti", "tcp:127.0.0.1:5762"),
                   help="MAVLink adresi (örn: tcp:127.0.0.1:5762, /dev/ttyACM0, udpin:0.0.0.0:14550)")
    p.add_argument("--baud", type=int, default=ayar.get("baud", 57600), help="Seri port baud hızı")
    p.add_argument("--gercek-iha", action="store_true", default=ayar.get("gercek_iha", False),
                   help="Gerçek İHA güvenlik profili: sesle motor arm KESİNLİKLE kilitlenir")
    p.add_argument("--sessiz", action="store_true", help="Çevrimdışı Türkçe sesli geri bildirimi (TTS) kapatır")
    args = p.parse_args()
    tts_aktif = (not args.sessiz) and ayar.get("sesli_geribildirim", True) and tts_hazir_mi()

    b = baglan(adres=args.baglanti, baud=args.baud)
    bat = batarya(b)
    gps = gps_durumu(b)
    mod = mevcut_mod(b) or "?"
    profil_yazi = "GERÇEK İHA (Sesli Arm Kilitli)" if args.gercek_iha else "SİMÜLASYON (SITL)"
    bat_yazi = f"%{bat['yuzde']} ({bat['volt']}V)" if bat and bat["yuzde"] is not None else "Bilinmiyor"
    gps_yazi = f"Fix={gps['fix']}, {gps['uydu']} uydu" if gps else "Bilinmiyor"

    print("\n=== SAF ONNX 8-BİT HİBRİT İHA KONTROLÜ (v3.0 Sim-to-Real + Konuşan Kokpit) ===")
    print(f"  Profil    : {profil_yazi}")
    print(f"  Bağlantı  : {args.baglanti}")
    print(f"  Telemetri : Mod={mod} | Batarya={bat_yazi} | GPS={gps_yazi}")
    print(f"  Sesli TTS : {tts_motoru() if tts_aktif else 'KAPALI'}")
    konus("İha sesli kontrol sistemi hazır.", aktif=tts_aktif)

    while True:
        secim = input("\nKomut için Enter'a bas (çıkmak için 'q'): ")
        if secim.strip().lower() == "q":
            break

        print("  Konuşabilirsin (tekli veya 've / sonra' ile çoklu komut)...")
        if not akilli_kaydet("komut.wav", maks_sure=6.5, bekleme_suresi=8.0, sessizlik_sn=0.75):
            print("  Ses algılanamadı.")
            continue

        t_bas = time.perf_counter()

        # 1) ÖNCE MODEL C (ONNX 8-bit) ACİL HIZLI YOL: 'in', 'bekle', 'eve_don'
        c_sinif, c_guven, c_ms = ses_tahmin_c("komut.wav")
        if c_sinif in ACIL_KOMUTLAR and c_guven >= ACIL_ESIGI:
            print(f"  [HIZLI YOL - Model C ONNX] {c_sinif} (güven: %{c_guven * 100:.1f}, {c_ms:.0f} ms)")
            gecikme_ms = (time.perf_counter() - t_bas) * 1000
            adimlar = [{"no": 1, "metin": "-", "ham": c_sinif, "guven": c_guven, "ms": c_ms, "komut": {"eylem": c_sinif}, "eksik": None}]
            yol, metin = "FAST_PATH_C", "-"
        else:
            # 2) NORMAL & ZİNCİRLEME YOL (whisper.cpp 8-bit + Model B1 ONNX 8-bit)
            metin = yaziya_cevir("komut.wav")
            print("  Duyduğum yazı :", metin)
            if not metin:
                print("  Geçerli konuşma algılanamadı.")
                continue

            if duzelt(metin) in KOMUT_DISI_TEK:
                print("  Önce bir uçuş komutu söyle (onay kelimesi tek başına komut değildir).")
                continue

            adimlar, hata = zincir_coz(metin, guven_esigi=GUVEN_ESIGI)
            gecikme_ms = (time.perf_counter() - t_bas) * 1000
            yol = "ZINCIR_ONNX" if len(adimlar) > 1 else "A+B_ONNX"

            if hata:
                print("  Reddedildi    :", hata)
                konus("Komut anlaşılamadı veya kapsam dışı.", aktif=tts_aktif)
                son = adimlar[-1] if adimlar else {"ham": "-", "guven": 0.0}
                kara_kutu_yaz(yol, metin, son["ham"], son["guven"], gecikme_ms, "-", hata, False)
                continue

            if len(adimlar) == 1 and adimlar[0]["eksik"]:
                sayi = sesli_sayi_sor(tts=tts_aktif)
                if sayi is None:
                    print("  Sayı anlaşılamadı, komut iptal.")
                    konus("Sayı anlaşılamadı, iptal edildi.", aktif=tts_aktif)
                    a0 = adimlar[0]
                    kara_kutu_yaz(yol, metin, a0["ham"], a0["guven"], gecikme_ms, "-", "SAYI_EKSIK", False)
                    continue
                adimlar[0]["komut"][adimlar[0]["eksik"]] = sayi
                adimlar[0]["eksik"] = None

        # 3) ÖN-UÇUŞ DURUM SİMÜLASYONU (Batarya + GPS + Geofence + Gerçek İHA Kilidi dahil!)
        h = yukseklik(b) or 0.0
        mod = mevcut_mod(b) or "GUIDED"
        xy = konum(b) or (0.0, 0.0)
        aci = yon_acisi(b)
        bat = batarya(b)
        gps = gps_durumu(b)
        plan_ok, hata_no, plan_sebep = on_ucus_dogrula(
            adimlar, h, mod=mod, xy=xy, aci_deg=aci,
            batarya_yuzde=(bat["yuzde"] if bat else None),
            gps_fix=(gps["fix"] if gps else None),
            gps_uydu=(gps["uydu"] if gps else None),
            gercek_iha=args.gercek_iha,
            motor_acik=(motor_acik_mi(b) if args.gercek_iha else None),
        )

        if len(adimlar) > 1:
            zincir_plan_yazdir(adimlar)
        else:
            a0 = adimlar[0]
            print(f"  Anladığım     : {a0['komut']} (güven: %{a0['guven']*100:.1f})")

        if not plan_ok:
            msg = f"ÖN-UÇUŞ REDDİ (Adım {hata_no}): {plan_sebep}"
            print("  🛑", msg)
            konus(f"Güvenlik engeli. {plan_sebep}", aktif=tts_aktif)
            ozet_ham = " -> ".join(a["ham"] for a in adimlar)
            min_g = min(a["guven"] for a in adimlar)
            kara_kutu_yaz(yol, metin, ozet_ham, min_g, gecikme_ms, "-", msg, False)
            continue

        # 4) SESLİ ONAY (Model C ~200 ms)
        onay_ok, onay_etiket = sesli_onay(ozet=plani_okunusa_cevir(adimlar), tts=tts_aktif)
        if not onay_ok:
            print("  İptal edildi.")
            konus("Komut iptal edildi.", aktif=tts_aktif)
            ozet_ham = " -> ".join(a["ham"] for a in adimlar)
            min_g = min(a["guven"] for a in adimlar)
            kara_kutu_yaz(yol, metin, ozet_ham, min_g, gecikme_ms, onay_etiket, "IPTAL", False)
            continue

        # 5) SIRALI UÇUŞ + KARA KUTU (Ctrl+C acil havada durdurma korumalı)
        konus("Onaylandı, uygulanıyor.", aktif=tts_aktif, yanki_bekle=0.1)
        tamam_mi = True
        try:
            for a in adimlar:
                if len(adimlar) > 1:
                    print(f"  >> Adım {a['no']}/{len(adimlar)} uygulanıyor: {a['komut']}")
                ok, sebep = calistir(b, a["komut"], detay_don=True, gercek_iha=args.gercek_iha)
                kara_kutu_yaz(yol, a["metin"], a["ham"], a["guven"], a["ms"] if len(adimlar) > 1 else gecikme_ms, onay_etiket, sebep, ok)
                if not ok:
                    tamam_mi = False
                    print("  Zincir güvenlik nedeniyle durduruldu.")
                    konus(f"Uçuş durduruldu. {sebep}", aktif=tts_aktif, yanki_bekle=0.1)
                    break
        except KeyboardInterrupt:
            tamam_mi = False
            print("\n  ACİL DURDURMA (Ctrl+C): Drone havada sabitleniyor.")
            git(b, 0, 0, 0)
            konus("Acil durdurma. Drone havada sabitlendi.", aktif=tts_aktif, yanki_bekle=0.1)
        if tamam_mi:
            konus("Görev tamamlandı.", aktif=tts_aktif, yanki_bekle=0.1)
