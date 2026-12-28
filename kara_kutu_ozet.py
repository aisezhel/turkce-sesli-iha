import csv
import html
import json
import math
import os
import statistics
import sys
from collections import Counter


def kayitlari_oku(dosya="ucus_kaydi.csv"):
    if not os.path.exists(dosya):
        print(f"HATA: '{dosya}' bulunamadı. Önce 'python gorev_zincir_test.py' veya 'python sesli_ucus.py' çalıştırın.")
        sys.exit(1)
    with open(dosya, encoding="utf-8") as f:
        satirlar = list(csv.DictReader(f))
    if not satirlar:
        print(f"HATA: '{dosya}' boş.")
        sys.exit(1)
    return satirlar


def svg_cubuk_grafik(baslik, veriler, renk="#1D1D1F", genislik=540, yukseklik=220):
    """Dış kütüphane gerektirmeyen Apple minimalist ışık temalı SVG çubuk grafiği üretir."""
    if not veriler:
        return ""
    maks = max(v for _, v in veriler) or 1.0
    n = len(veriler)
    sol, alt, ust = 46, 42, 40
    ic_g = genislik - sol - 18
    ic_y = yukseklik - alt - ust
    adim = ic_g / max(n, 1)
    cubuk_g = max(8, min(34, adim * 0.62))

    parcalar = [
        f'<svg viewBox="0 0 {genislik} {yukseklik}" width="100%" style="background:#FFFFFF;border-radius:18px;border:1px solid #E8E8ED;">',
        f'<text x="18" y="25" fill="#1D1D1F" font-size="13" font-weight="600" letter-spacing="-0.02em" font-family="-apple-system,BlinkMacSystemFont,Inter,sans-serif">{html.escape(baslik)}</text>',
        f'<line x1="{sol}" y1="{ust + ic_y}" x2="{genislik - 14}" y2="{ust + ic_y}" stroke="#E8E8ED" stroke-width="1"/>',
    ]
    for i, (etiket, deger) in enumerate(veriler):
        h = (deger / maks) * ic_y
        x = sol + i * adim + (adim - cubuk_g) / 2
        y = ust + ic_y - h
        parcalar.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cubuk_g:.1f}" height="{h:.1f}" rx="5" fill="{renk}"/>')
        parcalar.append(
            f'<text x="{x + cubuk_g / 2:.1f}" y="{y - 6:.1f}" text-anchor="middle" fill="#1D1D1F" font-size="10" font-weight="600" font-family="-apple-system,Inter,sans-serif">{deger:.0f}</text>'
        )
        parcalar.append(
            f'<text x="{x + cubuk_g / 2:.1f}" y="{ust + ic_y + 18}" text-anchor="middle" fill="#6E6E73" font-size="10" font-family="-apple-system,Inter,sans-serif">{html.escape(str(etiket)[:16])}</text>'
        )
    parcalar.append("</svg>")
    return "\n".join(parcalar)


def _ucus_3b_iz_olustur(satirlar):
    """Kara kutu komut geçmişinden 3B etkileşimli tekrar oynatıcı için (x, y, z, etiket) izi üretir."""
    x, y, z, yaw = 0.0, 0.0, 0.0, 0.0
    iz = [{"x": 0.0, "y": 0.0, "z": 0.0, "etiket": "Başlangıç (0, 0, 0 m)"}]
    for r in satirlar:
        if r.get("uygulandi", "").strip().lower() != "true":
            continue
        cikti = r.get("model_cikti", "").strip()
        t = cikti.split()
        if not t:
            continue
        e = t[0]
        if e == "kalk":
            z = float(t[1]) if len(t) > 1 and t[1].isdigit() else 10.0
        elif e == "yuksel" and len(t) > 1 and t[1].isdigit():
            z += float(t[1])
        elif e == "alcal" and len(t) > 1 and t[1].isdigit():
            z = max(0.0, z - float(t[1]))
        elif e == "don" and len(t) == 3 and t[2].isdigit():
            delta = float(t[2]) if t[1] == "sag" else -float(t[2])
            yaw = (yaw + delta) % 360.0
        elif e == "git" and len(t) == 3 and t[2].isdigit():
            m = float(t[2])
            rad = math.radians(yaw)
            ileri = m if t[1] == "ileri" else (-m if t[1] == "geri" else 0.0)
            sag = m if t[1] == "sag" else (-m if t[1] == "sol" else 0.0)
            nx = x + ileri * math.cos(rad) - sag * math.sin(rad)
            ny = y + ileri * math.sin(rad) + sag * math.cos(rad)
            # Kuzey Kulesi (11, 0) rotayı kesiyorsa 3B teğet ara nokta ekle
            if x < 9.0 and nx > 13.0 and abs(y) < 4.5 and z <= 25.0:
                iz.append({"x": 11.0, "y": 6.1, "z": round(z, 1), "etiket": "Kuzey Kulesi teğet kaçınma"})
            x, y = nx, ny
        elif e == "eve_don":
            if x > 13.0 and abs(y) < 4.5 and z <= 25.0:
                iz.append({"x": 11.0, "y": 6.1, "z": round(z, 1), "etiket": "Güvenli dönüş teğet geçiş"})
            iz.append({"x": 0.0, "y": 0.0, "z": round(z, 1), "etiket": "Üs üzerine dönüş"})
            x, y, z = 0.0, 0.0, 0.0
        elif e == "in":
            z = 0.0
        else:
            continue
        iz.append({"x": round(x, 2), "y": round(y, 2), "z": round(z, 2), "etiket": f"{r.get('zaman', '')[-8:]} · {cikti}"})
    return iz


