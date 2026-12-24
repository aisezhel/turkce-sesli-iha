import os
import time
import resource
from model_komut import tahmin, ayristir
from komut import dogrula


def oku(ad):
    satirlar = []
    for s in open(ad, encoding="utf-8"):
        s = s.rstrip("\n")
        if s:
            c, o = s.split("\t")
            satirlar.append((c.strip(), o.strip()))
    return satirlar


def degerlendir(ad):
    ornekler = oku(ad)
    dogru = 0
    reddet_toplam = 0
    yanlis_kabul = 0
    t0 = time.perf_counter()

    for c, gercek in ornekler:
        t = tahmin(c)
        if t == gercek:
            dogru += 1
        if gercek == "reddet":
            reddet_toplam += 1
            komut, _ = ayristir(t)
            if komut is not None:
                yanlis_kabul += 1

    sure = time.perf_counter() - t0
    ort_ms = (sure / len(ornekler)) * 1000
    yk_oran = (yanlis_kabul / reddet_toplam * 100) if reddet_toplam else 0
    print(f"--- {ad} ({len(ornekler)} örnek) ---")
    print(f"  Tam eşleşme doğruluğu : %{dogru / len(ornekler) * 100:.1f} ({dogru}/{len(ornekler)})")
    print(f"  Yanlış kabul oranı    : %{yk_oran:.1f} ({yanlis_kabul}/{reddet_toplam})")
    print(f"  Transformer hızı      : {ort_ms:.1f} ms / komut")


print("=== 1. SADECE KÜÇÜK TRANSFORMER ===")
degerlendir("veri/test.tsv")
degerlendir("veri/elle_test_son.tsv")
ram_sadece_tr = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(f"Tepe RAM (sadece Transformer + PyTorch): {ram_sadece_tr:.1f} MB\n")

print("=== 2. UÇTAN UCA (WHISPER + TRANSFORMER + GÜVENLİK) ===")
if os.path.exists("komut.wav"):
    from ses_test import yaziya_cevir
    t0 = time.perf_counter()
    metin = yaziya_cevir("komut.wav")
    t1 = time.perf_counter()
    ham = tahmin(metin)
    komut, _ = ayristir(ham)
    if komut:
        dogrula(komut, 10)
    t2 = time.perf_counter()
    ram_toplam = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    print(f"  Örnek ses -> yazı     : {metin!r} -> {ham!r}")
    print(f"  Whisper süresi        : {t1 - t0:.2f} sn")
    print(f"  Transformer + Güvenlik: {(t2 - t1) * 1000:.1f} ms")
    print(f"  TOPLAM gecikme        : {t2 - t0:.2f} sn")
    print(f"  Tepe RAM (toplam)     : {ram_toplam:.1f} MB")
else:
    print("komut.wav bulunamadı, önce bir kez ses_test.py çalıştır.")
