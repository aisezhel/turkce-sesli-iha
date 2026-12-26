import json
import random
import wave
import numpy as np
import onnxruntime as ort
from transformers import WhisperFeatureExtractor
from ses_test import yaziya_cevir
from kisitli_olcum import tahmin_b_onnx

np.random.seed(42)


def metinden_sinif(c):
    m = c.lower()
    if any(k in m for k in ("çıkma", "motoru", "kahve")): return "reddet"
    if any(k in m for k in ("eve", "başlangıca")):        return "eve_don"
    if any(k in m for k in ("aşağı", "alçal")):           return "alcal"
    if any(k in m for k in ("yukarı", "yüksel")):         return "yuksel"
    if "ileri" in m:                                       return "git_ileri"
    if "geri" in m:                                        return "git_geri"
    if "sağa git" in m:                                    return "git_sag"
    if any(k in m for k in ("sola git", "sola kay")):     return "git_sol"
    if "dön" in m:                                         return "don"
    if any(k in m for k in ("yavaş", "hız")):             return "hiz"
    if any(k in m for k in ("onayla", "evet")):           return "onay"
    if any(k in m for k in ("iptal", "hayır")):           return "iptal"
    if any(k in m for k in ("dur", "bekle", "sabit")):    return "bekle"
    if "kalk" in m:                                        return "kalk"
    if any(k in m for k in ("in", "kon")):                return "in"
    return "reddet"


def b_cikti_to_sinif(b_cikti, metin):
    m = metin.lower()
    if any(k in m for k in ("onay", "evet")):   return "onay"
    if any(k in m for k in ("iptal", "hayır")): return "iptal"
    t = b_cikti.split()
    if not t: return "reddet"
    if t[0] == "git" and len(t) >= 2: return f"git_{t[1]}"
    return t[0]


def wav_oku(dosya):
    with wave.open(dosya, "rb") as w:
        ham = w.readframes(w.getnframes())
    return np.frombuffer(ham, dtype=np.int16).astype(np.float32) / 32768.0


def wav_yaz(dosya, ses):
    pcm = (np.clip(ses, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(dosya, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(pcm.tobytes())


def pervane_gurultusu_ekle(ses, snr_db):
    t = np.arange(len(ses), dtype=np.float32) / 16000.0
    motor = (0.5 * np.sin(2 * np.pi * 120 * t)
             + 0.3 * np.sin(2 * np.pi * 240 * t)
             + 0.2 * np.sin(2 * np.pi * 360 * t))
    ruzgar = np.random.normal(0, 0.5, size=len(ses)).astype(np.float32)
    gurultu = (motor + ruzgar).astype(np.float32)
    s_guc = np.mean(ses ** 2) + 1e-9
    g_guc = np.mean(gurultu ** 2) + 1e-9
    olcek = np.sqrt((s_guc / (10 ** (snr_db / 10.0))) / g_guc)
    return np.clip(ses + gurultu * olcek, -1.0, 1.0).astype(np.float32)


# Model C'nin eğitimde hiç görmediği 24 test ses kaydı (aynı seed=42)
satirlar = [tuple(s.strip().split("\t")) for s in open("ses_verisi/etiketler_temiz.tsv", encoding="utf-8") if s.strip()]
satirlar = [(d, m, metinden_sinif(m)) for d, m in satirlar]
random.seed(42)
random.shuffle(satirlar)
test_ses = satirlar[int(len(satirlar) * 0.8):]

siniflar = json.load(open("siniflar.json", encoding="utf-8"))
extractor = WhisperFeatureExtractor.from_pretrained("openai/whisper-tiny")
oturum_c = ort.InferenceSession("model_c_int8.onnx", providers=["CPUExecutionProvider"])

print(f"\n=== PERVANE & RÜZGAR GÜRÜLTÜSÜ DAYANIKLILIK TESTİ ({len(test_ses)} test kaydı) ===")
print(f"{'Ortam':22s} | {'A+B (whisper.cpp+B)':>20s} | {'Model C (ONNX 8-bit)':>20s}")
print("-" * 68)

for ad, snr in [("Sessiz (Temiz)", None), ("Orta Gürültü (15 dB)", 15), ("Ağır Gürültü (5 dB)", 5)]:
    dogru_ab, dogru_c = 0, 0
    for dosya, _, gercek in test_ses:
        ses = wav_oku(dosya)
        if snr is not None:
            ses = pervane_gurultusu_ekle(ses, snr)
        wav_yaz("gecici_test.wav", ses)

        # 1) İki aşamalı (A + B)
        yazi = yaziya_cevir("gecici_test.wav")
        b_out = tahmin_b_onnx(yazi) if yazi else "reddet"
        if b_cikti_to_sinif(b_out, yazi) == gercek:
            dogru_ab += 1

        # 2) Tek modelli (Model C ONNX 8-bit)
        x = extractor(ses, sampling_rate=16000, return_tensors="np").input_features
        idx = int(np.argmax(oturum_c.run(None, {"input_features": x})[0][0]))
        if siniflar[idx] == gercek:
            dogru_c += 1

    print(f"{ad:22s} | %{dogru_ab/len(test_ses)*100:5.1f} ({dogru_ab:2d}/{len(test_ses)})       | %{dogru_c/len(test_ses)*100:5.1f} ({dogru_c:2d}/{len(test_ses)})")