def html_rapor_olustur(satirlar, ozet, cikti="kara_kutu_rapor.html"):
    iz_3b_json = json.dumps(_ucus_3b_iz_olustur(satirlar), ensure_ascii=False)
    son_20 = satirlar[-20:]
    gecikme_verisi = [(f"#{i+1}", float(r["gecikme_ms"])) for i, r in enumerate(son_20)]
    guven_verisi = [(f"#{i+1}", float(r["guven"]) * 100.0) for i, r in enumerate(son_20)]
    yol_verisi = list(ozet["yollar"].items())
    karar_verisi = [
        ("Uygulandı", ozet["uygulandi"]),
        ("Güvenlik Reddi", ozet["red"]),
        ("İptal", ozet["iptal"]),
    ]

    svg_gecikme = svg_cubuk_grafik("Komut Başına Çıkarım Gecikmesi (ms)", gecikme_verisi, "#0071E3")
    svg_guven = svg_cubuk_grafik("Model Güven Skoru (%)", guven_verisi, "#1D1D1F")
    svg_yol = svg_cubuk_grafik("Mimari Yol Dağılımı (Komut Sayısı)", yol_verisi, "#424245")
    svg_karar = svg_cubuk_grafik("Güvenlik ve Onay Kararları", karar_verisi, "#1E8E3E")

    tablo_satirlari = []
    for i, r in enumerate(reversed(satirlar), 1):
        ok = r["uygulandi"].strip().lower() == "true"
        rozet = '<span class="ok">Uygulandı</span>' if ok else '<span class="err">Engellendi</span>'
        tablo_satirlari.append(
            f"<tr><td>{len(satirlar)-i+1}</td><td>{html.escape(r['zaman'])}</td>"
            f"<td><code>{html.escape(r['yol'])}</code></td><td>{html.escape(r['duyulan_metin'])}</td>"
            f"<td><code>{html.escape(r['model_cikti'])}</code></td><td>%{float(r['guven'])*100:.1f}</td>"
            f"<td>{float(r['gecikme_ms']):.1f} ms</td><td>{html.escape(r['onay'])}</td>"
            f"<td>{html.escape(r['guvenlik'])}</td><td>{rozet}</td></tr>"
        )

    sayfa = f"""<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8"/>
<title>İHA Kara Kutu Uçuş Denetim Raporu</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet" />
<style>
  body {{
    background:#F5F5F7; color:#1D1D1F;
    font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","SF Pro Text","Inter","Helvetica Neue",sans-serif;
    -webkit-font-smoothing:antialiased; margin:0; padding:32px 20px;
  }}
  .wrap {{ max-width:1160px; margin:0 auto; }}
  .eyebrow {{ color:#6E6E73; font-size:13px; font-weight:600; margin-bottom:4px; }}
  h1 {{ margin:0 0 6px; font-size:28px; font-weight:700; letter-spacing:-0.03em; color:#000000; }}
  .sub {{ color:#6E6E73; margin-bottom:24px; font-size:14px; }}
  .cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:12px; margin-bottom:22px; }}
  .card {{ background:#FFFFFF; border:1px solid #E8E8ED; border-radius:18px; padding:18px 20px; box-shadow:0 2px 12px rgba(0,0,0,0.03); }}
  .k {{ color:#6E6E73; font-size:12px; font-weight:500; }}
  .v {{ font-size:24px; font-weight:700; letter-spacing:-0.025em; margin-top:6px; color:#000000; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(460px,1fr)); gap:16px; margin-bottom:24px; }}
  .table-wrap {{ background:#FFFFFF; border:1px solid #E8E8ED; border-radius:18px; overflow:hidden; box-shadow:0 2px 12px rgba(0,0,0,0.03); }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ padding:11px 13px; border-bottom:1px solid #E8E8ED; text-align:left; color:#1D1D1F; }}
  th {{ background:#FBFBFD; color:#6E6E73; font-weight:600; font-size:12px; }}
  tr:last-child td {{ border-bottom:none; }}
  code {{ background:#F5F5F7; border:1px solid #E8E8ED; padding:2px 7px; border-radius:999px; color:#1D1D1F; font-size:12px; }}
  .ok {{ background:#EDF7F0; border:1px solid #C7E8D1; color:#137333; padding:3px 10px; border-radius:999px; font-size:11px; font-weight:600; }}
  .err {{ background:#FDF2F2; border:1px solid #F5C2C0; color:#C5221F; padding:3px 10px; border-radius:999px; font-size:11px; font-weight:600; }}
  .top-row {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; }}
  .theme-btn {{ background:#FFFFFF; color:#1D1D1F; border:1px solid #D2D2D7; border-radius:999px; padding:7px 14px; font-size:12px; font-weight:600; cursor:pointer; font-family:inherit; }}
  .theme-btn:hover {{ background:#EAEAEF; }}
  html[data-theme="dark"] body {{ background:#000000; color:#F5F5F7; }}
  html[data-theme="dark"] h1, html[data-theme="dark"] .v {{ color:#FFFFFF; }}
  html[data-theme="dark"] .card, html[data-theme="dark"] .table-wrap {{ background:#161618; border-color:#2C2C2E; }}
  html[data-theme="dark"] th {{ background:#1C1C1E; color:#8E8E93; border-color:#2C2C2E; }}
  html[data-theme="dark"] td {{ color:#F5F5F7; border-color:#2C2C2E; }}
  html[data-theme="dark"] code, html[data-theme="dark"] .theme-btn {{ background:#242426; border-color:#3A3A3C; color:#F5F5F7; }}
  .replay-card {{ background:#FFFFFF; border:1px solid #E8E8ED; border-radius:18px; padding:18px 20px; margin-bottom:24px; box-shadow:0 2px 12px rgba(0,0,0,0.03); }}
  .replay-head {{ display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:12px; }}
  .replay-title {{ font-size:15px; font-weight:700; letter-spacing:-0.02em; color:#000000; }}
  .replay-ctrl {{ display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-top:12px; font-size:12px; color:#6E6E73; }}
  .replay-canvas {{ width:100%; height:340px; border-radius:14px; border:1px solid #E8E8ED; background:#FBFBFD; display:block; cursor:grab; }}
  .replay-canvas:active {{ cursor:grabbing; }}
  html[data-theme="dark"] .replay-card {{ background:#161618; border-color:#2C2C2E; }}
  html[data-theme="dark"] .replay-title {{ color:#FFFFFF; }}
  html[data-theme="dark"] .replay-canvas {{ background:#0A0A0C; border-color:#2C2C2E; }}
  html[data-theme="dark"] svg {{ filter:invert(0.92) hue-rotate(180deg); }}
</style>
</head>
<body>
<div class="wrap">
  <div class="top-row">
    <div>
      <div class="eyebrow">Ankara Üniversitesi · Yapay Zekâ ve Veri Mühendisliği</div>
      <h1>Türkçe Sesli İHA — Kara Kutu Uçuş Denetim Raporu</h1>
    </div>
    <button id="themeBtn" class="theme-btn" type="button" onclick="toggleTheme()">Koyu Tema</button>
  </div>
  <div class="sub">Kaynak: <code>ucus_kaydi.csv</code> · Toplam {ozet['toplam']} kayıt · Saf ONNX 8-bit Hibrit Sistem (v5.0)</div>
  <div class="cards">
    <div class="card"><div class="k">Toplam Komut</div><div class="v">{ozet['toplam']}</div></div>
    <div class="card"><div class="k">Uygulanan</div><div class="v" style="color:#137333">{ozet['uygulandi']} (%{ozet['uygulandi']/ozet['toplam']*100:.1f})</div></div>
    <div class="card"><div class="k">Güvenlik Reddi</div><div class="v" style="color:#C5221F">{ozet['red']}</div></div>
    <div class="card"><div class="k">Ortalama Gecikme</div><div class="v" style="color:#0071E3">{ozet['ort_ms']:.1f} ms</div></div>
    <div class="card"><div class="k">Ortalama Güven</div><div class="v">%{ozet['ort_guven']*100:.1f}</div></div>
  </div>
  <div class="replay-card">
    <div class="replay-head">
      <div>
        <div class="replay-title">3B İnteraktif Kara Kutu Uçuş Tekrar Oynatıcısı</div>
        <div style="font-size:12px;color:#6E6E73;margin-top:2px;">Fareyle sürükleyerek 3B kamerayı döndürün · 50 m Geofence ve 25 m 3B yasaklı kuleler</div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
        <button id="playBtn" class="theme-btn" type="button" onclick="togglePlay()">Oynat</button>
        <button class="theme-btn spd-btn" data-spd="0.25" type="button" onclick="setSpeed(0.25)">0.25x</button>
        <button class="theme-btn spd-btn" data-spd="0.5" type="button" onclick="setSpeed(0.5)" style="background:#1D1D1F;color:#FFFFFF;border-color:#1D1D1F;">0.5x</button>
        <button class="theme-btn spd-btn" data-spd="1" type="button" onclick="setSpeed(1)">1x</button>
        <button class="theme-btn spd-btn" data-spd="2" type="button" onclick="setSpeed(2)">2x</button>
        <button class="theme-btn" type="button" onclick="resetCam()">Kamerayı Sıfırla</button>
      </div>
    </div>
    <canvas id="canvas3d" class="replay-canvas" width="1080" height="340"></canvas>
    <div class="replay-ctrl">
      <input id="scrub" type="range" min="0" max="100" value="100" style="flex:1;min-width:180px;accent-color:#0071E3;" oninput="onScrub(this.value)" />
      <span id="stepLabel">Uçuş sonu</span>
    </div>
  </div>
  <div class="grid">
    {svg_gecikme}
    {svg_guven}
    {svg_yol}
    {svg_karar}
  </div>
  <div class="table-wrap">
    <table>
      <thead><tr><th>#</th><th>Zaman</th><th>Yol</th><th>Komut Metni</th><th>Model Çıktısı</th><th>Güven</th><th>Süre</th><th>Onay</th><th>Güvenlik Kararı</th><th>Durum</th></tr></thead>
      <tbody>{"".join(tablo_satirlari)}</tbody>
    </table>
  </div>
</div>
<script>
const IZ_3B = {iz_3b_json};
const KULELER = [
  {{ ad: "Kuzey Kulesi", x: 11.0, y: 0.0, r: 3.0, h: 25.0 }},
  {{ ad: "Doğu Yasaklı", x: 0.0, y: 12.0, r: 3.0, h: 25.0 }}
];
let camYaw = 0.65, camPitch = 0.48, drag = false, lx = 0, ly = 0;
let prog = 1.0, playing = false, playSpeed = 0.5, lastFrameT = 0;

function proj(x, y, z, W, H) {{
  const cy = Math.cos(camYaw), sy = Math.sin(camYaw);
  const cp = Math.cos(camPitch), sp = Math.sin(camPitch);
  const rx = y * cy - x * sy;
  const ry = y * sy + x * cy;
  const rz = z;
  const py = ry * sp + rz * cp;
  const pz = ry * cp - rz * sp + 85.0;
  const f = 430.0 / Math.max(25.0, pz);
  return [W * 0.5 + rx * f, H * 0.64 - py * f, pz];
}}

function draw3D() {{
  const c = document.getElementById("canvas3d");
  if (!c) return;
  const ctx = c.getContext("2d"), W = c.width, H = c.height;
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  ctx.clearRect(0, 0, W, H);

  // Zemin ızgarası ve 50 m Geofence
  ctx.strokeStyle = dark ? "#242426" : "#EAEAEF"; ctx.lineWidth = 1;
  for (let g = -30; g <= 30; g += 10) {{
    let a = proj(-30, g, 0, W, H), b = proj(30, g, 0, W, H);
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
    a = proj(g, -30, 0, W, H); b = proj(g, 30, 0, W, H);
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
  }}
  ctx.strokeStyle = dark ? "#FF453A" : "#D93025"; ctx.setLineDash([5, 4]); ctx.lineWidth = 1.2;
  ctx.beginPath();
  for (let i = 0; i <= 48; i++) {{
    const t = (i / 48) * Math.PI * 2;
    const p = proj(50 * Math.cos(t), 50 * Math.sin(t), 0, W, H);
    if (!i) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
  }}
  ctx.stroke(); ctx.setLineDash([]);

  // 3B Kırmızı Yasaklı Kuleler (taban + tavan + kenar çizgileri)
  for (const k of KULELER) {{
    ctx.strokeStyle = dark ? "rgba(255,69,58,0.65)" : "rgba(217,48,37,0.55)";
    ctx.fillStyle = dark ? "rgba(255,69,58,0.14)" : "rgba(217,48,37,0.10)";
    ctx.lineWidth = 1.1;
    [0, k.h].forEach(zh => {{
      ctx.beginPath();
      for (let i = 0; i <= 20; i++) {{
        const t = (i / 20) * Math.PI * 2;
        const p = proj(k.x + k.r * Math.cos(t), k.y + k.r * Math.sin(t), zh, W, H);
        if (!i) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
      }}
      ctx.fill(); ctx.stroke();
    }});
    for (let i = 0; i < 4; i++) {{
      const t = (i / 4) * Math.PI * 2;
      const p0 = proj(k.x + k.r * Math.cos(t), k.y + k.r * Math.sin(t), 0, W, H);
      const p1 = proj(k.x + k.r * Math.cos(t), k.y + k.r * Math.sin(t), k.h, W, H);
      ctx.beginPath(); ctx.moveTo(p0[0], p0[1]); ctx.lineTo(p1[0], p1[1]); ctx.stroke();
    }}
    const lbl = proj(k.x, k.y, k.h + 2, W, H);
    ctx.fillStyle = dark ? "#FCA5A5" : "#C5221F";
    ctx.font = "600 10px -apple-system, Inter, sans-serif";
    ctx.fillText(k.ad, lbl[0] - 28, lbl[1]);
  }}

  if (!IZ_3B.length) return;
  const fIdx = Math.max(0, Math.min(IZ_3B.length - 1, prog * (IZ_3B.length - 1)));
  const maxIdx = Math.floor(fIdx);
  const frac = fIdx - maxIdx;
  const pA = IZ_3B[maxIdx];
  const pB = IZ_3B[Math.min(IZ_3B.length - 1, maxIdx + 1)];
  const cur = {{
    x: Number((pA.x + (pB.x - pA.x) * frac).toFixed(2)),
    y: Number((pA.y + (pB.y - pA.y) * frac).toFixed(2)),
    z: Number((pA.z + (pB.z - pA.z) * frac).toFixed(2)),
    etiket: pA.etiket
  }};

  // Gölge izi (z=0) ve 3B uçuş şeridi (yumuşak ara değerlemeli)
  ctx.strokeStyle = dark ? "rgba(142,142,147,0.35)" : "rgba(110,110,115,0.28)"; ctx.lineWidth = 1.2;
  ctx.beginPath();
  for (let i = 0; i <= maxIdx; i++) {{
    const p = proj(IZ_3B[i].x, IZ_3B[i].y, 0, W, H);
    if (!i) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
  }}
  const pGrd = proj(cur.x, cur.y, 0, W, H);
  ctx.lineTo(pGrd[0], pGrd[1]);
  ctx.stroke();

  ctx.strokeStyle = dark ? "#0A84FF" : "#0071E3"; ctx.lineWidth = 2.6;
  ctx.beginPath();
  for (let i = 0; i <= maxIdx; i++) {{
    const p = proj(IZ_3B[i].x, IZ_3B[i].y, IZ_3B[i].z, W, H);
    if (!i) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
  }}
  const pCur = proj(cur.x, cur.y, cur.z, W, H);
  ctx.lineTo(pCur[0], pCur[1]);
  ctx.stroke();

  ctx.strokeStyle = dark ? "#30D158" : "#1E8E3E"; ctx.setLineDash([3, 3]); ctx.lineWidth = 1.2;
  ctx.beginPath(); ctx.moveTo(pGrd[0], pGrd[1]); ctx.lineTo(pCur[0], pCur[1]); ctx.stroke(); ctx.setLineDash([]);
  ctx.fillStyle = dark ? "#30D158" : "#1D1D1F";
  ctx.beginPath(); ctx.arc(pCur[0], pCur[1], 5.5, 0, Math.PI * 2); ctx.fill();

  const sl = document.getElementById("stepLabel");
  if (sl) sl.textContent = `Adım ${{maxIdx + 1}}/${{IZ_3B.length}} (${{playSpeed}}x) · ${{cur.etiket}} (x=${{cur.x}} m, y=${{cur.y}} m, h=${{cur.z}} m)`;
}}

function setSpeed(s) {{
  playSpeed = s;
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  document.querySelectorAll(".spd-btn").forEach(btn => {{
    const active = Number(btn.dataset.spd) === s;
    btn.style.background = active ? (dark ? "#FFFFFF" : "#1D1D1F") : "";
    btn.style.color = active ? (dark ? "#000000" : "#FFFFFF") : "";
    btn.style.borderColor = active ? (dark ? "#FFFFFF" : "#1D1D1F") : "";
  }});
  draw3D();
}}
function onScrub(val) {{ playing = false; document.getElementById("playBtn").textContent = "Oynat"; prog = val / 100; draw3D(); }}
function resetCam() {{ camYaw = 0.65; camPitch = 0.48; draw3D(); }}
function togglePlay() {{
  playing = !playing;
  document.getElementById("playBtn").textContent = playing ? "Duraklat" : "Oynat";
  if (playing) {{ if (prog >= 1.0) prog = 0.0; lastFrameT = performance.now(); requestAnimationFrame(tick); }}
}}
function tick(now) {{
  if (!playing) return;
  const dt = Math.min(0.1, (now - lastFrameT) / 1000.0);
  lastFrameT = now;
  const sureSn = Math.max(8.0, IZ_3B.length * 0.55);
  prog = Math.min(1.0, prog + (dt * playSpeed) / sureSn);
  document.getElementById("scrub").value = Math.round(prog * 100);
  draw3D();
  if (prog < 1.0) requestAnimationFrame(tick);
  else {{ playing = false; document.getElementById("playBtn").textContent = "Oynat"; }}
}}

const cv = document.getElementById("canvas3d");
if (cv) {{
  cv.addEventListener("mousedown", e => {{ drag = true; lx = e.clientX; ly = e.clientY; }});
  window.addEventListener("mouseup", () => drag = false);
  window.addEventListener("mousemove", e => {{
    if (!drag) return;
    camYaw += (e.clientX - lx) * 0.008;
    camPitch = Math.max(0.12, Math.min(1.35, camPitch + (e.clientY - ly) * 0.008));
    lx = e.clientX; ly = e.clientY; draw3D();
  }});
}}

function applyTheme(t) {{
  document.documentElement.setAttribute("data-theme", t);
  const b = document.getElementById("themeBtn");
  if (b) b.textContent = t === "dark" ? "Açık Tema" : "Koyu Tema";
  setSpeed(playSpeed);
}}
function toggleTheme() {{
  const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  localStorage.setItem("iha_tema", next);
  applyTheme(next);
}}
applyTheme(localStorage.getItem("iha_tema") || "light");
</script>
</body>
</html>"""
    with open(cikti, "w", encoding="utf-8") as f:
        f.write(sayfa)
    return cikti


