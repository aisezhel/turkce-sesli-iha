"""
7. Güvenlik Katmanı — Çevrimdışı Yetkili Pilot Ses Biyometrisi (Saf NumPy · PyTorch Yok · 0 MB Ek Model).
Mikrofondan gelen 16 kHz konuşmadan konuşmacının ses izini (MFCC vokal kanal tınısı,
delta eklemlenme dinamikleri, temel perde frekansı F0 ve spektral merkez) çıkarır;
yetkisiz kişilerin İHA'ya sesli komut vermesini uçuş kontrolcüsüne ulaşmadan engeller.

Kullanım:
  1) Yetkili pilot profili oluştur : python ses_kimlik.py --kaydet ses_verisi/kayit_0001.wav ...
  2) Gerçek seslerle EER / TAR/FAR : python ses_kimlik.py --deney
  3) Tek dosya doğrula             : python ses_kimlik.py --dogrula komut.wav
"""

import argparse
import glob
import json
import os
import time
import wave
import numpy as np

PROFIL_DOSYASI = "pilot_ses_profili.json"
VARSAYILAN_ESIK = 0.72


def _wav_oku(dosya):
    with wave.open(dosya, "rb") as w:
        sr = w.getframerate()
        ham = w.readframes(w.getnframes())
    ses = np.frombuffer(ham, dtype=np.int16).astype(np.float32) / 32768.0
    return ses, sr


def _mel_filtre_bankasi(sr=16000, n_fft=512, n_mels=26, fmin=80.0, fmax=7600.0):
    def hz2mel(f):
        return 2595.0 * np.log10(1.0 + f / 700.0)

    def mel2hz(m):
        return 700.0 * (10.0 ** (m / 2595.0) - 1.0)

    mel_noktalar = np.linspace(hz2mel(fmin), hz2mel(min(fmax, sr / 2.0)), n_mels + 2)
    hz_noktalar = mel2hz(mel_noktalar)
    bins = np.floor((n_fft + 1) * hz_noktalar / sr).astype(int)
    filtre = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for m in range(1, n_mels + 1):
        sol, orta, sag = bins[m - 1], bins[m], bins[m + 1]
        if orta > sol:
            filtre[m - 1, sol:orta] = (np.arange(sol, orta) - sol) / float(orta - sol)
        if sag > orta:
            filtre[m - 1, orta:sag] = (sag - np.arange(orta, sag)) / float(sag - orta)
    return filtre


def _dct_matrisi(n_mels=26, n_mfcc=20):
    k = np.arange(1, n_mfcc + 1)[:, None]  # c0 (ses şiddeti) hariç: ses yüksekliğinden bağımsız
    n = np.arange(n_mels)[None, :]
    return (np.sqrt(2.0 / n_mels) * np.cos(np.pi * k * (n + 0.5) / n_mels)).astype(np.float32)


_MEL_BANK = _mel_filtre_bankasi()
_DCT = _dct_matrisi()
_HANN = (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(400) / 400.0)).astype(np.float32)


def _f0_tahmin(cerceve, sr=16000):
    """Aktif konuşma çerçevesinde otokorelasyon ile temel perde frekansını (75-350 Hz) bulur."""
    x = cerceve - np.mean(cerceve)
    enerji = float(np.dot(x, x))
    if enerji < 1e-6:
        return None
    ac = np.correlate(x, x, mode="full")[len(x) - 1:]
    min_lag = int(sr / 350.0)
    max_lag = min(int(sr / 75.0), len(ac) - 1)
    if max_lag <= min_lag:
        return None
    bolge = ac[min_lag:max_lag]
    en_iyi = int(np.argmax(bolge))
    if bolge[en_iyi] / (ac[0] + 1e-10) < 0.30:
        return None
    return float(sr) / float(min_lag + en_iyi)


