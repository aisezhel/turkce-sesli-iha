import json
import re
import time
import wave
import numpy as np
import onnxruntime as ort

_BIR = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9}
_ON = {"on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50, "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90}
_EKLI_SAYI = {
    "bire": 1, "ikiye": 2, "üçe": 3, "dörde": 4, "beşe": 5,
    "altıya": 6, "yediye": 7, "sekize": 8, "dokuza": 9, "ona": 10,
}
_BIRIM = {"metre", "metreye", "metrelik", "m", "derece", "saniye", "saniyede", "kadar", "buçuk"}

# --- ONNX 8-bit Modellerini Yükle (PyTorch ve Transformers YOK — Saf NumPy + ONNX!) ---
_sozluk = json.load(open("sozluk.json", encoding="utf-8"))
_h2i = {h: i for i, h in enumerate(_sozluk)}
_i2h = {i: h for h, i in _h2i.items()}
_oturum_b = ort.InferenceSession("komut_modeli_int8.onnx", providers=["CPUExecutionProvider"])

SINIFLAR_C = json.load(open("siniflar.json", encoding="utf-8"))
_oturum_c = ort.InferenceSession("model_c_int8.onnx", providers=["CPUExecutionProvider"])


def _slaney_mel_filtre(sr=16000, n_fft=400, n_mels=80):
    """OpenAI Whisper ile birebir uyumlu Slaney 80-band Mel filtre bankası (saf NumPy)."""
    f_sp = 200.0 / 3.0
    min_log_hz, min_log_mel = 1000.0, 15.0
    logstep = np.log(6.4) / 27.0

    def hz_to_mel(hz):
        hz = np.asarray(hz, dtype=np.float64)
        return np.where(hz >= min_log_hz, min_log_mel + np.log(np.maximum(hz, 1e-9) / min_log_hz) / logstep, hz / f_sp)

    def mel_to_hz(mel):
        mel = np.asarray(mel, dtype=np.float64)
        return np.where(mel >= min_log_mel, min_log_hz * np.exp(logstep * (mel - min_log_mel)), f_sp * mel)

    fftfreqs = np.linspace(0, sr / 2.0, n_fft // 2 + 1)
    mel_f = mel_to_hz(np.linspace(hz_to_mel(0.0), hz_to_mel(sr / 2.0), n_mels + 2))
    fdiff = np.diff(mel_f)
    ramps = mel_f[:, None] - fftfreqs[None, :]
    w = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float64)
    for i in range(n_mels):
        lower = -ramps[i] / fdiff[i]
        upper = ramps[i + 2] / fdiff[i + 1]
        w[i] = np.maximum(0.0, np.minimum(lower, upper))
    enorm = 2.0 / (mel_f[2:n_mels + 2] - mel_f[:n_mels])
    return (w * enorm[:, None]).astype(np.float32)


_MEL_FILTRE = _slaney_mel_filtre()
_HANN = (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(400) / 400.0)).astype(np.float32)


def whisper_mel_numpy(ses):
    """16 kHz float32 sesi (1, 80, 3000) Whisper log-mel spektrogramına çevirir (saf NumPy)."""
    n_ornek = 480000  # 30 sn
    if len(ses) > n_ornek:
        ses = ses[:n_ornek]
    else:
        ses = np.pad(ses, (0, n_ornek - len(ses)))
    padli = np.pad(ses, (200, 200), mode="reflect")
    # 3000 çerçeve (hop=160, pencere=400)
    indeksler = np.arange(400)[None, :] + np.arange(3000)[:, None] * 160
    cerceveler = padli[indeksler] * _HANN[None, :]
    stft = np.fft.rfft(cerceveler, n=400, axis=1)
    guc = (stft.real ** 2 + stft.imag ** 2).T  # (201, 3000)
    mel = _MEL_FILTRE @ guc
    log_spec = np.log10(np.maximum(mel, 1e-10))
    log_spec = np.maximum(log_spec, log_spec.max() - 8.0)
    log_spec = (log_spec + 4.0) / 4.0
    return log_spec[None, :, :].astype(np.float32)