def png_rapor_dene(satirlar, ozet, cikti="kara_kutu_rapor.png"):
    """matplotlib kuruluysa Apple minimalist estetiğinde yüksek çözünürlüklü PNG grafik üretir."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None

    gecikmeler = [float(r["gecikme_ms"]) for r in satirlar[-20:]]
    guvenler = [float(r["guven"]) * 100.0 for r in satirlar[-20:]]
    fig, eksenler = plt.subplots(1, 3, figsize=(14, 4.4), facecolor="#FFFFFF")
    fig.suptitle(
        "Türkçe Sesli İHA — Kara Kutu Uçuş Denetim Özeti (v5.0)",
        fontsize=13.5, fontweight="bold", color="#1D1D1F", y=0.98,
    )

    for ax in eksenler:
        ax.set_facecolor("#FBFBFD")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color("#D2D2D7")
        ax.spines["bottom"].set_color("#D2D2D7")
        ax.tick_params(colors="#6E6E73", labelsize=9)
        ax.grid(axis="y", color="#E8E8ED", linestyle="-", linewidth=0.8)
        ax.set_axisbelow(True)

    eksenler[0].bar(range(1, len(gecikmeler) + 1), gecikmeler, color="#0071E3", width=0.62)
    eksenler[0].set_title("Çıkarım Gecikmesi (ms)", fontsize=10.5, fontweight="semibold", color="#1D1D1F", pad=10)
    eksenler[0].set_xlabel("Komut #", color="#6E6E73", fontsize=9)
    eksenler[0].set_ylabel("ms", color="#6E6E73", fontsize=9)

    eksenler[1].bar(range(1, len(guvenler) + 1), guvenler, color="#1D1D1F", width=0.62)
    eksenler[1].set_ylim(0, 105)
    eksenler[1].set_title("Model Güven Skoru (%)", fontsize=10.5, fontweight="semibold", color="#1D1D1F", pad=10)
    eksenler[1].set_xlabel("Komut #", color="#6E6E73", fontsize=9)
    eksenler[1].set_ylabel("%", color="#6E6E73", fontsize=9)

    etiketler = ["Uygulandı", "Güvenlik Reddi", "İptal"]
    degerler = [ozet["uygulandi"], ozet["red"], ozet["iptal"]]
    eksenler[2].bar(etiketler, degerler, color=["#1E8E3E", "#D93025", "#B25E09"], width=0.52)
    eksenler[2].set_title("Güvenlik ve Onay Kararları", fontsize=10.5, fontweight="semibold", color="#1D1D1F", pad=10)
    eksenler[2].set_ylabel("Adet", color="#6E6E73", fontsize=9)

    plt.tight_layout(rect=[0, 0, 1, 0.92])
    plt.savefig(cikti, dpi=180, facecolor="#FFFFFF")
    plt.close(fig)
    return cikti


def raporla(dosya="ucus_kaydi.csv"):
    satirlar = kayitlari_oku(dosya)
    gecikmeler = [float(r["gecikme_ms"]) for r in satirlar]
    guvenler = [float(r["guven"]) for r in satirlar]
    uygulandi = sum(1 for r in satirlar if r["uygulandi"].strip().lower() == "true")
    iptal = sum(1 for r in satirlar if r["guvenlik"].strip() == "IPTAL")
    red = len(satirlar) - uygulandi - iptal
    yollar = Counter(r["yol"] for r in satirlar)
    red_sebepleri = Counter(r["guvenlik"] for r in satirlar if r["uygulandi"].strip().lower() != "true")

    ozet = {
        "toplam": len(satirlar),
        "uygulandi": uygulandi,
        "red": red,
        "iptal": iptal,
        "ort_ms": statistics.mean(gecikmeler),
        "medyan_ms": statistics.median(gecikmeler),
        "maks_ms": max(gecikmeler),
        "ort_guven": statistics.mean(guvenler),
        "yollar": yollar,
    }

    print("================ KARA KUTU UÇUŞ DENETİM RAPORU ================")
    print(f"Dosya            : {dosya}")
    print(f"Toplam Kayıt     : {ozet['toplam']}")
    print(f"Uygulanan        : {uygulandi} (%{uygulandi/len(satirlar)*100:.1f})")
    print(f"Güvenlik Reddi   : {red} (%{red/len(satirlar)*100:.1f})")
    print(f"Kullanıcı İptal  : {iptal}")
    print(f"Gecikme (ms)     : Ort {ozet['ort_ms']:.1f} | Medyan {ozet['medyan_ms']:.1f} | Maks {ozet['maks_ms']:.1f}")
    print(f"Ortalama Güven   : %{ozet['ort_guven']*100:.1f}")
    print(f"Mimari Yollar    : {dict(yollar)}")
    if red_sebepleri:
        print("Engelleme Sebepleri:")
        for sebep, adet in red_sebepleri.most_common(5):
            print(f"  - [{adet}x] {sebep}")

    html_yol = html_rapor_olustur(satirlar, ozet)
    png_yol = png_rapor_dene(satirlar, ozet)
    print(f"\nİnteraktif Grafik Raporu : {html_yol}")
    if png_yol:
        print(f"Yüksek Çözünürlüklü PNG  : {png_yol}")


if __name__ == "__main__":
    hedef = sys.argv[1] if len(sys.argv) > 1 else "ucus_kaydi.csv"
    raporla(hedef)