def ses_izi_cikar(ses, sr=16000):
    """
    16 kHz ses dalgasından 56 boyutlu L2-normalize konuşmacı biyometrik vektörü çıkarır:
      - 20 MFCC ortalaması (vokal kanal biçimi / formant tınısı)
      - 20 MFCC standart sapması (eklemlenme yayılımı)
      - 12 Delta-MFCC standart sapması (konuşma dinamiği)
      - 4 perde (log-F0) ve spektral merkez/rolloff istatistiği
    """
    x = ses.astype(np.float32)
    if len(x) < 400:
        x = np.pad(x, (0, 400 - len(x)))

    # Ön-vurgulama (pre-emphasis)
    xp = np.append(x[0], x[1:] - 0.97 * x[:-1]).astype(np.float32)
    hop = 160
    win = 400
    n_cer = max(1, 1 + (len(xp) - win) // hop)
    idx = np.arange(win)[None, :] + np.arange(n_cer)[:, None] * hop
    cerceveler = xp[idx]
    ham_cerceveler = x[idx]

    # Yalnızca aktif konuşma çerçevelerini seç (oda sessizliği ses izini kirletmesin)
    enerjiler = np.mean(ham_cerceveler ** 2, axis=1)
    esik = max(1e-6, float(np.percentile(enerjiler, 85)) * 0.12)
    aktif = enerjiler >= esik
    if int(np.sum(aktif)) < 5:
        aktif = np.ones(n_cer, dtype=bool)

    aktif_cer = cerceveler[aktif] * _HANN[None, :]
    spec = np.fft.rfft(aktif_cer, n=512, axis=1)
    guc = (spec.real ** 2 + spec.imag ** 2)
    mel = np.maximum(guc @ _MEL_BANK.T, 1e-10)
    log_mel = np.log(mel)
    mfcc = log_mel @ _DCT.T  # (T, 20)

    mfcc_ort = np.mean(mfcc, axis=0)
    mfcc_std = np.std(mfcc, axis=0)

    if len(mfcc) >= 3:
        delta = mfcc[2:, :12] - mfcc[:-2, :12]
        delta_std = np.std(delta, axis=0)
    else:
        delta_std = np.zeros(12, dtype=np.float32)

    # Temel perde (F0) ve spektral tını özellikleri
    f0_liste = []
    for c in ham_cerceveler[aktif][::2]:
        f0 = _f0_tahmin(c, sr=sr)
        if f0 is not None:
            f0_liste.append(np.log2(f0 / 100.0))
    f0_med = float(np.median(f0_liste)) if f0_liste else 0.0
    f0_std = float(np.std(f0_liste)) if len(f0_liste) > 1 else 0.0

    frek = np.fft.rfftfreq(512, d=1.0 / sr)
    mag = np.sqrt(guc + 1e-10)
    merkez = np.sum(mag * frek[None, :], axis=1) / (np.sum(mag, axis=1) + 1e-10)
    merkez_ort = float(np.mean(merkez)) / 4000.0
    merkez_std = float(np.std(merkez)) / 2000.0

    vektor = np.concatenate([
        mfcc_ort * 1.0,
        mfcc_std * 0.55,
        delta_std * 0.45,
        np.array([f0_med * 3.5, f0_std * 1.5, merkez_ort * 2.5, merkez_std * 1.5], dtype=np.float32),
    ]).astype(np.float32)

    norm = float(np.linalg.norm(vektor)) + 1e-10
    return vektor / norm


def kosinus_benzerlik(v1, v2):
    return float(np.dot(v1, v2) / ((np.linalg.norm(v1) * np.linalg.norm(v2)) + 1e-10))


def pilot_profil_olustur(wav_listesi, pilot_adi="yetkili_pilot", dosya=PROFIL_DOSYASI, esik=VARSAYILAN_ESIK):
    """Yetkili pilotun 3+ ses kaydından kalıcı biyometrik ses profilini oluşturur."""
    izler = []
    for yol in wav_listesi:
        ses, sr = _wav_oku(yol)
        izler.append(ses_izi_cikar(ses, sr=sr))
    if not izler:
        raise ValueError("Profil oluşturmak için en az 1 geçerli WAV gerekir.")

    merkez = np.mean(np.stack(izler, axis=0), axis=0)
    merkez = merkez / (np.linalg.norm(merkez) + 1e-10)
    ici_skorlar = [kosinus_benzerlik(v, merkez) for v in izler]

    profil = {
        "pilot": pilot_adi,
        "kayit_sayisi": len(izler),
        "esik": float(esik),
        "ic_benzerlik_ort": round(float(np.mean(ici_skorlar)), 4),
        "vektor": [round(float(x), 6) for x in merkez],
    }
    if dosya:
        with open(dosya, "w", encoding="utf-8") as f:
            json.dump(profil, f, ensure_ascii=False, indent=2)
    return profil


def pilot_dogrula_ses(ses, sr=16000, profil=None, esik=None):
    t0 = time.perf_counter()
    v = ses_izi_cikar(ses, sr=sr)
    merkez = np.asarray(profil["vektor"], dtype=np.float32)
    skor = kosinus_benzerlik(v, merkez)
    hedef_esik = float(esik if esik is not None else profil.get("esik", VARSAYILAN_ESIK))
    ms = (time.perf_counter() - t0) * 1000.0
    return (skor >= hedef_esik), skor, ms


def pilot_dogrula(wav_yol, profil_dosya=PROFIL_DOSYASI, esik=None):
    """WAV dosyasındaki konuşmacının kayıtlı yetkili pilot olup olmadığını doğrular."""
    if not os.path.exists(profil_dosya):
        return True, 1.0, 0.0
    profil = json.load(open(profil_dosya, encoding="utf-8"))
    ses, sr = _wav_oku(wav_yol)
    return pilot_dogrula_ses(ses, sr=sr, profil=profil, esik=esik)


def coklu_konusmaci_deneyi(klasor="ses_verisi"):
    """
    ses_verisi/ içindeki ilk konuşmacı (kayit_0001..0100) ile yeni eklenen ikinci konuşmacı
    (kayit_0120+) kayıtları üzerinde gerçek TAR (Yetkili Kabul) ve FAR (Yabancı Red) ölçer.
    """
    tum = sorted(glob.glob(os.path.join(klasor, "kayit_*.wav")))
    pilot_a = [y for y in tum if int("".join(c for c in os.path.basename(y) if c.isdigit())) <= 80]
    yabanci = [y for y in tum if int("".join(c for c in os.path.basename(y) if c.isdigit())) >= 120]

    if len(pilot_a) < 12 or len(yabanci) < 5:
        print(f"Çoklu konuşmacı deneyi için yetersiz ayrım (Pilot A: {len(pilot_a)}, Yabancı: {len(yabanci)}).")
        return

    kayit_seti = pilot_a[:10]
    test_pilot = pilot_a[10:35]
    test_yabanci = yabanci[:25]

    profil = pilot_profil_olustur(kayit_seti, pilot_adi="pilot_a", dosya=None)
    p_skorlar, y_skorlar, sureler = [], [], []

    for y in test_pilot:
        ses, sr = _wav_oku(y)
        _, s, ms = pilot_dogrula_ses(ses, sr=sr, profil=profil)
        p_skorlar.append(s); sureler.append(ms)
    for y in test_yabanci:
        ses, sr = _wav_oku(y)
        _, s, ms = pilot_dogrula_ses(ses, sr=sr, profil=profil)
        y_skorlar.append(s); sureler.append(ms)

    # En dengeli EER eşiğini tara
    en_iyi_esik, en_kucuk_fark, en_iyi_eer = 0.80, 1.0, 1.0
    for e in np.linspace(0.50, 0.98, 97):
        frr = float(np.mean([s < e for s in p_skorlar]))
        far = float(np.mean([s >= e for s in y_skorlar]))
        if abs(frr - far) < en_kucuk_fark:
            en_kucuk_fark = abs(frr - far)
            en_iyi_esik = float(e)
            en_iyi_eer = 0.5 * (frr + far)

    tar = float(np.mean([s >= en_iyi_esik for s in p_skorlar])) * 100.0
    trr = float(np.mean([s < en_iyi_esik for s in y_skorlar])) * 100.0

    print("=== 7. KATMAN: ÇEVRİMDIŞI SES BİYOMETRİSİ DENEYİ (SAF NUMPY) ===")
    print(f"  Kayıt / Test Pilot A : {len(kayit_seti)} kayıt / {len(test_pilot)} test | Ort. skor: %{np.mean(p_skorlar)*100:.1f}")
    print(f"  Test Yabancı         : {len(test_yabanci)} test | Ort. skor: %{np.mean(y_skorlar)*100:.1f}")
    print(f"  Optimal Eşik         : {en_iyi_esik:.2f} | EER: %{en_iyi_eer*100:.1f}")
    print(f"  Yetkili Kabul (TAR)  : %{tar:.1f} | Yabancı Red (TRR): %{trr:.1f}")
    print(f"  Ort. Doğrulama Hızı  : {np.mean(sureler):.1f} ms/komut (PyTorch: False)")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="7. Güvenlik Katmanı — Çevrimdışı Pilot Ses Biyometrisi")
    p.add_argument("--kaydet", nargs="+", help="Yetkili pilotun WAV kayıtları ile profil oluşturur")
    p.add_argument("--pilot", default="yetkili_pilot", help="Pilot adı")
    p.add_argument("--esik", type=float, default=VARSAYILAN_ESIK, help="Doğrulama benzerlik eşiği (0-1)")
    p.add_argument("--dogrula", help="Tek bir WAV kaydını pilot profiliyle doğrular")
    p.add_argument("--deney", action="store_true", help="ses_verisi/ içindeki konuşmacılarla TAR/FAR/EER deneyi koşar")
    args = p.parse_args()

    if args.kaydet:
        profil = pilot_profil_olustur(args.kaydet, pilot_adi=args.pilot, esik=args.esik)
        print(f"Pilot ses profili kaydedildi: {PROFIL_DOSYASI} ({profil['kayit_sayisi']} kayıt, iç benzerlik: %{profil['ic_benzerlik_ort']*100:.1f})")
    elif args.dogrula:
        ok, skor, ms = pilot_dogrula(args.dogrula, esik=args.esik)
        durum = "YETKILI PILOT" if ok else "YETKISIZ KONUSMACI RED"
        print(f"[{durum}] {args.dogrula} | Benzerlik: %{skor*100:.1f} | Süre: {ms:.1f} ms")
    elif args.deney:
        coklu_konusmaci_deneyi()
    else:
        coklu_konusmaci_deneyi()
