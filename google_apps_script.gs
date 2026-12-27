// Google Apps Script — Türkçe İHA Ses Verisi Karantina Alıcısı ve Otomatik Senkron API (v2)
// Kurulum / Güncelleme:
//   1) script.google.com -> Mevcut projeni aç -> Bu kodla değiştir
//   2) SENKRON_ANAHTARI değerine WSL'de 'python drive_senkron.py --kur' çıktısındaki gizli anahtarı yapıştır
//   3) Dağıt (Deploy) -> Dağıtımları yönet -> Kalem ikonu -> Sürüm: "Yeni sürüm" -> Dağıt
//   (Mevcut web uygulaması URL'si aynı kalır, ses_toplama.html değişmez.)

const KLASOR_ADI = "IHA_Karantina_Sesler";
const MAKS_BASE64_BOYUT = 16000000; // ~12 MB ZIP üst sınırı (spam/saldırı koruması)
const DAVET_KODU = "";              // İsteğe bağlı gönüllü davet kodu (boşsa herkese açık)
const SENKRON_ANAHTARI = "BURAYA_GIZLI_ANAHTARINIZI_YAZIN";

function _klasorGetir(ad) {
  const it = DriveApp.getFoldersByName(ad);
  return it.hasNext() ? it.next() : DriveApp.createFolder(ad);
}

function _anahtarGecerliMi(anahtar) {
  return (
    SENKRON_ANAHTARI &&
    SENKRON_ANAHTARI !== "BURAYA_GIZLI_ANAHTARINIZI_YAZIN" &&
    String(anahtar || "") === SENKRON_ANAHTARI
  );
}

function _klasordekiDosyayiBul(klasor, dosyaId) {
  const it = klasor.getFiles();
  while (it.hasNext()) {
    const f = it.next();
    if (f.getId() === dosyaId) return f;
  }
  return null;
}

function doGet(e) {
  try {
    const p = (e && e.parameter) || {};
    const aksiyon = String(p.aksiyon || "");

    if (!aksiyon) {
      return _yanit({ ok: true, servis: "IHA Ses Karantina Alicisi v2" });
    }

    if (!_anahtarGecerliMi(p.anahtar)) {
      return _yanit({ ok: false, hata: "Yetkisiz erisim." });
    }

    const klasor = _klasorGetir(KLASOR_ADI);

    if (aksiyon === "listele") {
      const dosyalar = [];
      const it = klasor.getFiles();
      while (it.hasNext()) {
        const f = it.next();
        if (f.isTrashed()) continue;
        const ad = f.getName();
        if (!ad.toLowerCase().endsWith(".zip")) continue;
        dosyalar.push({
          id: f.getId(),
          ad: ad,
          boyut: f.getSize(),
          tarih: f.getDateCreated().toISOString()
        });
      }
      dosyalar.sort(function (a, b) { return a.ad.localeCompare(b.ad); });
      return _yanit({ ok: true, klasor: KLASOR_ADI, dosyalar: dosyalar });
    }

    if (aksiyon === "indir") {
      const dosya = _klasordekiDosyayiBul(klasor, String(p.id || ""));
      if (!dosya) return _yanit({ ok: false, hata: "Dosya karantina klasorunde bulunamadi." });
      const b64 = Utilities.base64Encode(dosya.getBlob().getBytes());
      return _yanit({ ok: true, id: dosya.getId(), ad: dosya.getName(), zipBase64: b64 });
    }

    return _yanit({ ok: false, hata: "Gecersiz aksiyon." });
  } catch (err) {
    return _yanit({ ok: false, hata: String(err) });
  }
}

function doPost(e) {
  try {
    if (!e || !e.postData || !e.postData.contents) {
      return _yanit({ ok: false, hata: "Bos istek." });
    }
    const veri = JSON.parse(e.postData.contents);

    // Yönetici aksiyonu: İşlenen karantina paketini Drive çöp kutusuna taşı
    if (veri.aksiyon === "sil") {
      if (!_anahtarGecerliMi(veri.anahtar)) {
        return _yanit({ ok: false, hata: "Yetkisiz erisim." });
      }
      const klasor = _klasorGetir(KLASOR_ADI);
      const dosya = _klasordekiDosyayiBul(klasor, String(veri.id || ""));
      if (!dosya) return _yanit({ ok: false, hata: "Dosya bulunamadi." });
      dosya.setTrashed(true);
      return _yanit({ ok: true, silindi: dosya.getName(), id: dosya.getId() });
    }

    // Gönüllü yükleme aksiyonu (ses_toplama.html)
    if (DAVET_KODU && veri.davetKodu !== DAVET_KODU) {
      return _yanit({ ok: false, hata: "Gecersiz davet kodu." });
    }
    const b64 = String(veri.zipBase64 || "");
    if (!b64 || b64.length > MAKS_BASE64_BOYUT) {
      return _yanit({ ok: false, hata: "Dosya boyutu sinir disi." });
    }

    const temizAd = String(veri.konusmaci || "gonullu").replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 28) || "gonullu";
    const zaman = Utilities.formatDate(new Date(), "Europe/Istanbul", "yyyyMMdd_HHmmss");
    const dosyaAdi = temizAd + "_" + zaman + ".zip";

    const baytlar = Utilities.base64Decode(b64);
    const blob = Utilities.newBlob(baytlar, "application/zip", dosyaAdi);
    const klasor = _klasorGetir(KLASOR_ADI);
    const dosya = klasor.createFile(blob);

    return _yanit({
      ok: true,
      dosya: dosya.getName(),
      boyutKB: Math.round(baytlar.length / 1024),
      kayitSayisi: Number(veri.kayitSayisi || 0)
    });
  } catch (err) {
    return _yanit({ ok: false, hata: String(err) });
  }
}

function _yanit(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
