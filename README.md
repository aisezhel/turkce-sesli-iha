# Küçük Transformer Modelleriyle Türkçe Sesli Komutla İHA Kontrolü

Çevrimdışı (internet gerektirmeyen) çalışan, Türkçe sesli komutları yapılandırılmış uçuş komutlarına çevirip çok katmanlı güvenlik doğrulayıcısından geçirerek **ArduPilot SITL**, **Mission Planner** ve **3D Gazebo Jetty** üzerindeki dört pervaneli bir İHA'yı yöneten hibrit yapay zekâ sistemi.

## Sistem Mimarisi (Hibrit Yapı)
- **Komut Çözme (İki Aşamalı `A + B`):** Mikrofon (16 kHz, Akıllı VAD + Ön-Tampon) → `whisper.cpp` (8-bit) → Küçük Transformer (`Model B1`, 1.4M, harf bazlı) → Güven Eşiği & Ayrıştırıcı
- **Anlık Sesli Onay (`Model C`):** Doğrudan ses dalgasından `~200 ms` içinde `onay` / `iptal` kararı (ara metin üretmeden)
- **Güvenlik & Uçuş Köprüsü:** Kural Tabanlı Doğrulayıcı (mesafe/irtifa/hız sınırı, 50 m Coğrafi Sınır, Pilot Devralma Kilidi) → `pymavlink` → ArduPilot SITL (Guided Kipi) → Mission Planner & 3D Gazebo Jetty

## Desteklenen Komutlar
| Kategori | Örnek Söyleyiş | Model Çıktısı | ArduPilot Karşılığı |
|---|---|---|---|
| Kalkış | "on metre kalk" / "kalk" | `kalk 10` / `kalk` (sesli sorar) | `MAV_CMD_NAV_TAKEOFF` |
| İniş | "yere in" | `in` | `MAV_CMD_NAV_LAND` |
| Eve dönüş | "eve dön" | `eve_don` | `RTL` |
| Bekleme | "olduğun yerde bekle" | `bekle` | Sıfır öteleme (hover) |
| Öteleme | "beş metre ileri git" | `git ileri 5` | `SET_POSITION_TARGET_LOCAL_NED` |
| İrtifa | "beş metre yüksel" | `yuksel 5` | `SET_POSITION_TARGET_LOCAL_NED` |
| Dönüş | "doksan derece sağa dön" | `don sag 90` | `MAV_CMD_CONDITION_YAW` |
| Hız | "yavaşla" / "hızı 4 yap" | `hiz 2` / `hiz 4` | `MAV_CMD_DO_CHANGE_SPEED` |
| Onay / İptal | "onayla" / "evet" / "iptal" | Model C (`onay` / `iptal`) | Sistem içi |
| Reddet | "bana kahve getir" / "motoru kapat" | `reddet` | Engellenir |

## Deney ve Performans Sonuçları

### 1. Metinden Komuta Modelleri (`Model B1` vs `Model B2`)
| Model | Şablon Testi (`test.tsv`, 840) | Doğal Konuşma (`elle_test_son.tsv`, 38) | ONNX 8-bit Boyut | 1 CPU Hız / RAM |
|---|---|---|---|---|
| **Model B1** (Sıfırdan 1.4M Harf Bazlı Transformer) | **`%97.4`** (`%97.1` INT8) | `%71.1` (27/38) | **`1.69 MB`** | **`13.2 ms` / `68.4 MB`** |
| **Model B2** (Ön-eğitimli `BERTurk` 110M + Sayı Çözücü) | **`%97.5`** (819/840) | **`%94.7` (36/38)** | — *(yer istasyonu)* | — |

### 2. Ses Modelleri ve Pervane Gürültüsü Dayanıklılığı (24 Gerçek Test Sesi)
| Model / Sistem | Sessiz (Temiz) | Orta Gürültü (15 dB) | Ağır Pervane Gürültüsü (5 dB) |
|---|---|---|---|
| **İki Aşamalı (`A + B`:** `whisper.cpp` + Model B1) | `%75.0` (18/24) | `%75.0` (18/24) | `%58.3` (14/24) |
| **Model C v1** (Tek model, temiz eğitim) | `%75.0` (18/24) | `%62.5` (15/24) | `%37.5` (9/24) |
| **Model C v2** (Tek model, gürültülü + hız çoğaltmalı eğitim) | **`%83.3` (20/24)** | **`%83.3` (20/24)** | **`%75.0` (18/24)** |

- **Model A (`whisper-tiny` ince ayar):** 63 eğitim kaydıyla Kelime Hata Oranı (WER) `%91.7 → %41.7` (**50 puan düşüş**).
- **Güven Eşiği (`0.95`):** `test.tsv` yanlış kabul oranı `%2.3 →` **`%0.0` (0/87)**.
- **Kısıtlı Kaynak Ölçümü (`taskset -c 0`, 1 CPU, PyTorch olmadan ONNX 8-bit):** Model B1 (`1.69 MB`, `13.2 ms`) + Model C (`9.67 MB`, `339.3 ms`) toplam **`264.9 MB` Tepe RAM** *(Hedef: ≤ 400 MB, ≤ 2 sn ✅)*.
- **Simülasyon Görev Testi (2D & 3D Gazebo):** **`10 / 10`** hatasız geçiş (2 güvenlik tuzağı + pilot devralma kilidi + 50 m geofence doğrulandı).

## Dosya Yapısı
- `ucus.py` — ArduPilot SITL bağlantısı, MAVLink uçuş ve telemetri (`mevcut_mod`, `yon_acisi`, `konum`)
- `komut.py` — Güvenlik doğrulayıcısı (mesafe, irtifa, hız, 50 m coğrafi sınır, pilot devralma kilidi) ve çalıştırıcı
- `veri_uret.py` — Serbest sözcük sırası ve `%15` harf gürültüsü destekli Türkçe veri üreteci
- `model_komut.py` — Sıfırdan 1.4M harf bazlı Encoder-Decoder Transformer + güven puanı
- `model_c_canli.py` — Whisper kodlayıcısı tabanlı tek model (`8.26M`) canlı arayüzü
- `ses_test.py` — Ön-tamponlu Akıllı VAD (`parecord`) ve 8-bit `whisper.cpp` arayüzü
- `sesli_ucus.py` — Hibrit (`A+B` komut + `Model C` sesli onay + sesli sayı sorma) ana program
- `onnx_cevir.py` / `kisitli_olcum.py` — 8-bit ONNX dönüşümü ve 1 CPU / RAM kısıtlı kaynak ölçümü
- `gorev_testi.py` / `esik_test.py` / `gurultu_testi.py` / `olcum.py` — Doğrulama ve deney scriptleri
- `ses_topla.py` — Çok konuşmacılı 16 kHz Türkçe ses veri toplayıcı

## Hızlı Çalıştırma
1. **3D Gazebo (opsiyonel):** `gz sim -r iris_runway.sdf`
2. **ArduPilot SITL (Gazebo ile):** `cd ~/ardupilot/ArduCopter && sim_vehicle.py -v ArduCopter -f gazebo-iris --model JSON --map --console` *(2D için yalnızca `sim_vehicle.py --console --map`)*
3. **Mission Planner (opsiyonel):** Windows'ta aç → `UDP` → `CONNECT` → Port `14550`
4. **Ana Program:** `cd ~/turkce-sesli-iha && python sesli_ucus.py` *(veya otomatik 10/10 demo: `python gorev_testi.py`)*
