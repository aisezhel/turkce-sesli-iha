import json
import re
import resource
import sys
import time
import numpy as np
import onnxruntime as ort

_BIR = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9}
_ON = {"on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50, "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90}
_BIRIM = {"metre", "metreye", "metrelik", "m", "derece", "saniye", "saniyede", "kadar", "buçuk"}

opts = ort.SessionOptions()
opts.intra_op_num_threads = 1
opts.inter_op_num_threads = 1

sozluk = json.load(open("sozluk.json", encoding="utf-8"))
harf2id = {h: i for i, h in enumerate(sozluk)}
id2harf = {i: h for h, i in harf2id.items()}
oturum_b = ort.InferenceSession("komut_modeli_int8.onnx", sess_options=opts, providers=["CPUExecutionProvider"])


def duzelt(metin):
    m = metin.replace("İ", "i").replace("I", "ı").lower()
    m = re.sub(r"[^\w\s.]", " ", m)
    kelimeler = m.split()
    cikti, i = [], 0
    while i < len(kelimeler):
        k = kelimeler[i]
        if k == "bir" and (i + 1 >= len(kelimeler) or kelimeler[i + 1] not in _BIRIM):
            cikti.append(k); i += 1; continue
        if k in _BIR or k in _ON or k == "yüz":
            toplam, aktif, j = 0, 0, i
            while j < len(kelimeler):
                w = kelimeler[j]
                if w == "yüz":
                    toplam += (aktif if aktif else 1) * 100; aktif = 0; j += 1
                elif w in _ON:
                    aktif += _ON[w]; j += 1
                elif w in _BIR:
                    aktif += _BIR[w]; j += 1
                else:
                    break
            toplam += aktif
            if j < len(kelimeler) and kelimeler[j] == "buçuk":
                cikti.append(f"{toplam}.5"); j += 1
            else:
                cikti.append(str(toplam))
            i = j
        else:
            cikti.append(k); i += 1
    return " ".join(cikti).strip()


def tahmin_b_onnx(cumle):
    kodlar = [harf2id.get(h, 3) for h in duzelt(cumle)][:64] or [3]
    src = np.zeros((1, 64), dtype=np.int64)
    src[0, :len(kodlar)] = kodlar

    tgt = np.zeros((1, 25), dtype=np.int64)
    tgt[0, 0] = 1
    sonuc = []
    for adim in range(24):
        logits = oturum_b.run(None, {"src": src, "tgt": tgt})[0]
        sonraki = int(np.argmax(logits[0, adim]))
        if sonraki == 2:
            break
        tgt[0, adim + 1] = sonraki
        if sonraki > 3:
            sonuc.append(id2harf[sonraki])
    return "".join(sonuc)


if __name__ == "__main__":
    testler = [tuple(s.strip().split("\t")) for s in open("veri/test.tsv", encoding="utf-8") if s.strip()]
    dogal = [tuple(s.strip().split("\t")) for s in open("veri/elle_test_son.tsv", encoding="utf-8") if s.strip()]
    t0 = time.perf_counter()
    dogru_s = sum(tahmin_b_onnx(c) == g for c, g in testler)
    ms_b = (time.perf_counter() - t0) / len(testler) * 1000
    dogru_d = sum(tahmin_b_onnx(c) == g for c, g in dogal)
    ram_b = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    print("=== TEK ÇEKİRDEK (1 CPU) + ONNX 8-BİT ÖLÇÜMÜ (v2.4 Damıtmalı) ===")
    print(f"PyTorch yüklü mü?       : {'torch' in sys.modules}")
    print(f"Model B1 (ONNX 8-bit)   : Şablon %{dogru_s/len(testler)*100:.1f} | Doğal %{dogru_d/len(dogal)*100:.1f} | Hız: {ms_b:.1f} ms | RAM: {ram_b:.1f} MB")

    oturum_c = ort.InferenceSession("model_c_int8.onnx", sess_options=opts, providers=["CPUExecutionProvider"])
    sahte_mel = np.zeros((1, 80, 3000), dtype=np.float32)
    t0 = time.perf_counter()
    for _ in range(5):
        oturum_c.run(None, {"input_features": sahte_mel})
    ms_c = (time.perf_counter() - t0) / 5 * 1000
    ram_toplam = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    print(f"Model C v2 (ONNX 8-bit) : Hız (1 CPU): {ms_c:.1f} ms/komut")
    print(f"TOPLAM Tepe RAM (B + C) : {ram_toplam:.1f} MB  (Hocanın hedefi: <= 400 MB)")
