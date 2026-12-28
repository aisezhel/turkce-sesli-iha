import csv
import os
import sys
import tempfile
import unittest
import numpy as np

from onnx_motor import duzelt, tahmin_guvenli, ayristir, whisper_mel_numpy
from komut import dogrula, hedef_xy_hesapla
from planlayici import cumleyi_bol, tekrar_coz, zincir_coz, on_ucus_dogrula, uyanma_kelimesi_coz
from sesli_yanit import komutu_okunusa_cevir, plani_okunusa_cevir
from kara_kutu_ozet import kayitlari_oku, html_rapor_olustur
from gurultu_filtre import pervane_gurultusu_ekle, pervane_filtrele, uyarlamali_filtrele
from ses_denetle import ses_fizik_kontrol, kayit_karari, konusmaci_guvenilir_mi, paket_denetle
from engel import rota_carpismasi, kacinma_rotasi_hesapla
from drive_senkron import senkron_calistir
from otonom_gorev import (
    otonom_komut_coz,
    alan_tarama_rotasi,
    cember_gozetleme_rotasi,
    hafiza_kaydet_nokta,
    hafizadan_rota_hesapla,
)
from stres_testi import ariza_matrisi_dogrula
from ses_kimlik import ses_izi_cikar, kosinus_benzerlik, pilot_profil_olustur, pilot_dogrula_ses
from enerji_butce import gerekli_donus_pili, dinamik_enerji_kontrol
from suru_kontrol import (
    suru_komut_ayristir,
    suru_gorev_paylastir,
    formasyon_hedefleri,
    suru_carpisma_denetle,
    suru_guvenli_rotalar,
)
from kargo_gorev import kargo_komut_coz, kargo_gorev_planla, kargo_durum_guncelle, VARSAYILAN_KARGOLAR
from acil_kesici import AcilSesKesici


class TestTurkceNormalizer(unittest.TestCase):
    def test_turkce_buyuk_kucuk_harf(self):
        self.assertEqual(duzelt("İLERİ GİT"), "ileri git")
        self.assertEqual(duzelt("IŞIK"), "ışık")

    def test_turkce_sayilar(self):
        self.assertEqual(duzelt("yirmi üç metre ileri git"), "23 metre ileri git")
        self.assertEqual(duzelt("yüz metre yüksel"), "100 metre yüksel")
        self.assertEqual(duzelt("iki buçuk metre yüksel"), "2 metre yüksel")
        self.assertEqual(duzelt("doksan derece sağa dön"), "90 derece sağa dön")
        self.assertEqual(duzelt("Hızı ona çıkar."), "hızı 10 yap")
        self.assertEqual(duzelt("Hızı, beş yap."), "hızı 5 yap")

    def test_bir_kelimesi_koruma(self):
        self.assertEqual(duzelt("güvenli bir şekilde in"), "güvenli bir şekilde in")
        self.assertEqual(duzelt("bir metre ileri git"), "1 metre ileri git")


class TestOnnxModelB1VeMel(unittest.TestCase):
    def test_pytorch_ve_transformers_yok(self):
        self.assertNotIn("torch", sys.modules)
        self.assertNotIn("transformers", sys.modules)

    def test_temel_komutlar_onnx(self):
        ornekler = [
            ("on metre kalk", "kalk 10"),
            ("beş metre ileri git", "git ileri 5"),
            ("doksan derece sağa dön", "don sag 90"),
            ("hızı 6 yap", "hiz 6"),
            ("Hızı, beş yap.", "hiz 5"),
            ("Hızı ona çıkar.", "hiz 10"),
            ("37 derece sağa dönün", "don sag 37"),
            ("17 metre ileri git", "git ileri 17"),
            ("güvenli bi şekilde yere otur", "in"),
            ("eve dön", "eve_don"),
            ("yüz metre yüksel", "yuksel 100"),
            ("bana kahve getir", "reddet"),
        ]
        for cumle, beklenen in ornekler:
            ham, guven, ms = tahmin_guvenli(cumle)
            self.assertEqual(ham, beklenen, f"'{cumle}' için beklenen '{beklenen}', gelen '{ham}'")
            self.assertGreaterEqual(guven, 0.85)
            self.assertGreater(ms, 0.0)

    def test_ayristirici(self):
        self.assertEqual(ayristir("kalk 10"), ({"eylem": "kalk", "irtifa": 10}, None))
        self.assertEqual(ayristir("kalk"), ({"eylem": "kalk"}, "irtifa"))
        self.assertEqual(ayristir("git sol 4"), ({"eylem": "git", "yon": "sol", "mesafe": 4}, None))
        self.assertEqual(ayristir("reddet"), (None, None))

    def test_saf_numpy_whisper_mel(self):
        ses = np.zeros(16000, dtype=np.float32)
        mel = whisper_mel_numpy(ses)
        self.assertEqual(mel.shape, (1, 80, 3000))
        self.assertEqual(mel.dtype, np.float32)
        self.assertTrue(np.isfinite(mel).all())


