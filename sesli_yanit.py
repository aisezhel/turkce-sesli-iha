import json
import os
import shutil
import subprocess
import tempfile
import time
import wave

_YON_OKUNUS = {"ileri": "ileri", "geri": "geri", "sag": "sağa", "sol": "sola"}

_PIPER_BIN = os.path.expanduser("~/piper/piper")
_PIPER_ADAYLAR = [
    os.path.expanduser("~/piper/tr_TR-fettah-medium.onnx"),
    os.path.expanduser("~/piper/tr_TR-dfki-medium.onnx"),
    os.path.expanduser("~/piper/tr_TR-fahrettin-medium.onnx"),
]
_ESPEAK = shutil.which("espeak-ng") or shutil.which("espeak")
_PAPLAY = shutil.which("paplay")


def _piper_json_duzelt(json_yol):
    """Piper C++ ikilisinde çok karakterli fonem (orn. 'aI') hatasını otomatik temizler."""
    try:
        with open(json_yol, encoding="utf-8") as f:
            veri = json.load(f)
        harita = veri.get("phoneme_id_map")
        if isinstance(harita, dict) and any(len(k) != 1 for k in harita):
            veri["phoneme_id_map"] = {k: v for k, v in harita.items() if len(k) == 1}
            with open(json_yol, "w", encoding="utf-8") as f:
                json.dump(veri, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _wav_suresi(wav_yol):
    try:
        with wave.open(wav_yol, "rb") as w:
            return w.getnframes() / float(w.getframerate() or 22050)
    except Exception:
        return 0.0


def _piper_model_bul():
    if not os.path.isfile(_PIPER_BIN):
        return None
    for yol in _PIPER_ADAYLAR:
        json_yol = yol + ".json"
        if os.path.isfile(yol) and os.path.isfile(json_yol) and os.path.getsize(yol) > 1_000_000:
            _piper_json_duzelt(json_yol)
            return yol
    return None


def tts_motoru():
    m = _piper_model_bul()
    if m:
        return f"Piper Nöral ONNX ({os.path.basename(m)}, çevrimdışı)"
    if _ESPEAK:
        return "espeak-ng (çevrimdışı yedek)"
    return None


def tts_hazir_mi():
    """Sistemde çevrimdışı Türkçe TTS (Piper Nöral veya espeak-ng) kurulu mu kontrol eder."""
    return tts_motoru() is not None


def komutu_okunusa_cevir(komut):
    """Yapılandırılmış komut sözlüğünü doğal Türkçe kokpit anonsuna çevirir."""
    e = komut.get("eylem", "")
    if e == "kalk":
        return f"{komut.get('irtifa', 5)} metre kalkış"
    if e == "in":
        return "yere iniş"
    if e == "eve_don":
        return "başlangıca dönüş"
    if e == "bekle":
        return "havada bekleme"
    if e == "git":
        yon = _YON_OKUNUS.get(komut.get("yon", ""), komut.get("yon", ""))
        return f"{komut.get('mesafe', 0)} metre {yon} hareket"
    if e == "yuksel":
        return f"{komut.get('mesafe', 0)} metre yükselme"
    if e == "alcal":
        return f"{komut.get('mesafe', 0)} metre alçalma"
    if e == "don":
        yon = _YON_OKUNUS.get(komut.get("yon", ""), komut.get("yon", ""))
        return f"{komut.get('aci', 0)} derece {yon} dönüş"
    if e == "hiz":
        return f"hız {komut.get('deger', 0)} metre saniye"
    return str(e)


def plani_okunusa_cevir(adimlar):
    """Tekli veya zincirleme uçuş planını kısa Türkçe anonsa çevirir."""
    if len(adimlar) == 1:
        return komutu_okunusa_cevir(adimlar[0]["komut"])
    ozet = ", ".join(komutu_okunusa_cevir(a["komut"]) for a in adimlar[:4])
    ek = " ve devamı" if len(adimlar) > 4 else ""
    return f"{len(adimlar)} adımlı plan: {ozet}{ek}"


def konus(metin, aktif=True, hiz=160, yanki_bekle=0.35):
    """
    Çevrimdışı Türkçe sesli kokpit geri bildirimi:
    1) Piper Nöral ONNX (tr_TR-dfki-medium, akıcı kokpit temposu)
    2) Kurulu değilse espeak-ng yedek motoru
    PulseAudio tamponu bitip hoparlör yankısı sönene kadar bekler, böylece mikrofon
    drone'un kendi sesini asla komut veya onay sanmaz.
    """
    if not aktif or not metin:
        return False
    model = _piper_model_bul()
    if model and _PAPLAY:
        try:
            wav_yol = os.path.join(tempfile.gettempdir(), "iha_tts.wav")
            subprocess.run(
                [_PIPER_BIN, "-m", model, "--length_scale", "0.88", "-f", wav_yol],
                input=(metin + "\n").encode("utf-8"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=True,
            )
            sure = _wav_suresi(wav_yol)
            t0 = time.perf_counter()
            subprocess.run(
                [_PAPLAY, wav_yol],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
            gecen = time.perf_counter() - t0
            kalan = max(0.0, sure - gecen) + yanki_bekle
            if kalan > 0:
                time.sleep(kalan)
            return True
        except Exception:
            pass

    if _ESPEAK:
        try:
            if _PAPLAY:
                p1 = subprocess.Popen(
                    [_ESPEAK, "-v", "tr", "-s", str(hiz), "--stdout", metin],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                )
                p2 = subprocess.Popen(
                    [_PAPLAY],
                    stdin=p1.stdout,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                p1.stdout.close()
                p2.wait(timeout=12)
                p1.wait(timeout=5)
            else:
                subprocess.run(
                    [_ESPEAK, "-v", "tr", "-s", str(hiz), metin],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=12,
                    check=False,
                )
            if yanki_bekle > 0:
                time.sleep(yanki_bekle)
            return True
        except Exception:
            return False
    return False


if __name__ == "__main__":
    print(f"Aktif TTS Motoru : {tts_motoru() or 'YOK'}")
    print(f"Ses Çıkışı       : {_PAPLAY or 'Varsayılan'}")
    if not tts_hazir_mi():
        print("UYARI: Piper veya espeak-ng kurulu değil.")
    else:
        for mesaj in [
            "Kokpit sesli asistanı hazır.",
            "On metre kalkış. Onaylıyor musunuz?",
            "Güvenlik engeli. Elli metre coğrafi sınır aşılıyor.",
        ]:
            print("  [ANONS]", mesaj)
            konus(mesaj)
        print("Çevrimdışı Türkçe TTS doğrulaması tamamlandı.")
