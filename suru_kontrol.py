"""
v6.0 — Çoklu İHA Sürü Kontrolü, Dinamik Filo ve Çoklu Görev Paylaşımı (suru_kontrol.py).
  - Çağrı kodları (ses tanıma varyantları dâhil): 'alfa', 'bravo', 'charlie', 'delta', 'echo', 'tüm sürü'.
  - Formasyonlar: V, Üçgen, Çizgi (dinamik N İHA destekli).
  - Çoklu Görev Paylaşımı (Multi-Agent Task Allocation):
    'alfa kutu a yı al ve b işaretine götür, bravo alanı tara, charlie 10 metre ileri git'
  - Güvenlik: >= 3.5 m İHA-arası çarpışma önleme, 3B kule kaçınma, aynı kargoya çift atama kilidi.
"""

import math
import re

from onnx_motor import duzelt
from engel import kacinma_rotasi_hesapla, nokta_engel_icinde_mi
from kargo_gorev import kargo_komut_coz
from otonom_gorev import otonom_komut_coz

CAGRI_KODLARI = ("alfa", "bravo", "charlie")
CAGRI_VARYANT = {
    "alfa": r"\b(?:alfa|alpha|alpa|birinci)\b",
    "bravo": r"\b(?:bravo|brava|pravo|ikinci)\b",
    "charlie": r"\b(?:charlie|charli|çarli|carli|şarli|sarli|üçüncü|ucuncu)\b",
    "delta": r"\b(?:delta|dördüncü|dorduncu)\b",
    "echo": r"\b(?:echo|eko|beşinci|besinci)\b",
}
MIN_IHA_AYIRMA_M = 3.5


def suru_komut_ayristir(metin, filo=None):
    """
    Türkçe sürü komutunu (hedefler_listesi, alt_komut_veya_formasyon) şeklinde çözer.
    """
    m = duzelt(metin)
    if not m:
        return [], None

    aktif_filo = list(filo) if filo else list(CAGRI_KODLARI)
    hedefler = []
    kalan = m
    if re.search(r"\b(tüm sürü|tum suru|bütün sürü|butun suru|sürü|suru|hepsi|tümü|tumu)\b", m):
        hedefler = list(aktif_filo)
        kalan = re.sub(r"\b(tüm sürü|tum suru|bütün sürü|butun suru|sürü|suru|hepsi|tümü|tumu)\b", "", m).strip()
    else:
        for kod in aktif_filo:
            desen = CAGRI_VARYANT.get(kod, rf"\b{re.escape(kod)}\b")
            if re.search(desen, m):
                hedefler.append(kod)
                kalan = re.sub(desen, "", kalan).strip()
        if not hedefler:
            hedefler = list(aktif_filo)

    if re.search(r"\b(formasyon|formasyonu|dizilim|hizalan)\b", kalan):
        if re.search(r"\b(üçgen|ucgen)\b", kalan):
            return hedefler, {"tip": "formasyon", "sekil": "ucgen"}
        if re.search(r"\b(çizgi|cizgi|hat|sıra|sira)\b", kalan):
            return hedefler, {"tip": "formasyon", "sekil": "cizgi"}
        return hedefler, {"tip": "formasyon", "sekil": "v"}

    kargo_k = kargo_komut_coz(kalan)
    if kargo_k is not None:
        return hedefler, {"tip": "kargo", "komut": kargo_k, "metin": kalan}

    otonom_k = otonom_komut_coz(kalan)
    if otonom_k is not None:
        return hedefler, {"tip": "otonom", "komut": otonom_k, "metin": kalan}

    return hedefler, {"tip": "komut", "metin": kalan}


