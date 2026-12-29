> **English Overview:** Fully offline voice-controlled autonomous UAV and dynamic 6-UAV swarm platform over MAVLink (`ArduPilot SITL`, `3D Gazebo Jetty`, Web Cockpit). Runs a 1.4M-parameter char-level Seq2Seq Transformer distilled from BERTurk (110M) and quantized to **ONNX INT8 (1.69 MB, 13.5 ms CPU)** alongside a direct audio model (**9.67 MB**) in a zero-PyTorch ONNX + NumPy runtime (**184.9 MB peak RAM** on 1 CPU core), backed by a 7-layer safety validator, 56-dim MFCC pilot voice biometrics (`96.0%` TAR/TRR), **277 automated tests** (43 GitHub Actions CI + 120 Turkish NLP stress + 114 Web QA), live browser demos, and an [IEEE-format technical paper](https://muratcantiken.github.io/turkce-sesli-iha/bildiri_ieee_siu.pdf).

<div align="center">

# Küçük Transformer Modelleriyle Türkçe Sesli Komutla İHA Kontrolü

Çevrimdışı çalışan, düşük bellekli (ONNX 8-bit), 3B engelden kaçınmalı, ses biyometrili ve yedi katmanlı güvenlik doğrulamalı Türkçe sesli insansız hava aracı kontrol sistemi

[![Canlı Demo](https://img.shields.io/badge/Canl%C4%B1%20Demo-Hugging%20Face%20Spaces-FFD21E?style=flat&logo=huggingface&logoColor=000)](https://huggingface.co/spaces/muratcantiken/turkce-sesli-iha)
[![Sürü İHA Demo](https://img.shields.io/badge/S%C3%BCr%C3%BC%20%C4%B0HA%20Demo-Dinamik%20S%C3%BCr%C3%BC%20%2B%20Kargo-0F766E?style=flat&logo=githubpages&logoColor=white)](https://muratcantiken.github.io/turkce-sesli-iha/suru_demo.html)
[![Proje Raporu](https://img.shields.io/badge/Proje%20Raporu-Web%20%2F%20PDF-1D1D1F?style=flat)](https://muratcantiken.github.io/turkce-sesli-iha/proje_raporu.html)
[![IEEE SİU Bildiri](https://img.shields.io/badge/IEEE%20S%C4%B0U%20Bildiri-PDF%20(4%20Sayfa)-B91C1C?style=flat)](https://muratcantiken.github.io/turkce-sesli-iha/bildiri_ieee_siu.pdf)
[![Ses Katkısı](https://img.shields.io/badge/Ses%20Katk%C4%B1s%C4%B1-G%C3%B6n%C3%BCll%C3%BC%2050%20Komut-0071E3?style=flat&logo=githubpages&logoColor=white)](https://muratcantiken.github.io/turkce-sesli-iha/ses_toplama.html)
[![CI Testleri](https://img.shields.io/github/actions/workflow/status/muratcantiken/turkce-sesli-iha/ci.yml?branch=main&style=flat&logo=githubactions&logoColor=white&label=CI%20Testleri)](https://github.com/muratcantiken/turkce-sesli-iha/actions/workflows/ci.yml)
[![Saf ONNX](https://img.shields.io/badge/ONNX%20INT8-184.9%20MB%20RAM-2563EB?style=flat&logo=onnx&logoColor=white)](#3-kısıtlı-donanım-1-cpu-saf-onnx-canlı-motor-ve-görev-başarımı)
[![Görev Testi](https://img.shields.io/badge/G%C3%B6rev%20Testi-20%2F20%20(%25100)-16A34A?style=flat)](#3-kısıtlı-donanım-1-cpu-saf-onnx-canlı-motor-ve-görev-başarımı)
[![Lisans: MIT](https://img.shields.io/badge/Lisans-MIT-475569?style=flat)](LICENSE)

</div>

---

## Genel Bakış

Bu proje, internet bağlantısına ihtiyaç duymadan (çevrimdışı) çalışan Türkçe sesli komutları yapılandırılmış uçuş komutlarına dönüştüren, yedi katmanlı güvenlik doğrulayıcısı (yetkili pilot ses biyometrisi ve dinamik akıllı dönüş enerji bütçesi dâhil) ile 3B yasaklı bölge engelden kaçınma planlayıcısından geçiren ve standart MAVLink protokolü üzerinden **ArduPilot SITL**, **Mission Planner**, **Canlı Web Yer Kontrol Kokpiti** ve **3D Gazebo Jetty** ortamındaki dört pervaneli bir İHA'yı yöneten hibrit bir yapay zekâ kontrol sistemidir. Mimari, bağlantı adresi ve güvenlik profili üzerinden gerçek Pixhawk/ArduPilot donanımına geçişe (Sim-to-Real) uyumlu olacak şekilde tasarlanmıştır.

- **Tarayıcıda Kurulumsuz Tekil İHA Demosu (v6.4):** [Hugging Face Spaces](https://huggingface.co/spaces/muratcantiken/turkce-sesli-iha) · [GitHub Pages](https://muratcantiken.github.io/turkce-sesli-iha/) (WebAssembly üzerinde doğrudan çalışan `1.69 MB` ONNX INT8 model, sayısal sadakat koruması, aç/kapa 3B yasaklı kule kaçınması, fiziksel kargo/işaret taşıma, SAR tarama / 360° çember, döngü planlayıcısı ve 50 m geofence radarı).
- **Tarayıcıda Çoklu İHA Sürü Demosu (v6.4):** [Sürü İHA Çoklu Görev Demosu](https://muratcantiken.github.io/turkce-sesli-iha/suru_demo.html) (sekmeli dinamik filo ve `+ İHA Ekle`, tek cümlede paralel çoklu görev paylaşımı *"alfa kutu a'yı al ve b işaretine götür, bravo alanı tara, charlie çember çiz"*, kargo çift-atama çakışma kilidi, döngü desteği, yönlü İHA okları, V/Üçgen/Çizgi formasyonları, `>= 3.5 m` çarpışma önleme, aç/kapa 3B kuleler ve CSV kara kutu indirme).
- **Kitle Kaynaklı Ses Toplama Platformu (50 Komut):** [Gönüllü Türkçe İHA Ses Katkı Sayfası](https://muratcantiken.github.io/turkce-sesli-iha/ses_toplama.html) (mevcut 40 temel komutu bozmadan eklenen 10 ileri otonom/kargo/döngü/sürü komutuyla toplam 50 komut, 10 kayıtla teslim kolaylığı, 16 kHz WAV karantina aktarımı ve 3 katmanlı Anti-Troll denetimi).

---

## Sistem Mimarisi

```mermaid
flowchart TB
    subgraph K1["1. Ses Girişi, Ses Biyometrisi ve Akustik Ön-İşleme"]
        A["Mikrofon (16 kHz · 0.5 sn Ön-Tamponlu VAD · Bas-Konuş veya Eller Serbest · ses_test.py)"]
        A0["7. Katman: Çevrimdışı Yetkili Pilot Ses Biyometrisi (Saf NumPy · %96.0 TAR / %96.0 TRR · 5.0 ms · ses_kimlik.py)"]
        A1["Saf NumPy 80-Bant Slaney Mel-Spektrogram (onnx_motor.py)"]
        A2["Kör SNR Uyarlamalı Pervane Gürültü Kapısı (8.7 ms · 15 dB %87.5 · gurultu_filtre.py)"]
        A --> A0
        A0 -->|"Yetkili Pilot"| A1
        A0 -->|"Yetkili Pilot"| A2
    end

    subgraph K2["2. Çift Yollu Saf ONNX 8-bit Motor ve Nöral-Sembolik Koruma (184.9 MB RAM · PyTorch Yok)"]
        B["Model C Hızlı Yol (9.67 MB ONNX INT8 · in / bekle / eve_don · ~200 ms)"]
        C["Model A Konuşma Tanıma (whisper.cpp 8-bit) ve Uyanma Kelimesi Süzgeci (komut / asistan / iha)"]
        D["Türkçe Sayı Normalizer, Zincirleme ve Sürü Planlayıcısı (planlayici.py · suru_kontrol.py)"]
        D2["Model B1 v2.4 (1.69 MB ONNX INT8 · 13.5 ms) + Sayısal Sadakat Koruması (onnx_motor.py)"]
        A1 --> B
        A2 --> C
        C --> D
        D --> D2
    end

    subgraph K3["3. Ön-Uçuş Simülasyonu, 3B Kaçınma, Dinamik Enerji ve 7 Katmanlı Güvenlik"]
        P["Atomik Ön-Uçuş Durum Simülasyonu (İrtifa · Mod · 50 m Geofence · planlayici.py)"]
        O["3B Yasaklı Bölge Kaçınma, SAR Tarama ve Çoklu İHA Ayırma (engel.py · otonom_gorev.py)"]
        T["Çevrimdışı Türkçe TTS Kokpit Anonsu (Piper Nöral ONNX · Yankı Korumalı · sesli_yanit.py)"]
        E["Hibrit Sesli Onay (Model C ONNX + whisper.cpp Destekli · Fail-Safe)"]
        F["7 Katmanlı Güvenlik Doğrulayıcısı (Ses Biyometrisi · Dinamik Smart RTH · GPS 6+ Uydu · Pilot ve Arm Kilidi · komut.py · enerji_butce.py)"]
        B -->|"Acil Komut >= %88"| P
        D2 -->|"Tekli, Zincirleme veya Otonom Plan"| P
        P --> O
        O --> T
        T --> E
        E -->|"Onaylandı"| F
    end

    subgraph K4["4. Uçuş Kontrolü, Canlı Kokpit, Simülasyon ve 3B Kara Kutu Denetimi"]
        G["pymavlink ve Kapalı Döngü Hedef Bekleme (MAV_TYPE_GCS Süzgeçli · ucus.py)"]
        H["ArduPilot SITL / Gerçek Pixhawk İHA (Guided Kipi · ayarlar.json)"]
        W["Canlı Web Yer Kontrol Kokpiti ve Sürü Arayüzü (localhost:8080 · kokpit_sunucu.py · suru_demo.html)"]
        I["Mission Planner (UDP 14550 · 2D Harita + HUD)"]
        J["3D Gazebo Jetty (iha_engelli_pist.sdf · RTX 3050 GPU)"]
        K["3B İnteraktif Kara Kutu Tekrar Oynatıcısı (0.25x-2x Hız · ucus_kaydi.csv -> HTML/PNG · kara_kutu_ozet.py)"]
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

## Simülasyon, Canlı Kokpit, 3B Kara Kutu ve Web Arayüzleri

| Canlı Web Yer Kontrol Kokpiti (ArduPilot + 3B Kule Kaçınma) | 3D Gazebo Jetty Yasaklı Kule Parkuru (`kalk=OK · kacinmali_git=OK · eve_don=OK`) |
| :---: | :---: |
| ![Canlı Web Yer Kontrol Kokpiti ve 3B Kule Kaçınma](gorseller/kokpit_canli_kacinma.png) | ![3D Gazebo Kırmızı Yasaklı Kule Parkuru](gorseller/gazebo_3d_kule_kacinma.jpg) |

| Mission Planner Yer Kontrol İstasyonu ve Sunum Menüsü | MAVProxy Telemetri Konsolu ve Uydu Haritası |
| :---: | :---: |
| ![Mission Planner Canlı Uçuş](gorseller/mission_planner_demo.jpg) | ![MAVProxy Konsol ve Harita](gorseller/mavproxy_console_map.jpg) |

| Kitle Kaynaklı Gönüllü Ses Toplama Platformu (16 kHz Karantina) | Tarayıcıda ONNX WebAssembly Demosu (60 m Ön-Uçuş Geofence Engeli) |
| :---: | :---: |
| ![Gönüllü Türkçe İHA Ses Toplama Arayüzü](gorseller/ses_toplama_ui.png) | ![WebAssembly Demo ve Ön-Uçuş Geofence](gorseller/web_demo_geofence.png) |

| 3B İnteraktif Kara Kutu Uçuş Tekrar Oynatıcısı (v5.0 · 0.25x-2x Hız) | Çoklu İHA Dinamik Sürü, Paralel Kargo ve SAR Demosu (v6.0) |
| :---: | :---: |
| ![3B İnteraktif Kara Kutu Uçuş Tekrar Oynatıcısı](gorseller/kara_kutu_3b_replay.png) | ![Çoklu İHA Sürü Paralel Kargo ve SAR Demosu](gorseller/suru_canli_demo.png) |

| Kara Kutu Gecikme, Güven ve Güvenlik Karar Grafiği |
| :---: |
| ![Kara Kutu Uçuş Denetim Özeti](gorseller/kara_kutu_rapor.png) |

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
| **Zincirleme, Sıralama ve Döngü** | "sırayla önce 10 m kalk, sonra arka arkaya 2 defa 15 m sola git, en son eve dön" | Sıralama önekleri temizlenir; `2x` döngü açılır (`MAX_TEKRAR=10`) | Atomik ön-uçuş simülasyonu (4x15 m = 60 m tuzağı kalkmadan reddedilir) |
| **İşaret (Waypoint) Bırakma** | "buraya d işareti bırak" / "burayı işaret b yap" | `isaret_birak` (haritada koordinat işareti) | Kalıcı teslimat/navigasyon noktası (`konum_hafizasi.json`) |
| **Fiziksel Kargo (Pick-and-Place)** | "kutu a'yı al ve b işaretine götür" / "yükü bırak" | `kargo_al` / `kargo_birak` / `kargo_tasi` (`kargo_gorev.py`) | 3B kule kaçınma + yüklü Smart RTH + `MAV_CMD_DO_GRIPPER` (GRAB/RELEASE) |
| **Havada Anlık Sesli Kesme** | Uçuş ortasında "bekle" / "eve dön" / "yere in" | Arka planda `Model C` (~200 ms, sıfır disk I/O · `acil_kesici.py`) | Kapalı döngü uçuşu milisaniyede keser (`--havada-dinle`) |
| **Otonom Alan Tarama (SAR)** | "alanı tara" / "yirmi metre bölgeyi tara" | `alan_tara` (3B kule kaçınmalı zikzak grid) | Çoklu `MAV_FRAME_LOCAL_NED` arama rotası |
| **360° Çember Gözetleme** | "çember çiz" / "on metre yarıçapla gözetle" | `cember_tara` (8 noktalı güvenli yörünge) | Geofence ve kule korumalı dairesel keşif |
| **Anlamsal Konum Hafızası** | "burayı hedef a olarak kaydet" -> "hedef a'ya dön" | `nokta_kaydet` / `noktaya_git` | Kalıcı konum kaydı ve kaçınmalı geri dönüş |
| **Çoklu İHA Sürü & Formasyon** | "alfa on metre kalk" / "tüm sürü v formasyonu al" | `alfa` / `bravo` / `charlie` / `tüm sürü` | `>= 3.5 m` İHA-arası ayırma + 3B kule kaçınma (`suru_kontrol.py`) |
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
| **Model B2** (Ön-eğitimli `BERTurk` 110M + Sayı Çözücü) | **`%97.5`** (819/840) | **`%94.7` (36/38)** | GPU (T4) | Öğretmen model ve yer istasyonu referansı |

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

### 3. Kısıtlı Donanım (`1 CPU`), Saf ONNX Canlı Motor, Ses Biyometrisi ve Görev Başarımı

- **Saf ONNX + NumPy Canlı Motor (`onnx_motor.py`, `PyTorch: False`, `Transformers: False`):**
  - OpenAI Whisper uyumlu 80 bantlı Slaney Mel-spektrogramı saf NumPy ile yazılarak canlı çıkarımda PyTorch ve Transformers bağımlılıkları tamamen kaldırılmıştır.
  - **Canlı Sistem Tepe RAM (`Model B1` + `Model C` birlikte):** **`184.9 MB`** (ilk PyTorch sürümü `940.5 MB` üzerinden 5.1 kat azalma; hedef: `<= 400 MB`).
  - **Tek Çekirdek (`taskset -c 0`, 1 CPU, ONNX 8-bit):** Model B1 `1.69 MB` / `13.5 ms` / `68.3 MB` RAM; Model C v2 `9.67 MB` / `348.4 ms` (hedef: `<= 2 sn`).
- **7. Katman: Çevrimdışı Yetkili Pilot Ses Biyometrisi (`ses_kimlik.py` + `sesli_ucus.py --ses-kimlik`):**
  - Ek derin öğrenme ağırlığı gerektirmeden (`0 MB` ek model, `PyTorch: False`), saf NumPy ile çıkarılan 56 boyutlu ses izi (20 MFCC ortalaması + 20 MFCC standart sapması + 12 Delta-MFCC + temel frekans F0 + spektral ağırlık merkezi) üzerinden kosinüs benzerliğiyle yetkisiz kişilerin komut vermesini engeller.
  - Gerçek iki konuşmacılı Türkçe ses kümesinde (10 pilot kayıt, 25 yetkili + 25 yabancı test): Yetkili ortalama **`%87.4`**, Yabancı ortalama **`%56.9`**, **`%96.0` Yetkili Kabul (TAR)**, **`%96.0` Yabancı Reddi (TRR)**, **`%4.0` EER**, **`5.0 ms/komut`**.
- **Dinamik Enerji Bütçesi / Akıllı Eve Dönüş (`enerji_butce.py` + `komut.py`):**
  - Sabit `%25` batarya eşiğine ek olarak, mevcut konumdan 3B yasaklı kulelerin etrafından dolanarak üsse güvenli dönüş + iniş + rüzgâr yedeği için gereken dinamik enerji yüzdesini hesaplar. Batarya `%25` üzerinde olsa dahi (`%30` pil, `45 m` hedef) dönüşe yetmeyecek uzaklaşmaları uçmadan reddeder; üsse yaklaşan veya dönüş komutlarına izin verir.
- **Model A (`whisper-tiny` ince ayar):** 63 eğitim kaydıyla Kelime Hata Oranı (WER) `%91.7` değerinden `%41.7` değerine (50.0 puan düşüş) indirilmiştir.
- **Güven Eşiği (`0.95`):** `test.tsv` üzerindeki yanlış kabul oranı `%2.3` seviyesinden **`%0.0` (0/87)** seviyesine düşürülmüştür.
- **Resmi 20 Tekrarlı Görev Başarımı (`gorev_20_test.py`):** **`20 / 20`** (`200 / 200` komut = **`%100.0`**, **`105.0 MB` RAM**, `PyTorch: False`; hedef: `>= 18/20`).
- **Zincirleme Çoklu Komut ve Ön-Uçuş Simülasyonu (`planlayici.py` + `gorev_zincir_test.py`):** **`5 / 5`** (`105.2 MB` RAM). 60 m coğrafi sınır aşımı, 100 m irtifa tuzağı ve kapsam dışı komutlar kalkış öncesinde engellenmiştir.
- **3B Yasaklı Bölge ve Otomatik Engelden Kaçınma (`engel.py` + `engel_test.py` + `iha_engelli_pist.sdf`):**
  - Silindirik 3B yasaklı bölgeler (`Kuzey Kulesi` NED `(11, 0, r=3 m, h=25 m)` ve `Doğu Yasaklı Bölge` NED `(0, 12, r=3 m, h=25 m)`) için `1.5 m` emniyet paylı geometrik çarpışma denetimi ve teğet ara nokta rotalaması (`[(11.0, 6.1), (20.0, 0.0)]`) uygulanmıştır.
  - Çevrimdışı geometri testi **`4 / 4`**; canlı ArduPilot SITL, Canlı Kokpit ve 3D Gazebo kırmızı kule parkuru uçuşunda **`kalk=OK | kacinmali_git=OK | eve_don=OK`** (dönüşte kuleye çarpmadan güvenli teğet dönüş + iniş) doğrulanmıştır.
- **Çoklu İHA Sürü Görev Paylaşımı ve Gerçek Çoklu SITL MAVLink Uçuşu (`suru_kontrol.py` + `suru_demo.html` + `suru_sitl.py`):**
  - Dinamik filo (`+ İHA Ekle`, 6 İHA'ya kadar) üzerinde tek Türkçe cümleyle paralel görev paylaşımı (`"alfa kutu a'yı al ve b işaretine götür, bravo alanı tara, charlie çember çiz"`), kargo çift-atama çakışma kilidi, döngü/tekrar (`2 defa 10 m sola`), V/Üçgen/Çizgi formasyonları (`>= 3.5 m` ayırma) ve sürü CSV kara kutusu doğrulanmıştır.
  - `suru_sitl.py`, 3 bağımsız ArduCopter SITL örneğini (`-I0:5760`, `-I1:5770`, `-I2:5780`) ofsetli GPS koordinatlarıyla aynı anda başlatarak gerçek MAVLink üzerinde eşzamanlı 10 m kalkış, Kuzey Kulesi kaçınmalı V-formasyonu (gerçek İHA-arası min mesafe **`8.48 m >= 3.5 m`**), bireysel çağrı kodu dönüşü ve eşzamanlı güvenli inişi **`4 / 4`** doğrulamıştır.
- **Canlı Web Yer Kontrol Kokpiti ve 3B Kara Kutu Oynatıcısı (`kokpit_sunucu.py` + `kara_kutu_ozet.py`):**
  - `http://localhost:8080` üzerinde canlı ArduPilot telemetrisi, 50 m geofence radarı, tek tıkla pilot devralma ve uzun SITL sunumları için `--pil-sinirsiz` modu (`--gercek-iha` ile kesinlikle kilitli) sunulmaktadır.
  - `kara_kutu_ozet.py`, `ucus_kaydi.csv` günlüğünden fareyle döndürülebilen, **`0.25x / 0.5x / 1x / 2x` hız kontrollü** 3B interaktif uçuş tekrar oynatıcısı, HTML ve PNG grafikleri üretmektedir.
- **Eller Serbest Sesli Uçuş (`sesli_ucus.py --eller-serbest`):** Klavyeye dokunmadan cümle başı uyanma kelimesi (`komut / asistan / iha / drone / pilot`) ile hem tek nefeste (`"Komut, on metre kalk"`) hem iki aşamalı komut algılama sağlanmış; arka plan sohbetleri cümle başı süzgeciyle yalıtılmıştır.
- **Sim-to-Real Güvenlik Doğrulaması (`ayarlar.json` + `sim2real_test.py`):** **`7 / 7`** Fail-Safe testi ve canlı SITL telemetrisi (`Batarya: %71 / 12.6V`, `GPS: Fix=6, 10 uydu`). Batarya `< %25`, GPS 3D Fix (`>= 6` uydu) ve `--gercek-iha` sesli arm kilidi doğrulanmıştır.
- **Kitle Kaynaklı Ses Toplama, Sıfır Çöplü Karantina ve Şüpheli Ses İnceleme (`ses_toplama.html` + `ses_denetle.py` + `drive_senkron.py`):**
  - `drive_senkron.py` ile Google Drive karantina klasöründeki paketler gizli anahtarla indirilir, 3 katmanlı süzgeçten geçirilir, temiz kayıtlar `ses_verisi/`'ne eklenir, sahte kayıtlar ve işlenen ZIP arşivleri anında silinir; yalnızca orta bantlı şüpheli WAV'lar `gelen_sesler/supheliler/` klasörüne alınarak `python ses_denetle.py --supheli-incele` ile dinlenip tek tuşla onaylanır veya silinir.
- **Otonom Görev Şablonları ve Anlamsal Konum Hafızası (`otonom_gorev.py`):** 3B yasaklı kulelerin etrafından otomatik dolanan Arama-Kurtarma (SAR) zikzak alan tarama, 360° çember gözetleme yörüngesi ve kalıcı konum hafızası (`"burayı hedef a olarak kaydet"` -> `"hedef a'ya dön"`) hem Canlı Kokpit, hem sesli uçuş, hem WebAssembly demosuna entegre edilmiştir.
- **Otomatik Rüzgâr ve Sensör Arıza Enjeksiyon Stres Testi (`stres_testi.py`):** ArduPilot SITL üzerinde `8.0 m/s` (29 km/sa) şiddetli yan rüzgâr + türbülans altında 3B kule kaçınma uçuşu hedefe yalnızca **`0.21 m` sapmayla** ulaşmış; uçuş ortası ani pilot devralma (`LOITER`, `499.7 ms`), düşük batarya çökmesi (`%18 < %25`) ve ani GPS kopması (`Fix=0`) güvenlik kilitleri **`4 / 4`** doğrulanmıştır.
- **Sıralama, Zarf-Fiil, Karma Zincir ve Döngü Planlayıcısı (`planlayici.py` v6.4):** `"sırayla önce ... sonra ... en son ..."` giriş kalıpları, Türkçe zarf-fiiller (`"yapıp"`, `"kalkıp"`, `"gittikten sonra"`, `"döndükten sonra"`, `"aldıktan sonra"`), ters tamlamalar (`"a kutusunu"`), virgüllü karma zincirler (`"10 metre kalk ve hızı 2 yapıp c işaretine gittikten sonra a kutusunu alıp b işaretine bırak"`) ve tekrar operatörleri (`MAX_TEKRAR = 10`) hem web demolarında hem Ubuntu Canlı Kokpit ve Sesli Uçuş'ta eşdeğer biçimde yürütülür. `4 x 15 m = 60 m` gibi döngü kaynaklı Geofence aşımları drone kalkmadan atomik ön-uçuşta yakalanır.
- **İşaret (Waypoint) ve Fiziksel Kargo/Yük Taşıma (`kargo_gorev.py` + `MAV_CMD_DO_GRIPPER` + `iha_engelli_pist.sdf`):**
  - Harita işaretleri (`"buraya d işareti bırak"`) ile ağırlıklı fiziksel kargo kutuları (`Kutu A · 0.45 kg`, `Kutu B · 0.35 kg`, `Medikal Paket · 0.60 kg`) ayrılmıştır.
  - `"kutu a'yı al ve b işaretine götür"` komutu 3B kule kaçınmalı alma + teslimat rotasını planlar, kıskaç dolu/boş güvenlik kilidini ve yük ağırlığına duyarlı Dinamik Enerji Bütçesini (`enerji_butce.py`) doğrular ve ArduPilot'a standart `MAV_CMD_DO_GRIPPER` (`GRAB` / `RELEASE`) komutu gönderir. 3D Gazebo pistine renkli kargo kutuları ve yeşil bırakma alanları eklenmiştir.
- **Havada Anlık Sesli Acil Kesme (`acil_kesici.py` + `sesli_ucus.py --havada-dinle`):** Uzun zincirleme, SAR veya kargo görevleri yürütülürken arka planda `Model C` (sıfır disk I/O, ~200 ms) yalnızca `bekle / eve_don / in` sınıflarını izler ve yüksek güven (`>= 0.90`) yakaladığında `threading.Event` ile uçuşu anında keser.
- **Otomatik Birim Testleri ve Sürekli Entegrasyon (`test_sistem.py` + `qa_web_test.js` + GitHub Actions CI):** Her commit sonrası PyTorch yüklenmeden **`43 / 43`** Python birim/güvenlik/çoklu-görev/kargo/döngü/biyometri/ONNX testi (`< 1 sn`), **`120 / 120`** doğal Türkçe morfoloji, zarf-fiil ve karma zincir stres testi ve **`114 / 114`** web arayüzü + çoklu görev doğrulama testi çalıştırılmaktadır.

---

## Ekosistem Uyumluluk Matrisi ve Modüller Arası Sinerji (v6.4)

Projeye eklenen her modül, mevcut yetenekleri zayıflatmadan izole güvenlik sınırlarıyla çalışacak ve diğer modülleri doğrudan güçlendirecek şekilde tasarlanmıştır:

### 1. Arayüzler Arası Özellik Eşitliği

| Yetenek | Sesli Uçuş (`sesli_ucus.py`) | Canlı Kokpit (`kokpit_sunucu.py`) | Tekil Web Demo (`index.html`) | Sürü Demo (`suru_demo.html`) | Çoklu SITL (`suru_sitl.py`) |
|---|---|---|---|---|---|
| 3B Kule Kaçınma + Aç/Kapa (`--engelsiz` / `Kuleler`) | Var | Var | Var | Var | Var |
| Sıralama ve Tekrar/Döngü (`MAX_TEKRAR=10`) | Var | Var | Var | Var | — |
| İşaret Bırakma + Fiziksel Kargo (`DO_GRIPPER`) | Var | Var | Var | Var | — |
| SAR Alan Tarama ve 360° Çember Gözetleme | Var | Var | Var | Var | — |
| Dinamik Çoklu İHA Görev Paylaşımı & Formasyon | — | — | — | Var | Var |
| Kara Kutu Kaydı (`CSV` / 3B Tekrar Oynatıcı) | Var | Var | Var | Var | Telemetri |

### 2. Regresyon Koruması ve Pozitif Modül Sinerjisi

- **Regresyon Koruması (Diğer Modülleri Bozmama Güvencesi):**
  - **Sıfır Ek RAM:** 7. katman ses biyometrisi (`ses_kimlik.py`), kör SNR kapısı (`gurultu_filtre.py`), 3B kaçınma (`engel.py`), kargo (`kargo_gorev.py`) ve sürü (`suru_kontrol.py`) saf NumPy/Python ile yazıldığından canlı tepe RAM `184.9 MB` sınırında sabit kalır ve PyTorch yüklenmez.
  - **Güvenlik İzolasyonu:** `--pil-sinirsiz` uzun sunum modu `--gercek-iha` ile birlikte açılırsa otomatik reddedilir; `--engelsiz` açık saha modu 50 m geofence, irtifa ve pilot devralma kilitlerini asla kapatmaz.
  - **Geriye Dönük Ses ve Sözdizimi Uyumluluğu:** `ses_toplama.html` ilk 40 temel komutu birebir koruyarak 41–50 ileri komutları sona ekler (eski kayıtlarla %100 uyumlu); `cumleyi_bol` yalnız virgül üzerinden bölme yapmayarak Whisper'ın `"Hızı, beş yap."` duraksamalarını bozmaz.
  - **Animasyon ve Çakışma İzolasyonu:** `index.html` ve `suru_demo.html` içindeki `runToken` iptal mekanizması sıfırlama anında yarım kalan animasyonların yeni komuta karışmasını önler; sürü kargo paylaşımında aynı kargonun iki İHA'ya atanması planlama aşamasında engellenir.
- **Modüller Arası Pozitif Sinerji:**
  - **Ortak 3B Kaçınma Çekirdeği (`engel.py`):** Tekil öteleme, `eve_don`, SAR tarama, 360° çember, kargo alma/teslimat, dinamik sürü formasyonları ve 3 İHA'lı gerçek Multi-SITL uçuşu aynı teğet kaçınma motorunu paylaşır.
  - **Kargo + Dinamik Enerji Bütçesi (`kargo_gorev.py` + `enerji_butce.py`):** Kavranan kargonun ağırlığı (`0.35–0.60 kg`) doğrudan Smart RTH enerji hesabına aktarılarak yüklü görevde dönüş enerjisi yetmeyecek uzaklaşmalar uçmadan reddedilir.
  - **Model C Üçlü Görevi (`onnx_motor.py` + `acil_kesici.py`):** Aynı `9.67 MB` Model C; (1) acil hızlı yol (~200 ms), (2) hibrit sesli onay ve (3) uçuş ortası sıfır disk I/O acil sesli kesme (`--havada-dinle`) görevlerini ek bellek harcamadan üstlenir.
  - **Kitle Kaynaklı 50 Komut + Anti-Troll (`ses_toplama.html` + `drive_senkron.py`):** Yeni 10 ileri komutun eklenmesiyle gönüllü kayıtları hem Model A (`whisper`) kelime tanıma hem Model C gürültü dayanıklılığı için tek hattan temiz veri üretir.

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

- `demo_menu.py` — 26 maddelik çevrimdışı test, ölçüm, kargo, döngü, ses biyometrisi, enerji bütçesi, sürü, çoklu SITL MAVLink, kokpit, stres testi ve senkronizasyon sunum menüsü (v6.0)
- `suru_sitl.py` — 2 veya 3 bağımsız ArduCopter SITL örneğini (`-I0:5760`, `-I1:5770`, `-I2:5780`) aynı anda başlatıp gerçek MAVLink üzerinden sürü formasyonu ve bireysel çağrı kodu uçuşu yapan modül (`4/4` doğrulandı)
- `kargo_gorev.py` — İşaret (Waypoint) ve fiziksel kargo/yük (Pick-and-Place, `MAV_CMD_DO_GRIPPER`, yüklü Smart RTH, kıskaç kilidi) planlama ve durum yönetimi modülü
- `acil_kesici.py` — Uzun görev uçuşu ortasında `Model C` (~200 ms, sıfır disk I/O) ile `bekle / eve_don / in` anlık sesli kesme modülü (`--havada-dinle`)
- `ses_kimlik.py` — 7. Katman: 56 boyutlu saf NumPy çevrimdışı yetkili pilot ses biyometrisi (`%96.0 TAR / %96.0 TRR / %4.0 EER / 5.0 ms`)
- `enerji_butce.py` — 3B kule dolanma mesafesini hesaba katan dinamik akıllı eve dönüş (Smart RTH) enerji bütçesi doğrulayıcısı
- `suru_kontrol.py` / `suru_demo.html` — Çoklu İHA çağrı kodu yönlendirme (`Alfa / Bravo / Charlie / Tüm sürü`), V / Üçgen / Çizgi formasyonları ve `>= 3.5 m` çarpışma önleme modülü ile interaktif web demosu
- `otonom_gorev.py` — 3B kule kaçınmalı SAR alan tarama, 360° çember gözetleme ve anlamsal konum hafızası modülü
- `stres_testi.py` — ArduPilot SITL 8 m/s yan rüzgâr, pilot devralma, batarya çökmesi ve GPS kopması arıza enjeksiyon stres testi
- `proje_raporu.html` / `bildiri_ieee_siu.tex` / `bildiri_ieee_siu.pdf` — Açık/Koyu tema geçişli A4 PDF proje raporu ve 4 sayfalık IEEE SİU konferans bildirisi
- `ayarlar.json` — Sim-to-Real bağlantı adresi, 3B yasaklı bölge koordinatları ve güvenlik sınırları
- `onnx_motor.py` — PyTorch/Transformers gerektirmeyen saf NumPy Slaney Mel + 8-bit ONNX motoru ve Sayısal Sadakat Koruması
- `planlayici.py` — Türkçe zincirleme komut ayırıcı, atomik ön-uçuş durum simülasyonu ve eller serbest uyanma kelimesi çözücüsü
- `engel.py` / `engel_test.py` / `gazebo_parkur_olustur.py` — 3B yasaklı bölge geometrisi, teğet engelden kaçınma planlayıcısı ve Gazebo kırmızı kule dünyası üreticisi
- `kokpit_sunucu.py` — ArduPilot MAVLink canlı web yer kontrol kokpiti (`http://localhost:8080`, `--pil-sinirsiz` uzun sunum destekli)
- `sesli_yanit.py` — Piper Nöral ONNX (otomatik JSON onarımlı, hoparlör yankı korumalı) ve `espeak-ng` destekli çevrimdışı Türkçe TTS modülü
- `gurultu_filtre.py` / `filtre_deneyi.py` — Saf NumPy kör SNR uyarlamalı pervane gürültü kapısı (`8.7 ms`) ve 24 seslik kıyaslama deneyi
- `kara_kutu_ozet.py` — `ucus_kaydi.csv` günlüğünden terminal özeti, `0.25x-2x` hız kontrollü 3B interaktif tekrar oynatıcı HTML ve PNG grafiği üreten raporlayıcı
- `ucus.py` — ArduPilot SITL / Pixhawk bağlantısı, `MAV_TYPE_GCS` süzgeçli kalp atışı, batarya/GPS telemetrisi ve kapalı döngü hedef bekleme
- `komut.py` — Yedi katmanlı güvenlik doğrulayıcısı (mesafe, irtifa, hız, 50 m geofence, 3B engel kaçınma, dinamik enerji bütçesi, pilot devralma, batarya, GPS, ses biyometrisi ve gerçek İHA arm kilidi)
- `sesli_ucus.py` — Hibrit (`Model C` hızlı yol/onay + tekli/zincirleme `A+B` + TTS + Kara Kutu + `--eller-serbest` + `--ses-kimlik` + `--pil-sinirsiz` + `--gercek-iha`) ana uçuş programı
- `ses_toplama.html` / `google_apps_script.gs` / `ses_denetle.py` / `drive_senkron.py` — Kitle kaynaklı 16 kHz ses toplama arayüzü, sunucusuz karantina API'si, sıfır çöplü Anti-Troll denetçisi, şüpheli ses inceleme ekranı ve tam otomatik Drive senkronizasyonu
- `test_sistem.py` / `.github/workflows/ci.yml` — 43 testlik otomatik birim, güvenlik, engelsiz mod, biyometri, enerji bütçesi, çoklu görev sürü, döngü, kargo, acil kesme, kaçınma, otonom görev, SNR kapısı ve senkronizasyon paketi ile GitHub Actions CI iş akışı
- `sim2real_test.py` / `gorev_testi.py` / `gorev_zincir_test.py` / `gorev_20_test.py` — Otomatik uçuş ve güvenlik doğrulama scriptleri
- `veri_uret.py` / `model_komut.py` / `model_c_canli.py` / `onnx_cevir.py` / `kisitli_olcum.py` / `baseline_karsilastirma.py` / `esik_test.py` / `gurultu_testi.py` / `ses_test.py` / `ses_topla.py` — Veri üretimi, eğitim, nicemleme ve deney modülleri
- `index.html` / `app.py` — Sunucusuz WebAssembly ONNX canlı web demosu

---

## Hızlı Çalıştırma

1. **Tek Noktadan Sunum ve Test Menüsü (26 Seçenek):**
   ```bash
   cd ~/turkce-sesli-iha
   python demo_menu.py
   ```
2. **Simülasyon Ortamı Seçenekleri:**
   - **2D Simülatör (Mission Planner, MAVProxy ve Canlı Kokpit için):** `cd ~/ardupilot/ArduCopter && sim_vehicle.py --console --map`
   - **3D Gazebo (Engelli Kule ve Kargo Kutulu Parkur):** 1. sekmede `python ~/turkce-sesli-iha/gazebo_parkur_olustur.py && gz sim -r iha_engelli_pist.sdf`, 2. sekmede `cd ~/ardupilot/ArduCopter && sim_vehicle.py -v ArduCopter -f gazebo-iris --model JSON --map --console`
   - **Gerçek Çoklu SITL MAVLink Sürü (3 Eşzamanlı ArduCopter):** `python suru_sitl.py --demo --adet 3` *(veya etkileşimli: `python suru_sitl.py --adet 3`)*
   - **Canlı Web Yer Kontrol Kokpiti (Normal / Uzun Sunum Sınırsız Pil):** `python kokpit_sunucu.py` veya `python kokpit_sunucu.py --pil-sinirsiz` -> `http://localhost:8080`
   - **Mission Planner:** Windows üzerinde `UDP` -> `CONNECT` -> Port `14550`
3. **Eller Serbest, Havada Acil Kesme, Engelsiz Açık Pist, Ses Biyometrisi ve Gerçek Donanım Profili:**
   ```bash
   python sesli_ucus.py --eller-serbest --havada-dinle --ses-kimlik
   python sesli_ucus.py --engelsiz --pil-sinirsiz
   python sesli_ucus.py --gercek-iha --baglanti /dev/ttyACM0
   ```
4. **Otomatik Gönüllü Ses Senkronizasyonu, Şüpheli İnceleme ve Simülatörsüz Birim Testleri:**
   ```bash
   python drive_senkron.py
   python ses_denetle.py --supheli-incele
   python -m unittest test_sistem.py -v
   ```

---

## Lisans

Bu proje **MIT Lisansı** altında açık kaynaklı olarak sunulmaktadır. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakılabilir.
