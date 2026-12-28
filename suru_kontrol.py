"""
İnovasyon 4 — Çoklu İHA Sürü Kontrolü, Çağrı Kodu Yönlendirme ve Çarpışmasız Formasyon (suru_kontrol.py).
Desteklenen çağrı kodları: 'alfa', 'bravo', 'charlie' ve 'tüm sürü' (hepsi).
Desteklenen formasyonlar : V formasyonu, Üçgen formasyon, Çizgi (Hat) formasyonu.
Her İHA, diğer İHA'ları en az 3.0 m emniyet yarıçaplı hareketli 3B engel ve 25 m yasaklı
kuleleri statik 3B engel olarak değerlendirir (İHA-arası çarpışma önleme).
"""

import math
import re

from onnx_motor import duzelt
from engel import kacinma_rotasi_hesapla, nokta_engel_icinde_mi

CAGRI_KODLARI = ("alfa", "bravo", "charlie")
CAGRI_VARYANT = {
    "alfa": r"\b(alfa|alpha|alpa|birinci)\b",
    "bravo": r"\b(bravo|brava|pravo|ikinci)\b",
    "charlie": r"\b(charlie|charli|çarli|carli|şarli|sarli|üçüncü|ucuncu)\b",
}
MIN_IHA_AYIRMA_M = 3.5


def suru_komut_ayristir(metin):
    """
    Türkçe sürü komutunu (hedefler_listesi, alt_komut_veya_formasyon) şeklinde çözer.
      - 'alfa on metre kalk'              -> (['alfa'], {'tip': 'komut', 'metin': '10 metre kalk'})
      - 'tüm sürü v formasyonu al'        -> (['alfa', 'bravo', 'charlie'], {'tip': 'formasyon', 'sekil': 'v'})
      - 'tüm sürü yirmi metre ileri git'  -> (['alfa', 'bravo', 'charlie'], {'tip': 'komut', 'metin': '20 metre ileri git'})
    """
    m = duzelt(metin)
    if not m:
        return [], None

    hedefler = []
    kalan = m
    if re.search(r"\b(tüm sürü|tum suru|bütün sürü|butun suru|sürü|suru|hepsi|tümü|tumu)\b", m):
        hedefler = list(CAGRI_KODLARI)
        kalan = re.sub(r"\b(tüm sürü|tum suru|bütün sürü|butun suru|sürü|suru|hepsi|tümü|tumu)\b", "", m).strip()
    else:
        for kod in CAGRI_KODLARI:
            if re.search(CAGRI_VARYANT[kod], m):
                hedefler.append(kod)
                kalan = re.sub(CAGRI_VARYANT[kod], "", kalan).strip()
        if not hedefler:
            hedefler = list(CAGRI_KODLARI)

    if re.search(r"\b(formasyon|formasyonu|dizilim|hizalan)\b", kalan):
        if re.search(r"\b(üçgen|ucgen)\b", kalan):
            return hedefler, {"tip": "formasyon", "sekil": "ucgen"}
        if re.search(r"\b(çizgi|cizgi|hat|sıra|sira)\b", kalan):
            return hedefler, {"tip": "formasyon", "sekil": "cizgi"}
        return hedefler, {"tip": "formasyon", "sekil": "v"}

    return hedefler, {"tip": "komut", "metin": kalan}


def formasyon_hedefleri(merkez_xy, sekil="v", aralik=6.0):
    """3 İHA (Alfa lider + Bravo/Charlie kanat) için geometrik formasyon hedeflerini üretir."""
    cx, cy = float(merkez_xy[0]), float(merkez_xy[1])
    if sekil == "cizgi":
        return {
            "alfa": (round(cx, 2), round(cy, 2)),
            "bravo": (round(cx, 2), round(cy - aralik, 2)),
            "charlie": (round(cx, 2), round(cy + aralik, 2)),
        }
    if sekil == "ucgen":
        return {
            "alfa": (round(cx + aralik * 0.7, 2), round(cy, 2)),
            "bravo": (round(cx - aralik * 0.5, 2), round(cy - aralik * 0.7, 2)),
            "charlie": (round(cx - aralik * 0.5, 2), round(cy + aralik * 0.7, 2)),
        }
    # Varsayılan: Havacılık V-Formasyonu (Alfa önde lider, Bravo sol-arka, Charlie sağ-arka)
    return {
        "alfa": (round(cx + aralik * 0.6, 2), round(cy, 2)),
        "bravo": (round(cx - aralik * 0.6, 2), round(cy - aralik, 2)),
        "charlie": (round(cx - aralik * 0.6, 2), round(cy + aralik, 2)),
    }


