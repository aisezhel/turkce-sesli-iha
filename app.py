import json
import math
import re
import time
import gradio as gr
import numpy as np
import onnxruntime as ort
from transformers import WhisperFeatureExtractor

# --- Sabitler ve Güvenlik Sınırları ---
MAX_MESAFE = 20
MAX_IRTIFA = 30
MIN_IRTIFA = 2
MIN_HIZ = 1
MAX_HIZ = 10
MAX_YARICAP = 50
GUVEN_ESIGI = 0.85

_BIR = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9}
_ON = {"on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50, "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90}
_BIRIM = {"metre", "metreye", "metrelik", "m", "derece", "saniye", "saniyede", "kadar", "buçuk"}

# --- ONNX 8-bit Modelleri Yükle (PyTorch gerektirmez!) ---
sozluk = json.load(open("sozluk.json", encoding="utf-8"))
h2i = {h: i for i, h in enumerate(sozluk)}
i2h = {i: h for h, i in h2i.items()}
oturum_b = ort.InferenceSession("komut_modeli_int8.onnx", providers=["CPUExecutionProvider"])

siniflar_c = json.load(open("siniflar.json", encoding="utf-8"))
oturum_c = ort.InferenceSession("model_c_int8.onnx", providers=["CPUExecutionProvider"])
extractor = WhisperFeatureExtractor.from_pretrained("openai/whisper-tiny")


def duzelt(metin):
    m = metin.replace("İ", "i").replace("I", "ı").lower()
    m = re.sub(r"[^\w\s.]", " ", m)
    kelimeler = m.split()
    cikti, i = [], 0
    while i < len(kelimeler):
        k = kelimeler[i]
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
    return " ".join(cikti).strip()


def softmax(x):
    e = np.exp(x - np.max(x))
    return e / e.sum()


def tahmin_b(cumle):
    t0 = time.perf_counter()
    norm = duzelt(cumle)
    kodlar = [h2i.get(h, 3) for h in norm][:64] or [3]
    src = np.zeros((1, 64), dtype=np.int64)
    src[0, :len(kodlar)] = kodlar

    tgt = np.zeros((1, 25), dtype=np.int64)
    tgt[0, 0] = 1
    sonuc, guvenler = [], []
    for adim in range(24):
        logits = oturum_b.run(None, {"src": src, "tgt": tgt})[0][0, adim]
        olasilik = softmax(logits)
        sonraki = int(np.argmax(olasilik))
        guvenler.append(float(olasilik[sonraki]))
        if sonraki == 2:
            break
        tgt[0, adim + 1] = sonraki
        if sonraki > 3:
            sonuc.append(i2h[sonraki])
    ms = (time.perf_counter() - t0) * 1000
    guven = min(guvenler) if guvenler else 0.0
    return norm, "".join(sonuc), guven, ms


def ayristir(cikti):
    t = cikti.split()
    if not t:
        return None, None
    e = t[0]
    if e in ("in", "eve_don", "bekle"):
        return ({"eylem": e}, None) if len(t) == 1 else (None, None)
    if e == "git":
        if len(t) not in (2, 3) or t[1] not in ("ileri", "geri", "sag", "sol"):
            return None, None
        k = {"eylem": "git", "yon": t[1]}
        if len(t) == 3 and t[2].isdigit():
            k["mesafe"] = int(t[2])
            return k, None
        return k, "mesafe"
    if e in ("yuksel", "alcal"):
        if len(t) not in (1, 2):
            return None, None
        k = {"eylem": e}
        if len(t) == 2 and t[1].isdigit():
            k["mesafe"] = int(t[1])
            return k, None
        return k, "mesafe"
    if e == "kalk":
        if len(t) not in (1, 2):
            return None, None
        k = {"eylem": "kalk"}
        if len(t) == 2 and t[1].isdigit():
            k["irtifa"] = int(t[1])
            return k, None
        return k, "irtifa"
    if e == "don" and len(t) == 3 and t[1] in ("sag", "sol") and t[2].isdigit():
        return {"eylem": "don", "yon": t[1], "aci": int(t[2])}, None
    if e == "hiz" and len(t) == 2 and t[1].isdigit():
        return {"eylem": "hiz", "deger": int(t[1])}, None
    return None, None


