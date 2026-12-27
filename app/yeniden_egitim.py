"""Admin panelinden yeniden eğitim.

Eğitim verisi = orijinal eğitim + doğrulama bölümleri + admin'in etiketini onayladığı/düzelttiği
kullanıcı yorumları. Model ayarları ilk eğitimde doğrulama setiyle seçilenlerdir (modeller/*_metrikler.json).
Yeni model, mevcut modelle AYNI test setinde karşılaştırılır; makro-F1 0.01'den fazla düşerse
uygulanmaz (yanlış etiketlenmiş birkaç yorum modeli bozmasın diye).
Ağır bir iş olduğu için arka plandaki tek bir iş parçacığında çalışır; aynı anda tek eğitim olur.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
import traceback
from pathlib import Path

import joblib
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import accuracy_score, f1_score

import ayarlar
import veritabani
from egit import pipeline as pipeline_olustur  # eğitimdeki pipeline tanımının aynısı
from metin import olumsuzluk_isaretle, temizle

DOSYA_ONEKI = {"tr": "tr", "en": "imdb"}
MAKS_DUSUS = 0.01

durum: dict[str, dict] = {}
_kilit = threading.Lock()


def calisiyor_mu() -> bool:
    return any(d.get("durum") == "calisiyor" for d in durum.values())


def baslat(dil: str, servis) -> bool:
    with _kilit:
        if calisiyor_mu():
            return False
        durum[dil] = {"durum": "calisiyor", "baslangic": time.strftime("%H:%M:%S"), "adim": "Hazırlanıyor"}
    threading.Thread(target=_calistir, args=(dil, servis), daemon=True).start()
    return True


def _adim(dil, metin):
    durum[dil]["adim"] = metin


def _calistir(dil: str, servis) -> None:
    t0 = time.time()
    try:
        onek = DOSYA_ONEKI[dil]
        veri = Path(ayarlar.EGITIM_VERISI)
        modeller = Path(ayarlar.MODEL_KLASORU)
        secilen = json.loads((modeller / f"{onek}_metrikler.json").read_text(encoding="utf-8"))["secilen"]

        _adim(dil, "Veri okunuyor")
        egitim = pd.concat([pd.read_csv(veri / f"{onek}_egitim.csv"),
                            pd.read_csv(veri / f"{onek}_dogrulama.csv")])[["metin", "etiket"]]
        test = pd.read_csv(veri / f"{onek}_test.csv")
        gecerli = {"olumsuz", "nötr", "olumlu"} if dil == "tr" else {"olumsuz", "olumlu"}
        with veritabani.islem() as bag:
            duzeltmeler = pd.read_sql_query(
                "SELECT metin, admin_etiketi AS etiket FROM yorumlar "
                "WHERE dil = ? AND admin_etiketi IS NOT NULL AND kaynak = 'kullanici'", bag, params=(dil,))
        duzeltmeler = duzeltmeler[duzeltmeler.etiket.isin(gecerli)]
        duzeltmeler["metin"] = duzeltmeler.metin.map(lambda s: temizle(s, dil))
        tum = pd.concat([egitim, duzeltmeler], ignore_index=True)
        # Mevcut model olumsuzluk işaretlemeyle eğitildiyse yenisi de öyle eğitilir
        isaretli = getattr(servis.modeller[dil].pipeline, "olumsuzluk_isaretli", False)
        hazirla = (lambda seri: seri.map(lambda s: olumsuzluk_isaretle(str(s), dil))) if isaretli else (lambda seri: seri)

        adet = f"{len(tum):,}".replace(",", ".")  # Türkçe binlik ayracı
        _adim(dil, f"Eğitiliyor ({adet} yorum, {len(duzeltmeler)} admin etiketi)")
        p = pipeline_olustur(secilen["model"], secilen["ozellik"], secilen["C"])
        if secilen["model"] == "LinearSVC":
            p.steps[-1] = ("clf", CalibratedClassifierCV(p.steps[-1][1], cv=5))
        p.fit(hazirla(tum.metin), tum.etiket)
        p.olumsuzluk_isaretli = isaretli

        _adim(dil, "Test setinde karşılaştırılıyor")
        siniflar = sorted(gecerli, key=["olumsuz", "nötr", "olumlu"].index)
        yeni_tahmin = p.predict(hazirla(test.metin))
        eski_tahmin = servis.modeller[dil].pipeline.predict(hazirla(test.metin))
        olc = lambda t: {"dogruluk": round(accuracy_score(test.etiket, t), 4),
                         "makro_f1": round(f1_score(test.etiket, t, labels=siniflar, average="macro"), 4)}
        yeni, eski = olc(yeni_tahmin), olc(eski_tahmin)
        uygulandi = yeni["makro_f1"] >= eski["makro_f1"] - MAKS_DUSUS

        if uygulandi:
            _adim(dil, "Model kaydediliyor")
            hedef = modeller / f"{onek}_model.joblib"
            gecici = hedef.with_suffix(".joblib.yeni")
            joblib.dump(p, gecici, compress=3)
            shutil.copy2(hedef, hedef.with_suffix(".joblib.onceki"))   # geri dönüş için yedek
            os.replace(gecici, hedef)                                   # atomik değiştirme
            servis.yukle(dil)

        aciklama = ("Uygulandı" if uygulandi else
                    f"Uygulanmadı: makro-F1 {eski['makro_f1']} → {yeni['makro_f1']} (izin verilen düşüş {MAKS_DUSUS})")
        with veritabani.islem() as bag:
            bag.execute("""INSERT INTO model_surumleri (dil, aciklama, egitim_adedi, duzeltme_adedi, metrikler)
                           VALUES (?,?,?,?,?)""",
                        (dil, aciklama, len(tum), len(duzeltmeler),
                         json.dumps({"yeni": yeni, "eski": eski, "sure_sn": round(time.time() - t0)},
                                    ensure_ascii=False)))
        durum[dil] = {"durum": "bitti", "mesaj": f"{aciklama}. Süre: {round(time.time() - t0)} sn.",
                      "uygulandi": uygulandi}
    except Exception as e:  # admin ekranında gösterilir
        traceback.print_exc()
        durum[dil] = {"durum": "hata", "mesaj": f"{type(e).__name__}: {e}"}
