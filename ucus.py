from pymavlink import mavutil
import time

def baglan():
    b = mavutil.mavlink_connection("tcp:127.0.0.1:5762")
    b.wait_heartbeat()
    b.mav.request_data_stream_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_DATA_STREAM_ALL, 4, 1)
    return b

def kalk(b, irtifa):
    b.set_mode("GUIDED")
    time.sleep(1)
    b.arducopter_arm()
    b.motors_armed_wait()
    b.mav.command_long_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
        0, 0, 0, 0, 0, 0, 0, irtifa)

def git(b, ileri, sag, asagi):
    # Drone'un kendi yönüne göre metre cinsinden hareket
    b.mav.set_position_target_local_ned_send(
        0, b.target_system, b.target_component,
        mavutil.mavlink.MAV_FRAME_BODY_OFFSET_NED,
        0b0000111111111000,
        ileri, sag, asagi,
        0, 0, 0, 0, 0, 0, 0, 0)

def in_(b):
    b.set_mode("LAND")

def yukseklik(b):
    m = son_mesaj(b, "GLOBAL_POSITION_INT")
    if m is None:
        return None
    return m.relative_alt / 1000

def irtifa_bekle(b, hedef, sure=40):
    baslangic = time.time()
    while time.time() - baslangic < sure:
        h = yukseklik(b)
        if h is not None and h >= hedef * 0.95:
            return True
    return False

def yere_inene_kadar_bekle(b, sure=60):
    baslangic = time.time()
    while time.time() - baslangic < sure:
        h = yukseklik(b)
        if h is not None:
            print("  iniyor, yükseklik:", round(h, 1))
            if h < 0.2:
                return True
    return False

def konum(b):
    m = son_mesaj(b, "LOCAL_POSITION_NED")
    if m is None:
        return None
    return m.x, m.y

def son_mesaj(b, tip):
    m = b.recv_match(type=tip, blocking=True, timeout=3)
    if m is None:
        return None
    while True:
        yeni = b.recv_match(type=tip, blocking=False)
        if yeni is None:
            return m
        m = yeni
def don(b, aci, yon="sag"):
    # MAV_CMD_CONDITION_YAW: param1=açı, param2=hız(derece/sn), param3=yön(1 sağ,-1 sol), param4=1(göreli)
    yon_kodu = 1 if yon == "sag" else -1
    b.mav.command_long_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_CMD_CONDITION_YAW,
        0, aci, 30, yon_kodu, 1, 0, 0, 0)


def hiz_ayarla(b, hiz):
    # MAV_CMD_DO_CHANGE_SPEED: param1=1(yer hızı), param2=m/s
    b.mav.command_long_send(
        b.target_system, b.target_component,
        mavutil.mavlink.MAV_CMD_DO_CHANGE_SPEED,
        0, 1, hiz, -1, 0, 0, 0, 0)

def mevcut_mod(b):
    m = son_mesaj(b, "HEARTBEAT")
    if m is None:
        return None
    return mavutil.mode_string_v10(m)


def yon_acisi(b):
    """Drone'un kuzeye göre baktığı açı (derece, 0-360)."""
    m = son_mesaj(b, "GLOBAL_POSITION_INT")
    if m is None:
        return 0.0
    return m.hdg / 100.0
