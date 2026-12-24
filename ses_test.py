import subprocess
import whisper

IPUCU = (
    "Türkçe drone uçuş komutları: kalk, havalan, yere in, iniş yap, "
    "eve dön, bekle, dur, yüksel, alçal, ileri git, geri git, "
    "sağa git, sola git, sağa dön, sola dön, derece, yavaşla, hızlan, hızı yap, "
    "bir, iki, üç, dört, beş, on, yirmi, doksan metre."
)

print("Whisper base modeli yükleniyor (ilk seferde ~140 MB indirir)...")
ses_modeli = whisper.load_model("base")
print("Hazır!")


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
    sonuc = ses_modeli.transcribe(
        dosya, language="tr", fp16=False, initial_prompt=ipucu
    )
    return sonuc["text"].strip()


if __name__ == "__main__":
    if ses_kaydet():
        print("Whisper'ın anladığı:", yaziya_cevir())
