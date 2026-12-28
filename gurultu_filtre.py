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


def ortam_snr_analiz(ses, sr=16000):
    """
    Kayıt içindeki en sessiz %5 taban (~100 ms) ve aktif konuşma (%80) çerçevelerinden
    kör SNR (dB), taban gürültü RMS değeri ve 100-380 Hz pervane motor bandı oranını tahmin eder.
    """
    n_fft = 512
    hop = 128
    x = ses.astype(np.float32)
    if len(x) < n_fft * 2:
        return {"snr_db": 40.0, "taban_rms": 0.0, "motor_orani": 0.0}

    n_cerceve = 1 + (len(x) - n_fft) // hop
    indeks = np.arange(n_fft)[None, :] + np.arange(n_cerceve)[:, None] * hop
    cerceveler = x[indeks]
    cerceve_guc = np.mean(cerceveler ** 2, axis=1)

    p05 = float(np.percentile(cerceve_guc, 5))
    p80 = float(np.percentile(cerceve_guc, 80))
    taban_rms = float(np.sqrt(max(p05, 0.0)))
    sinyal_guc = max(p80 - p05, 1e-10)
    snr_db = float(10.0 * np.log10(sinyal_guc / max(p05, 1e-10)))

    # En sessiz %10 çerçevede 100-380 Hz motor bandı enerji payı
    k = max(3, int(n_cerceve * 0.10))
    sessiz_idx = np.argpartition(cerceve_guc, k)[:k]
    pencere = (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(n_fft) / n_fft)).astype(np.float32)
    spec = np.fft.rfft(cerceveler[sessiz_idx] * pencere[None, :], n=n_fft, axis=1)
    psd = np.mean(spec.real ** 2 + spec.imag ** 2, axis=0)
    f = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    motor_b = (f >= 100.0) & (f <= 380.0)
    toplam_b = (f >= 80.0) & (f <= 4000.0)
    motor_orani = float(np.sum(psd[motor_b]) / (np.sum(psd[toplam_b]) + 1e-10))

    return {
        "snr_db": round(snr_db, 1),
        "taban_rms": round(taban_rms, 5),
        "motor_orani": round(motor_orani, 3),
    }


