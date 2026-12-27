import math
import time
from komut import dogrula, calistir, YASAKLI_BOLGELER
from engel import kacinma_rotasi_hesapla
from ucus import baglan, yukseklik, konum, motor_acik_mi, yere_inene_kadar_bekle

print("=== PAKET A: 3D YASAKLI BÖLGE & OTOMATİK ENGELDEN KAÇINMA TESTİ ===\n")

# 1) Çevrimdışı Matematik ve Güvenlik Testleri
testler = [
    ("Katı modda kuleye düz gidiş -> RED",
     dogrula({"eylem": "git", "yon": "ileri", "mesafe": 20}, 10.0, xy=(0.0, 0.0), aci_deg=0.0, otomatik_kacinma=False), False),
    ("Hedef doğrudan kulenin içinde (11 m) -> RED",
     dogrula({"eylem": "git", "yon": "ileri", "mesafe": 11}, 10.0, xy=(0.0, 0.0), aci_deg=0.0, otomatik_kacinma=True), False),
    ("Kulenin üstünden uçuş (28 m > 25 m kule) -> İZİN",
     dogrula({"eylem": "git", "yon": "ileri", "mesafe": 20}, 28.0, xy=(0.0, 0.0), aci_deg=0.0, otomatik_kacinma=False), True),
    ("Otomatik kaçınma modunda 20 m ileri -> İZİN (yan rota)",
     dogrula({"eylem": "git", "yon": "ileri", "mesafe": 20}, 10.0, xy=(0.0, 0.0), aci_deg=0.0, otomatik_kacinma=True), True),
]

gecen = 0
for ad, (ok, sebep), beklenen in testler:
    durum = "GECTI" if ok == beklenen else "KALDI"
    if ok == beklenen:
        gecen += 1
    print(f"  [{durum}] {ad:54s} -> {'IZIN' if ok else 'RED'} {('(' + sebep + ')') if sebep else ''}")

rota, bilgi = kacinma_rotasi_hesapla((0.0, 0.0), (20.0, 0.0), 10.0, YASAKLI_BOLGELER)
print(f"\n  Hesaplanan kaçınma rotası: {bilgi} -> {rota}")
print(f"  Çevrimdışı Matematik Testi: {gecen}/{len(testler)}\n")

# 2) Canlı ArduPilot SITL Engelden Kaçınma Uçuşu
print("Canlı ArduPilot SITL üzerinde Kuzey Kulesi (11, 0) etrafından kaçınma uçuşu başlıyor...")
b = baglan()
h = yukseklik(b)
if h is not None and h > 0.5:
    b.set_mode("RTL")
    yere_inene_kadar_bekle(b, 60, yazdir=False)
    t0 = time.time()
    while time.time() - t0 < 20 and motor_acik_mi(b):
        time.sleep(0.25)

ok1, s1 = calistir(b, {"eylem": "kalk", "irtifa": 10}, detay_don=True)
ok2, s2 = calistir(b, {"eylem": "git", "yon": "ileri", "mesafe": 20}, detay_don=True)
xy_son = konum(b) or (0.0, 0.0)
print(f"  Varış konumu (NED): x={xy_son[0]:.1f} m, y={xy_son[1]:.1f} m (hedef ~20 m, kule 11 m'de aşıldı)")
ok3, s3 = calistir(b, {"eylem": "eve_don"}, detay_don=True)
print(f"\nCanlı Kaçınma Uçuşu: kalk={'OK' if ok1 else 'RED'} | kacinmali_git={'OK' if ok2 else 'RED'} | eve_don={'OK' if ok3 else 'RED'}")
