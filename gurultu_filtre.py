import time
import wave
import numpy as np


def wav_oku(dosya):
    with wave.open(dosya, "rb") as w:
        sr = w.getframerate()
        ham = w.readframes(w.getnframes())
    ses = np.frombuffer(ham, dtype=np.int16).astype(np.float32) / 32768.0
    return ses, sr


def wav_yaz(dosya, ses, sr=16000):
    temiz = np.clip(ses, -1.0, 1.0)
    int16 = (temiz * 32767.0).astype(np.int16)
    with wave.open(dosya, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(int16.tobytes())


def pervane_gurultusu_ekle(ses, snr_db, sr=16000, seed=42):
    """Gerçek dört pervaneli İHA akustik profilini (120/240/360 Hz harmonikler + rüzgar) ekler."""
    rng = np.random.default_rng(seed)
    t = np.arange(len(ses), dtype=np.float32) / sr
    motor = (
        0.55 * np.sin(2 * np.pi * 120.0 * t)
        + 0.35 * np.sin(2 * np.pi * 240.0 * t)
        + 0.20 * np.sin(2 * np.pi * 360.0 * t)
    )
    ruzgar = rng.normal(0.0, 0.35, size=len(ses)).astype(np.float32)
    gurultu = motor + ruzgar

    ses_guc = float(np.mean(ses ** 2)) + 1e-10
    gur_guc = float(np.mean(gurultu ** 2)) + 1e-10
    hedef_gur_guc = ses_guc / (10.0 ** (snr_db / 10.0))
    olcek = np.sqrt(hedef_gur_guc / gur_guc)
    return np.clip(ses + gurultu * olcek, -1.0, 1.0).astype(np.float32)


def pervane_filtrele(ses, sr=16000, kesim_hz=175.0, alfa=1.35, taban=0.18):
    """
    Saf NumPy (PyTorch/SciPy yok) 2 aşamalı pervane gürültü bastırma filtresi:
      1) Yumuşak Yüksek Geçiren Filtre (<175 Hz motor uğultusu & rüzgar basını kırar)
      2) Uyarlamalı Wiener Spektral Çıkarma (en sessiz %20 çerçeveden pervane harmoniklerini
         otomatik öğrenip konuşmayı koruyarak bastırır)
    """
    n_fft = 512
    hop = 128
    if len(ses) < n_fft:
        return ses.copy()

    pencere = (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(n_fft) / n_fft)).astype(np.float32)
    pad = n_fft
    x = np.pad(ses.astype(np.float32), (pad, pad), mode="reflect")
    n_cerceve = 1 + (len(x) - n_fft) // hop
    indeks = np.arange(n_fft)[None, :] + np.arange(n_cerceve)[:, None] * hop
    cerceveler = x[indeks] * pencere[None, :]

    spec = np.fft.rfft(cerceveler, n=n_fft, axis=1)  # (T, 257)
    guc = (spec.real ** 2 + spec.imag ** 2)
    frekanslar = np.fft.rfftfreq(n_fft, d=1.0 / sr)

    # 1) Yumuşak Yüksek Geçiren Maske
    hp = np.ones_like(frekanslar, dtype=np.float32)
    alt = frekanslar < (kesim_hz - 35.0)
    gecis = (frekanslar >= (kesim_hz - 35.0)) & (frekanslar <= (kesim_hz + 35.0))
    hp[alt] = 0.08
    hp[gecis] = 0.08 + 0.92 * 0.5 * (1.0 - np.cos(np.pi * (frekanslar[gecis] - (kesim_hz - 35.0)) / 70.0))

    # 2) Uyarlamalı Gürültü Spektrumu Tahmini (en sessiz %20 çerçeve)
    konusma_bandi = (frekanslar >= 200.0) & (frekanslar <= 4000.0)
    cerceve_enerji = np.mean(guc[:, konusma_bandi], axis=1)
    k = max(3, int(n_cerceve * 0.20))
    sessiz_idx = np.argpartition(cerceve_enerji, k)[:k]
    gurultu_psd = np.median(guc[sessiz_idx], axis=0)  # (257,)

    # Wiener benzeri yumuşak kazanç + zamansal yumuşatma (müzikal gürültüyü önler)
    kazanc = np.clip(1.0 - alfa * (gurultu_psd[None, :] / (guc + 1e-10)), taban, 1.0)
    if n_cerceve >= 3:
        kazanc_y = kazanc.copy()
        kazanc_y[1:-1] = (kazanc[:-2] + kazanc[1:-1] + kazanc[2:]) / 3.0
        kazanc = kazanc_y

    temiz_spec = spec * (kazanc * hp[None, :])
    temiz_cerceve = np.fft.irfft(temiz_spec, n=n_fft, axis=1).astype(np.float32) * pencere[None, :]

    # Overlap-Add sentezi
    cikti = np.zeros(len(x), dtype=np.float32)
    norm = np.zeros(len(x), dtype=np.float32)
    p_kare = pencere ** 2
    for i in range(n_cerceve):
        bas = i * hop
        cikti[bas:bas + n_fft] += temiz_cerceve[i]
        norm[bas:bas + n_fft] += p_kare
    cikti = cikti / np.maximum(norm, 1e-8)
    sonuc = cikti[pad:pad + len(ses)]

    # Orijinal RMS dinamiklerini koru (aşırı kırpma yapmadan)
    tepe = float(np.max(np.abs(sonuc))) + 1e-8
    if tepe > 0.95:
        sonuc = sonuc * (0.95 / tepe)
    return sonuc.astype(np.float32)


def wav_filtrele(giris_wav, cikis_wav):
    t0 = time.perf_counter()
    ses, sr = wav_oku(giris_wav)
    temiz = pervane_filtrele(ses, sr=sr)
    wav_yaz(cikis_wav, temiz, sr=sr)
    return (time.perf_counter() - t0) * 1000.0


if __name__ == "__main__":
    sr = 16000
    t = np.arange(sr * 3, dtype=np.float32) / sr
    sinyal = 0.25 * np.sin(2 * np.pi * 650.0 * t)
    gurultulu = pervane_gurultusu_ekle(sinyal, snr_db=5.0)
    t0 = time.perf_counter()
    temiz = pervane_filtrele(gurultulu, sr=sr)
    ms = (time.perf_counter() - t0) * 1000.0
    # 120 Hz motor gücü düşüşünü (dB) ölç
    f = np.fft.rfftfreq(len(gurultulu), 1.0 / sr)
    motor_band = (f >= 100) & (f <= 380)
    once = float(np.mean(np.abs(np.fft.rfft(gurultulu))[motor_band] ** 2))
    sonra = float(np.mean(np.abs(np.fft.rfft(temiz))[motor_band] ** 2))
    bastirma_db = 10.0 * np.log10((once + 1e-10) / (sonra + 1e-10))
    print(f"Saf NumPy Pervane Filtresi (3 sn ses): {ms:.1f} ms | Motor bandı bastırma: -{bastirma_db:.1f} dB")
