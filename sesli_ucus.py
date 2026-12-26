import re
from ucus import baglan
from komut import calistir
from model_komut import tahmin_guvenli, ayristir, duzelt
from model_c_canli import ses_tahmin_c
from ses_test import akilli_kaydet, yaziya_cevir

SAYI_IPUCU = "bir, iki, üç, dört, beş, altı, yedi, sekiz, dokuz, on, on beş, yirmi, 5, 10, 15, 20 metre."
KOMUT_DISI_TEK = {"onayla", "onaylıyorum", "onay", "evet", "hayır", "hayir", "iptal", "tamam"}
ACIL_KOMUTLAR = {"in", "bekle", "eve_don"}

GUVEN_ESIGI = 0.85
ONAY_ESIGI = 0.70
ACIL_ESIGI = 0.88

TR_SAYI = {
    "bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5,
    "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9,
    "on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50,
    "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90, "yüz": 100,
}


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
        return False
    sinif, guven, sure_ms = ses_tahmin_c(dosya)
    print(f"  Model C onay  : {sinif} (güven: %{guven * 100:.1f}, {sure_ms:.0f} ms)")
    return (sinif == "onay") and (guven >= ONAY_ESIGI)


b = baglan()
print("\n=== HİBRİT SESLİ İHA KONTROLÜ (v2.3: Model C Acil Hızlı Yol + A+B Komut) ===")

while True:
    secim = input("\nKomut için Enter'a bas (çıkmak için 'q'): ")
    if secim.strip().lower() == "q":
        break

    print("  Konuşabilirsin (bitince otomatik durur)...")
    if not akilli_kaydet("komut.wav", maks_sure=5.5, bekleme_suresi=8.0, sessizlik_sn=0.9):
        print("  Ses algılanamadı.")
        continue

    # 1) ÖNCE MODEL C ACİL HIZLI YOL (~200 ms): 'in', 'bekle', 'eve_don'
    c_sinif, c_guven, c_ms = ses_tahmin_c("komut.wav")
    if c_sinif in ACIL_KOMUTLAR and c_guven >= ACIL_ESIGI:
        print(f"  [HIZLI YOL - Model C] {c_sinif} (güven: %{c_guven * 100:.1f}, {c_ms:.0f} ms)")
        komut = {"eylem": c_sinif}
    else:
        # 2) NORMAL YOL (A + B): Karmaşık ve sayılı komutlar
        metin = yaziya_cevir("komut.wav")
        print("  Duyduğum yazı :", metin)
        if not metin:
            print("  Geçerli konuşma algılanamadı.")
            continue

        if duzelt(metin) in KOMUT_DISI_TEK:
            print("  Önce bir uçuş komutu söyle (onay kelimesi tek başına komut değildir).")
            continue

        ham, guven = tahmin_guvenli(metin)
        print(f"  Model B çıktısı: {ham} (güven: %{guven * 100:.1f})")
        if guven < GUVEN_ESIGI:
            print("  Düşük güven — lütfen tekrar söyle.")
            continue

        komut, eksik = ayristir(ham)
        if komut is None:
            print("  Anlamadım ya da reddedildi.")
            continue

        if eksik:
            sayi = sesli_sayi_sor()
            if sayi is None:
                print("  Sayı anlaşılamadı, komut iptal.")
                continue
            komut[eksik] = sayi

    print("  Anladığım     :", komut)
    if not sesli_onay():
        print("  İptal edildi.")
        continue

    calistir(b, komut)
