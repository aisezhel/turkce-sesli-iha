import re
from komut import dogrula, calistir, hedef_xy_hesapla
from onnx_motor import tahmin_guvenli, ayristir, duzelt
from ucus import yukseklik, mevcut_mod, konum, yon_acisi

UYANMA_KELIMELERI = ("komut", "asistan", "drone", "dron", "iha", "pilot")
UYANMA_ON_EKLERI = ("hey", "ey", "alo", "lütfen", "lutfen")
MAX_TEKRAR = 10

# Virgül tek başına ayırıcı değildir (Whisper'ın "Hızı, beş yap." duraksama virgülünü bozmamak için).
# Bağlaç öncesi/sonrası virgüller veya yeni bir eylem/çağrı kodu başlatan virgüller ayrılır.
_AYIRICI = re.compile(
    r"[\s,]*(?:;|,\s*(?=\b(?:tüm|tum|sürü|suru|kalk\w*|havalan\w*|in\b|iniş|ileri|geri|sağ\w*|sol\w*|dön\w*|ters|yüksel\w*|alçal\w*|hız\w*|sürat\w*|yavaş\w*|bekle\w*|dur\b|eve|başlangıca|üsse|alan\w*|bölge\w*|keşif|çember|daire|etraf\w*|kutu\w*|medikal\w*|medical\w*|paket\w*|yükü|işaret\w*|buraya|burayı|formasyon|v\s|üçgen|çizgi|sırayla|önce|en\s+son|son\s+olarak|arka\s+arkaya|\d+\s*(?:metre|m|derece|defa|kez|kere)|[a-zçğıöşü]\s+(?:kutu\w*|işaret\w*|nokta\w*|hedef\w*))\b)|\bve\s+sonra\b|\bve\s+ardından\b|\bdaha\s+sonra\b|\bondan\s+sonra\b|\bardından\b|\bsonrasında\b|\bsonra\b|\ben\s+son\b|\bson\s+olarak\b|\bsonunda\b|\bve\b)[\s,]*",
    re.IGNORECASE,
)

_ZARF_FIIL_KURALLARI = (
    (r"\b(kalkıp|kalkip|kalktıktan\s+sonra|kalktiktan\s+sonra|kalktığında|kalktiginda)\b", "kalk sonra"),
    (r"\b(havalanıp|havalanip|havalandıktan\s+sonra|havalandiktan\s+sonra)\b", "havalan sonra"),
    (r"\b(yapıp|yapip|yaptıktan\s+sonra|yaptiktan\s+sonra)\b", "yap sonra"),
    (r"\b(çıkarıp|cikarip|çıkardıktan\s+sonra|çıkartıp|çıkarttıktan\s+sonra)\b", "çıkar sonra"),
    (r"\b(düşürüp|dusurup|düşürdükten\s+sonra|indirip|indirdikten\s+sonra)\b", "düşür sonra"),
    (r"\b(gidip|gittikten\s+sonra|ulaştıktan\s+sonra|ulastiktan\s+sonra|vardıktan\s+sonra|vardiktan\s+sonra)\b", "git sonra"),
    (r"\b(ilerleyip|ilerledikten\s+sonra)\b", "ilerle sonra"),
    (r"\b(kaydıktan\s+sonra|kayıp)\b", "git sonra"),
    (r"\b(uçup|ucup|uçtuktan\s+sonra|uctuktan\s+sonra)\b", "uç sonra"),
    (r"\b(dönüp|donup|döndükten\s+sonra|dondukten\s+sonra|çevirip|cevirip|çevirdikten\s+sonra)\b", "dön sonra"),
    (r"\b(yükselip|yukselip|yükseldikten\s+sonra|yukseldikten\s+sonra|çıkıp|cikip|çıktıktan\s+sonra|ciktiktan\s+sonra)\b", "yüksel sonra"),
    (r"\b(alçalıp|alcalip|alçaldıktan\s+sonra|alcaldiktan\s+sonra)\b", "alçal sonra"),
    (r"\b(yavaşlayıp|yavaslayip|yavaşladıktan\s+sonra|yavasladiktan\s+sonra)\b", "yavaşla sonra"),
    (r"\b(hızlanıp|hizlanip|hızlandıktan\s+sonra|hizlandiktan\s+sonra)\b", "hızlan sonra"),
    (r"\b(bekleyip|bekledikten\s+sonra|durup|durduktan\s+sonra)\b", "bekle sonra"),
    (r"\b(inip|indikten\s+sonra)\b", "in sonra"),
    (r"\b(tarayıp|tarayip|taradıktan\s+sonra|taradiktan\s+sonra)\b", "tara sonra"),
    (r"\b(gözetleyip|gozetleyip|gözetledikten\s+sonra|çizip|cizip|çizdikten\s+sonra)\b", "çiz sonra"),
    (r"\b(bırakıp|birakip|bıraktıktan\s+sonra|biraktiktan\s+sonra)\b", "bırak sonra"),
    (r"\b(koyup|koyduktan\s+sonra)\b", "koy sonra"),
    (r"\b(kaydedip|kaydettikten\s+sonra)\b", "kaydet sonra"),
    (r"\b(götürüp|goturup|götürdükten\s+sonra|goturdukten\s+sonra)\b", "götür sonra"),
    (r"\b(taşıyıp|tasiyip|taşıdıktan\s+sonra|tasidiktan\s+sonra)\b", "taşı sonra"),
    (r"\b(teslim\s+edip|teslim\s+ettikten\s+sonra)\b", "teslim et sonra"),
)


