import math
import time
from ucus import *

# Güvenlik sınırları
MAX_MESAFE = 20      # tek seferde en fazla 20 metre
MAX_IRTIFA = 30      # en fazla 30 metre yükseklik
MIN_IRTIFA = 2       # kalkışta ve alçalırken en az 2 metre
MIN_HIZ = 1          # en az 1 m/s
MAX_HIZ = 10         # en fazla 10 m/s
MAX_YARICAP = 50     # coğrafi sınır: başlangıç noktasından en fazla 50 m

IZINLI_EYLEMLER = ["kalk", "in", "git", "yuksel", "alcal", "bekle", "eve_don", "don", "hiz"]
IZINLI_YONLER = ["ileri", "geri", "sag", "sol"]


def hedef_xy_hesapla(xy, aci_deg, yon, m):
    ileri = m if yon == "ileri" else (-m if yon == "geri" else 0)
    sag = m if yon == "sag" else (-m if yon == "sol" else 0)
    rad = math.radians(aci_deg)
    yeni_x = xy[0] + ileri * math.cos(rad) - sag * math.sin(rad)
    yeni_y = xy[1] + ileri * math.sin(rad) + sag * math.cos(rad)
    return yeni_x, yeni_y


def dogrula(komut, yukseklik, mod="GUIDED", xy=(0.0, 0.0), aci_deg=0.0):
    """Komut güvenliyse (True, ''), değilse (False, 'sebep') döner."""
    eylem = komut.get("eylem")

    if eylem not in IZINLI_EYLEMLER:
        return False, "Tanınmayan eylem: " + str(eylem)

    # 1) Pilot devralma kilidi
    if yukseklik >= 1 and mod and mod != "GUIDED":
        return False, f"Pilot kontrolü devraldı (Mod: {mod}). Devam için GUIDED moda alın."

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

        # 2) Coğrafi sınır (50 m Geofence)
        yeni_x, yeni_y = hedef_xy_hesapla(xy, aci_deg, yon, m)
        if math.hypot(yeni_x, yeni_y) > MAX_YARICAP:
            return False, f"Coğrafi sınır ({MAX_YARICAP} m) aşılır (hedef: {math.hypot(yeni_x, yeni_y):.1f} m)"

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


def calistir(b, komut, detay_don=False, yazdir=True):
    h = yukseklik(b)
    if h is None:
        h = 0
    mod = mevcut_mod(b) or "GUIDED"
    xy = konum(b) or (0.0, 0.0)
    aci = yon_acisi(b)

    ok, sebep = dogrula(komut, h, mod=mod, xy=xy, aci_deg=aci)
    if not ok:
        if yazdir:
            print("REDDEDİLDİ:", sebep)
        return (False, sebep) if detay_don else False

    eylem = komut["eylem"]
    if eylem == "kalk":
        irtifa = komut.get("irtifa", 5)
        kalk(b, irtifa)
        irtifa_bekle(b, irtifa)
    elif eylem == "in":
        in_(b)
        yere_inene_kadar_bekle(b, yazdir=yazdir)
    elif eylem == "git":
        m = komut["mesafe"]
        yon = komut["yon"]
        hx, hy = hedef_xy_hesapla(xy, aci, yon, m)
        if yon == "ileri":
            git(b, m, 0, 0)
        elif yon == "geri":
            git(b, -m, 0, 0)
        elif yon == "sag":
            git(b, 0, m, 0)
        elif yon == "sol":
            git(b, 0, -m, 0)
        hedef_konum_bekle(b, hx, hy)
    elif eylem == "yuksel":
        git(b, 0, 0, -komut["mesafe"])
        hedef_irtifa_bekle(b, h + komut["mesafe"])
    elif eylem == "alcal":
        git(b, 0, 0, komut["mesafe"])
        hedef_irtifa_bekle(b, h - komut["mesafe"])
    elif eylem == "bekle":
        git(b, 0, 0, 0)
        time.sleep(1.5)
    elif eylem == "eve_don":
        b.set_mode("RTL")
        yere_inene_kadar_bekle(b, 120, yazdir=yazdir)
    elif eylem == "don":
        delta = komut["aci"] if komut["yon"] == "sag" else -komut["aci"]
        hedef_aci = (aci + delta) % 360
        don(b, komut["aci"], komut["yon"])
        hedef_yon_bekle(b, hedef_aci)
    elif eylem == "hiz":
        hiz_ayarla(b, komut["deger"])
        time.sleep(0.5)

    if yazdir:
        print("Tamamlandı:", komut)
    return (True, "ONAYLANDI") if detay_don else True
