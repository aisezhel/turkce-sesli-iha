import re
import torch
import torch.nn as nn

_BIR = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9}
_ON = {"on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50, "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90}
_BIRIM = {"metre", "metreye", "metrelik", "m", "derece", "saniye", "saniyede", "kadar", "buçuk"}


class KucukTransformer(nn.Module):
    def __init__(self, sozluk_boyutu, d_model=128, kafa=4, katman=3, max_uzunluk=128):
        super().__init__()
        self.girdi_gomme = nn.Embedding(sozluk_boyutu, d_model, padding_idx=0)
        self.pozisyon = nn.Embedding(max_uzunluk, d_model)
        self.transformer = nn.Transformer(
            d_model=d_model, nhead=kafa,
            num_encoder_layers=katman, num_decoder_layers=katman,
            dim_feedforward=d_model * 4, dropout=0.1, batch_first=True,
        )
        self.cikis = nn.Linear(d_model, sozluk_boyutu)

    def forward(self, src, tgt):
        S, T = src.size(1), tgt.size(1)
        src_pos = torch.arange(S, device=src.device).unsqueeze(0)
        tgt_pos = torch.arange(T, device=tgt.device).unsqueeze(0)
        src_emb = self.girdi_gomme(src) + self.pozisyon(src_pos)
        tgt_emb = self.girdi_gomme(tgt) + self.pozisyon(tgt_pos)
        tgt_mask = torch.triu(torch.ones(T, T, device=tgt.device, dtype=torch.bool), diagonal=1)
        src_pad = (src == 0)
        tgt_pad = (tgt == 0)
        h = self.transformer(
            src_emb, tgt_emb, tgt_mask=tgt_mask,
            src_key_padding_mask=src_pad, tgt_key_padding_mask=tgt_pad,
            memory_key_padding_mask=src_pad,
        )
        return self.cikis(h)


def duzelt(metin):
    """Türkçe küçük harf + noktalama temizliği + Türkçe Sayı Normalizer ('on beş' -> '15')."""
    m = metin.replace("İ", "i").replace("I", "ı").lower()
    m = re.sub(r"[^\w\s.]", " ", m)
    kelimeler = m.split()
    cikti, i = [], 0
    while i < len(kelimeler):
        k = kelimeler[i]
        if k == "bir" and (i + 1 >= len(kelimeler) or kelimeler[i + 1] not in _BIRIM):
            cikti.append(k)
            i += 1
            continue
        if k in _BIR or k in _ON or k == "yüz":
            toplam, aktif, j = 0, 0, i
            while j < len(kelimeler):
                w = kelimeler[j]
                if w == "yüz":
                    toplam += (aktif if aktif else 1) * 100
                    aktif = 0
                    j += 1
                elif w in _ON:
                    aktif += _ON[w]
                    j += 1
                elif w in _BIR:
                    aktif += _BIR[w]
                    j += 1
                else:
                    break
            toplam += aktif
            if j < len(kelimeler) and kelimeler[j] == "buçuk":
                # Tam sayı komuta güvenli alt yuvarlama (nokta kaybıyla 2.5 -> 25 riskini önler)
                cikti.append(str(toplam))
                j += 1
            else:
                cikti.append(str(toplam))
            i = j
        else:
            cikti.append(k)
            i += 1
    return " ".join(cikti).strip()


kayit = torch.load("komut_modeli.pt", map_location="cpu")
sozluk = kayit["sozluk"]
harf2id = {h: i for i, h in enumerate(sozluk)}
id2harf = {i: h for h, i in harf2id.items()}

model = KucukTransformer(len(sozluk))
model.load_state_dict(kayit["model"])
model.eval()


def kodla(metin):
    return [harf2id.get(h, 3) for h in metin]


@torch.no_grad()
def tahmin_guvenli(cumle):
    """(komut_metni, guven) döner. guven: adımlardaki en düşük olasılık (0-1)."""
    src = torch.tensor([kodla(duzelt(cumle)) or [3]])
    ys = torch.tensor([[1]])
    guvenler = []
    for _ in range(25):
        cikti = model(src, ys)
        olasiliklar = torch.softmax(cikti[:, -1, :], dim=-1)
        en_yuksek, sonraki = olasiliklar.max(dim=-1)
        guvenler.append(en_yuksek.item())
        ys = torch.cat([ys, sonraki.unsqueeze(1)], dim=1)
        if sonraki.item() == 2:
            break
    idler = [i for i in ys[0].tolist()[1:] if i > 3]
    guven = min(guvenler) if guvenler else 0.0
    return "".join(id2harf[i] for i in idler), guven


def tahmin(cumle):
    return tahmin_guvenli(cumle)[0]


def _sayi_cevir(s):
    try:
        v = float(s)
        return int(v) if v.is_integer() else v
    except ValueError:
        return None


def ayristir(cikti):
    """Model çıktısını sözlüğe çevirir. (komut, eksik_alan) döner."""
    t = cikti.split()
    if not t:
        return None, None
    e = t[0]

    if e in ("in", "eve_don", "bekle"):
        return ({"eylem": e}, None) if len(t) == 1 else (None, None)

    if e == "git":
        if len(t) not in (2, 3) or t[1] not in ("ileri", "geri", "sag", "sol"):
            return None, None
        komut = {"eylem": "git", "yon": t[1]}
        sayi = t[2] if len(t) == 3 else None
        alan = "mesafe"
    elif e in ("yuksel", "alcal"):
        if len(t) not in (1, 2):
            return None, None
        komut = {"eylem": e}
        sayi = t[1] if len(t) == 2 else None
        alan = "mesafe"
    elif e == "kalk":
        if len(t) not in (1, 2):
            return None, None
        komut = {"eylem": "kalk"}
        sayi = t[1] if len(t) == 2 else None
        alan = "irtifa"
    elif e == "don":
        if len(t) != 3 or t[1] not in ("sag", "sol"):
            return None, None
        aci = _sayi_cevir(t[2])
        return ({"eylem": "don", "yon": t[1], "aci": aci}, None) if aci is not None else (None, None)
    elif e == "hiz":
        if len(t) != 2:
            return None, None
        deger = _sayi_cevir(t[1])
        return ({"eylem": "hiz", "deger": deger}, None) if deger is not None else (None, None)
    else:
        return None, None

    if sayi is None:
        return komut, alan
    deger = _sayi_cevir(sayi)
    if deger is None:
        return None, None
    komut[alan] = deger
    return komut, None


if __name__ == "__main__":
    ornekler = [
        "yirmi üç metre ileri git", "iki buçuk metre yüksel", "yüz metre yüksel",
        "güvenli bi şekilde yere otur", "kalktığın noktaya git", "bana kahve getir",
    ]
    for o in ornekler:
        ham, g = tahmin_guvenli(o)
        print(f"{o!r:35s} -> {ham!r:16s} (%{g*100:.1f}) -> {ayristir(ham)}")
