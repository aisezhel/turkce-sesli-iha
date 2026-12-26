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


print("Model C (8.26M) yükleniyor...")
_kayit = torch.load("model_c.pt", map_location="cpu")
SINIFLAR = _kayit["siniflar"]
_extractor = WhisperFeatureExtractor.from_pretrained("openai/whisper-tiny")
_model = ModelC(len(SINIFLAR))
_model.load_state_dict(_kayit["model"])
_model.eval()
print("Model C hazır!")


@torch.no_grad()
def ses_tahmin_c(dosya):
    """Ses dosyasından doğrudan (sinif, guven, sure_ms) döner."""
    t0 = time.perf_counter()
    ses = wav_oku(dosya)
    x = _extractor(ses, sampling_rate=16000, return_tensors="pt").input_features
    olasilik = torch.softmax(_model(x), dim=-1)[0]
    guven, idx = olasilik.max(dim=-1)
    sure_ms = (time.perf_counter() - t0) * 1000
    return SINIFLAR[idx.item()], guven.item(), sure_ms


if __name__ == "__main__":
    while True:
        secim = input("\nKonuşmak için Enter'a bas (çıkmak için 'q'): ")
        if secim.strip().lower() == "q":
            break
        print("  Konuşabilirsin...")
        if akilli_kaydet("komut_c.wav", maks_sure=3.0, bekleme_suresi=8.0, sessizlik_sn=0.7):
            s, g, ms = ses_tahmin_c("komut_c.wav")
            print(f"  Tahmin: {s} (%{g*100:.1f}) | Süre: {ms:.0f} ms")
