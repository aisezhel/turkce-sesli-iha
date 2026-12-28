import json
import math
import os
import time
from pymavlink import mavutil


def ayar_yukle(dosya="ayarlar.json"):
    if os.path.exists(dosya):
        with open(dosya, encoding="utf-8") as f:
            return json.load(f)
    return {
        "profil": "simulasyon",
        "baglanti": "tcp:127.0.0.1:5762",
        "baud": 57600,
        "gercek_iha": False,
    }


def baglan(adres=None, baud=None):
    """Simülatöre (tcp/udp) veya gerçek Pixhawk uçuş kartına (/dev/ttyACM0 vb.) bağlanır."""
    ayar = ayar_yukle()
    hedef = adres or ayar.get("baglanti", "tcp:127.0.0.1:5762")
    hiz = baud or ayar.get("baud", 57600)
    if hedef.startswith(("tcp:", "udp:", "udpin:", "udpout:")):
        b = mavutil.mavlink_connection(hedef)
    else:
        b = mavutil.mavlink_connection(hedef, baud=hiz)

    while True:
        m = b.wait_heartbeat(timeout=5)
        if m is not None and m.type != mavutil.mavlink.MAV_TYPE_GCS:
            b.target_system = m.get_srcSystem()
            b.target_component = m.get_srcComponent()
            break
    b.mav.request_data_stream_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
    return b


def son_mesaj(b, tip, timeout=3):
    m = b.recv_match(type=tip, blocking=True, timeout=timeout)
    if m is None:
        return None
    while True:
        yeni = b.recv_match(type=tip, blocking=False)
        if yeni is None:
            return m
        m = yeni


def drone_kalp_atisi(b, zaman_asimi=2.5):
    """Yalnızca drone'un HEARTBEAT mesajını okur (GCS/MAVProxy paketini atlar)."""
    son = None
    t0 = time.time()
    while time.time() - t0 < zaman_asimi:
        m = b.recv_match(type="HEARTBEAT", blocking=(son is None), timeout=0.25)
        if m is None:
            if son is not None:
                break
            continue
        if m.type != mavutil.mavlink.MAV_TYPE_GCS and m.get_srcSystem() == b.target_system:
            son = m
    return son


def mevcut_mod(b):
    m = drone_kalp_atisi(b)
    return mavutil.mode_string_v10(m) if m is not None else None


def motor_acik_mi(b):
    m = drone_kalp_atisi(b)
    if m is None:
        return False
    return bool(m.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)


def batarya(b):
    """Drone batarya yüzdesi ve voltajını (SYS_STATUS) okur."""
    m = son_mesaj(b, "SYS_STATUS", timeout=1.5)
    if m is None:
        return None
    yuzde = m.battery_remaining if m.battery_remaining >= 0 else None
    volt = round(m.voltage_battery / 1000.0, 2) if m.voltage_battery > 0 else None
    return {"yuzde": yuzde, "volt": volt}


def gps_durumu(b):
    """GPS kilit tipini (3 = 3D Fix) ve görülen uydu sayısını (GPS_RAW_INT) okur."""
    m = son_mesaj(b, "GPS_RAW_INT", timeout=1.5)
    if m is None:
        return None
    return {"fix": int(m.fix_type), "uydu": int(m.satellites_visible)}


def kalk(b, irtifa, gercek_iha=False):
    if gercek_iha:
        # Gerçek İHA güvenlik kuralı: sesli komutla motor arm kesinlikle yasaktır.
        if not motor_acik_mi(b):
            print("  [GERÇEK İHA KİLİDİ] Sesle motor arm yasaktır; önce kumandadan/GCS'den arm edin.")
            return False
        if mevcut_mod(b) != "GUIDED":
            print("  [GERÇEK İHA KİLİDİ] Önce pilot tarafından GUIDED moda alınmalıdır.")
            return False
    else:
        t0 = time.time()
        while time.time() - t0 < 8:
            b.set_mode("GUIDED")
            if mevcut_mod(b) == "GUIDED":
                break
            time.sleep(0.3)
        t1 = time.time()
        while time.time() - t1 < 12:
            b.arducopter_arm()
            time.sleep(0.4)
            if motor_acik_mi(b):
                break

    b.mav.command_long_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
        0, 0, 0, 0, 0, 0, 0, irtifa)
    return True


def git(b, ileri, sag, asagi):
    b.mav.set_position_target_local_ned_send(
        0, b.target_system, b.target_component,
        mavutil.mavlink.MAV_FRAME_BODY_OFFSET_NED,
        0b0000111111111000,
        ileri, sag, asagi,
        0, 0, 0, 0, 0, 0, 0, 0)


