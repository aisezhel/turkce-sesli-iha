import math
import time
from ucus import *
from engel import rota_carpismasi, kacinma_rotasi_hesapla
from enerji_butce import dinamik_enerji_kontrol

_AYAR = ayar_yukle()
_GUV = _AYAR.get("guvenlik", {})

# Güvenlik sınırları (ayarlar.json varsa oradan okunur)
MAX_MESAFE = _GUV.get("max_mesafe_m", 20)
MAX_IRTIFA = _GUV.get("max_irtifa_m", 30)
MIN_IRTIFA = _GUV.get("min_irtifa_m", 2)
MIN_HIZ = _GUV.get("min_hiz_ms", 1)
MAX_HIZ = _GUV.get("max_hiz_ms", 10)
MAX_YARICAP = _GUV.get("max_yaricap_m", 50)
MIN_BATARYA = _GUV.get("min_batarya_yuzde", 25)
KRITIK_BATARYA = _GUV.get("kritik_batarya_yuzde", 15)
MIN_GPS_UYDU = _GUV.get("min_gps_uydu", 6)
MIN_GPS_FIX = _GUV.get("min_gps_fix", 3)
ENGEL_PAYI = _GUV.get("engel_guvenlik_payi_m", 1.5)
YASAKLI_BOLGELER = _AYAR.get("yasakli_bolgeler", [])
OTOMATIK_KACINMA = _AYAR.get("otomatik_kacinma", True)

IZINLI_EYLEMLER = ["kalk", "in", "git", "yuksel", "alcal", "bekle", "eve_don", "don", "hiz"]
IZINLI_YONLER = ["ileri", "geri", "sag", "sol"]
ACIL_GUVENLI = {"in", "eve_don", "bekle"}


def hedef_xy_hesapla(xy, aci_deg, yon, m):
    ileri = m if yon == "ileri" else (-m if yon == "geri" else 0)
    sag = m if yon == "sag" else (-m if yon == "sol" else 0)
    rad = math.radians(aci_deg)
    yeni_x = xy[0] + ileri * math.cos(rad) - sag * math.sin(rad)
    yeni_y = xy[1] + ileri * math.sin(rad) + sag * math.cos(rad)
    return yeni_x, yeni_y


