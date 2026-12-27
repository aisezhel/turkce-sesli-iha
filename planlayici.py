import re
from komut import dogrula, calistir, hedef_xy_hesapla
from onnx_motor import tahmin_guvenli, ayristir, duzelt
from ucus import yukseklik, mevcut_mod, konum, yon_acisi

UYANMA_KELIMELERI = ("komut", "asistan", "drone", "dron", "iha", "pilot")
UYANMA_ON_EKLERI = ("hey", "ey", "alo", "lütfen", "lutfen")


def uyanma_kelimesi_coz(metin, kelimeler=UYANMA_KELIMELERI):
    """
    Eller serbest (wake-word) modunda cümlenin başında uyanma kelimesi olup olmadığını denetler.
    Döner: (uyandi_mi, kalan_komut_metni)
    """
    norm = duzelt(metin)
    parcalar = norm.split()
    if not parcalar:
        return False, ""
    if parcalar[0] in kelimeler:
        return True, " ".join(parcalar[1:]).strip()
    if len(parcalar) >= 2 and parcalar[0] in UYANMA_ON_EKLERI and parcalar[1] in kelimeler:
        return True, " ".join(parcalar[2:]).strip()
    return False, ""

_AYIRICI = re.compile(
    r"\s*(?:;|\bve\s+sonra\b|\bve\s+ardından\b|\bdaha\s+sonra\b|\bondan\s+sonra\b|\bardından\b|\bsonrasında\b|\bsonra\b|\bve\b)\s*"
)


def cumleyi_bol(metin):
    """Türkçe zincirleme cümleyi sıralı alt komutlara böler."""
    temiz = metin.replace("İ", "i").replace("I", "ı").lower().strip()
    parcalar = [p.strip(" .!?") for p in _AYIRICI.split(temiz)]
    return [p for p in parcalar if p]


def zincir_coz(metin, guven_esigi=0.85):
    """
    Cümledeki 1 veya daha fazla komutu Model B1 (ONNX 8-bit) ile çözer.
    Döner: (adimlar, hata_sebebi)
      adimlar: [{"metin", "ham", "guven", "ms", "komut", "eksik"}, ...]
    """
    parcalar = cumleyi_bol(metin)
    if not parcalar:
        return [], "Boş komut"

    adimlar = []
    for i, parca in enumerate(parcalar, 1):
        ham, guven, ms = tahmin_guvenli(parca)
        komut, eksik = ayristir(ham)
        kayit = {
            "no": i,
            "metin": parca,
            "ham": ham,
            "guven": guven,
            "ms": ms,
            "komut": komut,
            "eksik": eksik,
        }
        adimlar.append(kayit)
        if guven < guven_esigi:
            return adimlar, f"Adım {i} düşük güven ('{parca}' -> '{ham}', %{guven*100:.1f})"
        if komut is None:
            return adimlar, f"Adım {i} kapsam dışı/reddedildi ('{parca}' -> '{ham}')"
        if len(parcalar) > 1 and eksik:
            return adimlar, f"Adım {i} eksik sayısal parametre ('{parca}' -> {eksik} belirtilmeli)"

    return adimlar, None


