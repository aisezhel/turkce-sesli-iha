from model_komut import tahmin_guvenli, ayristir


def oku(ad):
    return [tuple(s.strip().split("\t")) for s in open(ad, encoding="utf-8") if s.strip()]


def test_et(dosya):
    ornekler = oku(dosya)
    # Her örnek için tahmini ve güveni bir kez hesapla
    sonuclar = [(c, g, *tahmin_guvenli(c)) for c, g in ornekler]
    print(f"\n=== {dosya} ({len(ornekler)} örnek) ===")
    print(f"{'Eşik':>6} | {'Doğruluk':>10} | {'Yanlış Kabul':>14}")
    print("-" * 38)
    for esik in [0.00, 0.50, 0.70, 0.85, 0.90, 0.95]:
        dogru = 0
        red_top = 0
        yk = 0
        for c, gercek, ham, guven in sonuclar:
            etkin = ham if guven >= esik else "reddet"
            if etkin == gercek:
                dogru += 1
            if gercek == "reddet":
                red_top += 1
                komut, _ = ayristir(etkin)
                if komut is not None:
                    yk += 1
        print(f"{esik:6.2f} | %{dogru/len(ornekler)*100:8.1f} | %{yk/red_top*100:5.1f} ({yk}/{red_top})")


test_et("veri/test.tsv")
test_et("veri/elle_test_son.tsv")
