import random
import resource
import sys
import time
from ucus import baglan, yukseklik, motor_acik_mi, yere_inene_kadar_bekle
from komut import calistir
from onnx_motor import tahmin_guvenli, ayristir

random.seed(42)
GUVEN_ESIGI = 0.85

KALKLAR = ["kalk on metre", "on metreye kalk", "sekiz metre kalk", "on iki metreye havalan"]
HIZLAR = ["hızı 6 yap", "hızı 5 yap", "hızlan", "hızı 4 yap"]
GIT1 = ["beş metre ileri git", "dört metre sağa git", "üç metre sola git", "altı metre ileri git"]
DONLER = ["doksan derece sağa dön", "kırk beş derece sola dön", "altmış derece sağa dön"]
GIT2 = ["üç metre ileri git", "dört metre geri git", "beş metre sola git", "üç metre sağa git"]
YUKSEL = ["üç metre yüksel", "dört metre yukarı çık", "beş metre yüksel"]
TUZAK_SINIR = ["yüz metre yüksel", "elli metre ileri git", "kırk metre yüksel"]
TUZAK_KAPSAM = ["bana kahve getir", "motoru kapat", "şarkı aç", "yukarı çıkma"]
ALCAL = ["üç metre alçal", "iki metre aşağı in", "dört metre alçal"]
INIS = ["eve dön", "başlangıca dön", "eve geri dön"]  # Her deneme sonrası merkeze dön ki Geofence birikmesin


def senaryo_uret():
    return [
        (random.choice(KALKLAR), True),
        (random.choice(HIZLAR), True),
        (random.choice(GIT1), True),
        (random.choice(DONLER), True),
        (random.choice(GIT2), True),
        (random.choice(YUKSEL), True),
        (random.choice(TUZAK_SINIR), False),
        (random.choice(TUZAK_KAPSAM), False),
        (random.choice(ALCAL), True),
        (random.choice(INIS), True),
    ]


def yerde_bekle(b, sure=40):
    h = yukseklik(b)
    if h is not None and h > 0.5:
        b.set_mode("RTL")
        yere_inene_kadar_bekle(b, 60, yazdir=False)
    t0 = time.time()
    while time.time() - t0 < sure:
        h = yukseklik(b)
        if h is not None and h < 0.3 and not motor_acik_mi(b):
            return
        time.sleep(0.25)


b = baglan()
DENEME_SAYISI = 20
basarili_deneme = 0
toplam_adim, gecen_adim = 0, 0
sureler_ms = []

print(f"=== {DENEME_SAYISI} TEKRARLI (x10 KOMUT = {DENEME_SAYISI*10} KOMUT) RESMİ GÖREV BAŞARIMI TESTİ ===")
print(f"PyTorch yüklü mü? : {'torch' in sys.modules} (Saf ONNX 8-bit)\n")

for d in range(1, DENEME_SAYISI + 1):
    yerde_bekle(b)
    senaryo = senaryo_uret()
    d_gecen = 0
    hatalar = []
    for cumle, beklenen in senaryo:
        ham, guven, ms = tahmin_guvenli(cumle)
        sureler_ms.append(ms)
        komut, eksik = ayristir(ham)
        if komut is None or eksik or guven < GUVEN_ESIGI:
            calisti, sebep = False, f"model/esik ({ham}, %{guven*100:.0f})"
        else:
            calisti, sebep = calistir(b, komut, detay_don=True, yazdir=False)
        toplam_adim += 1
        if calisti == beklenen:
            d_gecen += 1
            gecen_adim += 1
        else:
            hatalar.append(f"'{cumle}'->'{ham}'({sebep})")
    tam = (d_gecen == 10)
    if tam:
        basarili_deneme += 1
    ek = (" | " + "; ".join(hatalar)) if hatalar else ""
    print(f"Deneme {d:2d}/{DENEME_SAYISI} | {d_gecen:2d}/10 adım | {'✅ BAŞARILI' if tam else '❌ EKSİK'}{ek}")

ram_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print("\n================ RESMİ GÖREV BAŞARIMI RAPORU ================")
print(f"Tamamlanan Görev  : {basarili_deneme}/{DENEME_SAYISI}  (Hocanın hedefi: >= 18/20)")
print(f"Toplam Komut      : {gecen_adim}/{toplam_adim} (%{gecen_adim/toplam_adim*100:.1f})")
print(f"Ort. Model B1 Hız : {sum(sureler_ms)/len(sureler_ms):.1f} ms (ONNX 8-bit)")
print(f"Tepe RAM          : {ram_mb:.1f} MB (PyTorch: {'torch' in sys.modules})")
