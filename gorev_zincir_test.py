import os
import resource
import sys
import time
from ucus import baglan, yukseklik, motor_acik_mi, yere_inene_kadar_bekle
from komut import calistir
from planlayici import zincir_coz, on_ucus_dogrula, zincir_plan_yazdir
from sesli_ucus import kara_kutu_yaz
from ucus import mevcut_mod, konum, yon_acisi

LOG_DOSYASI = "ucus_kaydi.csv"

SENARYOLAR = [
    ("kalk on metre ve hızı 6 yap sonra beş metre ileri git ve doksan derece sağa dön sonra eve dön", True),
    ("on metre kalk sonra yirmi metre ileri git sonra yirmi metre ileri git sonra yirmi metre ileri git", False),
    ("on metre kalk ve yüz metre yüksel sonra eve dön", False),
    ("sekiz metre kalk sonra üç metre yüksel ve dört metre sola git sonra eve dön", True),
    ("on metre kalk ve bana kahve getir", False),
]


def yerde_bekle(b, sure=40):
    h = yukseklik(b)
    if h is not None and h > 0.5:
        b.set_mode("RTL")
        yere_inene_kadar_bekle(b, 60, yazdir=False)
    t0 = time.time()
    while time.time() - t0 < sure:
        h = yukseklik(b)
        if h is not None and h < 0.3 and not motor_acik_mi(b):
            return
        time.sleep(0.25)


if os.path.exists(LOG_DOSYASI):
    os.remove(LOG_DOSYASI)

b = baglan()
print("=== v2.8 ZİNCİRLEME ÇOKLU KOMUT + ÖN-UÇUŞ SİMÜLASYON + KARA KUTU TESTİ ===")
print(f"PyTorch yüklü mü? : {'torch' in sys.modules} (Saf ONNX 8-bit)\n")

gecen = 0
for idx, (cumle, beklenen) in enumerate(SENARYOLAR, 1):
    yerde_bekle(b)
    print(f"--- Senaryo {idx}/{len(SENARYOLAR)} ---")
    print(f"  Komut: '{cumle}'")
    adimlar, hata = zincir_coz(cumle)
    toplam_ms = sum(a["ms"] for a in adimlar) if adimlar else 0.0

    if hata:
        print(f"  🛑 Model/Ayrıştırıcı Engeli: {hata}")
        son = adimlar[-1] if adimlar else {"ham": "-", "guven": 0.0}
        kara_kutu_yaz("ZINCIR_ONNX", cumle, son["ham"], son["guven"], toplam_ms, "-", hata, False, dosya=LOG_DOSYASI)
        sonuc = False
    else:
        zincir_plan_yazdir(adimlar)
        h = yukseklik(b) or 0.0
        mod = mevcut_mod(b) or "GUIDED"
        xy = konum(b) or (0.0, 0.0)
        aci = yon_acisi(b)
        ok, hata_no, sebep = on_ucus_dogrula(adimlar, h, mod=mod, xy=xy, aci_deg=aci)
        if not ok:
            msg = f"ÖN-UÇUŞ REDDİ (Adım {hata_no}): {sebep}"
            print(f"  🛑 {msg}")
            ozet_ham = " -> ".join(a["ham"] for a in adimlar)
            kara_kutu_yaz("ZINCIR_ONNX", cumle, ozet_ham, min(a["guven"] for a in adimlar), toplam_ms, "-", msg, False, dosya=LOG_DOSYASI)
            sonuc = False
        else:
            sonuc = True
            for a in adimlar:
                adim_ok, adim_sebep = calistir(b, a["komut"], detay_don=True, yazdir=False)
                kara_kutu_yaz("ZINCIR_ONNX", a["metin"], a["ham"], a["guven"], a["ms"], "OTO_ONAY", adim_sebep, adim_ok, dosya=LOG_DOSYASI)
                if not adim_ok:
                    sonuc = False
                    print(f"  ❌ Adım {a['no']} başarısız: {adim_sebep}")
                    break
            if sonuc:
                print(f"  ✅ Tüm {len(adimlar)} adım hatasız uçtu!")

    durum = "✅ BEKLENEN" if sonuc == beklenen else "❌ UYUMSUZ"
    if sonuc == beklenen:
        gecen += 1
    print(f"  Sonuç: {durum}\n")

ram = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(f"=== ZİNCİRLEME TEST ÖZETİ: {gecen}/{len(SENARYOLAR)} BAŞARILI | Tepe RAM: {ram:.1f} MB ===")
print(f"Kara kutu kaydedildi: {LOG_DOSYASI}")
