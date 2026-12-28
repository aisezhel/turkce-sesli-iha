import argparse
import csv
import datetime
import json
import math
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pymavlink import mavutil

from ucus import ayar_yukle, baglan, kiskac_komutu
from komut import dogrula, hedef_xy_hesapla, MAX_YARICAP, ENGEL_PAYI, YASAKLI_BOLGELER
from engel import kacinma_rotasi_hesapla
from otonom_gorev import (
    otonom_komut_coz,
    alan_tarama_rotasi,
    cember_gozetleme_rotasi,
    hafiza_yukle,
    hafiza_kaydet_nokta,
    hafizadan_rota_hesapla,
)
from kargo_gorev import (
    kargo_komut_coz,
    kargo_gorev_planla,
    kargo_durumu_yukle,
    kargo_durum_guncelle,
    kargo_sifirla,
    tum_isaretleri_getir,
    ALCALMA_IRTIFASI,
)
from planlayici import zincir_coz, on_ucus_dogrula, cumleyi_bol
from sesli_ucus import kara_kutu_yaz, LOG_DOSYASI
from sesli_yanit import konus, plani_okunusa_cevir, tts_hazir_mi


class CanliIhaKopru:
    """ArduPilot SITL/Pixhawk ile tek soket üzerinden iş parçacığı güvenli canlı telemetri ve komut köprüsü."""

    def __init__(self, adres=None, baud=None, gercek_iha=False, pil_sinirsiz=False, engelsiz=False):
        self.ayar = ayar_yukle()
        self.adres = adres or self.ayar.get("baglanti", "tcp:127.0.0.1:5762")
        self.baud = baud or self.ayar.get("baud", 57600)
        self.gercek_iha = gercek_iha
        self.pil_sinirsiz = pil_sinirsiz and (not gercek_iha)
        self.otomatik_kacinma = self.ayar.get("otomatik_kacinma", True)
        self.tts_aktif = self.ayar.get("sesli_geribildirim", True) and tts_hazir_mi()
        self._tum_engeller = self.ayar.get("yasakli_bolgeler", YASAKLI_BOLGELER)
        self.engeller_aktif = not engelsiz
        self.engeller = list(self._tum_engeller) if self.engeller_aktif else []

        self.b = baglan(adres=self.adres, baud=self.baud)
        if self.pil_sinirsiz:
            # Reboot gerektirmeyen SITL uzun sunum pil ayarı (BATT_MONITOR=0 yerine kapasite artırma + failsafe kapatma)
            self.b.mav.param_set_send(self.b.target_system, self.b.target_component, b"BATT_CAPACITY", 999999.0, mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
            self.b.mav.param_set_send(self.b.target_system, self.b.target_component, b"BATT_FS_LOW_ACT", 0.0, mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
            self.b.mav.param_set_send(self.b.target_system, self.b.target_component, b"BATT_FS_CRT_ACT", 0.0, mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
        self.kilit = threading.Lock()
        self.ucus_kilidi = threading.Lock()
        self.durum = {
            "x": 0.0, "y": 0.0, "alt": 0.0, "yaw": 0.0,
            "mod": "STABILIZE", "armed": False,
            "bat_yuzde": None, "bat_volt": None,
            "gps_fix": 0, "gps_uydu": 0,
            "mesgul": False, "son_durum": "Sistem hazır.",
            "iz": [{"x": 0.0, "y": 0.0}],
            "plan_iz": [],
            "hayalet_iz": [],
            "kayitlar": [],
        }
        self._calisiyor = True
        self._okuyucu = threading.Thread(target=self._telemetri_dongusu, daemon=True)
        self._okuyucu.start()

    def _telemetri_dongusu(self):
        while self._calisiyor:
            try:
                m = self.b.recv_match(blocking=True, timeout=0.15)
                if m is None:
                    continue
                tip = m.get_type()
                with self.kilit:
                    if tip == "HEARTBEAT":
                        if m.type != mavutil.mavlink.MAV_TYPE_GCS and m.get_srcSystem() == self.b.target_system:
                            self.durum["mod"] = mavutil.mode_string_v10(m) or self.durum["mod"]
                            self.durum["armed"] = bool(m.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
                    elif tip == "GLOBAL_POSITION_INT":
                        self.durum["alt"] = round(m.relative_alt / 1000.0, 2)
                        self.durum["yaw"] = round(m.hdg / 100.0, 1)
                    elif tip == "LOCAL_POSITION_NED":
                        nx, ny = round(float(m.x), 2), round(float(m.y), 2)
                        self.durum["x"] = nx
                        self.durum["y"] = ny
                        son = self.durum["iz"][-1]
                        if math.hypot(nx - son["x"], ny - son["y"]) >= 0.4:
                            self.durum["iz"].append({"x": nx, "y": ny})
                            if len(self.durum["iz"]) > 350:
                                self.durum["iz"] = self.durum["iz"][-350:]
                    elif tip == "SYS_STATUS":
                        if m.battery_remaining >= 0:
                            self.durum["bat_yuzde"] = int(m.battery_remaining)
                        if m.voltage_battery > 0:
                            self.durum["bat_volt"] = round(m.voltage_battery / 1000.0, 2)
                    elif tip == "GPS_RAW_INT":
                        self.durum["gps_fix"] = int(m.fix_type)
                        self.durum["gps_uydu"] = int(m.satellites_visible)
            except Exception:
                time.sleep(0.05)

    def anlik_durum(self):
        with self.kilit:
            veri = dict(self.durum)
            veri["iz"] = list(self.durum["iz"])
            veri["plan_iz"] = list(self.durum["plan_iz"])
            veri["hayalet_iz"] = list(self.durum["hayalet_iz"])
            veri["kayitlar"] = list(self.durum["kayitlar"][-25:])
            veri["engeller"] = self.engeller
            veri["engeller_aktif"] = self.engeller_aktif
            veri["hafiza"] = tum_isaretleri_getir()
            kd = kargo_durumu_yukle()
            veri["kargolar"] = kd.get("kargolar", {})
            veri["tasinan_yuk"] = kd.get("tasinan_yuk")
            veri["otomatik_kacinma"] = self.otomatik_kacinma
            veri["tts_aktif"] = self.tts_aktif
            veri["gercek_iha"] = self.gercek_iha
            veri["baglanti"] = self.adres
            veri["max_yaricap"] = MAX_YARICAP
            veri["engel_payi"] = ENGEL_PAYI
            return veri

    def mod_degistir(self, yeni_mod):
        if yeni_mod not in ("GUIDED", "LOITER", "RTL", "LAND"):
            return False, "Geçersiz uçuş modu."
        self.b.set_mode(yeni_mod)
        with self.kilit:
            self.durum["son_durum"] = f"Pilot modu değiştirildi: {yeni_mod}"
            self.durum["hayalet_iz"] = []
            self.durum["plan_iz"] = []
        if yeni_mod in ("LOITER", "RTL", "LAND"):
            threading.Thread(target=konus, args=(f"Pilot devraldı. Mod {yeni_mod}.", self.tts_aktif, 160, 0.05), daemon=True).start()
        return True, f"Mod {yeni_mod} komutu gönderildi."

    def _bekle_kosul(self, kosul_fn, sure=30.0, guided_sart=True):
        t0 = time.time()
        while time.time() - t0 < sure:
            with self.kilit:
                d = dict(self.durum)
            if guided_sart and d["mod"] != "GUIDED":
                return False
            if kosul_fn(d):
                return True
            time.sleep(0.15)
        return False

    def _tek_adim_ucur(self, k):
        with self.kilit:
            d = dict(self.durum)
        e = k["eylem"]
        h = d["alt"]
        xy = (d["x"], d["y"])
        aci = d["yaw"]

        if e == "kalk":
            irtifa = float(k.get("irtifa", 5))
            if self.gercek_iha:
                if not d["armed"] or d["mod"] != "GUIDED":
                    return False, "Gerçek İHA kilidi: Önce pilot kumandasından arm ve GUIDED gerekir."
            else:
                self.b.set_mode("GUIDED")
                self._bekle_kosul(lambda s: s["mod"] == "GUIDED", sure=6.0, guided_sart=False)
                armed_ok = False
                t1 = time.time()
                while time.time() - t1 < 15.0:
                    self.b.arducopter_arm()
                    if self._bekle_kosul(lambda s: s["armed"], sure=0.8, guided_sart=False):
                        armed_ok = True
                        break
                if not armed_ok:
                    return False, "Motor arm edilemedi (EKF/GPS hazırlığı sürüyor olabilir, birkaç saniye sonra tekrar deneyin)."
            self.b.mav.command_long_send(
                self.b.target_system, self.b.target_component,
                mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, 0, irtifa)
            ok = self._bekle_kosul(lambda s: s["alt"] >= irtifa * 0.90, sure=40.0)
            return (True, "ONAYLANDI") if ok else (False, "Kalkış yarıda kesildi.")

        if e == "in":
            self.b.set_mode("LAND")
            self._bekle_kosul(lambda s: s["alt"] < 0.25, sure=60.0, guided_sart=False)
            return True, "ONAYLANDI"

        if e == "eve_don":
            if self.engeller and self.otomatik_kacinma and math.hypot(xy[0], xy[1]) > 1.5:
                rota, bilgi = kacinma_rotasi_hesapla(xy, (0.0, 0.0), h, self.engeller, MAX_YARICAP, ENGEL_PAYI)
                if rota and len(rota) > 1:
                    with self.kilit:
                        self.durum["plan_iz"] = [{"x": xy[0], "y": xy[1]}] + [{"x": p[0], "y": p[1]} for p in rota]
                        self.durum["son_durum"] = f"Güvenli dönüş: {bilgi}"
                    for wx, wy in rota:
                        self.b.mav.set_position_target_local_ned_send(
                            0, self.b.target_system, self.b.target_component,
                            mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                            float(wx), float(wy), -abs(float(h)), 0, 0, 0, 0, 0, 0, 0, 0)
                        if not self._bekle_kosul(lambda s, gx=wx, gy=wy: math.hypot(s["x"] - gx, s["y"] - gy) <= 1.0, sure=30.0):
                            return False, "Güvenli dönüş kesildi."
                    self.b.set_mode("LAND")
                    self._bekle_kosul(lambda s: s["alt"] < 0.25, sure=60.0, guided_sart=False)
                    return True, "ONAYLANDI"
            self.b.set_mode("RTL")
            self._bekle_kosul(lambda s: s["alt"] < 0.25, sure=90.0, guided_sart=False)
            return True, "ONAYLANDI"

        if e == "git":
            m, yon = k["mesafe"], k["yon"]
            hx, hy = hedef_xy_hesapla(xy, aci, yon, m)
            rota, bilgi = kacinma_rotasi_hesapla(xy, (hx, hy), h, self.engeller, MAX_YARICAP, ENGEL_PAYI)
            if rota and len(rota) > 1 and self.otomatik_kacinma:
                with self.kilit:
                    self.durum["plan_iz"] = [{"x": xy[0], "y": xy[1]}] + [{"x": p[0], "y": p[1]} for p in rota]
                    self.durum["son_durum"] = f"Engelden kaçınma etkin: {bilgi}"
                for wx, wy in rota:
                    self.b.mav.set_position_target_local_ned_send(
                        0, self.b.target_system, self.b.target_component,
                        mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                        float(wx), float(wy), -abs(float(h)), 0, 0, 0, 0, 0, 0, 0, 0)
                    if not self._bekle_kosul(lambda s, gx=wx, gy=wy: math.hypot(s["x"] - gx, s["y"] - gy) <= 0.9, sure=30.0):
                        return False, "Kaçınma uçuşu kesildi."
                return True, f"ONAYLANDI ({bilgi})"
            ileri = m if yon == "ileri" else (-m if yon == "geri" else 0)
            sag = m if yon == "sag" else (-m if yon == "sol" else 0)
            self.b.mav.set_position_target_local_ned_send(
                0, self.b.target_system, self.b.target_component,
                mavutil.mavlink.MAV_FRAME_BODY_OFFSET_NED, 0b0000111111111000,
                ileri, sag, 0, 0, 0, 0, 0, 0, 0, 0, 0)
            ok = self._bekle_kosul(lambda s: math.hypot(s["x"] - hx, s["y"] - hy) <= 0.8, sure=30.0)
            return (True, "ONAYLANDI") if ok else (False, "Öteleme kesildi.")

        if e in ("yuksel", "alcal"):
            delta = -k["mesafe"] if e == "yuksel" else k["mesafe"]
            hedef_h = h - delta
            self.b.mav.set_position_target_local_ned_send(
                0, self.b.target_system, self.b.target_component,
                mavutil.mavlink.MAV_FRAME_BODY_OFFSET_NED, 0b0000111111111000,
                0, 0, delta, 0, 0, 0, 0, 0, 0, 0, 0)
            ok = self._bekle_kosul(lambda s: abs(s["alt"] - hedef_h) <= 0.5, sure=25.0)
            return (True, "ONAYLANDI") if ok else (False, "İrtifa değişimi kesildi.")

        if e == "don":
            yon_kodu = 1 if k["yon"] == "sag" else -1
            hedef_aci = (aci + yon_kodu * k["aci"]) % 360.0
            self.b.mav.command_long_send(
                self.b.target_system, self.b.target_component,
                mavutil.mavlink.MAV_CMD_CONDITION_YAW, 0, k["aci"], 30, yon_kodu, 1, 0, 0, 0)
            ok = self._bekle_kosul(lambda s: abs((s["yaw"] - hedef_aci + 180) % 360 - 180) <= 8.0, sure=15.0)
            return (True, "ONAYLANDI") if ok else (False, "Dönüş kesildi.")

        if e == "hiz":
            self.b.mav.command_long_send(
                self.b.target_system, self.b.target_component,
                mavutil.mavlink.MAV_CMD_DO_CHANGE_SPEED, 0, 1, k["deger"], -1, 0, 0, 0, 0)
            time.sleep(0.4)
            return True, "ONAYLANDI"

        if e == "bekle":
            self.b.mav.set_position_target_local_ned_send(
                0, self.b.target_system, self.b.target_component,
                mavutil.mavlink.MAV_FRAME_BODY_OFFSET_NED, 0b0000111111111000,
                0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
            time.sleep(1.0)
            return True, "ONAYLANDI"

        return False, "Desteklenmeyen komut."

    def komut_gonder(self, metin):
        if not self.ucus_kilidi.acquire(blocking=False):
            return {"ok": False, "mesaj": "Önceki uçuş görevi hâlâ sürüyor."}

        try:
            parcalar = cumleyi_bol(metin)
            if len(parcalar) == 1:
                kargo_k = kargo_komut_coz(parcalar[0])
                if kargo_k is not None:
                    return self._kargo_gorev_baslat(metin, kargo_k)

                otonom = otonom_komut_coz(parcalar[0])
                if otonom is not None:
                    return self._otonom_gorev_baslat(metin, otonom)
            elif len(parcalar) > 1 and any(kargo_komut_coz(p) is not None or otonom_komut_coz(p) is not None for p in parcalar):
                return self._karma_gorev_baslat(metin, parcalar)

            adimlar, hata = zincir_coz(metin, guven_esigi=0.85)
            yol = "ZINCIR_ONNX" if len(adimlar) > 1 else "A+B_ONNX"
            toplam_ms = sum(a["ms"] for a in adimlar) if adimlar else 0.0

            if hata:
                son = adimlar[-1] if adimlar else {"ham": "-", "guven": 0.0}
                self._kayit_ekle(yol, metin, son["ham"], son["guven"], toplam_ms, hata, False)
                self.ucus_kilidi.release()
                return {"ok": False, "mesaj": hata, "adimlar": adimlar}

            with self.kilit:
                d = dict(self.durum)
                self.durum["hayalet_iz"] = []
                self.durum["plan_iz"] = []

            bat_kontrol = None if self.pil_sinirsiz else d["bat_yuzde"]
            ok, hata_no, sebep = on_ucus_dogrula(
                adimlar, d["alt"], mod=d["mod"], xy=(d["x"], d["y"]), aci_deg=d["yaw"],
                batarya_yuzde=bat_kontrol, gps_fix=d["gps_fix"], gps_uydu=d["gps_uydu"],
                gercek_iha=self.gercek_iha, motor_acik=d["armed"], engeller=self.engeller,
            )
            # Katı mod seçiliyse (otomatik_kacinma=False) engel çarpışmasını ayrıca denetle
            if ok and not self.otomatik_kacinma:
                sim_x, sim_y, sim_h, sim_aci = d["x"], d["y"], d["alt"], d["yaw"]
                sim_mod = d["mod"]
                for a in adimlar:
                    k_ok, k_sebep = dogrula(
                        a["komut"], sim_h, mod=sim_mod, xy=(sim_x, sim_y), aci_deg=sim_aci,
                        engeller=self.engeller, otomatik_kacinma=False,
                    )
                    if not k_ok:
                        ok, hata_no, sebep = False, a["no"], k_sebep
                        break
                    e = a["komut"]["eylem"]
                    if e == "kalk":
                        sim_h = a["komut"].get("irtifa", 5); sim_mod = "GUIDED"
                    elif e == "git":
                        sim_x, sim_y = hedef_xy_hesapla((sim_x, sim_y), sim_aci, a["komut"]["yon"], a["komut"]["mesafe"])
                    elif e == "don":
                        sim_aci = (sim_aci + (a["komut"]["aci"] if a["komut"]["yon"] == "sag" else -a["komut"]["aci"])) % 360.0

            if not ok:
                msg = f"ÖN-UÇUŞ REDDİ (Adım {hata_no}): {sebep}"
                # Hayalet rota çizimi için simüle noktaları hesapla
                hx, hy, haci = d["x"], d["y"], d["yaw"]
                hayalet = [{"x": hx, "y": hy}]
                for a in adimlar[:hata_no]:
                    if a["komut"]["eylem"] == "git":
                        hx, hy = hedef_xy_hesapla((hx, hy), haci, a["komut"]["yon"], a["komut"]["mesafe"])
                        hayalet.append({"x": round(hx, 2), "y": round(hy, 2)})
                    elif a["komut"]["eylem"] == "don":
                        haci = (haci + (a["komut"]["aci"] if a["komut"]["yon"] == "sag" else -a["komut"]["aci"])) % 360.0
                with self.kilit:
                    self.durum["hayalet_iz"] = hayalet if len(hayalet) > 1 else []
                    self.durum["son_durum"] = msg
                ozet_ham = " -> ".join(a["ham"] for a in adimlar)
                self._kayit_ekle(yol, metin, ozet_ham, min(a["guven"] for a in adimlar), toplam_ms, msg, False)
                threading.Thread(target=konus, args=(f"Güvenlik engeli. {sebep}", self.tts_aktif, 160, 0.05), daemon=True).start()
                self.ucus_kilidi.release()
                return {"ok": False, "mesaj": msg, "adimlar": adimlar}

            # Güvenli -> Arka planda uçur ki kokpit radarı canlı aksın
            def _ucur_is():
                try:
                    with self.kilit:
                        self.durum["mesgul"] = True
                        self.durum["son_durum"] = f"Uygulanıyor: {plani_okunusa_cevir(adimlar)}"
                    konus(f"{plani_okunusa_cevir(adimlar)}. Uygulanıyor.", aktif=self.tts_aktif, yanki_bekle=0.05)
                    tamam = True
                    for a in adimlar:
                        adim_ok, adim_sebep = self._tek_adim_ucur(a["komut"])
                        self._kayit_ekle(yol, a["metin"], a["ham"], a["guven"], a["ms"], adim_sebep, adim_ok)
                        if not adim_ok:
                            tamam = False
                            with self.kilit:
                                self.durum["son_durum"] = f"Durduruldu (Adım {a['no']}): {adim_sebep}"
                            break
                    if tamam:
                        with self.kilit:
                            self.durum["son_durum"] = f"Görev tamamlandı ({len(adimlar)}/{len(adimlar)} adım)."
                            self.durum["plan_iz"] = []
                        konus("Görev tamamlandı.", aktif=self.tts_aktif, yanki_bekle=0.05)
                finally:
                    with self.kilit:
                        self.durum["mesgul"] = False
                    self.ucus_kilidi.release()

            threading.Thread(target=_ucur_is, daemon=True).start()
            return {"ok": True, "mesaj": f"Plan onaylandı ({len(adimlar)} adım uygulanıyor).", "adimlar": adimlar}
        except Exception as e:
            if self.ucus_kilidi.locked():
                self.ucus_kilidi.release()
            return {"ok": False, "mesaj": str(e)}

    def _karma_gorev_baslat(self, metin, parcalar):
        """Standart uçuş + otonom SAR/işaret + fiziksel kargo komutlarını tek karma zincirde yürütür."""
        planli = []
        for idx, p in enumerate(parcalar, 1):
            kk = kargo_komut_coz(p)
            if kk is not None:
                if kk["eylem"] == "hata":
                    msg = f"Adım {idx}: {kk.get('sebep', 'Geçersiz kargo/hedef komutu.')}"
                    self._kayit_ekle("KARMA_ZINCIR", metin, "hata", 1.0, 1.0, msg, False)
                    self.ucus_kilidi.release()
                    return {"ok": False, "mesaj": msg}
                planli.append(("kargo", p, kk))
                continue
            ok_oto = otonom_komut_coz(p)
            if ok_oto is not None:
                planli.append(("otonom", p, ok_oto))
                continue
            ad, hata = zincir_coz(p, guven_esigi=0.85)
            if hata or not ad:
                msg = hata or f"Adım {idx} anlaşılamadı: '{p}'"
                self._kayit_ekle("KARMA_ZINCIR", metin, p, 0.0, 1.0, msg, False)
                self.ucus_kilidi.release()
                return {"ok": False, "mesaj": msg}
            for a in ad:
                if a.get("eksik"):
                    a["komut"][a["eksik"]] = 10 if a["komut"]["eylem"] == "kalk" else 5
                    a["eksik"] = None
                planli.append(("standart", a["metin"], a))

        def _karma_ucur():
            try:
                with self.kilit:
                    self.durum["mesgul"] = True
                    self.durum["son_durum"] = f"Karma görev başlıyor ({len(planli)} adım)..."
                konus(f"Karma görev başlıyor. {len(planli)} adım uygulanacak.", aktif=self.tts_aktif, yanki_bekle=0.05)
                tamam = True
                for idx, (tip, p_metin, veri) in enumerate(planli, 1):
                    with self.kilit:
                        d = dict(self.durum)
                        self.durum["son_durum"] = f"Karma adım {idx}/{len(planli)}: {p_metin}"
                    bat_k = None if self.pil_sinirsiz else d["bat_yuzde"]

                    if tip == "standart":
                        ok_d, seb_d = dogrula(
                            veri["komut"], d["alt"], mod=d["mod"], xy=(d["x"], d["y"]), aci_deg=d["yaw"],
                            batarya_yuzde=bat_k, gps_fix=d["gps_fix"], gps_uydu=d["gps_uydu"],
                            gercek_iha=self.gercek_iha, motor_acik=d["armed"], engeller=self.engeller,
                        )
                        if not ok_d:
                            self._kayit_ekle("KARMA_ZINCIR", p_metin, veri["ham"], veri["guven"], veri["ms"], seb_d, False)
                            with self.kilit:
                                self.durum["son_durum"] = f"Durduruldu (Adım {idx}): {seb_d}"
                            tamam = False
                            break
                        a_ok, a_seb = self._tek_adim_ucur(veri["komut"])
                        self._kayit_ekle("KARMA_ZINCIR", p_metin, veri["ham"], veri["guven"], veri["ms"], a_seb, a_ok)
                        if not a_ok:
                            tamam = False
                            break
                    elif tip == "otonom":
                        e = veri["eylem"]
                        if e == "nokta_kaydet":
                            anahtar, _ = hafiza_kaydet_nokta(veri["ad"], d["x"], d["y"], d["alt"])
                            self._kayit_ekle("KARMA_ZINCIR", p_metin, f"kaydet {anahtar}", 1.0, 1.0, "ONAYLANDI", True)
                            continue
                        if d["alt"] < 1.0 or d["mod"] != "GUIDED":
                            tamam = False
                            break
                        xy = (d["x"], d["y"])
                        if e == "alan_tara":
                            rota, ozet = alan_tarama_rotasi(xy, boyut=veri["boyut"], irtifa=d["alt"], engeller=self.engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)
                        elif e == "cember_tara":
                            rota, ozet = cember_gozetleme_rotasi(xy, yaricap=veri["yaricap"], irtifa=d["alt"], engeller=self.engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)
                        else:
                            rota, ozet = hafizadan_rota_hesapla(veri["ad"], xy, d["alt"], engeller=self.engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)
                        if not rota:
                            self._kayit_ekle("KARMA_ZINCIR", p_metin, e, 1.0, 1.0, ozet, False)
                            tamam = False
                            break
                        hedef_h = abs(float(d["alt"]))
                        for wx, wy in rota:
                            self.b.mav.set_position_target_local_ned_send(
                                0, self.b.target_system, self.b.target_component,
                                mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                                float(wx), float(wy), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                            if not self._bekle_kosul(lambda s, gx=wx, gy=wy: math.hypot(s["x"] - gx, s["y"] - gy) <= 1.1, sure=25.0):
                                tamam = False
                                break
                        self._kayit_ekle("KARMA_ZINCIR", p_metin, e, 1.0, 1.0, ozet if tamam else "KESILDI", tamam)
                        if not tamam:
                            break
                    elif tip == "kargo":
                        if veri["eylem"] == "isaret_birak":
                            anahtar, _ = hafiza_kaydet_nokta(veri["ad"], d["x"], d["y"], d["alt"])
                            self._kayit_ekle("KARMA_ZINCIR", p_metin, f"isaret {anahtar}", 1.0, 1.0, "ONAYLANDI", True)
                            continue
                        if d["alt"] < 1.0 or d["mod"] != "GUIDED":
                            tamam = False
                            break
                        durum_k = kargo_durumu_yukle()
                        ok_k, plan, ozet = kargo_gorev_planla(
                            veri, (d["x"], d["y"]), d["alt"], batarya_yuzde=bat_k,
                            engeller=self.engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI, durum=durum_k,
                        )
                        if not ok_k:
                            self._kayit_ekle("KARMA_ZINCIR", p_metin, veri["eylem"], 1.0, 1.0, ozet, False)
                            with self.kilit:
                                self.durum["son_durum"] = ozet
                            tamam = False
                            break
                        hedef_h = abs(float(d["alt"]))
                        if plan["eylem"] in ("kargo_al", "kargo_tasi"):
                            for wx, wy in plan["rota_al"]:
                                self.b.mav.set_position_target_local_ned_send(
                                    0, self.b.target_system, self.b.target_component,
                                    mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                                    float(wx), float(wy), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                                if not self._bekle_kosul(lambda s, gx=wx, gy=wy: math.hypot(s["x"] - gx, s["y"] - gy) <= 1.1, sure=25.0):
                                    tamam = False
                                    break
                            if tamam:
                                kx, ky = plan["kargo_bilgi"]["x"], plan["kargo_bilgi"]["y"]
                                self.b.mav.set_position_target_local_ned_send(
                                    0, self.b.target_system, self.b.target_component,
                                    mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                                    float(kx), float(ky), -ALCALMA_IRTIFASI, 0, 0, 0, 0, 0, 0, 0, 0)
                                self._bekle_kosul(lambda s: abs(s["alt"] - ALCALMA_IRTIFASI) <= 0.6, sure=15.0)
                                kiskac_komutu(self.b, tut=True)
                                time.sleep(0.5)
                                kargo_durum_guncelle(durum_k, "al", kargo_ad=plan["kargo"])
                                self.b.mav.set_position_target_local_ned_send(
                                    0, self.b.target_system, self.b.target_component,
                                    mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                                    float(kx), float(ky), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                                self._bekle_kosul(lambda s: abs(s["alt"] - hedef_h) <= 0.6, sure=15.0)
                        if tamam and plan["eylem"] in ("kargo_birak", "kargo_tasi"):
                            for wx, wy in plan["rota_birak"]:
                                self.b.mav.set_position_target_local_ned_send(
                                    0, self.b.target_system, self.b.target_component,
                                    mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                                    float(wx), float(wy), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                                if not self._bekle_kosul(lambda s, gx=wx, gy=wy: math.hypot(s["x"] - gx, s["y"] - gy) <= 1.1, sure=25.0):
                                    tamam = False
                                    break
                            if tamam:
                                hx, hy = plan["hedef_xy"]
                                self.b.mav.set_position_target_local_ned_send(
                                    0, self.b.target_system, self.b.target_component,
                                    mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                                    float(hx), float(hy), -ALCALMA_IRTIFASI, 0, 0, 0, 0, 0, 0, 0, 0)
                                self._bekle_kosul(lambda s: abs(s["alt"] - ALCALMA_IRTIFASI) <= 0.6, sure=15.0)
                                kiskac_komutu(self.b, tut=False)
                                time.sleep(0.5)
                                kargo_durum_guncelle(durum_k, "birak", yeni_xy=(hx, hy))
                                self.b.mav.set_position_target_local_ned_send(
                                    0, self.b.target_system, self.b.target_component,
                                    mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                                    float(hx), float(hy), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                                self._bekle_kosul(lambda s: abs(s["alt"] - hedef_h) <= 0.6, sure=15.0)
                        self._kayit_ekle("KARMA_ZINCIR", p_metin, veri["eylem"], 1.0, 1.0, ozet if tamam else "KESILDI", tamam)
                        if not tamam:
                            break
                if tamam:
                    with self.kilit:
                        self.durum["son_durum"] = f"Karma görev tamamlandı ({len(planli)}/{len(planli)} adım)."
                        self.durum["plan_iz"] = []
                    konus("Karma görev tamamlandı.", aktif=self.tts_aktif, yanki_bekle=0.05)
            finally:
                with self.kilit:
                    self.durum["mesgul"] = False
                self.ucus_kilidi.release()

        threading.Thread(target=_karma_ucur, daemon=True).start()
        return {"ok": True, "mesaj": f"Karma görev onaylandı ({len(planli)} adım uygulanıyor)."}

    def _otonom_gorev_baslat(self, metin, otonom):
        t0 = time.perf_counter()
        with self.kilit:
            d = dict(self.durum)
            self.durum["hayalet_iz"] = []
            self.durum["plan_iz"] = []

        e = otonom["eylem"]
        if e == "nokta_kaydet":
            anahtar, kayit = hafiza_kaydet_nokta(otonom["ad"], d["x"], d["y"], d["alt"])
            ms = (time.perf_counter() - t0) * 1000.0
            msg = f"Konum hafızaya kaydedildi: '{anahtar}' ({kayit['x']} m, {kayit['y']} m, {kayit['irtifa']} m)."
            with self.kilit:
                self.durum["son_durum"] = msg
            self._kayit_ekle("OTONOM_HAFIZA", metin, f"kaydet {anahtar}", 1.0, ms, "ONAYLANDI", True)
            threading.Thread(target=konus, args=(f"Konum {anahtar} olarak kaydedildi.", self.tts_aktif, 160, 0.05), daemon=True).start()
            self.ucus_kilidi.release()
            return {"ok": True, "mesaj": msg}

        if d["alt"] < 1.0:
            msg = "Otonom görev için önce drone'u kaldırın (örn. Kalk 10 m)."
            self._kayit_ekle("OTONOM_GOREV", metin, e, 1.0, 1.0, msg, False)
            self.ucus_kilidi.release()
            return {"ok": False, "mesaj": msg}
        if d["mod"] != "GUIDED":
            msg = f"Pilot devralma kilidi etkin (Mod: {d['mod']})."
            self._kayit_ekle("OTONOM_GOREV", metin, e, 1.0, 1.0, msg, False)
            self.ucus_kilidi.release()
            return {"ok": False, "mesaj": msg}
        if (not self.pil_sinirsiz) and d["bat_yuzde"] is not None and d["bat_yuzde"] < 25:
            msg = f"Düşük batarya (%{d['bat_yuzde']} < %25): Otonom görev kilitlendi."
            self._kayit_ekle("OTONOM_GOREV", metin, e, 1.0, 1.0, msg, False)
            self.ucus_kilidi.release()
            return {"ok": False, "mesaj": msg}

        xy = (d["x"], d["y"])
        if e == "alan_tara":
            rota, ozet = alan_tarama_rotasi(xy, boyut=otonom["boyut"], irtifa=d["alt"], engeller=self.engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)
        elif e == "cember_tara":
            rota, ozet = cember_gozetleme_rotasi(xy, yaricap=otonom["yaricap"], irtifa=d["alt"], engeller=self.engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)
        elif e == "noktaya_git":
            rota, ozet = hafizadan_rota_hesapla(otonom["ad"], xy, d["alt"], engeller=self.engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI)
        else:
            self.ucus_kilidi.release()
            return {"ok": False, "mesaj": "Tanınmayan otonom görev."}

        ms = (time.perf_counter() - t0) * 1000.0
        if not rota:
            self._kayit_ekle("OTONOM_GOREV", metin, e, 1.0, ms, ozet, False)
            self.ucus_kilidi.release()
            return {"ok": False, "mesaj": ozet}

        with self.kilit:
            self.durum["plan_iz"] = [{"x": xy[0], "y": xy[1]}] + [{"x": p[0], "y": p[1]} for p in rota]
            self.durum["son_durum"] = f"Otonom görev başlatıldı: {ozet}"

        def _otonom_ucur():
            try:
                with self.kilit:
                    self.durum["mesgul"] = True
                konus(f"Otonom görev başlıyor. {len(rota)} güvenli ara nokta.", aktif=self.tts_aktif, yanki_bekle=0.05)
                tamam = True
                hedef_h = abs(float(d["alt"]))
                for idx, (wx, wy) in enumerate(rota, 1):
                    with self.kilit:
                        self.durum["son_durum"] = f"{ozet} · Nokta {idx}/{len(rota)} ({wx}, {wy})"
                    self.b.mav.set_position_target_local_ned_send(
                        0, self.b.target_system, self.b.target_component,
                        mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                        float(wx), float(wy), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                    if not self._bekle_kosul(lambda s, gx=wx, gy=wy: math.hypot(s["x"] - gx, s["y"] - gy) <= 1.1, sure=25.0):
                        tamam = False
                        with self.kilit:
                            self.durum["son_durum"] = f"Otonom görev yarıda durduruldu (Nokta {idx}/{len(rota)})."
                        break
                self._kayit_ekle("OTONOM_GOREV", metin, f"{e} ({len(rota)} nokta)", 1.0, ms, ozet if tamam else "YARIDA_KESILDI", tamam)
                if tamam:
                    with self.kilit:
                        self.durum["son_durum"] = f"Otonom görev tamamlandı: {ozet}"
                        self.durum["plan_iz"] = []
                    konus("Otonom görev tamamlandı.", aktif=self.tts_aktif, yanki_bekle=0.05)
            finally:
                with self.kilit:
                    self.durum["mesgul"] = False
                self.ucus_kilidi.release()

        threading.Thread(target=_otonom_ucur, daemon=True).start()
        return {"ok": True, "mesaj": f"{ozet} başlatıldı."}

    def _kargo_gorev_baslat(self, metin, kargo_komut):
        t0 = time.perf_counter()
        with self.kilit:
            d = dict(self.durum)
            self.durum["hayalet_iz"] = []
            self.durum["plan_iz"] = []

        durum_k = kargo_durumu_yukle()
        if kargo_komut["eylem"] == "hata":
            msg = kargo_komut.get("sebep", "Geçersiz kargo/hedef komutu.")
            with self.kilit:
                self.durum["son_durum"] = msg
            self._kayit_ekle("KARGO_GOREV", metin, "hata", 1.0, 1.0, msg, False)
            self.ucus_kilidi.release()
            return {"ok": False, "mesaj": msg}

        if kargo_komut["eylem"] == "isaret_birak":
            anahtar, kayit = hafiza_kaydet_nokta(kargo_komut["ad"], d["x"], d["y"], d["alt"])
            ms = (time.perf_counter() - t0) * 1000.0
            msg = f"İşaret bırakıldı: '{anahtar}' ({kayit['x']} m, {kayit['y']} m)."
            with self.kilit:
                self.durum["son_durum"] = msg
            self._kayit_ekle("ISARET_WAYPOINT", metin, f"isaret {anahtar}", 1.0, ms, "ONAYLANDI", True)
            threading.Thread(target=konus, args=(f"Konuma {anahtar} işareti bırakıldı.", self.tts_aktif, 160, 0.05), daemon=True).start()
            self.ucus_kilidi.release()
            return {"ok": True, "mesaj": msg}

        if d["alt"] < 1.0 or d["mod"] != "GUIDED":
            msg = "Kargo görevi için önce kalkış yapın." if d["alt"] < 1.0 else f"Pilot devralma kilidi etkin (Mod: {d['mod']})."
            self._kayit_ekle("KARGO_GOREV", metin, kargo_komut["eylem"], 1.0, 1.0, msg, False)
            self.ucus_kilidi.release()
            return {"ok": False, "mesaj": msg}

        bat_k = None if self.pil_sinirsiz else d["bat_yuzde"]
        ok, plan, ozet = kargo_gorev_planla(
            kargo_komut, (d["x"], d["y"]), d["alt"], batarya_yuzde=bat_k,
            engeller=self.engeller, max_yaricap=MAX_YARICAP, pay=ENGEL_PAYI, durum=durum_k,
        )
        ms = (time.perf_counter() - t0) * 1000.0
        if not ok:
            with self.kilit:
                self.durum["son_durum"] = ozet
            self._kayit_ekle("KARGO_GOREV", metin, kargo_komut["eylem"], 1.0, ms, ozet, False)
            threading.Thread(target=konus, args=(f"Kargo görevi reddedildi. {ozet}", self.tts_aktif, 160, 0.05), daemon=True).start()
            self.ucus_kilidi.release()
            return {"ok": False, "mesaj": ozet}

        plan_noktalar = [{"x": d["x"], "y": d["y"]}]
        for p in plan.get("rota_al", []):
            plan_noktalar.append({"x": p[0], "y": p[1]})
        for p in plan.get("rota_birak", []):
            plan_noktalar.append({"x": p[0], "y": p[1]})
        with self.kilit:
            self.durum["plan_iz"] = plan_noktalar
            self.durum["son_durum"] = f"Kargo görevi başlatıldı: {ozet}"

        def _kargo_ucur():
            try:
                with self.kilit:
                    self.durum["mesgul"] = True
                konus(f"Kargo görevi başlıyor. {ozet}", aktif=self.tts_aktif, yanki_bekle=0.05)
                tamam = True
                hedef_h = abs(float(d["alt"]))
                if plan["eylem"] in ("kargo_al", "kargo_tasi"):
                    for wx, wy in plan["rota_al"]:
                        self.b.mav.set_position_target_local_ned_send(
                            0, self.b.target_system, self.b.target_component,
                            mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                            float(wx), float(wy), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                        if not self._bekle_kosul(lambda s, gx=wx, gy=wy: math.hypot(s["x"] - gx, s["y"] - gy) <= 1.1, sure=25.0):
                            tamam = False
                            break
                    if tamam:
                        kx, ky = plan["kargo_bilgi"]["x"], plan["kargo_bilgi"]["y"]
                        with self.kilit:
                            self.durum["son_durum"] = f"Kıskaç: {plan['kargo_bilgi']['ad']} alınıyor (MAV_CMD_DO_GRIPPER GRAB)..."
                        self.b.mav.set_position_target_local_ned_send(
                            0, self.b.target_system, self.b.target_component,
                            mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                            float(kx), float(ky), -ALCALMA_IRTIFASI, 0, 0, 0, 0, 0, 0, 0, 0)
                        self._bekle_kosul(lambda s: abs(s["alt"] - ALCALMA_IRTIFASI) <= 0.6, sure=15.0)
                        kiskac_komutu(self.b, tut=True)
                        time.sleep(0.6)
                        kargo_durum_guncelle(durum_k, "al", kargo_ad=plan["kargo"])
                        self.b.mav.set_position_target_local_ned_send(
                            0, self.b.target_system, self.b.target_component,
                            mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                            float(kx), float(ky), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                        self._bekle_kosul(lambda s: abs(s["alt"] - hedef_h) <= 0.6, sure=15.0)

                if tamam and plan["eylem"] in ("kargo_birak", "kargo_tasi"):
                    for wx, wy in plan["rota_birak"]:
                        self.b.mav.set_position_target_local_ned_send(
                            0, self.b.target_system, self.b.target_component,
                            mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                            float(wx), float(wy), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                        if not self._bekle_kosul(lambda s, gx=wx, gy=wy: math.hypot(s["x"] - gx, s["y"] - gy) <= 1.1, sure=25.0):
                            tamam = False
                            break
                    if tamam:
                        hx, hy = plan["hedef_xy"]
                        with self.kilit:
                            self.durum["son_durum"] = f"Kıskaç: '{plan['hedef_ad']}' noktasına bırakılıyor (RELEASE)..."
                        self.b.mav.set_position_target_local_ned_send(
                            0, self.b.target_system, self.b.target_component,
                            mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                            float(hx), float(hy), -ALCALMA_IRTIFASI, 0, 0, 0, 0, 0, 0, 0, 0)
                        self._bekle_kosul(lambda s: abs(s["alt"] - ALCALMA_IRTIFASI) <= 0.6, sure=15.0)
                        kiskac_komutu(self.b, tut=False)
                        time.sleep(0.6)
                        kargo_durum_guncelle(durum_k, "birak", yeni_xy=(hx, hy))
                        self.b.mav.set_position_target_local_ned_send(
                            0, self.b.target_system, self.b.target_component,
                            mavutil.mavlink.MAV_FRAME_LOCAL_NED, 0b0000111111111000,
                            float(hx), float(hy), -hedef_h, 0, 0, 0, 0, 0, 0, 0, 0)
                        self._bekle_kosul(lambda s: abs(s["alt"] - hedef_h) <= 0.6, sure=15.0)

                self._kayit_ekle("KARGO_GOREV", metin, plan["eylem"], 1.0, ms, ozet if tamam else "YARIDA_KESILDI", tamam)
                if tamam:
                    with self.kilit:
                        self.durum["son_durum"] = f"Kargo görevi tamamlandı: {ozet}"
                        self.durum["plan_iz"] = []
                    konus("Kargo görevi tamamlandı.", aktif=self.tts_aktif, yanki_bekle=0.05)
            finally:
                with self.kilit:
                    self.durum["mesgul"] = False
                self.ucus_kilidi.release()

        threading.Thread(target=_kargo_ucur, daemon=True).start()
        return {"ok": True, "mesaj": f"{ozet} başlatıldı."}

    def _kayit_ekle(self, yol, metin, ham, guven, ms, guvenlik, uygulandi):
        kara_kutu_yaz(yol, metin, ham, guven, ms, "KOKPIT_ONAY", guvenlik, uygulandi)
        with self.kilit:
            self.durum["kayitlar"].append({
                "zaman": datetime.datetime.now().strftime("%H:%M:%S"),
                "yol": yol, "metin": metin, "ham": ham,
                "guven": round(guven * 100, 1), "ms": round(ms, 1),
                "guvenlik": guvenlik, "uygulandi": uygulandi,
            })


KOKPIT_HTML = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Türkçe Sesli İHA — Canlı Yer Kontrol Kokpiti</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet" />
<style>
  :root {
    --bg:#F5F5F7; --card:#FFFFFF; --sub:#FBFBFD; --btn:#F5F5F7; --btn-h:#EAEAEF;
    --border:#E8E8ED; --border-s:#D2D2D7; --text:#1D1D1F; --muted:#6E6E73;
    --accent:#0071E3; --ok:#1E8E3E; --warn:#B25E09; --err:#D93025;
  }
  * { box-sizing:border-box; }
  body {
    margin:0; min-height:100vh;
    font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","SF Pro Text","Inter","Helvetica Neue",sans-serif;
    -webkit-font-smoothing:antialiased;
    background:var(--bg); color:var(--text); padding:26px 16px; display:flex; justify-content:center; align-items:flex-start;
  }
  .shell {
    width:100%; max-width:1200px; background:var(--card); border:1px solid var(--border);
    border-radius:24px; padding:30px 32px; box-shadow:0 4px 28px rgba(0,0,0,0.04);
  }
  header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; border-bottom:1px solid var(--border); padding-bottom:18px; margin-bottom:20px; }
  h1 { margin:0; font-size:1.6rem; font-weight:700; letter-spacing:-0.03em; color:#000000; }
  .sub { color:var(--muted); font-size:0.86rem; letter-spacing:-0.01em; margin-top:4px; }
  .badge { padding:6px 14px; border-radius:9999px; font-size:0.76rem; font-weight:600; letter-spacing:-0.01em; background:var(--btn); border:1px solid var(--border); color:var(--muted); }
  .badge.ok { background:#EDF7F0; border-color:#C7E8D1; color:#137333; }
  .strip { display:grid; grid-template-columns:repeat(auto-fit,minmax(135px,1fr)); gap:10px; margin-bottom:20px; }
  .metric { background:var(--sub); border:1px solid var(--border); border-radius:16px; padding:13px 14px; text-align:center; }
  .metric .k { font-size:0.73rem; font-weight:500; color:var(--muted); }
  .metric .v { font-size:1.14rem; font-weight:700; letter-spacing:-0.02em; color:#000000; margin-top:4px; }
  .grid { display:grid; grid-template-columns:1.08fr 1fr; gap:20px; }
  @media (max-width:920px) { .grid { grid-template-columns:1fr; } }
  .panel { background:var(--sub); border:1px solid var(--border); border-radius:20px; padding:22px; }
  .phead { display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:14px; }
  .ptitle { font-size:0.95rem; font-weight:700; letter-spacing:-0.02em; color:#000000; }
  .row { display:flex; gap:8px; margin-bottom:12px; flex-wrap:wrap; }
  input { flex:1; min-width:180px; background:#FFFFFF; border:1px solid var(--border-s); color:var(--text); padding:10px 16px; border-radius:9999px; font-family:inherit; font-size:0.9rem; outline:none; }
  input:focus { border-color:var(--accent); box-shadow:0 0 0 3px rgba(0,113,227,0.12); }
  button {
    border:1px solid var(--border-s); border-radius:9999px; padding:9px 15px; font-family:inherit;
    font-weight:600; font-size:0.82rem; letter-spacing:-0.01em;
    cursor:pointer; background:#FFFFFF; color:var(--text); transition:background 0.15s, border-color 0.15s;
  }
  button:hover { background:var(--btn-h); border-color:#B5B5BD; }
  .btn-w { background:#1D1D1F; color:#FFFFFF; border-color:#1D1D1F; }
  .btn-w:hover { background:#000000; border-color:#000000; }
  .btn-sm { padding:6px 13px; font-size:0.78rem; }
  .btn-active { background:#1D1D1F; color:#FFFFFF; border-color:#1D1D1F; }
  .btn-active:hover { background:#000000; }
  .btn-amber { border-color:#F6DCAC; color:#9A5504; background:#FEF7EC; }
  .btn-amber:hover { background:#FCEFD9; border-color:#E5B567; }
  .btn-red { border-color:#F5C2C0; color:#C5221F; background:#FDF2F2; }
  .btn-red:hover { background:#FBE4E4; border-color:#D93025; }
  .btn-mic.rec { background:var(--err); border-color:var(--err); color:#FFFFFF; }
  .chips { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:14px; }
  .chip {
    background:#FFFFFF; border:1px solid var(--border-s); color:var(--text); padding:6px 12px; border-radius:9999px;
    font-size:0.78rem; font-weight:500; letter-spacing:-0.01em; cursor:pointer;
  }
  .chip:hover { background:var(--btn-h); border-color:#9E9EA6; }
  .divider { display:flex; align-items:center; gap:10px; margin:16px 0 12px; color:var(--muted); font-size:0.76rem; font-weight:600; letter-spacing:-0.01em; }
  .divider::after { content:""; flex:1; height:1px; background:var(--border); }
  .status { padding:11px 16px; border-radius:14px; background:#FFFFFF; border:1px solid var(--border); font-size:0.85rem; font-weight:600; color:var(--text); margin-bottom:12px; }
  .status.ok { background:#EDF7F0; border-color:#C7E8D1; color:#137333; }
  .status.err { background:#FDF2F2; border-color:#F5C2C0; color:#C5221F; }
  canvas { width:100%; height:auto; aspect-ratio:560/360; background:#FFFFFF; border:1px solid var(--border); border-radius:16px; display:block; }
  table { width:100%; border-collapse:collapse; font-size:0.78rem; background:#FFFFFF; border-radius:12px; overflow:hidden; }
  th, td { padding:8px 9px; border-bottom:1px solid var(--border); text-align:left; color:var(--text); }
  th { color:var(--muted); font-size:0.73rem; font-weight:600; background:#F5F5F7; }
  code { background:#F5F5F7; padding:2px 7px; border-radius:9999px; color:#1D1D1F; font-size:0.74rem; border:1px solid var(--border); }
  a.pill-link { color:var(--accent); text-decoration:none; background:#FFFFFF; border:1px solid var(--border-s); padding:5px 12px; border-radius:9999px; font-size:0.76rem; font-weight:600; }
  a.pill-link:hover { background:var(--btn-h); }
  .head-actions { display:flex; align-items:center; gap:8px; }
  html[data-theme="dark"] {
    --bg:#000000; --card:#161618; --sub:#1C1C1E; --btn:#242426; --btn-h:#2E2E30;
    --border:#2C2C2E; --border-s:#3A3A3C; --text:#F5F5F7; --muted:#8E8E93; --accent:#0A84FF;
  }
  html[data-theme="dark"] h1, html[data-theme="dark"] .ptitle, html[data-theme="dark"] .metric .v { color:#FFFFFF; }
  html[data-theme="dark"] input, html[data-theme="dark"] button, html[data-theme="dark"] .chip,
  html[data-theme="dark"] .status, html[data-theme="dark"] table, html[data-theme="dark"] a.pill-link { background:#242426; color:#F5F5F7; border-color:#3A3A3C; }
  html[data-theme="dark"] th { background:#1C1C1E; color:#8E8E93; }
  html[data-theme="dark"] code { background:#1C1C1E; color:#F5F5F7; border-color:#3A3A3C; }
  html[data-theme="dark"] canvas { background:#0A0A0C; border-color:#2C2C2E; }
  html[data-theme="dark"] .btn-w, html[data-theme="dark"] .btn-active { background:#FFFFFF; color:#000000; border-color:#FFFFFF; }
  html[data-theme="dark"] .btn-w:hover, html[data-theme="dark"] .btn-active:hover { background:#E5E5EA; }
  html[data-theme="dark"] .badge.ok, html[data-theme="dark"] .status.ok { background:#0E2216; border-color:#1F4E32; color:#86EFAC; }
  html[data-theme="dark"] .status.err, html[data-theme="dark"] .btn-red { background:#261010; border-color:#5C1D1D; color:#FCA5A5; }
  html[data-theme="dark"] .btn-amber { background:#261C0B; border-color:#5C4015; color:#FDE68A; }
</style>
</head>
<body>
<div class="shell">
  <header>
    <div>
      <h1>Türkçe Sesli İHA — Canlı Yer Kontrol Kokpiti</h1>
      <div class="sub" id="connInfo">ArduPilot bağlantısı bekleniyor...</div>
    </div>
    <div class="head-actions">
      <span class="badge" id="armState">DISARMED</span>
      <button id="themeBtn" class="btn-sm" type="button" onclick="toggleTheme()">Koyu Tema</button>
    </div>
  </header>

  <div class="strip">
    <div class="metric"><div class="k">Uçuş Modu</div><div class="v" id="mMod">-</div></div>
    <div class="metric"><div class="k">İrtifa</div><div class="v" id="mAlt">0.0 m</div></div>
    <div class="metric"><div class="k">Merkez Uzaklık</div><div class="v" id="mDist">0.0 m</div></div>
    <div class="metric"><div class="k">Yön (Yaw)</div><div class="v" id="mYaw">0°</div></div>
    <div class="metric"><div class="k">Batarya</div><div class="v" id="mBat">-</div></div>
    <div class="metric"><div class="k">GPS Kilidi</div><div class="v" id="mGps">-</div></div>
    <div class="metric"><div class="k">Kıskaç / Yük</div><div class="v" id="mYuk">Boş</div></div>
  </div>

  <div class="grid">
    <div class="panel">
      <div class="phead">
        <span class="ptitle">Komut ve Güvenlik Merkezi</span>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="btn-sm btn-active" id="btnEngel" onclick="toggleAyar('engeller')">Kuleler: Açık</button>
          <button class="btn-sm btn-active" id="btnKacin" onclick="toggleAyar('kacinma')">Kaçınma: Açık</button>
          <button class="btn-sm btn-active" id="btnTts" onclick="toggleAyar('tts')">Ses: Açık</button>
        </div>
      </div>

      <div class="row">
        <input id="cmd" placeholder="Tekli veya zincirleme Türkçe komut yazın..." onkeydown="if(event.key==='Enter') gonder()" />
        <button id="micBtn" class="btn-mic" onclick="toggleMic()">Mikrofon</button>
        <button class="btn-w" onclick="gonder()">Gönder</button>
      </div>

      <div class="chips">
        <span class="chip" onclick="hizli('kalk on metre')">Kalk 10 m</span>
        <span class="chip" onclick="hizli('beş metre ileri git')">5 m İleri</span>
        <span class="chip" onclick="hizli('yirmi metre ileri git')">Kule Kaçınma (20 m)</span>
        <span class="chip" onclick="hizli('doksan derece sağa dön')">90° Sağa</span>
        <span class="chip" onclick="hizli('üç metre yüksel')">3 m Yüksel</span>
        <span class="chip" onclick="hizli('üç metre alçal')">3 m Alçal</span>
        <span class="chip" onclick="hizli('hızı beş yap')">Hızı 5 Yap</span>
        <span class="chip" onclick="hizli('bekle')">Bekle</span>
        <span class="chip" onclick="hizli('yere in')">Yere İn</span>
        <span class="chip" onclick="hizli('eve dön')">Eve Dön</span>
        <span class="chip" onclick="hizli('alanı tara')">Alanı Tara (SAR)</span>
        <span class="chip" onclick="hizli('çember çiz')">360° Gözetle</span>
        <span class="chip" onclick="hizli('burayı hedef a olarak kaydet')">Konum Kaydet (A)</span>
        <span class="chip" onclick="hizli('hedef a ya dön')">Hedef A'ya Dön</span>
        <span class="chip" onclick="hizli('arka arkaya 2 defa 15 metre sola git')">2x15 m Tekrar</span>
        <span class="chip" onclick="hizli('kutu a yı al ve b işaretine götür')">Kutu A &rarr; İşaret B</span>
        <span class="chip" onclick="hizli('kutu b yi al')">Kutu B Al</span>
        <span class="chip" onclick="hizli('yükü bırak')">Yükü Bırak</span>
        <span class="chip" onclick="hizli('buraya d işareti bırak')">İşaret D Bırak</span>
      </div>

      <div class="divider">Pilot Devralma</div>
      <div class="row">
        <button class="btn-sm" onclick="modSec('GUIDED')">GUIDED (AI)</button>
        <button class="btn-sm btn-amber" onclick="modSec('LOITER')">LOITER (Dur)</button>
        <button class="btn-sm btn-red" onclick="modSec('RTL')">RTL (Eve Dön)</button>
        <button class="btn-sm btn-red" onclick="modSec('LAND')">LAND (İn)</button>
      </div>

      <div id="statusBox" class="status">ArduPilot telemetrisi aktif.</div>

      <div class="divider">Canlı Kara Kutu</div>
      <div class="phead" style="margin-bottom:8px;">
        <span class="sub" style="margin:0;">Son komut denetim kayıtları</span>
        <a href="/api/csv" class="pill-link">CSV İndir</a>
      </div>
      <div style="max-height:195px;overflow-y:auto;">
        <table>
          <thead><tr><th>Saat</th><th>Komut</th><th>Model</th><th>Güven</th><th>ms</th><th>Durum</th></tr></thead>
          <tbody id="bbBody"></tbody>
        </table>
      </div>
    </div>

    <div class="panel">
      <div class="phead">
        <span class="ptitle">Canlı Radar · 50 m Geofence</span>
        <div style="display:flex;gap:8px;align-items:center;">
          <span class="sub" id="busyTag" style="margin:0;">Hazır</span>
          <button class="btn-sm" onclick="kargoSifirla()">Kargoları Sıfırla</button>
          <button class="btn-sm" onclick="iziTemizle()">İzi Temizle</button>
        </div>
      </div>
      <canvas id="radar" width="560" height="360"></canvas>
    </div>
  </div>
</div>

<script>
let sonVeri = null, recog = null;

async function yenile() {
  try { const r = await fetch("/api/telemetri"); sonVeri = await r.json(); ciz(sonVeri); } catch (e) {}
}

function ciz(d) {
  document.getElementById("connInfo").textContent =
    `${d.baglanti} · ${d.gercek_iha ? "GERÇEK İHA (Sesli Arm Kilitli)" : "SİMÜLASYON (SITL)"} · Saf ONNX (PyTorch Yok)`;
  document.getElementById("mMod").textContent = d.mod;
  document.getElementById("mAlt").textContent = d.alt.toFixed(1) + " m";
  document.getElementById("mDist").textContent = Math.hypot(d.x, d.y).toFixed(1) + " m";
  document.getElementById("mYaw").textContent = Math.round(d.yaw) + "°";
  document.getElementById("mBat").textContent = d.bat_yuzde !== null ? `%${d.bat_yuzde} (${d.bat_volt}V)` : "-";
  document.getElementById("mGps").textContent = `Fix ${d.gps_fix} · ${d.gps_uydu} uydu`;
  const yukEl = document.getElementById("mYuk");
  if (yukEl) yukEl.textContent = d.tasinan_yuk && d.kargolar && d.kargolar[d.tasinan_yuk]
    ? `${d.kargolar[d.tasinan_yuk].ad} (${d.kargolar[d.tasinan_yuk].agirlik_kg} kg)` : "Boş";

  const arm = document.getElementById("armState");
  arm.textContent = d.armed ? "ARMED" : "DISARMED";
  arm.classList.toggle("ok", d.armed);
  document.getElementById("busyTag").textContent = d.mesgul ? "Uçuş Sürüyor..." : "Hazır";

  const be = document.getElementById("btnEngel");
  if (be) { be.textContent = d.engeller_aktif ? "Kuleler: Açık" : "Kuleler: Kapalı"; be.classList.toggle("btn-active", !!d.engeller_aktif); }
  const bk = document.getElementById("btnKacin");
  bk.textContent = d.otomatik_kacinma ? "Kaçınma: Açık" : "Kaçınma: Katı Red";
  bk.classList.toggle("btn-active", d.otomatik_kacinma);
  const bt = document.getElementById("btnTts");
  bt.textContent = d.tts_aktif ? "Ses: Açık" : "Ses: Kapalı";
  bt.classList.toggle("btn-active", d.tts_aktif);

  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  document.getElementById("bbBody").innerHTML = d.kayitlar.slice().reverse().map(k =>
    `<tr><td>${k.zaman}</td><td>${k.metin}</td><td><code>${k.ham}</code></td><td>%${k.guven}</td><td>${k.ms}</td><td style="color:${k.uygulandi?(dark?'#86EFAC':'#137333'):(dark?'#FCA5A5':'#C5221F')};font-weight:600;">${k.uygulandi?'Uygulandı':'Red'}</td></tr>`
  ).join("");

  const c = document.getElementById("radar"), ctx = c.getContext("2d");
  const W = c.width, H = c.height, cx = W/2, cy = H/2, scale = 2.6;
  ctx.clearRect(0, 0, W, H);
  ctx.strokeStyle = dark ? "#2C2C2E" : "#E5E5EA"; ctx.lineWidth = 1;
  [20, 40].forEach(r => { ctx.beginPath(); ctx.arc(cx, cy, r*scale, 0, Math.PI*2); ctx.stroke(); });
  ctx.strokeStyle = dark ? "#FF453A" : "#D93025"; ctx.setLineDash([5,4]); ctx.lineWidth = 1.3;
  ctx.beginPath(); ctx.arc(cx, cy, d.max_yaricap*scale, 0, Math.PI*2); ctx.stroke(); ctx.setLineDash([]);
  ctx.fillStyle = dark ? "#8E8E93" : "#86868B"; ctx.font = "600 10px -apple-system, Inter, sans-serif"; ctx.fillText("Kuzey (N)", cx - 22, 16);

  for (const e of (d.engeller || [])) {
    const ex = cx + e.y*scale, ey = cy - e.x*scale;
    ctx.fillStyle = dark ? "rgba(255,69,58,0.20)" : "rgba(217,48,37,0.12)";
    ctx.strokeStyle = dark ? "#FF453A" : "#D93025"; ctx.lineWidth = 1.2;
    ctx.beginPath(); ctx.arc(ex, ey, e.yaricap*scale, 0, Math.PI*2); ctx.fill(); ctx.stroke();
    ctx.strokeStyle = dark ? "rgba(255,69,58,0.36)" : "rgba(217,48,37,0.32)"; ctx.setLineDash([3,3]);
    ctx.beginPath(); ctx.arc(ex, ey, (e.yaricap + d.engel_payi)*scale, 0, Math.PI*2); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = dark ? "#FCA5A5" : "#C5221F"; ctx.font = "600 10px -apple-system, Inter, sans-serif"; ctx.fillText(e.ad, ex + e.yaricap*scale + 5, ey + 3);
  }
  if (d.plan_iz && d.plan_iz.length > 1) {
    ctx.strokeStyle = dark ? "#8E8E93" : "#6E6E73"; ctx.lineWidth = 1.8; ctx.setLineDash([5,4]); ctx.beginPath();
    d.plan_iz.forEach((p, i) => { const px=cx+p.y*scale, py=cy-p.x*scale; if(!i) ctx.moveTo(px,py); else ctx.lineTo(px,py); });
    ctx.stroke(); ctx.setLineDash([]);
  }
  if (d.hayalet_iz && d.hayalet_iz.length > 1) {
    ctx.strokeStyle = dark ? "#FF453A" : "#D93025"; ctx.lineWidth = 2; ctx.setLineDash([5,5]); ctx.beginPath();
    d.hayalet_iz.forEach((p, i) => { const px=cx+p.y*scale, py=cy-p.x*scale; if(!i) ctx.moveTo(px,py); else ctx.lineTo(px,py); });
    ctx.stroke(); ctx.setLineDash([]);
  }
  if (d.iz && d.iz.length > 1) {
    ctx.strokeStyle = dark ? "#0A84FF" : "#0071E3"; ctx.lineWidth = 2; ctx.beginPath();
    d.iz.forEach((p, i) => { const px=cx+p.y*scale, py=cy-p.x*scale; if(!i) ctx.moveTo(px,py); else ctx.lineTo(px,py); });
    ctx.stroke();
  }
  if (d.hafiza) {
    for (const [ad, pt] of Object.entries(d.hafiza)) {
      const px = cx + pt.y*scale, py = cy - pt.x*scale;
      ctx.fillStyle = dark ? "#30D158" : "#1E8E3E";
      ctx.beginPath(); ctx.arc(px, py, 4.5, 0, Math.PI*2); ctx.fill();
      ctx.fillStyle = dark ? "#E5E5EA" : "#1D1D1F";
      ctx.font = "600 9px -apple-system, Inter, sans-serif";
      ctx.fillText(ad, px + 6, py + 3);
    }
  }
  if (d.kargolar) {
    for (const [kAd, k] of Object.entries(d.kargolar)) {
      const tasiniyor = d.tasinan_yuk === kAd;
      const kx = tasiniyor ? (cx + d.y*scale) : (cx + k.y*scale);
      const ky = tasiniyor ? (cy - d.x*scale) : (cy - k.x*scale);
      ctx.fillStyle = k.renk || "#D97706";
      ctx.fillRect(kx - 5, ky - 5, 10, 10);
      ctx.strokeStyle = dark ? "#FFFFFF" : "#1D1D1F";
      ctx.lineWidth = 1;
      ctx.strokeRect(kx - 5, ky - 5, 10, 10);
      if (!tasiniyor) {
        ctx.fillStyle = dark ? "#FDE68A" : "#9A5504";
        ctx.font = "600 9px -apple-system, Inter, sans-serif";
        ctx.fillText(`${k.ad} (${k.agirlik_kg}kg)`, kx + 7, ky + 3);
      }
    }
  }
  ctx.fillStyle = dark ? "#8E8E93" : "#86868B"; ctx.beginPath(); ctx.arc(cx, cy, 3.5, 0, Math.PI*2); ctx.fill();
  const dx = cx + d.y*scale, dy = cy - d.x*scale;
  ctx.save(); ctx.translate(dx, dy); ctx.rotate(d.yaw * Math.PI / 180);
  ctx.fillStyle = d.alt > 0.5 ? (dark ? "#30D158" : "#1D1D1F") : "#8E8E93";
  ctx.beginPath(); ctx.moveTo(0,-11); ctx.lineTo(8,9); ctx.lineTo(0,5); ctx.lineTo(-8,9); ctx.closePath(); ctx.fill();
  ctx.restore();
}

async function gonder() {
  const metin = document.getElementById("cmd").value.trim();
  if (!metin) return;
  const r = await fetch("/api/komut", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({metin}) });
  const j = await r.json();
  const sb = document.getElementById("statusBox");
  sb.textContent = j.mesaj; sb.className = "status " + (j.ok ? "ok" : "err");
}
function hizli(t) { document.getElementById("cmd").value = t; gonder(); }
async function modSec(mod) {
  const r = await fetch("/api/mod", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({mod}) });
  const j = await r.json();
  const sb = document.getElementById("statusBox");
  sb.textContent = j.mesaj; sb.className = "status " + (j.ok ? "ok" : "err");
}
async function toggleAyar(alan) { await fetch("/api/ayar", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({alan}) }); yenile(); }
async function iziTemizle() { await fetch("/api/temizle", { method:"POST" }); yenile(); }
async function kargoSifirla() { await fetch("/api/kargo_sifirla", { method:"POST" }); yenile(); }

function toggleMic() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { alert("Tarayıcı ses tanıma desteklemiyor."); return; }
  const btn = document.getElementById("micBtn");
  if (recog) { recog.stop(); recog = null; btn.classList.remove("rec"); btn.textContent = "Mikrofon"; return; }
  recog = new SR(); recog.lang = "tr-TR";
  btn.classList.add("rec"); btn.textContent = "Dinleniyor...";
  recog.onresult = (e) => { document.getElementById("cmd").value = e.results[0][0].transcript; gonder(); };
  recog.onend = () => { recog = null; btn.classList.remove("rec"); btn.textContent = "Mikrofon"; };
  recog.start();
}
function applyTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  const b = document.getElementById("themeBtn");
  if (b) b.textContent = t === "dark" ? "Açık Tema" : "Koyu Tema";
  if (sonVeri) ciz(sonVeri);
}
function toggleTheme() {
  const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  localStorage.setItem("iha_tema", next);
  applyTheme(next);
}
applyTheme(localStorage.getItem("iha_tema") || "light");
setInterval(yenile, 250);
yenile();
</script>
</body>
</html>
"""


def sunucu_baslat(kopru, port=8080):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _json(self, obj, kod=200):
            veri = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(kod)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(veri)))
            self.end_headers()
            self.wfile.write(veri)

        def do_GET(self):
            if self.path == "/" or self.path.startswith("/?"):
                sayfa = KOKPIT_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(sayfa)))
                self.end_headers()
                self.wfile.write(sayfa)
            elif self.path == "/api/telemetri":
                self._json(kopru.anlik_durum())
            elif self.path == "/api/csv":
                if os.path.exists(LOG_DOSYASI):
                    veri = open(LOG_DOSYASI, "rb").read()
                else:
                    veri = b"zaman,yol,duyulan_metin,model_cikti,guven,gecikme_ms,onay,guvenlik,uygulandi\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="ucus_kaydi.csv"')
                self.end_headers()
                self.wfile.write(veri)
            else:
                self.send_error(404)

        def do_POST(self):
            boyut = int(self.headers.get("Content-Length", 0))
            govde = json.loads(self.rfile.read(boyut).decode("utf-8") or "{}")
            if self.path == "/api/komut":
                self._json(kopru.komut_gonder(govde.get("metin", "")))
            elif self.path == "/api/mod":
                ok, mesaj = kopru.mod_degistir(govde.get("mod", ""))
                self._json({"ok": ok, "mesaj": mesaj})
            elif self.path == "/api/ayar":
                alan = govde.get("alan")
                if alan == "kacinma":
                    kopru.otomatik_kacinma = not kopru.otomatik_kacinma
                elif alan == "tts":
                    kopru.tts_aktif = not kopru.tts_aktif
                elif alan == "engeller":
                    kopru.engeller_aktif = not kopru.engeller_aktif
                    kopru.engeller = list(kopru._tum_engeller) if kopru.engeller_aktif else []
                self._json({"ok": True})
            elif self.path == "/api/temizle":
                with kopru.kilit:
                    kopru.durum["iz"] = [{"x": kopru.durum["x"], "y": kopru.durum["y"]}]
                    kopru.durum["plan_iz"] = []
                    kopru.durum["hayalet_iz"] = []
                self._json({"ok": True})
            elif self.path == "/api/kargo_sifirla":
                kargo_sifirla()
                self._json({"ok": True})
            else:
                self.send_error(404)

    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Canlı Türkçe İHA Yer Kontrol Kokpiti hazır: http://localhost:{port}")
    print("Kapatmak için Ctrl+C tuşlarına basın.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nKokpit sunucusu kapatıldı.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Canlı Türkçe İHA Yer Kontrol Kokpiti (ArduPilot MAVLink)")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--baglanti", default=None)
    p.add_argument("--gercek-iha", action="store_true")
    p.add_argument("--pil-sinirsiz", action="store_true", help="Uzun simülasyon sunumlarında pil düşüşü kilidini kapatır (gerçek İHA'da yasaktır)")
    p.add_argument("--engelsiz", action="store_true", help="Engelsiz açık pist / 2D harita modu: 3B yasaklı kuleleri kapatır")
    args = p.parse_args()
    kopru = CanliIhaKopru(adres=args.baglanti, gercek_iha=args.gercek_iha, pil_sinirsiz=args.pil_sinirsiz, engelsiz=args.engelsiz)
    sunucu_baslat(kopru, port=args.port)
