import subprocess
from ucus import baglan
from komut import calistir
from model_komut import tahmin_guvenli, ayristir, duzelt
from ses_test import ses_kaydet, yaziya_cevir

ONAY_IPUCU = "onayla, iptal, evet, hayır, tamam."
RET_KELIMELERI = ("iptal", "hayır", "hayir", "yok", "dur", "onaylama")
ONAY_KOKLERI = ("evet", "onay", "tamam", "uygula")
GUVEN_ESIGI = 0.85

def sesli_onay(dosya="onay.wav", sure=2.5):
    print(f"  Onay için konuş ('onayla' / 'iptal', {sure} sn)...")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "pulse", "-i", "default",
         "-t", str(sure), "-ar", "16000", "-ac", "1", dosya],
        check=True
    )
    yanit = duzelt(yaziya_cevir(dosya, ipucu=ONAY_IPUCU))
    print("  Onay yanıtı   :", yanit)
    if any(r in yanit for r in RET_KELIMELERI):
        return False
    return any(k in yanit for k in ONAY_KOKLERI)


b = baglan()
print("\n=== SESLİ DRONE KONTROLÜ HAZIR ===")

while True:
    if not ses_kaydet():
        print("Çıkılıyor...")
        break

    metin = yaziya_cevir()
    print("  Duyduğum yazı :", metin)

    if not metin:
        print("  Ses algılanamadı.")
        continue

    ham, guven = tahmin_guvenli(metin)
    print(f"  Model çıktısı : {ham} (güven: %{guven * 100:.1f})")
    if guven < GUVEN_ESIGI:
        print("  Düşük güven — komut uygulanmadı, lütfen tekrar söyle.")
        continue
    komut, eksik = ayristir(ham)

    if komut is None:
        print("  Anlamadım ya da reddedildi.")
        continue

    if eksik:
        cevap = input("  Kaç metre? ")
        if not cevap.strip().isdigit():
            print("  Geçersiz sayı, komut iptal.")
            continue
        komut[eksik] = int(cevap)

    print("  Anladığım     :", komut)
    if not sesli_onay():
        print("  İptal edildi.")
        continue

    calistir(b, komut)
