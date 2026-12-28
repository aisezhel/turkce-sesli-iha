import argparse
import csv
import difflib
import glob
import json
import os
import shutil
import subprocess
import tempfile
import wave
import zipfile
import numpy as np

from onnx_motor import duzelt

# 3 Katmanlı Anti-Troll ve Ses Kalite Eşikleri
MIN_SURE_SN = 0.35
MAKS_SURE_SN = 6.00
MIN_RMS = 0.008
MAKS_KIRPMA_ORANI = 0.12
ONAY_BENZERLIK = 0.62
SUPHELI_BENZERLIK = 0.42
MAKS_KONUSMACI_RED_ORANI = 0.30

ISLENEN_LOG = "gelen_sesler/islenen_paketler.json"
RAPOR_CSV = "gelen_sesler/karantina_raporu.csv"


def ses_fizik_kontrol(wav_yol):
    """
    Katman 1 — Akustik Fizik Denetimi:
    Çok kısa/uzun, sessiz (kapalı mikrofon) veya aşırı kırpılmış (üfleme/bağırış)
    kayıtları Whisper çalıştırmadan önce eler.
    """
    try:
        with wave.open(wav_yol, "rb") as w:
            sr = w.getframerate()
            kanal = w.getnchannels()
            n = w.getnframes()
            ham = w.readframes(n)
    except Exception as e:
        return False, f"Bozuk WAV ({e})", {}

    if sr != 16000 or kanal != 1:
        return False, f"Geçersiz biçim ({sr} Hz, {kanal} kanal; 16000 Hz mono gerekir)", {}

    sure = n / float(sr)
    if sure < MIN_SURE_SN:
        return False, f"Çok kısa kayıt ({sure:.2f} sn < {MIN_SURE_SN} sn)", {"sure": sure}
    if sure > MAKS_SURE_SN:
        return False, f"Çok uzun kayıt ({sure:.2f} sn > {MAKS_SURE_SN} sn)", {"sure": sure}

    ses = np.frombuffer(ham, dtype=np.int16).astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(ses ** 2)))
    kirpma = float(np.mean(np.abs(ses) >= 0.99))
    metrik = {"sure": round(sure, 2), "rms": round(rms, 4), "kirpma": round(kirpma, 4)}

    if rms < MIN_RMS:
        return False, f"Sessiz/çok kısık kayıt (RMS={rms:.4f})", metrik
    if kirpma > MAKS_KIRPMA_ORANI:
        return False, f"Aşırı kırpılma/bağırış (kırpma=%{kirpma*100:.1f})", metrik

    return True, "FIZIK_OK", metrik


def metin_benzerlik(hedef, duyulan):
    """Katman 2 — Hedef cümle ile duyulan metin arasındaki hibrit benzerlik puanı (0.0 - 1.0)."""
    h = duzelt(hedef)
    d = duzelt(duyulan)
    if not h or not d:
        return 0.0
    harf_skor = difflib.SequenceMatcher(None, h, d).ratio()
    hk = set(h.split())
    dk = set(d.split())
    kelime_skor = len(hk & dk) / float(max(len(hk | dk), 1))
    return 0.65 * harf_skor + 0.35 * kelime_skor


def kayit_karari(hedef, duyulan):
    skor = metin_benzerlik(hedef, duyulan)
    if skor >= ONAY_BENZERLIK:
        return "ONAY", skor
    if skor >= SUPHELI_BENZERLIK:
        return "SUPHELI", skor
    return "TROLL_RED", skor


def konusmaci_guvenilir_mi(toplam, red_sayisi):
    """Katman 3 — Konuşmacı red oranı %30 üstündeyse tüm paket reddedilir."""
    if toplam <= 0:
        return False, 0.0
    red_orani = red_sayisi / float(toplam)
    guven_puani = 1.0 - red_orani
    return (red_orani <= MAKS_KONUSMACI_RED_ORANI), guven_puani


