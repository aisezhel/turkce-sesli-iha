import argparse
import csv
import datetime
import os
import re
import time
from ucus import (
    baglan, yukseklik, mevcut_mod, konum, yon_acisi, batarya, gps_durumu,
    motor_acik_mi, ayar_yukle, git, konuma_git, hedef_konum_bekle,
    hedef_irtifa_bekle, kiskac_komutu, in_,
)
from komut import calistir, YASAKLI_BOLGELER, MAX_YARICAP, ENGEL_PAYI
from onnx_motor import tahmin_guvenli, ses_tahmin_c, ayristir, duzelt
from planlayici import zincir_coz, on_ucus_dogrula, zincir_plan_yazdir, uyanma_kelimesi_coz, cumleyi_bol, UYANMA_KELIMELERI
from otonom_gorev import otonom_komut_coz, alan_tarama_rotasi, cember_gozetleme_rotasi, hafiza_kaydet_nokta, hafizadan_rota_hesapla
from kargo_gorev import kargo_komut_coz, kargo_gorev_planla, kargo_durumu_yukle, kargo_durum_guncelle, ALCALMA_IRTIFASI
from acil_kesici import AcilSesKesici
from ses_test import akilli_kaydet, yaziya_cevir
from sesli_yanit import konus, plani_okunusa_cevir, tts_hazir_mi, tts_motoru
from gurultu_filtre import wav_uyarlamali_filtrele
from ses_kimlik import pilot_dogrula, PROFIL_DOSYASI

SAYI_IPUCU = "bir, iki, üç, dört, beş, altı, yedi, sekiz, dokuz, on, on beş, yirmi, 5, 10, 15, 20 metre."
ONAY_IPUCU = "onayla, onaylıyorum, evet, tamam, iptal, hayır."
UYANMA_IPUCU = "komut, asistan, İHA, drone, pilot, on metre kalk, beş metre ileri git, kutu a'yı al, eve dön, bekle, yere in."
ONAY_KELIMELERI = ("onayla", "onaylıyorum", "onayliyorum", "onay", "evet", "tamam")
IPTAL_KELIMELERI = ("iptal", "hayır", "hayir", "vazgeç", "vazgec", "dur", "yok")
KOMUT_DISI_TEK = {"onayla", "onaylıyorum", "onay", "evet", "hayır", "hayir", "iptal", "tamam"}
ACIL_KOMUTLAR = {"in", "bekle", "eve_don"}

GUVEN_ESIGI = 0.85
ONAY_ESIGI = 0.60
ONAY_DESTEK_ESIGI = 0.35
ACIL_ESIGI = 0.88
ACIL_ESIGI_ELLER_SERBEST = 0.92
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
    if sinif == "onay" and guven >= ONAY_DESTEK_ESIGI:
        yazi = duzelt(yaziya_cevir(dosya, ipucu=ONAY_IPUCU))
        print(f"  Onay doğrulama: '{yazi}'")
        iptal_var = any(k in yazi for k in IPTAL_KELIMELERI)
        onay_var = any(k in yazi for k in ONAY_KELIMELERI)
        if onay_var and not iptal_var:
            return True, f"onay+whisper(%{guven*100:.0f})"
    return False, f"{sinif}(%{guven*100:.0f})"


def _acil_kesme_uygula(b, kesici, args, tts_aktif):
    """Havada anlık sesli kesme tetiklendiyse ilgili acil manevrayı hemen uygular."""
    komut = kesici.tetiklenen_komut
    if not komut:
        return
    print(f"\n  [HAVADA ACİL SESLİ KESME] '{komut}' algılandı (güven: %{kesici.tetiklenen_guven*100:.1f}, {kesici.tetiklenme_ms:.0f} ms)")
    if komut == "bekle":
        git(b, 0, 0, 0)
        konus("Acil sesli kesme. Drone havada sabitlendi.", aktif=tts_aktif, yanki_bekle=0.1)
    elif komut == "eve_don":
        konus("Acil sesli kesme. Eve dönülüyor.", aktif=tts_aktif, yanki_bekle=0.1)
        calistir(b, {"eylem": "eve_don"}, detay_don=False, gercek_iha=args.gercek_iha, pil_sinirsiz=getattr(args, "pil_sinirsiz", False))
    elif komut == "in":
        konus("Acil sesli kesme. İniş başlatıldı.", aktif=tts_aktif, yanki_bekle=0.1)
        in_(b)
    kara_kutu_yaz("HAVADA_KESME", komut, komut, kesici.tetiklenen_guven, kesici.tetiklenme_ms, "ACIL_KESME", "UYGULANDI", True)


