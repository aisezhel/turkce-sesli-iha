import json
import os
import re

KAYNAK_SDF = os.path.expanduser("~/ardupilot_gazebo/worlds/iris_runway.sdf")
HEDEF_SDF = os.path.expanduser("~/ardupilot_gazebo/worlds/iha_engelli_pist.sdf")


def silindir_xml(ad, x_ned, y_ned, yaricap, max_irtifa):
    """ArduPilot NED (x=Kuzey, y=Doğu) koordinatını Gazebo ENU (X=Doğu, Y=Kuzey) 3D kırmızı kuleye çevirir."""
    gz_x = float(y_ned)
    gz_y = float(x_ned)
    gz_z = float(max_irtifa) / 2.0
    temiz_ad = re.sub(r"[^a-zA-Z0-9_]", "_", ad)
    return f"""
    <model name="{temiz_ad}">
      <static>true</static>
      <pose>{gz_x:.2f} {gz_y:.2f} {gz_z:.2f} 0 0 0</pose>
      <link name="kule">
        <visual name="gorsel">
          <geometry>
            <cylinder>
              <radius>{float(yaricap):.2f}</radius>
              <length>{float(max_irtifa):.2f}</length>
            </cylinder>
          </geometry>
          <material>
            <ambient>0.85 0.12 0.12 0.65</ambient>
            <diffuse>0.95 0.18 0.18 0.65</diffuse>
            <emissive>0.35 0.04 0.04 1</emissive>
          </material>
        </visual>
        <collision name="carpisma">
          <geometry>
            <cylinder>
              <radius>{float(yaricap):.2f}</radius>
              <length>{float(max_irtifa):.2f}</length>
            </cylinder>
          </geometry>
        </collision>
      </link>
    </model>"""


def olustur():
    if not os.path.exists(KAYNAK_SDF):
        print(f"HATA: {KAYNAK_SDF} bulunamadı (ardupilot_gazebo kurulu değilse 3D dünya atlanır).")
        return False

    ayar = json.load(open("ayarlar.json", encoding="utf-8"))
    engeller = ayar.get("yasakli_bolgeler", [])
    with open(KAYNAK_SDF, encoding="utf-8") as f:
        icerik = f.read()

    ek_blok = "\n    <!-- Yasaklı Bölgeler / 3D Engeller (ayarlar.json ile eşzamanlı) -->"
    for e in engeller:
        ek_blok += silindir_xml(e["ad"], e["x"], e["y"], e["yaricap"], e["max_irtifa"])

    if "</world>" not in icerik:
        print("HATA: Kaynak SDF dosyasında </world> etiketi bulunamadı.")
        return False

    yeni_icerik = icerik.replace("</world>", ek_blok + "\n  </world>", 1)
    with open(HEDEF_SDF, "w", encoding="utf-8") as f:
        f.write(yeni_icerik)

    print(f"3D Engelli Gazebo pisti oluşturuldu: {HEDEF_SDF}")
    print(f"Eklenen 3D yasaklı kule sayısı     : {len(engeller)}")
    for e in engeller:
        print(f"  - {e['ad']:22s} | NED ({e['x']}, {e['y']}) -> Gazebo ENU ({e['y']}, {e['x']}) | r={e['yaricap']}m, h={e['max_irtifa']}m")
    print("\nGazebo'da açmak için: gz sim -r iha_engelli_pist.sdf")
    return True


if __name__ == "__main__":
    olustur()
