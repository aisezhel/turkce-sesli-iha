from ucus import baglan
from komut import calistir
from model_komut import tahmin_guvenli, ayristir

SENARYO = [
    ("kalk on metre", True),
    ("hızı 4 yap", True),
    ("beş metre ileri git", True),
    ("doksan derece sağa dön", True),
    ("beş metre sağa git", True),
    ("beş metre yüksel", True),
    ("yüz metre yüksel", False),       # güvenlik reddetmeli!
    ("bana kahve getir", False),       # model reddetmeli!
    ("üç metre alçal", True),
    ("yere in", True),
]

b = baglan()
basarili = 0

print("=== 10 KOMUTLUK GÖREV SENARYOSU BAŞLIYOR ===")
for i, (cumle, beklenen_calisma) in enumerate(SENARYO, 1):
    ham, guven = tahmin_guvenli(cumle)
    komut, eksik = ayristir(ham)
    if komut is None or eksik or guven < 0.85:
        calisti = False
    else:
        calisti = calistir(b, komut)

    durum = "GEÇTİ" if calisti == beklenen_calisma else "KALDI"
    if calisti == beklenen_calisma:
        basarili += 1
    print(f"[{i:2d}/10] '{cumle}' -> '{ham}' (%{guven*100:.1f}) | {durum}")

print(f"\n=== SONUÇ: {basarili}/10 adım hatasız tamamlandı ===")
