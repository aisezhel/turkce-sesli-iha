"""
v5.1 — Havada Anlık Sesli Acil Kesme (Mid-Flight Voice Barge-In Interrupt, acil_kesici.py).

Drone çok adımlı zincirleme bir görev, SAR alan taraması veya kargo taşıma rotası yürütürken
arka planda hafif bir iş parçacığı yalnızca Model C (9.67 MB ONNX INT8, sıfır disk I/O) ile
acil komutları ('bekle', 'eve_don', 'in') dinler.

Yüksek güven (>= 0.90) ile acil komut yakalandığında threading.Event (kesme_olayi) anında
tetiklenir ve kapalı döngü uçuş beklemesi (ucus.py) milisaniyeler içinde kesilerek güvenli
duruma geçilir.
"""

import threading
import time
import numpy as np

from onnx_motor import ses_tahmin_c_dizi

ACIL_SINIFLAR = ("bekle", "eve_don", "in")


class AcilSesKesici:
    """Görev uçuşu sırasında arka planda acil sesli komutları (bekle / eve_don / in) izler."""

    def __init__(self, aktif=True, guven_esigi=0.90, rms_esigi=0.028, pencere_sn=1.2, sr=16000):
        self.aktif = bool(aktif)
        self.guven_esigi = float(guven_esigi)
        self.rms_esigi = float(rms_esigi)
        self.pencere_sn = float(pencere_sn)
        self.sr = int(sr)
        self.kesme_olayi = threading.Event()
        self._dur_olayi = threading.Event()
        self.tetiklenen_komut = None
        self.tetiklenen_guven = 0.0
        self.tetiklenme_ms = 0.0
        self._is_parcacigi = None

    def baslat(self):
        """Arka plan mikrofon izleyicisini başlatır (mikrofon yoksa güvenli biçimde pasif kalır)."""
        self.kesme_olayi.clear()
        self._dur_olayi.clear()
        self.tetiklenen_komut = None
        self.tetiklenen_guven = 0.0
        self.tetiklenme_ms = 0.0
        if not self.aktif:
            return False
        try:
            import sounddevice as sd  # noqa: F401
        except Exception:
            return False
        self._is_parcacigi = threading.Thread(target=self._dinleme_dongusu, daemon=True)
        self._is_parcacigi.start()
        return True

    def durdur(self):
        self._dur_olayi.set()
        if self._is_parcacigi is not None and self._is_parcacigi.is_alive():
            self._is_parcacigi.join(timeout=1.6)

    def simule_tetikle(self, komut, guven=0.97):
        """Mikrofonsuz test ve doğrulama için acil kesme olayını doğrudan tetikler."""
        if komut not in ACIL_SINIFLAR:
            return False
        t0 = time.perf_counter()
        self.tetiklenen_komut = komut
        self.tetiklenen_guven = float(guven)
        self.kesme_olayi.set()
        self.tetiklenme_ms = (time.perf_counter() - t0) * 1000.0
        return True

    def _dinleme_dongusu(self):
        import sounddevice as sd

        ornek_sayisi = int(self.sr * self.pencere_sn)
        while not self._dur_olayi.is_set() and not self.kesme_olayi.is_set():
            try:
                kayit = sd.rec(ornek_sayisi, samplerate=self.sr, channels=1, dtype="float32")
                # Kısa adımlarla bekle ki görev biterse çabuk çıkılsın
                t0 = time.time()
                while time.time() - t0 < self.pencere_sn:
                    if self._dur_olayi.is_set():
                        sd.stop()
                        return
                    time.sleep(0.08)
                sd.wait()
                ses = kayit.reshape(-1)
                rms = float(np.sqrt(np.mean(ses * ses) + 1e-12))
                if rms < self.rms_esigi:
                    continue
                sinif, guven, ms = ses_tahmin_c_dizi(ses)
                if sinif in ACIL_SINIFLAR and guven >= self.guven_esigi:
                    self.tetiklenen_komut = sinif
                    self.tetiklenen_guven = guven
                    self.tetiklenme_ms = ms
                    self.kesme_olayi.set()
                    return
            except Exception:
                return


if __name__ == "__main__":
    kesici = AcilSesKesici(aktif=False)
    kesici.simule_tetikle("eve_don", guven=0.98)
    print(
        f"Acil Ses Kesici Doğrulaması: tetiklendi={kesici.kesme_olayi.is_set()} "
        f"| komut={kesici.tetiklenen_komut} | güven=%{kesici.tetiklenen_guven*100:.1f} "
        f"| gecikme={kesici.tetiklenme_ms:.3f} ms"
    )
