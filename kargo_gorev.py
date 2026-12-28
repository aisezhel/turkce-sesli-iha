"""
v5.1 — İşaret (Waypoint) ve Fiziksel Kargo/Yük (Pick-and-Place) Ayrımı Modülü (kargo_gorev.py).

İki kavram net olarak ayrılmıştır:
  1) İşaret / Konum (Waypoint): Haritada yalnızca (x, y, z) koordinatıdır (örn. 'işaret b', 'nokta c', 'üs').
  2) Kargo / Hedef Kutusu (Fiziksel Yük): Sahada belirli bir yerde duran, ağırlığı olan (kg),
     kıskaçla (MAV_CMD_DO_GRIPPER) alınıp başka bir işarete taşınabilen 3B nesnedir ('kutu a', 'kutu b', 'medikal paket').

Desteklenen doğal Türkçe komutlar:
  - 'buraya b işareti bırak' / 'burayı işaret d yap'
  - 'kutu a'yı al' / 'hedef a'yı al' / 'medikal paketi al'
  - 'yükü bırak' / 'kutuyu b işaretine bırak'
  - 'kutu a'yı al ve b işaretine götür' / 'hedef a'yı b konumuna taşı'
"""

import copy
import json
import math
import os
import re

from onnx_motor import duzelt
from engel import kacinma_rotasi_hesapla
from enerji_butce import gerekli_donus_pili
from otonom_gorev import hafiza_yukle, hafiza_kaydet_nokta, HAFIZA_DOSYASI

KARGO_DOSYASI = "kargo_durumu.json"
ALCALMA_IRTIFASI = 2.5

VARSAYILAN_ISARETLER = {
    "üs": {"x": 0.0, "y": 0.0, "irtifa": 0.0},
    "işaret b": {"x": -6.0, "y": 14.0, "irtifa": 0.0},
    "işaret c": {"x": 18.0, "y": 10.0, "irtifa": 0.0},
}

VARSAYILAN_KARGOLAR = {
    "kargolar": {
        "kutu a": {"ad": "Kutu A", "x": 18.0, "y": -6.0, "agirlik_kg": 0.45, "renk": "#D97706", "durum": "yerde"},
        "kutu b": {"ad": "Kutu B", "x": 6.0, "y": 6.0, "agirlik_kg": 0.35, "renk": "#0071E3", "durum": "yerde"},
        "medikal paket": {"ad": "Medikal Paket", "x": -8.0, "y": -10.0, "agirlik_kg": 0.60, "renk": "#1E8E3E", "durum": "yerde"},
    },
    "tasinan_yuk": None,
}

_KISALTMA_ISARET = re.compile(r"^(?:işaret|isaret|nokta|bölge|bolge|konum|alan)\s+([a-z0-9çğıöşü]+)$")


def kargo_durumu_yukle(dosya=KARGO_DOSYASI):
    if dosya and os.path.exists(dosya):
        try:
            with open(dosya, encoding="utf-8") as f:
                veri = json.load(f)
            if "kargolar" in veri:
                return veri
        except Exception:
            pass
    return copy.deepcopy(VARSAYILAN_KARGOLAR)


def kargo_durumu_kaydet(durum, dosya=KARGO_DOSYASI):
    if dosya:
        with open(dosya, "w", encoding="utf-8") as f:
            json.dump(durum, f, ensure_ascii=False, indent=2)


def kargo_sifirla(dosya=KARGO_DOSYASI):
    durum = copy.deepcopy(VARSAYILAN_KARGOLAR)
    kargo_durumu_kaydet(durum, dosya)
    return durum


def tum_isaretleri_getir(hafiza_dosya=HAFIZA_DOSYASI):
    isaretler = copy.deepcopy(VARSAYILAN_ISARETLER)
    kayitli = hafiza_yukle(hafiza_dosya) if hafiza_dosya else {}
    for k, v in kayitli.items():
        isaretler[k] = v
    return isaretler


