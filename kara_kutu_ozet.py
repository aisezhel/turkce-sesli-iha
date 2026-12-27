import csv
import html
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


def html_rapor_olustur(satirlar, ozet, cikti="kara_kutu_rapor.html"):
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
  <div class="sub">Kaynak: <code>ucus_kaydi.csv</code> · Toplam {ozet['toplam']} kayıt · Saf ONNX 8-bit Hibrit Sistem (v3.4)</div>
  <div class="cards">
    <div class="card"><div class="k">Toplam Komut</div><div class="v">{ozet['toplam']}</div></div>
    <div class="card"><div class="k">Uygulanan</div><div class="v" style="color:#137333">{ozet['uygulandi']} (%{ozet['uygulandi']/ozet['toplam']*100:.1f})</div></div>
    <div class="card"><div class="k">Güvenlik Reddi</div><div class="v" style="color:#C5221F">{ozet['red']}</div></div>
    <div class="card"><div class="k">Ortalama Gecikme</div><div class="v" style="color:#0071E3">{ozet['ort_ms']:.1f} ms</div></div>
    <div class="card"><div class="k">Ortalama Güven</div><div class="v">%{ozet['ort_guven']*100:.1f}</div></div>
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
function applyTheme(t) {{
  document.documentElement.setAttribute("data-theme", t);
  const b = document.getElementById("themeBtn");
  if (b) b.textContent = t === "dark" ? "Açık Tema" : "Koyu Tema";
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
        "Türkçe Sesli İHA — Kara Kutu Uçuş Denetim Özeti (v3.4)",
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
