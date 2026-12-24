import random

random.seed(42)

BIRLER = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
ONLAR = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]


def sayi_yaz(n):
    if n >= 100:
        yuz = "" if n // 100 == 1 else BIRLER[n // 100] + " "
        kalan = sayi_yaz(n % 100) if n % 100 else ""
        return (yuz + "yüz " + kalan).strip()
    return (ONLAR[n // 10] + " " + BIRLER[n % 10]).strip()


def tr_buyuk(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def sayi_ifadesi(liste=None):
    n = random.choice(liste if liste else list(range(1, 31)) + [40, 50, 100])
    if n >= 100 or random.random() < 0.5:
        return n, sayi_yaz(n)
    return n, str(n)


def birim():
    return random.choice(["metre", "metre", "m", "metre kadar"])


YONLER = {
    "ileri": ["ileri git", "ileri gel", "ileriye git", "öne git", "ileri doğru git",
              "ilerle", "ileri uç", "ileri sür", "önüne doğru ilerle", "düz devam et"],
    "geri": ["geri git", "geri gel", "geriye git", "geri çekil", "geri çek",
             "arkaya doğru kaç", "geriye süzül", "geri gel biraz"],
    "sag": ["sağa git", "sağa kay", "sağ tarafa git", "sağa kır", "sağa kaydır",
            "sağa doğru uç", "sağ tarafa doğru ilerle", "sağ kanada doğru kay"],
    "sol": ["sola git", "sola kay", "sol tarafa git", "sola kır", "sola kaydır",
            "sola doğru uç", "sol tarafa yanaş", "sol köşeye doğru uç"],
}


def gen_git():
    yon = random.choice(list(YONLER))
    ifade = random.choice(YONLER[yon])
    if random.random() < 0.8:
        n, s = sayi_ifadesi()
        b = birim()
        if random.random() < 0.5:
            return f"{s} {b} {ifade}", f"git {yon} {n}"
        return f"{ifade} {s} {b}", f"git {yon} {n}"
    return ifade, f"git {yon}"


def gen_dikey(eylem, ifadeler):
    ifade = random.choice(ifadeler)
    if random.random() < 0.8:
        n, s = sayi_ifadesi()
        b = birim()
        if random.random() < 0.5:
            return f"{s} {b} {ifade}", f"{eylem} {n}"
        return f"{ifade} {s} {b}", f"{eylem} {n}"
    return ifade, eylem


def gen_yuksel():
    return gen_dikey("yuksel", ["yüksel", "yukarı çık", "yukarı git", "irtifa kazan",
                                 "yukarı tırman", "yukarı doğru süzül", "rakımı artır",
                                 "yukarı uç", "yukarı al", "gökyüzüne doğru git"])


def gen_alcal():
    return gen_dikey("alcal", ["alçal", "aşağı in", "aşağı git", "irtifa kaybet",
                                "aşağı süzül", "biraz in", "aşağı sal kendini",
                                "zemine yaklaş", "yere yaklaş", "irtifa düşür"])


def gen_kalk():
    if random.random() < 0.75:
        n, s = sayi_ifadesi()
        k = random.choice([
            "{s} metreye kalk", "{s} metre yüksekliğe havalan",
            "{s} metre kalk", "{s} metreye havalan",
            "kalk {s} metre", "havalan {s} metre", "kalk {s} metreye"
        ])
        return k.format(s=s), f"kalk {n}"
    return random.choice(["kalk", "havalan", "kalkış yap", "yerden kalk", "uçuşa geç"]), "kalk"


def gen_in():
    return random.choice([
        "in", "yere in", "iniş yap", "inişe geç", "yere dokun",
        "yere kon", "inişe başla", "yere iniş yap", "yere inmeni istiyorum",
        "hemen in", "yere otur", "yavaşça in", "iniş gerçekleştir"
    ]), "in"


def gen_eve():
    return random.choice([
        "eve dön", "eve geri dön", "başlangıç noktasına dön",
        "başlangıca dön", "eve git", "eve gel", "geldiğin yere dön",
        "geldiğin yere git", "geldiğin yere geri dön", "kalktığın yere dön",
        "kalkış noktasına dön", "başlangıç noktasına git", "eve dönüş yap"
    ]), "eve_don"


def gen_bekle():
    return random.choice([
        "dur", "bekle", "olduğun yerde bekle", "yerinde dur",
        "hareket etme", "sabit kal", "olduğun yerde kal",
        "kıpırdama", "dur biraz", "bekle biraz", "havada kal",
        "havada bekle", "yerinde kal", "sabit dur"
    ]), "bekle"


def gen_don():
    if random.random() < 0.15:
        return random.choice(["arkanı dön", "geri dön yüzünü", "tam tersine dön"]), "don sag 180"
    yon = random.choice(["sag", "sol"])
    yon_tr = "sağa" if yon == "sag" else "sola"
    aci, s = sayi_ifadesi([15, 30, 45, 60, 90, 120, 180])
    k = random.choice([
        "{s} derece {y} dön", "{y} {s} derece dön",
        "{y} dön {s} derece", "{y} doğru {s} derece dön"
    ])
    return k.format(s=s, y=yon_tr), f"don {yon} {aci}"


def gen_hiz():
    r = random.random()
    if r < 0.25:
        return random.choice(["yavaşla", "biraz yavaşla", "yavaş git", "hızı düşür"]), "hiz 2"
    if r < 0.5:
        return random.choice(["hızlan", "biraz hızlan", "hızlı git", "hızı artır"]), "hiz 6"
    n, s = sayi_ifadesi([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    k = random.choice([
        "hızı {s} yap", "hızı saniyede {s} metre yap",
        "saniyede {s} metre hızla git", "hız {s} olsun"
    ])
    return k.format(s=s), f"hiz {n}"


OLUMSUZ = ["yükselme", "alçalma", "ileri gitme", "geri gitme",
           "sağa gitme", "sola gitme", "kalkma", "inme", "dönme"]
ALAKASIZ = [
    "bana çay getir", "bana kahve getir", "motoru kapat", "motoru çalıştır",
    "motoru aç", "motoru durdur", "hava nasıl", "şarkı aç", "kaç yaşındasın",
    "kamerayı aç", "merhaba", "teşekkürler", "fotoğraf çek", "video kaydet",
    "pil durumu ne", "takla at", "pervaneleri durdur", "kendini kapat",
    "müzik çal", "bugün günlerden ne", "bana hikaye anlat", "ışıkları aç",
    "duvarın içinden geç", "balkona kon", "pencereden çık", "alarm kur",
    "saat kaç", "adın ne", "nasılsın", "yemek tarifi ver", "bülk"
]


def gen_reddet():
    if random.random() < 0.45:
        o = random.choice(OLUMSUZ)
        if random.random() < 0.5:
            n, s = sayi_ifadesi()
            return f"{s} {birim()} {o}", "reddet"
        return o, "reddet"
    return random.choice(ALAKASIZ), "reddet"


ONEK = ["", "", "", "lütfen ", "hadi ", "şimdi ", "tamam ", "bi ", "şöyle ",
        "ya ", "reis ", "kral ", "drone ", "şu an ", "biraz ", "azıcık ", "hafifçe "]
SON = ["", "", "", " lütfen", ".", "!", " bakalım", " ya", " bi", " hemen", " şimdi"]


def gurultu_ekle(c):
    # Whisper'ın küçük duyma hatalarını taklit et (1 harf silme)
    if len(c) > 8 and random.random() < 0.15:
        i = random.randint(1, len(c) - 2)
        if c[i] != " ":
            return c[:i] + c[i + 1:]
    return c


def susle(c):
    c = random.choice(ONEK) + c + random.choice(SON)
    c = gurultu_ekle(c)
    r = random.random()
    if r < 0.6:
        return c
    if r < 0.85:
        return tr_buyuk(c[0]) + c[1:]
    return tr_buyuk(c)


SINIFLAR = [
    ("git", gen_git, 2500), ("yuksel", gen_yuksel, 900), ("alcal", gen_alcal, 900),
    ("kalk", gen_kalk, 700), ("in", gen_in, 500), ("eve_don", gen_eve, 450),
    ("bekle", gen_bekle, 450), ("don", gen_don, 700), ("hiz", gen_hiz, 500),
    ("reddet", gen_reddet, 800),
]

veri = {}
for ad, gen, hedef in SINIFLAR:
    sayac, deneme = 0, 0
    while sayac < hedef and deneme < hedef * 30:
        deneme += 1
        cumle, cikti = gen()
        cumle = susle(cumle)
        if cumle in veri:
            continue
        veri[cumle] = cikti
        sayac += 1
    print(ad, "->", sayac, "örnek")

ornekler = list(veri.items())
random.shuffle(ornekler)
n = len(ornekler)
train = ornekler[: int(n * 0.8)]
val = ornekler[int(n * 0.8): int(n * 0.9)]
test = ornekler[int(n * 0.9):]

for ad, parca in [("train", train), ("val", val), ("test", test)]:
    with open(ad + ".tsv", "w", encoding="utf-8") as f:
        for c, o in parca:
            f.write(c + "\t" + o + "\n")
    print(ad + ".tsv:", len(parca), "satır")