def _ek_temizle(parca):
    """Türkçe belirtme/yönelme/ayrılma eklerini ('a yı', 'b ye', 'paketi', 'üsse') sadeleştirir."""
    t = duzelt(parca)
    t = re.sub(r"\b(konumundan|noktasından|işaretinden|bölgesinden|konumuna|noktasına|işaretine|bölgesine|konumu|noktası|işareti|bölgesi|olarak|diye|hemen)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    kelimeler = t.split()
    if len(kelimeler) >= 2 and kelimeler[-1] in ("yı", "yi", "yu", "yü", "ya", "ye", "ı", "i", "u", "ü", "a", "e", "dan", "den", "tan", "ten"):
        kelimeler = kelimeler[:-1]
    return " ".join(kelimeler).strip()


_KARGO_NESNE_RE = re.compile(
    r"\b(?:kutu\w*|hedef\w*|kargo\w*|paket\w*|medikal\w*|medical\w*|tıbbi\w*|tibbi\w*|sağlık\w*|saglik\w*|ilkyardım\w*|ilaç\w*|ilac\w*|cisim\w*|nesne\w*|yük\w*|yuk\w*)\b",
    re.IGNORECASE,
)


def _kargo_adini_cikart(metin):
    """Hedef ayrıştırmadan önce cümledeki kargo adını ('kutu b yi', 'a kutusunu', 'medikal paketi') tamamen temizler."""
    t = duzelt(metin)
    t = re.sub(
        r"\b(?:kutu|hedef|kargo|cisim|nesne|yük|yuk)\s+[a-z0-9çğıöşü]+(?:\s+(?:yı|yi|yu|yü|ı|i|u|ü|nı|ni))?\b",
        " ",
        t,
    )
    t = re.sub(
        r"\b[a-z0-9çğıöşü]\s+(?:kutu\w*|hedef\w*|kargo\w*|cisim\w*|nesne\w*)\b",
        " ",
        t,
    )
    t = re.sub(
        r"\b(?:medikal\w*|medical\w*|tıbbi\w*|tibbi\w*|sağlık\w*|saglik\w*|ilkyardım\w*|ilaç\w*|ilac\w*)\s*(?:paket\w*)?\b",
        " ",
        t,
    )
    t = re.sub(
        r"\b(?:yükü|yükünü|yuku|yük|yuk|kutuyu|kutusunu|kutu\w*|kargoyu|kargosunu|kargo\w*|paketi|paketini|paket\w*|cismi|nesneyi)\b",
        " ",
        t,
    )
    return re.sub(r"\s+", " ", t).strip()


def kargo_anahtari_bul(ifade, durum):
    """Metindeki kargo/hedef kutusu adını kayıtlı kargolarla eşleştirir ('a kutusunu' / 'kutu a' -> 'kutu a')."""
    temiz = _ek_temizle(ifade)
    kargolar = durum.get("kargolar", {})
    if temiz in kargolar:
        return temiz

    # 'medikal paketi' / 'medical paketi' / 'tıbbi paket' / 'sağlık paketini' / 'paketi al'
    if re.search(r"\b(medikal\w*|medical\w*|tıbbi\w*|tibbi\w*|sağlık\w*|saglik\w*|ilkyardım\w*|ilaç\w*|ilac\w*|paket\w*)\b", temiz):
        if "medikal paket" in kargolar:
            return "medikal paket"

    # 'kutu a' / 'hedef a' / 'kargo a' -> 'kutu a'
    es = re.search(r"\b(?:kutu\w*|hedef\w*|kargo\w*|cisim\w*|nesne\w*|yük\w*|yuk\w*)\s+([a-z0-9çğıöşü]+)\b", temiz)
    if es:
        harf = es.group(1)
        if len(harf) >= 2 and harf[1:] in ("yı", "yi", "ya", "ye", "ı", "i", "a", "e", "nı", "ni"):
            harf = harf[0]
        aday = f"kutu {harf}"
        if aday in kargolar:
            return aday

    # Ters tamlama: 'a kutusunu' / 'b kutusu' / 'a kargosunu' / 'a hedefini' -> 'kutu a'
    es_ters = re.search(r"\b([a-z0-9çğıöşü])\s+(?:kutu\w*|hedef\w*|kargo\w*|cisim\w*|nesne\w*)\b", temiz)
    if es_ters:
        aday = f"kutu {es_ters.group(1)}"
        if aday in kargolar:
            return aday

    for k in kargolar:
        if k in temiz:
            return k
    return None


def isaret_anahtari_bul(ifade, isaretler, bulunamayan_don=False):
    """
    Metindeki hedef işaret/konum adını mevcut işaretlerle eşleştirir.
    bulunamayan_don=True ise (eslesen_veya_None, bulunamayan_aday_veya_None) döner.
    """
    temiz = duzelt(ifade)
    temiz = re.sub(
        r"\b(al|alıp|alip|topla|yakala|tut|götür|gotur|taşı|tasi|bırak|birak|indir|sal|teslim|et|naklet|koy|yerleştir|ve|ile|lütfen|hemen|buraya|burada|olduğun|yere)\b",
        " ",
        temiz,
    )
    temiz = re.sub(
        r"\b(konumundan|noktasından|işaretinden|bölgesinden|konumuna|noktasına|işaretine|bölgesine|yanına|doğru|konumu|noktası|işareti|bölgesi|işaret|isaret|nokta|konum|bölge|olarak|diye)\b",
        " ",
        temiz,
    )
    temiz = re.sub(r"\s+", " ", temiz).strip()

    if not temiz:
        return (None, None) if bulunamayan_don else None

    # Kelime sınırıyla üs/ev/merkez kontrolü ('b yi üsse' gibi ifadelerde bile doğru çalışır)
    if re.search(r"\b(üs|us|üsse|usse|ev|eve|evine|başlangıç|baslangic|başlangıca|merkez|merkeze)\b", temiz):
        return ("üs", None) if bulunamayan_don else "üs"

    for ad in sorted(isaretler.keys(), key=len, reverse=True):
        if ad != "üs" and ad in temiz:
            return (ad, None) if bulunamayan_don else ad

    kelimeler = [w for w in temiz.split() if w not in ("ya", "ye", "a", "e", "yı", "yi", "yu", "yü", "ı", "i", "u", "ü", "da", "de", "dan", "den", "na", "ne", "nın", "nin")]
    # Not: tek başına hedef harfi 'a' veya 'e' olabilir ('a ya bırak' -> ['a', 'ya'] -> 'a' korunmalı!)
    ham_kel = temiz.split()
    adaylar = []
    idx = 0
    while idx < len(ham_kel):
        w = ham_kel[idx]
        if w in ("ya", "ye", "yı", "yi", "yu", "yü", "dan", "den", "tan", "ten", "na", "ne", "nın", "nin", "da", "de"):
            idx += 1
            continue
        if w in ("a", "e", "ı", "i") and idx > 0 and ham_kel[idx - 1] not in ("ya", "ye", "yı", "yi") and len(ham_kel[idx - 1]) == 1:
            # önceki harfin eki ('b e')
            idx += 1
            continue
        harf = w
        if len(harf) >= 2 and re.fullmatch(r"[a-zçğıöşü](?:ya|ye|a|e|yı|yi|ı|i|na|ne|da|de)", harf):
            harf = harf[0]
        adaylar.append(harf)
        idx += 1

    for h in reversed(adaylar):
        if f"işaret {h}" in isaretler:
            return (f"işaret {h}", None) if bulunamayan_don else f"işaret {h}"
        if f"hedef {h}" in isaretler:
            return (f"hedef {h}", None) if bulunamayan_don else f"hedef {h}"
        if h in isaretler:
            return (h, None) if bulunamayan_don else h

    bilinmeyen = " ".join(adaylar).strip() if adaylar else (kelimeler[-1] if kelimeler else None)
    return (None, bilinmeyen) if bulunamayan_don else None


def kargo_komut_coz(metin, durum=None, hafiza_dosya=HAFIZA_DOSYASI):
    """
    İşaret bırakma ve fiziksel kargo alma/bırakma/taşıma komutlarını çözer.
    Standart uçuş veya diğer otonom komutlarda None döner.
    """
    m = duzelt(metin)
    if not m:
        return None

    durum = durum or kargo_durumu_yukle()
    isaretler = tum_isaretleri_getir(hafiza_dosya)

    # 1) İşaret Bırakma (Waypoint): yönelme eki ('işaretine', 'noktasına') veya hareket/hız fiili varsa tetiklenmez
    kargo_kelimesi_var = bool(_KARGO_NESNE_RE.search(m)) or bool(
        re.search(r"\b(al|alıp|alip|götür|gotur|taşı|tasi|teslim|naklet)\b", m)
    )
    yonelim_veya_hareket = bool(
        re.search(r"\b(işaretine|isaretine|noktasına|noktasina|konumuna|bölgesine|git\w*|ilerle\w*|uç\w*|dön\w*|hız\w*|sürat\w*|kalk\w*)\b", m)
    )
    isaret_fiil = bool(re.search(r"\b(bırak\w*|birak\w*|koy\w*|ekle\w*|işaretle\w*|isaretle\w*|kaydet\w*)\b", m)) or (
        bool(re.search(r"\b(buraya|burayı|burayi)\b", m)) and bool(re.search(r"\byap\b", m))
    )
    if (
        not kargo_kelimesi_var
        and not yonelim_veya_hareket
        and re.search(r"\b(işaret|isaret|işareti|isareti|nokta|noktayı|pin|bayrak|bayrağı)\b", m)
        and isaret_fiil
    ):
        temiz_ad = re.sub(
            r"\b(buraya|burayı|burayi|şuraya|suraya|burada|bu\s+noktaya|bu\s+noktayı|mevcut\s+konuma|yeni|bir|tane|adet|hemen|şimdi|ekstra|başka|baska|olarak|diye|bırak\w*|birak\w*|koy\w*|ekle\w*|işaretle\w*|isaretle\w*|yap\w*|kaydet\w*|işareti|isareti|işaret|isaret|noktası|noktasi|nokta|bayrağı|bayragi|bayrak|pin|konumu)\b",
            " ",
            m,
        )
        temiz_ad = re.sub(r"\s+", " ", temiz_ad).strip()
        if temiz_ad:
            ad = f"işaret {temiz_ad}" if len(temiz_ad.split()) == 1 else temiz_ad
        else:
            ad = next((f"işaret {h}" for h in ("d", "e", "f", "g", "h") if f"işaret {h}" not in isaretler), f"işaret {len(isaretler) + 1}")
        return {"eylem": "isaret_birak", "ad": ad}

    # 2) Uçtan Uca Kargo Taşıma (Pick-and-Place)
    tasima_fiili = re.search(r"\b(götür\w*|gotur\w*|taşı\w*|tasi\w*|teslim\s+et\w*|naklet\w*|ulaştır\w*)\b", m)
    al_ve_birak = re.search(r"\b(al|alıp|alip|topla\w*|yakala\w*|kavra\w*)\b", m) and re.search(
        r"\b(bırak\w*|birak\w*|götür\w*|gotur\w*|taşı\w*|tasi\w*|teslim\w*|yerleştir\w*)\b", m
    )
    if tasima_fiili or al_ve_birak:
        kargo = kargo_anahtari_bul(m, durum)
        ayir = re.search(r"(?:alıp|alip|al\s+ve|konumundan|noktasından|işaretinden|alıp\s+da)\s+(.+)$", m)
        hedef_parca = ayir.group(1) if ayir else _kargo_adini_cikart(m)
        hedef, bilinmeyen = isaret_anahtari_bul(hedef_parca, isaretler, bulunamayan_don=True)
        if kargo and hedef:
            return {"eylem": "kargo_tasi", "kargo": kargo, "hedef": hedef}
        if kargo and bilinmeyen:
            mevcut = ", ".join(isaretler.keys())
            return {"eylem": "hata", "sebep": f"Hedef işaret ('{bilinmeyen}') bulunamadı. Mevcut işaretler: {mevcut}."}
        if kargo:
            return {"eylem": "hata", "sebep": f"'{durum['kargolar'][kargo]['ad']}' nereye götürülecek belirtilmedi. Mevcut işaretler: {', '.join(isaretler.keys())}."}

    # 3) Tek Başına Kargo Alma (Pick): "kutu a'yı al", "a kutusunu al", "medical paketi al", "paketi al"
    if re.search(r"\b(al|alıver|topla\w*|yakala\w*|tut\w*|kavra\w*|yükle\w*)\b", m) and _KARGO_NESNE_RE.search(m):
        kargo = kargo_anahtari_bul(m, durum)
        if kargo:
            return {"eylem": "kargo_al", "kargo": kargo}

    # 4) Tek Başına Kargo Bırakma (Drop / Place): "yükü bırak", "kutu b'yi üsse bırak", "b işaretine bırak"
    hedefe_birak = bool(re.search(r"\b(işaretine|isaretine|noktasına|noktasina|konumuna|üsse|usse)\b", m))
    if re.search(r"\b(bırak\w*|birak\w*|indir\w*|sal\w*|teslim\s+et\w*|boşalt\w*|yerleştir\w*)\b", m) and (_KARGO_NESNE_RE.search(m) or hedefe_birak):
        if re.search(r"\b(buraya|burada|olduğun\s+yere)\b", m):
            return {"eylem": "kargo_birak", "hedef": None}
        hedef_parca = _kargo_adini_cikart(m)
        hedef, bilinmeyen = isaret_anahtari_bul(hedef_parca, isaretler, bulunamayan_don=True)
        if bilinmeyen and not hedef:
            mevcut = ", ".join(isaretler.keys())
            return {"eylem": "hata", "sebep": f"Hedef işaret ('{bilinmeyen}') bulunamadı. Mevcut işaretler: {mevcut}."}
        return {"eylem": "kargo_birak", "hedef": hedef}

    return None


def kargo_gorev_planla(
    komut,
    mevcut_xy,
    irtifa,
    batarya_yuzde=None,
    engeller=None,
    max_yaricap=50.0,
    pay=1.5,
    durum=None,
    hafiza_dosya=HAFIZA_DOSYASI,
):
    """
    Kargo alma / bırakma / uçtan uca taşıma komutunu 3B kule kaçınma, kıskaç güvenlik kilidi ve
    ağırlığa duyarlı Dinamik Enerji Bütçesi (Smart RTH) ile ön-uçuşta doğrular ve adım adım plan üretir.
    Döner: (ok, plan_dict_veya_None, mesaj)
    """
    engeller = list(engeller or [])
    durum = durum if durum is not None else kargo_durumu_yukle()
    isaretler = tum_isaretleri_getir(hafiza_dosya)
    eylem = komut["eylem"]
    tasinan = durum.get("tasinan_yuk")

    if eylem == "hata":
        return False, None, komut.get("sebep", "Geçersiz kargo/hedef komutu.")

    if eylem == "isaret_birak":
        return True, {"eylem": "isaret_birak", "ad": komut["ad"], "nokta": (round(mevcut_xy[0], 2), round(mevcut_xy[1], 2), round(irtifa, 2))}, f"İşaret kaydedilecek: '{komut['ad']}'"

    if eylem == "kargo_al":
        if tasinan is not None:
            return False, None, f"Kıskaç dolu ('{durum['kargolar'][tasinan]['ad']}' taşınıyor). Önce mevcut yükü bırakın."
        k_ad = komut["kargo"]
        kargo = durum["kargolar"].get(k_ad)
        if not kargo:
            return False, None, f"Kargo bulunamadı: '{k_ad}'"
        hedef_xy = (kargo["x"], kargo["y"])
        rota, bilgi = kacinma_rotasi_hesapla(mevcut_xy, hedef_xy, irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
        if rota is None:
            return False, None, f"Kargo rotası güvensiz: {bilgi}"
        if batarya_yuzde is not None and batarya_yuzde >= 0:
            gerekli, donus_m = gerekli_donus_pili(hedef_xy, irtifa, engeller=engeller, max_yaricap=max_yaricap, pay=pay, yuk_kg=kargo["agirlik_kg"])
            if float(batarya_yuzde) < gerekli:
                return False, None, f"Yüklü enerji bütçesi yetersiz: {kargo['ad']} ({kargo['agirlik_kg']} kg) ile dönüş ({donus_m} m) için en az %{gerekli} pil gerekir (mevcut: %{batarya_yuzde})."
        plan = {
            "eylem": "kargo_al",
            "kargo": k_ad,
            "kargo_bilgi": kargo,
            "rota_al": rota,
            "bilgi": bilgi,
            "asama_sayisi": len(rota) + 2,
        }
        return True, plan, f"{kargo['ad']} ({kargo['agirlik_kg']} kg) alma planı hazır ({bilgi})"

    if eylem == "kargo_birak":
        if tasinan is None:
            return False, None, "Taşınan yük bulunmuyor (kıskaç boş)."
        kargo = durum["kargolar"][tasinan]
        hedef_ad = komut.get("hedef")
        if hedef_ad:
            if hedef_ad not in isaretler:
                return False, None, f"Bırakma işareti bulunamadı: '{hedef_ad}'"
            hedef_xy = (isaretler[hedef_ad]["x"], isaretler[hedef_ad]["y"])
            rota, bilgi = kacinma_rotasi_hesapla(mevcut_xy, hedef_xy, irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
            if rota is None:
                return False, None, f"Bırakma rotası güvensiz: {bilgi}"
        else:
            hedef_ad = "mevcut konum"
            hedef_xy = (round(mevcut_xy[0], 2), round(mevcut_xy[1], 2))
            rota, bilgi = [], "Mevcut konumda bırakma"
        plan = {
            "eylem": "kargo_birak",
            "kargo": tasinan,
            "kargo_bilgi": kargo,
            "hedef_ad": hedef_ad,
            "hedef_xy": hedef_xy,
            "rota_birak": rota,
            "bilgi": bilgi,
        }
        return True, plan, f"{kargo['ad']} -> '{hedef_ad}' bırakma planı hazır ({bilgi})"

    if eylem == "kargo_tasi":
        if tasinan is not None:
            return False, None, f"Kıskaç dolu ('{durum['kargolar'][tasinan]['ad']}' taşınıyor). Önce mevcut yükü bırakın."
        k_ad = komut["kargo"]
        h_ad = komut["hedef"]
        kargo = durum["kargolar"].get(k_ad)
        if not kargo:
            return False, None, f"Kargo bulunamadı: '{k_ad}'"
        if h_ad not in isaretler:
            return False, None, f"Teslimat işareti bulunamadı: '{h_ad}'"
        k_xy = (kargo["x"], kargo["y"])
        h_xy = (isaretler[h_ad]["x"], isaretler[h_ad]["y"])

        rota1, bilgi1 = kacinma_rotasi_hesapla(mevcut_xy, k_xy, irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
        if rota1 is None:
            return False, None, f"Alma rotası güvensiz: {bilgi1}"
        rota2, bilgi2 = kacinma_rotasi_hesapla(k_xy, h_xy, irtifa, engeller, max_yaricap=max_yaricap, pay=pay)
        if rota2 is None:
            return False, None, f"Teslimat rotası güvensiz: {bilgi2}"

        # Ön-uçuş yüklü enerji bütçesi (gidiş + yüklü taşıma + eve dönüş)
        if batarya_yuzde is not None and batarya_yuzde >= 0:
            tasima_m = _rota_uzunlugu(k_xy, rota2)
            yuklu_pay = tasima_m * 0.28 * (1.0 + kargo["agirlik_kg"] * 0.50)
            donus_pil, donus_m = gerekli_donus_pili(h_xy, irtifa, engeller=engeller, max_yaricap=max_yaricap, pay=pay, yuk_kg=0.0)
            toplam_gerekli = round(donus_pil + yuklu_pay, 1)
            if float(batarya_yuzde) < toplam_gerekli:
                return (
                    False,
                    None,
                    f"Kargo taşıma enerji bütçesi yetersiz: {kargo['ad']} ({kargo['agirlik_kg']} kg) -> '{h_ad}' + dönüş ({donus_m} m) için en az %{toplam_gerekli} pil gerekir (mevcut: %{batarya_yuzde}).",
                )

        plan = {
            "eylem": "kargo_tasi",
            "kargo": k_ad,
            "kargo_bilgi": kargo,
            "hedef_ad": h_ad,
            "hedef_xy": h_xy,
            "rota_al": rota1,
            "rota_birak": rota2,
            "bilgi": f"Al: {bilgi1} | Bırak: {bilgi2}",
        }
        return True, plan, f"{kargo['ad']} ({kargo['agirlik_kg']} kg) -> '{h_ad}' otonom taşıma planı hazır"

    return False, None, "Desteklenmeyen kargo eylemi."


def _rota_uzunlugu(bas, rota):
    if not rota:
        return 0.0
    noktalar = [bas] + list(rota)
    return sum(math.hypot(noktalar[i + 1][0] - noktalar[i][0], noktalar[i + 1][1] - noktalar[i][1]) for i in range(len(noktalar) - 1))


def kargo_durum_guncelle(durum, eylem, kargo_ad=None, yeni_xy=None, dosya=KARGO_DOSYASI):
    """Kargo alındı veya bırakıldı bilgisini kalıcı JSON durumuna işler."""
    if eylem == "al" and kargo_ad in durum["kargolar"]:
        durum["tasinan_yuk"] = kargo_ad
        durum["kargolar"][kargo_ad]["durum"] = "taşınıyor"
    elif eylem == "birak" and durum.get("tasinan_yuk") is not None:
        k = durum["tasinan_yuk"]
        if yeni_xy is not None:
            durum["kargolar"][k]["x"] = round(float(yeni_xy[0]), 2)
            durum["kargolar"][k]["y"] = round(float(yeni_xy[1]), 2)
        durum["kargolar"][k]["durum"] = "teslim edildi"
        durum["tasinan_yuk"] = None
    kargo_durumu_kaydet(durum, dosya)
    return durum


if __name__ == "__main__":
    eng = [
        {"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0},
        {"ad": "Doğu Yasaklı Bölge", "x": 0.0, "y": 12.0, "yaricap": 3.0, "max_irtifa": 25.0},
    ]
    d = copy.deepcopy(VARSAYILAN_KARGOLAR)
    print("=== İŞARET (WAYPOINT) VE FİZİKSEL KARGO TAŞIMA (PICK-AND-PLACE) TESTİ (v5.1) ===")
    for cumle in [
        "buraya d işareti bırak",
        "kutu a'yı al ve b işaretine götür",
        "medikal paketi al",
        "yükü bırak",
    ]:
        k = kargo_komut_coz(cumle, durum=d, hafiza_dosya=None)
        ok, plan, msg = kargo_gorev_planla(k, (0.0, 0.0), 10.0, batarya_yuzde=80, engeller=eng, durum=d, hafiza_dosya=None)
        print(f"  Komut : '{cumle}'")
        print(f"  Çözüm : {k} -> {'ONAY' if ok else 'RED'} | {msg}")
        if ok and plan and plan["eylem"] == "kargo_tasi":
            print(f"    Alma rotası     : {plan['rota_al']}")
            print(f"    Teslimat rotası : {plan['rota_birak']}")
