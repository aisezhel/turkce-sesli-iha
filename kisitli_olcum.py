import json
import os
import re
import resource
import sys
import time
import wave
import numpy as np
import onnxruntime as ort

# Tek çekirdek (gömülü kart) simülasyonu için ONNX iş parçacığını 1 yap
opts = ort.SessionOptions()
opts.intra_op_num_threads = 1
opts.inter_op_num_threads = 1

# --- 1) Model B (ONNX 8-bit) ---
sozluk = json.load(open("sozluk.json", encoding="utf-8"))
harf2id = {h: i for i, h in enumerate(sozluk)}
id2harf = {i: h for h, i in harf2id.items()}
oturum_b = ort.InferenceSession("komut_modeli_int8.onnx", sess_options=opts, providers=["CPUExecutionProvider"])


def duzelt(metin):
    m = metin.replace("İ", "i").replace("I", "ı").lower()
    return re.sub(r"[^\w\s]", "", m).strip()


def tahmin_b_onnx(cumle):
    kodlar = [harf2id.get(h, 3) for h in duzelt(cumle)][:64] or [3]
    src = np.zeros((1, 64), dtype=np.int64)
    src[0, :len(kodlar)] = kodlar

    tgt = np.zeros((1, 25), dtype=np.int64)
    tgt[0, 0] = 1   # <bos>
    sonuc = []
    for adim in range(24):
        logits = oturum_b.run(None, {"src": src, "tgt": tgt})[0]
        sonraki = int(np.argmax(logits[0, adim]))
        if sonraki == 2:   # <eos>
            break
        tgt[0, adim + 1] = sonraki
        if sonraki > 3:
            sonuc.append(id2harf[sonraki])
    return "".join(sonuc)

testler = [tuple(s.strip().split("\t")) for s in open("veri/test.tsv", encoding="utf-8") if s.strip()]
t0 = time.perf_counter()
dogru = sum(tahmin_b_onnx(c) == g for c, g in testler)
ms_b = (time.perf_counter() - t0) / len(testler) * 1000
ram_b = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

print("=== TEK ÇEKİRDEK (1 CPU) + ONNX 8-BİT ÖLÇÜMÜ ===")
print(f"PyTorch yüklü mü?       : {'torch' in sys.modules}")
print(f"Model B (ONNX 8-bit)    : Doğruluk %{dogru/len(testler)*100:.1f} | Hız: {ms_b:.1f} ms/komut | Tepe RAM: {ram_b:.1f} MB")

# --- 2) Model C (ONNX 8-bit) ---
siniflar = json.load(open("siniflar.json", encoding="utf-8"))
oturum_c = ort.InferenceSession("model_c_int8.onnx", sess_options=opts, providers=["CPUExecutionProvider"])
# Örnek mel girişi ile tek çekirdek hız + RAM ölçümü
sahte_mel = np.zeros((1, 80, 3000), dtype=np.float32)
t0 = time.perf_counter()
for _ in range(5):
    oturum_c.run(None, {"input_features": sahte_mel})
ms_c = (time.perf_counter() - t0) / 5 * 1000
ram_toplam = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

print(f"Model C (ONNX 8-bit)    : Hız (1 CPU): {ms_c:.1f} ms/komut")
print(f"TOPLAM Tepe RAM (B + C) : {ram_toplam:.1f} MB  (Hocanın hedefi: <= 400 MB)")