class TestGuvenlikDogrulayici(unittest.TestCase):
    def test_yerde_ve_havada_kurallari(self):
        self.assertFalse(dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, 0.0)[0])
        self.assertFalse(dogrula({"eylem": "kalk", "irtifa": 10}, 10.0)[0])
        self.assertTrue(dogrula({"eylem": "kalk", "irtifa": 10}, 0.0)[0])

    def test_mesafe_irtifa_hiz_sinirlari(self):
        self.assertFalse(dogrula({"eylem": "git", "yon": "ileri", "mesafe": 25}, 10.0)[0])
        self.assertFalse(dogrula({"eylem": "yuksel", "mesafe": 25}, 10.0)[0])
        self.assertFalse(dogrula({"eylem": "yuksel", "mesafe": 15}, 20.0)[0])
        self.assertFalse(dogrula({"eylem": "alcal", "mesafe": 9}, 10.0)[0])
        self.assertFalse(dogrula({"eylem": "hiz", "deger": 15}, 10.0)[0])

    def test_geofence_50m(self):
        self.assertTrue(dogrula({"eylem": "git", "yon": "ileri", "mesafe": 10}, 10.0, xy=(35.0, 0.0), aci_deg=0.0)[0])
        self.assertFalse(dogrula({"eylem": "git", "yon": "ileri", "mesafe": 15}, 10.0, xy=(40.0, 0.0), aci_deg=0.0)[0])
        nx, ny = hedef_xy_hesapla((0.0, 0.0), 90.0, "ileri", 10.0)
        self.assertAlmostEqual(nx, 0.0, places=3)
        self.assertAlmostEqual(ny, 10.0, places=3)

    def test_pilot_devralma_kilidi(self):
        ok, sebep = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, 10.0, mod="LOITER")
        self.assertFalse(ok)
        self.assertIn("Pilot", sebep)

    def test_sim2real_batarya_gps_ve_gercek_iha_kilidi(self):
        self.assertFalse(dogrula({"eylem": "kalk", "irtifa": 10}, 0.0, batarya_yuzde=18)[0])
        self.assertFalse(dogrula({"eylem": "git", "yon": "ileri", "mesafe": 5}, 10.0, batarya_yuzde=18)[0])
        self.assertTrue(dogrula({"eylem": "eve_don"}, 10.0, batarya_yuzde=18)[0])
        self.assertTrue(dogrula({"eylem": "in"}, 10.0, batarya_yuzde=18)[0])
        self.assertFalse(dogrula({"eylem": "kalk", "irtifa": 10}, 0.0, gps_fix=2, gps_uydu=8)[0])
        self.assertFalse(dogrula({"eylem": "kalk", "irtifa": 10}, 0.0, gps_fix=3, gps_uydu=4)[0])
        self.assertFalse(dogrula({"eylem": "kalk", "irtifa": 10}, 0.0, gercek_iha=True, motor_acik=False)[0])
        self.assertTrue(dogrula({"eylem": "kalk", "irtifa": 10}, 0.0, gercek_iha=True, motor_acik=True)[0])


class TestZincirPlanlayici(unittest.TestCase):
    def test_cumle_bolucu_eve_kelimesini_bozmaz(self):
        self.assertEqual(cumleyi_bol("eve dön"), ["eve dön"])
        self.assertEqual(cumleyi_bol("Hızı, beş yap."), ["hızı, beş yap"])
        self.assertEqual(
            cumleyi_bol("kalk on metre ve beş metre ileri git sonra eve dön"),
            ["kalk on metre", "beş metre ileri git", "eve dön"],
        )

    def test_gecerli_zincir_stabilize_moddan_kalkar(self):
        adimlar, hata = zincir_coz("kalk on metre ve beş metre ileri git sonra doksan derece sağa dön ve eve dön")
        self.assertIsNone(hata)
        ok, hata_no, _ = on_ucus_dogrula(adimlar, baslangic_h=0.0, mod="STABILIZE")
        self.assertTrue(ok)
        self.assertIsNone(hata_no)

    def test_geofence_ihlali_kalkmadan_yakalanir(self):
        adimlar, hata = zincir_coz("on metre kalk sonra yirmi metre ileri git sonra yirmi metre ileri git sonra yirmi metre ileri git")
        self.assertIsNone(hata)
        ok, hata_no, sebep = on_ucus_dogrula(adimlar, baslangic_h=0.0, mod="STABILIZE")
        self.assertFalse(ok)
        self.assertEqual(hata_no, 4)
        self.assertIn("Coğrafi sınır", sebep)

    def test_tuzak_zincirleri_engellenir(self):
        adimlar, hata = zincir_coz("on metre kalk ve bana kahve getir")
        self.assertIsNotNone(hata)

        adimlar2, hata2 = zincir_coz("on metre kalk sonra yere in ve beş metre ileri git")
        self.assertIsNone(hata2)
        ok, hata_no, _ = on_ucus_dogrula(adimlar2, baslangic_h=0.0, mod="STABILIZE")
        self.assertFalse(ok)
        self.assertEqual(hata_no, 3)


