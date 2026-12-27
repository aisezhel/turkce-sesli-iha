# Küçük Transformer Modelleriyle Türkçe Sesli Komutla İHA Kontrolü

[![Canlı Web Demo](https://img.shields.io/badge/%F0%9F%A4%97%20Taray%C4%B1c%C4%B1da%20Canl%C4%B1%20Dene-Hugging%20Face%20Spaces-blue?style=for-the-badge)](https://huggingface.co/spaces/tekkenkazuya/turkce-sesli-iha)
[![License: MIT](https://img.shields.io/badge/Lisans-MIT-green?style=for-the-badge)](LICENSE)
[![ONNX 8-bit](https://img.shields.io/badge/Saf%20ONNX%20INT8-184.9%20MB%20RAM-orange?style=for-the-badge)](#3-k%C4%B1s%C4%B1tl%C4%B1-donan%C4%B1m-1-cpu-ve-g%C3%BCvenlik-%C3%B6l%C3%A7%C3%BCmleri)
[![Görev Testi](https://img.shields.io/badge/G%C3%B6rev%20Testi-20%2F20%20(200%2F200)-brightgreen?style=for-the-badge)](#3-k%C4%B1s%C4%B1tl%C4%B1-donan%C4%B1m-1-cpu-ve-g%C3%BCvenlik-%C3%B6l%C3%A7%C3%BCmleri)

> 🚀 **Kurulumsuz Canlı Demo:** [Tarayıcıda Canlı İHA & ONNX 8-bit Demosunu Aç](https://huggingface.co/spaces/tekkenkazuya/turkce-sesli-iha) *(Sunucusuz WebAssembly üzerinde doğrudan çalışan `1.69 MB` Model B1 + **Zincirleme Çoklu Komut & Ön-Uçuş Hayalet Rota Simülasyonu** + 50 m Geofence Radarı + Pilot Devralma Kilidi + Kara Kutu CSV İndirme + Mikrofon!)*

Çevrimdışı (internet gerektirmeyen) çalışan, Türkçe sesli komutları yapılandırılmış uçuş komutlarına çevirip çok katmanlı güvenlik doğrulayıcısından geçirerek **ArduPilot SITL**, **Mission Planner** ve **3D Gazebo Jetty** üzerindeki dört pervaneli bir İHA'yı yöneten hibrit yapay zekâ sistemi.

---

## Sistem Mimarisi (v2.8 Saf ONNX + Zincirleme Planlayıcı + Kara Kutu)

```mermaid
flowchart LR
    A["Mikrofon<br/>(16 kHz · Akıllı VAD)"] --> B{"Model C Fast-Path<br/>(ONNX INT8 · Saf NumPy Mel)"}
    B -->|"in / bekle / eve_don<br/>(Güven >= %88)"| E["Sesli Onay<br/>(Model C ONNX · ~200 ms)"]
    B -->|"Tekli veya Zincirleme Komut"| C["Model A (Kulak)<br/>whisper.cpp 8-bit"]
    C --> D["Zincirleme Planlayıcı + Model B1 v2.4<br/>(1.69 MB ONNX INT8 · Ön-Uçuş Simülasyonu)"]
    D --> E
    E -->|"onay >= %70"| F["Güvenlik Doğrulayıcı<br/>(50 m Geofence · Pilot Kilidi · Sınırlar)"]
    F --> G["pymavlink + Akıllı Hedef Bekleme<br/>(MAV_TYPE_GCS Süzgeçli)"]
    F -.->|"Denetim Kaydı"| K["Kara Kutu + Grafik Rapor<br/>(ucus_kaydi.csv -> HTML & PNG)"]
    G --> H["ArduPilot SITL<br/>(Guided Kipi)"]
    H -->|"Telemetri (İrtifa, Konum, Mod)"| F
    H -->|"UDP 14550"| I["Mission Planner (2D + HUD)"]
    H -->|"JSON"| J["Gazebo Jetty (3D Pist)"]
```

---

## Canlı Simülasyon ve Kara Kutu Denetim Görüntüleri

| Mission Planner Yer Kontrol İstasyonu (`10/10` Görev Testi) | 3D Gazebo Jetty (RTX 3050) + Pilot Devralma Testi |
| :---: | :---: |
| ![Mission Planner Canlı Uçuş](gorseller/mission_planner_demo.jpg) | ![3D Gazebo Uçuş ve Güvenlik Testi](gorseller/gazebo_3d_demo.jpg) |

![Kara Kutu Uçuş Denetim Özeti](gorseller/kara_kutu_rapor.png)

---

## Desteklenen Komut Seti

| Kategori | Örnek Söyleyiş | Model Çıktısı | ArduPilot Karşılığı |
|---|---|---|---|
| **Kalkış** | "on metre kalk" / "kalk" | `kalk 10` / `kalk` *(sesli sorar)* | `MAV_CMD_NAV_TAKEOFF` |
| **İniş** *(Fast-Path)* | "yere in" | `in` | `MAV_CMD_NAV_LAND` |
| **Eve dönüş** *(Fast-Path)* | "eve dön" | `eve_don` | `RTL` |
| **Bekleme** *(Fast-Path)* | "olduğun yerde bekle" | `bekle` | Sıfır öteleme (hover) |
| **Öteleme** | "beş metre ileri git" | `git ileri 5` | `SET_POSITION_TARGET_LOCAL_NED` |
| **İrtifa** | "beş metre yüksel" | `yuksel 5` | `SET_POSITION_TARGET_LOCAL_NED` |
| **Dönüş** | "doksan derece sağa dön" | `don sag 90` | `MAV_CMD_CONDITION_YAW` |
| **Hız** | "yavaşla" / "hızı 4 yap" | `hiz 2` / `hiz 4` | `MAV_CMD_DO_CHANGE_SPEED` |
| **Onay / İptal** | "onayla" / "evet" / "iptal" | Model C (`onay` / `iptal`) | Sistem içi *(~200 ms)* |
| **Reddet** | "bana kahve getir" / "motoru kapat" | `reddet` | Engellenir |

---

## Deney ve Performans Sonuçları

### 1. Klasik ML Baseline vs Küçük & Ön-Eğitimli Transformer Modelleri
| Model | Şablon Testi (`test.tsv`, 840) | Doğal Konuşma (`elle_test_son.tsv`, 38) | Hız (CPU) | Özellik |
|---|---|---|---|---|
| **TF-IDF (`char 2–5`) + Logistic Reg.** | `%99.8` *(F1: `%99.8`)* | `%94.7` *(F1: `%95.9`)* | `< 0.01 ms` | Sınıf tahmini + ek sayı çözücü |
| **TF-IDF (`char 2–5`) + Linear SVM** | `%99.8` *(F1: `%99.8`)* | `%94.7` *(F1: `%95.9`)* | `< 0.01 ms` | Sınıf tahmini + ek sayı çözücü |
| **Model B1** (Sıfırdan 1.4M Transformer, ONNX INT8) | `%98.7` sınıf / **`%97.4`** tam | `%71.1` *(F1: `%56.4`)* | **`13.2 ms`** | **`1.69 MB`**, sayıyı kendisi üretir |
| **Model B1 v2.4** (`BERTurk` Bilgi Damıtmalı 1.4M + Sayı Normalizer) | **`%96.7`** tam | **`%76.3` (29/38)** | **`13.2 ms`** | Aynı **`1.69 MB`** boyutta v1.0 (`%55.3`)'dan **+21 puan!** |
| **Model B2** (Ön-eğitimli `BERTurk` 110M + Sayı Çözücü) | **`%97.5`** (819/840) | **`%94.7` (36/38)** | Colab T4 | Öğretmen model & yer istasyonu modu |

> **Teknik Şeffaflık — Neden `TF-IDF + SVM` varken Transformer (`Model B1`) Kullanıyoruz?**
> Karakter n-gram `TF-IDF + Linear SVM` sabit komut sınıflandırmasında `< 0.01 ms` hız ve `%94.7` doğal konuşma doğruluğu ile çok güçlü bir klasik baseline oluşturur; ancak yalnızca **sınıf etiketi** üretebilir ve sayısal parametreler için harici kural tabanlı bir ayrıştırıcıya bağımlıdır. Sıfırdan eğitilmiş uçtan uca Seq2Seq Transformer (**Model B1**, `1.69 MB` ONNX INT8) ise hem eylemi hem yönü hem de sayısal parametreyi tek geçişte üretebilir, Whisper kaynaklı harf bozulmalarını (`"Üzümetri yüksel" → "yuksel 100"`) telafi edebilir ve ileride çoklu/karmaşık görev parametrelerine doğrudan genişletilebilir.

### 2. Ses Modelleri ve Pervane Gürültüsü Dayanıklılığı (24 Gerçek Test Sesi)
| Model / Sistem | Sessiz (Temiz) | Orta Gürültü (15 dB) | Ağır Pervane Gürültüsü (5 dB) |
|---|---|---|---|
| **İki Aşamalı (`A + B`:** `whisper.cpp` + Model B1) | `%75.0` (18/24) | `%75.0` (18/24) | `%58.3` (14/24) |
| **Model C v1** (Tek model, temiz eğitim) | `%75.0` (18/24) | `%62.5` (15/24) | `%37.5` (9/24) |
| **Model C v2** (Tek model, gürültülü + hız çoğaltmalı eğitim) | **`%83.3` (20/24)** | **`%83.3` (20/24)** | **`%75.0` (18/24)** |

### 3. Kısıtlı Donanım (`1 CPU`), Saf ONNX Canlı Motor ve Görev Başarımı
- **Saf ONNX + NumPy Canlı Motor (`onnx_motor.py`, `PyTorch: False`, `Transformers: False`):**
  - OpenAI Whisper uyumlu 80-band Slaney Mel-spektrogramı saf NumPy ile yazılarak canlı uçuşta hem `PyTorch` hem `Transformers` bağımlılığı tamamen kaldırıldı.
  - **Canlı Sistem Tepe RAM (`Model B1` + `Model C` birlikte):** **`184.9 MB`** *(İlk PyTorch sürümü `940.5 MB` → **5.1× küçülme**, hedef `≤ 400 MB` ✅)*
  - **Tek Çekirdek (`taskset -c 0`, 1 CPU, ONNX 8-bit):** Model B1 **`1.69 MB` / `13.5 ms` / `68.3 MB` RAM**, Model C v2 **`9.67 MB` / `348.4 ms`** *(hedef `≤ 2 sn` ✅)*
- **Model A (`whisper-tiny` ince ayar):** 63 eğitim kaydıyla Kelime Hata Oranı (WER) `%91.7 → %41.7` (**50 puan düşüş**).
- **Güven Eşiği (`0.95`):** `test.tsv` yanlış kabul oranı `%2.3 →` **`%0.0` (0/87)**.
- **Resmi 20 Tekrarlı Görev Başarımı (`gorev_20_test.py` — ArduPilot SITL + Saf ONNX):**
  - **Tamamlanan Görev:** **`20 / 20`** *(Hedef: ≥ 18/20 ✅)*
  - **Toplam Komut (güvenlik tuzakları dahil):** **`200 / 200` (`%100.0`)**
  - **Tepe RAM:** **`105.0 MB`** (`PyTorch: False`) · **Akıllı Hedef Bekleme** (`konum` / `irtifa` / `yaw` telemetrisi) + `MAV_TYPE_GCS` kalp atışı süzgeci doğrulandı.
- **Zincirleme Çoklu Komut & Ön-Uçuş Durum Simülasyonu (`planlayici.py` + `gorev_zincir_test.py`):**
  - *"kalk on metre ve hızı 6 yap sonra beş metre ileri git ve doksan derece sağa dön sonra eve dön"* gibi çoklu Türkçe komutları böler, **drone kalkmadan önce** tüm adımların irtifa, mod (`GUIDED`) ve 50 m Geofence sınırlarını simüle eder.
  - **Canlı ArduPilot Testi:** **`5 / 5`** (`105.2 MB` RAM, `PyTorch: False`) — 60 m Geofence aşımı (4. adım), 100 m irtifa tuzağı (2. adım) ve kapsam dışı komut tuzağı **kalkışa geçilmeden önce** yakalandı!
- **Kara Kutu Uçuş Günlüğü ve Grafik Raporlayıcı (`ucus_kaydi.csv` → `kara_kutu_ozet.py`):** Her komutun zaman damgası, yol, duyulan metin, güven skoru (`ort. %98.9`), gecikme (`ort. 48.2 ms` / `medyan 27.6 ms`), onay ve güvenlik kararı kaydedilir; tek komutla interaktif **HTML (`kara_kutu_rapor.html`)** ve yüksek çözünürlüklü **PNG (`kara_kutu_rapor.png`)** denetim grafiği üretilir.

---

## Veri ve Model Dosyalarını Hazırlama

Depoda eğitilmiş ağırlıklar (`komut_modeli.pt`, `komut_modeli_int8.onnx`, `model_c.pt`, `model_c_int8.onnx`) ve metin veri kümeleri (`veri/*.tsv`) doğrudan hazırdır. Sıfırdan üretmek isterseniz:

1. **Bağımlılıkları kurun:**
   ```bash
   pip install -r requirements.txt
   ```
2. **`whisper.cpp` (8-bit) derleyin ve modeli indirin:**
   ```bash
   git clone https://github.com/ggml-org/whisper.cpp.git ~/whisper.cpp
   cd ~/whisper.cpp && cmake -B build && cmake --build build -j --config Release
   curl -L -o models/ggml-small-q8_0.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q8_0.bin
   ```
3. **Metin verisini yeniden üretmek / ONNX dönüşümü / deneyler:**
   ```bash
   python veri_uret.py                  # 8.400 cümlelik train/val/test seti üretir
   python onnx_cevir.py                 # PyTorch (.pt) -> 8-bit ONNX (.onnx) çevirir
   taskset -c 0 python kisitli_olcum.py # Tek çekirdek (1 CPU) hız ve RAM ölçümü
   python baseline_karsilastirma.py     # TF-IDF + SVM / LogReg / Model B1 + F1 & Confusion Matrix
   python esik_test.py                  # Güven eşiği ve yanlış kabul analizi
   ```

---

## Dosya Yapısı
- `onnx_motor.py` — **Saf ONNX + NumPy canlı çıkarım motoru** (`PyTorch` ve `Transformers` olmadan `Model B1` + `Model C` + Slaney Mel, **`184.9 MB` RAM**)
- `planlayici.py` — **v2.8 Zincirleme Çoklu Komut Planlayıcı + Ön-Uçuş Durum Simülasyonu** (kalkış öncesi tüm zinciri irtifa/mod/50 m Geofence açısından denetler)
- `kara_kutu_ozet.py` — **v2.8 Kara Kutu Denetim & Grafik Raporlayıcı** (`ucus_kaydi.csv` → terminal özeti + interaktif HTML + PNG grafik)
- `ucus.py` — ArduPilot SITL bağlantısı, `MAV_TYPE_GCS` süzgeçli kalp atışı, telemetri ve akıllı hedef bekleme (`hedef_konum_bekle`, `hedef_irtifa_bekle`, `hedef_yon_bekle`)
- `komut.py` — Güvenlik doğrulayıcısı (mesafe, irtifa, hız, 50 m coğrafi sınır, pilot devralma kilidi) ve çalıştırıcı
- `sesli_ucus.py` — Hibrit (`Model C` ONNX acil hızlı yol & onay + tekli/zincirleme `A+B` ONNX + `ucus_kaydi.csv` kara kutu) ana program
- `gorev_20_test.py` / `gorev_zincir_test.py` — **20 tekrarlı (`20/20`, `200/200`)** ve **5 senaryolu zincirleme (`5/5`)** resmi görev doğrulama scriptleri
- `veri_uret.py` — Serbest sözcük sırası ve `%15` harf gürültüsü destekli Türkçe veri üreteci
- `model_komut.py` / `model_c_canli.py` — PyTorch eğitim/test referans modülleri (`Model B1` 1.4M & `Model C` 8.26M)
- `ses_test.py` — Ön-tamponlu Akıllı VAD (`parecord`) ve 8-bit `whisper.cpp` arayüzü
- `onnx_cevir.py` / `kisitli_olcum.py` — 8-bit ONNX dönüşümü ve 1 CPU / RAM kısıtlı kaynak ölçümü
- `baseline_karsilastirma.py` / `esik_test.py` / `gurultu_testi.py` / `olcum.py` / `gorev_testi.py` — Deney ve doğrulama scriptleri
- `ses_topla.py` — Çok konuşmacılı 16 kHz Türkçe ses veri toplayıcı
- `index.html` / `app.py` — Tarayıcıda WebAssembly ONNX canlı demo (Hugging Face Spaces)

---

## Hızlı Çalıştırma
1. **3D Gazebo (opsiyonel):** `gz sim -r iris_runway.sdf`
2. **ArduPilot SITL (Gazebo ile):** `cd ~/ardupilot/ArduCopter && sim_vehicle.py -v ArduCopter -f gazebo-iris --model JSON --map --console` *(2D için yalnızca `sim_vehicle.py --console --map`)*
3. **Mission Planner (opsiyonel):** Windows'ta aç → `UDP` → `CONNECT` → Port `14550`
4. **Ana Program & Testler:** `cd ~/turkce-sesli-iha && python sesli_ucus.py` *(20 tekrarlı resmi test: `python gorev_20_test.py` · zincirleme test + grafik rapor: `python gorev_zincir_test.py && python kara_kutu_ozet.py`)*
5. **Canlı Web Demo (kurulumsuz):** [huggingface.co/spaces/tekkenkazuya/turkce-sesli-iha](https://huggingface.co/spaces/tekkenkazuya/turkce-sesli-iha)

## Katkıda Bulunma ve Lisans
- Türkçe ses veri setine katkıda bulunmak için `python ses_topla.py` scripti ile yeni konuşmacı kayıtları eklenebilir.
- Bu proje **MIT Lisansı** altında açık kaynaklıdır — ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.
