"""Hipotez: 2.5 puanı, kullanıcı puan vermediğinde atanan varsayılan değer mi?
Filmi henüz izlemediğini/beklediğini belirten ifadelerin puanlara göre oranına bakar."""
from pathlib import Path
import re, pandas as pd
tr = pd.read_csv(Path(__file__).resolve().parent.parent / "veri/ham/tr_film_yorumlari.csv")
tr["puan"] = pd.to_numeric(tr["point"].str.replace(",", "."))
tr["y"] = tr["comment"].astype(str).str.split().str.join(" ").str.lower()
bekleme = re.compile(r"bekli(?:yorum|yoruz|yom)|merak ed|merakla|sabırsız|izleyece|izlicem|izliycem|fragman|vizyona gir|ne zaman çık|çıksa da")
tr["bekleme"] = tr["y"].str.contains(bekleme)
ana = tr[tr["puan"].isin([0.5,1,1.5,2,2.5,3,3.5,4,4.5,5])]
t = ana.groupby("puan").agg(adet=("y","size"), bekleme_orani=("bekleme","mean"))
t["bekleme_%"] = (t.pop("bekleme_orani")*100).round(1)
print(t.to_string())
print("\nRastgele 12 adet 2.5 puanlı yorum:")
for y in ana[ana.puan==2.5].sample(12, random_state=1)["y"]:
    print("  -", y[:150])
print("\nTam sayı/buçuk dışı puanlar (3.1, 3.9 vb.) toplam:", (~tr.puan.isin(ana.puan.unique())).sum())
