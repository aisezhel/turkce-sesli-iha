import json
import os
import torch
from onnxruntime.quantization import quantize_dynamic, QuantType
from model_komut import model as model_b, sozluk
from model_c_canli import _model as model_c, SINIFLAR

# 1) Model B -> ONNX + 8-bit (sabit 64 girdi / 25 çıktı, kalanı <pad>=0)
print("Model B (Küçük Transformer) ONNX'e çevriliyor...")
model_b.transformer.encoder.enable_nested_tensor = False
ornek_src = torch.zeros((1, 64), dtype=torch.long)
ornek_src[0, :5] = torch.tensor([10, 15, 20, 4, 12])
ornek_tgt = torch.zeros((1, 25), dtype=torch.long)
ornek_tgt[0, :3] = torch.tensor([1, 10, 15])
torch.onnx.export(
    model_b, (ornek_src, ornek_tgt), "komut_modeli.onnx",
    input_names=["src", "tgt"], output_names=["logits"],
    opset_version=17, dynamo=False,
)

quantize_dynamic("komut_modeli.onnx", "komut_modeli_int8.onnx", weight_type=QuantType.QUInt8)
json.dump(sozluk, open("sozluk.json", "w", encoding="utf-8"), ensure_ascii=False)

# 2) Model C -> ONNX + 8-bit
print("Model C (Tek model - sesten komuta) ONNX'e çevriliyor...")
ornek_x = torch.randn(1, 80, 3000)
torch.onnx.export(
    model_c, ornek_x, "model_c.onnx",
    input_names=["input_features"], output_names=["logits"],
    opset_version=17, dynamo=False,
)
quantize_dynamic("model_c.onnx", "model_c_int8.onnx", weight_type=QuantType.QUInt8)
json.dump(SINIFLAR, open("siniflar.json", "w", encoding="utf-8"), ensure_ascii=False)

print("\n=== BOYUT KARŞILAŞTIRMASI ===")
for f in ["komut_modeli.pt", "komut_modeli_int8.onnx", "model_c.pt", "model_c_int8.onnx"]:
    print(f"  {f:26s}: {os.path.getsize(f) / 1024 / 1024:.2f} MB")
