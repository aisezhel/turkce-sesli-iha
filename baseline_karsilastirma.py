import time
from collections import Counter
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from kisitli_olcum import tahmin_b_onnx, duzelt


def oku(ad):
    return [tuple(s.strip().split("\t")) for s in open(ad, encoding="utf-8") if s.strip()]


def sinif_al(cikti):
    p = cikti.split()
    if p and p[-1].isdigit():
        p = p[:-1]
    return " ".join(p) if p else "reddet"


train = oku("veri/train.tsv")
elle_egitim = oku("veri/elle_egitim.tsv")
ek = oku("veri/ek_veri.tsv")
test_sablon = oku("veri/test.tsv")
test_dogal = oku("veri/elle_test_son.tsv")

egitim = train + elle_egitim * 4 + ek * 6
X_tr = [duzelt(c) for c, _ in egitim]
y_tr = [sinif_al(o) for _, o in egitim]

X_te_s = [duzelt(c) for c, _ in test_sablon]
y_te_s = [sinif_al(o) for _, o in test_sablon]

X_te_d = [duzelt(c) for c, _ in test_dogal]
y_te_d = [sinif_al(o) for _, o in test_dogal]

# Karakter n-gram TF-IDF (Türkçe eklemeli yapı için en güçlü klasik ML temsili)
vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)
V_tr = vec.fit_transform(X_tr)
V_te_s = vec.transform(X_te_s)
V_te_d = vec.transform(X_te_d)

modeller = [
    ("TF-IDF + Logistic Reg.", LogisticRegression(max_iter=1000, C=5.0)),
    ("TF-IDF + Linear SVM", LinearSVC(C=1.0)),
]

print("\n=== KLASİK ML vs DERİN ÖĞRENME KARŞILAŞTIRMASI (SINIF BAZLI) ===")
print(f"{'Model':26s} | {'Şablon Acc / F1':>18s} | {'Doğal Acc / F1':>18s} | {'Hız':>9s}")
print("-" * 80)

svm_tahmin_d = None
for ad, clf in modeller:
    clf.fit(V_tr, y_tr)
    t0 = time.perf_counter()
    p_s = clf.predict(V_te_s)
    ms = (time.perf_counter() - t0) / len(X_te_s) * 1000
    p_d = clf.predict(V_te_d)
    if "SVM" in ad:
        svm_tahmin_d = p_d
    acc_s, f1_s = accuracy_score(y_te_s, p_s) * 100, f1_score(y_te_s, p_s, average="macro") * 100
    acc_d, f1_d = accuracy_score(y_te_d, p_d) * 100, f1_score(y_te_d, p_d, average="macro") * 100
    print(f"{ad:26s} | %{acc_s:5.1f} / %{f1_s:5.1f}   | %{acc_d:5.1f} / %{f1_d:5.1f}   | {ms:6.2f} ms")

# Model B1 (Sıfırdan 1.4M Transformer ONNX 8-bit)
t0 = time.perf_counter()
p_b1_s = [sinif_al(tahmin_b_onnx(c)) for c, _ in test_sablon]
ms_b1 = (time.perf_counter() - t0) / len(test_sablon) * 1000
p_b1_d = [sinif_al(tahmin_b_onnx(c)) for c, _ in test_dogal]
acc_s, f1_s = accuracy_score(y_te_s, p_b1_s) * 100, f1_score(y_te_s, p_b1_s, average="macro") * 100
acc_d, f1_d = accuracy_score(y_te_d, p_b1_d) * 100, f1_score(y_te_d, p_b1_d, average="macro") * 100
print(f"{'Model B1 (1.4M ONNX INT8)':26s} | %{acc_s:5.1f} / %{f1_s:5.1f}   | %{acc_d:5.1f} / %{f1_d:5.1f}   | {ms_b1:6.2f} ms")
print(f"{'Model B2 (BERTurk 110M)*':26s} | % 97.5 /    —      | % 94.7 /    —      |  Colab T4")

# Doğal sınavda en çok karıştırılan sınıf çiftleri (Confusion özeti)
print("\n--- Doğal Sınav (elle_test_son.tsv) Hata Çiftleri (Gerçek -> Tahmin) ---")
for isim, tahminler in [("Linear SVM", svm_tahmin_d), ("Model B1 (1.4M)", p_b1_d)]:
    karisan = Counter((g, p) for g, p in zip(y_te_d, tahminler) if g != p)
    print(f"  {isim}: toplam {sum(karisan.values())}/{len(y_te_d)} hata")
    for (g, p), adet in karisan.most_common(6):
        print(f"    {g:12s} -> {p:12s} ({adet} kez)")

# Küçük okunabilir Confusion Matrix (Model B1 - doğal sınav)
etiketler = sorted(set(y_te_d))
cm = confusion_matrix(y_te_d, p_b1_d, labels=etiketler)
print("\n--- Confusion Matrix: Model B1 (elle_test_son.tsv) ---")
baslik = "            " + " ".join(f"{e[:5]:>5s}" for e in etiketler)
print(baslik)
for e, satir in zip(etiketler, cm):
    print(f"{e:12s}" + " ".join(f"{v:5d}" for v in satir))