def dogrula(
    komut,
    yukseklik,
    mod="GUIDED",
    xy=(0.0, 0.0),
    aci_deg=0.0,
    batarya_yuzde=None,
    gps_fix=None,
    gps_uydu=None,
    gercek_iha=False,
    motor_acik=None,
    engeller=None,
    otomatik_kacinma=None,
):
    """Komut güvenliyse (True, ''), değilse (False, 'sebep') döner."""
    eylem = komut.get("eylem")

    if eylem not in IZINLI_EYLEMLER:
        return False, "Tanınmayan eylem: " + str(eylem)

    # 1) Pilot devralma kilidi
    if yukseklik >= 1 and mod and mod != "GUIDED":
        return False, f"Pilot kontrolü devraldı (Mod: {mod}). Devam için GUIDED moda alın."

    # 2) Batarya Fail-Safe (< %25 ise yalnızca in / eve_don / bekle serbest!)
    if batarya_yuzde is not None and 0 <= batarya_yuzde < MIN_BATARYA and eylem not in ACIL_GUVENLI:
        return False, f"Düşük batarya (%{batarya_yuzde} < %{MIN_BATARYA}) — yalnızca 'in', 'eve_don' veya 'bekle' serbest!"

    # 3) GPS 3D Fix & uydu Fail-Safe (kalkış ve yatay ötelemede en az 3D Fix + 6 uydu)
    if eylem in ("kalk", "git"):
        if gps_fix is not None and gps_fix < MIN_GPS_FIX:
            return False, f"Yetersiz GPS kilidi (Fix: {gps_fix}, en az 3D Fix gerekir)"
        if gps_uydu is not None and gps_uydu < MIN_GPS_UYDU:
            return False, f"Yetersiz GPS uydusu ({gps_uydu} < {MIN_GPS_UYDU} uydu)"

    # 4) Gerçek İHA sesle arm kilidi
    if gercek_iha and eylem == "kalk" and motor_acik is False:
        return False, "Gerçek İHA kilidi: Sesle motor arm yasaktır — önce kumandadan/GCS'den arm edin."

    havada_gerekli = ["git", "yuksel", "alcal", "bekle", "eve_don", "in", "don", "hiz"]
    if eylem in havada_gerekli and yukseklik < 1:
        return False, "Drone yerde, önce kalk"
    if eylem == "kalk" and yukseklik > 1:
        return False, "Drone zaten havada"

    if eylem == "kalk":
        irtifa = komut.get("irtifa", 5)
        if not (MIN_IRTIFA <= irtifa <= MAX_IRTIFA):
            return False, f"Kalkış irtifası sınır dışı ({MIN_IRTIFA}-{MAX_IRTIFA} m)"

    if eylem == "git":
        yon = komut.get("yon")
        m = komut.get("mesafe", 0)
        if yon not in IZINLI_YONLER:
            return False, "Geçersiz yön"
        if not (0 < m <= MAX_MESAFE):
            return False, f"Mesafe sınır dışı (1-{MAX_MESAFE} m)"

        # 5) Coğrafi sınır (50 m Geofence)
        yeni_x, yeni_y = hedef_xy_hesapla(xy, aci_deg, yon, m)
        if math.hypot(yeni_x, yeni_y) > MAX_YARICAP:
            return False, f"Coğrafi sınır ({MAX_YARICAP} m) aşılır (hedef: {math.hypot(yeni_x, yeni_y):.1f} m)"

        # 5b) Dinamik Enerji Bütçesi (Smart RTH): Pil kule etrafından eve dönüşe yetiyor mu?
        aktif_engeller = YASAKLI_BOLGELER if engeller is None else engeller
        enerji_ok, enerji_sebep = dinamik_enerji_kontrol(
            xy, (yeni_x, yeni_y), yukseklik, batarya_yuzde, engeller=aktif_engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI
        )
        if not enerji_ok:
            return False, enerji_sebep

        # 6) 3D Yasaklı Bölge (No-Fly Zone) & Çarpışma Önleme Kontrolü
        kacinma = OTOMATIK_KACINMA if otomatik_kacinma is None else otomatik_kacinma
        if aktif_engeller:
            carpti, engel, mes = rota_carpismasi(xy, (yeni_x, yeni_y), yukseklik, aktif_engeller, pay=ENGEL_PAYI)
            if carpti:
                if not kacinma:
                    return False, f"Yasaklı bölge çarpışma riski: {engel['ad']} (en yakın mesafe: {mes:.1f} m)"
                rota, bilgi = kacinma_rotasi_hesapla(xy, (yeni_x, yeni_y), yukseklik, aktif_engeller, MAX_YARICAP, ENGEL_PAYI)
                if rota is None:
                    return False, bilgi

    if eylem in ("yuksel", "alcal"):
        mesafe = komut.get("mesafe", 0)
        if not (0 < mesafe <= MAX_MESAFE):
            return False, f"Mesafe sınır dışı (1-{MAX_MESAFE} m)"
        if eylem == "yuksel" and yukseklik + mesafe > MAX_IRTIFA:
            return False, f"Maksimum irtifayı ({MAX_IRTIFA} m) aşar"
        if eylem == "alcal" and yukseklik - mesafe < MIN_IRTIFA:
            return False, f"Minimum irtifanın ({MIN_IRTIFA} m) altına iner"

    if eylem == "don":
        if komut.get("yon") not in ("sag", "sol"):
            return False, "Geçersiz dönüş yönü"
        if not (0 < komut.get("aci", 0) <= 360):
            return False, "Açı sınır dışı (1-360)"

    if eylem == "hiz":
        if not (MIN_HIZ <= komut.get("deger", 0) <= MAX_HIZ):
            return False, f"Hız sınır dışı ({MIN_HIZ}-{MAX_HIZ} m/s)"

    return True, ""


