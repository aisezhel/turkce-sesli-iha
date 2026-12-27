import math


def dogru_parcasi_mesafe(p1, p2, merkez):
    """(cx, cy) noktasının p1->p2 doğru parçasına en kısa Öklid uzaklığını döner."""
    x1, y1 = float(p1[0]), float(p1[1])
    x2, y2 = float(p2[0]), float(p2[1])
    cx, cy = float(merkez[0]), float(merkez[1])
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-9:
        return math.hypot(cx - x1, cy - y1)
    t = max(0.0, min(1.0, ((cx - x1) * dx + (cy - y1) * dy) / l2))
    px, py = x1 + t * dx, y1 + t * dy
    return math.hypot(cx - px, cy - py)


def nokta_engel_icinde_mi(nokta, irtifa, engeller, pay=1.5):
    """Tek bir nokta herhangi bir 3D silindirik yasaklı bölge içindeyse o engeli döner."""
    for e in engeller:
        if irtifa > float(e.get("max_irtifa", 999.0)) + 1.0:
            continue
        d = math.hypot(nokta[0] - e["x"], nokta[1] - e["y"])
        if d < float(e["yaricap"]) + pay:
            return e, d
    return None, None


def rota_carpismasi(p1, p2, irtifa, engeller, pay=1.5):
    """p1->p2 uçuş çizgisi herhangi bir 3D engeli kesiyorsa (True, engel, min_mesafe) döner."""
    for e in engeller:
        if irtifa > float(e.get("max_irtifa", 999.0)) + 1.0:
            continue
        d = dogru_parcasi_mesafe(p1, p2, (e["x"], e["y"]))
        if d < float(e["yaricap"]) + pay:
            return True, e, d
    return False, None, None


def _coklu_rota_temiz_mi(noktalar, irtifa, engeller, max_yaricap, pay):
    for p in noktalar[1:]:
        if math.hypot(p[0], p[1]) > max_yaricap:
            return False
    for i in range(len(noktalar) - 1):
        carpti, _, _ = rota_carpismasi(noktalar[i], noktalar[i + 1], irtifa, engeller, pay=pay)
        if carpti:
            return False
    return True


def _rota_uzunlugu(noktalar):
    return sum(math.hypot(noktalar[i + 1][0] - noktalar[i][0], noktalar[i + 1][1] - noktalar[i][1])
               for i in range(len(noktalar) - 1))


def kacinma_rotasi_hesapla(p1, p2, irtifa, engeller, max_yaricap=50.0, pay=1.5):
    """
    3D Yasaklı Bölge Çarpışma Önleyici ve Otomatik Kaçınma Planlayıcısı.
    Döner: (ara_ve_hedef_noktalar, durum_mesaji)
      - Engel yoksa: ([p2], "DOGRUDAN")
      - Engel varsa ve güvenli yan geçiş bulunursa: ([w1, ..., p2], "KACINMA: <engel adı>")
      - Hedef engelin içindeyse veya güvenli yol yoksa: (None, "sebep")
    """
    if not engeller:
        return [tuple(p2)], "DOGRUDAN"

    ic_engel, _ = nokta_engel_icinde_mi(p2, irtifa, engeller, pay=pay)
    if ic_engel is not None:
        return None, f"Hedef nokta yasaklı bölge içinde ({ic_engel['ad']})"

    carpti, engel, _ = rota_carpismasi(p1, p2, irtifa, engeller, pay=pay)
    if not carpti:
        return [tuple(p2)], "DOGRUDAN"

    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    uzunluk = math.hypot(dx, dy)
    if uzunluk < 1e-6:
        return None, f"Yasaklı bölge engeli ({engel['ad']})"

    ux, uy = dx / uzunluk, dy / uzunluk
    cx, cy = float(engel["x"]), float(engel["y"])
    r = float(engel["yaricap"])

    adaylar = []
    for isaret in (1.0, -1.0):
        nx, ny = -uy * isaret, ux * isaret
        for ek_mesafe in (1.6, 3.0, 4.5):
            off = r + pay + ek_mesafe
            # 1 noktalı teğet kaçınma
            w_tek = (round(cx + nx * off, 2), round(cy + ny * off, 2))
            yol1 = [tuple(p1), w_tek, tuple(p2)]
            if _coklu_rota_temiz_mi(yol1, irtifa, engeller, max_yaricap, pay):
                adaylar.append(yol1)

            # 2 noktalı geniş yay kaçınma (yakın engeller için)
            ileri_pay = r + pay + 0.8
            w1 = (round(cx - ux * ileri_pay + nx * off, 2), round(cy - uy * ileri_pay + ny * off, 2))
            w2 = (round(cx + ux * ileri_pay + nx * off, 2), round(cy + uy * ileri_pay + ny * off, 2))
            yol2 = [tuple(p1), w1, w2, tuple(p2)]
            if _coklu_rota_temiz_mi(yol2, irtifa, engeller, max_yaricap, pay):
                adaylar.append(yol2)

    if not adaylar:
        return None, f"Yasaklı bölge ({engel['ad']}) etrafından güvenli kaçınma rotası bulunamadı"

    en_iyi = min(adaylar, key=_rota_uzunlugu)
    return en_iyi[1:], f"KACINMA ({engel['ad']} etrafından {len(en_iyi) - 2} ara nokta)"
