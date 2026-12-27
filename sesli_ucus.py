import csv
import datetime
import os
import re
import time
from ucus import baglan
from komut import calistir
from onnx_motor import tahmin_guvenli, ses_tahmin_c, ayristir, duzelt
from ses_test import akilli_kaydet, yaziya_cevir

SAYI_IPUCU = "bir, iki, üç, dört, beş, altı, yedi, sekiz, dokuz, on, on beş, yirmi, 5, 10, 15, 20 metre."
KOMUT_DISI_TEK = {"onayla", "onaylıyorum", "onay", "evet", "hayır", "hayir", "iptal", "tamam"}
ACIL_KOMUTLAR = {"in", "bekle", "eve_don"}

GUVEN_ESIGI = 0.85
ONAY_ESIGI = 0.70
ACIL_ESIGI = 0.88
LOG_DOSYASI = "ucus_kaydi.csv"

TR_SAYI = {
    "bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5,
    "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9,
    "on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50,
    "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90, "yüz": 100,
}


def kara_kutu_yaz(yol, metin, cikti, guven, gecikme_ms, onay_durumu, guvenlik_sonucu, uygulandi):
    """Her uçuş komutunu kara kutu günlüğüne (ucus_kaydi.csv) kaydeder."""
    yeni = not os.path.exists(LOG_DOSYASI)
    with open(LOG_DOSYASI, "a", newline="", encoding="utf-8") as f:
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


def sesli_sayi_sor(dosya="sayi.wav"):
    print("  >>> Kaç metre? (Sesle söyle, örn. 'on' veya 'beş metre')")
    if not akilli_kaydet(dosya, maks_sure=3.5, bekleme_suresi=6.0, sessizlik_sn=0.8):
        return None
    yanit = yaziya_cevir(dosya, ipucu=SAYI_IPUCU)
    print("  Duyulan sayı  :", yanit)
    return metinden_sayi(yanit)


def sesli_onay(dosya="onay.wav"):
    print("  >>> Onaylıyor musun? ('onayla' / 'evet' / 'iptal')")
    if not akilli_kaydet(dosya, maks_sure=2.5, bekleme_suresi=6.0, sessizlik_sn=0.6):
        return False, "ZAMAN_ASIMI"
    sinif, guven, sure_ms = ses_tahmin_c(dosya)
    print(f"  Model C onay  : {sinif} (güven: %{guven * 100:.1f}, {sure_ms:.0f} ms)")
    ok = (sinif == "onay") and (guven >= ONAY_ESIGI)
    return ok, f"{sinif}(%{guven*100:.0f})"


b = baglan()
print("\n=== SAF ONNX 8-BİT HİBRİT İHA KONTROLÜ (v2.7 — PyTorch YOK + Kara Kutu) ===")

while True:
    secim = input("\nKomut için Enter'a bas (çıkmak için 'q'): ")
    if secim.strip().lower() == "q":
        break

    print("  Konuşabilirsin (bitince otomatik durur)...")
    if not akilli_kaydet("komut.wav", maks_sure=5.5, bekleme_suresi=8.0, sessizlik_sn=0.9):
        print("  Ses algılanamadı.")
        continue

    t_bas = time.perf_counter()

    # 1) ÖNCE MODEL C (ONNX 8-bit) ACİL HIZLI YOL: 'in', 'bekle', 'eve_don'
    c_sinif, c_guven, c_ms = ses_tahmin_c("komut.wav")
    if c_sinif in ACIL_KOMUTLAR and c_guven >= ACIL_ESIGI:
        print(f"  [HIZLI YOL - Model C ONNX] {c_sinif} (güven: %{c_guven * 100:.1f}, {c_ms:.0f} ms)")
        yol, metin, ham, guven = "FAST_PATH_C", "-", c_sinif, c_guven
        komut = {"eylem": c_sinif}
        gecikme_ms = (time.perf_counter() - t_bas) * 1000
    else:
        # 2) NORMAL YOL (whisper.cpp 8-bit + Model B1 ONNX 8-bit)
        yol = "A+B_ONNX"
        metin = yaziya_cevir("komut.wav")
        print("  Duyduğum yazı :", metin)
        if not metin:
            print("  Geçerli konuşma algılanamadı.")
            continue

        if duzelt(metin) in KOMUT_DISI_TEK:
            print("  Önce bir uçuş komutu söyle (onay kelimesi tek başına komut değildir).")
            continue

        ham, guven, b_ms = tahmin_guvenli(metin)
        gecikme_ms = (time.perf_counter() - t_bas) * 1000
        print(f"  Model B1 ONNX : {ham} (güven: %{guven * 100:.1f}, {b_ms:.1f} ms)")

        if guven < GUVEN_ESIGI:
            print("  Düşük güven — lütfen tekrar söyle.")
            kara_kutu_yaz(yol, metin, ham, guven, gecikme_ms, "-", "DUSUK_GUVEN", False)
            continue

        komut, eksik = ayristir(ham)
        if komut is None:
            print("  Anlamadım ya da reddedildi.")
            kara_kutu_yaz(yol, metin, ham, guven, gecikme_ms, "-", "KAPSAM_DISI", False)
            continue

        if eksik:
            sayi = sesli_sayi_sor()
            if sayi is None:
                print("  Sayı anlaşılamadı, komut iptal.")
                kara_kutu_yaz(yol, metin, ham, guven, gecikme_ms, "-", "SAYI_EKSIK", False)
                continue
            komut[eksik] = sayi

    print("  Anladığım     :", komut)
    onay_ok, onay_etiket = sesli_onay()
    if not onay_ok:
        print("  İptal edildi.")
        kara_kutu_yaz(yol, metin, ham, guven, gecikme_ms, onay_etiket, "IPTAL", False)
        continue

    ok, sebep = calistir(b, komut, detay_don=True)
    kara_kutu_yaz(yol, metin, ham, guven, gecikme_ms, onay_etiket, sebep, ok)
