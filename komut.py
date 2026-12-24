from ucus import *

# Güvenlik sınırları
MAX_MESAFE = 20      # tek seferde en fazla 20 metre
MAX_IRTIFA = 30      # en fazla 30 metre yükseklik
MIN_IRTIFA = 2       # kalkışta en az 2 metre
MIN_HIZ = 1          # en az 1 m/s
MAX_HIZ = 10         # en fazla 10 m/s

IZINLI_EYLEMLER = ["kalk", "in", "git", "yuksel", "alcal", "bekle", "eve_don", "don", "hiz"]
IZINLI_YONLER = ["ileri", "geri", "sag", "sol"]


def dogrula(komut, yukseklik):
    """Komut güvenliyse (True, ''), değilse (False, 'sebep') döner."""
    eylem = komut.get("eylem")

    if eylem not in IZINLI_EYLEMLER:
        return False, "Tanınmayan eylem: " + str(eylem)

    havada_gerekli = ["git", "yuksel", "alcal", "bekle", "eve_don", "in", "don", "hiz"]
    if eylem in havada_gerekli and yukseklik < 1:
        return False, "Drone yerde, önce kalk"
    if eylem == "kalk" and yukseklik > 1:
        return False, "Drone zaten havada"

    if eylem == "kalk":
        irtifa = komut.get("irtifa", 5)
        if not (MIN_IRTIFA <= irtifa <= MAX_IRTIFA):
            return False, "Kalkış irtifası sınır dışı"

    if eylem == "git":
        if komut.get("yon") not in IZINLI_YONLER:
            return False, "Geçersiz yön"
        if not (0 < komut.get("mesafe", 0) <= MAX_MESAFE):
            return False, "Mesafe sınır dışı"

    if eylem in ("yuksel", "alcal"):
        mesafe = komut.get("mesafe", 0)
        if not (0 < mesafe <= MAX_MESAFE):
            return False, "Mesafe sınır dışı"
        if eylem == "yuksel" and yukseklik + mesafe > MAX_IRTIFA:
            return False, "Maksimum irtifayı aşar"
        if eylem == "alcal" and yukseklik - mesafe < MIN_IRTIFA:
            return False, "Çok alçalır"

    if eylem == "don":
        if komut.get("yon") not in ("sag", "sol"):
            return False, "Geçersiz dönüş yönü"
        if not (0 < komut.get("aci", 0) <= 360):
            return False, "Açı sınır dışı (1-360)"

    if eylem == "hiz":
        if not (MIN_HIZ <= komut.get("deger", 0) <= MAX_HIZ):
            return False, "Hız sınır dışı (1-10 m/s)"

    return True, ""


def calistir(b, komut):
    h = yukseklik(b)
    if h is None:
        h = 0
    ok, sebep = dogrula(komut, h)
    if not ok:
        print("REDDEDİLDİ:", sebep)
        return False

    eylem = komut["eylem"]
    if eylem == "kalk":
        irtifa = komut.get("irtifa", 5)
        kalk(b, irtifa)
        irtifa_bekle(b, irtifa)
    elif eylem == "in":
        in_(b)
        yere_inene_kadar_bekle(b)
    elif eylem == "git":
        m = komut["mesafe"]
        yon = komut["yon"]
        if yon == "ileri":
            git(b, m, 0, 0)
        elif yon == "geri":
            git(b, -m, 0, 0)
        elif yon == "sag":
            git(b, 0, m, 0)
        elif yon == "sol":
            git(b, 0, -m, 0)
        time.sleep(m / 2 + 2)
    elif eylem == "yuksel":
        git(b, 0, 0, -komut["mesafe"])
        time.sleep(komut["mesafe"] / 2 + 2)
    elif eylem == "alcal":
        git(b, 0, 0, komut["mesafe"])
        time.sleep(komut["mesafe"] / 2 + 2)
    elif eylem == "bekle":
        git(b, 0, 0, 0)
        time.sleep(2)
    elif eylem == "eve_don":
        b.set_mode("RTL")
        yere_inene_kadar_bekle(b, 120)
    elif eylem == "don":
        don(b, komut["aci"], komut["yon"])
        time.sleep(komut["aci"] / 30 + 1)
    elif eylem == "hiz":
        hiz_ayarla(b, komut["deger"])
        time.sleep(1)

    print("Tamamlandı:", komut)
    return True