def calistir(b, komut, detay_don=False, yazdir=True, gercek_iha=False, pil_sinirsiz=False, kesme_olayi=None, engeller=None):
    h = yukseklik(b)
    if h is None:
        h = 0
    mod = mevcut_mod(b) or "GUIDED"
    xy = konum(b) or (0.0, 0.0)
    aci = yon_acisi(b)
    bat = batarya(b)
    gps = gps_durumu(b)
    bat_yuzde = None if (pil_sinirsiz and not gercek_iha) else (bat["yuzde"] if bat else None)
    gps_fix = gps["fix"] if gps else None
    gps_uydu = gps["uydu"] if gps else None
    armed = motor_acik_mi(b) if gercek_iha else None
    aktif_engeller = YASAKLI_BOLGELER if engeller is None else engeller

    if bat_yuzde is not None and 0 <= bat_yuzde < KRITIK_BATARYA and h >= 1 and komut.get("eylem") not in ("in", "eve_don"):
        if yazdir:
            print(f"  [UYARI] Kritik batarya (%{bat_yuzde}). Acil 'eve dön' veya 'in' önerilir.")

    ok, sebep = dogrula(
        komut, h, mod=mod, xy=xy, aci_deg=aci,
        batarya_yuzde=bat_yuzde, gps_fix=gps_fix, gps_uydu=gps_uydu,
        gercek_iha=gercek_iha, motor_acik=armed, engeller=aktif_engeller,
    )
    if not ok:
        if yazdir:
            print("REDDEDİLDİ:", sebep)
        return (False, sebep) if detay_don else False

    eylem = komut["eylem"]
    if eylem == "kalk":
        irtifa = komut.get("irtifa", 5)
        if not kalk(b, irtifa, gercek_iha=gercek_iha):
            return (False, "Gerçek İHA kalkış kilidi") if detay_don else False
        if not irtifa_bekle(b, irtifa, kesme_olayi=kesme_olayi):
            return (False, "Kalkış yarıda kesildi") if detay_don else False
    elif eylem == "in":
        in_(b)
        yere_inene_kadar_bekle(b, yazdir=yazdir)
    elif eylem == "git":
        m = komut["mesafe"]
        yon = komut["yon"]
        hx, hy = hedef_xy_hesapla(xy, aci, yon, m)
        rota, bilgi = kacinma_rotasi_hesapla(xy, (hx, hy), h, aktif_engeller, MAX_YARICAP, ENGEL_PAYI)
        if rota and len(rota) > 1:
            if yazdir:
                print(f"  [ENGELDEN KACINMA] {bilgi} -> Ara noktalar: {rota}")
            for wx, wy in rota:
                konuma_git(b, wx, wy, h)
                if not hedef_konum_bekle(b, wx, wy, tolerans=0.9, kesme_olayi=kesme_olayi):
                    return (False, "Kaçınma rotası yarıda kesildi") if detay_don else False
        else:
            if yon == "ileri":
                git(b, m, 0, 0)
            elif yon == "geri":
                git(b, -m, 0, 0)
            elif yon == "sag":
                git(b, 0, m, 0)
            elif yon == "sol":
                git(b, 0, -m, 0)
            if not hedef_konum_bekle(b, hx, hy, kesme_olayi=kesme_olayi):
                return (False, "Öteleme yarıda kesildi") if detay_don else False
    elif eylem == "yuksel":
        git(b, 0, 0, -komut["mesafe"])
        if not hedef_irtifa_bekle(b, h + komut["mesafe"], kesme_olayi=kesme_olayi):
            return (False, "Yükselme yarıda kesildi") if detay_don else False
    elif eylem == "alcal":
        git(b, 0, 0, komut["mesafe"])
        if not hedef_irtifa_bekle(b, h - komut["mesafe"], kesme_olayi=kesme_olayi):
            return (False, "Alçalma yarıda kesildi") if detay_don else False
    elif eylem == "bekle":
        git(b, 0, 0, 0)
        time.sleep(1.5)
    elif eylem == "eve_don":
        # Dönüş yolunda yasaklı kule varsa önce kule etrafından (0,0)'a güvenle dön, sonra in.
        if aktif_engeller and OTOMATIK_KACINMA and math.hypot(xy[0], xy[1]) > 1.5:
            donus_rota, bilgi = kacinma_rotasi_hesapla(xy, (0.0, 0.0), h, aktif_engeller, MAX_YARICAP, ENGEL_PAYI)
            if donus_rota and len(donus_rota) > 1:
                if yazdir:
                    print(f"  [GUVENLI DONUS] {bilgi} -> Ara noktalar: {donus_rota}")
                for wx, wy in donus_rota:
                    konuma_git(b, wx, wy, h)
                    if not hedef_konum_bekle(b, wx, wy, tolerans=1.0, kesme_olayi=kesme_olayi):
                        break
                in_(b)
                yere_inene_kadar_bekle(b, 90, yazdir=yazdir)
                if yazdir:
                    print("Tamamlandı:", komut)
                return (True, "ONAYLANDI") if detay_don else True
        b.set_mode("RTL")
        yere_inene_kadar_bekle(b, 120, yazdir=yazdir)
    elif eylem == "don":
        delta = komut["aci"] if komut["yon"] == "sag" else -komut["aci"]
        hedef_aci = (aci + delta) % 360
        don(b, komut["aci"], komut["yon"])
        if not hedef_yon_bekle(b, hedef_aci, kesme_olayi=kesme_olayi):
            return (False, "Dönüş yarıda kesildi") if detay_don else False
    elif eylem == "hiz":
        hiz_ayarla(b, komut["deger"])
        time.sleep(0.5)

    if yazdir:
        print("Tamamlandı:", komut)
    return (True, "ONAYLANDI") if detay_don else True
