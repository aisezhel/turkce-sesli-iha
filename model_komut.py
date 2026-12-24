import re
import torch
import torch.nn as nn


class KucukTransformer(nn.Module):
    # Colab'da yazdığımız modelin birebir aynısı olmalı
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
    m = metin.replace("İ", "i").replace("I", "ı").lower()
    return re.sub(r"[^\w\s]", "", m).strip()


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


def ayristir(cikti):
    """Model çıktısını sözlüğe çevirir. (komut, eksik_alan) döner.
    Biçim bozuksa (None, None) döner."""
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
        if len(t) != 3 or t[1] not in ("sag", "sol") or not t[2].isdigit():
            return None, None
        return {"eylem": "don", "yon": t[1], "aci": int(t[2])}, None
    elif e == "hiz":
        if len(t) != 2 or not t[1].isdigit():
            return None, None
        return {"eylem": "hiz", "deger": int(t[1])}, None
    else:
        return None, None            # "reddet" ya da tanınmayan çıktı

    if sayi is None:
        return komut, alan           # sayı eksik, sonra sorulacak
    if not sayi.isdigit():
        return None, None
    komut[alan] = int(sayi)
    return komut, None


if __name__ == "__main__":
    ornekler = [
        "on metre ileri git", "yüz metre yüksel", "yere in", "eve dön",
        "biraz yukarı çık", "bana kahve getir", "hafifçe yüksel bakalım",
        "kalktığın noktaya git", "güvenli bi şekilde yere otur",
    ]
    for o in ornekler:
        ham = tahmin(o)
        print(f"{o!r:40s} -> {ham!r:20s} -> {ayristir(ham)}")
