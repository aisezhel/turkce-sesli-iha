import math
import time
from pymavlink import mavutil


def baglan():
    b = mavutil.mavlink_connection("tcp:127.0.0.1:5762")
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


def son_mesaj(b, tip):
    m = b.recv_match(type=tip, blocking=True, timeout=3)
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


def kalk(b, irtifa):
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


def git(b, ileri, sag, asagi):
    b.mav.set_position_target_local_ned_send(
        0, b.target_system, b.target_component,
        mavutil.mavlink.MAV_FRAME_BODY_OFFSET_NED,
        0b0000111111111000,
        ileri, sag, asagi,
        0, 0, 0, 0, 0, 0, 0, 0)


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


def irtifa_bekle(b, hedef, sure=40):
    baslangic = time.time()
    while time.time() - baslangic < sure:
        h = yukseklik(b)
        if h is not None and h >= hedef * 0.90:
            return True
        mod = mevcut_mod(b)
        if mod is not None and mod != "GUIDED":
            return False
        time.sleep(0.2)
    return False


def yere_inene_kadar_bekle(b, sure=60, yazdir=True):
    baslangic = time.time()
    while time.time() - baslangic < sure:
        h = yukseklik(b)
        if h is not None:
            if yazdir:
                print("  iniyor, yükseklik:", round(h, 1))
            if h < 0.25:
                return True
        time.sleep(0.25)
    return False


def hedef_konum_bekle(b, hedef_x, hedef_y, tolerans=0.7, sure=30):
    """Drone hedef (x, y) koordinatına gerçekten varana kadar bekler."""
    baslangic = time.time()
    while time.time() - baslangic < sure:
        mod = mevcut_mod(b)
        if mod is not None and mod != "GUIDED":
            return False
        xy = konum(b)
        if xy is not None and math.hypot(xy[0] - hedef_x, xy[1] - hedef_y) <= tolerans:
            return True
        time.sleep(0.2)
    return False


def hedef_irtifa_bekle(b, hedef_h, tolerans=0.5, sure=25):
    """Drone hedef yüksekliğe gerçekten ulaşana kadar bekler."""
    baslangic = time.time()
    while time.time() - baslangic < sure:
        mod = mevcut_mod(b)
        if mod is not None and mod != "GUIDED":
            return False
        h = yukseklik(b)
        if h is not None and abs(h - hedef_h) <= tolerans:
            return True
        time.sleep(0.2)
    return False


def hedef_yon_bekle(b, hedef_aci, tolerans=8.0, sure=15):
    """Drone hedef yaw açısına gerçekten dönene kadar bekler."""
    baslangic = time.time()
    while time.time() - baslangic < sure:
        mod = mevcut_mod(b)
        if mod is not None and mod != "GUIDED":
            return False
        mevcut = yon_acisi(b)
        fark = abs((mevcut - hedef_aci + 180) % 360 - 180)
        if fark <= tolerans:
            return True
        time.sleep(0.2)
    return False
