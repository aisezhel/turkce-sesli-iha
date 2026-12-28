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


def kargo_kutu_xml(ad, x_ned, y_ned, rgb=(0.90, 0.55, 0.08)):
    """Pistte duran 3D renkli kargo kutusunu (1.2 x 1.2 x 0.9 m) Gazebo ENU koordinatında üretir."""
    gz_x, gz_y, gz_z = float(y_ned), float(x_ned), 0.45
    r, g, b = rgb
    temiz_ad = re.sub(r"[^a-zA-Z0-9_]", "_", ad)
    return f"""
    <model name="{temiz_ad}">
      <static>true</static>
      <pose>{gz_x:.2f} {gz_y:.2f} {gz_z:.2f} 0 0 0</pose>
      <link name="kutu">
        <visual name="gorsel">
          <geometry><box><size>1.2 1.2 0.9</size></box></geometry>
          <material>
            <ambient>{r:.2f} {g:.2f} {b:.2f} 1</ambient>
            <diffuse>{r:.2f} {g:.2f} {b:.2f} 1</diffuse>
            <emissive>{r*0.25:.2f} {g*0.25:.2f} {b*0.25:.2f} 1</emissive>
          </material>
        </visual>
      </link>
    </model>"""


def teslimat_pedi_xml(ad, x_ned, y_ned, rgb=(0.12, 0.65, 0.30)):
    """Yerdeki dairesel kargo teslimat / bırakma alanını (r=2.0 m) üretir."""
    gz_x, gz_y, gz_z = float(y_ned), float(x_ned), 0.04
    r, g, b = rgb
    temiz_ad = re.sub(r"[^a-zA-Z0-9_]", "_", ad)
    return f"""
    <model name="{temiz_ad}">
      <static>true</static>
      <pose>{gz_x:.2f} {gz_y:.2f} {gz_z:.2f} 0 0 0</pose>
      <link name="ped">
        <visual name="gorsel">
          <geometry><cylinder><radius>2.0</radius><length>0.08</length></cylinder></geometry>
          <material>
            <ambient>{r:.2f} {g:.2f} {b:.2f} 0.9</ambient>
            <diffuse>{r:.2f} {g:.2f} {b:.2f} 0.9</diffuse>
            <emissive>{r*0.20:.2f} {g*0.20:.2f} {b*0.20:.2f} 1</emissive>
          </material>
        </visual>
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

    # v5.1 Fiziksel Kargo Kutuları ve Teslimat Alanları (kargo_gorev.py ile birebir koordinat)
    ek_blok += "\n    <!-- v5.1 3D Kargo Kutuları ve İşaretli Teslimat Alanları -->"
    ek_blok += kargo_kutu_xml("Kargo_Kutu_A", 18.0, -6.0, rgb=(0.90, 0.55, 0.08))
    ek_blok += kargo_kutu_xml("Kargo_Kutu_B", 6.0, 6.0, rgb=(0.05, 0.45, 0.90))
    ek_blok += kargo_kutu_xml("Kargo_Medikal_Paket", -8.0, -10.0, rgb=(0.12, 0.68, 0.30))
    ek_blok += teslimat_pedi_xml("Teslimat_Isaret_B", -6.0, 14.0, rgb=(0.10, 0.70, 0.35))
    ek_blok += teslimat_pedi_xml("Teslimat_Isaret_C", 18.0, 10.0, rgb=(0.08, 0.55, 0.65))

    if "</world>" not in icerik:
        print("HATA: Kaynak SDF dosyasında </world> etiketi bulunamadı.")
        return False

    yeni_icerik = icerik.replace("</world>", ek_blok + "\n  </world>", 1)
    with open(HEDEF_SDF, "w", encoding="utf-8") as f:
        f.write(yeni_icerik)

    print(f"3D Engelli ve Kargolu Gazebo pisti oluşturuldu: {HEDEF_SDF}")
    print(f"Eklenen 3D yasaklı kule sayısı : {len(engeller)}")
    print("Eklenen 3D kargo kutuları      : Kutu A (18,-6), Kutu B (6,6), Medikal Paket (-8,-10)")
    print("Eklenen 3D teslimat alanları   : İşaret B (-6,14), İşaret C (18,10)")
    print("\nGazebo'da açmak için: gz sim -r iha_engelli_pist.sdf")
    return True


if __name__ == "__main__":
    olustur()
