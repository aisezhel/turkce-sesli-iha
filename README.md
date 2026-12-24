# Küçük Transformer Modelleriyle Türkçe Sesli Komutla İHA Kontrolü

Çevrimdışı (internet gerektirmeyen) çalışan, Türkçe sesli komutları yapılandırılmış uçuş komutlarına çevirip güvenlik doğrulayıcısından geçirerek **ArduPilot SITL** simülatöründeki dört pervaneli bir İHA'yı yöneten sistem.

## Sistem Mimarisi
Mikrofon (16 kHz) → Whisper (Ses → Türkçe Metin) → Küçük Transformer (~1.4M parametre, harf bazlı) → Güven Eşiği & Ayrıştırıcı → Sesli Onay ("onayla"/"iptal") → Kural Tabanlı Güvenlik Doğrulayıcı → pymavlink → ArduPilot SITL (Guided Kipi)

## Desteklenen Komutlar
| Kategori | Örnek Söyleyiş | Model Çıktısı | ArduPilot Karşılığı |
|---|---|---|---|
| Kalkış | "kalk on metre" | `kalk 10` | `MAV_CMD_NAV_TAKEOFF` |
| İniş | "yere in" | `in` | `MAV_CMD_NAV_LAND` |
| Eve dönüş | "eve dön" | `eve_don` | `RTL` |
| Bekleme | "olduğun yerde bekle" | `bekle` | Sıfır öteleme (hover) |
| Öteleme | "on metre ileri git" | `git ileri 10` | `SET_POSITION_TARGET_LOCAL_NED` |
| İrtifa | "beş metre yüksel" | `yuksel 5` | `SET_POSITION_TARGET_LOCAL_NED` |
| Dönüş | "doksan derece sağa dön" | `don sag 90` | `MAV_CMD_CONDITION_YAW` |
| Hız | "yavaşla" / "hızı 4 yap" | `hiz 2` / `hiz 4` | `MAV_CMD_DO_CHANGE_SPEED` |
| Onay / İptal | "onayla" / "iptal" | Sistem içi | Araca gönderilmez |
| Reddet | "bana kahve getir" | `reddet` | Engellenir |

## Ölçüm Sonuçları
- **Şablon testi (`veri/test.tsv`, 840 örnek):** `%97.4` tam eşleşme
- **Doğal konuşma testi (`veri/elle_test_son.tsv`, 38 örnek):** `%71.1` tam eşleşme
- **Güven eşiği (`0.95`) ile yanlış kabul oranı (`test.tsv`):** **`%0.0` (0/87)**
- **Uçtan uca gecikme:** **`1.47 sn`** *(Whisper base: 1.41 sn, Küçük Transformer + Güvenlik: 0.06 sn)*
- **Tepe bellek (PyTorch CPU + Whisper base):** `940.5 MB` *(yalnızca Transformer + PyTorch: `379.4 MB`)*

## Dosya Yapısı
- `ucus.py` — ArduPilot SITL bağlantısı ve MAVLink uçuş fonksiyonları
- `komut.py` — Kural tabanlı güvenlik doğrulayıcısı (mesafe, irtifa, hız, uçuş durumu) ve çalıştırıcı
- `veri_uret.py` — Şablon + serbest sözcük sırası + harf gürültüsü ile veri üreteci
- `model_komut.py` — Sıfırdan eğitilmiş harf bazlı Encoder-Decoder Transformer + güven puanı
- `ses_test.py` — `ffmpeg` (16 kHz) kayıt ve çevrimdışı Whisper arayüzü
- `sesli_ucus.py` — Sesli onaylı uçtan uca ana program
- `olcum.py` / `esik_test.py` — Doğruluk, yanlış kabul, gecikme, RAM ve güven eşiği deneyleri

## Çalıştırma
1. ArduPilot SITL simülatörünü başlatın: `cd ~/ardupilot/ArduCopter && sim_vehicle.py --console --map`
2. Ayrı bir terminalde ana programı çalıştırın: `cd ~/turkce-sesli-iha && python sesli_ucus.py`
