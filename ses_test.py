import os
import subprocess

WHISPER_BIN = os.path.expanduser("~/whisper.cpp/build/bin/whisper-cli")
WHISPER_MODEL = os.path.expanduser("~/whisper.cpp/models/ggml-base-q8_0.bin")

IPUCU = (
    "Türkçe drone uçuş komutları: kalk, havalan, yere in, iniş yap, "
    "eve dön, bekle, dur, yüksel, alçal, ileri git, geri git, "
    "sağa git, sola git, sağa dön, sola dön, derece, yavaşla, hızlan, hızı yap, "
    "bir, iki, üç, dört, beş, on, yirmi, doksan metre."
)


def ses_kaydet(dosya="komut.wav", sure=4):
    secim = input("\nKonuşmak için Enter'a bas (çıkmak için 'q' yaz): ")
    if secim.strip().lower() == "q":
        return False
    print(f"Dinliyorum ({sure} saniye)... ŞİMDİ KONUŞ!")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "pulse", "-i", "default",
         "-t", str(sure), "-ar", "16000", "-ac", "1", dosya],
        check=True
    )
    print("Kayıt bitti, yazıya çevriliyor...")
    return True


def yaziya_cevir(dosya="komut.wav", ipucu=IPUCU):
    # -l tr: Türkçe, -nt: zaman damgası basma, --prompt: kelime ipucu
    sonuc = subprocess.run(
        [WHISPER_BIN, "-m", WHISPER_MODEL, "-l", "tr",
         "-nt", "--prompt", ipucu, "-f", dosya],
        capture_output=True, text=True, check=True
    )
    return " ".join(sonuc.stdout.strip().split())


if __name__ == "__main__":
    if ses_kaydet():
        print("whisper.cpp (8-bit) anladığı:", yaziya_cevir())
