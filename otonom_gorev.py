"""
Geliştirme 2 — Otonom Görev Şablonları ve Anlamsal Konum Hafızası.
  1) Alan Tarama (SAR Zikzak / Lawnmower Grid): 3B yasaklı kulelerin etrafından dolaşarak tarama rotası üretir.
  2) 360° Çember Gözetleme (Orbit): Hedef çevresinde 50 m geofence ve 3B kule güvenli dairesel rota üretir.
  3) Anlamsal Konum Hafızası: 'burayı hedef A olarak kaydet' -> 'hedef A'ya dön' (engelden kaçınmalı dönüş).
"""

import json
import math
import os
import re

from onnx_motor import duzelt
from engel import nokta_engel_icinde_mi, rota_carpismasi, kacinma_rotasi_hesapla

HAFIZA_DOSYASI = "konum_hafizasi.json"


def _nokta_adi_temizle(ad):
    temiz = duzelt(ad)
    temiz = re.sub(r"\b(olarak|diye|noktasını|noktasına|konumunu|konumuna)\b", " ", temiz)
    parcalar = temiz.split()
    if len(parcalar) >= 3 and parcalar[-1] in ("ya", "ye", "a", "e"):
        parcalar = parcalar[:-1]
    return " ".join(parcalar).strip()


def otonom_komut_coz(metin):
    """
    Üst düzey otonom görev ve konum hafızası komutlarını çözümler.
    Standart tekil uçuş komutlarında None döner (Model B1 hattına devam edilir).
    """
    m = duzelt(metin)
    if not m:
        return None

    # 1) Konum kaydetme: "burayı hedef a olarak kaydet", "bu noktayı üs 1 kaydet"
    kaydet_es = re.search(
        r"(?:burayı|burayi|bu noktayı|bu noktayi|konumu|mevcut konumu)\s+(.+?)\s+(?:olarak\s+)?kaydet\b",
        m,
    )
    if kaydet_es:
        ad = _nokta_adi_temizle(kaydet_es.group(1))
        if ad:
            return {"eylem": "nokta_kaydet", "ad": ad}

    # 2) Kayıtlı konuma / işarete git veya dön: "hedef a ya dön", "işaret b ye git", "b işaretine git", "c noktasına git"
    git_es = re.search(
        r"^(hedef\s+\w+|üs\s+\w+|us\s+\w+|nokta\s+\w+|bölge\s+\w+|bolge\s+\w+|işaret\s+\w+|isaret\s+\w+)(?:\s*(?:ya|ye|a|e))?\s+(?:geri\s+)?(?:dön|don|git|uç|uc)\b",
        m,
    )
    if git_es:
        ad = _nokta_adi_temizle(git_es.group(1))
        return {"eylem": "noktaya_git", "ad": ad}

    git_es2 = re.search(
        r"^([a-z0-9çğıöşü]+)\s+(?:işaretine|isaretine|noktasına|noktasina|konumuna|bölgesine|bolgesine)\s+(?:geri\s+)?(?:dön|don|git|uç|uc)\b",
        m,
    )
    if git_es2:
        return {"eylem": "noktaya_git", "ad": f"işaret {git_es2.group(1)}"}

    # 3) Arama-Kurtarma Alan Tarama (SAR Grid): "alanı tara", "20 metre bölgeyi tara", "arama taraması yap", "keşif yap"
    if (
        re.search(r"\b(alanı|alani|bölgeyi|bolgeyi|alan|bölge|bolge|arama|tarama)\b", m)
        and re.search(r"\b(tara\w*|tarama\w*|ara\w*)\b", m)
    ) or re.search(r"\bkeşif\s+yap\b|\bkesif\s+yap\b", m):
        sayi = re.search(r"\b(\d+)\b", m)
        boyut = int(sayi.group(1)) if sayi else 16
        boyut = max(8, min(30, boyut))
        return {"eylem": "alan_tara", "boyut": boyut}

    # 4) 360° Çember Gözetleme (Orbit): "çember çiz", "etrafı tara", "etrafında dön", "turla", "tur at", "yörünge"
    if re.search(r"\b(çember|cember|yörünge|yorunge|etrafı|etrafi|etrafında|etrafinda|gözetle\w*|gozetle\w*|daire|turla\w*|tur\s+at)\b", m):
        sayi = re.search(r"\b(\d+)\b", m)
        yaricap = int(sayi.group(1)) if sayi else 8
        yaricap = max(4, min(18, yaricap))
        return {"eylem": "cember_tara", "yaricap": yaricap}

    return None


