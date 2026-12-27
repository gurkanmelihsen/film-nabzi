"""TF-IDF + Logistic Regression / LinearSVC karşılaştırması ve en iyi modelin kaydı.

Yöntem:
  1) Her dil için {model} x {özellik} x {C} kombinasyonları eğitim setinde eğitilir,
     DOĞRULAMA setinde makro-F1 ile karşılaştırılır (test seti seçimde kullanılmaz).
  2) En iyi kombinasyon eğitim+doğrulama ile yeniden eğitilir, TEST setinde bir kez ölçülür.
  3) Web uygulaması güven oranı gösterdiği için model olasılık vermelidir:
     LinearSVC seçilirse CalibratedClassifierCV ile olasılık kalibrasyonu yapılır.
Kullanım: python egit.py [tr|en|imdb]   (argümansız: ikisi de)
"""
from pathlib import Path
import json, os, sys, time
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix,
                             ConfusionMatrixDisplay, f1_score)
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

KOK = Path(__file__).resolve().parent.parent
VERI, MODEL = KOK / "veri" / "islenmis", KOK / "modeller"
TUM_SINIFLAR = ["olumsuz", "nötr", "olumlu"]
SINIFLAR = TUM_SINIFLAR  # egit() içinde veri setine göre daraltılır (IMDb: 2 sınıf)
BASLIK = {"tr": "Türkçe", "en": "İngilizce (SST-5)", "imdb": "İngilizce (IMDb)"}
C_DEGERLERI = [0.3, 1.0, 3.0]


def ozellikler(tur: str):
    kelime = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_df=0.9, sublinear_tf=True,
                             token_pattern=r"(?u)\b\w+\b")
    if tur == "kelime":
        return kelime
    harf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, sublinear_tf=True,
                           max_features=150_000)
    return FeatureUnion([("kelime", kelime), ("harf", harf)])


def siniflandirici(ad: str, C: float):
    if ad == "LogisticRegression":
        return LogisticRegression(C=C, class_weight="balanced", solver="liblinear", max_iter=1000)
    return LinearSVC(C=C, class_weight="balanced")


def pipeline(model, tur, C):
    return Pipeline([("tfidf", ozellikler(tur)), ("clf", siniflandirici(model, C))])


def metrikler(y, tahmin):
    rapor = classification_report(y, tahmin, labels=SINIFLAR, output_dict=True, zero_division=0)
    return {
        "dogruluk": round(accuracy_score(y, tahmin), 4),
        "makro_f1": round(f1_score(y, tahmin, labels=SINIFLAR, average="macro"), 4),
        "sinif_bazinda": {s: {k: round(rapor[s][k], 4) for k in ("precision", "recall", "f1-score")}
                          | {"destek": int(rapor[s]["support"])} for s in SINIFLAR},
    }


def egit(dil: str) -> dict:
    oku = lambda b: pd.read_csv(VERI / f"{dil}_{b}.csv")
    egitim, dogrulama, test = oku("egitim"), oku("dogrulama"), oku("test")
    global SINIFLAR
    SINIFLAR = [s for s in TUM_SINIFLAR if s in set(egitim.etiket)]
    print(f"\n===== {dil.upper()}  eğitim={len(egitim)} doğrulama={len(dogrulama)} test={len(test)}")

    sonuc = {"dil": dil, "denemeler": []}
    for model in ("LogisticRegression", "LinearSVC"):
        # OZELLIKLER=kelime ortam değişkeniyle yalnızca kelime özellikleri denenebilir (büyük veri, yavaş VM)
        for tur in os.environ.get("OZELLIKLER", "kelime,kelime+harf").split(","):
            for C in C_DEGERLERI:
                t = time.time()
                p = pipeline(model, tur, C).fit(egitim.metin, egitim.etiket)
                m = metrikler(dogrulama.etiket, p.predict(dogrulama.metin))
                kayit = {"model": model, "ozellik": tur, "C": C, "sure_sn": round(time.time() - t, 1),
                         "dogrulama_makro_f1": m["makro_f1"], "dogrulama_dogruluk": m["dogruluk"]}
                sonuc["denemeler"].append(kayit)
                print(f"  {model:18} {tur:11} C={C:<4} makroF1={m['makro_f1']:.4f} "
                      f"doğruluk={m['dogruluk']:.4f} ({kayit['sure_sn']} sn)", flush=True)

    en_iyi = max(sonuc["denemeler"], key=lambda d: d["dogrulama_makro_f1"])
    print(f"  -> seçilen: {en_iyi}")
    tum = pd.concat([egitim, dogrulama])
    p = pipeline(en_iyi["model"], en_iyi["ozellik"], en_iyi["C"])
    if en_iyi["model"] == "LinearSVC":
        p.steps[-1] = ("clf", CalibratedClassifierCV(p.steps[-1][1], cv=5))
    p.fit(tum.metin, tum.etiket)
    tahmin = p.predict(test.metin)

    taban = DummyClassifier(strategy="most_frequent").fit(tum.metin, tum.etiket)
    sonuc["secilen"] = en_iyi
    sonuc["test"] = metrikler(test.etiket, tahmin)
    sonuc["taban_cizgisi_cogunluk_sinifi"] = metrikler(test.etiket, taban.predict(test.metin))
    sonuc["karisiklik_matrisi"] = {"siniflar": SINIFLAR,
                                   "matris": confusion_matrix(test.etiket, tahmin, labels=SINIFLAR).tolist()}

    MODEL.mkdir(exist_ok=True)
    joblib.dump(p, MODEL / f"{dil}_model.joblib", compress=3)
    (MODEL / f"{dil}_metrikler.json").write_text(json.dumps(sonuc, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
    fig, ax = plt.subplots(figsize=(5, 4.2))
    ConfusionMatrixDisplay.from_predictions(test.etiket, tahmin, labels=SINIFLAR, ax=ax,
                                            cmap="Blues", colorbar=False)
    ax.set_title(f"{BASLIK.get(dil, dil)} — test seti karışıklık matrisi")
    ax.set_xlabel("Tahmin"); ax.set_ylabel("Gerçek")
    fig.tight_layout(); fig.savefig(MODEL / f"{dil}_karisiklik_matrisi.png", dpi=150)

    t = sonuc["test"]
    print(f"  TEST: doğruluk={t['dogruluk']} makroF1={t['makro_f1']} | taban doğruluk="
          f"{sonuc['taban_cizgisi_cogunluk_sinifi']['dogruluk']}")
    for s, v in t["sinif_bazinda"].items():
        print(f"    {s:8} P={v['precision']:.3f} R={v['recall']:.3f} F1={v['f1-score']:.3f} n={v['destek']}")
    return sonuc


if __name__ == "__main__":
    for dil in (sys.argv[1:] or ["en", "tr"]):
        egit(dil)