def _kargo_sesli_yurut(b, metin, kargo_komut, args, tts_aktif, t_bas):
    """İşaret bırakma veya fiziksel kargo alma/bırakma/taşıma görevini MAV_CMD_DO_GRIPPER ile yürütür."""
    h = yukseklik(b) or 0.0
    xy = konum(b) or (0.0, 0.0)
    mod = mevcut_mod(b) or "GUIDED"
    bat = batarya(b)
    bat_kontrol = None if getattr(args, "pil_sinirsiz", False) else (bat["yuzde"] if bat else None)
    ms = (time.perf_counter() - t_bas) * 1000.0
    durum = kargo_durumu_yukle()

    if kargo_komut["eylem"] == "hata":
        sebep = kargo_komut.get("sebep", "Geçersiz kargo/hedef komutu.")
        print("  [KARGO HATASI]", sebep)
        konus(sebep, aktif=tts_aktif)
        kara_kutu_yaz("KARGO_GOREV", metin, "hata", 1.0, ms, "-", sebep, False)
        return

    if kargo_komut["eylem"] == "isaret_birak":
        anahtar, kayit = hafiza_kaydet_nokta(kargo_komut["ad"], xy[0], xy[1], h)
        print(f"  [İşaret Bırakıldı] '{anahtar}' -> ({kayit['x']}, {kayit['y']}, {kayit['irtifa']} m)")
        konus(f"Konuma {anahtar} işareti bırakıldı.", aktif=tts_aktif)
        kara_kutu_yaz("ISARET_WAYPOINT", metin, f"isaret {anahtar}", 1.0, ms, "OTOMATIK", "ONAYLANDI", True)
        return

    if h < 1.0 or mod != "GUIDED":
        sebep = "Drone yerde, önce kalk." if h < 1.0 else f"Pilot devraldı (Mod: {mod})."
        print("  [GÜVENLİK ENGELİ]", sebep)
        konus(f"Güvenlik engeli. {sebep}", aktif=tts_aktif)
        kara_kutu_yaz("KARGO_GOREV", metin, kargo_komut["eylem"], 1.0, ms, "-", sebep, False)
        return

    aktif_engeller = [] if getattr(args, "engelsiz", False) else YASAKLI_BOLGELER
    ok, plan, ozet = kargo_gorev_planla(
        kargo_komut, xy, h, batarya_yuzde=bat_kontrol,
        engeller=aktif_engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI, durum=durum,
    )
    if not ok:
        print("  [KARGO GÜVENLİK ENGELİ]", ozet)
        konus(f"Kargo görevi reddedildi. {ozet}", aktif=tts_aktif)
        kara_kutu_yaz("KARGO_GOREV", metin, kargo_komut["eylem"], 1.0, ms, "-", ozet, False)
        return

    print(f"  [KARGO GÖREVİ] {ozet}")
    onay_ok, onay_etiket = sesli_onay(ozet=ozet, tts=tts_aktif)
    if not onay_ok:
        print("  İptal edildi.")
        konus("Kargo görevi iptal edildi.", aktif=tts_aktif)
        kara_kutu_yaz("KARGO_GOREV", metin, kargo_komut["eylem"], 1.0, ms, onay_etiket, "IPTAL", False)
        return

    konus("Onaylandı, kargo görevi başlıyor.", aktif=tts_aktif, yanki_bekle=0.1)
    kesici = AcilSesKesici(aktif=getattr(args, "havada_dinle", False))
    kesici.baslat()
    tamam = True
    try:
        if plan["eylem"] in ("kargo_al", "kargo_tasi"):
            for i, (wx, wy) in enumerate(plan["rota_al"], 1):
                print(f"  >> [ALMA] Ara nokta {i}/{len(plan['rota_al'])} -> ({wx}, {wy})")
                konuma_git(b, wx, wy, h)
                if not hedef_konum_bekle(b, wx, wy, tolerans=1.1, sure=25, kesme_olayi=kesici.kesme_olayi):
                    tamam = False
                    break
            if tamam:
                kx, ky = plan["kargo_bilgi"]["x"], plan["kargo_bilgi"]["y"]
                print(f"  >> [KISKAÇ] {plan['kargo_bilgi']['ad']} için {ALCALMA_IRTIFASI} m alçalınıyor...")
                konuma_git(b, kx, ky, ALCALMA_IRTIFASI)
                hedef_irtifa_bekle(b, ALCALMA_IRTIFASI, kesme_olayi=kesici.kesme_olayi)
                kiskac_komutu(b, tut=True)
                time.sleep(0.8)
                kargo_durum_guncelle(durum, "al", kargo_ad=plan["kargo"])
                print(f"  >> [KISKAÇ] {plan['kargo_bilgi']['ad']} kavrandı (MAV_CMD_DO_GRIPPER GRAB). {h:.1f} m yükseliniyor...")
                konuma_git(b, kx, ky, h)
                hedef_irtifa_bekle(b, h, kesme_olayi=kesici.kesme_olayi)

        if tamam and plan["eylem"] in ("kargo_birak", "kargo_tasi"):
            for i, (wx, wy) in enumerate(plan["rota_birak"], 1):
                print(f"  >> [TESLİMAT] Ara nokta {i}/{len(plan['rota_birak'])} -> ({wx}, {wy})")
                konuma_git(b, wx, wy, h)
                if not hedef_konum_bekle(b, wx, wy, tolerans=1.1, sure=25, kesme_olayi=kesici.kesme_olayi):
                    tamam = False
                    break
            if tamam:
                hx, hy = plan["hedef_xy"]
                print(f"  >> [KISKAÇ] '{plan['hedef_ad']}' noktasına {ALCALMA_IRTIFASI} m alçalınıyor...")
                konuma_git(b, hx, hy, ALCALMA_IRTIFASI)
                hedef_irtifa_bekle(b, ALCALMA_IRTIFASI, kesme_olayi=kesici.kesme_olayi)
                kiskac_komutu(b, tut=False)
                time.sleep(0.8)
                kargo_durum_guncelle(durum, "birak", yeni_xy=(hx, hy))
                print(f"  >> [KISKAÇ] Yük bırakıldı (MAV_CMD_DO_GRIPPER RELEASE). {h:.1f} m yükseliniyor...")
                konuma_git(b, hx, hy, h)
                hedef_irtifa_bekle(b, h, kesme_olayi=kesici.kesme_olayi)
    except KeyboardInterrupt:
        tamam = False
        print("\n  ACİL DURDURMA (Ctrl+C): Drone havada sabitleniyor.")
        git(b, 0, 0, 0)
        konus("Acil durdurma. Drone havada sabitlendi.", aktif=tts_aktif, yanki_bekle=0.1)
    finally:
        kesici.durdur()

    if kesici.kesme_olayi.is_set():
        _acil_kesme_uygula(b, kesici, args, tts_aktif)
        return
    kara_kutu_yaz("KARGO_GOREV", metin, plan["eylem"], 1.0, ms, onay_etiket, ozet if tamam else "DURDURULDU", tamam)
    if tamam:
        konus("Kargo görevi tamamlandı.", aktif=tts_aktif, yanki_bekle=0.1)