def _geofence_ve_engel_guvenli_rota(baslangic, ham_noktalar, irtifa, engeller, max_yaricap=50.0, pay=1.5):
    """Ham ara nokta dizisini 50 m geofence ve 3B yasaklı kulelere göre güvenli rotaya dönüştürür."""
    temiz_rota = []
    mevcut = (float(baslangic[0]), float(baslangic[1]))

    for hx, hy in ham_noktalar:
        if math.hypot(hx, hy) > max_yaricap - 1.5:
            continue
        engel_ic, _ = nokta_engel_icinde_mi((hx, hy), irtifa, engeller, pay=pay)
        if engel_ic is not None:
            continue
        if math.hypot(hx - mevcut[0], hy - mevcut[1]) < 0.8:
            continue

        carpti, _, _ = rota_carpismasi(mevcut, (hx, hy), irtifa, engeller, pay=pay)
        if not carpti:
            temiz_rota.append((round(hx, 2), round(hy, 2)))
            mevcut = (hx, hy)
        else:
            alt_rota, _ = kacinma_rotasi_hesapla(mevcut, (hx, hy), irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
            if alt_rota:
                for wx, wy in alt_rota:
                    if math.hypot(wx - mevcut[0], wy - mevcut[1]) >= 0.6:
                        temiz_rota.append((round(wx, 2), round(wy, 2)))
                        mevcut = (wx, wy)
    return temiz_rota


def alan_tarama_rotasi(baslangic, boyut=16.0, irtifa=10.0, engeller=None, max_yaricap=50.0, pay=1.5, serit_araligi=4.0):
    """
    Arama-Kurtarma (SAR) boustrophedon (zikzak) tarama rotası üretir.
    Başlangıç noktasının hemen önünde (Kuzey yönünde) boyut x boyut kareyi 3B kulelerden kaçınarak tarar.
    """
    engeller = engeller or []
    x0, y0 = float(baslangic[0]), float(baslangic[1])
    yarim = float(boyut) / 2.0
    adim_sayisi = max(2, int(round(boyut / serit_araligi)))
    serit_y = [-yarim + i * (boyut / adim_sayisi) for i in range(adim_sayisi + 1)]

    ham = []
    for idx, dy in enumerate(serit_y):
        x_bas = x0 + 2.0
        x_son = x0 + 2.0 + boyut
        y = y0 + dy
        if idx % 2 == 0:
            ham.append((x_bas, y))
            ham.append((x_son, y))
        else:
            ham.append((x_son, y))
            ham.append((x_bas, y))

    rota = _geofence_ve_engel_guvenli_rota((x0, y0), ham, irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
    ozet = f"SAR Alan Tarama ({boyut:.0f}x{boyut:.0f} m, {len(rota)} güvenli ara nokta)"
    return rota, ozet


def cember_gozetleme_rotasi(merkez, yaricap=8.0, irtifa=10.0, engeller=None, max_yaricap=50.0, pay=1.5, nokta_sayisi=8):
    """Merkez çevresinde 360 derece gözetleme (orbit) rotası üretir; kule ve geofence ihlallerini temizler."""
    engeller = engeller or []
    mx, my = float(merkez[0]), float(merkez[1])
    ham = []
    for i in range(nokta_sayisi + 1):
        teta = 2.0 * math.pi * i / nokta_sayisi
        ham.append((mx + yaricap * math.cos(teta), my + yaricap * math.sin(teta)))

    rota = _geofence_ve_engel_guvenli_rota((mx, my), ham, irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
    ozet = f"360° Çember Gözetleme (r={yaricap:.0f} m, {len(rota)} güvenli ara nokta)"
    return rota, ozet


def hafiza_yukle(dosya=HAFIZA_DOSYASI):
    if not os.path.exists(dosya):
        return {}
    try:
        with open(dosya, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def hafiza_kaydet_nokta(ad, x, y, irtifa, dosya=HAFIZA_DOSYASI):
    anahtar = _nokta_adi_temizle(ad)
    veri = hafiza_yukle(dosya)
    veri[anahtar] = {"x": round(float(x), 2), "y": round(float(y), 2), "irtifa": round(float(irtifa), 2)}
    with open(dosya, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)
    return anahtar, veri[anahtar]


def hafizadan_rota_hesapla(ad, mevcut_xy, irtifa, engeller=None, max_yaricap=50.0, pay=1.5, dosya=HAFIZA_DOSYASI):
    anahtar = _nokta_adi_temizle(ad)
    veri = {"işaret b": {"x": -6.0, "y": 14.0, "irtifa": 10.0}, "işaret c": {"x": 18.0, "y": 10.0, "irtifa": 10.0}}
    veri.update(hafiza_yukle(dosya))
    if anahtar not in veri:
        return None, f"Kayıtlı konum bulunamadı: '{anahtar}'"
    hedef = veri[anahtar]
    hx, hy = hedef["x"], hedef["y"]
    engeller = engeller or []
    rota, bilgi = kacinma_rotasi_hesapla(mevcut_xy, (hx, hy), irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
    if rota is None:
        return None, bilgi
    return rota, f"Kayıtlı nokta '{anahtar}' ({hx:.1f}, {hy:.1f}) -> {bilgi}"


if __name__ == "__main__":
    ornek_engel = [{"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0}]
    sar, sar_ozet = alan_tarama_rotasi((0.0, 0.0), boyut=16.0, irtifa=10.0, engeller=ornek_engel)
    orb, orb_ozet = cember_gozetleme_rotasi((0.0, 0.0), yaricap=8.0, irtifa=10.0, engeller=ornek_engel)
    print(sar_ozet, "->", sar[:5], "...")
    print(orb_ozet, "->", orb[:5], "...")