def pervane_filtrele(ses, sr=16000, kesim_hz=175.0, alfa=1.35, taban=0.18):
    """
    Saf NumPy (PyTorch/SciPy yok) 2 aşamalı pervane gürültü bastırma filtresi:
      1) Yumuşak Yüksek Geçiren Filtre (<175 Hz motor uğultusu ve rüzgar basını kırar)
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

    spec = np.fft.rfft(cerceveler, n=n_fft, axis=1)
    guc = (spec.real ** 2 + spec.imag ** 2)
    frekanslar = np.fft.rfftfreq(n_fft, d=1.0 / sr)

    hp = np.ones_like(frekanslar, dtype=np.float32)
    alt = frekanslar < (kesim_hz - 35.0)
    gecis = (frekanslar >= (kesim_hz - 35.0)) & (frekanslar <= (kesim_hz + 35.0))
    hp[alt] = 0.08
    hp[gecis] = 0.08 + 0.92 * 0.5 * (1.0 - np.cos(np.pi * (frekanslar[gecis] - (kesim_hz - 35.0)) / 70.0))

    konusma_bandi = (frekanslar >= 200.0) & (frekanslar <= 4000.0)
    cerceve_enerji = np.mean(guc[:, konusma_bandi], axis=1)
    k = max(3, int(n_cerceve * 0.20))
    sessiz_idx = np.argpartition(cerceve_enerji, k)[:k]
    gurultu_psd = np.median(guc[sessiz_idx], axis=0)

    kazanc = np.clip(1.0 - alfa * (gurultu_psd[None, :] / (guc + 1e-10)), taban, 1.0)
    if n_cerceve >= 3:
        kazanc_y = kazanc.copy()
        kazanc_y[1:-1] = (kazanc[:-2] + kazanc[1:-1] + kazanc[2:]) / 3.0
        kazanc = kazanc_y

    temiz_spec = spec * (kazanc * hp[None, :])
    temiz_cerceve = np.fft.irfft(temiz_spec, n=n_fft, axis=1).astype(np.float32) * pencere[None, :]

    cikti = np.zeros(len(x), dtype=np.float32)
    norm = np.zeros(len(x), dtype=np.float32)
    p_kare = pencere ** 2
    for i in range(n_cerceve):
        bas = i * hop
        cikti[bas:bas + n_fft] += temiz_cerceve[i]
        norm[bas:bas + n_fft] += p_kare
    cikti = cikti / np.maximum(norm, 1e-8)
    sonuc = cikti[pad:pad + len(ses)]

    tepe = float(np.max(np.abs(sonuc))) + 1e-8
    if tepe > 0.95:
        sonuc = sonuc * (0.95 / tepe)
    return sonuc.astype(np.float32)


def uyarlamali_filtrele(ses, sr=16000, snr_esik_db=15.0, taban_rms_esik=0.002):
    """
    Ses Seviyesinden Bağımsız Uyarlamalı Kör SNR Akustik Kapısı:
      - En sessiz %5 taban ile aktif konuşma (%80) arasındaki fark >= 15.0 dB ise
        ortam temiz kabul edilir ve sese dokunulmaz (sıfır bozulma).
      - Sürekli pervane / rüzgar gürültüsü algılandığında (SNR < 15.0 dB ve taban RMS >= 0.002)
        2 aşamalı spektral pervane filtresi otomatik devreye girer.
    Döner: (sonuc_ses, uygulandi_mi, analiz_sozluk)
    """
    analiz = ortam_snr_analiz(ses, sr=sr)
    if analiz["snr_db"] < snr_esik_db and analiz["taban_rms"] >= taban_rms_esik:
        return pervane_filtrele(ses, sr=sr), True, analiz
    return ses.astype(np.float32, copy=True), False, analiz


def wav_filtrele(giris_wav, cikis_wav):
    t0 = time.perf_counter()
    ses, sr = wav_oku(giris_wav)
    temiz = pervane_filtrele(ses, sr=sr)
    wav_yaz(cikis_wav, temiz, sr=sr)
    return (time.perf_counter() - t0) * 1000.0


def wav_uyarlamali_filtrele(giris_wav, cikis_wav=None):
    """WAV dosyasını uyarlamalı SNR kapısından geçirir. (uygulandi_mi, analiz, sure_ms) döner."""
    t0 = time.perf_counter()
    ses, sr = wav_oku(giris_wav)
    sonuc, uygulandi, analiz = uyarlamali_filtrele(ses, sr=sr)
    hedef = cikis_wav or giris_wav
    if uygulandi or hedef != giris_wav:
        wav_yaz(hedef, sonuc, sr=sr)
    return uygulandi, analiz, (time.perf_counter() - t0) * 1000.0


if __name__ == "__main__":
    sr = 16000
    t = np.arange(sr * 3, dtype=np.float32) / sr
    # 0.8 sn sessizlik + 1.6 sn temiz konuşma benzeri sinyal + 0.6 sn sessizlik
    zarf = np.zeros_like(t)
    zarf[int(sr * 0.8):int(sr * 2.4)] = 1.0
    sinyal = (0.25 * np.sin(2 * np.pi * 650.0 * t) * zarf).astype(np.float32)
    gurultulu = pervane_gurultusu_ekle(sinyal, snr_db=5.0)

    _, acik_temiz, a_temiz = uyarlamali_filtrele(sinyal, sr=sr)
    t0 = time.perf_counter()
    temiz, acik_gur, a_gur = uyarlamali_filtrele(gurultulu, sr=sr)
    ms = (time.perf_counter() - t0) * 1000.0

    f = np.fft.rfftfreq(len(gurultulu), 1.0 / sr)
    motor_band = (f >= 100) & (f <= 380)
    once = float(np.mean(np.abs(np.fft.rfft(gurultulu))[motor_band] ** 2))
    sonra = float(np.mean(np.abs(np.fft.rfft(temiz))[motor_band] ** 2))
    bastirma_db = 10.0 * np.log10((once + 1e-10) / (sonra + 1e-10))
    print(f"Temiz ortam kapı kararı    : Filtre={'ACIK' if acik_temiz else 'KAPALI (BYPASS)'} | {a_temiz}")
    print(f"5 dB pervane kapı kararı   : Filtre={'ACIK' if acik_gur else 'KAPALI (BYPASS)'} | {a_gur}")
    print(f"Saf NumPy Pervane Filtresi : {ms:.1f} ms | Motor bandı bastırma: -{bastirma_db:.1f} dB")
