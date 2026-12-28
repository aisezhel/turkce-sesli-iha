"""
v6.0 — Gerçek Çoklu ArduPilot SITL MAVLink Sürü Kontrolcüsü (suru_sitl.py).

Aynı anda 2 veya 3 adet bağımsız ArduCopter SITL örneğini (-I0: 5760, -I1: 5770, -I2: 5780)
farklı başlangıç koordinatlarıyla başlatır ve tek Türkçe komutla gerçek MAVLink üzerinden:
  - Eşzamanlı kalkış ('tüm sürü 10 metre kalk')
  - Dinamik V / Üçgen / Çizgi formasyonu (3B kule kaçınmalı, >= 3.5 m ayırmalı)
  - Bireysel çağrı kodu manevraları ('alfa 10 metre sağa git', 'bravo 90 derece sağa dön')
  - Güvenli eşzamanlı eve dönüş ve iniş ('tüm sürü eve dön')
yürütür.

Kullanım:
  python suru_sitl.py --demo --adet 3       # Otomatik 3 İHA canlı MAVLink doğrulaması
  python suru_sitl.py --adet 3              # Etkileşimli Türkçe sürü terminali
"""

import argparse
import concurrent.futures
import math
import os
import socket
import subprocess
import sys
import time
from pymavlink import mavutil

from ucus import baglan, yukseklik, konum, mevcut_mod, kalk, konuma_git, don, hiz_ayarla, in_, irtifa_bekle, hedef_konum_bekle, yere_inene_kadar_bekle
from suru_kontrol import suru_komut_ayristir, suru_gorev_paylastir, formasyon_hedefleri, suru_guvenli_rotalar, suru_carpisma_denetle
from komut import YASAKLI_BOLGELER, MAX_YARICAP, ENGEL_PAYI

SIM_SCRIPT = os.path.expanduser("~/ardupilot/Tools/autotest/sim_vehicle.py")
COPTER_DIR = os.path.expanduser("~/ardupilot/ArduCopter")

# CMAC başlangıç noktasına göre 7 m / 10 m güvenli yer ofsetleri (enlem ~111320 m/derece)
BAS_LAT, BAS_LON, BAS_ALT = -35.363262, 149.165237, 584.0
FILO_TANIM = [
    ("alfa", 0, 5760, 0.0, 0.0),
    ("bravo", 1, 5770, -7.0, -10.0),
    ("charlie", 2, 5780, -7.0, 10.0),
]


def _ofset_gps(kuzey_m, dogu_m):
    dlat = kuzey_m / 111320.0
    dlon = dogu_m / (111320.0 * math.cos(math.radians(BAS_LAT)))
    return f"{BAS_LAT + dlat:.7f},{BAS_LON + dlon:.7f},{BAS_ALT:.1f},0"


def _port_acik_mi(port):
    s = socket.socket()
    try:
        s.settimeout(0.4)
        s.connect(("127.0.0.1", port))
        s.close()
        return True
    except Exception:
        s.close()
        return False