def duzelt(metin):
    """Türkçe küçük harf + noktalama temizliği + Türkçe Sayı Normalizer."""
    m = metin.replace("İ", "i").replace("I", "ı").lower()
    m = re.sub(r"(?<!\d)\.(?!\d)|[^\w\s.]", " ", m)
    kelimeler = m.split()
    hiz_baglami = any(k.startswith("hız") for k in kelimeler)
    cikti, i = [], 0
    while i < len(kelimeler):
        k = kelimeler[i]
        if hiz_baglami and k in _EKLI_SAYI:
            cikti.append(str(_EKLI_SAYI[k])); i += 1; continue
        if k == "bir" and (i + 1 >= len(kelimeler) or kelimeler[i + 1] not in _BIRIM):
            cikti.append(k); i += 1; continue
        if k in _BIR or k in _ON or k == "yüz":
            toplam, aktif, j = 0, 0, i
            while j < len(kelimeler):
                w = kelimeler[j]
                if w == "yüz":
                    toplam += (aktif if aktif else 1) * 100; aktif = 0; j += 1
                elif w in _ON:
                    aktif += _ON[w]; j += 1
                elif w in _BIR:
                    aktif += _BIR[w]; j += 1
                else:
                    break
            toplam += aktif
            if j < len(kelimeler) and kelimeler[j] == "buçuk":
                j += 1
            cikti.append(str(toplam))
            i = j
        else:
            cikti.append(k); i += 1
    sonuc = " ".join(cikti).strip()
    # Kibar / günlük Türkçe konuşma ve eşanlamlı sadeleştirme
    sonuc = re.sub(r"\b(lütfen|lutfen|acaba|bir\s+zahmet|hemen|şimdi|simdi)\b", " ", sonuc)
    sonuc = re.sub(r"\b(gider|gidebilir)\s+(misin|misiniz|mi)\b|\b(gitsene|gidiver|hareket\s+et)\b", "git", sonuc)
    sonuc = re.sub(r"\b(ilerler|ilerleyebilir)\s+(misin|misiniz|mi)\b", "ilerle", sonuc)
    sonuc = re.sub(r"\b(kalkar|kalkabilir|havalanır|havalanabilir)\s+(mısın|mısınız|misin|misiniz|mı|mi)\b", "kalk", sonuc)
    sonuc = re.sub(r"\b(döner|dönebilir|çevirir|çevirebilir)\s+(misin|misiniz|mi)\b", "dön", sonuc)
    sonuc = re.sub(r"\b(iner|inebilir)\s+(misin|misiniz|mi)\b", "in", sonuc)
    sonuc = re.sub(r"\b(yükselir|yükselebilir|çıkabilir)\s+(misin|misiniz|mi)\b", "yüksel", sonuc)
    sonuc = re.sub(r"\b(alçalır|alçalabilir)\s+(mısın|mısınız|misin|misiniz)\b", "alçal", sonuc)
    sonuc = re.sub(r"\b(yapar|yapabilir)\s+(mısın|mısınız|misin|misiniz)\b", "yap", sonuc)
    sonuc = re.sub(r"\b(sürati|süratini|sürat|surati|surat)\b", "hızı", sonuc)
    sonuc = re.sub(r"\bdaha\s+yavaş(?:\s+git)?\b", "yavaşla", sonuc)
    sonuc = re.sub(r"\bdaha\s+hızlı(?:\s+git)?\b", "hızlan", sonuc)
    sonuc = re.sub(r"\b(evine|merkeze|yuvasına)\s+(dön|don)\b", "eve dön", sonuc)
    sonuc = re.sub(r"\b(havada\s+kal|asılı\s+kal|kıpırdama|yerinde\s+kal)\b", "bekle", sonuc)
    sonuc = re.sub(r"\b(tam\s+tur|tam\s+daire)\b", "360 derece", sonuc)
    sonuc = re.sub(r"\b(düz|duz|öne|one)\s+(git|ilerle|uç|uc)\b", r"ileri \2", sonuc)
    sonuc = re.sub(r"\s+", " ", sonuc).strip()
    if re.fullmatch(r"(?:yüzünü\s+|yuzunu\s+)?(sağa|sağ|sag|saga)\s+(dön|don|çevir|cevir)", sonuc):
        sonuc = "90 derece sağa dön"
    elif re.fullmatch(r"(?:yüzünü\s+|yuzunu\s+)?(sola|sol)\s+(dön|don|çevir|cevir)", sonuc):
        sonuc = "90 derece sola dön"
    if hiz_baglami or "hızı" in sonuc or "hız" in sonuc:
        sonuc = re.sub(
            r"\b(hızı|hızını|hız)\s+(\d+)(?:\s+(?:a|e|ya|ye))?\s+(çıkar|çıkart|düşür|indir|ayarla|getir)\b",
            r"\1 \2 yap",
            sonuc,
        )
    return sonuc


