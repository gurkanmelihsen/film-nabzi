"""Olumsuzluk işaretlemenin (metin.olumsuzluk_isaretle) etkisini ölçer ve yeni modeli kaydeder.

Adil karşılaştırma için mevcut modelin seçilmiş ayarları (model, özellik, C) değiştirilmez;
tek fark metne işaretleme uygulanıp uygulanmamasıdır.
  1) Eğitim setinde iki model eğitilir, DOĞRULAMA setinde karşılaştırılır.
  2) İşaretli model eğitim+doğrulama ile yeniden eğitilir, TEST setinde bir kez ölçülür.
  3) Olumsuzluk içeren elle yazılmış kısa cümleler iki modelle denenir.
Yeni model modeller/{dil}_model_olumsuzluk.joblib olarak kaydedilir; eski model silinmez.
Kullanım: python olumsuzluk_deney.py [tr imdb]
"""
import json
import sys

import joblib
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV

import egit
from egit import MODEL, VERI, metrikler, pipeline
from metin import olumsuzluk_isaretle, temizle

DENEME = {
    "tr": [("Hiç de kötü değildi.", "olumlu"), ("Kötü değildi, beğendim.", "olumlu"),
           ("Güzel bir film değildi.", "olumsuz"), ("İyi değil, hiç beğenmedim.", "olumsuz"),
           ("Fena değil ama çok iyi de değil.", "nötr"), ("Film çok güzeldi, bayıldım.", "olumlu"),
           ("Oyunculuk iyiydi ama senaryo çok kötüydü.", "olumsuz"), ("Sıkıcı değildi, keyifle izledim.", "olumlu"),
           ("Abartıldığı kadar iyi değil, ben beğenmedim.", "olumsuz"), ("Berbat bir filmdi.", "olumsuz")],
    "imdb": [("I didn't like it.", "olumsuz"), ("Not bad at all.", "olumlu"), ("It was not good.", "olumsuz"),
             ("I did not enjoy this movie.", "olumsuz"), ("Never boring, I loved it.", "olumlu"),
             ("Not a bad movie, quite enjoyable.", "olumlu"), ("The movie was great, I loved it.", "olumlu"),
             ("Terrible movie, waste of time.", "olumsuz"), ("The acting was good but the plot was awful.", "olumsuz"),
             ("I can't recommend it.", "olumsuz")],
}


def isaretli(seri, dil):
    d = "tr" if dil == "tr" else "en"
    return seri.map(lambda s: olumsuzluk_isaretle(str(s), d))


def main():
    rapor = {}
    for dil in sys.argv[1:] or ["tr", "imdb"]:
        oku = lambda b: pd.read_csv(VERI / f"{dil}_{b}.csv")
        egitim, dogrulama, test = oku("egitim"), oku("dogrulama"), oku("test")
        egit.SINIFLAR = [s for s in egit.TUM_SINIFLAR if s in set(egitim.etiket)]
        ayar = json.loads((MODEL / f"{dil}_metrikler.json").read_text(encoding="utf-8"))["secilen"]
        print(f"\n===== {dil}: {ayar['model']} {ayar['ozellik']} C={ayar['C']}", flush=True)

        sonuc = {"ayar": ayar}
        for ad, donustur in (("isaretsiz", lambda s: s), ("isaretli", lambda s: isaretli(s, dil))):
            p = pipeline(ayar["model"], ayar["ozellik"], ayar["C"]).fit(donustur(egitim.metin), egitim.etiket)
            m = metrikler(dogrulama.etiket, p.predict(donustur(dogrulama.metin)))
            sonuc[f"dogrulama_{ad}"] = {"dogruluk": m["dogruluk"], "makro_f1": m["makro_f1"]}
            print(f"  doğrulama {ad:9} doğruluk={m['dogruluk']} makroF1={m['makro_f1']}", flush=True)

        tum = pd.concat([egitim, dogrulama])
        p = pipeline(ayar["model"], ayar["ozellik"], ayar["C"])
        if ayar["model"] == "LinearSVC":
            p.steps[-1] = ("clf", CalibratedClassifierCV(p.steps[-1][1], cv=5))
        p.fit(isaretli(tum.metin, dil), tum.etiket)
        p.olumsuzluk_isaretli = True   # uygulama bu bayrağa bakarak metni aynı şekilde işaretler
        sonuc["test_isaretli"] = metrikler(test.etiket, p.predict(isaretli(test.metin, dil)))
        print(f"  TEST işaretli doğruluk={sonuc['test_isaretli']['dogruluk']} "
              f"makroF1={sonuc['test_isaretli']['makro_f1']}", flush=True)

        eski = joblib.load(MODEL / f"{dil}_model.joblib")
        d = "tr" if dil == "tr" else "en"
        satirlar = []
        for metin, beklenen in DENEME[dil]:
            t = temizle(metin, d)
            e, y = eski.predict([t])[0], p.predict([olumsuzluk_isaretle(t, d)])[0]
            satirlar.append({"metin": metin, "beklenen": beklenen, "eski": e, "yeni": y})
            print(f"  {metin:45} beklenen={beklenen:8} eski={e:8} yeni={y}")
        sonuc["deneme_cumleleri"] = satirlar
        sonuc["deneme_dogru"] = {"eski": sum(s["eski"] == s["beklenen"] for s in satirlar),
                                 "yeni": sum(s["yeni"] == s["beklenen"] for s in satirlar),
                                 "toplam": len(satirlar)}
        joblib.dump(p, MODEL / f"{dil}_model_olumsuzluk.joblib", compress=3)
        rapor[dil] = sonuc
    (MODEL / "olumsuzluk_deneyi.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
