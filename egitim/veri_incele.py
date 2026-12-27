"""Ham veri setlerinin yapısını ve dağılımını özetler (eşik kararı ve rapor için)."""
from pathlib import Path
import pandas as pd

HAM = Path(__file__).resolve().parent.parent / "veri" / "ham"
pd.set_option("display.width", 160, "display.max_colwidth", 90)


def baslik(s):
    print(f"\n{'=' * 70}\n{s}\n{'=' * 70}")


# ---------------- Türkçe ----------------
baslik("TÜRKÇE: tr_film_yorumlari.csv")
tr = pd.read_csv(HAM / "tr_film_yorumlari.csv")
print("Satır x sütun:", tr.shape)
print("Sütunlar / tipler:\n", tr.dtypes.to_string())
print("\nEksik değerler:\n", tr.isna().sum().to_string())
puan_sutunu, yorum_sutunu = "puan", "comment"
print("\nHam 'point' değerleri (ilk 10 farklı):", tr["point"].unique()[:10].tolist())
tr["puan"] = pd.to_numeric(tr["point"].astype(str).str.replace(",", "."), errors="coerce")
print("Sayıya çevrilemeyen puan:", tr["puan"].isna().sum())
tr["comment"] = tr["comment"].astype(str).str.split().str.join(" ")  # fazla boşluk/satır sonu
print("Boş yorum:", (tr["comment"].str.len() == 0).sum())

print("\nPuan değerleri (adet, %):")
vc = tr[puan_sutunu].value_counts().sort_index()
print(pd.DataFrame({"adet": vc, "%": (vc / len(tr) * 100).round(1)}).to_string())

uz = tr[yorum_sutunu].astype(str).str.split().str.len()
print("\nYorum uzunluğu (kelime):\n", uz.describe().round(1).to_string())
print("Tekrarlanan yorum sayısı:", tr[yorum_sutunu].duplicated().sum())

for f in ["film_name"]:
    print(f"\nFilm sütunu: {f!r} — farklı film sayısı: {tr[f].nunique()}")
    print("En çok yorum alan 15 film:\n", tr[f].value_counts().head(15).to_string())

print("\nHer puan değerinden örnek yorum:")
for p in sorted(tr[puan_sutunu].dropna().unique()):
    ornek = tr.loc[tr[puan_sutunu] == p, yorum_sutunu].astype(str)
    ornek = ornek[ornek.str.len().between(40, 160)].head(2)
    for o in ornek:
        print(f"  [{p}] {o}")

# ---------------- İngilizce ----------------
baslik("İNGİLİZCE: SST-5")
for bol in ("train", "dev", "test"):
    df = pd.read_json(HAM / f"sst5_{bol}.jsonl", lines=True)
    print(f"\n{bol}: {df.shape}, sütunlar: {list(df.columns)}")
    if bol == "train":
        print(df.head(3).to_string())
    print(df.groupby(["label", "label_text"]).size().to_string())