def _komut_isle_ve_ucur(b, args, tts_aktif, hazir_metin=None, hazir_fast_c=None, t_bas=None):
    """Alınan ses kaydını veya çözülmüş metni hibrit güvenlik ve onay hattından geçirip uygular."""
    if t_bas is None:
        t_bas = time.perf_counter()

    # 7. Güvenlik Katmanı: Yetkili Pilot Ses Biyometrisi (--ses-kimlik aktifse)
    if getattr(args, "ses_kimlik", False) and os.path.exists("komut.wav"):
        yetkili, kimlik_skor, kimlik_ms = pilot_dogrula("komut.wav")
        if not yetkili:
            msg = f"YETKISIZ KONUSMACI RED (Benzerlik: %{kimlik_skor*100:.1f}, {kimlik_ms:.1f} ms)"
            print("  [7. KATMAN - BİYOMETRİK KİLİT]", msg)
            konus("Yetkisiz konuşmacı tespit edildi. Komut reddedildi.", aktif=tts_aktif)
            kara_kutu_yaz("SES_KIMLIK", "-", "yetkisiz_red", kimlik_skor, kimlik_ms, "-", msg, False)
            return
        print(f"  [Ses Biyometrisi] Yetkili pilot doğrulandı (%{kimlik_skor*100:.1f}, {kimlik_ms:.1f} ms)")

    if hazir_fast_c is not None:
        c_sinif, c_guven, c_ms = hazir_fast_c
        print(f"  [HIZLI YOL - Model C ONNX] {c_sinif} (güven: %{c_guven * 100:.1f}, {c_ms:.0f} ms)")
        gecikme_ms = (time.perf_counter() - t_bas) * 1000
        adimlar = [{"no": 1, "metin": "-", "ham": c_sinif, "guven": c_guven, "ms": c_ms, "komut": {"eylem": c_sinif}, "eksik": None}]
        yol, metin = "FAST_PATH_C", "-"
    else:
        if hazir_metin is None:
            filtre_acik, analiz, _ = wav_uyarlamali_filtrele("komut.wav", "komut_temiz.wav")
            if filtre_acik:
                print(f"  [Akustik Kapı] Gürültü algılandı (SNR={analiz['snr_db']} dB) -> Pervane filtresi uygulandı.")
                metin = yaziya_cevir("komut_temiz.wav")
            else:
                metin = yaziya_cevir("komut.wav")
        else:
            metin = hazir_metin
        print("  Duyduğum yazı :", metin)
        if not metin:
            print("  Geçerli konuşma algılanamadı.")
            return

        if duzelt(metin) in KOMUT_DISI_TEK:
            print("  Önce bir uçuş komutu söyle (onay kelimesi tek başına komut değildir).")
            return

        # Karma zincir (örn. '10 metre kalk ve hızı 2 yapıp c işaretine gittikten sonra a kutusunu alıp b işaretine bırak')
        parcalar = cumleyi_bol(metin)
        if len(parcalar) == 1:
            kargo_k = kargo_komut_coz(parcalar[0])
            if kargo_k is not None:
                _kargo_sesli_yurut(b, metin, kargo_k, args, tts_aktif, t_bas)
                return
            otonom = otonom_komut_coz(parcalar[0])
            if otonom is not None:
                _otonom_sesli_yurut(b, metin, otonom, args, tts_aktif, t_bas)
                return
        elif len(parcalar) > 1 and any(kargo_komut_coz(p) is not None or otonom_komut_coz(p) is not None for p in parcalar):
            print(f"  [KARMA GÖREV ZİNCİRİ — {len(parcalar)} ADIM]")
            for idx, p_adim in enumerate(parcalar, 1):
                print(f"    [{idx}/{len(parcalar)}] {p_adim}")
            onay_ok, onay_etiket = sesli_onay(ozet=f"{len(parcalar)} adımlı karma görev", tts=tts_aktif)
            if not onay_ok:
                print("  Karma görev iptal edildi.")
                konus("Karma görev iptal edildi.", aktif=tts_aktif)
                return
            for p_adim in parcalar:
                kk = kargo_komut_coz(p_adim)
                if kk is not None:
                    _kargo_sesli_yurut(b, p_adim, kk, args, tts_aktif, time.perf_counter())
                    continue
                oo = otonom_komut_coz(p_adim)
                if oo is not None:
                    _otonom_sesli_yurut(b, p_adim, oo, args, tts_aktif, time.perf_counter())
                    continue
                ad, hata = zincir_coz(p_adim, guven_esigi=GUVEN_ESIGI)
                if hata or not ad:
                    print("  Karma adım reddedildi:", hata)
                    break
                aktif_engeller = [] if getattr(args, "engelsiz", False) else YASAKLI_BOLGELER
                for a in ad:
                    if a.get("eksik"):
                        a["komut"][a["eksik"]] = 10 if a["komut"]["eylem"] == "kalk" else 5
                    ok_a, seb_a = calistir(
                        b, a["komut"], detay_don=True, gercek_iha=args.gercek_iha,
                        pil_sinirsiz=getattr(args, "pil_sinirsiz", False), engeller=aktif_engeller,
                    )
                    kara_kutu_yaz("KARMA_ZINCIR", p_adim, a["ham"], a["guven"], a["ms"], onay_etiket, seb_a, ok_a)
                    if not ok_a:
                        return
            konus("Karma görev tamamlandı.", aktif=tts_aktif, yanki_bekle=0.1)
            return

        adimlar, hata = zincir_coz(metin, guven_esigi=GUVEN_ESIGI)
        gecikme_ms = (time.perf_counter() - t_bas) * 1000
        yol = "ZINCIR_ONNX" if len(adimlar) > 1 else "A+B_ONNX"

        if hata:
            print("  Reddedildi    :", hata)
            konus("Komut anlaşılamadı veya kapsam dışı.", aktif=tts_aktif)
            son = adimlar[-1] if adimlar else {"ham": "-", "guven": 0.0}
            kara_kutu_yaz(yol, metin, son["ham"], son["guven"], gecikme_ms, "-", hata, False)
            return

        if len(adimlar) == 1 and adimlar[0]["eksik"]:
            sayi = sesli_sayi_sor(tts=tts_aktif)
            if sayi is None:
                print("  Sayı anlaşılamadı, komut iptal.")
                konus("Sayı anlaşılamadı, iptal edildi.", aktif=tts_aktif)
                a0 = adimlar[0]
                kara_kutu_yaz(yol, metin, a0["ham"], a0["guven"], gecikme_ms, "-", "SAYI_EKSIK", False)
                return
            adimlar[0]["komut"][adimlar[0]["eksik"]] = sayi
            adimlar[0]["eksik"] = None

    # 3) ÖN-UÇUŞ DURUM SİMÜLASYONU
    h = yukseklik(b) or 0.0
    mod = mevcut_mod(b) or "GUIDED"
    xy = konum(b) or (0.0, 0.0)
    aci = yon_acisi(b)
    bat = batarya(b)
    gps = gps_durumu(b)
    bat_yuzde_kontrol = None if getattr(args, "pil_sinirsiz", False) else (bat["yuzde"] if bat else None)
    aktif_engeller = [] if getattr(args, "engelsiz", False) else YASAKLI_BOLGELER
    plan_ok, hata_no, plan_sebep = on_ucus_dogrula(
        adimlar, h, mod=mod, xy=xy, aci_deg=aci,
        batarya_yuzde=bat_yuzde_kontrol,
        gps_fix=(gps["fix"] if gps else None),
        gps_uydu=(gps["uydu"] if gps else None),
        gercek_iha=args.gercek_iha,
        motor_acik=(motor_acik_mi(b) if args.gercek_iha else None),
        engeller=aktif_engeller,
    )

    if len(adimlar) > 1:
        zincir_plan_yazdir(adimlar)
    else:
        a0 = adimlar[0]
        print(f"  Anladığım     : {a0['komut']} (güven: %{a0['guven']*100:.1f})")

    if not plan_ok:
        msg = f"ÖN-UÇUŞ REDDİ (Adım {hata_no}): {plan_sebep}"
        print("  [GÜVENLİK ENGELİ]", msg)
        konus(f"Güvenlik engeli. {plan_sebep}", aktif=tts_aktif)
        ozet_ham = " -> ".join(a["ham"] for a in adimlar)
        min_g = min(a["guven"] for a in adimlar)
        kara_kutu_yaz(yol, metin, ozet_ham, min_g, gecikme_ms, "-", msg, False)
        return

    # 4) SESLİ ONAY (Model C ~200 ms)
    onay_ok, onay_etiket = sesli_onay(ozet=plani_okunusa_cevir(adimlar), tts=tts_aktif)
    if not onay_ok:
        print("  İptal edildi.")
        konus("Komut iptal edildi.", aktif=tts_aktif)
        ozet_ham = " -> ".join(a["ham"] for a in adimlar)
        min_g = min(a["guven"] for a in adimlar)
        kara_kutu_yaz(yol, metin, ozet_ham, min_g, gecikme_ms, onay_etiket, "IPTAL", False)
        return

    # 5) SIRALI UÇUŞ + HAVADA ACİL SESLİ KESME + KARA KUTU
    konus("Onaylandı, uygulanıyor.", aktif=tts_aktif, yanki_bekle=0.1)
    kesici = AcilSesKesici(aktif=getattr(args, "havada_dinle", False))
    kesici.baslat()
    tamam_mi = True
    try:
        for a in adimlar:
            if kesici.kesme_olayi.is_set():
                tamam_mi = False
                break
            if len(adimlar) > 1:
                print(f"  >> Adım {a['no']}/{len(adimlar)} uygulanıyor: {a['komut']}")
            ok, sebep = calistir(
                b, a["komut"], detay_don=True, gercek_iha=args.gercek_iha,
                pil_sinirsiz=getattr(args, "pil_sinirsiz", False),
                kesme_olayi=kesici.kesme_olayi,
                engeller=aktif_engeller,
            )
            kara_kutu_yaz(yol, a["metin"], a["ham"], a["guven"], a["ms"] if len(adimlar) > 1 else gecikme_ms, onay_etiket, sebep, ok)
            if not ok:
                tamam_mi = False
                if not kesici.kesme_olayi.is_set():
                    print("  Zincir güvenlik nedeniyle durduruldu.")
                    konus(f"Uçuş durduruldu. {sebep}", aktif=tts_aktif, yanki_bekle=0.1)
                break
    except KeyboardInterrupt:
        tamam_mi = False
        print("\n  ACİL DURDURMA (Ctrl+C): Drone havada sabitleniyor.")
        git(b, 0, 0, 0)
        konus("Acil durdurma. Drone havada sabitlendi.", aktif=tts_aktif, yanki_bekle=0.1)
    finally:
        kesici.durdur()

    if kesici.kesme_olayi.is_set():
        _acil_kesme_uygula(b, kesici, args, tts_aktif)
        return
    if tamam_mi:
        konus("Görev tamamlandı.", aktif=tts_aktif, yanki_bekle=0.1)


