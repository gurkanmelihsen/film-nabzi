"""Ham veriyi temizler, 3 sınıfa etiketler ve eğitim/doğrulama/test olarak böler.

TR eşikleri:
  olumsuz: puan <= 2.0 | nötr: puan == 3.0 | olumlu: puan >= 3.5
  2.5 puanı çıkarılır (içerikten bağımsız varsayılan değer olduğuna dair güçlü işaret).
EN: SST-5 -> 0,1 olumsuz | 2 nötr | 3,4 olumlu. Hazır train/dev/test bölmeleri korunur.
"""
from pathlib import Path
import json
import pandas as pd
from sklearn.model_selection import train_test_split

from metin import temizle

KOK = Path(__file__).resolve().parent.parent
HAM, CIKTI = KOK / "veri" / "ham", KOK / "veri" / "islenmis"
TOHUM = 42
GECERLI_PUANLAR = {0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0}


def tr_etiket(p: float):
    if p <= 2.0:
        return "olumsuz"
    if p == 3.0:
        return "nötr"
    if p >= 3.5:
        return "olumlu"
    return None  # 2.5


def hazirla_tr(rapor: dict) -> None:
    df = pd.read_csv(HAM / "tr_film_yorumlari.csv")
    adim = {"ham": len(df)}
    df["puan"] = pd.to_numeric(df["point"].astype(str).str.replace(",", "."), errors="coerce")
    df = df[df["puan"].isin(GECERLI_PUANLAR)]
    adim["buçuk dışı puanlar çıkarıldı"] = len(df)
    df["metin"] = df["comment"].map(lambda s: temizle(s, "tr"))
    df = df[df["metin"].str.split().str.len() >= 3]
    adim["3 kelimeden kısa/boş çıkarıldı"] = len(df)
    df = df.drop_duplicates("metin")
    adim["tekrarlar çıkarıldı"] = len(df)
    df["etiket"] = df["puan"].map(tr_etiket)
    df = df.dropna(subset=["etiket"])
    adim["2.5 puan çıkarıldı"] = len(df)

    df = df[["metin", "etiket", "puan", "film_name"]].rename(columns={"film_name": "film"})
    egitim, test = train_test_split(df, test_size=0.20, stratify=df["etiket"], random_state=TOHUM)
    egitim, dogrulama = train_test_split(egitim, test_size=0.125, stratify=egitim["etiket"],
                                         random_state=TOHUM)  # toplamın %10'u
    yaz("tr", {"egitim": egitim, "dogrulama": dogrulama, "test": test}, adim, rapor)


def hazirla_en(rapor: dict) -> None:
    harita = {0: "olumsuz", 1: "olumsuz", 2: "nötr", 3: "olumlu", 4: "olumlu"}
    bolumler, adim = {}, {}
    for ad, dosya in (("egitim", "train"), ("dogrulama", "dev"), ("test", "test")):
        df = pd.read_json(HAM / f"sst5_{dosya}.jsonl", lines=True)
        df["metin"] = df["text"].map(lambda s: temizle(s, "en"))
        df["etiket"] = df["label"].map(harita)
        bolumler[ad] = df[["metin", "etiket"]]
        adim[ad] = len(df)
    yaz("en", bolumler, adim, rapor)


def hazirla_imdb(rapor: dict) -> None:
    """IMDb: 25K eğitim + 25K test, ikili. Eğitimin %10'u doğrulamaya ayrılır."""
    harita = {0: "olumsuz", 1: "olumlu"}
    bolumler, adim = {}, {}
    for ad in ("train", "test"):
        df = pd.read_parquet(HAM / f"imdb_{ad}.parquet")
        df["metin"] = df["text"].str.replace("<br />", " ", regex=False).map(lambda s: temizle(s, "en"))
        df["etiket"] = df["label"].map(harita)
        adim[f"{ad}_ham"] = len(df)
        df = df.drop_duplicates("metin")
        adim[f"{ad}_tekrarsiz"] = len(df)
        bolumler[ad] = df[["metin", "etiket"]]
    egitim, dogrulama = train_test_split(bolumler["train"], test_size=0.10,
                                         stratify=bolumler["train"]["etiket"], random_state=TOHUM)
    yaz("imdb", {"egitim": egitim, "dogrulama": dogrulama, "test": bolumler["test"]}, adim, rapor)


def yaz(dil, bolumler, adim, rapor):
    CIKTI.mkdir(parents=True, exist_ok=True)
    rapor[dil] = {"temizlik_adimlari": adim, "bolumler": {}}
    for ad, df in bolumler.items():
        df.to_csv(CIKTI / f"{dil}_{ad}.csv", index=False)
        rapor[dil]["bolumler"][ad] = {"adet": len(df), **df["etiket"].value_counts().to_dict()}
    print(f"\n[{dil}]", json.dumps(rapor[dil], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    import sys
    secim = sys.argv[1:] or ["tr", "en", "imdb"]
    ozet_yolu = KOK / "modeller" / "veri_ozeti.json"
    rapor = json.loads(ozet_yolu.read_text(encoding="utf-8")) if ozet_yolu.exists() else {}
    for ad, fonk in (("tr", hazirla_tr), ("en", hazirla_en), ("imdb", hazirla_imdb)):
        if ad in secim:
            fonk(rapor)
    (KOK / "modeller").mkdir(exist_ok=True)
    ozet_yolu.write_text(
        json.dumps(rapor, ensure_ascii=False, indent=2), encoding="utf-8")