def dogrula(komut, yukseklik, mod, uzaklik):
    eylem = komut.get("eylem")
    if yukseklik >= 1 and mod != "GUIDED":
        return False, f"Pilot kontrolü devraldı (Mod: {mod}). Devam için GUIDED moda alın."
    if eylem in ("git", "yuksel", "alcal", "bekle", "eve_don", "in", "don", "hiz") and yukseklik < 1:
        return False, "Drone yerde — önce 'kalk' komutu verin."
    if eylem == "kalk" and yukseklik >= 1:
        return False, "Drone zaten havada."
    if eylem == "kalk":
        irt = komut.get("irtifa", 5)
        if not (MIN_IRTIFA <= irt <= MAX_IRTIFA):
            return False, f"Kalkış irtifası sınır dışı ({MIN_IRTIFA}–{MAX_IRTIFA} m)."
    if eylem == "git":
        m = komut.get("mesafe", 0)
        if not (0 < m <= MAX_MESAFE):
            return False, f"Mesafe sınır dışı (en fazla {MAX_MESAFE} m)."
        yeni_uzaklik = uzaklik + m if komut["yon"] == "ileri" else abs(uzaklik - m)
        if yeni_uzaklik > MAX_YARICAP:
            return False, f"Coğrafi sınır ({MAX_YARICAP} m Geofence) aşılır (hedef: {yeni_uzaklik:.0f} m)."
    if eylem in ("yuksel", "alcal"):
        m = komut.get("mesafe", 0)
        if not (0 < m <= MAX_MESAFE):
            return False, f"Mesafe sınır dışı (en fazla {MAX_MESAFE} m)."
        if eylem == "yuksel" and yukseklik + m > MAX_IRTIFA:
            return False, f"Maksimum irtifa ({MAX_IRTIFA} m) aşılır."
        if eylem == "alcal" and yukseklik - m < MIN_IRTIFA:
            return False, f"Minimum irtifa ({MIN_IRTIFA} m) altına iner."
    if eylem == "don" and not (0 < komut.get("aci", 0) <= 360):
        return False, "Açı sınır dışı (1–360°)."
    if eylem == "hiz" and not (MIN_HIZ <= komut.get("deger", 0) <= MAX_HIZ):
        return False, f"Hız sınır dışı ({MIN_HIZ}–{MAX_HIZ} m/s)."
    return True, "Tüm güvenlik kontrollerinden geçti — MAVLink mesajı gönderilmeye hazır."


def metin_calistir(cumle, yukseklik, uzaklik, mod):
    if not cumle or not cumle.strip():
        return "", "", "Lütfen bir Türkçe komut yazın."
    norm, ham, guven, ms = tahmin_b(cumle)
    komut, eksik = ayristir(ham)

    bilgi = f"Normalizer: '{norm}'\nModel B1 (1.69 MB ONNX INT8): '{ham}' | Güven: %{guven*100:.1f} | Süre: {ms:.1f} ms"

    if guven < GUVEN_ESIGI:
        return bilgi, "{}", f"🛑 REDDEDİLDİ (Düşük güven: %{guven*100:.1f} < %85)"
    if komut is None:
        return bilgi, '{"eylem": "reddet"}', "🛑 REDDEDİLDİ (Kapsam dışı / geçersiz komut)"
    if eksik:
        return bilgi, json.dumps(komut, ensure_ascii=False), f"⚠️ EKSİK PARAMETRE: Operatöre sesle 'Kaç metre?' sorulur ({eksik})."

    ok, sebep = dogrula(komut, yukseklik, mod, uzaklik)
    durum = f"✅ ONAYLANDI: {sebep}" if ok else f"🛑 GÜVENLİK ENGELLEDİ: {sebep}"
    return bilgi, json.dumps(komut, ensure_ascii=False, indent=2), durum


