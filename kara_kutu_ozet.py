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


def svg_cubuk_grafik(baslik, veriler, renk="#38bdf8", genislik=540, yukseklik=210):
    """Dış kütüphane gerektirmeyen temiz SVG çubuk grafiği üretir."""
    if not veriler:
        return ""
    maks = max(v for _, v in veriler) or 1.0
    n = len(veriler)
    sol, alt, ust = 46, 42, 34
    ic_g = genislik - sol - 16
    ic_y = yukseklik - alt - ust
    adim = ic_g / max(n, 1)
    cubuk_g = max(8, min(36, adim * 0.65))

    parcalar = [
        f'<svg viewBox="0 0 {genislik} {yukseklik}" width="100%" style="background:#0f172a;border-radius:12px;border:1px solid #1e293b;">',
        f'<text x="16" y="22" fill="#e2e8f0" font-size="13" font-weight="600" font-family="system-ui,sans-serif">{html.escape(baslik)}</text>',
        f'<line x1="{sol}" y1="{ust + ic_y}" x2="{genislik - 12}" y2="{ust + ic_y}" stroke="#334155" stroke-width="1"/>',
    ]
    for i, (etiket, deger) in enumerate(veriler):
        h = (deger / maks) * ic_y
        x = sol + i * adim + (adim - cubuk_g) / 2
        y = ust + ic_y - h
        parcalar.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cubuk_g:.1f}" height="{h:.1f}" rx="4" fill="{renk}"/>')
        parcalar.append(
            f'<text x="{x + cubuk_g / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" fill="#cbd5e1" font-size="10" font-family="monospace">{deger:.0f}</text>'
        )
        parcalar.append(
            f'<text x="{x + cubuk_g / 2:.1f}" y="{ust + ic_y + 16}" text-anchor="middle" fill="#94a3b8" font-size="10" font-family="system-ui,sans-serif">{html.escape(str(etiket)[:16])}</text>'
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

    svg_gecikme = svg_cubuk_grafik("Komut Başına Çıkarım Gecikmesi (ms)", gecikme_verisi, "#38bdf8")
    svg_guven = svg_cubuk_grafik("Model Güven Skoru (%)", guven_verisi, "#34d399")
    svg_yol = svg_cubuk_grafik("Mimari Yol Dağılımı (Komut Sayısı)", yol_verisi, "#a78bfa")
    svg_karar = svg_cubuk_grafik("Güvenlik & Onay Kararları", karar_verisi, "#f59e0b")

    tablo_satirlari = []
    for i, r in enumerate(reversed(satirlar), 1):
        ok = r["uygulandi"].strip().lower() == "true"
        rozet = '<span class="ok">UYGULANDI</span>' if ok else '<span class="err">ENGELLENDİ</span>'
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
<style>
  body {{ background:#020617; color:#e2e8f0; font-family:system-ui,-apple-system,sans-serif; margin:0; padding:24px; }}
  .wrap {{ max-width:1180px; margin:0 auto; }}
  h1 {{ margin:0 0 6px; font-size:24px; }}
  .sub {{ color:#94a3b8; margin-bottom:20px; font-size:14px; }}
  .cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:12px; margin-bottom:20px; }}
  .card {{ background:#0f172a; border:1px solid #1e293b; border-radius:12px; padding:14px 16px; }}
  .k {{ color:#94a3b8; font-size:12px; text-transform:uppercase; letter-spacing:.05em; }}
  .v {{ font-size:24px; font-weight:700; margin-top:4px; color:#f8fafc; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(460px,1fr)); gap:16px; margin-bottom:22px; }}
  table {{ width:100%; border-collapse:collapse; background:#0f172a; border-radius:12px; overflow:hidden; font-size:13px; }}
  th, td {{ padding:10px 12px; border-bottom:1px solid #1e293b; text-align:left; }}
  th {{ background:#1e293b; color:#cbd5e1; font-weight:600; }}
  code {{ background:#1e293b; padding:2px 6px; border-radius:5px; color:#7dd3fc; }}
  .ok {{ background:#064e3b; color:#6ee7b7; padding:3px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .err {{ background:#7f1d1d; color:#fca5a5; padding:3px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>🛰️ Türkçe Sesli İHA — Kara Kutu Uçuş Denetim Raporu</h1>
  <div class="sub">Kaynak: <code>ucus_kaydi.csv</code> · Toplam {ozet['toplam']} kayıt · Saf ONNX 8-bit Hibrit Sistem (v2.8)</div>
  <div class="cards">
    <div class="card"><div class="k">Toplam Komut</div><div class="v">{ozet['toplam']}</div></div>
    <div class="card"><div class="k">Uygulanan</div><div class="v" style="color:#34d399">{ozet['uygulandi']} (%{ozet['uygulandi']/ozet['toplam']*100:.1f})</div></div>
    <div class="card"><div class="k">Güvenlik Reddi</div><div class="v" style="color:#f87171">{ozet['red']}</div></div>
    <div class="card"><div class="k">Ort. Gecikme</div><div class="v" style="color:#38bdf8">{ozet['ort_ms']:.1f} ms</div></div>
    <div class="card"><div class="k">Ort. Güven</div><div class="v" style="color:#a78bfa">%{ozet['ort_guven']*100:.1f}</div></div>
  </div>
  <div class="grid">
    {svg_gecikme}
    {svg_guven}
    {svg_yol}
    {svg_karar}
  </div>
  <table>
    <thead><tr><th>#</th><th>Zaman</th><th>Yol</th><th>Komut Metni</th><th>Model Çıktısı</th><th>Güven</th><th>Süre</th><th>Onay</th><th>Güvenlik Kararı</th><th>Durum</th></tr></thead>
    <tbody>{"".join(tablo_satirlari)}</tbody>
  </table>
</div>
</body>
</html>"""
    with open(cikti, "w", encoding="utf-8") as f:
        f.write(sayfa)
    return cikti


def png_rapor_dene(satirlar, ozet, cikti="kara_kutu_rapor.png"):
    """matplotlib kuruluysa rapor için yüksek çözünürlüklü PNG grafik de üretir."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None

    gecikmeler = [float(r["gecikme_ms"]) for r in satirlar[-20:]]
    guvenler = [float(r["guven"]) * 100.0 for r in satirlar[-20:]]
    fig, eksenler = plt.subplots(1, 3, figsize=(14, 4.2))
    fig.suptitle("Türkçe Sesli İHA — Kara Kutu Uçuş Denetim Özeti (v2.8)", fontsize=13, fontweight="bold")

    eksenler[0].bar(range(1, len(gecikmeler) + 1), gecikmeler, color="#0284c7")
    eksenler[0].set_title("Çıkarım Gecikmesi (ms)")
    eksenler[0].set_xlabel("Komut #")
    eksenler[0].set_ylabel("ms")

    eksenler[1].bar(range(1, len(guvenler) + 1), guvenler, color="#059669")
    eksenler[1].set_ylim(0, 105)
    eksenler[1].set_title("Model Güven Skoru (%)")
    eksenler[1].set_xlabel("Komut #")
    eksenler[1].set_ylabel("%")

    etiketler = ["Uygulandı", "Güvenlik Reddi", "İptal"]
    degerler = [ozet["uygulandi"], ozet["red"], ozet["iptal"]]
    eksenler[2].bar(etiketler, degerler, color=["#16a34a", "#dc2626", "#d97706"])
    eksenler[2].set_title("Güvenlik & Onay Kararları")
    eksenler[2].set_ylabel("Adet")

    plt.tight_layout()
    plt.savefig(cikti, dpi=160)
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
    print(f"\n✅ İnteraktif Grafik Raporu : {html_yol}")
    if png_yol:
        print(f"✅ Yüksek Çözünürlüklü PNG  : {png_yol}")


if __name__ == "__main__":
    hedef = sys.argv[1] if len(sys.argv) > 1 else "ucus_kaydi.csv"
    raporla(hedef)
