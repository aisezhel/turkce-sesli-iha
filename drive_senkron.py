"""
Paket D — Tam Otomatik Google Drive Karantina Senkronizasyonu ve Anti-Troll İş Hattı.
Google Drive 'IHA_Karantina_Sesler' klasöründeki gönüllü ZIP paketlerini indirir,
3 katmanlı Anti-Troll denetiminden geçirir, temiz kayıtları ses_verisi/ içine ekler,
troll/düşük kaliteli paketleri cop_troll/ klasörüne ayırır ve işlenenleri Drive'dan temizler.

Kullanım:
  1) İlk kurulum (tek sefer): python drive_senkron.py --kur
  2) Tam otomatik senkron  : python drive_senkron.py
  3) Sadece indir + denetle: python drive_senkron.py --sadece-indir
  4) Drive'dan silmeden    : python drive_senkron.py --drive-tut
"""

import argparse
import base64
import glob
import json
import os
import secrets
import shutil
import urllib.parse
import urllib.request

from ses_denetle import paket_denetle, _islenenleri_oku, _islenenleri_yaz, _rapor_yaz

AYAR_DOSYASI = "drive_gizli.json"
VARSAYILAN_SCRIPT_URL = (
    "https://script.google.com/macros/s/"
    "AKfycbxwCMt7-lap9va4Al8Q6idAi9QqLFDHSpCvKOyNNC66cyHBnyex6Zu2lPQ6YmWFzcMz/exec"
)


