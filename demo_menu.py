import os
import shutil
import subprocess
import sys

PY = sys.executable


def calistir_komut(cmd):
    print("\n" + "-" * 72)
    print("Çalıştırılan komut:", " ".join(cmd))
    print("-" * 72 + "\n")
    try:
        subprocess.run(cmd, check=False)
    except KeyboardInterrupt:
        print("\nİşlem kullanıcı tarafından durduruldu.")
    input("\nMenüye dönmek için Enter tuşuna basın...")


def menu_yazdir():
    print("\n" + "=" * 72)
    print("  TÜRKÇE SESLİ KOMUTLA İHA KONTROLÜ — SUNUM VE DOĞRULAMA MENÜSÜ (v6.0)")
    print("=" * 72)
    print("  [Simülatör Gerektirmeyen Test ve Ölçümler]")
    print("   1) Otomatik Güvenlik, Kargo, Döngü, Sürü, Biyometri ve ONNX Testleri (43 test)")
    print("   2) Saf ONNX + NumPy Canlı Motor ve Bellek Ölçümü (PyTorch yok)")
    print("   3) Tek Çekirdek (1 CPU) Kısıtlı Kaynak Ölçümü")
    print("   4) Klasik ML (TF-IDF + SVM/LogReg) vs Model B1 Karşılaştırması")
    print("   5) Güven Eşiği ve Yanlış Kabul Analizi")
    print("   6) Sıralama, Tekrar/Döngü ('2 defa 15 m') ve Ön-Uçuş Simülasyonu (7/7)")
    print("   7) Çevrimdışı Piper Türkçe Sesli Geri Bildirim Testi (TTS)")
    print("   8) Saf NumPy Uyarlamalı SNR Pervane Filtresi (Hızlı Test)")
    print("   9) Pervane Filtresi 24 Seslik Kıyaslama Deneyi (~3 dk)")
    print("  10) 7. Katman: Yetkili Pilot Ses Biyometrisi Deneyi (TAR/TRR/EER)")
    print("  11) Dinamik Enerji Bütçesi (Yüklü Smart RTH) ve Çoklu İHA Sürü Testi")
    print("  12) İşaret vs Kargo (Pick-and-Place) ve Havada Acil Kesme Doğrulaması")
    print()
    print("  [ArduPilot SITL / Gazebo / Mission Planner Uçuş Testleri]")
    print("  13) Sim-to-Real Fail-Safe ve Canlı Telemetri Doğrulaması (7/7)")
    print("  14) 10 Komutluk Otomatik Görev Gösterimi (2D / 3D Gazebo)")
    print("  15) Zincirleme Uçuş Testi + 3B Kara Kutu Grafik Raporu")
    print("  16) 20 Tekrarlı (200 Komut) Resmi Görev Başarımı Testi")
    print("  17) Canlı Mikrofonlu Hibrit Sesli Uçuş (Bas-Konuş)")
    print("  18) Eller Serbest + Havada Acil Kesmeli Sesli Uçuş (--havada-dinle)")
    print("  19) Canlı Web Yer Kontrol Kokpiti (http://localhost:8080)")
    print("  20) Canlı Web Kokpiti — Sınırsız Pil Uzun Sunum Modu (--pil-sinirsiz)")
    print("  21) 3B Yasaklı Bölge ve Otomatik Engelden Kaçınma Testi")
    print("  22) Rüzgâr (8 m/s) ve Sensör Arıza Enjeksiyon Stres Testi (4/4)")
    print("  23) Gerçek Çoklu SITL MAVLink Sürü Uçuşu (3 Eşzamanlı ArduCopter)")
    print()
    print("  [Kara Kutu ve Kitle Kaynaklı Veri Toplama Hattı]")
    print("  24) Mevcut Kara Kutu Günlüğünden 3B Rapor Üret (0.25x-2x Hız)")
    print("  25) Google Drive Otomatik Senkron (İndir -> Filtrele -> Birleştir -> Sil)")
    print("  26) Bekleyen Şüpheli Sesleri Dinleyip Onayla / Sil (supheliler/)")
    print()
    print("   0) Çıkış")
    print("=" * 72)


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    while True:
        menu_yazdir()
        secim = input("Seçiminiz (0-26): ").strip()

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
            calistir_komut([PY, "ses_kimlik.py", "--deney"])
        elif secim == "11":
            subprocess.run([PY, "enerji_butce.py"], check=False)
            print()
            calistir_komut([PY, "suru_kontrol.py"])
        elif secim == "12":
            subprocess.run([PY, "kargo_gorev.py"], check=False)
            print()
            calistir_komut([PY, "acil_kesici.py"])
        elif secim == "13":
            calistir_komut([PY, "sim2real_test.py"])
        elif secim == "14":
            calistir_komut([PY, "gorev_testi.py"])
        elif secim == "15":
            subprocess.run([PY, "gorev_zincir_test.py"], check=False)
            calistir_komut([PY, "kara_kutu_ozet.py"])
        elif secim == "16":
            calistir_komut([PY, "gorev_20_test.py"])
        elif secim == "17":
            calistir_komut([PY, "sesli_ucus.py"])
        elif secim == "18":
            calistir_komut([PY, "sesli_ucus.py", "--eller-serbest", "--havada-dinle"])
        elif secim == "19":
            calistir_komut([PY, "kokpit_sunucu.py"])
        elif secim == "20":
            calistir_komut([PY, "kokpit_sunucu.py", "--pil-sinirsiz"])
        elif secim == "21":
            calistir_komut([PY, "engel_test.py"])
        elif secim == "22":
            calistir_komut([PY, "stres_testi.py"])
        elif secim == "23":
            calistir_komut([PY, "suru_sitl.py", "--demo", "--adet", "3"])
        elif secim == "24":
            calistir_komut([PY, "kara_kutu_ozet.py"])
        elif secim == "25":
            calistir_komut([PY, "drive_senkron.py"])
        elif secim == "26":
            calistir_komut([PY, "ses_denetle.py", "--supheli-incele"])
        else:
            print("Geçersiz seçim. Lütfen 0 ile 26 arasında bir sayı girin.")


if __name__ == "__main__":
    main()
