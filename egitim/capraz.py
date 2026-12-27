"""SST-5 modeli ile IMDb modelinin çapraz-alan (cross-domain) karşılaştırması.

Soru: Hangi İngilizce model, uygulamada kullanıcıların yazacağı yorumlara daha uygun?
Adil karşılaştırma için her iki model de YALNIZCA olumlu/olumsuz örneklerde ölçülür:
  - SST-5 modeli 3 sınıflıdır; ikili karar için olumlu ve olumsuz olasılıklarından büyüğü alınır
    (nötr tahmini ayrıca "nötr deme oranı" olarak raporlanır).
  - SST-5 test setinin nötr örnekleri çıkarılır.
"""
from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

KOK = Path(__file__).resolve().parent.parent
VERI, MODEL = KOK / "veri" / "islenmis", KOK / "modeller"


def ikili_tahmin(model, metinler):
    olasilik = model.predict_proba(metinler)
    siniflar = list(model.classes_)
    i_neg, i_pos = siniflar.index("olumsuz"), siniflar.index("olumlu")
    ikili = np.where(olasilik[:, i_pos] >= olasilik[:, i_neg], "olumlu", "olumsuz")
    notr_orani = float((model.predict(metinler) == "nötr").mean()) if "nötr" in siniflar else None
    return ikili, notr_orani


def main():
    test = {
        "SST-5 testi (kısa eleştirmen cümleleri)":
            pd.read_csv(VERI / "en_test.csv").query("etiket != 'nötr'"),
        "IMDb testi (uzun izleyici yorumları)": pd.read_csv(VERI / "imdb_test.csv"),
    }
    modeller = {"SST-5 modeli": joblib.load(MODEL / "en_model.joblib"),
                "IMDb modeli": joblib.load(MODEL / "imdb_model.joblib")}
    sonuc = []
    for m_ad, m in modeller.items():
        for t_ad, df in test.items():
            tahmin, notr = ikili_tahmin(m, df.metin)
            satir = {"model": m_ad, "test": t_ad, "adet": len(df),
                     "dogruluk": round(accuracy_score(df.etiket, tahmin), 4),
                     "makro_f1": round(f1_score(df.etiket, tahmin, average="macro"), 4),
                     "notr_deme_orani": None if notr is None else round(notr, 4)}
            sonuc.append(satir)
            print(f"{m_ad:13} | {t_ad:42} | n={len(df):5} doğruluk={satir['dogruluk']:.4f} "
                  f"makroF1={satir['makro_f1']:.4f}"
                  + ("" if notr is None else f" | 3 sınıflı tahminde 'nötr' oranı={notr:.2%}"))
    # Uygulamaya benzer kısa metinler: IMDb testinde yorumun yalnızca ilk 25 kelimesi
    kisa = test["IMDb testi (uzun izleyici yorumları)"].copy()
    kisa["metin"] = kisa.metin.str.split().str[:25].str.join(" ")
    for m_ad, m in modeller.items():
        tahmin, _ = ikili_tahmin(m, kisa.metin)
        acc = round(accuracy_score(kisa.etiket, tahmin), 4)
        sonuc.append({"model": m_ad, "test": "IMDb testi, ilk 25 kelime", "adet": len(kisa),
                      "dogruluk": acc, "makro_f1": round(f1_score(kisa.etiket, tahmin, average="macro"), 4)})
        print(f"{m_ad:13} | {'IMDb testi, yalnızca ilk 25 kelime':42} | doğruluk={acc:.4f}")
    (MODEL / "en_capraz_karsilastirma.json").write_text(
        json.dumps(sonuc, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