def on_ucus_dogrula(
    adimlar,
    baslangic_h,
    mod="GUIDED",
    xy=(0.0, 0.0),
    aci_deg=0.0,
    batarya_yuzde=None,
    gps_fix=None,
    gps_uydu=None,
    gercek_iha=False,
    motor_acik=None,
):
    """
    Ön-Uçuş Durum Simülasyonu (Atomic Pre-Flight Check):
    Drone yerinden kıpırdamadan tüm zincirin irtifa, yön, batarya, GPS,
    gerçek İHA kilidi ve 50 m Geofence sınırlarını adım adım simüle eder.
    """
    sim_h = baslangic_h
    sim_mod = mod
    sim_xy = (float(xy[0]), float(xy[1]))
    sim_aci = float(aci_deg)

    for adim in adimlar:
        k = adim["komut"]
        ok, sebep = dogrula(
            k, sim_h, mod=sim_mod, xy=sim_xy, aci_deg=sim_aci,
            batarya_yuzde=batarya_yuzde, gps_fix=gps_fix, gps_uydu=gps_uydu,
            gercek_iha=gercek_iha, motor_acik=motor_acik,
        )
        if not ok:
            return False, adim["no"], sebep

        e = k["eylem"]
        if e == "kalk":
            sim_h = float(k.get("irtifa", 5))
            sim_mod = "GUIDED"
        elif e == "git":
            sim_xy = hedef_xy_hesapla(sim_xy, sim_aci, k["yon"], k["mesafe"])
        elif e == "yuksel":
            sim_h += float(k["mesafe"])
        elif e == "alcal":
            sim_h -= float(k["mesafe"])
        elif e == "don":
            delta = k["aci"] if k["yon"] == "sag" else -k["aci"]
            sim_aci = (sim_aci + delta) % 360.0
        elif e == "in":
            sim_h = 0.0
            sim_mod = "LAND"
        elif e == "eve_don":
            sim_h = 0.0
            sim_xy = (0.0, 0.0)
            sim_mod = "RTL"

    return True, None, "TUM_ZINCIR_GUVENLI"


def zincir_plan_yazdir(adimlar):
    print(f"  --- Uçuş Planı ({len(adimlar)} adım) ---")
    for a in adimlar:
        print(f"    [{a['no']}] '{a['metin']}' -> {a['ham']} (%{a['guven']*100:.1f}, {a['ms']:.1f} ms)")


def zincir_calistir(b, adimlar, yazdir=True):
    """Canlı telemetriyle ön-uçuş kontrolü yapar, güvenliyse tüm adımları sırayla yürütür."""
    h = yukseklik(b)
    if h is None:
        h = 0.0
    mod = mevcut_mod(b) or "GUIDED"
    xy = konum(b) or (0.0, 0.0)
    aci = yon_acisi(b)

    ok, hata_no, sebep = on_ucus_dogrula(adimlar, h, mod=mod, xy=xy, aci_deg=aci)
    if not ok:
        msg = f"ÖN-UÇUŞ REDDİ (Adım {hata_no}): {sebep}"
        if yazdir:
            print(" ", msg)
        return False, 0, msg

    yapilan = 0
    for a in adimlar:
        if yazdir:
            print(f"  >> Adım {a['no']}/{len(adimlar)} çalışıyor: {a['komut']}")
        adim_ok, adim_sebep = calistir(b, a["komut"], detay_don=True, yazdir=yazdir)
        if not adim_ok:
            return False, yapilan, f"Adım {a['no']} durdu: {adim_sebep}"
        yapilan += 1

    return True, yapilan, "ONAYLANDI"


if __name__ == "__main__":
    testler = [
        ("kalk on metre ve beş metre ileri git sonra doksan derece sağa dön ve eve dön", True),
        ("on metre kalk sonra yirmi metre ileri git sonra yirmi metre ileri git sonra yirmi metre ileri git", False),
        ("on metre kalk ve yüz metre yüksel", False),
        ("on metre kalk ve bana kahve getir", False),
        ("on metre kalk sonra yere in ve beş metre ileri git", False),
    ]
    print("=== ZİNCİRLEME KOMUT & ÖN-UÇUŞ SİMÜLASYON TESTİ (ÇEVRİMDIŞI) ===\n")
    gecen = 0
    for cumle, beklenen in testler:
        adimlar, hata = zincir_coz(cumle)
        if hata:
            sonuc, detay = False, hata
        else:
            ok, hno, sebep = on_ucus_dogrula(adimlar, baslangic_h=0.0, mod="GUIDED", xy=(0.0, 0.0), aci_deg=0.0)
            sonuc = ok
            detay = sebep if ok else f"Ön-Uçuş Adım {hno}: {sebep}"
        durum = "[GECTI]" if sonuc == beklenen else "[KALDI]"
        if sonuc == beklenen:
            gecen += 1
        print(f"{durum} '{cumle}'")
        print(f"   Plan ({len(adimlar)} adım): {[a['ham'] for a in adimlar]} | Sonuç: {detay}\n")
    print(f"Sonuç: {gecen}/{len(testler)} test geçti.")