class CokluSitlSuru:
    """2 veya 3 gerçek ArduPilot SITL örneğini tek MAVLink sürü arayüzünde yönetir."""

    def __init__(self, adet=3, speedup=5, engelsiz=False):
        self.adet = max(2, min(3, int(adet)))
        self.speedup = int(speedup)
        self.engeller = [] if engelsiz else list(YASAKLI_BOLGELER)
        self.surecler = []
        self.baglantilar = {}
        self.ofsetler = {}
        self.filo = FILO_TANIM[:self.adet]

    def baslat(self):
        subprocess.run(["pkill", "-9", "-f", "arducopter"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.8)

        print(f"=== {self.adet} İHA'LI GERÇEK ARDUPILOT SITL SÜRÜSÜ BAŞLATILIYOR (--speedup {self.speedup}) ===")
        for ad, inst, port, dx, dy in self.filo:
            ev_konum = _ofset_gps(dx, dy)
            log_f = open(f"/tmp/suru_sitl_{ad}.log", "w", encoding="utf-8")
            p = subprocess.Popen(
                [
                    sys.executable, SIM_SCRIPT, "-v", "ArduCopter",
                    "-I", str(inst), "--speedup", str(self.speedup),
                    "--no-rebuild", "--no-mavproxy",
                    f"--custom-location={ev_konum}",
                ],
                cwd=COPTER_DIR,
                stdout=log_f,
                stderr=subprocess.STDOUT,
                stdin=subprocess.PIPE,
            )
            self.surecler.append((p, log_f))
            self.ofsetler[ad] = (dx, dy)
            print(f"  [{ad.upper():7s}] Instance -I{inst} | TCP:{port} | Başlangıç NED=({dx}, {dy})")

        for ad, inst, port, _, _ in self.filo:
            hazir = False
            for _ in range(50):
                if _port_acik_mi(port):
                    hazir = True
                    break
                time.sleep(0.5)
            if not hazir:
                raise RuntimeError(f"{ad.upper()} TCP:{port} portu açılamadı.")

        time.sleep(2.5)
        for ad, _, port, _, _ in self.filo:
            self.baglantilar[ad] = baglan(adres=f"tcp:127.0.0.1:{port}")
            # Uzun uçuşta pil engeli olmaması için kapasiteyi artır
            b = self.baglantilar[ad]
            b.mav.param_set_send(b.target_system, b.target_component, b"BATT_CAPACITY", 999999.0, mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
            b.mav.param_set_send(b.target_system, b.target_component, b"BATT_FS_LOW_ACT", 0.0, mavutil.mavlink.MAV_PARAM_TYPE_REAL32)

        print("  EKF/GPS hazırlığı bekleniyor (5 sn)...")
        time.sleep(5.0)
        print("  Tüm SITL İHA'ları MAVLink ile bağlandı.\n")

    def kapat(self):
        for p, lf in self.surecler:
            try:
                p.terminate()
            except Exception:
                pass
            try:
                lf.close()
            except Exception:
                pass
        subprocess.run(["pkill", "-9", "-f", "arducopter"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def global_konumlar(self):
        """Her İHA'nın ortak (Alfa merkezli) NED koordinatını döner."""
        out = {}
        for ad, b in self.baglantilar.items():
            xy = konum(b) or (0.0, 0.0)
            ox, oy = self.ofsetler[ad]
            out[ad] = (round(xy[0] + ox, 2), round(xy[1] + oy, 2))
        return out

    def _tek_kalk(self, ad, irtifa):
        b = self.baglantilar[ad]
        kalk(b, irtifa, gercek_iha=False)
        return irtifa_bekle(b, irtifa, sure=35)

    def _tek_rota(self, ad, rota, irtifa):
        b = self.baglantilar[ad]
        ox, oy = self.ofsetler[ad]
        for gx, gy in rota:
            lx, ly = gx - ox, gy - oy
            konuma_git(b, lx, ly, irtifa)
            if not hedef_konum_bekle(b, lx, ly, tolerans=1.2, sure=35):
                return False
        return True

    def _tek_in(self, ad):
        b = self.baglantilar[ad]
        in_(b)
        return yere_inene_kadar_bekle(b, sure=45, yazdir=False)

    def komut_uygula(self, metin):
        adlar = list(self.baglantilar.keys())
        gorevler, hata = suru_gorev_paylastir(metin, filo=adlar)
        if hata:
            return False, hata
        if len(gorevler) > 1:
            mesajlar = []
            for g in gorevler:
                ok_g, msg_g = self._tek_gorev_uygula(g["hedefler"], g["gorev"])
                mesajlar.append(msg_g)
                if not ok_g:
                    return False, " · ".join(mesajlar)
            return True, " · ".join(mesajlar)
        if len(gorevler) == 1:
            return self._tek_gorev_uygula(gorevler[0]["hedefler"], gorevler[0]["gorev"])
        hedefler, icerik = suru_komut_ayristir(metin, filo=adlar)
        if not hedefler or icerik is None:
            return False, "Geçersiz sürü komutu."
        return self._tek_gorev_uygula(hedefler, icerik)

    def _tek_gorev_uygula(self, hedefler, icerik):
        adlar = list(self.baglantilar.keys())
        tip = icerik["tip"]
        k_metin = icerik.get("metin", "")

        if tip == "komut" and "kalk" in k_metin:
            import re
            s = re.search(r"\b(\d+)\b", k_metin)
            irt = int(s.group(1)) if s else 10
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(hedefler)) as ex:
                sonuclar = list(ex.map(lambda a: self._tek_kalk(a, irt), hedefler))
            return all(sonuclar), f"{', '.join(a.upper() for a in hedefler)} -> {irt} m kalkış ({sum(sonuclar)}/{len(hedefler)})"

        if tip == "komut" and ("in" in k_metin.split() or "eve dön" in k_metin or "eve don" in k_metin):
            mevcut = self.global_konumlar()
            if "eve" in k_metin:
                ev_hedef = {a: self.ofsetler[a] for a in hedefler}
                rotalar, _, _ = suru_guvenli_rotalar(mevcut, ev_hedef, irtifa=10.0, engeller=self.engeller)
                with concurrent.futures.ThreadPoolExecutor(max_workers=len(hedefler)) as ex:
                    list(ex.map(lambda a: self._tek_rota(a, rotalar[a]["rota"], 10.0), hedefler))
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(hedefler)) as ex:
                sonuclar = list(ex.map(self._tek_in, hedefler))
            return all(sonuclar), f"{', '.join(a.upper() for a in hedefler)} güvenle indi ({sum(sonuclar)}/{len(hedefler)})"

        if tip == "formasyon":
            mevcut = self.global_konumlar()
            lider_xy = mevcut[adlar[0]]
            hedef_xy = formasyon_hedefleri((lider_xy[0] + 10.0, lider_xy[1]), sekil=icerik["sekil"], aralik=7.0, filo=adlar)
            rotalar, guvenli, min_d = suru_guvenli_rotalar(mevcut, hedef_xy, irtifa=10.0, engeller=self.engeller)
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(adlar)) as ex:
                sonuclar = list(ex.map(lambda a: self._tek_rota(a, rotalar[a]["rota"], 10.0), adlar))
            son_konum = self.global_konumlar()
            ok_sep, gercek_min, _ = suru_carpisma_denetle(son_konum)
            return (all(sonuclar) and ok_sep), f"{icerik['sekil'].upper()} formasyonu tamamlandı | İHA-arası min mesafe: {gercek_min} m (güvenli={ok_sep})"

        if tip == "komut" and any(k in k_metin for k in ("hız", "hiz", "yavaşla", "yavasla", "hızlan", "hizlan")):
            import re
            s = re.search(r"\b(\d+)\b", k_metin)
            yeni_hiz = int(s.group(1)) if s else (2 if ("yavaş" in k_metin or "yavas" in k_metin) else 6)
            if not (1 <= yeni_hiz <= 10):
                return False, f"Hız sınır dışı (1-10 m/s): {yeni_hiz}"
            for a in hedefler:
                hiz_ayarla(self.baglantilar[a], yeni_hiz)
            return True, f"{', '.join(a.upper() for a in hedefler)} hızı {yeni_hiz} m/s yapıldı."

        if tip == "komut" and ("dön" in k_metin or "don" in k_metin):
            import re
            s = re.search(r"\b(\d+)\b", k_metin)
            if s:
                aci = int(s.group(1))
            elif any(w in k_metin for w in ("ters", "geri", "arkana", "arkaya")):
                aci = 180
            elif "tam tur" in k_metin:
                aci = 360
            else:
                aci = 90
            yon = "sol" if "sol" in k_metin else "sag"
            for a in hedefler:
                don(self.baglantilar[a], aci, yon)
            time.sleep(2.5)
            return True, f"{', '.join(a.upper() for a in hedefler)} {aci}° {yon} döndü."

        if tip == "komut":
            import re
            s = re.search(r"\b(\d+)\b", k_metin)
            mes = min(20.0, float(s.group(1))) if s else 10.0
            dx = -mes if "geri" in k_metin else (0.0 if ("sağ" in k_metin or "sol" in k_metin) else mes)
            dy = mes if "sağ" in k_metin else (-mes if "sol" in k_metin else 0.0)
            mevcut = self.global_konumlar()
            hedef_xy = {a: (mevcut[a][0] + dx, mevcut[a][1] + dy) for a in hedefler}
            rotalar, _, _ = suru_guvenli_rotalar(mevcut, hedef_xy, irtifa=10.0, engeller=self.engeller)
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(hedefler)) as ex:
                sonuclar = list(ex.map(lambda a: self._tek_rota(a, rotalar[a]["rota"], 10.0), hedefler))
            return all(sonuclar), f"{', '.join(a.upper() for a in hedefler)} 3B kaçınmalı hareket etti ({sum(sonuclar)}/{len(hedefler)})"

        return False, "Desteklenmeyen sürü komutu."