def _sonraki_kayit_no(hedef_klasor="ses_verisi"):
    mevcut = glob.glob(os.path.join(hedef_klasor, "kayit_*.wav"))
    maks = 0
    for yol in mevcut:
        ad = os.path.basename(yol)
        sayi = "".join(c for c in ad if c.isdigit())
        if sayi:
            maks = max(maks, int(sayi))
    return maks + 1


def _islenenleri_oku():
    if os.path.exists(ISLENEN_LOG):
        with open(ISLENEN_LOG, encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def _islenenleri_yaz(kume):
    os.makedirs(os.path.dirname(ISLENEN_LOG), exist_ok=True)
    with open(ISLENEN_LOG, "w", encoding="utf-8") as f:
        json.dump(sorted(kume), f, ensure_ascii=False, indent=2)


def _supheli_liste_oku(supheli_klasor):
    meta_yol = os.path.join(supheli_klasor, "liste.json")
    if os.path.exists(meta_yol):
        try:
            return json.load(open(meta_yol, encoding="utf-8"))
        except Exception:
            return []
    return []


def _supheli_liste_yaz(supheli_klasor, kayitlar):
    os.makedirs(supheli_klasor, exist_ok=True)
    meta_yol = os.path.join(supheli_klasor, "liste.json")
    with open(meta_yol, "w", encoding="utf-8") as f:
        json.dump(kayitlar, f, ensure_ascii=False, indent=2)


def paket_denetle(
    zip_yol,
    cevirici=None,
    birlestir=False,
    hedef_klasor="ses_verisi",
    supheli_klasor=None,
):
    """
    Tek bir gönüllü ZIP paketini 3 katmanlı Anti-Troll süzgecinden geçirir.
    birlestir=True ise:
      - ONAY kayıtları doğrudan ses_verisi/ içine eklenir.
      - SUPHELI kayıtlar yalnızca supheliler/ klasörüne WAV olarak çıkarılır.
      - TROLL_RED kayıtlar veri setine sokulmaz (atılır).
    """
    if cevirici is None:
        from ses_test import yaziya_cevir
        cevirici = yaziya_cevir

    paket_ad = os.path.basename(zip_yol)
    if supheli_klasor is None:
        supheli_klasor = os.path.join(os.path.dirname(os.path.abspath(zip_yol)), "supheliler")

    sonuclar = []
    onayli_dosyalar = []
    supheli_dosyalar = []
    red_sayisi = 0

    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(zip_yol, "r") as z:
            z.extractall(tmp)

        tsv_yol = os.path.join(tmp, "etiketler.tsv")
        if not os.path.exists(tsv_yol):
            return {"paket": paket_ad, "guvenilir": False, "hata": "etiketler.tsv bulunamadı"}

        konusmaci = paket_ad.replace(".zip", "")
        meta_yol = os.path.join(tmp, "meta.json")
        if os.path.exists(meta_yol):
            try:
                konusmaci = json.load(open(meta_yol, encoding="utf-8")).get("konusmaci", konusmaci)
            except Exception:
                pass

        satirlar = []
        with open(tsv_yol, encoding="utf-8") as f:
            for s in csv.reader(f, delimiter="\t"):
                if len(s) >= 2:
                    satirlar.append((s[0], s[1]))

        for wav_ad, hedef_cumle in satirlar:
            wav_yol = os.path.join(tmp, wav_ad)
            if not os.path.exists(wav_yol):
                red_sayisi += 1
                sonuclar.append((paket_ad, konusmaci, wav_ad, hedef_cumle, "-", 0.0, "EKSIK_DOSYA"))
                continue

            fizik_ok, fizik_sebep, _ = ses_fizik_kontrol(wav_yol)
            if not fizik_ok:
                red_sayisi += 1
                sonuclar.append((paket_ad, konusmaci, wav_ad, hedef_cumle, "-", 0.0, f"FIZIK_RED: {fizik_sebep}"))
                continue

            duyulan = cevirici(wav_yol) or ""
            karar, skor = kayit_karari(hedef_cumle, duyulan)
            if karar == "ONAY":
                onayli_dosyalar.append((wav_yol, hedef_cumle))
            elif karar == "SUPHELI":
                supheli_dosyalar.append((wav_yol, wav_ad, hedef_cumle, duyulan, round(skor, 3)))
            else:
                red_sayisi += 1
            sonuclar.append((paket_ad, konusmaci, wav_ad, hedef_cumle, duyulan, round(skor, 3), karar))

        guvenilir, guven_puani = konusmaci_guvenilir_mi(len(satirlar), red_sayisi)

        eklenen = 0
        supheli_ayrilan = 0
        if birlestir and guvenilir:
            if onayli_dosyalar:
                os.makedirs(hedef_klasor, exist_ok=True)
                sira = _sonraki_kayit_no(hedef_klasor)
                tsv_hedef = os.path.join(hedef_klasor, "etiketler.tsv")
                tsv_temiz = os.path.join(hedef_klasor, "etiketler_temiz.tsv")
                with open(tsv_hedef, "a", encoding="utf-8") as f1, open(tsv_temiz, "a", encoding="utf-8") as f2:
                    for kaynak_wav, cumle in onayli_dosyalar:
                        yeni_ad = f"kayit_{sira:04d}.wav"
                        shutil.copy2(kaynak_wav, os.path.join(hedef_klasor, yeni_ad))
                        rel = f"{hedef_klasor}/{yeni_ad}"
                        f1.write(f"{rel}\t{cumle}\n")
                        f2.write(f"{rel}\t{cumle}\n")
                        sira += 1
                        eklenen += 1

            if supheli_dosyalar:
                os.makedirs(supheli_klasor, exist_ok=True)
                mevcut_sup = _supheli_liste_oku(supheli_klasor)
                mevcut_adlar = {x["dosya"] for x in mevcut_sup}
                temiz_paket = paket_ad.replace(".zip", "")
                for kaynak_wav, wav_ad, cumle, duyulan, skor in supheli_dosyalar:
                    hedef_ad = f"{temiz_paket}__{os.path.basename(wav_ad)}"
                    if hedef_ad in mevcut_adlar:
                        continue
                    shutil.copy2(kaynak_wav, os.path.join(supheli_klasor, hedef_ad))
                    mevcut_sup.append({
                        "dosya": hedef_ad,
                        "paket": paket_ad,
                        "konusmaci": konusmaci,
                        "hedef_cumle": cumle,
                        "duyulan_metin": duyulan,
                        "benzerlik": skor,
                    })
                    mevcut_adlar.add(hedef_ad)
                    supheli_ayrilan += 1
                _supheli_liste_yaz(supheli_klasor, mevcut_sup)

    return {
        "paket": paket_ad,
        "konusmaci": konusmaci,
        "toplam": len(satirlar),
        "onay": len(onayli_dosyalar),
        "supheli": len(supheli_dosyalar),
        "red": red_sayisi,
        "guven_puani": guven_puani,
        "guvenilir": guvenilir,
        "eklenen": eklenen,
        "supheli_ayrilan": supheli_ayrilan,
        "satirlar": sonuclar,
    }


def _rapor_yaz(tum_satirlar):
    os.makedirs(os.path.dirname(RAPOR_CSV), exist_ok=True)
    with open(RAPOR_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["paket", "konusmaci", "dosya", "hedef_cumle", "duyulan_metin", "benzerlik", "karar"])
        w.writerows(tum_satirlar)


def _wav_cal(wav_yol):
    for oynatici in ("paplay", "aplay"):
        if shutil.which(oynatici):
            subprocess.run([oynatici, wav_yol], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            return True
    print("  (Ses oynatıcı bulunamadı: paplay/aplay yok, yalnızca metin gösteriliyor.)")
    return False


def _eski_arsivden_suphelileri_aktar(klasor="gelen_sesler"):
    """Daha önceki sürümden kalan islenenler/*.zip içindeki SUPHELI sesleri supheliler/ klasörüne taşır ve ZIP'i siler."""
    supheli_klasor = os.path.join(klasor, "supheliler")
    if not os.path.exists(RAPOR_CSV):
        return 0
    arsiv_klasor = os.path.join(klasor, "islenenler")
    if not os.path.isdir(arsiv_klasor):
        return 0

    mevcut_sup = _supheli_liste_oku(supheli_klasor)
    mevcut_adlar = {x["dosya"] for x in mevcut_sup}
    aktarilan = 0
    silinecek_zipler = set()

    with open(RAPOR_CSV, encoding="utf-8") as f:
        for s in csv.DictReader(f):
            if s["karar"] != "SUPHELI":
                continue
            z_yol = os.path.join(arsiv_klasor, s["paket"])
            if not os.path.exists(z_yol):
                continue
            temiz_paket = s["paket"].replace(".zip", "")
            hedef_ad = f"{temiz_paket}__{os.path.basename(s['dosya'])}"
            if hedef_ad in mevcut_adlar:
                silinecek_zipler.add(z_yol)
                continue
            os.makedirs(supheli_klasor, exist_ok=True)
            try:
                with zipfile.ZipFile(z_yol, "r") as z:
                    with z.open(s["dosya"]) as src, open(os.path.join(supheli_klasor, hedef_ad), "wb") as dst:
                        shutil.copyfileobj(src, dst)
                mevcut_sup.append({
                    "dosya": hedef_ad,
                    "paket": s["paket"],
                    "konusmaci": s["konusmaci"],
                    "hedef_cumle": s["hedef_cumle"],
                    "duyulan_metin": s["duyulan_metin"],
                    "benzerlik": s["benzerlik"],
                })
                mevcut_adlar.add(hedef_ad)
                aktarilan += 1
                silinecek_zipler.add(z_yol)
            except Exception:
                pass

    if aktarilan:
        _supheli_liste_yaz(supheli_klasor, mevcut_sup)
    for z_yol in silinecek_zipler:
        try:
            os.remove(z_yol)
        except OSError:
            pass
    return aktarilan


def supheli_incele(klasor="gelen_sesler", hedef_klasor="ses_verisi"):
    """
    Yalnızca gelen_sesler/supheliler/ klasöründeki bekleyen şüpheli WAV'ları dinletir:
      [e] Onayla -> ses_verisi/ içine taşınır, supheliler/'den silinir.
      [h] Reddet -> supheliler/'den kalıcı olarak silinir.
    """
    aktarilan = _eski_arsivden_suphelileri_aktar(klasor=klasor)
    if aktarilan:
        print(f"Önceki arşiv ZIP'inden {aktarilan} şüpheli kayıt supheliler/ klasörüne taşındı ve eski ZIP temizlendi.\n")

    supheli_klasor = os.path.join(klasor, "supheliler")
    kayitlar = _supheli_liste_oku(supheli_klasor)
    kayitlar = [k for k in kayitlar if os.path.exists(os.path.join(supheli_klasor, k["dosya"]))]

    if not kayitlar:
        print(f"'{supheli_klasor}/' içinde incelenecek bekleyen şüpheli ses yok.")
        return 0

    print(f"=== ŞÜPHELİ SESLER İNCELEME EKRANI ({len(kayitlar)} kayıt · {supheli_klasor}/) ===")
    print("Komutlar: [e] Onayla ve ses_verisi/'ne taşı | [r] Tekrar dinle | [h] Sil/Reddet | [q] Çık\n")

    os.makedirs(hedef_klasor, exist_ok=True)
    sira = _sonraki_kayit_no(hedef_klasor)
    eklenen = 0
    kalanlar = []

    for idx, k in enumerate(kayitlar, 1):
        wav_yol = os.path.join(supheli_klasor, k["dosya"])
        print(f"[{idx}/{len(kayitlar)}] Konuşmacı: {k['konusmaci']} | Dosya: {k['dosya']}")
        print(f"  Hedef cümle   : {k['hedef_cumle']}")
        print(f"  Whisper duydu : {k['duyulan_metin']} (benzerlik: {k['benzerlik']})")
        _wav_cal(wav_yol)

        cik = False
        while True:
            secim = input("  Kararınız [e=ekle / r=tekrar / h=sil / q=çık]: ").strip().lower()
            if secim == "r":
                _wav_cal(wav_yol)
                continue
            if secim == "e":
                yeni_ad = f"kayit_{sira:04d}.wav"
                shutil.move(wav_yol, os.path.join(hedef_klasor, yeni_ad))
                rel = f"{hedef_klasor}/{yeni_ad}"
                for tsv_ad in ("etiketler.tsv", "etiketler_temiz.tsv"):
                    with open(os.path.join(hedef_klasor, tsv_ad), "a", encoding="utf-8") as ft:
                        ft.write(f"{rel}\t{k['hedef_cumle']}\n")
                sira += 1
                eklenen += 1
                print(f"  -> Onaylandı ve taşındı: {rel}")
                break
            if secim in ("h", ""):
                try:
                    os.remove(wav_yol)
                except OSError:
                    pass
                print("  -> Reddedildi ve supheliler/'den silindi.")
                break
            if secim == "q":
                kalanlar.extend(kayitlar[idx - 1:])
                cik = True
                break
        if cik:
            break

    _supheli_liste_yaz(supheli_klasor, kalanlar)
    print(f"\nİnceleme bitti. Eklenen: +{eklenen} | Bekleyen şüpheli: {len(kalanlar)}")
    return eklenen


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="3 Katmanlı Anti-Troll Ses Kalite Denetçisi")
    p.add_argument("--klasor", default="gelen_sesler", help="Karantina ZIP klasörü")
    p.add_argument("--birlestir", action="store_true", help="Temizleri ses_verisi/'ne, şüphelileri supheliler/'e ayırır ve ZIP'i siler")
    p.add_argument("--supheli-incele", action="store_true", help="gelen_sesler/supheliler/ içindeki sesleri dinleyip onaylar veya siler")
    args = p.parse_args()

    if args.supheli_incele:
        supheli_incele(klasor=args.klasor)
        raise SystemExit(0)

    os.makedirs(args.klasor, exist_ok=True)
    zipler = sorted(glob.glob(os.path.join(args.klasor, "*.zip")))
    if not zipler:
        print(f"'{args.klasor}/' içinde incelenecek .zip paketi yok.")
        print("Google Drive'dan otomatik çekmek için: python drive_senkron.py")
        raise SystemExit(0)

    islenen = _islenenleri_oku()
    tum_satirlar = []
    print(f"=== 3 KATMANLI ANTİ-TROLL KARANTİNA DENETİMİ ({len(zipler)} paket) ===\n")

    for z in zipler:
        ad = os.path.basename(z)
        if args.birlestir and ad in islenen:
            print(f"  [ATLANDI] {ad} daha önce işlenmiş (ZIP temizleniyor).")
            os.remove(z)
            continue
        ozet = paket_denetle(z, birlestir=args.birlestir, supheli_klasor=os.path.join(args.klasor, "supheliler"))
        if "hata" in ozet:
            print(f"  [HATA] {ad}: {ozet['hata']}")
            if args.birlestir:
                os.remove(z)
            continue
        durum = "GUVENILIR" if ozet["guvenilir"] else "KARANTINA_RED (TROLL/DUSUK KALITE)"
        print(
            f"  [{durum}] {ad} ({ozet['konusmaci']}) | "
            f"Onay: {ozet['onay']}/{ozet['toplam']} | Şüpheli: {ozet['supheli']} | Red: {ozet['red']} | "
            f"Güven: %{ozet['guven_puani']*100:.1f}"
        )
        if args.birlestir:
            if ozet["guvenilir"]:
                islenen.add(ad)
                print(f"    -> +{ozet['eklenen']} temiz ses ses_verisi/'ne eklendi, {ozet['supheli_ayrilan']} şüpheli supheliler/'e ayrıldı; ZIP silindi.")
            else:
                print("    -> Düşük kaliteli/troll paket reddedildi ve ZIP silindi.")
            os.remove(z)
        tum_satirlar.extend(ozet["satirlar"])

    if tum_satirlar:
        _rapor_yaz(tum_satirlar)
        print(f"\nAyrıntılı denetim raporu: {RAPOR_CSV}")
    if args.birlestir:
        _islenenleri_yaz(islenen)
