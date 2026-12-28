<div align="center">

# Küçük Transformer Modelleriyle Türkçe Sesli Komutla İHA Kontrolü

Çevrimdışı çalışan, düşük bellekli (ONNX 8-bit), 3B engelden kaçınmalı ve çok katmanlı güvenlik doğrulamalı Türkçe sesli insansız hava aracı kontrol sistemi

[![Canlı Demo](https://img.shields.io/badge/Canl%C4%B1%20Demo-Hugging%20Face%20Spaces-FFD21E?style=flat&logo=huggingface&logoColor=000)](https://huggingface.co/spaces/tekkenkazuya/turkce-sesli-iha)
[![Proje Raporu](https://img.shields.io/badge/Proje%20Raporu-Web%20%2F%20PDF-1D1D1F?style=flat)](https://aisezhel.github.io/turkce-sesli-iha/proje_raporu.html)
[![IEEE SİU Bildiri](https://img.shields.io/badge/IEEE%20S%C4%B0U%20Bildiri-PDF%20(4%20Sayfa)-B91C1C?style=flat)](https://aisezhel.github.io/turkce-sesli-iha/bildiri_ieee_siu.pdf)
[![Ses Katkısı](https://img.shields.io/badge/Ses%20Katk%C4%B1s%C4%B1-G%C3%B6n%C3%BCll%C3%BC%2040%20Komut-0071E3?style=flat&logo=githubpages&logoColor=white)](https://aisezhel.github.io/turkce-sesli-iha/ses_toplama.html)
[![CI Testleri](https://img.shields.io/github/actions/workflow/status/aisezhel/turkce-sesli-iha/ci.yml?branch=main&style=flat&logo=githubactions&logoColor=white&label=CI%20Testleri)](https://github.com/aisezhel/turkce-sesli-iha/actions/workflows/ci.yml)
[![Saf ONNX](https://img.shields.io/badge/ONNX%20INT8-184.9%20MB%20RAM-2563EB?style=flat&logo=onnx&logoColor=white)](#3-kısıtlı-donanım-1-cpu-saf-onnx-canlı-motor-ve-görev-başarımı)
[![Görev Testi](https://img.shields.io/badge/G%C3%B6rev%20Testi-20%2F20%20(%25100)-16A34A?style=flat)](#3-kısıtlı-donanım-1-cpu-saf-onnx-canlı-motor-ve-görev-başarımı)
[![Lisans: MIT](https://img.shields.io/badge/Lisans-MIT-475569?style=flat)](LICENSE)

</div>

---

## Genel Bakış

Bu proje, internet bağlantısına ihtiyaç duymadan (çevrimdışı) çalışan Türkçe sesli komutları yapılandırılmış uçuş komutlarına dönüştüren, çok katmanlı güvenlik doğrulayıcısı ile 3B yasaklı bölge engelden kaçınma planlayıcısından geçiren ve standart MAVLink protokolü üzerinden **ArduPilot SITL**, **Mission Planner**, **Canlı Web Yer Kontrol Kokpiti** ve **3D Gazebo Jetty** ortamındaki dört pervaneli bir İHA'yı yöneten hibrit bir yapay zekâ kontrol sistemidir. Mimari, bağlantı adresi ve güvenlik profili üzerinden gerçek Pixhawk/ArduPilot donanımına geçişe (Sim-to-Real) uyumlu olacak şekilde tasarlanmıştır.

- **Tarayıcıda Kurulumsuz Demo:** [Hugging Face Spaces](https://huggingface.co/spaces/tekkenkazuya/turkce-sesli-iha) · [GitHub Pages](https://aisezhel.github.io/turkce-sesli-iha/) (WebAssembly üzerinde doğrudan çalışan `1.69 MB` ONNX INT8 model, sayısal sadakat koruması, 3B yasaklı kule kaçınması, zincirleme ön-uçuş simülasyonu, 50 m geofence radarı ve kara kutu CSV dışa aktarımı).
- **Kitle Kaynaklı Ses Toplama Platformu:** [Gönüllü Türkçe İHA Ses Katkı Sayfası](https://aisezhel.github.io/turkce-sesli-iha/ses_toplama.html) (mobil uyumlu 16 kHz WAV kayıt arayüzü, anonim katılım onayı, Google Drive karantina aktarımı ve 3 katmanlı otomatik Anti-Troll kalite denetimi).

---

## Sistem Mimarisi

```mermaid
flowchart TB
    subgraph K1["1. Ses Girişi, Eller Serbest Uyanma ve Akustik Ön-İşleme"]
        A["Mikrofon (16 kHz · 0.5 sn Ön-Tamponlu VAD · Bas-Konuş veya Eller Serbest · ses_test.py)"]
        A1["Saf NumPy 80-Bant Slaney Mel-Spektrogram (onnx_motor.py)"]
        A2["Uyarlamalı Pervane Gürültü Filtresi (Opsiyonel · -19 dB · 21.7 ms · gurultu_filtre.py)"]
        A --> A1
        A --> A2
    end

    subgraph K2["2. Çift Yollu Saf ONNX 8-bit Motor ve Nöral-Sembolik Koruma (184.9 MB RAM · PyTorch Yok)"]
        B["Model C Hızlı Yol (9.67 MB ONNX INT8 · in / bekle / eve_don · ~200 ms)"]
        C["Model A Konuşma Tanıma (whisper.cpp 8-bit) ve Uyanma Kelimesi Süzgeci (komut / asistan / iha)"]
        D["Türkçe Sayı Normalizer ve Zincirleme Planlayıcı (planlayici.py)"]
        D2["Model B1 v2.4 (1.69 MB ONNX INT8 · 13.5 ms) + Sayısal Sadakat Koruması (onnx_motor.py)"]
        A1 --> B
        A2 --> C
        C --> D
        D --> D2
    end

    subgraph K3["3. Ön-Uçuş Simülasyonu, 3B Engelden Kaçınma ve 6 Katmanlı Sim-to-Real Güvenlik"]
        P["Atomik Ön-Uçuş Durum Simülasyonu (İrtifa · Mod · 50 m Geofence · planlayici.py)"]
        O["3B Yasaklı Bölge ve Teğet Engelden Kaçınma Planlayıcısı (Kuzey / Doğu Kuleleri · engel.py)"]
        T["Çevrimdışı Türkçe TTS Kokpit Anonsu (Piper Nöral ONNX · Yankı Korumalı · sesli_yanit.py)"]
        E["Hibrit Sesli Onay (Model C ONNX + whisper.cpp Destekli · Fail-Safe)"]
        F["6 Katmanlı Güvenlik Doğrulayıcısı (Batarya >= %25 · GPS 3D Fix 6+ Uydu · Pilot ve Arm Kilidi · komut.py)"]
        B -->|"Acil Komut >= %88"| P
        D2 -->|"Tekli veya Zincirleme Plan"| P
        P --> O
        O --> T
        T --> E
        E -->|"Onaylandı"| F
    end

    subgraph K4["4. Uçuş Kontrolü, Canlı Kokpit, Simülasyon ve Denetim"]
        G["pymavlink ve Kapalı Döngü Hedef Bekleme (MAV_TYPE_GCS Süzgeçli · ucus.py)"]
        H["ArduPilot SITL / Gerçek Pixhawk İHA (Guided Kipi · ayarlar.json)"]
        W["Canlı Web Yer Kontrol Kokpiti (http://localhost:8080 · Radar + Pilot Devralma · kokpit_sunucu.py)"]
        I["Mission Planner (UDP 14550 · 2D Harita + HUD)"]
        J["3D Gazebo Jetty (iha_engelli_pist.sdf · RTX 3050 GPU)"]
        K["Kara Kutu Günlüğü ve Rapor (ucus_kaydi.csv -> HTML ve PNG · kara_kutu_ozet.py)"]
        F --> G
        G --> H
        H -->|"Telemetri (İrtifa · Konum · Mod · Batarya · GPS)"| F
        H -->|"Telemetri"| W
        H --> I
        H --> J
        F -.->|"Denetim Kaydı"| K
    end
```

---

## Simülasyon, Canlı Kokpit, Web Arayüzleri ve Kara Kutu Görüntüleri

| Canlı Web Yer Kontrol Kokpiti (ArduPilot + 3B Kule Kaçınma) | 3D Gazebo Jetty Yasaklı Kule Parkuru (`kalk=OK · kacinmali_git=OK · eve_don=OK`) |
| :---: | :---: |
| ![Canlı Web Yer Kontrol Kokpiti ve 3B Kule Kaçınma](gorseller/kokpit_canli_kacinma.png) | ![3D Gazebo Kırmızı Yasaklı Kule Parkuru](gorseller/gazebo_3d_kule_kacinma.jpg) |

| Mission Planner Yer Kontrol İstasyonu ve Sunum Menüsü | MAVProxy Telemetri Konsolu ve Uydu Haritası |
| :---: | :---: |
| ![Mission Planner Canlı Uçuş](gorseller/mission_planner_demo.jpg) | ![MAVProxy Konsol ve Harita](gorseller/mavproxy_console_map.jpg) |

| Kitle Kaynaklı Gönüllü Ses Toplama Platformu (16 kHz Karantina) | Tarayıcıda ONNX WebAssembly Demosu (60 m Ön-Uçuş Geofence Engeli) |
| :---: | :---: |
| ![Gönüllü Türkçe İHA Ses Toplama Arayüzü](gorseller/ses_toplama_ui.png) | ![WebAssembly Demo ve Ön-Uçuş Geofence](gorseller/web_demo_geofence.png) |

![Kara Kutu Uçuş Denetim Özeti](gorseller/kara_kutu_rapor.png)

---

## Desteklenen Komut Seti

| Kategori | Örnek İfade | Model Çıktısı | ArduPilot / Sistem Karşılığı |
|---|---|---|---|
| **Kalkış** | "on metre kalk" / "kalk" | `kalk 10` / `kalk` (eksikse sesle sorar) | `MAV_CMD_NAV_TAKEOFF` |
| **İniş** (Hızlı Yol) | "yere in" | `in` | `MAV_CMD_NAV_LAND` |
| **Eve dönüş** (Hızlı Yol) | "eve dön" | `eve_don` | Engelden kaçınmalı dönüş + `LAND` / `RTL` |
| **Bekleme** (Hızlı Yol) | "olduğun yerde bekle" | `bekle` | Sıfır öteleme (hover) |
| **Öteleme ve Kaçınma** | "yirmi metre ileri git" / "on yedi metre ileri git" | `git ileri 20` / `git ileri 17` | `SET_POSITION_TARGET_LOCAL_NED` (engel varsa teğet ara nokta) |
| **İrtifa** | "beş metre yüksel" / "üç metre alçal" | `yuksel 5` / `alcal 3` | `SET_POSITION_TARGET_LOCAL_NED` |
| **Dönüş (Serbest Açı)** | "doksan derece sağa dön" / "otuz yedi derece sağa dönün" | `don sag 90` / `don sag 37` | `MAV_CMD_CONDITION_YAW` |
| **Hız** | "yavaşla" / "hızı ona çıkar" | `hiz 2` / `hiz 10` | `MAV_CMD_DO_CHANGE_SPEED` |
| **Zincirleme Görev** | "kalk on metre ve beş metre ileri git sonra eve dön" | Sıralı uçuş planı + ön-uçuş simülasyonu | Atomik doğrulama sonrası sıralı yürütme |
| **Otonom Alan Tarama (SAR)** | "alanı tara" / "yirmi metre bölgeyi tara" | `alan_tara` (3B kule kaçınmalı zikzak grid) | Çoklu `MAV_FRAME_LOCAL_NED` arama rotası |
| **360° Çember Gözetleme** | "çember çiz" / "on metre yarıçapla gözetle" | `cember_tara` (8 noktalı güvenli yörünge) | Geofence ve kule korumalı dairesel keşif |
| **Anlamsal Konum Hafızası** | "burayı hedef a olarak kaydet" -> "hedef a'ya dön" | `nokta_kaydet` / `noktaya_git` | Kalıcı konum kaydı ve kaçınmalı geri dönüş |
| **Eller Serbest Uyanma** | "komut, on metre kalk" / "asistan" | Uyanma kelimesi ayıklanır; sohbet yoksayılır | Klavyesiz sürekli dinleme (`--eller-serbest`) |
| **Onay / İptal** | "onayla" / "onaylıyorum" / "evet" / "iptal" | Model C + `whisper.cpp` çift doğrulama | Sistem içi fail-safe onay (~200 ms) |
| **Reddet** | "bana kahve getir" / "motoru kapat" | `reddet` | Güvenlik katmanınca engellenir |

---

## Deney ve Performans Sonuçları

### 1. Klasik ML Baseline ile Küçük ve Ön-Eğitimli Transformer Karşılaştırması

| Model | Şablon Testi (`test.tsv`, 840) | Doğal Konuşma (`elle_test_son.tsv`, 38) | Çıkarım Hızı (CPU) | Mimari Özellik |
|---|---|---|---|---|
| **TF-IDF (`char 2-5`) + Logistic Reg.** | `%99.8` (F1: `%99.8`) | `%94.7` (F1: `%95.9`) | `< 0.01 ms` | Sınıf tahmini; harici sayı ayrıştırıcı gerekir |
| **TF-IDF (`char 2-5`) + Linear SVM** | `%99.8` (F1: `%99.8`) | `%94.7` (F1: `%95.9`) | `< 0.01 ms` | Sınıf tahmini; harici sayı ayrıştırıcı gerekir |
| **Model B1 v2.0** (Sıfırdan 1.4M Transformer, ONNX INT8) | `%97.4` tam | `%71.1` (27/38) | `13.2 ms` | `1.69 MB`; eylem, yön ve sayıyı tek geçişte üretir |
| **Model B1 v2.4** (`BERTurk` Damıtmalı + Sayısal Sadakat Koruması) | **`%96.7`** tam | **`%76.3` (29/38)** | **`13.5 ms`** | Aynı `1.69 MB` boyutta v1.0 (`%55.3`) üzerine +21.0 puan artış; eğitim dışı sayılarda sıfır basamak kaybı |
| **Model B2** (Ön-eğitimli `BERTurk` 110M + Sayı Çözücü) | **`%97.5`** (819/840) | **`%94.7` (36/38)** | GPU (Colab T4) | Öğretmen model ve yer istasyonu referansı |

> **Mimari Değerlendirme (TF-IDF + SVM ve Nöral-Sembolik Küçük Transformer):** Karakter n-gram tabanlı `TF-IDF + Linear SVM`, sabit sınıf etiketlemede düşük gecikme ve yüksek doğruluk sağlayan güçlü bir klasik referans sunmaktadır; ancak yalnızca sınıf etiketi üretebilmekte ve sayısal parametreler için harici kural tabanlı bir ayrıştırıcıya bağımlı kalmaktadır. Sıfırdan eğitilmiş harf bazlı Seq2Seq Transformer (**Model B1**, `1.69 MB` ONNX INT8) ise eylem, yön ve sayısal parametreyi tek geçişte üretebilmekte, konuşma tanıma kaynaklı harf bozulmalarını telafi edebilmekte ve Nöral-Sembolik Sayısal Sadakat Koruması (`_sayisal_sadakat_duzelt`) sayesinde eğitim kümesinde geçmeyen serbest sayılarda (`37°`, `17 m`) basamak düşürme hatasını ortadan kaldırmaktadır.

### 2. Ses Modelleri, Pervane Gürültüsü Dayanıklılığı ve Akustik Filtre Deneyi (24 Gerçek Kayıt)

| Model / Hat | Sessiz (Temiz) | Orta Gürültü (15 dB) | Ağır Pervane Gürültüsü (5 dB) |
|---|---|---|---|
| **İki Aşamalı (`A + B` v2.0:** `whisper.cpp` + Model B1) | `%75.0` (18/24) | `%75.0` (18/24) | `%58.3` (14/24) |
| **Model C v1** (Tek model, temiz eğitim) | `%75.0` (18/24) | `%62.5` (15/24) | `%37.5` (9/24) |
| **Model C v2** (Tek model, gürültülü ve hız çoğaltmalı eğitim) | **`%83.3` (20/24)** | `%83.3` (20/24) | **`%75.0` (18/24)** |
| **İki Aşamalı (`A + B` v2.4 damıtmalı, Filtresiz)** | **`%87.5` (21/24)** | `%83.3` (20/24) | `%75.0` (18/24) |
| **İki Aşamalı (`A + B` v2.4 + Sabit Pervane Filtresi, `21.7 ms`)** | `%75.0` (18/24) (-12.5) | **`%87.5` (21/24)** (+4.2 puan) | **`%75.0` (18/24)** (+0.0) |
| **İki Aşamalı (`A + B` v2.4 + Uyarlamalı SNR Kapısı, `8.7 ms`)** | **`%83.3` (20/24)** (Sabite göre +8.3 puan) | **`%87.5` (21/24)** (+4.2 puan) | **`%75.0` (18/24)** (`Kapı: 24/24`) |

> **Uyarlamalı Akustik Kapı Bulgusu (`gurultu_filtre.py`, `8.7 ms`, `123.4 MB` RAM, `PyTorch: False`):** En sessiz `%5` (~100 ms) taban ile aktif `%80` konuşma çerçevelerinden hesaplanan kör SNR kapısı (`< 15.0 dB` eşiği), sessiz ortamda (`ort. 20.3 dB`) sabit filtrenin neden olduğu kaybı `+8.3 puan` geri kazanmış (`%75.0 -> %83.3`), orta pervane gürültüsünde (`15 dB`, `ort. 8.9 dB`) ise `%87.5` başarısını (`+4.2 puan`, `>= %85` hedefi) koruyarak çalışma süresini `21.7 ms`'den `8.7 ms`'ye düşürmüştür.

### 3. Kısıtlı Donanım (`1 CPU`), Saf ONNX Canlı Motor ve Görev Başarımı

- **Saf ONNX + NumPy Canlı Motor (`onnx_motor.py`, `PyTorch: False`, `Transformers: False`):**
  - OpenAI Whisper uyumlu 80 bantlı Slaney Mel-spektrogramı saf NumPy ile yazılarak canlı çıkarımda PyTorch ve Transformers bağımlılıkları tamamen kaldırılmıştır.
  - **Canlı Sistem Tepe RAM (`Model B1` + `Model C` birlikte):** **`184.9 MB`** (ilk PyTorch sürümü `940.5 MB` üzerinden 5.1 kat azalma; hedef: `<= 400 MB`).
  - **Tek Çekirdek (`taskset -c 0`, 1 CPU, ONNX 8-bit):** Model B1 `1.69 MB` / `13.5 ms` / `68.3 MB` RAM; Model C v2 `9.67 MB` / `348.4 ms` (hedef: `<= 2 sn`).
- **Model A (`whisper-tiny` ince ayar):** 63 eğitim kaydıyla Kelime Hata Oranı (WER) `%91.7` değerinden `%41.7` değerine (50.0 puan düşüş) indirilmiştir.
- **Güven Eşiği (`0.95`):** `test.tsv` üzerindeki yanlış kabul oranı `%2.3` seviyesinden **`%0.0` (0/87)** seviyesine düşürülmüştür.
- **Resmi 20 Tekrarlı Görev Başarımı (`gorev_20_test.py`):** **`20 / 20`** (`200 / 200` komut = **`%100.0`**, **`105.0 MB` RAM**, `PyTorch: False`; hedef: `>= 18/20`).
- **Zincirleme Çoklu Komut ve Ön-Uçuş Simülasyonu (`planlayici.py` + `gorev_zincir_test.py`):** **`5 / 5`** (`105.2 MB` RAM). 60 m coğrafi sınır aşımı, 100 m irtifa tuzağı ve kapsam dışı komutlar kalkış öncesinde engellenmiştir.
- **3B Yasaklı Bölge ve Otomatik Engelden Kaçınma (`engel.py` + `engel_test.py` + `iha_engelli_pist.sdf`):**
  - Silindirik 3B yasaklı bölgeler (`Kuzey Kulesi` NED `(11, 0, r=3 m, h=25 m)` ve `Doğu Yasaklı Bölge` NED `(0, 12, r=3 m, h=25 m)`) için `1.5 m` emniyet paylı geometrik çarpışma denetimi ve teğet ara nokta rotalaması (`[(11.0, 6.1), (20.0, 0.0)]`) uygulanmıştır.
  - Çevrimdışı geometri testi **`4 / 4`**; canlı ArduPilot SITL, Canlı Kokpit ve 3D Gazebo kırmızı kule parkuru uçuşunda **`kalk=OK | kacinmali_git=OK | eve_don=OK`** (dönüşte kuleye çarpmadan güvenli teğet dönüş + iniş) doğrulanmıştır.
- **Canlı Web Yer Kontrol Kokpiti (`kokpit_sunucu.py`):** `http://localhost:8080` üzerinde tek soketli, iş parçacığı güvenli canlı ArduPilot telemetrisi (`GUIDED / LOITER / RTL / LAND` devralma, batarya, GPS Fix/uydu, 50 m geofence radarı, gerçek zamanlı kaçınma rotası, sesli geri bildirim ve kara kutu CSV) sunulmaktadır.
- **Eller Serbest Sesli Uçuş (`sesli_ucus.py --eller-serbest`):** Klavyeye dokunmadan cümle başı uyanma kelimesi (`komut / asistan / iha / drone / pilot`) ile hem tek nefeste (`"Komut, on metre kalk"`) hem iki aşamalı komut algılama sağlanmış; arka plan sohbetleri cümle başı süzgeciyle yalıtılmıştır.
- **Sim-to-Real Güvenlik Doğrulaması (`ayarlar.json` + `sim2real_test.py`):** **`7 / 7`** Fail-Safe testi ve canlı SITL telemetrisi (`Batarya: %71 / 12.6V`, `GPS: Fix=6, 10 uydu`). Batarya `< %25`, GPS 3D Fix (`>= 6` uydu) ve `--gercek-iha` sesli arm kilidi doğrulanmıştır.
- **Kitle Kaynaklı Ses Toplama, 3 Katmanlı Anti-Troll QA ve Otomatik Drive Senkronizasyonu (`ses_toplama.html` + `ses_denetle.py` + `drive_senkron.py` + `google_apps_script.gs`):**
  - Canlı gürültülü kafe testinde 15 kayıttan `13` temiz kayıt onaylanmış, `2` sahte kayıt otomatik elenmiştir (`%86.7` konuşmacı güveni).
  - `drive_senkron.py` ile Google Drive karantina klasöründeki paketler gizli anahtarla indirilir, 3 katmanlı süzgeçten geçirilir, temiz kayıtlar `ses_verisi/`'ne eklenir, düşük kaliteli paketler `cop_troll/`'a ayrılır ve işlenenler Drive'dan temizlenir.
- **Otonom Görev Şablonları ve Anlamsal Konum Hafızası (`otonom_gorev.py`):** 3B yasaklı kulelerin etrafından otomatik dolanan Arama-Kurtarma (SAR) zikzak alan tarama, 360° çember gözetleme yörüngesi ve kalıcı konum hafızası (`"burayı hedef a olarak kaydet"` -> `"hedef a'ya dön"`) hem Canlı Kokpit, hem sesli uçuş, hem WebAssembly demosuna entegre edilmiştir.
- **Otomatik Rüzgâr ve Sensör Arıza Enjeksiyon Stres Testi (`stres_testi.py`):** ArduPilot SITL üzerinde `8.0 m/s` (29 km/sa) şiddetli yan rüzgâr + türbülans altında 3B kule kaçınma uçuşu hedefe yalnızca **`0.21 m` sapmayla** ulaşmış; uçuş ortası ani pilot devralma (`LOITER`, `499.7 ms`), düşük batarya çökmesi (`%18 < %25`) ve ani GPS kopması (`Fix=0`) güvenlik kilitleri **`4 / 4`** doğrulanmıştır.
- **Otomatik Birim Testleri ve Sürekli Entegrasyon (`test_sistem.py` + GitHub Actions CI):** Her commit sonrası PyTorch yüklenmeden **`31 / 31`** güvenlik, sayısal sadakat, uyarlamalı SNR kapısı, 3B kaçınma, otonom görev, arıza matrisi, eller serbest uyanma, Drive senkronizasyonu ve ONNX çıkarım testi (`< 1 sn`) otomatik olarak doğrulanmaktadır.

---

## Kurulum ve Dosya Hazırlığı

Depoda eğitilmiş model ağırlıkları (`komut_modeli.pt`, `komut_modeli_int8.onnx`, `model_c.pt`, `model_c_int8.onnx`) ve metin veri kümeleri (`veri/*.tsv`) yer almaktadır.

1. **Bağımlılıkların kurulumu:**
   ```bash
   pip install -r requirements.txt
   ```
2. **`whisper.cpp` (8-bit) derlenmesi ve modelin indirilmesi:**
   ```bash
   git clone https://github.com/ggml-org/whisper.cpp.git ~/whisper.cpp
   cd ~/whisper.cpp && cmake -B build && cmake --build build -j --config Release
   curl -L -o models/ggml-small-q8_0.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q8_0.bin
   ```
3. **Çevrimdışı Türkçe TTS (isteğe bağlı):** Piper Nöral ONNX (`tr_TR-dfki-medium.onnx`, `~/piper/` dizinine) veya `espeak-ng` yedeği.

---

## Dosya Yapısı

- `demo_menu.py` — 21 maddelik çevrimdışı test, ölçüm, kokpit, otonom görev, stres testi ve senkronizasyon sunum menüsü
- `otonom_gorev.py` — 3B kule kaçınmalı SAR alan tarama, 360° çember gözetleme ve anlamsal konum hafızası modülü
- `stres_testi.py` — ArduPilot SITL 8 m/s yan rüzgâr, pilot devralma, batarya çökmesi ve GPS kopması arıza enjeksiyon stres testi
- `proje_raporu.html` — Açık/Koyu tema geçişli, tek tıkla A4 PDF yazdırılabilir kurumsal proje raporu
- `ayarlar.json` — Sim-to-Real bağlantı adresi, 3B yasaklı bölge koordinatları ve güvenlik sınırları
- `onnx_motor.py` — PyTorch/Transformers gerektirmeyen saf NumPy Slaney Mel + 8-bit ONNX motoru ve Sayısal Sadakat Koruması
- `planlayici.py` — Türkçe zincirleme komut ayırıcı, atomik ön-uçuş durum simülasyonu ve eller serbest uyanma kelimesi çözücüsü
- `engel.py` / `engel_test.py` / `gazebo_parkur_olustur.py` — 3B yasaklı bölge geometrisi, teğet engelden kaçınma planlayıcısı ve Gazebo kırmızı kule dünyası üreticisi
- `kokpit_sunucu.py` — ArduPilot MAVLink canlı web yer kontrol kokpiti (`http://localhost:8080`)
- `sesli_yanit.py` — Piper Nöral ONNX (otomatik JSON onarımlı, hoparlör yankı korumalı) ve `espeak-ng` destekli çevrimdışı Türkçe TTS modülü
- `gurultu_filtre.py` / `filtre_deneyi.py` — Saf NumPy iki aşamalı pervane gürültü bastırma filtresi ve 24 seslik kıyaslama deneyi
- `kara_kutu_ozet.py` — `ucus_kaydi.csv` günlüğünden terminal özeti, interaktif HTML ve PNG denetim grafiği üreten raporlayıcı
- `ucus.py` — ArduPilot SITL / Pixhawk bağlantısı, `MAV_TYPE_GCS` süzgeçli kalp atışı, batarya/GPS telemetrisi ve kapalı döngü hedef bekleme
- `komut.py` — Altı katmanlı güvenlik doğrulayıcısı (mesafe, irtifa, hız, 50 m geofence, 3B engel kaçınma, pilot devralma, batarya, GPS ve gerçek İHA arm kilidi)
- `sesli_ucus.py` — Hibrit (`Model C` hızlı yol/onay + tekli/zincirleme `A+B` + TTS + Kara Kutu + `--eller-serbest` + `--gercek-iha`) ana uçuş programı
- `ses_toplama.html` / `google_apps_script.gs` / `ses_denetle.py` / `drive_senkron.py` — Kitle kaynaklı 16 kHz ses toplama arayüzü, sunucusuz karantina API'si, 3 katmanlı Anti-Troll denetçisi ve tam otomatik Drive senkronizasyonu
- `test_sistem.py` / `.github/workflows/ci.yml` — 31 testlik otomatik birim, güvenlik, kaçınma, otonom görev, SNR kapısı ve senkronizasyon paketi ile GitHub Actions CI iş akışı
- `sim2real_test.py` / `gorev_testi.py` / `gorev_zincir_test.py` / `gorev_20_test.py` — Otomatik uçuş ve güvenlik doğrulama scriptleri
- `veri_uret.py` / `model_komut.py` / `model_c_canli.py` / `onnx_cevir.py` / `kisitli_olcum.py` / `baseline_karsilastirma.py` / `esik_test.py` / `gurultu_testi.py` / `ses_test.py` / `ses_topla.py` — Veri üretimi, eğitim, nicemleme ve deney modülleri
- `index.html` / `app.py` — Sunucusuz WebAssembly ONNX canlı web demosu

---

## Hızlı Çalıştırma

1. **Tek Noktadan Sunum ve Test Menüsü (20 Seçenek):**
   ```bash
   cd ~/turkce-sesli-iha
   python demo_menu.py
   ```
2. **Simülasyon Ortamı Seçenekleri:**
   - **2D Simülatör (Mission Planner, MAVProxy ve Canlı Kokpit için):** `cd ~/ardupilot/ArduCopter && sim_vehicle.py --console --map`
   - **3D Gazebo (Engelli Kule Parkuru):** 1. sekmede `python ~/turkce-sesli-iha/gazebo_parkur_olustur.py && gz sim -r iha_engelli_pist.sdf`, 2. sekmede `cd ~/ardupilot/ArduCopter && sim_vehicle.py -v ArduCopter -f gazebo-iris --model JSON --map --console`
   - **Canlı Web Yer Kontrol Kokpiti:** `python kokpit_sunucu.py` -> tarayıcıda `http://localhost:8080`
   - **Mission Planner:** Windows üzerinde `UDP` -> `CONNECT` -> Port `14550`
3. **Eller Serbest Sesli Uçuş ve Gerçek Donanım Profili:**
   ```bash
   python sesli_ucus.py --eller-serbest
   python sesli_ucus.py --gercek-iha --baglanti /dev/ttyACM0
   ```
4. **Otomatik Gönüllü Ses Senkronizasyonu ve Simülatörsüz Birim Testleri:**
   ```bash
   python drive_senkron.py
   python -m unittest test_sistem.py -v
   ```

---

## Lisans

Bu proje **MIT Lisansı** altında açık kaynaklı olarak sunulmaktadır. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakılabilir.
