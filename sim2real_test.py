from komut import dogrula, calistir
from ucus import baglan, batarya, gps_durumu, mevcut_mod, yukseklik

print("=== PAKET 1: SİM-TO-REAL (GERÇEK İHA HAZIRLIK) TESTİ ===\n")

# 1) Çevrimdışı Fail-Safe Doğrulaması (Batarya, GPS, Gerçek İHA Arm Kilidi)
fail_safe_testler = [
    ("Düşük batarya (%18) -> kalk reddi",
     dogrula({"eylem": "kalk", "irtifa": 10}, 0, batarya_yuzde=18, gps_fix=3, gps_uydu=10), False),
    ("Düşük batarya (%18) -> git reddi",
     dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, 10, batarya_yuzde=18, gps_fix=3, gps_uydu=10), False),
    ("Düşük batarya (%18) -> eve_don SERBEST",
     dogrula({"eylem": "eve_don"}, 10, batarya_yuzde=18, gps_fix=3, gps_uydu=10), True),
    ("Yetersiz GPS (4 uydu) -> kalk reddi",
     dogrula({"eylem": "kalk", "irtifa": 10}, 0, batarya_yuzde=90, gps_fix=3, gps_uydu=4), False),
    ("2D GPS Fix (fix=2) -> kalk reddi",
     dogrula({"eylem": "kalk", "irtifa": 10}, 0, batarya_yuzde=90, gps_fix=2, gps_uydu=8), False),
    ("Gerçek İHA (motor kapalı) -> sesle arm YASAK",
     dogrula({"eylem": "kalk", "irtifa": 10}, 0, batarya_yuzde=90, gps_fix=3, gps_uydu=10, gercek_iha=True, motor_acik=False), False),
    ("Gerçek İHA (pilot arm etti) -> kalk SERBEST",
     dogrula({"eylem": "kalk", "irtifa": 10}, 0, batarya_yuzde=90, gps_fix=3, gps_uydu=10, gercek_iha=True, motor_acik=True), True),
]

gecen = 0
for ad, (ok, sebep), beklenen in fail_safe_testler:
    durum = "✅" if ok == beklenen else "❌"
    if ok == beklenen:
        gecen += 1
    print(f"  {durum} {ad:48s} -> {'İZİN' if ok else 'RED'} {('(' + sebep + ')') if sebep else ''}")

print(f"\nFail-Safe Testleri: {gecen}/{len(fail_safe_testler)} geçti!\n")

# 2) Canlı ArduPilot SITL Telemetri Kontrolü (Sanalda hiçbir sorun olmadığını doğrular)
print("Canlı ArduPilot SITL telemetrisi okunuyor...")
b = baglan()
bat = batarya(b)
gps = gps_durumu(b)
mod = mevcut_mod(b)
h = yukseklik(b)
print(f"  Canlı SITL -> Mod: {mod} | İrtifa: {h:.1f} m | Batarya: {bat} | GPS: {gps}")

ok1, s1 = calistir(b, {"eylem": "kalk", "irtifa": 8}, detay_don=True, yazdir=False)
ok2, s2 = calistir(b, {"eylem": "eve_don"}, detay_don=True, yazdir=False)
print(f"  Canlı SITL Uçuş -> kalk 8: {'✅' if ok1 else '❌'} ({s1}) | eve_don: {'✅' if ok2 else '❌'} ({s2})")