def ses_calistir(ses_girdisi):
    if ses_girdisi is None:
        return {}, "Lütfen mikrofona konuşun veya .wav dosyası yükleyin."
    sr, veri = ses_girdisi
    ses = veri.astype(np.float32)
    if ses.ndim > 1:
        ses = ses.mean(axis=1)
    maks = np.max(np.abs(ses))
    if maks > 1.0:
        ses = ses / (32768.0 if maks <= 32768.0 else maks)
    if sr != 16000:
        hedef_n = max(1, int(len(ses) * 16000 / sr))
        ses = np.interp(np.linspace(0, len(ses) - 1, hedef_n), np.arange(len(ses)), ses).astype(np.float32)

    t0 = time.perf_counter()
    x = extractor(ses, sampling_rate=16000, return_tensors="np").input_features
    logits = oturum_c.run(None, {"input_features": x})[0][0]
    olasilik = softmax(logits)
    ms = (time.perf_counter() - t0) * 1000

    skorlar = {siniflar_c[i]: float(olasilik[i]) for i in range(len(siniflar_c))}
    en_iyi = siniflar_c[int(np.argmax(olasilik))]
    en_g = float(np.max(olasilik))
    fast = "⚡ ACİL HIZLI YOL AKTİF!" if (en_iyi in ("in", "bekle", "eve_don") and en_g >= 0.88) else "Normal / Onay Akışı"
    return skorlar, f"Tahmin: '{en_iyi}' (%{en_g*100:.1f}) | Süre: {ms:.0f} ms (ONNX 8-bit) | {fast}"


with gr.Blocks(title="Türkçe Sesli Komutla İHA Kontrolü") as demo:
    gr.Markdown(
        "# 🚁 Küçük Transformer Modelleriyle Türkçe Sesli Komutla İHA Kontrolü\n"
        "**PyTorch olmadan saf ONNX 8-bit (`Model B1: 1.69 MB`, `Model C v2: 9.67 MB`)** üzerinde çalışan canlı demo. "
        "Kod deposu: [github.com/muratcantiken/turkce-sesli-iha](https://github.com/muratcantiken/turkce-sesli-iha)"
    )

    with gr.Tab("💬 Metin Komutu + Güvenlik Simülatörü (Model B1)"):
        with gr.Row():
            with gr.Column():
                girdi = gr.Textbox(label="Türkçe İHA Komutu", placeholder="Örn: on metre ileri git")
                yuk = gr.Slider(0, 30, value=10, step=1, label="Drone Mevcut Yüksekliği (m)")
                uzk = gr.Slider(0, 50, value=10, step=1, label="Merkeze Uzaklık — Geofence Testi (m)")
                mod = gr.Radio(["GUIDED", "LOITER", "RTL", "LAND"], value="GUIDED", label="Uçuş Modu (Pilot Devralma Testi)")
                btn = gr.Button("Komutu Test Et", variant="primary")
            with gr.Column():
                out_bilgi = gr.Textbox(label="Model B1 Çıktısı & Hız", lines=3)
                out_json = gr.Code(label="Yapılandırılmış MAVLink Komutu (JSON)", language="json")
                out_guvenlik = gr.Textbox(label="Güvenlik Doğrulayıcısı Kararı", lines=2)

        btn.click(metin_calistir, [girdi, yuk, uzk, mod], [out_bilgi, out_json, out_guvenlik])
        gr.Examples(
            examples=[
                ["on metre ileri git", 10, 10, "GUIDED"],
                ["yüz metre yüksel", 10, 10, "GUIDED"],
                ["yirmi metre ileri git", 10, 40, "GUIDED"],
                ["beş metre sağa git", 10, 10, "LOITER"],
                ["güvenli bi şekilde yere otur", 10, 10, "GUIDED"],
                ["bana kahve getir", 10, 10, "GUIDED"],
                ["doksan derece sağa dön", 10, 10, "GUIDED"],
                ["kalk on metre", 0, 0, "GUIDED"],
            ],
            inputs=[girdi, yuk, uzk, mod],
        )

    with gr.Tab("🎙️ Doğrudan Sesten Komuta (Model C v2 — ~200 ms)"):
        gr.Markdown("Ara metin üretmeden doğrudan ses dalgasından komut tahmin eden **8.26M (9.67 MB ONNX 8-bit)** gürültüye dayanıklı tek model.")
        ses_in = gr.Audio(sources=["microphone", "upload"], type="numpy", label="Mikrofonla Konuş (1–3 sn) veya .wav Yükle")
        ses_btn = gr.Button("Sesi Çözümle (Model C)", variant="primary")
        out_label = gr.Label(num_top_classes=3, label="En Olası 3 Komut")
        out_ozet = gr.Textbox(label="Süre & Hızlı Yol Durumu")
        ses_btn.click(ses_calistir, [ses_in], [out_label, out_ozet])

if __name__ == "__main__":
    demo.launch()