def _otonom_sesli_yurut(b, metin, otonom, args, tts_aktif, t_bas):
    h = yukseklik(b) or 0.0
    xy = konum(b) or (0.0, 0.0)
    mod = mevcut_mod(b) or "GUIDED"
    e = otonom["eylem"]
    ms = (time.perf_counter() - t_bas) * 1000.0

    if e == "nokta_kaydet":
        anahtar, kayit = hafiza_kaydet_nokta(otonom["ad"], xy[0], xy[1], h)
        print(f"  [Konum Hafızası] '{anahtar}' kaydedildi -> ({kayit['x']}, {kayit['y']}, {kayit['irtifa']} m)")
        konus(f"Konum {anahtar} olarak kaydedildi.", aktif=tts_aktif)
        kara_kutu_yaz("OTONOM_HAFIZA", metin, f"kaydet {anahtar}", 1.0, ms, "OTOMATIK", "ONAYLANDI", True)
        return

    if h < 1.0 or mod != "GUIDED":
        sebep = "Drone yerde, önce kalk." if h < 1.0 else f"Pilot devraldı (Mod: {mod})."
        print("  [GÜVENLİK ENGELİ]", sebep)
        konus(f"Güvenlik engeli. {sebep}", aktif=tts_aktif)
        kara_kutu_yaz("OTONOM_GOREV", metin, e, 1.0, ms, "-", sebep, False)
        return

    aktif_engeller = [] if getattr(args, "engelsiz", False) else YASAKLI_BOLGELER
    if e == "alan_tara":
        rota, ozet = alan_tarama_rotasi(xy, boyut=otonom["boyut"], irtifa=h, engeller=aktif_engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)
    elif e == "cember_tara":
        rota, ozet = cember_gozetleme_rotasi(xy, yaricap=otonom["yaricap"], irtifa=h, engeller=aktif_engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)
    else:
        rota, ozet = hafizadan_rota_hesapla(otonom["ad"], xy, h, engeller=aktif_engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)

    if not rota:
        print("  Reddedildi:", ozet)
        konus(ozet, aktif=tts_aktif)
        kara_kutu_yaz("OTONOM_GOREV", metin, e, 1.0, ms, "-", ozet, False)
        return

    print(f"  [OTONOM GÖREV] {ozet}")
    onay_ok, onay_etiket = sesli_onay(ozet=f"{ozet} planlandı", tts=tts_aktif)
    if not onay_ok:
        print("  İptal edildi.")
        konus("Otonom görev iptal edildi.", aktif=tts_aktif)
        kara_kutu_yaz("OTONOM_GOREV", metin, e, 1.0, ms, onay_etiket, "IPTAL", False)
        return

    konus("Onaylandı, otonom görev başlıyor.", aktif=tts_aktif, yanki_bekle=0.1)
    kesici = AcilSesKesici(aktif=getattr(args, "havada_dinle", False))
    kesici.baslat()
    tamam = True
    try:
        for i, (wx, wy) in enumerate(rota, 1):
            if kesici.kesme_olayi.is_set():
                tamam = False
                break
            print(f"  >> Ara nokta {i}/{len(rota)} -> ({wx}, {wy})")
            konuma_git(b, wx, wy, h)
            if not hedef_konum_bekle(b, wx, wy, tolerans=1.1, sure=25, kesme_olayi=kesici.kesme_olayi):
                tamam = False
                break
    except KeyboardInterrupt:
        tamam = False
        print("\n  ACİL DURDURMA (Ctrl+C): Drone havada sabitleniyor.")
        git(b, 0, 0, 0)
        konus("Acil durdurma. Drone havada sabitlendi.", aktif=tts_aktif, yanki_bekle=0.1)
    finally:
        kesici.durdur()

    if kesici.kesme_olayi.is_set():
        _acil_kesme_uygula(b, kesici, args, tts_aktif)
        return
    kara_kutu_yaz("OTONOM_GOREV", metin, f"{e} ({len(rota)} nokta)", 1.0, ms, onay_etiket, ozet if tamam else "DURDURULDU", tamam)
    if tamam:
        konus("Otonom görev tamamlandı.", aktif=tts_aktif, yanki_bekle=0.1)