class DriveKopru:
    """Google Apps Script v2 uç noktasıyla saf Python standart kütüphanesi üzerinden haberleşir."""

    def __init__(self, script_url, anahtar, zaman_asimi=60):
        self.script_url = script_url.strip()
        self.anahtar = anahtar.strip()
        self.zaman_asimi = zaman_asimi

    def listele(self):
        q = urllib.parse.urlencode({"aksiyon": "listele", "anahtar": self.anahtar})
        url = f"{self.script_url}?{q}"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=self.zaman_asimi) as r:
            veri = json.loads(r.read().decode("utf-8"))
        if not veri.get("ok"):
            raise RuntimeError(veri.get("hata", "Drive listeleme hatası."))
        return veri.get("dosyalar", [])

    def indir(self, dosya_id):
        q = urllib.parse.urlencode({"aksiyon": "indir", "id": dosya_id, "anahtar": self.anahtar})
        url = f"{self.script_url}?{q}"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=self.zaman_asimi) as r:
            veri = json.loads(r.read().decode("utf-8"))
        if not veri.get("ok"):
            raise RuntimeError(veri.get("hata", "Drive indirme hatası."))
        return veri["ad"], base64.b64decode(veri["zipBase64"])

    def sil(self, dosya_id):
        govde = json.dumps({"aksiyon": "sil", "id": dosya_id, "anahtar": self.anahtar}).encode("utf-8")
        req = urllib.request.Request(
            self.script_url,
            data=govde,
            headers={"Content-Type": "text/plain; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.zaman_asimi) as r:
            veri = json.loads(r.read().decode("utf-8"))
        if not veri.get("ok"):
            raise RuntimeError(veri.get("hata", "Drive silme hatası."))
        return True


def guvenli_dosya_adi(ad):
    temiz = os.path.basename(str(ad or "paket.zip")).replace("..", "")
    return temiz if temiz.lower().endswith(".zip") else temiz + ".zip"


def senkron_calistir(
    kopru,
    karantina_klasor="gelen_sesler",
    hedef_klasor="ses_verisi",
    birlestir=True,
    drive_sil=True,
    cevirici=None,
    yazdir=True,
):
    """
    Drive -> Karantina -> Anti-Troll Süzgeç -> ses_verisi/ Birleştirme -> Drive Temizleme hattını yürütür.
    """
    os.makedirs(karantina_klasor, exist_ok=True)
    dosyalar = kopru.listele()

    rapor = {
        "bulunan": len(dosyalar),
        "indirilen": 0,
        "guvenilir_paket": 0,
        "troll_paket": 0,
        "eklenen_wav": 0,
        "supheli_wav": 0,
        "drive_silinen": 0,
        "detay": [],
    }

    if not dosyalar:
        if yazdir:
            print("Google Drive 'IHA_Karantina_Sesler' klasöründe bekleyen yeni paket yok.")
        return rapor

    islenen = _islenenleri_oku() if birlestir else set()
    tum_satirlar = []

    if yazdir:
        print(f"=== TAM OTOMATİK DRİVE KARANTİNA SENKRONİZASYONU ({len(dosyalar)} paket) ===\n")

    for d in dosyalar:
        dosya_id = d["id"]
        ad = guvenli_dosya_adi(d["ad"])
        yerel_yol = os.path.join(karantina_klasor, ad)

        _, baytlar = kopru.indir(dosya_id)
        with open(yerel_yol, "wb") as f:
            f.write(baytlar)
        rapor["indirilen"] += 1

        if birlestir and ad in islenen:
            if yazdir:
                print(f"  [ATLANDI] {ad} daha önce işlenmiş.")
            if os.path.exists(yerel_yol):
                os.remove(yerel_yol)
            if drive_sil:
                kopru.sil(dosya_id)
                rapor["drive_silinen"] += 1
            continue

        ozet = paket_denetle(
            yerel_yol,
            cevirici=cevirici,
            birlestir=birlestir,
            hedef_klasor=hedef_klasor,
            supheli_klasor=os.path.join(karantina_klasor, "supheliler"),
        )
        if "hata" in ozet:
            if yazdir:
                print(f"  [BOZUK PAKET] {ad}: {ozet['hata']}")
            rapor["troll_paket"] += 1
            if birlestir:
                if os.path.exists(yerel_yol):
                    os.remove(yerel_yol)
                if drive_sil:
                    kopru.sil(dosya_id)
                    rapor["drive_silinen"] += 1
            continue

        tum_satirlar.extend(ozet["satirlar"])
        durum = "GUVENILIR" if ozet["guvenilir"] else "KARANTINA_RED"
        if yazdir:
            print(
                f"  [{durum}] {ad} ({ozet['konusmaci']}) | "
                f"Onay: {ozet['onay']}/{ozet['toplam']} | Şüpheli: {ozet['supheli']} | Red: {ozet['red']} | "
                f"Güven: %{ozet['guven_puani']*100:.1f}"
            )

        if ozet["guvenilir"]:
            rapor["guvenilir_paket"] += 1
            rapor["eklenen_wav"] += ozet["eklenen"]
            rapor["supheli_wav"] += ozet.get("supheli_ayrilan", 0)
            if birlestir:
                islenen.add(ad)
                if os.path.exists(yerel_yol):
                    os.remove(yerel_yol)
                if yazdir:
                    print(
                        f"      -> +{ozet['eklenen']} temiz ses '{hedef_klasor}/' klasörüne eklendi, "
                        f"{ozet.get('supheli_ayrilan', 0)} şüpheli 'supheliler/' içine ayrıldı; ZIP silindi."
                    )
        else:
            rapor["troll_paket"] += 1
            if birlestir:
                if os.path.exists(yerel_yol):
                    os.remove(yerel_yol)
                if yazdir:
                    print("      -> Troll/düşük kalite nedeniyle reddedildi ve ZIP silindi.")

        if birlestir and drive_sil:
            kopru.sil(dosya_id)
            rapor["drive_silinen"] += 1
            if yazdir:
                print("      -> Google Drive karantina klasöründen temizlendi (çöp kutusuna taşındı).")

        rapor["detay"].append(ozet)

    if tum_satirlar and karantina_klasor == "gelen_sesler":
        _rapor_yaz(tum_satirlar)
    if birlestir and karantina_klasor == "gelen_sesler":
        _islenenleri_yaz(islenen)

    if yazdir:
        toplam_wav = len(glob.glob(os.path.join(hedef_klasor, "*.wav")))
        print("\n=== SENKRONİZASYON ÖZETİ ===")
        print(f"  Drive'dan çekilen paket  : {rapor['indirilen']}")
        print(f"  Güvenilir / Troll paket  : {rapor['guvenilir_paket']} / {rapor['troll_paket']}")
        print(f"  Veri setine eklenen WAV  : +{rapor['eklenen_wav']} (Toplam: {toplam_wav} kayıt)")
        print(f"  Şüpheliler klasörüne     : +{rapor['supheli_wav']} (incelemek için: python ses_denetle.py --supheli-incele)")
        print(f"  Drive'dan temizlenen ZIP : {rapor['drive_silinen']}")

    return rapor


def kurulum_yap(dosya=AYAR_DOSYASI):
    mevcut = {}
    if os.path.exists(dosya):
        try:
            mevcut = json.load(open(dosya, encoding="utf-8"))
        except Exception:
            mevcut = {}

    url = mevcut.get("script_url") or VARSAYILAN_SCRIPT_URL
    anahtar = mevcut.get("anahtar") or ("iha_" + secrets.token_urlsafe(18))

    with open(dosya, "w", encoding="utf-8") as f:
        json.dump({"script_url": url, "anahtar": anahtar}, f, ensure_ascii=False, indent=2)
    try:
        os.chmod(dosya, 0o600)
    except Exception:
        pass

    print("=== DRİVE OTOMATİK SENKRON KURULUMU TAMAMLANDI ===")
    print(f"Yerel gizli ayar dosyası oluşturuldu (GitHub'a gönderilmez): {dosya}")
    print("\nGoogle Apps Script içinde şu satırı birebir yapıştırıp 'Yeni sürüm' olarak dağıtın:")
    print(f'  const SENKRON_ANAHTARI = "{anahtar}";')
    print("\nSonrasında her zaman tek komutla çalıştırabilirsiniz:")
    print("  python drive_senkron.py")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Google Drive Karantina -> Anti-Troll -> ses_verisi Otomatik Senkron")
    p.add_argument("--kur", action="store_true", help="Gizli senkron anahtarı ve drive_gizli.json dosyasını oluşturur")
    p.add_argument("--sadece-indir", action="store_true", help="İndirir ve denetler; birleştirmez ve Drive'dan silmez")
    p.add_argument("--drive-tut", action="store_true", help="Yerelde birleştirir fakat Drive'daki ZIP'leri silmez")
    p.add_argument("--ayar", default=AYAR_DOSYASI, help="Gizli yapılandırma dosyası yolu")
    args = p.parse_args()

    if args.kur:
        kurulum_yap(args.ayar)
        raise SystemExit(0)

    if not os.path.exists(args.ayar):
        print(f"Gizli yapılandırma dosyası bulunamadı: {args.ayar}")
        print("Önce tek seferlik kurulum komutunu çalıştırın: python drive_senkron.py --kur")
        raise SystemExit(1)

    ayar = json.load(open(args.ayar, encoding="utf-8"))
    kopru = DriveKopru(ayar["script_url"], ayar["anahtar"])
    senkron_calistir(
        kopru,
        birlestir=(not args.sadece_indir),
        drive_sil=(not args.sadece_indir and not args.drive_tut),
    )
