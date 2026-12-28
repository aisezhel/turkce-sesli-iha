"""
Dinamik Enerji Bütçeli Akıllı Eve Dönüş Koruması (Smart RTH Energy Guard — v5.1).
Sabit %25 batarya eşiğinin ötesinde, drone'un hedef noktadan 3B yasaklı kulelerin etrafından
dolaşarak (0, 0) üssüne güvenli dönüşü için gereken toplam enerjiyi (% pil) dinamik hesaplar.
v5.1: Taşınan fiziksel kargo/yük ağırlığı (yuk_kg) enerji tüketim çarpanına dâhil edilir.
"""

import math
from engel import kacinma_rotasi_hesapla

TABAN_REZERV_YUZDE = 15.0
YATAY_M_BASINA_YUZDE = 0.28
IRTIFA_M_BASINA_YUZDE = 0.25
RUZGAR_MS_BASINA_YUZDE = 0.60
YUK_KG_BASINA_CARPAN = 0.50  # 0.5 kg kargo -> +%25 daha fazla enerji tüketimi


def donus_rota_mesafesi(konum_xy, irtifa, engeller=None, max_yaricap=50.0, pay=1.5):
    """Verilen noktadan (0, 0) başlangıç noktasına 3B engellerden kaçınmalı toplam yatay dönüş mesafesini hesaplar."""
    x, y = float(konum_xy[0]), float(konum_xy[1])
    duz = math.hypot(x, y)
    if duz < 0.5 or not engeller:
        return duz
    rota, _ = kacinma_rotasi_hesapla((x, y), (0.0, 0.0), float(irtifa), engeller, max_yaricap=max_yaricap, pay=pay)
    if not rota:
        return duz * 1.25
    noktalar = [(x, y)] + list(rota)
    toplam = 0.0
    for i in range(len(noktalar) - 1):
        toplam += math.hypot(noktalar[i + 1][0] - noktalar[i][0], noktalar[i + 1][1] - noktalar[i][1])
    return toplam


def gerekli_donus_pili(hedef_xy, hedef_irtifa, engeller=None, ruzgar_ms=0.0, max_yaricap=50.0, pay=1.5, yuk_kg=0.0):
    """
    Hedef konuma uçulduğunda üsse güvenli dönüş + iniş + emniyet rezervi için gereken
    minimum pil yüzdesini ve dönüş mesafesini döner: (gerekli_yuzde, donus_mesafesi_m)
    """
    mesafe = donus_rota_mesafesi(hedef_xy, hedef_irtifa, engeller=engeller, max_yaricap=max_yaricap, pay=pay)
    yuk_carpani = 1.0 + max(0.0, float(yuk_kg)) * YUK_KG_BASINA_CARPAN
    ucus_tuketimi = (
        mesafe * YATAY_M_BASINA_YUZDE
        + max(0.0, float(hedef_irtifa)) * IRTIFA_M_BASINA_YUZDE
        + max(0.0, float(ruzgar_ms)) * RUZGAR_MS_BASINA_YUZDE
    ) * yuk_carpani
    gerekli = TABAN_REZERV_YUZDE + ucus_tuketimi
    return round(gerekli, 1), round(mesafe, 1)


def dinamik_enerji_kontrol(
    mevcut_xy,
    hedef_xy,
    hedef_irtifa,
    batarya_yuzde,
    engeller=None,
    ruzgar_ms=0.0,
    max_yaricap=50.0,
    pay=1.5,
    yuk_kg=0.0,
):
    """
    Drone üsten uzaklaşırken veya yük taşırken mevcut pilin dönüş bütçesine yetip yetmediğini denetler.
    Eve yaklaşan hareketlere (hedef üsse mevcuttan daha yakınsa) her zaman izin verir.
    """
    if batarya_yuzde is None or batarya_yuzde < 0:
        return True, ""
    mevcut_uzak = math.hypot(mevcut_xy[0], mevcut_xy[1])
    hedef_uzak = math.hypot(hedef_xy[0], hedef_xy[1])
    if hedef_uzak <= mevcut_uzak - 0.5:
        return True, ""

    gerekli, donus_m = gerekli_donus_pili(
        hedef_xy, hedef_irtifa, engeller=engeller, ruzgar_ms=ruzgar_ms,
        max_yaricap=max_yaricap, pay=pay, yuk_kg=yuk_kg,
    )
    if float(batarya_yuzde) < gerekli:
        yuk_not = f", yük: {yuk_kg:.2f} kg" if yuk_kg > 0 else ""
        return (
            False,
            f"Dinamik enerji bütçesi yetersiz: Üsse kule kaçınmalı dönüş ({donus_m:.1f} m{yuk_not}) için en az %{gerekli:.1f} pil gerekir (mevcut: %{batarya_yuzde})",
        )
    return True, ""


if __name__ == "__main__":
    engeller = [{"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0}]
    for xy, bat, ruz, yuk in [
        ((45.0, 0.0), 30, 0.0, 0.0),
        ((45.0, 0.0), 36, 0.0, 0.60),
        ((45.0, 0.0), 40, 8.0, 0.0),
        ((10.0, 0.0), 30, 0.0, 0.45),
    ]:
        ok, sebep = dinamik_enerji_kontrol((30.0, 0.0), xy, 10.0, bat, engeller=engeller, ruzgar_ms=ruz, yuk_kg=yuk)
        print(f"Hedef={xy} | Pil=%{bat} | Rüzgar={ruz} m/s | Yük={yuk} kg -> {'IZIN' if ok else 'RED'} {sebep}")
