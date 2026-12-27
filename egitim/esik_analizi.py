"""Uygulamadaki eşiklerin (kısa yorum, sözlük kapsaması, güven) etkisini ölçer.

Eşikler önceden belirlendi (app/tahmin.py); burada TEST setinde ne yaptıkları raporlanır:
  - Gerçek film yorumlarının yüzde kaçı yanlışlıkla "kısa / konu dışı" sayılıyor?
  - Güven eşiği kaç yorumu "belirsiz" yapıyor ve kalanların doğruluğu ne?
Ayrıca elle yazılmış birkaç konu dışı cümle ile servisin davranışı gösterilir.
Kullanım (proje kökünden): python egitim/esik_analizi.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

KOK = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(KOK / "egitim"), str(KOK / "app")]
from tahmin import TahminServisi  # noqa: E402

servis = TahminServisi(KOK / "modeller")
rapor = {}

for dil, dosya in (("tr", "tr_test.csv"), ("en", "imdb_test.csv")):
    df = pd.read_csv(KOK / "veri" / "islenmis" / dosya).sample(3000, random_state=0)
    sonuclar = [servis.tahmin(m, dil) for m in df.metin]
    durumlar = Counter(s.durum for s in sonuclar)
    df["durum"] = [s.durum for s in sonuclar]
    df["tahmin"] = [s.etiket for s in sonuclar]
    degerlendirilen = df[df.durum.isin(["tamam", "belirsiz"])]
    tamam = df[df.durum == "tamam"]
    r = {
        "ornek": len(df),
        "durum_dagilimi_%": {k: round(v / len(df) * 100, 1) for k, v in durumlar.items()},
        "dogruluk_tum_degerlendirilen": round((degerlendirilen.tahmin == degerlendirilen.etiket).mean(), 4),
        "dogruluk_yalniz_emin": round((tamam.tahmin == tamam.etiket).mean(), 4),
        "alan_uyarisi_alan_gercek_yorum_%": round(sum(bool(s.alan_uyarisi) for s in sonuclar) / len(df) * 100, 1),
        "dil_uyarisi_alan_gercek_yorum_%": round(sum(bool(s.dil_uyarisi) for s in sonuclar) / len(df) * 100, 1),
        "dogruluk_belirsizler": round((df[df.durum == "belirsiz"].tahmin
                                       == df[df.durum == "belirsiz"].etiket).mean(), 4),
    }
    rapor[dil] = r
    print(dil, json.dumps(r, ensure_ascii=False))

denemeler = [
    ("tr", "Film harikaydı, oyunculuklar çok iyiydi, kesinlikle tavsiye ederim."),
    ("tr", "Berbat bir senaryo, iki saatimi çöpe attım."),
    ("tr", "Fena değildi ama beklediğim kadar iyi de değildi."),
    ("tr", "Yarın sabah markete gidip ekmek ve süt alacağım."),
    ("tr", "asdasd qweqwe zxczxc"),
    ("tr", "çok iyi"),
    ("tr", "This movie was absolutely wonderful and moving."),
    ("en", "One of the best films I have seen in years, the acting is superb."),
    ("en", "Boring, predictable and way too long. I almost walked out."),
    ("en", "It was okay, some parts were good and some were not."),
    ("en", "The weather is nice today, I will go for a walk."),
    ("en", "Bu film gerçekten çok güzeldi, herkese tavsiye ederim."),
    ("tr", "Bugün işte çok yoruldum, akşam erken yatacağım."),
    ("tr", "Harika, bayıldım, herkese tavsiye ederim."),
    ("en", "My phone battery dies too quickly, very disappointing."),
]
rapor["elle_denemeler"] = []
print()
for dil, metin in denemeler:
    s = servis.tahmin(metin, dil)
    kayit = {"dil": dil, "metin": metin, "durum": s.durum, "etiket": s.etiket, "guven": s.guven,
             "kapsama": s.kapsama, "dil_uyarisi": s.dil_uyarisi, "alan_uyarisi": bool(s.alan_uyarisi),
             "destekleyen": [k for k, _ in s.destekleyen[:4]]}
    rapor["elle_denemeler"].append(kayit)
    print(f"[{dil}] {metin[:55]:55} -> {s.durum:9} {s.etiket or '-':8} güven={s.guven} "
          f"kapsama={s.kapsama} {('DİL' if s.dil_uyarisi else '')} {('ALAN' if s.alan_uyarisi else '')} {kayit['destekleyen']}")

(KOK / "modeller" / "esik_analizi.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