def _softmax(x):
    e = np.exp(x - np.max(x))
    return e / e.sum()


def _sayisal_sadakat_duzelt(norm_girdi, ham_cikti):
    """
    Nöral-Sembolik Sayısal ve Yön Sadakati Koruması:
    1) Eğitimde geçmeyen sayılarda (örn. '37 derece sağa dön' -> 'don sag 3') basamak kaybını önler.
    2) Yön belirtilmeyen '10 metre git' komutunun 'git geri 10' yerine 'git ileri 10' olmasını güvenceye alır.
    """
    sayilar = re.findall(r"\b\d+\b", norm_girdi)
    t = ham_cikti.split()
    if not t:
        return ham_cikti
    e = t[0]
    if len(sayilar) == 1:
        hedef_sayi = sayilar[0]
        if e in ("kalk", "yuksel", "alcal", "hiz") and len(t) == 2 and t[1].isdigit():
            t[1] = hedef_sayi
        elif e in ("git", "don") and len(t) == 3 and t[2].isdigit():
            t[2] = hedef_sayi

    if e == "git" and len(t) >= 2:
        if re.search(r"\b(geri|geriye|arka|arkaya)\b", norm_girdi):
            t[1] = "geri"
        elif re.search(r"\b(sağ|sağa|sag|saga)\b", norm_girdi):
            t[1] = "sag"
        elif re.search(r"\b(sol|sola)\b", norm_girdi):
            t[1] = "sol"
        else:
            t[1] = "ileri"
    elif e == "don" and len(t) >= 2:
        if len(t) == 2:
            t.append("180" if re.search(r"\b(ters|tersine|geri|arkana|arkaya)\b", norm_girdi) else "90")
        if re.search(r"\b(sol|sola)\b", norm_girdi):
            t[1] = "sol"
        elif re.search(r"\b(sağ|sağa|sag|saga)\b", norm_girdi):
            t[1] = "sag"
        if not sayilar:
            if re.search(r"\b(ters|tersine|geri|arkana|arkaya)\b", norm_girdi):
                t[2] = "180"
            elif re.search(r"\b(sağa|sağ|sag|saga|sola|sol)\b", norm_girdi):
                t[2] = "90"

    return " ".join(t)


def tahmin_guvenli(cumle):
    """Model B1 (1.69 MB ONNX INT8) ile (komut_metni, guven, sure_ms) döner."""
    t0 = time.perf_counter()
    norm = duzelt(cumle)
    kodlar = [_h2i.get(h, 3) for h in norm][:64] or [3]
    src = np.zeros((1, 64), dtype=np.int64)
    src[0, :len(kodlar)] = kodlar

    tgt = np.zeros((1, 25), dtype=np.int64)
    tgt[0, 0] = 1
    sonuc, guvenler = [], []
    for adim in range(24):
        logits = _oturum_b.run(None, {"src": src, "tgt": tgt})[0][0, adim]
        olasilik = _softmax(logits)
        sonraki = int(np.argmax(olasilik))
        guvenler.append(float(olasilik[sonraki]))
        if sonraki == 2:
            break
        tgt[0, adim + 1] = sonraki
        if sonraki > 3:
            sonuc.append(_i2h[sonraki])
    ms = (time.perf_counter() - t0) * 1000
    guven = min(guvenler) if guvenler else 0.0
    ham = _sayisal_sadakat_duzelt(norm, "".join(sonuc))
    return ham, guven, ms


