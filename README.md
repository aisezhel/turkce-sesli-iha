<div align="center">

# Küçük Transformer Modelleriyle Türkçe Sesli Komutla İHA Kontrolü

Çevrimdışı çalışan, düşük bellekli (ONNX 8-bit) ve çok katmanlı güvenlik doğrulamalı Türkçe sesli insansız hava aracı kontrol sistemi

[![Canlı Demo](https://img.shields.io/badge/Canl%C4%B1%20Demo-Hugging%20Face%20Spaces-FFD21E?style=flat&logo=huggingface&logoColor=000)](https://huggingface.co/spaces/tekkenkazuya/turkce-sesli-iha)
[![CI Testleri](https://img.shields.io/github/actions/workflow/status/aisezhel/turkce-sesli-iha/ci.yml?branch=main&style=flat&logo=githubactions&logoColor=white&label=CI%20Testleri)](https://github.com/aisezhel/turkce-sesli-iha/actions/workflows/ci.yml)
[![Saf ONNX](https://img.shields.io/badge/ONNX%20INT8-184.9%20MB%20RAM-2563EB?style=flat&logo=onnx&logoColor=white)](#3-kısıtlı-donanım-1-cpu-saf-onnx-canlı-motor-ve-görev-başarımı)
[![Görev Testi](https://img.shields.io/badge/G%C3%B6rev%20Testi-20%2F20%20(%25100)-16A34A?style=flat)](#3-kısıtlı-donanım-1-cpu-saf-onnx-canlı-motor-ve-görev-başarımı)
[![Lisans: MIT](https://img.shields.io/badge/Lisans-MIT-475569?style=flat)](LICENSE)

</div>

---

## Genel Bakış

Bu proje, internet bağlantısına ihtiyaç duymadan (çevrimdışı) çalışan Türkçe sesli komutları yapılandırılmış uçuş komutlarına dönüştüren, altı katmanlı güvenlik doğrulayıcısından geçiren ve standart MAVLink protokolü üzerinden **ArduPilot SITL**, **Mission Planner** ve **3D Gazebo Jetty** ortamındaki dört pervaneli bir İHA'yı yöneten hibrit bir yapay zekâ kontrol sistemidir. Mimari, bağlantı adresi ve güvenlik profili üzerinden gerçek Pixhawk/ArduPilot donanımına geçişe (Sim-to-Real) uyumlu olacak şekilde tasarlanmıştır.

- **Tarayıcıda Kurulumsuz Demo:** [Hugging Face Spaces Canlı Uygulaması](https://huggingface.co/spaces/tekkenkazuya/turkce-sesli-iha) (WebAssembly üzerinde doğrudan çalışan `1.69 MB` ONNX INT8 model, zincirleme komut ön-uçuş simülasyonu, 50 m coğrafi sınır radarı, pilot devralma kilidi ve kara kutu CSV dışa aktarımı).
- **Kitle Kaynaklı Ses Toplama Platformu:** [Gönüllü Türkçe İHA Ses Katkı Sayfası](https://aisezhel.github.io/turkce-sesli-iha/ses_toplama.html) (mobil uyumlu 16 kHz WAV kayıt arayüzü, KVKK anonim onayı, karantina aktarımı ve 3 katmanlı otomatik veri kalitesi denetimi).

---

## Sistem Mimarisi

```mermaid
flowchart TB
    subgraph K1["1. Ses Girişi ve Akustik Ön-İşleme"]
        A["Mikrofon (16 kHz · 0.5 sn Ön-Tamponlu Akıllı VAD · ses_test.py)"]
        A1["Saf NumPy 80-Bant Slaney Mel-Spektrogram (onnx_motor.py)"]
        A2["Uyarlamalı Pervane Gürültü Filtresi (Opsiyonel · -19 dB · 21.7 ms · gurultu_filtre.py)"]
        A --> A1
        A --> A2
    end

    subgraph K2["2. Çift Yollu Saf ONNX 8-bit Yapay Zekâ Motoru (184.9 MB RAM · PyTorch Yok)"]
        B["Model C Hızlı Yol (9.67 MB ONNX INT8 · in / bekle / eve_don · ~200 ms)"]
        C["Model A Konuşma Tanıma (whisper.cpp 8-bit / İnce Ayarlı whisper-tiny)"]
        D["Türkçe Sayı Normalizer ve Zincirleme Planlayıcı (planlayici.py)"]
        D2["Model B1 v2.4 (1.69 MB ONNX INT8 · BERTurk Damıtmalı · 13.5 ms · Güven >= %85)"]
        A1 --> B
        A2 --> C
        C --> D
        D --> D2
    end

    subgraph K3["3. Ön-Uçuş Simülasyonu, Kokpit Onayı ve 6 Katmanlı Sim-to-Real Güvenlik"]
        P["Atomik Ön-Uçuş Durum Simülasyonu (İrtifa · Mod · 50 m Geofence · planlayici.py)"]
        T["Çevrimdışı Türkçe TTS Kokpit Anonsu (Piper Nöral ONNX / espeak-ng · sesli_yanit.py)"]
        E["Sesli Onay Doğrulaması (Model C ONNX · onay >= %70 · Fail-Safe)"]
        F["6 Katmanlı Güvenlik Doğrulayıcısı (Batarya >= %25 · GPS 3D Fix 6+ Uydu · Pilot Kilidi · Arm Kilidi · komut.py)"]
        B -->|"Acil Komut >= %88"| P
        D2 -->|"Tekli veya Zincirleme Plan"| P
        P --> T
        T --> E
        E -->|"Onaylandı"| F
    end

    subgraph K4["4. Uçuş Kontrolü, Simülasyon, Donanım ve Denetim"]
        G["pymavlink ve Kapalı Döngü Hedef Bekleme (MAV_TYPE_GCS Süzgeçli · ucus.py)"]
        H["ArduPilot SITL / Gerçek Pixhawk İHA (Guided Kipi · ayarlar.json)"]
        I["Mission Planner (UDP 14550 · 2D Harita + HUD + Pilot Devralma)"]
        J["3D Gazebo Jetty (JSON · RTX 3050 GPU)"]
        K["Kara Kutu ve Grafik Rapor (ucus_kaydi.csv -> HTML ve PNG · kara_kutu_ozet.py)"]
        F --> G
        G --> H
        H -->|"Telemetri (İrtifa · Konum · Mod · Batarya · GPS)"| F
        H -->|"Telemetri"| P
        H --> I
        H --> J
        F -.->|"Denetim Kaydı"| K
    end
```

---

## Simülasyon, Web Demosu ve Kara Kutu Görüntüleri

| Mission Planner Yer Kontrol İstasyonu ve Sunum Menüsü | MAVProxy Telemetri Konsolu ve Uydu Haritası |
| :---: | :---: |
| ![Mission Planner Canlı Uçuş](gorseller/mission_planner_demo.jpg) | ![MAVProxy Konsol ve Harita](gorseller/mavproxy_console_map.jpg) |

| Tarayıcıda ONNX WebAssembly Demosu (60 m Ön-Uçuş Geofence Engeli) | 3D Gazebo Jetty (RTX 3050 GPU Hızlandırmalı) |
| :---: | :---: |
| ![WebAssembly Demo ve Ön-Uçuş Geofence](gorseller/web_demo_geofence.png) | ![3D Gazebo Uçuş Ortamı](gorseller/gazebo_3d_demo.png) |

![Kara Kutu Uçuş Denetim Özeti](gorseller/kara_kutu_rapor.png)

---

## Desteklenen Komut Seti

| Kategori | Örnek İfade | Model Çıktısı | ArduPilot / Sistem Karşılığı |
|---|---|---|---|
| **Kalkış** | "on metre kalk" / "kalk" | `kalk 10` / `kalk` (eksikse sesle sorar) | `MAV_CMD_NAV_TAKEOFF` |
| **İniş** (Hızlı Yol) | "yere in" | `in` | `MAV_CMD_NAV_LAND` |
| **Eve dönüş** (Hızlı Yol) | "eve dön" | `eve_don` | `RTL` |
| **Bekleme** (Hızlı Yol) | "olduğun yerde bekle" | `bekle` | Sıfır öteleme (hover) |
| **Öteleme** | "beş metre ileri git" | `git ileri 5` | `SET_POSITION_TARGET_LOCAL_NED` |
| **İrtifa** | "beş metre yüksel" | `yuksel 5` | `SET_POSITION_TARGET_LOCAL_NED` |
| **Dönüş** | "doksan derece sağa dön" | `don sag 90` | `MAV_CMD_CONDITION_YAW` |
| **Hız** | "yavaşla" / "hızı 4 yap" | `hiz 2` / `hiz 4` | `MAV_CMD_DO_CHANGE_SPEED` |
| **Zincirleme Görev** | "kalk on metre ve beş metre ileri git sonra eve dön" | Sıralı uçuş planı + ön-uçuş simülasyonu | Atomik doğrulama sonrası sıralı yürütme |
| **Onay / İptal** | "onayla" / "evet" / "iptal" | Model C (`onay` / `iptal`) | Sistem içi doğrulama (~200 ms) |
| **Reddet** | "bana kahve getir" / "motoru kapat" | `reddet` | Güvenlik katmanınca engellenir |

---

## Deney ve Performans Sonuçları

### 1. Klasik ML Baseline ile Küçük ve Ön-Eğitimli Transformer Karşılaştırması

| Model | Şablon Testi (`test.tsv`, 840) | Doğal Konuşma (`elle_test_son.tsv`, 38) | Çıkarım Hızı (CPU) | Mimari Özellik |
|---|---|---|---|---|
| **TF-IDF (`char 2-5`) + Logistic Reg.** | `%99.8` (F1: `%99.8`) | `%94.7` (F1: `%95.9`) | `< 0.01 ms` | Sınıf tahmini; harici sayı ayrıştırıcı gerekir |
| **TF-IDF (`char 2-5`) + Linear SVM** | `%99.8` (F1: `%99.8`) | `%94.7` (F1: `%95.9`) | `< 0.01 ms` | Sınıf tahmini; harici sayı ayrıştırıcı gerekir |
| **Model B1 v2.0** (Sıfırdan 1.4M Transformer, ONNX INT8) | `%97.4` tam | `%71.1` (27/38) | `13.2 ms` | `1.69 MB`; eylem, yön ve sayıyı tek geçişte üretir |
| **Model B1 v2.4** (`BERTurk` Bilgi Damıtmalı + Sayı Normalizer) | **`%96.7`** tam | **`%76.3` (29/38)** | **`13.5 ms`** | Aynı `1.69 MB` boyutta v1.0 (`%55.3`) üzerine +21.0 puan artış |
| **Model B2** (Ön-eğitimli `BERTurk` 110M + Sayı Çözücü) | **`%97.5`** (819/840) | **`%94.7` (36/38)** | GPU (Colab T4) | Öğretmen model ve yer istasyonu referansı |

> **Mimari Değerlendirme (TF-IDF + SVM ve Küçük Transformer):** Karakter n-gram tabanlı `TF-IDF + Linear SVM`, sabit sınıf etiketlemede düşük gecikme ve yüksek doğruluk sağlayan güçlü bir klasik referans sunmaktadır; ancak yalnızca sınıf etiketi üretebilmekte ve sayısal parametreler için harici kural tabanlı bir ayrıştırıcıya bağımlı kalmaktadır. Sıfırdan eğitilmiş harf bazlı Seq2Seq Transformer (**Model B1**, `1.69 MB` ONNX INT8) ise eylem, yön ve sayısal parametreyi tek geçişte üretebilmekte, konuşma tanıma kaynaklı harf bozulmalarını (`"Üzümetri yüksel" -> "yuksel 100"`) telafi edebilmekte ve çoklu görev parametrelerine doğrudan genişletilebilmektedir.

### 2. Ses Modelleri, Pervane Gürültüsü Dayanıklılığı ve Akustik Filtre Deneyi (24 Gerçek Kayıt)

| Model / Hat | Sessiz (Temiz) | Orta Gürültü (15 dB) | Ağır Pervane Gürültüsü (5 dB) |
|---|---|---|---|
| **İki Aşamalı (`A + B` v2.0:** `whisper.cpp` + Model B1) | `%75.0` (18/24) | `%75.0` (18/24) | `%58.3` (14/24) |
| **Model C v1** (Tek model, temiz eğitim) | `%75.0` (18/24) | `%62.5` (15/24) | `%37.5` (9/24) |
| **Model C v2** (Tek model, gürültülü ve hız çoğaltmalı eğitim) | **`%83.3` (20/24)** | `%83.3` (20/24) | **`%75.0` (18/24)** |
| **İki Aşamalı (`A + B` v2.4 damıtmalı, Filtresiz)** | **`%83.3` (20/24)** | `%83.3` (20/24) | **`%75.0` (18/24)** |
| **İki Aşamalı (`A + B` v2.4 + Saf NumPy Pervane Filtresi, `21.7 ms`)** | `%75.0` (18/24) (-8.3) | **`%87.5` (21/24)** (+4.2 puan) | **`%75.0` (18/24)** (+0.0) |

> **Akustik Filtre Bulgusu (`gurultu_filtre.py`, `-19.0 dB` motor bandı bastırma, `123.5 MB` RAM):** Saf NumPy ile geliştirilen iki aşamalı spektral gürültü filtresi, orta seviye pervane gürültüsünde (`15 dB`) doğruluk oranını `%83.3` seviyesinden `%87.5` seviyesine taşıyarak `%85` gürültülü başarı ölçütünü aşmıştır. Sessiz ortamda ise temiz konuşma harmoniklerini hafifçe zayıflattığı (-8.3 puan) gözlemlenmiş; bu nedenle filtrenin sürekli açık tutulması yerine yalnızca gürültülü ortamlarda uyarlamalı olarak etkinleştirilmesi gerektiği sonucuna varılmıştır.

### 3. Kısıtlı Donanım (`1 CPU`), Saf ONNX Canlı Motor ve Görev Başarımı

- **Saf ONNX + NumPy Canlı Motor (`onnx_motor.py`, `PyTorch: False`, `Transformers: False`):**
  - OpenAI Whisper uyumlu 80 bantlı Slaney Mel-spektrogramı saf NumPy ile yazılarak canlı çıkarımda PyTorch ve Transformers bağımlılıkları tamamen kaldırılmıştır.
  - **Canlı Sistem Tepe RAM (`Model B1` + `Model C` birlikte):** **`184.9 MB`** (ilk PyTorch sürümü `940.5 MB` üzerinden 5.1 kat azalma; hedef: `<= 400 MB`).
  - **Tek Çekirdek (`taskset -c 0`, 1 CPU, ONNX 8-bit):** Model B1 `1.69 MB` / `13.5 ms` / `68.3 MB` RAM; Model C v2 `9.67 MB` / `348.4 ms` (hedef: `<= 2 sn`).
- **Model A (`whisper-tiny` ince ayar):** 63 eğitim kaydıyla Kelime Hata Oranı (WER) `%91.7` değerinden `%41.7` değerine (50.0 puan düşüş) indirilmiştir.
- **Güven Eşiği (`0.95`):** `test.tsv` üzerindeki yanlış kabul oranı `%2.3` seviyesinden **`%0.0` (0/87)** seviyesine düşürülmüştür.
- **Resmi 20 Tekrarlı Görev Başarımı (`gorev_20_test.py`):**
  - **Tamamlanan Görev:** **`20 / 20`** (hedef: `>= 18/20`).
  - **Toplam Komut (güvenlik tuzakları dahil):** **`200 / 200` (`%100.0`)**.
  - **Tepe RAM:** **`105.0 MB`** (`PyTorch: False`). Kapalı döngü akıllı hedef bekleme ve `MAV_TYPE_GCS` yer istasyonu kalp atışı süzgeci doğrulanmıştır.
- **Zincirleme Çoklu Komut ve Ön-Uçuş Simülasyonu (`planlayici.py` + `gorev_zincir_test.py`):** **`5 / 5`** (`105.2 MB` RAM). 60 m coğrafi sınır aşımı (4. adım), 100 m irtifa tuzağı (2. adım) ve kapsam dışı komutlar kalkış öncesinde engellenmiştir.
- **Sim-to-Real Güvenlik Doğrulaması (`ayarlar.json` + `sim2real_test.py`):** **`7 / 7`** Fail-Safe testi ve canlı SITL telemetrisi (`Batarya: %71 / 12.6V`, `GPS: Fix=6, 10 uydu`). Batarya `< %25` uyarısı, GPS 3D Fix (`>= 6` uydu) denetimi ve `--gercek-iha` profilinde sesli motor `arm` kilidi uygulanmıştır.
- **Kara Kutu Günlüğü ve Grafik Raporlama (`ucus_kaydi.csv` -> `kara_kutu_ozet.py`):** Her komutun zaman damgası, mimari yolu, güven puanı (`ort. %98.9`), gecikmesi (`ort. 48.2 ms` / `medyan 27.6 ms`), onay ve güvenlik kararı kaydedilerek HTML ve PNG raporları üretilmektedir.
- **Otomatik Birim Testleri ve Sürekli Entegrasyon (`test_sistem.py` + GitHub Actions CI):** Her commit sonrası PyTorch yüklenmeden **`21 / 21`** güvenlik, çıkarım ve veri kalitesi testi (`< 1 sn`) otomatik olarak doğrulanmaktadır.
- **Kitle Kaynaklı Ses Toplama ve 3 Katmanlı Anti-Troll Kalite Güvencesi (`ses_toplama.html` + `ses_denetle.py`):** Dışarıdan gönüllü konuşmacı kayıtları doğrudan eğitim kümesine eklenmeden karantinaya alınır; akustik fizik denetimi (süre, RMS, kırpılma), `whisper.cpp` içerik benzerlik kontrolü ve konuşmacı güven puanı (`> %30` red halinde toplu karantina) aşamalarından geçtikten sonra mevcut veri kümesine birleştirilir.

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
3. **Çevrimdışı Türkçe TTS (isteğe bağlı):** `espeak-ng` (yedek) veya Piper Nöral ONNX (`tr_TR-dfki-medium.onnx`, `~/piper/` dizinine).

---

## Dosya Yapısı

- `demo_menu.py` — Tüm çevrimdışı test, ölçüm ve uçuş gösterimlerini tek noktadan çalıştıran etkileşimli sunum menüsü
- `ayarlar.json` — Sim-to-Real bağlantı adresi, baud hızı ve güvenlik sınırları yapılandırması
- `onnx_motor.py` — PyTorch ve Transformers gerektirmeyen saf NumPy Slaney Mel + 8-bit ONNX canlı çıkarım motoru
- `planlayici.py` — Türkçe zincirleme komut ayırıcı ve atomik ön-uçuş durum simülasyonu
- `sesli_yanit.py` — Piper Nöral ONNX ve `espeak-ng` destekli çevrimdışı Türkçe kokpit sesli geri bildirim modülü
- `gurultu_filtre.py` / `filtre_deneyi.py` — Saf NumPy iki aşamalı pervane gürültü bastırma filtresi ve 24 seslik kıyaslama deneyi
- `kara_kutu_ozet.py` — `ucus_kaydi.csv` günlüğünden terminal özeti, interaktif HTML ve PNG denetim grafiği üreten raporlayıcı
- `ucus.py` — ArduPilot SITL / Pixhawk bağlantısı, `MAV_TYPE_GCS` süzgeçli kalp atışı, batarya/GPS telemetrisi ve kapalı döngü hedef bekleme
- `komut.py` — Altı katmanlı güvenlik doğrulayıcısı (mesafe, irtifa, hız, 50 m geofence, pilot devralma, batarya, GPS ve gerçek İHA arm kilidi)
- `sesli_ucus.py` — Hibrit (`Model C` hızlı yol/onay + tekli/zincirleme `A+B` + TTS + Kara Kutu + `--gercek-iha`) ana uçuş programı
- `test_sistem.py` / `.github/workflows/ci.yml` — 21 testlik otomatik birim, güvenlik ve veri kalitesi paketi ile GitHub Actions CI iş akışı
- `ses_toplama.html` / `ses_denetle.py` — Mobil uyumlu kitle kaynaklı 16 kHz ses toplama arayüzü ve 3 katmanlı otomatik Anti-Troll kalite güvence hattı
- `sim2real_test.py` / `gorev_testi.py` / `gorev_zincir_test.py` / `gorev_20_test.py` — Otomatik uçuş ve güvenlik doğrulama scriptleri
- `veri_uret.py` / `model_komut.py` / `model_c_canli.py` / `onnx_cevir.py` / `kisitli_olcum.py` / `baseline_karsilastirma.py` / `esik_test.py` / `gurultu_testi.py` / `ses_test.py` / `ses_topla.py` — Veri üretimi, eğitim, nicemleme ve deney modülleri
- `index.html` / `app.py` — Sunucusuz WebAssembly ONNX canlı web demosu

---

## Hızlı Çalıştırma

1. **Tek Noktadan Sunum ve Test Menüsü:**
   ```bash
   cd ~/turkce-sesli-iha
   python demo_menu.py
   ```
2. **Simülasyon Ortamı Seçenekleri:**
   - **2D Simülatör (Mission Planner ve MAVProxy için):** `cd ~/ardupilot/ArduCopter && sim_vehicle.py --console --map`
   - **3D Gazebo ile Birlikte:** 1. sekmede `gz sim -r iris_runway.sdf`, 2. sekmede `cd ~/ardupilot/ArduCopter && sim_vehicle.py -v ArduCopter -f gazebo-iris --model JSON --map --console`
   - **Mission Planner:** Windows üzerinde `UDP` -> `CONNECT` -> Port `14550`
3. **Gerçek Donanım Profili (Pixhawk / Seri Port, Sesli Arm Kilitli):**
   ```bash
   python sesli_ucus.py --gercek-iha --baglanti /dev/ttyACM0
   ```
4. **Simülatörsüz Birim ve Güvenlik Testleri:**
   ```bash
   python -m unittest test_sistem.py -v
   ```

---

## Lisans

Bu proje **MIT Lisansı** altında açık kaynaklı olarak sunulmaktadır. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakılabilir.
