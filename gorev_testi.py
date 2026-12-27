import resource
import sys
import time
from ucus import baglan, yukseklik, motor_acik_mi, yere_inene_kadar_bekle
from komut import calistir
from onnx_motor import tahmin_guvenli, ayristir

GUVEN_ESIGI = 0.85

SENARYO = [
    ("kalk on metre", True),
    ("hızı 4 yap", True),
    ("beş metre ileri git", True),
    ("doksan derece sağa dön", True),
    ("beş metre ileri git", True),
    ("üç metre yüksel", True),
    ("yüz metre yüksel", False),
    ("bana kahve getir", False),
    ("üç metre alçal", True),
    ("eve dön", True),
]


b = baglan()
h = yukseklik(b)
if h is not None and h > 0.5:
    b.set_mode("RTL")
    yere_inene_kadar_bekle(b, 60, yazdir=False)
    t0 = time.time()
    while time.time() - t0 < 20 and motor_acik_mi(b):
        time.sleep(0.25)

print("=== 10 KOMUTLUK GÖREV SENARYOSU BAŞLIYOR (Saf ONNX 8-bit) ===")
print(f"PyTorch yüklü mü? : {'torch' in sys.modules}\n")

gecen = 0
for i, (cumle, beklenen) in enumerate(SENARYO, 1):
    ham, guven, ms = tahmin_guvenli(cumle)
    komut, eksik = ayristir(ham)
    if komut is None or eksik or guven < GUVEN_ESIGI:
        calisti = False
    else:
        calisti = calistir(b, komut)
    ok = (calisti == beklenen)
    if ok:
        gecen += 1
    durum = "GEÇTİ" if ok else "KALDI"
    print(f"[{i:2d}/10] '{cumle}' -> '{ham}' (%{guven*100:.1f}, {ms:.1f} ms) | {durum}")

ram = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(f"\nSONUÇ: {gecen}/10 adım beklenen şekilde tamamlandı. (Tepe RAM: {ram:.1f} MB)")