def ses_tahmin_c_dizi(ses):
    """Bellekteki 16 kHz float32 ses dizisinden doğrudan Model C ONNX INT8 tahmini (sıfır disk I/O)."""
    t0 = time.perf_counter()
    x = whisper_mel_numpy(np.asarray(ses, dtype=np.float32))
    logits = _oturum_c.run(None, {"input_features": x})[0][0]
    olasilik = _softmax(logits)
    idx = int(np.argmax(olasilik))
    ms = (time.perf_counter() - t0) * 1000
    return SINIFLAR_C[idx], float(olasilik[idx]), ms


def ses_tahmin_c(dosya):
    """Model C v2 (9.67 MB ONNX INT8) ile doğrudan .wav'dan (sinif, guven, sure_ms) döner."""
    t0 = time.perf_counter()
    with wave.open(dosya, "rb") as w:
        ham = w.readframes(w.getnframes())
    ses = np.frombuffer(ham, dtype=np.int16).astype(np.float32) / 32768.0
    sinif, guven, _ = ses_tahmin_c_dizi(ses)
    ms = (time.perf_counter() - t0) * 1000
    return sinif, guven, ms


def ayristir(cikti):
    """Model çıktısını sözlüğe çevirir. (komut, eksik_alan) döner."""
    t = cikti.split()
    if not t:
        return None, None
    e = t[0]

    if e in ("in", "eve_don", "bekle"):
        return ({"eylem": e}, None) if len(t) == 1 else (None, None)
    if e == "git":
        if len(t) not in (2, 3) or t[1] not in ("ileri", "geri", "sag", "sol"):
            return None, None
        komut = {"eylem": "git", "yon": t[1]}
        sayi = t[2] if len(t) == 3 else None
        alan = "mesafe"
    elif e in ("yuksel", "alcal"):
        if len(t) not in (1, 2):
            return None, None
        komut = {"eylem": e}
        sayi = t[1] if len(t) == 2 else None
        alan = "mesafe"
    elif e == "kalk":
        if len(t) not in (1, 2):
            return None, None
        komut = {"eylem": "kalk"}
        sayi = t[1] if len(t) == 2 else None
        alan = "irtifa"
    elif e == "don":
        if len(t) != 3 or t[1] not in ("sag", "sol") or not t[2].isdigit():
            return None, None
        return {"eylem": "don", "yon": t[1], "aci": int(t[2])}, None
    elif e == "hiz":
        if len(t) != 2 or not t[1].isdigit():
            return None, None
        return {"eylem": "hiz", "deger": int(t[1])}, None
    else:
        return None, None

    if sayi is None:
        return komut, alan
    if not sayi.isdigit():
        return None, None
    komut[alan] = int(sayi)
    return komut, None


if __name__ == "__main__":
    import os, resource, sys
    print("PyTorch yüklü mü?      :", "torch" in sys.modules)
    print("Transformers yüklü mü? :", "transformers" in sys.modules)
    for c in ["on metre ileri git", "yüz metre yüksel", "güvenli bi şekilde yere otur", "bana kahve getir"]:
        h, g, ms = tahmin_guvenli(c)
        print(f"  {c:32s} -> {h:15s} (%{g*100:.1f}, {ms:.1f} ms)")
    if os.path.exists("komut.wav"):
        s, g, ms = ses_tahmin_c("komut.wav")
        print(f"  [Model C ses testi] komut.wav -> {s} (%{g*100:.1f}, {ms:.0f} ms)")
    ram = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    print(f"Saf ONNX+NumPy Canlı Motor Tepe RAM : {ram:.1f} MB")