def zarf_fiil_duzelt(metin):
    """
    Türkçe zarf-fiilleri ('yapıp', 'gittikten sonra', 'kalkıp', 'döndükten sonra')
    standart sıralı cümle parçalarına çevirir; kargo taşıma içindeki 'alıp ... bırak/götür' kalıbını korur.
    """
    s = metin.replace("İ", "i").replace("I", "ı").lower().strip()
    # Kargo alma + bırakma/götürme içindeki bağlacı tek atomik görev olarak koru
    s = re.sub(
        r"\b(alıp|alip|aldıktan\s+sonra|aldiktan\s+sonra|al\s+ve)\b(\s+[^,;]*?\b(?:bırak\w*|birak\w*|götür\w*|gotur\w*|taşı\w*|tasi\w*|teslim\s+et\w*|yerleştir\w*)\b)",
        r"KARGOALIP \2",
        s,
        flags=re.IGNORECASE,
    )
    for desen, yedek in _ZARF_FIIL_KURALLARI:
        s = re.sub(desen, yedek, s, flags=re.IGNORECASE)
    # Kargo teslimi dışındaki 'alıp / aldıktan sonra' (örn. 'v formasyonu aldıktan sonra', 'kutu a yı alıp eve dön') bölünsün
    s = re.sub(r"\b(alıp|alip|aldıktan\s+sonra|aldiktan\s+sonra|alınca|alinca)\b", "al sonra", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip()

_SIRALAMA_ONEK = re.compile(
    r"^(?:(?:sırayla|sirayla|sırasıyla|sirasiyla|adım\s+adım|adim\s+adim|ilk\s+olarak|ilk\s+önce|ilk\s+once|öncelikle|oncelikle|önce|once|en\s+son|son\s+olarak|sonunda|başlangıçta|baslangicta)\s+)+",
    re.IGNORECASE,
)

_TEKRAR_BAS = re.compile(
    r"^(?:(?:arka\s+arkaya|peş\s+peşe|pes\s+pese|art\s+arda|üst\s+üste|ust\s+uste)\s+)?(\d+)\s*(?:defa|kez|kere|sefer|tur)\s+(.+)$"
)
_TEKRAR_SON = re.compile(
    r"^(.+?)\s+(?:(?:arka\s+arkaya|peş\s+peşe|pes\s+pese|art\s+arda)\s+)?(\d+)\s*(?:defa|kez|kere|sefer|tur)$"
)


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


def tekrar_coz(parca):
    """
    Tek bir alt komuttaki sıralama öneklerini ('sırayla', 'önce', 'en son') temizler ve
    tekrar/döngü ifadelerini ('arka arkaya 2 defa 15 metre sola git', '3 kez 90 derece sağa dön')
    (tekrar_sayisi, temiz_komut, hata_mesaji) biçiminde çözer.
    Tekrar içermeyen düz komutlarda orijinal Türkçe yazım korunur.
    """
    ham = parca.replace("İ", "i").replace("I", "ı").lower().strip(" ,.!?")
    ham = _SIRALAMA_ONEK.sub("", ham).strip(" ,.!?")
    if not ham:
        return 0, "", None

    # Tekrar sayısını yakalamak için sayı normalizasyonu uygula
    norm = duzelt(ham)
    norm = _SIRALAMA_ONEK.sub("", norm).strip(" ,.!?")

    es_bas = _TEKRAR_BAS.match(norm)
    es_son = _TEKRAR_SON.match(norm) if not es_bas else None
    if not es_bas and not es_son:
        return 1, ham, None

    if es_bas:
        sayi, govde = int(es_bas.group(1)), es_bas.group(2).strip()
    else:
        govde, sayi = es_son.group(1).strip(), int(es_son.group(2))

    govde = _SIRALAMA_ONEK.sub("", govde).strip(" ,.!?")
    if sayi < 1:
        return 0, govde, f"Geçersiz tekrar sayısı ({sayi})"
    if sayi > MAX_TEKRAR:
        return 0, govde, f"Güvenlik sınırı: Tek komut en fazla {MAX_TEKRAR} kez tekrarlanabilir (istenen: {sayi})"
    return sayi, govde, None


def cumleyi_bol(metin):
    """
    Türkçe zincirleme cümleyi (zarf-fiiller dâhil) sıralı alt komutlara böler; giriş/bitiş sıralama kalıplarını
    ('sırayla', 'önce', 'en son') temizler ve tekrar ifadelerini ('2 defa ...') açık adımlara genişletir.
    """
    temiz = zarf_fiil_duzelt(metin)
    ham_parcalar = [p.replace("KARGOALIP", "alıp").strip(" ,.!?") for p in _AYIRICI.split(temiz)]
    sonuc = []
    for p in ham_parcalar:
        if not p:
            continue
        tekrar, govde, hata = tekrar_coz(p)
        if hata or tekrar == 0:
            sonuc.append(p)
        else:
            for _ in range(tekrar):
                sonuc.append(govde)
    return sonuc


def zincir_coz(metin, guven_esigi=0.85):
    """
    Cümledeki 1 veya daha fazla komutu (zarf-fiiller, sıralama önekleri ve tekrar/döngü açılımları dâhil)
    Model B1 (ONNX 8-bit) ile çözer.
    Döner: (adimlar, hata_sebebi)
    """
    temiz = zarf_fiil_duzelt(metin)
    ham_parcalar = [p.replace("KARGOALIP", "alıp").strip(" ,.!?") for p in _AYIRICI.split(temiz) if p.strip(" ,.!?")]
    if not ham_parcalar:
        return [], "Boş komut"

    acik_parcalar = []
    for p in ham_parcalar:
        tekrar, govde, hata = tekrar_coz(p)
        if hata:
            return [], hata
        if not govde:
            continue
        for idx in range(1, tekrar + 1):
            etiket = f"{govde} [{idx}/{tekrar}]" if tekrar > 1 else govde
            acik_parcalar.append((govde, etiket))

    if not acik_parcalar:
        return [], "Boş komut"

    adimlar = []
    onbellek = {}
    for i, (govde, etiket) in enumerate(acik_parcalar, 1):
        if govde in onbellek:
            ham, guven, ms = onbellek[govde]
            komut, eksik = ayristir(ham)
        else:
            ham, guven, ms = tahmin_guvenli(govde)
            onbellek[govde] = (ham, guven, ms)
            komut, eksik = ayristir(ham)

        kayit = {
            "no": i,
            "metin": etiket,
            "ham": ham,
            "guven": guven,
            "ms": ms,
            "komut": dict(komut) if komut is not None else None,
            "eksik": eksik,
        }
        adimlar.append(kayit)
        if guven < guven_esigi:
            return adimlar, f"Adım {i} düşük güven ('{govde}' -> '{ham}', %{guven*100:.1f})"
        if komut is None:
            return adimlar, f"Adım {i} kapsam dışı/reddedildi ('{govde}' -> '{ham}')"
        if len(acik_parcalar) > 1 and eksik:
            if komut["eylem"] == "kalk" and eksik == "irtifa":
                komut["irtifa"] = 10
                kayit["komut"] = dict(komut)
                kayit["eksik"] = None
                kayit["ham"] = "kalk 10"
            elif komut["eylem"] in ("yuksel", "alcal", "git") and eksik == "mesafe":
                komut["mesafe"] = 5
                kayit["komut"] = dict(komut)
                kayit["eksik"] = None
                kayit["ham"] = f"{ham} 5"
            else:
                return adimlar, f"Adım {i} eksik sayısal parametre ('{govde}' -> {eksik} belirtilmeli)"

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
    engeller=None,
):
    """
    Ön-Uçuş Durum Simülasyonu (Atomic Pre-Flight Check):
    Drone yerinden kıpırdamadan tüm zincirin (tekrarlı döngüler dâhil) irtifa, yön, batarya, GPS,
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
            gercek_iha=gercek_iha, motor_acik=motor_acik, engeller=engeller,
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
        ("sırayla önce on metre kalk, sonra arka arkaya 2 defa 15 metre sola git, en son eve dön", True),
        ("on metre kalk sonra arka arkaya 4 defa 15 metre sola git", False),
        ("on metre kalk sonra 3 kez doksan derece sağa dön ve eve dön", True),
        ("on metre kalk ve yüz metre yüksel", False),
        ("on metre kalk ve bana kahve getir", False),
        ("on metre kalk sonra yere in ve beş metre ileri git", False),
        ("on metre kalk sonra 25 defa beş metre ileri git", False),
    ]
    print("=== ZİNCİRLEME, SIRALAMA VE TEKRAR/DÖNGÜ ÖN-UÇUŞ TESTİ (v5.1) ===\n")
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
