import argparse
import csv
import difflib
import glob
import json
import os
import shutil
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
    """
    Katman 2 — Hedef cümle ile duyulan metin arasındaki hibrit benzerlik puanı (0.0 - 1.0).
    Karakter benzerliği + kelime örtüşmesini birleştirir; troll/alakasız cümleleri yakalar.
    """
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
    """Katman 3 — Konuşmacı red oranı %30 üstündeyse tüm paket karantinada reddedilir."""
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


def paket_denetle(zip_yol, cevirici=None, birlestir=False, hedef_klasor="ses_verisi"):
    """
    Tek bir gönüllü ZIP paketini 3 katmanlı Anti-Troll süzgecinden geçirir.
    cevirici: wav_yol -> str fonksiyonu (None ise ses_test.yaziya_cevir kullanılır).
    """
    if cevirici is None:
        from ses_test import yaziya_cevir
        cevirici = yaziya_cevir

    paket_ad = os.path.basename(zip_yol)
    sonuclar = []
    onayli_dosyalar = []
    red_sayisi = 0
    supheli_sayisi = 0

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
                supheli_sayisi += 1
            else:
                red_sayisi += 1
            sonuclar.append((paket_ad, konusmaci, wav_ad, hedef_cumle, duyulan, round(skor, 3), karar))

        guvenilir, guven_puani = konusmaci_guvenilir_mi(len(satirlar), red_sayisi)

        eklenen = 0
        if birlestir and guvenilir and onayli_dosyalar:
            os.makedirs(hedef_klasor, exist_ok=True)
            sira = _sonraki_kayit_no(hedef_klasor)
            tsv_hedef = os.path.join(hedef_klasor, "etiketler.tsv")
            tsv_temiz = os.path.join(hedef_klasor, "etiketler_temiz.tsv")
            with open(tsv_hedef, "a", encoding="utf-8") as f1, open(tsv_temiz, "a", encoding="utf-8") as f2:
                for kaynak_wav, cumle in onayli_dosyalar:
                    yeni_ad = f"kayit_{sira:04d}.wav"
                    yeni_yol = os.path.join(hedef_klasor, yeni_ad)
                    shutil.copy2(kaynak_wav, yeni_yol)
                    rel = f"{hedef_klasor}/{yeni_ad}"
                    f1.write(f"{rel}\t{cumle}\n")
                    f2.write(f"{rel}\t{cumle}\n")
                    sira += 1
                    eklenen += 1

    return {
        "paket": paket_ad,
        "konusmaci": konusmaci,
        "toplam": len(satirlar),
        "onay": len(onayli_dosyalar),
        "supheli": supheli_sayisi,
        "red": red_sayisi,
        "guven_puani": guven_puani,
        "guvenilir": guvenilir,
        "eklenen": eklenen,
        "satirlar": sonuclar,
    }


def _rapor_yaz(tum_satirlar):
    os.makedirs(os.path.dirname(RAPOR_CSV), exist_ok=True)
    with open(RAPOR_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["paket", "konusmaci", "dosya", "hedef_cumle", "duyulan_metin", "benzerlik", "karar"])
        w.writerows(tum_satirlar)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="3 Katmanlı Anti-Troll Ses Kalite Denetçisi")
    p.add_argument("--klasor", default="gelen_sesler", help="Karantina ZIP klasörü")
    p.add_argument("--birlestir", action="store_true", help="Güvenilir konuşmacıların temiz kayıtlarını ses_verisi/ içine ekler")
    args = p.parse_args()

    os.makedirs(args.klasor, exist_ok=True)
    zipler = sorted(glob.glob(os.path.join(args.klasor, "*.zip")))
    if not zipler:
        print(f"'{args.klasor}/' içinde incelenecek .zip paketi yok.")
        print("Google Drive 'IHA_Karantina_Sesler' klasöründen gelen .zip dosyalarını buraya kopyalayın.")
        raise SystemExit(0)

    islenen = _islenenleri_oku()
    tum_satirlar = []
    print(f"=== 3 KATMANLI ANTİ-TROLL KARANTİNA DENETİMİ ({len(zipler)} paket) ===\n")

    for z in zipler:
        ad = os.path.basename(z)
        if args.birlestir and ad in islenen:
            print(f"  [ATLANDI] {ad} daha önce birleştirilmiş.")
            continue
        ozet = paket_denetle(z, birlestir=args.birlestir)
        if "hata" in ozet:
            print(f"  [HATA] {ad}: {ozet['hata']}")
            continue
        durum = "GUVENILIR" if ozet["guvenilir"] else "KARANTINA_RED (TROLL/DUSUK KALITE)"
        print(
            f"  [{durum}] {ad} ({ozet['konusmaci']}) | "
            f"Onay: {ozet['onay']}/{ozet['toplam']} | Şüpheli: {ozet['supheli']} | Red: {ozet['red']} | "
            f"Güven: %{ozet['guven_puani']*100:.1f}"
        )
        if args.birlestir:
            if ozet["guvenilir"] and ozet["eklenen"] > 0:
                islenen.add(ad)
                hedef_arsiv = os.path.join(args.klasor, "islenenler")
                os.makedirs(hedef_arsiv, exist_ok=True)
                shutil.move(z, os.path.join(hedef_arsiv, ad))
                print(f"    -> {ozet['eklenen']} temiz kayıt ses_verisi/ içine eklendi (arşiv: islenenler/).")
            elif not ozet["guvenilir"]:
                cop_klasor = os.path.join(args.klasor, "cop_troll")
                os.makedirs(cop_klasor, exist_ok=True)
                shutil.move(z, os.path.join(cop_klasor, ad))
                print("    -> Düşük kaliteli/troll paket cop_troll/ klasörüne taşındı.")
        tum_satirlar.extend(ozet["satirlar"])

    if tum_satirlar:
        _rapor_yaz(tum_satirlar)
        print(f"\nAyrıntılı denetim raporu: {RAPOR_CSV}")
    if args.birlestir:
        _islenenleri_yaz(islenen)
