import csv
import os
import random
import resource
import sys
import tempfile
import time

from gurultu_filtre import wav_oku, wav_yaz, pervane_gurultusu_ekle, pervane_filtrele, uyarlamali_filtrele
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

print("=== UYARLAMALI SNR PERVANE GÜRÜLTÜ KAPISI BİLİMSEL KIYASLAMA DENEYİ ===")
print(f"Test Seti         : {len(test_seti)} gerçek Türkçe ses kaydı ({etiket_dosya})")
print(f"PyTorch yüklü mü? : {'torch' in sys.modules} (Saf ONNX + NumPy)\n")

filtre_ms = []

with tempfile.TemporaryDirectory() as tmp:
    ham_wav = os.path.join(tmp, "ham.wav")
    sabit_wav = os.path.join(tmp, "sabit.wav")
    uyar_wav = os.path.join(tmp, "uyar.wav")

    for ad, snr in [("Sessiz (Temiz)", None), ("Orta Gürültü (15 dB)", 15.0), ("Ağır Pervane (5 dB)", 5.0)]:
        d_ham, d_sabit, d_uyar, acilan = 0, 0, 0, 0
        snr_liste = []
        for idx, (yol, metin, gercek) in enumerate(test_seti):
            ses, sr = wav_oku(yol)
            if snr is not None:
                ses = pervane_gurultusu_ekle(ses, snr_db=snr, sr=sr, seed=100 + idx)

            wav_yaz(ham_wav, ses, sr=sr)
            tahmin_ham = ab_tahmin_sinif(ham_wav)
            if tahmin_ham == gercek:
                d_ham += 1

            sabit_temiz = pervane_filtrele(ses, sr=sr)
            wav_yaz(sabit_wav, sabit_temiz, sr=sr)
            tahmin_sabit = ab_tahmin_sinif(sabit_wav)
            if tahmin_sabit == gercek:
                d_sabit += 1

            t0 = time.perf_counter()
            uyar_ses, uygulandi, analiz = uyarlamali_filtrele(ses, sr=sr)
            filtre_ms.append((time.perf_counter() - t0) * 1000.0)
            snr_liste.append(analiz["snr_db"])
            if uygulandi:
                acilan += 1
                wav_yaz(uyar_wav, uyar_ses, sr=sr)
                tahmin_uyar = tahmin_sabit
            else:
                tahmin_uyar = tahmin_ham
            if tahmin_uyar == gercek:
                d_uyar += 1

        n = len(test_seti)
        fark = (d_uyar - d_ham) / n * 100.0
        isaret = "+" if fark >= 0 else ""
        ort_snr = sum(snr_liste) / len(snr_liste)
        print(
            f"  {ad:22s} | Filtresiz: {d_ham:2d}/{n} (%{d_ham/n*100:5.1f}) "
            f"| Sabit: {d_sabit:2d}/{n} (%{d_sabit/n*100:5.1f}) "
            f"| Uyarlamalı SNR: {d_uyar:2d}/{n} (%{d_uyar/n*100:5.1f}, {isaret}{fark:.1f}p | Kapı: {acilan}/{n}, ort {ort_snr:.1f} dB)"
        )

ram = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(f"\nOrt. Uyarlamalı Kapı Süresi : {sum(filtre_ms)/len(filtre_ms):.1f} ms/komut (Saf NumPy)")
print(f"Tepe RAM                    : {ram:.1f} MB (PyTorch: {'torch' in sys.modules})")