def demo_calistir(adet=3, speedup=5):
    suru = CokluSitlSuru(adet=adet, speedup=speedup)
    try:
        suru.baslat()
        adimlar = [
            "tüm sürü 10 metre kalk",
            "tüm sürü v formasyonu al",
            "alfa 90 derece sağa dön",
            "tüm sürü eve dön",
        ]
        gecen = 0
        for i, komut in enumerate(adimlar, 1):
            ok, mesaj = suru.komut_uygula(komut)
            kon = suru.global_konumlar()
            _, min_d, _ = suru_carpisma_denetle(kon)
            durum = "GECTI" if ok else "KALDI"
            if ok:
                gecen += 1
            print(f"  [{i}/{len(adimlar)} {durum}] '{komut}' -> {mesaj} | Konumlar={kon} | MinAyırma={min_d} m")
        print(f"\n=== GERÇEK ÇOKLU SITL MAVLINK SÜRÜ SONUCU: {gecen}/{len(adimlar)} ===")
        return gecen == len(adimlar)
    finally:
        suru.kapat()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Gerçek Çoklu ArduPilot SITL MAVLink Sürü Kontrolcüsü (v6.0)")
    p.add_argument("--adet", type=int, default=3, choices=[2, 3], help="Eşzamanlı SITL İHA sayısı (2 veya 3)")
    p.add_argument("--speedup", type=int, default=5, help="SITL hızlandırma katsayısı")
    p.add_argument("--engelsiz", action="store_true", help="3B yasaklı kuleleri devre dışı bırakır")
    p.add_argument("--demo", action="store_true", help="Otomatik 4 adımlı çoklu SITL sürü doğrulama uçuşu")
    args = p.parse_args()

    if args.demo:
        ok = demo_calistir(adet=args.adet, speedup=args.speedup)
        sys.exit(0 if ok else 1)

    suru = CokluSitlSuru(adet=args.adet, speedup=args.speedup, engelsiz=args.engelsiz)
    try:
        suru.baslat()
        print("Etkileşimli Çoklu SITL Sürü hazır (çıkış: 'q').")
        while True:
            cmd = input("\nSürü komutu > ").strip()
            if cmd.lower() in ("q", "çık", "cik"):
                break
            ok, msg = suru.komut_uygula(cmd)
            print("  Sonuç:", ("OK" if ok else "RED"), "|", msg, "| Konumlar:", suru.global_konumlar())
    finally:
        suru.kapat()