class TestKaraKutuVeSesliAnons(unittest.TestCase):
    def test_kokpit_anonslari(self):
        self.assertEqual(komutu_okunusa_cevir({"eylem": "kalk", "irtifa": 10}), "10 metre kalkış")
        self.assertEqual(komutu_okunusa_cevir({"eylem": "git", "yon": "sag", "mesafe": 5}), "5 metre sağa hareket")
        plan = plani_okunusa_cevir([{"komut": {"eylem": "kalk", "irtifa": 8}}, {"komut": {"eylem": "eve_don"}}])
        self.assertIn("2 adımlı", plan)

    def test_kara_kutu_html_rapor(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_yol = os.path.join(tmp, "test_kaydi.csv")
            html_yol = os.path.join(tmp, "test_rapor.html")
            with open(csv_yol, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["zaman", "yol", "duyulan_metin", "model_cikti", "guven", "gecikme_ms", "onay", "guvenlik", "uygulandi"])
                w.writerow(["2026-12-27 14:00:00", "A+B_ONNX", "on metre kalk", "kalk 10", "0.990", "20.5", "onay(%95)", "ONAYLANDI", "True"])
            satirlar = kayitlari_oku(csv_yol)
            self.assertEqual(len(satirlar), 1)
            ozet = {"toplam": 1, "uygulandi": 1, "red": 0, "iptal": 0, "ort_ms": 20.5, "ort_guven": 0.99, "yollar": {"A+B_ONNX": 1}}
            html_rapor_olustur(satirlar, ozet, cikti=html_yol)
            self.assertTrue(os.path.exists(html_yol))
            self.assertGreater(os.path.getsize(html_yol), 500)

    def test_pervane_gurultu_filtresi(self):
        sr = 16000
        t = np.arange(sr * 2, dtype=np.float32) / sr
        sinyal = 0.25 * np.sin(2 * np.pi * 650.0 * t)
        gurultulu = pervane_gurultusu_ekle(sinyal, snr_db=5.0, sr=sr)
        temiz = pervane_filtrele(gurultulu, sr=sr)
        self.assertEqual(temiz.shape, gurultulu.shape)
        self.assertTrue(np.isfinite(temiz).all())
        f = np.fft.rfftfreq(len(gurultulu), 1.0 / sr)
        motor_band = (f >= 100) & (f <= 380)
        once = float(np.mean(np.abs(np.fft.rfft(gurultulu))[motor_band] ** 2))
        sonra = float(np.mean(np.abs(np.fft.rfft(temiz))[motor_band] ** 2))
        self.assertLess(sonra, once * 0.25)

    def test_uyarlamali_snr_kapisi(self):
        sr = 16000
        t = np.arange(sr * 2, dtype=np.float32) / sr
        zarf = np.zeros_like(t)
        zarf[int(sr * 0.5):int(sr * 1.5)] = 1.0
        temiz_sinyal = (0.25 * np.sin(2 * np.pi * 650.0 * t) * zarf).astype(np.float32)
        gurultulu_10 = pervane_gurultusu_ekle(temiz_sinyal, snr_db=10.0, sr=sr)

        cikti_t, acik_t, _ = uyarlamali_filtrele(temiz_sinyal, sr=sr)
        self.assertFalse(acik_t)
        self.assertTrue(np.allclose(cikti_t, temiz_sinyal))

        _, acik_g, _ = uyarlamali_filtrele(gurultulu_10, sr=sr)
        self.assertTrue(acik_g)


class TestAntiTrollSesDenetimi(unittest.TestCase):
    def _wav_olustur(self, yol, sure_sn, genlik=0.25):
        import wave
        sr = 16000
        t = np.arange(int(sr * sure_sn), dtype=np.float32) / sr
        ses = np.clip(genlik * np.sin(2 * np.pi * 440.0 * t), -1.0, 1.0)
        with wave.open(yol, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((ses * 32767.0).astype(np.int16).tobytes())

    def test_fizik_ve_troll_metin_filtresi(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessiz = os.path.join(tmp, "sessiz.wav")
            kisa = os.path.join(tmp, "kisa.wav")
            bagiris = os.path.join(tmp, "bagiris.wav")
            normal = os.path.join(tmp, "normal.wav")
            self._wav_olustur(sessiz, 1.5, genlik=0.001)
            self._wav_olustur(kisa, 0.15, genlik=0.3)
            self._wav_olustur(bagiris, 1.5, genlik=4.0)
            self._wav_olustur(normal, 1.5, genlik=0.25)

            self.assertFalse(ses_fizik_kontrol(sessiz)[0])
            self.assertFalse(ses_fizik_kontrol(kisa)[0])
            self.assertFalse(ses_fizik_kontrol(bagiris)[0])
            self.assertTrue(ses_fizik_kontrol(normal)[0])

        self.assertEqual(kayit_karari("beş metre ileri git", "Beş metre ileri git.")[0], "ONAY")
        self.assertEqual(kayit_karari("beş metre ileri git", "selam kanka naber ne yapıyorsun")[0], "TROLL_RED")
        self.assertTrue(konusmaci_guvenilir_mi(40, 5)[0])
        self.assertFalse(konusmaci_guvenilir_mi(40, 15)[0])

    def test_troll_paket_karantinada_reddedilir(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            z_yol = os.path.join(tmp, "troll_01.zip")
            hedef = os.path.join(tmp, "ses_verisi_test")
            w1 = os.path.join(tmp, "kayit_0001.wav")
            w2 = os.path.join(tmp, "kayit_0002.wav")
            self._wav_olustur(w1, 1.5, genlik=0.25)
            self._wav_olustur(w2, 1.5, genlik=0.25)
            with zipfile.ZipFile(z_yol, "w") as z:
                z.write(w1, "kayit_0001.wav")
                z.write(w2, "kayit_0002.wav")
                z.writestr("etiketler.tsv", "kayit_0001.wav\tkalk on metre\nkayit_0002.wav\tbeş metre ileri git\n")

            sahte_troll_cevirici = lambda _: "alakasız rastgele saçma cümle"
            ozet = paket_denetle(z_yol, cevirici=sahte_troll_cevirici, birlestir=True, hedef_klasor=hedef)
            self.assertFalse(ozet["guvenilir"])
            self.assertEqual(ozet["eklenen"], 0)
            self.assertFalse(os.path.exists(hedef))


class TestYasakliBolgeVeKacinma(unittest.TestCase):
    ENGEL = [{"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0}]

    def test_kati_carpisma_ve_ustten_gecis(self):
        # 10 m irtifada kuleye carpar -> kati modda red
        ok, sebep = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 20}, 10.0, xy=(0.0, 0.0), aci_deg=0.0, engeller=self.ENGEL, otomatik_kacinma=False)
        self.assertFalse(ok)
        self.assertIn("Kuzey Kulesi", sebep)

        # 28 m irtifada 25 m kulenin ustunden guvenle gecer -> izin
        ok_ust, _ = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 20}, 28.0, xy=(0.0, 0.0), aci_deg=0.0, engeller=self.ENGEL, otomatik_kacinma=False)
        self.assertTrue(ok_ust)

    def test_otomatik_kacinma_rotasi_ve_ic_hedef_reddi(self):
        # Hedef kulenin icindeyse kacinma acik olsa da reddedilir
        ok_ic, _ = dogrula({"eylem": "git", "yon": "ileri", "mesafe": 11}, 10.0, xy=(0.0, 0.0), aci_deg=0.0, engeller=self.ENGEL, otomatik_kacinma=True)
        self.assertFalse(ok_ic)

        # Hedef kulenin arkasindaysa (20, 0) guvenli yan gecis rotasi uretilir
        rota, bilgi = kacinma_rotasi_hesapla((0.0, 0.0), (20.0, 0.0), 10.0, self.ENGEL)
        self.assertIsNotNone(rota)
        self.assertGreater(len(rota), 1)
        self.assertEqual(rota[-1], (20.0, 0.0))
        self.assertIn("KACINMA", bilgi)
        # Uretilen tum segmentler engelden temiz olmalidir
        noktalar = [(0.0, 0.0)] + rota
        for i in range(len(noktalar) - 1):
            carpti, _, _ = rota_carpismasi(noktalar[i], noktalar[i + 1], 10.0, self.ENGEL, pay=1.5)
            self.assertFalse(carpti)


class TestEllerSerbestUyanma(unittest.TestCase):
    def test_tek_nefeste_ve_iki_asamali_uyanma(self):
        self.assertEqual(uyanma_kelimesi_coz("Komut, on metre kalk."), (True, "10 metre kalk"))
        self.assertEqual(uyanma_kelimesi_coz("Hey asistan, beş metre ileri git."), (True, "5 metre ileri git"))
        self.assertEqual(uyanma_kelimesi_coz("İHA, eve dön."), (True, "eve dön"))
        self.assertEqual(uyanma_kelimesi_coz("Asistan."), (True, ""))
        self.assertEqual(uyanma_kelimesi_coz("Hey drone"), (True, ""))

    def test_arka_plan_sohbeti_uyandirmaz(self):
        self.assertEqual(uyanma_kelimesi_coz("Bugün hava çok güzel."), (False, ""))
        self.assertEqual(uyanma_kelimesi_coz("Hocaya komut sistemini anlattım."), (False, ""))
        self.assertEqual(uyanma_kelimesi_coz(""), (False, ""))


class TestDriveSenkronizasyonu(unittest.TestCase):
    def _zip_bayt_uret(self, wav_hedef_listesi):
        import io, wave, zipfile
        buf = io.BytesIO()
        sr = 16000
        t = np.arange(int(sr * 1.2), dtype=np.float32) / sr
        ses = (0.25 * np.sin(2 * np.pi * 440.0 * t) * 32767.0).astype(np.int16).tobytes()
        with zipfile.ZipFile(buf, "w") as z:
            tsv_satir = []
            for ad, cumle in wav_hedef_listesi:
                wb = io.BytesIO()
                with wave.open(wb, "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(ses)
                z.writestr(ad, wb.getvalue())
                tsv_satir.append(f"{ad}\t{cumle}")
            z.writestr("etiketler.tsv", "\n".join(tsv_satir) + "\n")
        return buf.getvalue()

    def test_otomatik_drive_indir_filtrele_birlestir_ve_sil(self):
        temiz_zip = self._zip_bayt_uret([("k1.wav", "kalk on metre"), ("k2.wav", "beş metre ileri git")])
        troll_zip = self._zip_bayt_uret([("k1.wav", "kalk on metre"), ("k2.wav", "yere in")])

        class SahteDriveKopru:
            def __init__(self):
                self.dosyalar = {"id_temiz": ("ali_2026.zip", temiz_zip), "id_troll": ("troll_2026.zip", troll_zip)}
                self.silinenler = []

            def listele(self):
                return [{"id": k, "ad": v[0]} for k, v in self.dosyalar.items()]

            def indir(self, dosya_id):
                return self.dosyalar[dosya_id]

            def sil(self, dosya_id):
                self.silinenler.append(dosya_id)
                return True

        sahte_transkrip = {"k1.wav": "kalk on metre", "k2.wav": "beş metre ileri git"}
        with tempfile.TemporaryDirectory() as tmp:
            kar = os.path.join(tmp, "karantina")
            hedef = os.path.join(tmp, "ses_verisi")
            kopru = SahteDriveKopru()

            # İlk paket temiz, ikinci paket troll çevirisi döndürsün
            cagri = {"n": 0}
            def sahte_cevirici(wav_yol):
                cagri["n"] += 1
                if cagri["n"] <= 2:
                    return sahte_transkrip[os.path.basename(wav_yol)]
                return "tamamen alakasız rastgele konuşma"

            rapor = senkron_calistir(kopru, karantina_klasor=kar, hedef_klasor=hedef, birlestir=True, drive_sil=True, cevirici=sahte_cevirici, yazdir=False)
            self.assertEqual(rapor["indirilen"], 2)
            self.assertEqual(rapor["guvenilir_paket"], 1)
            self.assertEqual(rapor["troll_paket"], 1)
            self.assertEqual(rapor["eklenen_wav"], 2)
            self.assertEqual(rapor["drive_silinen"], 2)
            self.assertEqual(set(kopru.silinenler), {"id_temiz", "id_troll"})
            # İşlenen ve troll ZIP'ler yerelde yer kaplamadan silinmiş olmalı
            self.assertFalse(os.path.exists(os.path.join(kar, "ali_2026.zip")))
            self.assertFalse(os.path.exists(os.path.join(kar, "troll_2026.zip")))
            self.assertTrue(os.path.exists(os.path.join(hedef, "kayit_0001.wav")))
            self.assertTrue(os.path.exists(os.path.join(hedef, "kayit_0002.wav")))


class TestOtonomGorevVeHafiza(unittest.TestCase):
    ENGEL = [{"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0}]

    def test_otonom_turkce_komut_ayristirma(self):
        self.assertEqual(otonom_komut_coz("yirmi metre alanı tara"), {"eylem": "alan_tara", "boyut": 20})
        self.assertEqual(otonom_komut_coz("bölgeyi tara"), {"eylem": "alan_tara", "boyut": 16})
        self.assertEqual(otonom_komut_coz("on metre yarıçapla etrafı gözetle"), {"eylem": "cember_tara", "yaricap": 10})
        self.assertEqual(otonom_komut_coz("burayı hedef a olarak kaydet"), {"eylem": "nokta_kaydet", "ad": "hedef a"})
        self.assertEqual(otonom_komut_coz("hedef a ya dön"), {"eylem": "noktaya_git", "ad": "hedef a"})
        self.assertIsNone(otonom_komut_coz("on metre kalk"))
        self.assertIsNone(otonom_komut_coz("beş metre ileri git"))

    def test_alan_tarama_ve_cember_kule_kacinmali(self):
        sar, _ = alan_tarama_rotasi((0.0, 0.0), boyut=16.0, irtifa=10.0, engeller=self.ENGEL)
        self.assertGreaterEqual(len(sar), 4)
        noktalar = [(0.0, 0.0)] + sar
        for i in range(len(noktalar) - 1):
            carpti, _, _ = rota_carpismasi(noktalar[i], noktalar[i + 1], 10.0, self.ENGEL, pay=1.5)
            self.assertFalse(carpti)

        orb, _ = cember_gozetleme_rotasi((0.0, 0.0), yaricap=8.0, irtifa=10.0, engeller=self.ENGEL)
        self.assertGreaterEqual(len(orb), 4)
        for wx, wy in orb:
            self.assertLessEqual(float(np.hypot(wx, wy)), 50.0)

    def test_konum_hafizasi_kaydet_ve_don(self):
        with tempfile.TemporaryDirectory() as tmp:
            hafiza = os.path.join(tmp, "hafiza.json")
            anahtar, _ = hafiza_kaydet_nokta("hedef a", 20.0, 0.0, 10.0, dosya=hafiza)
            self.assertEqual(anahtar, "hedef a")
            rota, bilgi = hafizadan_rota_hesapla("hedef a", (0.0, 0.0), 10.0, engeller=self.ENGEL, dosya=hafiza)
            self.assertIsNotNone(rota)
            self.assertGreater(len(rota), 1)
            self.assertEqual(rota[-1], (20.0, 0.0))
            self.assertIn("KACINMA", bilgi)

    def test_stres_ariza_matrisi(self):
        sonuclar = ariza_matrisi_dogrula()
        self.assertEqual(len(sonuclar), 3)
        for _, gecti in sonuclar:
            self.assertTrue(gecti)


class TestSesBiyometrisi(unittest.TestCase):
    def _konusmaci_sinyali(self, f0, formant, sure=1.5, sr=16000, faz=0.0):
        t = np.arange(int(sr * sure), dtype=np.float32) / sr
        zarf = np.zeros_like(t)
        zarf[int(sr * 0.2):int(sr * (sure - 0.2))] = 1.0
        ses = (
            0.40 * np.sin(2 * np.pi * f0 * t + faz)
            + 0.30 * np.sin(2 * np.pi * (2 * f0) * t)
            + 0.25 * np.sin(2 * np.pi * formant * t)
            + 0.15 * np.sin(2 * np.pi * (formant * 1.7) * t)
        ) * zarf
        return np.clip(ses, -1.0, 1.0).astype(np.float32)

    def test_yetkili_pilot_kabul_ve_yabanci_red(self):
        import wave
        with tempfile.TemporaryDirectory() as tmp:
            kayitlar = []
            for i in range(3):
                yol = os.path.join(tmp, f"pilot_{i}.wav")
                s = self._konusmaci_sinyali(115.0 + i * 2.0, 650.0 + i * 10.0, faz=i * 0.4)
                with wave.open(yol, "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
                    w.writeframes((s * 32767.0).astype(np.int16).tobytes())
                kayitlar.append(yol)

            profil = pilot_profil_olustur(kayitlar, pilot_adi="test_pilot", dosya=None, esik=0.80)
            pilot_test = self._konusmaci_sinyali(118.0, 665.0, faz=1.1)
            yabanci_test = self._konusmaci_sinyali(245.0, 1450.0, faz=0.3)

            ok_p, skor_p, _ = pilot_dogrula_ses(pilot_test, profil=profil)
            ok_y, skor_y, _ = pilot_dogrula_ses(yabanci_test, profil=profil)
            self.assertTrue(ok_p)
            self.assertFalse(ok_y)
            self.assertGreater(skor_p, skor_y + 0.15)


class TestDinamikEnerjiButcesi(unittest.TestCase):
    ENGEL = [{"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0}]

    def test_uzaklasma_red_yaklasma_izin(self):
        # 45 m uzakta %30 pil sabit %25'ten buyuk olsa da kule etrafindan donuse yetmez -> RED
        ok_uzak, sebep = dinamik_enerji_kontrol((30.0, 0.0), (45.0, 0.0), 10.0, 30, engeller=self.ENGEL)
        self.assertFalse(ok_uzak)
        self.assertIn("enerji bütçesi", sebep.lower())

        # Ayni pil ile usse yaklasan (geri) hareket -> IZIN
        ok_yakin, _ = dinamik_enerji_kontrol((30.0, 0.0), (15.0, 0.0), 10.0, 30, engeller=self.ENGEL)
        self.assertTrue(ok_yakin)

        # Yeterli pil (%60) ile uzaklasma -> IZIN
        ok_dolu, _ = dinamik_enerji_kontrol((30.0, 0.0), (45.0, 0.0), 10.0, 60, engeller=self.ENGEL)
        self.assertTrue(ok_dolu)


class TestSuruIhaKontrol(unittest.TestCase):
    ENGEL = [{"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0}]

    def test_cagri_kodu_ve_formasyon_ayristirma(self):
        hedef1, k1 = suru_komut_ayristir("alfa on metre kalk")
        self.assertEqual(hedef1, ["alfa"])
        self.assertEqual(k1, {"tip": "komut", "metin": "10 metre kalk"})

        hedef2, k2 = suru_komut_ayristir("tüm sürü v formasyonu al")
        self.assertEqual(hedef2, ["alfa", "bravo", "charlie"])
        self.assertEqual(k2, {"tip": "formasyon", "sekil": "v"})

    def test_v_formasyonu_ayirma_ve_kule_kacinma(self):
        bas = {"alfa": (0.0, 0.0), "bravo": (-4.0, -5.0), "charlie": (-4.0, 5.0)}
        hedefler = formasyon_hedefleri((22.0, 0.0), sekil="v", aralik=6.0)
        rotalar, guvenli, min_d = suru_guvenli_rotalar(bas, hedefler, irtifa=10.0, engeller=self.ENGEL)
        self.assertTrue(guvenli)
        self.assertGreaterEqual(min_d, 3.5)
        self.assertIn("KACINMA", rotalar["alfa"]["bilgi"])

    def test_coklu_gorev_paylasimi_ve_kargo_cakisma_kilidi(self):
        gorevler, hata = suru_gorev_paylastir(
            "alfa kutu a yı al ve b işaretine götür, bravo alanı tara, charlie 10 metre ileri git"
        )
        self.assertIsNone(hata)
        self.assertEqual(len(gorevler), 3)
        self.assertEqual(gorevler[0]["hedefler"], ["alfa"])
        self.assertEqual(gorevler[0]["gorev"]["tip"], "kargo")
        self.assertEqual(gorevler[1]["hedefler"], ["bravo"])
        self.assertEqual(gorevler[1]["gorev"]["tip"], "otonom")
        self.assertEqual(gorevler[2]["hedefler"], ["charlie"])

        # v6.1: Çağrı kodu tekrar edilmeden 've' ile zincirleme ('10 metre kalk ve 20 metre ileri git' + miras)
        z1, h1 = suru_gorev_paylastir("10 metre kalk ve 20 metre ileri git")
        self.assertIsNone(h1)
        self.assertEqual(len(z1), 2)
        self.assertEqual(z1[0]["hedefler"], ["alfa", "bravo", "charlie"])
        self.assertEqual(z1[1]["hedefler"], ["alfa", "bravo", "charlie"])

        z2, h2 = suru_gorev_paylastir("alfa 10 metre kalk ve 10 metre sola git")
        self.assertIsNone(h2)
        self.assertEqual(len(z2), 2)
        self.assertEqual(z2[0]["hedefler"], ["alfa"])
        self.assertEqual(z2[1]["hedefler"], ["alfa"])

        # v6.1 & v6.2: 'buraya' demeden kısa ve 'yeni işaret bırak' otomatik adlandırma
        k_isaret = kargo_komut_coz("işaret d bırak")
        self.assertEqual(k_isaret, {"eylem": "isaret_birak", "ad": "işaret d"})
        k_yeni = kargo_komut_coz("yeni işaret bırak")
        self.assertEqual(k_yeni, {"eylem": "isaret_birak", "ad": "işaret d"})

        # v6.2: Yön belirtilmeyen '10 metre git' -> 'git ileri 10' + 'kalk ve 10 metre git' zinciri
        ham_git, _, _ = tahmin_guvenli("10 metre git")
        self.assertEqual(ham_git, "git ileri 10")
        ad_kalk, hata_kalk = zincir_coz("kalk ve 10 metre git")
        self.assertIsNone(hata_kalk)
        self.assertEqual([a["ham"] for a in ad_kalk], ["kalk 10", "git ileri 10"])

        # v6.3: Türkçe ek/yazım/kibar dil ve kargo hedef sızıntısı koruması
        self.assertEqual(tahmin_guvenli("on metre düz git")[0], "git ileri 10")
        self.assertEqual(tahmin_guvenli("20 metre geri gider misin")[0], "git geri 20")
        self.assertEqual(tahmin_guvenli("sürati 7 yap")[0], "hiz 7")
        self.assertEqual(tahmin_guvenli("sağa dön")[0], "don sag 90")
        self.assertEqual(tahmin_guvenli("sola dön")[0], "don sol 90")
        self.assertEqual(kargo_komut_coz("medical paketi al"), {"eylem": "kargo_al", "kargo": "medikal paket"})
        self.assertEqual(kargo_komut_coz("sağlık paketini al"), {"eylem": "kargo_al", "kargo": "medikal paket"})
        self.assertEqual(kargo_komut_coz("kutu b'yi üsse bırak"), {"eylem": "kargo_birak", "hedef": "üs"})
        self.assertEqual(kargo_komut_coz("kutu a'yı üsse götür"), {"eylem": "kargo_tasi", "kargo": "kutu a", "hedef": "üs"})
        hata_a = kargo_komut_coz("kutu b'yi a ya bırak")
        self.assertIsNotNone(hata_a)
        self.assertEqual(hata_a["eylem"], "hata")
        self.assertIn("bulunamadı", hata_a["sebep"])
        self.assertEqual(otonom_komut_coz("b işaretine git"), {"eylem": "noktaya_git", "ad": "işaret b"})
        self.assertEqual(otonom_komut_coz("keşif yap")["eylem"], "alan_tara")
        self.assertEqual(otonom_komut_coz("etrafında dön")["eylem"], "cember_tara")

        # v6.4: Zarf-fiiller ('yapıp', 'gittikten sonra', 'kalkıp'), ters tamlama ('a kutusunu') ve 4 adımlı karma zincir
        mc_parca = cumleyi_bol("10 metre kalk ve hızı 2 yapıp c işaretine gittikten sonra a kutusunu alıp b işaretine bırak")
        self.assertEqual(mc_parca, ["10 metre kalk", "hızı 2 yap", "c işaretine git", "a kutusunu alıp b işaretine bırak"])
        self.assertEqual(
            kargo_komut_coz("a kutusunu alıp b işaretine bırak"),
            {"eylem": "kargo_tasi", "kargo": "kutu a", "hedef": "işaret b"},
        )
        self.assertEqual(kargo_komut_coz("b işaretine bırak"), {"eylem": "kargo_birak", "hedef": "işaret b"})
        self.assertIsNone(kargo_komut_coz("hızı 2 yapıp c işaretine gittikten"))

        # Aynı kargo kutusunu iki İHA'ya atama -> çakışma reddi
        _, cakisma = suru_gorev_paylastir("alfa kutu a yı al, bravo kutu a yı al")
        self.assertIsNotNone(cakisma)
        self.assertIn("Çakışma engeli", cakisma)

    def test_dinamik_5_iha_formasyon_ayirma(self):
        filo5 = ["alfa", "bravo", "charlie", "delta", "echo"]
        hedefler = formasyon_hedefleri((15.0, 0.0), sekil="v", aralik=6.0, filo=filo5)
        self.assertEqual(len(hedefler), 5)
        guvenli, min_d, _ = suru_carpisma_denetle(hedefler)
        self.assertTrue(guvenli)
        self.assertGreaterEqual(min_d, 3.5)


class TestSiralamaVeDonguPlanlayici(unittest.TestCase):
    def test_siralama_ve_tekrar_acilimi_guvenli(self):
        # Sola 2 x 15 m = 30 m (kule dışı temiz koridor) -> ON-UCUS OK
        adimlar, hata = zincir_coz(
            "sırayla önce on metre kalk, sonra arka arkaya 2 defa 15 metre sola git, en son eve dön"
        )
        self.assertIsNone(hata)
        self.assertEqual([a["ham"] for a in adimlar], ["kalk 10", "git sol 15", "git sol 15", "eve_don"])
        ok, _, _ = on_ucus_dogrula(adimlar, baslangic_h=0.0, mod="STABILIZE")
        self.assertTrue(ok)

    def test_tekrar_geofence_kule_ve_max_tekrar_kilidi(self):
        # 4 x 15 m sola = 60 m -> 50 m Geofence ihlali 5. adımda kalkmadan yakalanır
        adimlar, hata = zincir_coz("on metre kalk sonra arka arkaya 4 defa 15 metre sola git")
        self.assertIsNone(hata)
        ok, hata_no, sebep = on_ucus_dogrula(adimlar, baslangic_h=0.0, mod="STABILIZE")
        self.assertFalse(ok)
        self.assertEqual(hata_no, 5)
        self.assertIn("Coğrafi sınır", sebep)

        # İleri 15 m -> (15, 0) tam Kuzey Kulesi emniyet çemberi içinde (11 + 4.5 = 15.5 m) -> Adım 2'de RED
        adimlar_kule, hata_k = zincir_coz("on metre kalk sonra 15 metre ileri git")
        self.assertIsNone(hata_k)
        ok_k, hno_k, sebep_k = on_ucus_dogrula(adimlar_kule, baslangic_h=0.0, mod="STABILIZE")
        self.assertFalse(ok_k)
        self.assertEqual(hno_k, 2)
        self.assertIn("yasaklı bölge", sebep_k.lower())

        # 25 defa -> MAX_TEKRAR (10) güvenlik reddi
        _, tekrar_hata = zincir_coz("on metre kalk sonra 25 defa 5 metre sola git")
        self.assertIsNotNone(tekrar_hata)
        self.assertIn("Güvenlik sınırı", tekrar_hata)

    def test_engelsiz_acik_pist_modu(self):
        # Engelsiz (engeller=[]) modda 15 m ileri serbesttir (kule kontrolü devre dışı)
        adimlar, hata = zincir_coz("on metre kalk sonra 15 metre ileri git")
        self.assertIsNone(hata)
        ok_engelsiz, _, _ = on_ucus_dogrula(adimlar, baslangic_h=0.0, mod="STABILIZE", engeller=[])
        self.assertTrue(ok_engelsiz)


class TestIsaretVeKargoPickAndPlace(unittest.TestCase):
    ENGEL = [
        {"ad": "Kuzey Kulesi", "x": 11.0, "y": 0.0, "yaricap": 3.0, "max_irtifa": 25.0},
        {"ad": "Doğu Yasaklı Bölge", "x": 0.0, "y": 12.0, "yaricap": 3.0, "max_irtifa": 25.0},
    ]

    def test_isaret_ve_kargo_komut_ayristirma(self):
        import copy
        d = copy.deepcopy(VARSAYILAN_KARGOLAR)
        self.assertEqual(kargo_komut_coz("buraya d işareti bırak", durum=d, hafiza_dosya=None), {"eylem": "isaret_birak", "ad": "işaret d"})
        self.assertEqual(kargo_komut_coz("kutu a'yı al ve b işaretine götür", durum=d, hafiza_dosya=None), {"eylem": "kargo_tasi", "kargo": "kutu a", "hedef": "işaret b"})
        self.assertEqual(kargo_komut_coz("hedef a'yı a konumundan b konumuna götür", durum=d, hafiza_dosya=None), {"eylem": "kargo_tasi", "kargo": "kutu a", "hedef": "işaret b"})
        self.assertEqual(kargo_komut_coz("medikal paketi al", durum=d, hafiza_dosya=None), {"eylem": "kargo_al", "kargo": "medikal paket"})
        self.assertEqual(kargo_komut_coz("yükü bırak", durum=d, hafiza_dosya=None), {"eylem": "kargo_birak", "hedef": None})

    def test_kargo_kacinma_kiskac_kilidi_ve_yuklu_enerji(self):
        import copy
        d = copy.deepcopy(VARSAYILAN_KARGOLAR)
        # 1) Dolu batarya ile Kutu A -> İşaret B planı geçer
        ok, plan, _ = kargo_gorev_planla(
            {"eylem": "kargo_tasi", "kargo": "kutu a", "hedef": "işaret b"},
            (0.0, 0.0), 10.0, batarya_yuzde=85, engeller=self.ENGEL, durum=d, hafiza_dosya=None,
        )
        self.assertTrue(ok)
        self.assertGreaterEqual(len(plan["rota_al"]), 1)
        self.assertGreaterEqual(len(plan["rota_birak"]), 1)

        # 2) Kıskaç boşken bırakma -> RED
        ok_bos, _, sebep_bos = kargo_gorev_planla(
            {"eylem": "kargo_birak", "hedef": None}, (0.0, 0.0), 10.0, engeller=self.ENGEL, durum=d, hafiza_dosya=None,
        )
        self.assertFalse(ok_bos)
        self.assertIn("kıskaç boş", sebep_bos.lower())

        # 3) Düşük pil (%28) + yüklü taşıma -> Enerji bütçesi RED
        ok_pil, _, sebep_pil = kargo_gorev_planla(
            {"eylem": "kargo_tasi", "kargo": "kutu a", "hedef": "işaret b"},
            (0.0, 0.0), 10.0, batarya_yuzde=28, engeller=self.ENGEL, durum=d, hafiza_dosya=None,
        )
        self.assertFalse(ok_pil)
        self.assertIn("enerji bütçesi", sebep_pil.lower())

        # 4) Kıskaç doluyken 2. kargo alma -> RED
        kargo_durum_guncelle(d, "al", kargo_ad="kutu a", dosya=None)
        ok_dolu, _, sebep_dolu = kargo_gorev_planla(
            {"eylem": "kargo_al", "kargo": "kutu b"}, (0.0, 0.0), 10.0, batarya_yuzde=85, engeller=self.ENGEL, durum=d, hafiza_dosya=None,
        )
        self.assertFalse(ok_dolu)
        self.assertIn("kıskaç dolu", sebep_dolu.lower())


class TestHavadaAcilSesKesme(unittest.TestCase):
    def test_barge_in_tetikleme_ve_sinif_korumasi(self):
        kesici = AcilSesKesici(aktif=False)
        self.assertFalse(kesici.kesme_olayi.is_set())
        self.assertFalse(kesici.simule_tetikle("ileri_git"))
        self.assertFalse(kesici.kesme_olayi.is_set())
        self.assertTrue(kesici.simule_tetikle("eve_don", guven=0.97))
        self.assertTrue(kesici.kesme_olayi.is_set())
        self.assertEqual(kesici.tetiklenen_komut, "eve_don")


if __name__ == "__main__":
    unittest.main(verbosity=2)
