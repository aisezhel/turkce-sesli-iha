import csv
import datetime
import os
import re
import time
from ucus import baglan, yukseklik, mevcut_mod, konum, yon_acisi
from komut import calistir
from onnx_motor import tahmin_guvenli, ses_tahmin_c, ayristir, duzelt
from planlayici import zincir_coz, on_ucus_dogrula, zincir_plan_yazdir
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


if __name__ == "__main__":
    b = baglan()
    print("\n=== SAF ONNX 8-BİT HİBRİT İHA KONTROLÜ (v2.8 — Zincirleme Planlayıcı + Kara Kutu) ===")

    while True:
        secim = input("\nKomut için Enter'a bas (çıkmak için 'q'): ")
        if secim.strip().lower() == "q":
            break

        print("  Konuşabilirsin (tekli veya 've / sonra' ile çoklu komut söyleyebilirsin)...")
        if not akilli_kaydet("komut.wav", maks_sure=7.0, bekleme_suresi=8.0, sessizlik_sn=1.0):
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
                son = adimlar[-1] if adimlar else {"ham": "-", "guven": 0.0}
                kara_kutu_yaz(yol, metin, son["ham"], son["guven"], gecikme_ms, "-", hata, False)
                continue

            # Tek komutta sayı eksikse sesle sor
            if len(adimlar) == 1 and adimlar[0]["eksik"]:
                sayi = sesli_sayi_sor()
                if sayi is None:
                    print("  Sayı anlaşılamadı, komut iptal.")
                    a0 = adimlar[0]
                    kara_kutu_yaz(yol, metin, a0["ham"], a0["guven"], gecikme_ms, "-", "SAYI_EKSIK", False)
                    continue
                adimlar[0]["komut"][adimlar[0]["eksik"]] = sayi
                adimlar[0]["eksik"] = None

        # 3) ÖN-UÇUŞ DURUM SİMÜLASYONU (Çoklu veya tekli fark etmez — kalkmadan önce tüm planı denetler!)
        h = yukseklik(b) or 0.0
        mod = mevcut_mod(b) or "GUIDED"
        xy = konum(b) or (0.0, 0.0)
        aci = yon_acisi(b)
        plan_ok, hata_no, plan_sebep = on_ucus_dogrula(adimlar, h, mod=mod, xy=xy, aci_deg=aci)

        if len(adimlar) > 1:
            zincir_plan_yazdir(adimlar)
        else:
            a0 = adimlar[0]
            print(f"  Anladığım     : {a0['komut']} (güven: %{a0['guven']*100:.1f})")

        if not plan_ok:
            msg = f"ÖN-UÇUŞ REDDİ (Adım {hata_no}): {plan_sebep}"
            print("  🛑", msg)
            ozet_ham = " -> ".join(a["ham"] for a in adimlar)
            min_g = min(a["guven"] for a in adimlar)
            kara_kutu_yaz(yol, metin, ozet_ham, min_g, gecikme_ms, "-", msg, False)
            continue

        # 4) SESLİ ONAY (Model C ~200 ms)
        onay_ok, onay_etiket = sesli_onay()
        if not onay_ok:
            print("  İptal edildi.")
            ozet_ham = " -> ".join(a["ham"] for a in adimlar)
            min_g = min(a["guven"] for a in adimlar)
            kara_kutu_yaz(yol, metin, ozet_ham, min_g, gecikme_ms, onay_etiket, "IPTAL", False)
            continue

        # 5) SIRALI UÇUŞ + HER ADIMI KARA KUTUYA İŞLEME
        for a in adimlar:
            if len(adimlar) > 1:
                print(f"  >> Adım {a['no']}/{len(adimlar)} uygulanıyor: {a['komut']}")
            ok, sebep = calistir(b, a["komut"], detay_don=True)
            kara_kutu_yaz(yol, a["metin"], a["ham"], a["guven"], a["ms"] if len(adimlar) > 1 else gecikme_ms, onay_etiket, sebep, ok)
            if not ok:
                print("  ⚠️ Zincir güvenlik nedeniyle durduruldu!")
                break