if __name__ == "__main__":
    ayar = ayar_yukle()
    p = argparse.ArgumentParser(description="Türkçe Sesli Komutla İHA Kontrolü (v5.1 Sim-to-Real + Kargo + Havada Kesme)")
    p.add_argument("--baglanti", default=ayar.get("baglanti", "tcp:127.0.0.1:5762"),
                   help="MAVLink adresi (örn: tcp:127.0.0.1:5762, /dev/ttyACM0, udpin:0.0.0.0:14550)")
    p.add_argument("--baud", type=int, default=ayar.get("baud", 57600), help="Seri port baud hızı")
    p.add_argument("--gercek-iha", action="store_true", default=ayar.get("gercek_iha", False),
                   help="Gerçek İHA güvenlik profili: sesle motor arm kilidi etkin")
    p.add_argument("--eller-serbest", action="store_true",
                   help="Klavyesiz (wake-word) sürekli dinleme modu: 'komut / asistan / iha / drone' ile uyanır")
    p.add_argument("--ses-kimlik", action="store_true",
                   help="7. Güvenlik Katmanı: Yalnızca kayıtlı yetkili pilotun sesini kabul eder (pilot_ses_profili.json)")
    p.add_argument("--havada-dinle", action="store_true",
                   help="Uzun görev uçuşu sırasında arka planda Model C ile 'bekle / eve dön / in' acil kesmesini dinler")
    p.add_argument("--pil-sinirsiz", action="store_true",
                   help="Yalnızca uzun simülasyon sunumları için pil kilidini devre dışı bırakır (gerçek İHA'da yasaktır)")
    p.add_argument("--engelsiz", action="store_true",
                   help="Engelsiz açık pist / 2D harita modu: 3B yasaklı kuleleri devre dışı bırakır")
    p.add_argument("--sessiz", action="store_true", help="Çevrimdışı Türkçe sesli geri bildirimi (TTS) kapatır")
    args = p.parse_args()
    if args.gercek_iha and args.pil_sinirsiz:
        print("GÜVENLİK KİLİDİ: Gerçek İHA profilinde --pil-sinirsiz kullanılamaz; pil koruması zorunlu olarak açık tutuldu.")
        args.pil_sinirsiz = False
    tts_aktif = (not args.sessiz) and ayar.get("sesli_geribildirim", True) and tts_hazir_mi()

    b = baglan(adres=args.baglanti, baud=args.baud)
    if args.pil_sinirsiz:
        from pymavlink import mavutil
        b.mav.param_set_send(b.target_system, b.target_component, b"BATT_CAPACITY", 999999.0, mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
        b.mav.param_set_send(b.target_system, b.target_component, b"BATT_FS_LOW_ACT", 0.0, mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
        b.mav.param_set_send(b.target_system, b.target_component, b"BATT_FS_CRT_ACT", 0.0, mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
    bat = batarya(b)
    gps = gps_durumu(b)
    mod = mevcut_mod(b) or "?"
    profil_yazi = "GERÇEK İHA (Sesli Arm Kilitli)" if args.gercek_iha else "SİMÜLASYON (SITL)"
    bat_yazi = f"%{bat['yuzde']} ({bat['volt']}V)" if bat and bat["yuzde"] is not None else "Bilinmiyor"
    gps_yazi = f"Fix={gps['fix']}, {gps['uydu']} uydu" if gps else "Bilinmiyor"
    dinleme_modu = f"ELLER SERBEST (Uyanma: {', '.join(UYANMA_KELIMELERI)})" if args.eller_serbest else "BAS-KONUŞ (Enter)"

    print("\n=== SAF ONNX 8-BİT HİBRİT İHA KONTROLÜ (v5.1 · 7 Katmanlı Güvenlik + Kargo + Barge-In) ===")
    if args.pil_sinirsiz:
        print("  Pil Modu  : SINIRSIZ PIL UZUN SUNUM MODU (Yalnızca SITL)")
    if args.ses_kimlik:
        print(f"  Biyometri : 7. KATMAN AKTİF ({PROFIL_DOSYASI})")
    if args.havada_dinle:
        print("  Acil Kesme: HAVADA SESLİ KESME AKTİF (Model C ~200 ms: bekle / eve dön / in)")
    if args.engelsiz:
        print("  Parkur    : ENGELSİZ AÇIK PİST (3B yasaklı kuleler kapalı)")
    print(f"  Profil    : {profil_yazi}")
    print(f"  Dinleme   : {dinleme_modu}")
    print(f"  Bağlantı  : {args.baglanti}")
    print(f"  Telemetri : Mod={mod} | Batarya={bat_yazi} | GPS={gps_yazi}")
    print(f"  Sesli TTS : {tts_motoru() if tts_aktif else 'KAPALI'}")

    if args.eller_serbest:
        konus("Eller serbest uçuş modu hazır. Komut veya asistan diyerek başlayabilirsiniz.", aktif=tts_aktif)
        try:
            while True:
                print("\n[Eller Serbest] Uyanma kelimesi bekleniyor ('komut / asistan / iha / drone' | çıkış: Ctrl+C)...")
                if not akilli_kaydet("komut.wav", maks_sure=6.0, bekleme_suresi=12.0, sessizlik_sn=0.70):
                    continue

                t_bas = time.perf_counter()
                c_sinif, c_guven, c_ms = ses_tahmin_c("komut.wav")
                if c_sinif in ACIL_KOMUTLAR and c_guven >= ACIL_ESIGI_ELLER_SERBEST:
                    _komut_isle_ve_ucur(b, args, tts_aktif, hazir_fast_c=(c_sinif, c_guven, c_ms), t_bas=t_bas)
                    continue

                metin = yaziya_cevir("komut.wav", ipucu=UYANMA_IPUCU)
                if not metin:
                    continue

                uyandi, kalan = uyanma_kelimesi_coz(metin)
                if not uyandi:
                    print(f"  [Beklemede - yoksayıldı]: '{metin}'")
                    continue

                if kalan:
                    print(f"  [Uyandı - tek nefeste komut]: '{kalan}'")
                    _komut_isle_ve_ucur(b, args, tts_aktif, hazir_metin=kalan, t_bas=t_bas)
                else:
                    print("  [Uyandı] Komut dinleniyor...")
                    konus("Dinliyorum.", aktif=tts_aktif)
                    if not akilli_kaydet("komut.wav", maks_sure=6.5, bekleme_suresi=7.0, sessizlik_sn=0.75):
                        print("  Komut gelmedi, bekleme moduna dönüldü.")
                        continue
                    t_bas2 = time.perf_counter()
                    c2_sinif, c2_guven, c2_ms = ses_tahmin_c("komut.wav")
                    if c2_sinif in ACIL_KOMUTLAR and c2_guven >= ACIL_ESIGI:
                        _komut_isle_ve_ucur(b, args, tts_aktif, hazir_fast_c=(c2_sinif, c2_guven, c2_ms), t_bas=t_bas2)
                    else:
                        _komut_isle_ve_ucur(b, args, tts_aktif, t_bas=t_bas2)
        except KeyboardInterrupt:
            print("\nEller serbest mod kapatıldı.")
    else:
        konus("İha sesli kontrol sistemi hazır.", aktif=tts_aktif)
        while True:
            secim = input("\nKomut için Enter'a bas (çıkmak için 'q'): ")
            if secim.strip().lower() == "q":
                break

            print("  Konuşabilirsin (tekli, tekrarlı '2 defa ...', zincirleme veya 'kutu a'yı al ve b işaretine götür')...")
            if not akilli_kaydet("komut.wav", maks_sure=6.5, bekleme_suresi=8.0, sessizlik_sn=0.75):
                print("  Ses algılanamadı.")
                continue

            t_bas = time.perf_counter()
            c_sinif, c_guven, c_ms = ses_tahmin_c("komut.wav")
            if c_sinif in ACIL_KOMUTLAR and c_guven >= ACIL_ESIGI:
                _komut_isle_ve_ucur(b, args, tts_aktif, hazir_fast_c=(c_sinif, c_guven, c_ms), t_bas=t_bas)
            else:
                _komut_isle_ve_ucur(b, args, tts_aktif, t_bas=t_bas)
