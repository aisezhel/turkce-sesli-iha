import collections
import math
import os
import re
import struct
import subprocess
import wave

WHISPER_BIN = os.path.expanduser("~/whisper.cpp/build/bin/whisper-cli")
WHISPER_MODEL = os.path.expanduser("~/whisper.cpp/models/ggml-small-q8_0.bin")

IPUCU = (
    "Türkçe drone uçuş komutları: kalk, havalan, yere in, iniş yap, "
    "eve dön, bekle, dur, yüksel, alçal, ileri git, geri git, "
    "sağa git, sola git, sağa dön, sola dön, derece, yavaşla, hızlan, hızı yap, "
    "bir, iki, üç, dört, beş, on, yirmi, doksan metre."
)

ORNEK_HIZI = 16000
PAKET_MS = 100
PAKET_ORNEK = ORNEK_HIZI * PAKET_MS // 1000
PAKET_BAYT = PAKET_ORNEK * 2

HALUSINASYON = ("müzik", "alkış", "kapı çalıyor", "abone ol", "altyazı")


def rms_hesapla(baytlar):
    ornekler = struct.unpack(f"<{len(baytlar)//2}h", baytlar)
    if not ornekler:
        return 0.0
    return math.sqrt(sum(x * x for x in ornekler) / len(ornekler))


def tam_oku(akis, n):
    parcalar = []
    kalan = n
    while kalan > 0:
        veri = akis.read(kalan)
        if not veri:
            break
        parcalar.append(veri)
        kalan -= len(veri)
    return b"".join(parcalar)


def akilli_kaydet(dosya="komut.wav", maks_sure=5.5, bekleme_suresi=8.0, sessizlik_sn=0.9):
    """Normal konuşma sesinde çalışır, nefes aralarında erken kesmez."""
    p = subprocess.Popen(
        ["parecord", "--format=s16le", f"--rate={ORNEK_HIZI}",
         "--channels=1", "--raw", "--latency-msec=50"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    )
    try:
        # 0.3 sn kalibrasyon — en düşük 2 paketi al ki anlık ses eşiği şişirmesin
        ornek_rms = sorted(rms_hesapla(tam_oku(p.stdout, PAKET_BAYT)) for _ in range(3))
        taban = ornek_rms[0]
        # Eşik asla çok yüksek olmasın (bağırmaya gerek yok!)
        esik = min(max(taban * 2.0, 260.0), 750.0)

        on_tampon = collections.deque(maxlen=5)  # 0.5 sn ön-tampon
        kayit = []
        konusuyor = False
        sessiz_paket = 0
        sessizlik_hedef = int(sessizlik_sn * 1000 / PAKET_MS)
        maks_paket = int(maks_sure * 1000 / PAKET_MS)
        bekleme_paket = int(bekleme_suresi * 1000 / PAKET_MS)

        for _ in range(bekleme_paket + maks_paket):
            paket = tam_oku(p.stdout, PAKET_BAYT)
            if len(paket) < PAKET_BAYT:
                break
            seviye = rms_hesapla(paket)

            if not konusuyor:
                on_tampon.append(paket)
                if seviye > esik:
                    konusuyor = True
                    kayit.extend(on_tampon)
                    print("  [Dinleniyor...]", flush=True)
                else:
                    bekleme_paket -= 1
                    if bekleme_paket <= 0:
                        return False
            else:
                kayit.append(paket)
                if seviye < esik * 0.75:
                    sessiz_paket += 1
                    # En az 0.5 sn (5 paket) konuşma + ön-tampon olmadan kesme
                    if len(kayit) >= 10 and sessiz_paket >= sessizlik_hedef:
                        break
                else:
                    sessiz_paket = 0
                if len(kayit) >= maks_paket:
                    break

        if not kayit:
            return False

        with wave.open(dosya, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(ORNEK_HIZI)
            w.writeframes(b"".join(kayit))
        return True
    finally:
        p.terminate()
        p.wait()


def yaziya_cevir(dosya="komut.wav", ipucu=IPUCU):
    sonuc = subprocess.run(
        [WHISPER_BIN, "-m", WHISPER_MODEL, "-l", "tr", "-t", "8",
         "-nt", "--prompt", ipucu, "-f", dosya],
        capture_output=True, text=True, check=True
    )
    metin = " ".join(sonuc.stdout.strip().split())
    # [MÜZİK], [KAPI ÇALIYOR], (gerilim müziği) gibi halüsinasyonları sil
    metin = re.sub(r"[\[\(].*?[\]\)]", "", metin).strip()
    if any(h in metin.lower() for h in HALUSINASYON):
        return ""
    return metin


if __name__ == "__main__":
    import time
    print("Hazır! Normal sesinle bir komut söyle (örn. '5 metre ileri git' veya 'onayla')...")
    if akilli_kaydet():
        t0 = time.perf_counter()
        metin = yaziya_cevir()
        print(f"Anladığım ({time.perf_counter()-t0:.2f} sn): {metin}")
    else:
        print("Ses algılanamadı.")
