import csv
import os
import random
import resource
import sys
import tempfile
import time

from gurultu_filtre import wav_oku, wav_yaz, pervane_gurultusu_ekle, pervane_filtrele
from onnx_motor import tahmin_guvenli, duzelt
from ses_test import yaziya_cevir


def sinif_bul(metin):
    m = duzelt(metin)
    if any(k in m for k in ("onay", "evet", "tamam")):
        return "onay"
    if any(k in m for k in ("iptal", "hayır", "vazgeç")):
        return "iptal"
    ham, _, _ = tahmin_guvenli(metin)
    return ham.split()[0] if ham else "reddet"


def ab_tahmin_sinif(wav_dosya):
    yazi = yaziya_cevir(wav_dosya)
    if not yazi:
        return "reddet"
    m = duzelt(yazi)
    if any(k in m for k in ("onay", "evet")):
        return "onay"
    if any(k in m for k in ("iptal", "hayır", "vazgeç")):
        return "iptal"
    ham, _, _ = tahmin_guvenli(yazi)
    return ham.split()[0] if ham else "reddet"


etiket_dosya = "ses_verisi/etiketler_temiz.tsv" if os.path.exists("ses_verisi/etiketler_temiz.tsv") else "ses_verisi/etiketler.tsv"
kayitlar = []
with open(etiket_dosya, encoding="utf-8") as f:
    for satir in csv.reader(f, delimiter="\t"):
        if len(satir) >= 2 and os.path.exists(satir[0]):
            kayitlar.append((satir[0], satir[1], sinif_bul(satir[1])))

rng = random.Random(42)
rng.shuffle(kayitlar)
test_seti = kayitlar[:24]

print("=== PAKET 4: SAF NUMPY PERVANE GÜRÜLTÜ FİLTRESİ BİLİMSEL KIYASLAMA DENEYİ ===")
print(f"Test Seti         : {len(test_seti)} gerçek Türkçe ses kaydı ({etiket_dosya})")
print(f"PyTorch yüklü mü? : {'torch' in sys.modules} (Saf ONNX + NumPy)\n")

filtre_ms = []
sonuclar = {}

with tempfile.TemporaryDirectory() as tmp:
    ham_wav = os.path.join(tmp, "ham.wav")
    filtre_wav = os.path.join(tmp, "filtreli.wav")

    for ad, snr in [("Sessiz (Temiz)", None), ("Orta Gürültü (15 dB)", 15.0), ("Ağır Pervane (5 dB)", 5.0)]:
        dogru_ham, dogru_filtre = 0, 0
        for idx, (yol, metin, gercek) in enumerate(test_seti):
            ses, sr = wav_oku(yol)
            if snr is not None:
                ses = pervane_gurultusu_ekle(ses, snr_db=snr, sr=sr, seed=100 + idx)

            wav_yaz(ham_wav, ses, sr=sr)
            if ab_tahmin_sinif(ham_wav) == gercek:
                dogru_ham += 1

            t0 = time.perf_counter()
            temiz = pervane_filtrele(ses, sr=sr)
            filtre_ms.append((time.perf_counter() - t0) * 1000.0)
            wav_yaz(filtre_wav, temiz, sr=sr)
            if ab_tahmin_sinif(filtre_wav) == gercek:
                dogru_filtre += 1

        sonuclar[ad] = (dogru_ham, dogru_filtre)
        n = len(test_seti)
        fark = (dogru_filtre - dogru_ham) / n * 100.0
        isaret = "+" if fark >= 0 else ""
        print(
            f"  {ad:22s} | Filtresiz A+B: {dogru_ham:2d}/{n} (%{dogru_ham/n*100:5.1f}) "
            f"| Filtreli A+B: {dogru_filtre:2d}/{n} (%{dogru_filtre/n*100:5.1f}) | Fark: {isaret}{fark:.1f} puan"
        )

ram = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(f"\nOrt. Filtre Süresi : {sum(filtre_ms)/len(filtre_ms):.1f} ms/komut (Saf NumPy)")
print(f"Tepe RAM           : {ram:.1f} MB (PyTorch: {'torch' in sys.modules})")