def suru_carpisma_denetle(konumlar, min_mesafe=MIN_IHA_AYIRMA_M):
    """Tüm İHA çiftleri arasındaki en küçük mesafeyi ölçer ve çarpışma riski olup olmadığını döner."""
    adlar = list(konumlar.keys())
    en_yakin = 999.0
    cift = None
    for i in range(len(adlar)):
        for j in range(i + 1, len(adlar)):
            p1, p2 = konumlar[adlar[i]], konumlar[adlar[j]]
            d = math.hypot(p1[0] - p2[0], p1[1] - p2[1])
            if d < en_yakin:
                en_yakin = d
                cift = (adlar[i], adlar[j])
    return (en_yakin >= min_mesafe), round(en_yakin, 2), cift


def suru_guvenli_rotalar(mevcut_konumlar, hedef_konumlar, irtifa=10.0, engeller=None, max_yaricap=50.0, pay=1.5):
    """
    Her İHA için hem 3B statik yasaklı kuleleri hem diğer İHA'ların hedeflerini (3.5 m ayırma)
    dikkate alarak çarpışmasız çoklu rota planı üretir.
    """
    engeller = list(engeller or [])
    rotalar = {}
    ayrilan_hedefler = dict(hedef_konumlar)

    # Hedef noktalar yasaklı kule içine düşüyorsa güvenli yan konuma kaydır
    for ad, (hx, hy) in list(ayrilan_hedefler.items()):
        engel_ic, _ = nokta_engel_icinde_mi((hx, hy), irtifa, engeller, pay=pay)
        if engel_ic is not None:
            kayma = float(engel_ic["yaricap"]) + pay + 1.2
            yon = 1.0 if hy >= float(engel_ic["y"]) else -1.0
            ayrilan_hedefler[ad] = (round(hx, 2), round(float(engel_ic["y"]) + yon * kayma, 2))

    # İHA-arası minimum ayırmayı koru
    adlar = list(ayrilan_hedefler.keys())
    for i in range(len(adlar)):
        for j in range(i + 1, len(adlar)):
            a, b = adlar[i], adlar[j]
            x1, y1 = ayrilan_hedefler[a]
            x2, y2 = ayrilan_hedefler[b]
            d = math.hypot(x2 - x1, y2 - y1)
            if d < MIN_IHA_AYIRMA_M:
                y2 = round(y1 + MIN_IHA_AYIRMA_M, 2)
                ayrilan_hedefler[b] = (x2, y2)

    for ad, hedef in ayrilan_hedefler.items():
        bas = mevcut_konumlar.get(ad, (0.0, 0.0))
        rota, bilgi = kacinma_rotasi_hesapla(bas, hedef, irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
        rotalar[ad] = {"rota": rota or [hedef], "bilgi": bilgi, "hedef": hedef}

    guvenli, min_d, _ = suru_carpisma_denetle(ayrilan_hedefler)
    return rotalar, guvenli, min_d


if __name__ == "__main__":
    eng = [{"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0}]
    bas = {"alfa": (0.0, 0.0), "bravo": (-4.0, -5.0), "charlie": (-4.0, 5.0)}
    hedefler = formasyon_hedefleri((22.0, 0.0), sekil="v", aralik=6.0)
    rotalar, ok, min_d = suru_guvenli_rotalar(bas, hedefler, irtifa=10.0, engeller=eng)
    print(f"=== ÇOKLU İHA SÜRÜ FORMASYON TESTİ (İHA-Arası Min Mesafe: {min_d} m | Güvenli: {ok}) ===")
    for ad, r in rotalar.items():
        print(f"  [{ad.upper():7s}] Hedef={r['hedef']} | {r['bilgi']} -> {r['rota']}")