def suru_gorev_paylastir(metin, filo=None):
    """
    Tek cümledeki çoklu İHA görevlerini ve sıralı zincirleri parçalar ('ve / sonra / ardından' dâhil).
    Örn: '10 metre kalk ve 20 metre ileri git' veya
         'alfa kutu a yı al ve b işaretine götür, bravo alanı tara, charlie 10 metre ileri git'
    Aynı kargo kutusu birden fazla İHA'ya atanmaya çalışılırsa çakışma hatası döner.
    Döner: (gorevler_listesi, hata_veya_None)
    """
    aktif_filo = list(filo) if filo else list(CAGRI_KODLARI)
    temiz = metin.replace("İ", "i").replace("I", "ı").lower().strip()
    if not temiz:
        return [], "Boş sürü komutu"

    # Kargo taşıma içindeki 'al ve ... götür' bağlacını koru
    korumali = re.sub(
        r"((?:al|alıp|alip|topla|yakala)\s+)ve(\s+[^,;]*?(?:götür|gotur|taşı|tasi|teslim|bırak|birak))",
        r"\1KARGOBAGLACI\2",
        temiz,
        flags=re.IGNORECASE,
    )
    cagri_desen = "|".join(CAGRI_VARYANT.get(k, rf"\b{re.escape(k)}\b") for k in aktif_filo)
    bol_re = re.compile(
        rf"(?:;\s*|,\s*(?={cagri_desen}|\b(?:tüm|tum|sürü|suru|kalk|in|ileri|geri|sağ|sol|dön|ters|yüksel|alçal|hız|yavaşla|hızlan|bekle|eve|alan|çember|kutu|işaret|formasyon)\b)|[\s,]*(?:\b(?:ve\s+sonra|ve\s+ardından|daha\s+sonra|ardından|ardindan|sonra|en\s+son|son\s+olarak|sonunda|ve)\b)[\s,]*)",
        re.IGNORECASE,
    )
    parcalar = [
        p.replace("KARGOBAGLACI", "ve").strip(" ,.!?;")
        for p in bol_re.split(korumali)
        if p and p.strip(" ,.!?;")
    ]

    gorevler = []
    atanan_kargolar = {}
    son_hedefler = None
    for parca in parcalar:
        acik_cagri = bool(re.search(rf"(?:{cagri_desen}|\btüm\b|\btum\b|\bsürü\b|\bsuru\b|\bhepsi\b)", parca, re.IGNORECASE))
        hedefler, icerik = suru_komut_ayristir(parca, filo=aktif_filo)
        if not acik_cagri and son_hedefler:
            hedefler = list(son_hedefler)
        elif acik_cagri and hedefler:
            son_hedefler = list(hedefler)
        if not hedefler or icerik is None:
            continue
        if icerik["tip"] == "kargo":
            k_ad = icerik["komut"].get("kargo")
            if k_ad:
                if len(hedefler) > 1:
                    return [], f"Çakışma engeli: '{k_ad}' aynı anda birden fazla İHA'ya ({', '.join(hedefler)}) atanamaz."
                if k_ad in atanan_kargolar and atanan_kargolar[k_ad] != hedefler[0]:
                    return [], f"Çakışma engeli: '{k_ad}' zaten '{atanan_kargolar[k_ad]}' İHA'sına atandı."
                atanan_kargolar[k_ad] = hedefler[0]
        gorevler.append({"hedefler": hedefler, "gorev": icerik, "ham": parca})

    return gorevler, None


def formasyon_hedefleri(merkez_xy, sekil="v", aralik=6.0, filo=None):
    """Dinamik N İHA (varsayılan 3: Alfa, Bravo, Charlie) için geometrik formasyon hedefleri üretir."""
    adlar = list(filo) if filo else list(CAGRI_KODLARI)
    cx, cy = float(merkez_xy[0]), float(merkez_xy[1])
    out = {}
    if sekil == "cizgi":
        y_bas = -((len(adlar) - 1) * aralik) / 2.0
        for i, ad in enumerate(adlar):
            out[ad] = (round(cx, 2), round(cy + y_bas + i * aralik, 2))
        return out
    if sekil == "ucgen":
        duzen = [
            (aralik * 0.7, 0.0),
            (-aralik * 0.5, -aralik * 0.7),
            (-aralik * 0.5, aralik * 0.7),
            (-aralik * 1.5, -aralik * 1.4),
            (-aralik * 1.5, 0.0),
            (-aralik * 1.5, aralik * 1.4),
        ]
        for i, ad in enumerate(adlar):
            dx, dy = duzen[i] if i < len(duzen) else (-aralik * 2.0, (1 if i % 2 else -1) * aralik)
            out[ad] = (round(cx + dx, 2), round(cy + dy, 2))
        return out
    # Varsayılan: Dinamik Havacılık V-Formasyonu
    for i, ad in enumerate(adlar):
        if i == 0:
            out[ad] = (round(cx + aralik * 0.6, 2), round(cy, 2))
        else:
            sira = (i + 1) // 2
            yon = -1.0 if i % 2 == 1 else 1.0
            out[ad] = (round(cx + aralik * 0.6 - sira * aralik * 1.2, 2), round(cy + yon * sira * aralik, 2))
    return out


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

    for ad, (hx, hy) in list(ayrilan_hedefler.items()):
        engel_ic, _ = nokta_engel_icinde_mi((hx, hy), irtifa, engeller, pay=pay)
        if engel_ic is not None:
            kayma = float(engel_ic["yaricap"]) + pay + 1.2
            yon = 1.0 if hy >= float(engel_ic["y"]) else -1.0
            ayrilan_hedefler[ad] = (round(hx, 2), round(float(engel_ic["y"]) + yon * kayma, 2))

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

    print("\n=== ÇOKLU İHA GÖREV PAYLAŞIMI TESTİ (MULTI-AGENT TASK ALLOCATION) ===")
    g_list, hata = suru_gorev_paylastir("alfa kutu a yı al ve b işaretine götür, bravo alanı tara, charlie 10 metre ileri git")
    print(f"  Hata: {hata} | Parça sayısı: {len(g_list)}")
    for g in g_list:
        print(f"  -> Hedef={g['hedefler']} | Tip={g['gorev']['tip']} | Detay={g['gorev']}")
