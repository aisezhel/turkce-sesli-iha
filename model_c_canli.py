import resource
import time
import wave
import numpy as np
import torch
import torch.nn as nn
from transformers import WhisperConfig, WhisperFeatureExtractor
from transformers.models.whisper.modeling_whisper import WhisperEncoder
from ses_test import akilli_kaydet


class ModelC(nn.Module):
    def __init__(self, sinif_sayisi):
        super().__init__()
        cfg = WhisperConfig.from_pretrained("openai/whisper-tiny")
        self.encoder = WhisperEncoder(cfg)
        d = cfg.d_model
        self.dikkat = nn.Linear(d, 1)
        self.baslik = nn.Sequential(
            nn.Dropout(0.2),
            nn.Linear(d, 128),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(128, sinif_sayisi),
        )

    def forward(self, x):
        h = self.encoder(x).last_hidden_state[:, :150, :]
        w = torch.softmax(self.dikkat(h), dim=1)
        ozet = (h * w).sum(dim=1)
        return self.baslik(ozet)


def wav_oku(dosya):
    with wave.open(dosya, "rb") as w:
        ham = w.readframes(w.getnframes())
    return np.frombuffer(ham, dtype=np.int16).astype(np.float32) / 32768.0


print("Model C (8.26M, tek model) yükleniyor...")
kayit = torch.load("model_c.pt", map_location="cpu")
SINIFLAR = kayit["siniflar"]
extractor = WhisperFeatureExtractor.from_pretrained("openai/whisper-tiny")
model = ModelC(len(SINIFLAR))
model.load_state_dict(kayit["model"])
model.eval()
print(f"Hazır! ({len(SINIFLAR)} sınıf) — Ara metin yok, doğrudan sesten komuta!\n")

while True:
    secim = input("Konuşmak için Enter'a bas (çıkmak için 'q'): ")
    if secim.strip().lower() == "q":
        break

    print("  Konuşabilirsin...")
    if not akilli_kaydet("komut_c.wav", maks_sure=3.0, bekleme_suresi=8.0, sessizlik_sn=0.7):
        print("  Ses algılanamadı.\n")
        continue

    t0 = time.perf_counter()
    ses = wav_oku("komut_c.wav")
    x = extractor(ses, sampling_rate=16000, return_tensors="pt").input_features
    with torch.no_grad():
        olasilik = torch.softmax(model(x), dim=-1)[0]
    en_iyi3 = torch.topk(olasilik, 3)
    sure_ms = (time.perf_counter() - t0) * 1000
    ram_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    print(f"  Süre: {sure_ms:.0f} ms (CPU) | Tepe RAM: {ram_mb:.1f} MB")
    for p, idx in zip(en_iyi3.values.tolist(), en_iyi3.indices.tolist()):
        print(f"    -> {SINIFLAR[idx]:12s} : %{p * 100:.1f}")
    print()
