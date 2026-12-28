import os
import shutil
import subprocess
import sys

PY = sys.executable


def calistir_komut(cmd):
    print("\n" + "-" * 68)
    print("Çalıştırılan komut:", " ".join(cmd))
    print("-" * 68 + "\n")
    try:
        subprocess.run(cmd, check=False)
    except KeyboardInterrupt:
        print("\nİşlem kullanıcı tarafından durduruldu.")
    input("\nMenüye dönmek için Enter tuşuna basın...")


def menu_yazdir():
    print("\n" + "=" * 68)
    print("  TÜRKÇE SESLİ KOMUTLA İHA KONTROLÜ — SUNUM VE DOĞRULAMA MENÜSÜ")
    print("=" * 68)
    print("  [Simülatör Gerektirmeyen Test ve Ölçümler]")
    print("   1) Otomatik Güvenlik ve ONNX Birim Testleri (31 test)")
    print("   2) Saf ONNX + NumPy Canlı Motor ve Bellek Ölçümü (PyTorch yok)")
    print("   3) Tek Çekirdek (1 CPU) Kısıtlı Kaynak Ölçümü")
    print("   4) Klasik ML (TF-IDF + SVM/LogReg) vs Model B1 Karşılaştırması")
    print("   5) Güven Eşiği ve Yanlış Kabul Analizi")
    print("   6) Zincirleme Komut ve Ön-Uçuş Simülasyonu (Çevrimdışı 5/5)")
    print("   7) Çevrimdışı Türkçe Sesli Geri Bildirim Testi (TTS)")
    print("   8) Saf NumPy Pervane Gürültü Filtresi (Hızlı Test)")
    print("   9) Pervane Gürültü Filtresi 24 Seslik Kıyaslama Deneyi (~1 dk)")
    print()
    print("  [ArduPilot SITL / Gazebo / Mission Planner Uçuş Testleri]")
    print("  10) Sim-to-Real Fail-Safe ve Canlı Telemetri Doğrulaması (7/7)")
    print("  11) 10 Komutluk Otomatik Görev Gösterimi (2D / 3D Gazebo)")
    print("  12) Zincirleme Uçuş Testi + Kara Kutu Grafik Raporu (HTML & PNG)")
    print("  13) 20 Tekrarlı (200 Komut) Resmi Görev Başarımı Testi")
    print("  14) Canlı Mikrofonlu Hibrit Sesli Uçuş (Bas-Konuş)")
    print("  15) Eller Serbest Sesli Uçuş (Uyanma Kelimesi: komut / asistan / iha)")
    print("  16) Canlı Web Yer Kontrol Kokpiti (http://localhost:8080)")
    print("  17) 3D Yasaklı Bölge ve Otomatik Engelden Kaçınma Testi")
    print("  18) Rüzgâr (8 m/s) ve Sensör Arıza Enjeksiyon Stres Testi")
    print()
    print("  [Kara Kutu ve Veri Toplama Hattı]")
    print("  19) Mevcut Kara Kutu Günlüğünden Rapor Üret (ucus_kaydi.csv)")
    print("  20) Gelen Gönüllü Sesleri Yerel Karantina Denetiminden Geçir")
    print("  21) Google Drive Otomatik Senkron (İndir -> Filtrele -> Birleştir -> Sil)")
    print()
    print("   0) Çıkış")
    print("=" * 68)


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    while True:
        menu_yazdir()
        secim = input("Seçiminiz (0-21): ").strip()

        if secim == "0":
            print("Çıkış yapıldı.")
            break
        elif secim == "1":
            calistir_komut([PY, "-m", "unittest", "test_sistem.py", "-v"])
        elif secim == "2":
            calistir_komut([PY, "onnx_motor.py"])
        elif secim == "3":
            if shutil.which("taskset"):
                calistir_komut(["taskset", "-c", "0", PY, "kisitli_olcum.py"])
            else:
                calistir_komut([PY, "kisitli_olcum.py"])
        elif secim == "4":
            calistir_komut([PY, "baseline_karsilastirma.py"])
        elif secim == "5":
            calistir_komut([PY, "esik_test.py"])
        elif secim == "6":
            calistir_komut([PY, "planlayici.py"])
        elif secim == "7":
            calistir_komut([PY, "sesli_yanit.py"])
        elif secim == "8":
            calistir_komut([PY, "gurultu_filtre.py"])
        elif secim == "9":
            calistir_komut([PY, "filtre_deneyi.py"])
        elif secim == "10":
            calistir_komut([PY, "sim2real_test.py"])
        elif secim == "11":
            calistir_komut([PY, "gorev_testi.py"])
        elif secim == "12":
            print("\n" + "-" * 68)
            print("1/2: Zincirleme uçuş testi başlatılıyor...")
            print("-" * 68 + "\n")
            subprocess.run([PY, "gorev_zincir_test.py"], check=False)
            print("\n" + "-" * 68)
            print("2/2: Kara kutu raporu oluşturuluyor...")
            print("-" * 68 + "\n")
            subprocess.run([PY, "kara_kutu_ozet.py"], check=False)
            input("\nMenüye dönmek için Enter tuşuna basın...")
        elif secim == "13":
            calistir_komut([PY, "gorev_20_test.py"])
        elif secim == "14":
            calistir_komut([PY, "sesli_ucus.py"])
        elif secim == "15":
            calistir_komut([PY, "sesli_ucus.py", "--eller-serbest"])
        elif secim == "16":
            calistir_komut([PY, "kokpit_sunucu.py"])
        elif secim == "17":
            calistir_komut([PY, "engel_test.py"])
        elif secim == "18":
            calistir_komut([PY, "stres_testi.py"])
        elif secim == "19":
            calistir_komut([PY, "kara_kutu_ozet.py"])
        elif secim == "20":
            calistir_komut([PY, "ses_denetle.py"])
        elif secim == "21":
            calistir_komut([PY, "drive_senkron.py"])
        else:
            print("Geçersiz seçim. Lütfen 0 ile 21 arasında bir sayı girin.")


if __name__ == "__main__":
    main()
