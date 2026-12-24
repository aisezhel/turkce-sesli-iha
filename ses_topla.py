import os
import subprocess

os.makedirs("ses_verisi", exist_ok=True)
ETIKET_DOSYASI = "ses_verisi/etiketler.tsv"

KOMUTLAR = [
    "kalk", "beş metreye kalk", "on metre kalk", "kalk on metre",
    "in", "yere in", "iniş yap", "yere kon",
    "eve dön", "başlangıca dön", "eve geri dön",
    "dur", "bekle", "olduğun yerde bekle", "sabit kal",
    "beş metre ileri git", "on metre ileri git", "üç metre geri git",
    "beş metre sağa git", "dört metre sola git", "iki metre sola kay",
    "beş metre yüksel", "on metre yukarı çık", "yüz metre yüksel",
    "üç metre alçal", "beş metre aşağı in",
    "doksan derece sağa dön", "kırk beş derece sola dön", "arkanı dön",
    "yavaşla", "hızlan", "hızı iki yap", "hızı dört yap",
    "onayla", "iptal", "evet", "hayır",
    "bana kahve getir", "motoru kapat", "yukarı çıkma",
]

# Daha önce kaç kayıt alınmış bul (kaldığın yerden devam eder)
mevcut = 0
if os.path.exists(ETIKET_DOSYASI):
    mevcut = sum(1 for _ in open(ETIKET_DOSYASI, encoding="utf-8"))

print(f"Mevcut kayıt: {mevcut}. Her cümleyi 3 saniyede net oku. Çıkmak için 'q'.\n")

for idx, cumle in enumerate(KOMUTLAR, start=1):
    secim = input(f"[{idx}/{len(KOMUTLAR)}] Söyleyeceğin: '{cumle}'  (Enter=kaydet, s=atla, q=çık): ")
    if secim.strip().lower() == "q":
        break
    if secim.strip().lower() == "s":
        continue

    mevcut += 1
    dosya = f"ses_verisi/kayit_{mevcut:04d}.wav"
    print("  >>> ŞİMDİ KONUŞ (3 sn)...")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "pulse", "-i", "default",
         "-t", "3", "-ar", "16000", "-ac", "1", dosya],
        check=True
    )
    with open(ETIKET_DOSYASI, "a", encoding="utf-8") as f:
        f.write(f"{dosya}\t{cumle}\n")
    print(f"  Kaydedildi: {dosya}\n")

print(f"Toplam ses kaydı: {mevcut}")