def konuma_git(b, x, y, irtifa):
    """Yerel NED koordinat sisteminde kesin (x, y, irtifa) ara noktasına uçar (engel kaçınma ve kargo için)."""
    b.mav.set_position_target_local_ned_send(
        0, b.target_system, b.target_component,
        mavutil.mavlink.MAV_FRAME_LOCAL_NED,
        0b0000111111111000,
        float(x), float(y), -abs(float(irtifa)),
        0, 0, 0, 0, 0, 0, 0, 0)


def kiskac_komutu(b, tut=True):
    """
    Standart MAVLink kıskaç/tutucu komutu (MAV_CMD_DO_GRIPPER).
    tut=True  -> GRIPPER_ACTION_GRAB (2): kargo/yükü kavra
    tut=False -> GRIPPER_ACTION_RELEASE (1): kargo/yükü bırak
    Gerçek Pixhawk donanımında GRIP_ENABLE=1 ile doğrudan servo/elektromıknatısı sürer.
    """
    aksiyon = 2 if tut else 1
    b.mav.command_long_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_CMD_DO_GRIPPER,
        0, 1, aksiyon, 0, 0, 0, 0, 0)


def in_(b):
    b.set_mode("LAND")


def don(b, aci, yon="sag"):
    yon_kodu = 1 if yon == "sag" else -1
    b.mav.command_long_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_CMD_CONDITION_YAW,
        0, aci, 30, yon_kodu, 1, 0, 0, 0)


def hiz_ayarla(b, hiz):
    b.mav.command_long_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_CMD_DO_CHANGE_SPEED,
        0, 1, hiz, -1, 0, 0, 0, 0)


def yukseklik(b):
    m = son_mesaj(b, "GLOBAL_POSITION_INT")
    if m is None:
        return None
    return m.relative_alt / 1000


def konum(b):
    m = son_mesaj(b, "LOCAL_POSITION_NED")
    if m is None:
        return None
    return m.x, m.y


def yon_acisi(b):
    m = son_mesaj(b, "GLOBAL_POSITION_INT")
    if m is None:
        return 0.0
    return m.hdg / 100.0


def irtifa_bekle(b, hedef, sure=40, kesme_olayi=None):
    baslangic = time.time()
    while time.time() - baslangic < sure:
        if kesme_olayi is not None and kesme_olayi.is_set():
            return False
        h = yukseklik(b)
        if h is not None and h >= hedef * 0.90:
            return True
        mod = mevcut_mod(b)
        if mod is not None and mod != "GUIDED":
            return False
        time.sleep(0.15)
    return False


def yere_inene_kadar_bekle(b, sure=60, yazdir=True):
    baslangic = time.time()
    while time.time() - baslangic < sure:
        h = yukseklik(b)
        if h is not None:
            if yazdir:
                print("  eve dönüyor/iniyor, yükseklik:", round(h, 1))
            if h < 0.25:
                return True
        time.sleep(0.25)
    return False


def hedef_konum_bekle(b, hedef_x, hedef_y, tolerans=0.7, sure=30, kesme_olayi=None):
    """Drone hedef (x, y) koordinatına gerçekten varana kadar bekler; acil kesme olayında anında çıkar."""
    baslangic = time.time()
    while time.time() - baslangic < sure:
        if kesme_olayi is not None and kesme_olayi.is_set():
            return False
        mod = mevcut_mod(b)
        if mod is not None and mod != "GUIDED":
            return False
        xy = konum(b)
        if xy is not None and math.hypot(xy[0] - hedef_x, xy[1] - hedef_y) <= tolerans:
            return True
        time.sleep(0.15)
    return False


def hedef_irtifa_bekle(b, hedef_h, tolerans=0.5, sure=25, kesme_olayi=None):
    """Drone hedef yüksekliğe gerçekten ulaşana kadar bekler; acil kesme olayında anında çıkar."""
    baslangic = time.time()
    while time.time() - baslangic < sure:
        if kesme_olayi is not None and kesme_olayi.is_set():
            return False
        mod = mevcut_mod(b)
        if mod is not None and mod != "GUIDED":
            return False
        h = yukseklik(b)
        if h is not None and abs(h - hedef_h) <= tolerans:
            return True
        time.sleep(0.15)
    return False


def hedef_yon_bekle(b, hedef_aci, tolerans=8.0, sure=15, kesme_olayi=None):
    """Drone hedef yaw açısına gerçekten dönene kadar bekler; acil kesme olayında anında çıkar."""
    baslangic = time.time()
    while time.time() - baslangic < sure:
        if kesme_olayi is not None and kesme_olayi.is_set():
            return False
        mod = mevcut_mod(b)
        if mod is not None and mod != "GUIDED":
            return False
        mevcut = yon_acisi(b)
        fark = abs((mevcut - hedef_aci + 180) % 360 - 180)
        if fark <= tolerans:
            return True
        time.sleep(0.15)
    return False
