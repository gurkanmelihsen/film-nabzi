"""Katalogdaki filmlerin IMDb puanlarını ve oy sayılarını bir kez toplar; sonucu imdb_puanlari.json'a yazar.

Kaynaklar (API anahtarı gerekmez, IMDb sayfaları kazınmaz):
  1. Filmin İngilizce Wikipedia maddesi (afis_indir.WIKI_MADDE) -> Wikidata kimliği
  2. Wikidata "IMDb ID" (P345) özelliği -> tt1234567
  3. IMDb'nin kişisel ve ticari olmayan kullanım için yayımladığı veri seti:
     https://datasets.imdbws.com/title.ratings.tsv.gz (puan ve oy sayısı, günlük güncellenir)

Çalıştırma (VM'de, proje klasöründe):
    docker compose exec -T web python imdb_guncelle.py > app/imdb_puanlari.json
Çıktı JSON stdout'a, ilerleme bilgisi stderr'e yazılır.
"""
import csv
import datetime
import gzip
import io
import json
import sys
import time
import urllib.parse

from afis_indir import WIKI_MADDE, api, getir
from katalog_verisi import FILMLER

WIKIDATA = "https://www.wikidata.org/w/api.php"
PUANLAR = "https://datasets.imdbws.com/title.ratings.tsv.gz"
# Wikipedia maddesi IMDb'deki kaydı bulamayan filmler (orijinal ad -> IMDb kimliği)
ELLE = {"Shingeki no Kyojin: The Last Attack": "tt33175825"}


def log(*a):
    print(*a, file=sys.stderr)


def wikidata_kimlikleri(maddeler: list[str]) -> dict[str, str]:
    """Wikipedia madde adı -> Wikidata Q kimliği (yönlendirmeler izlenir)."""
    sonuc = {}
    for i in range(0, len(maddeler), 50):
        parca = maddeler[i:i + 50]
        cevap = api(action="query", titles="|".join(parca), redirects=1, prop="pageprops", ppprop="wikibase_item")
        q = cevap.get("query", {})
        yon = {r["from"]: r["to"] for r in q.get("redirects", []) + q.get("normalized", [])}
        sayfa = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in q.get("pages", [])}
        for m in parca:
            hedef = m
            while hedef in yon:
                hedef = yon[hedef]
            if sayfa.get(hedef):
                sonuc[m] = sayfa[hedef]
        time.sleep(1)
    return sonuc


def imdb_kimlikleri(qler: list[str]) -> dict[str, str]:
    """Wikidata Q kimliği -> IMDb tt kimliği (P345)."""
    sonuc = {}
    for i in range(0, len(qler), 50):
        parca = qler[i:i + 50]
        url = WIKIDATA + "?" + urllib.parse.urlencode(
            dict(action="wbgetentities", ids="|".join(parca), props="claims", format="json"))
        cevap = json.loads(getir(url))
        for q, varlik in cevap.get("entities", {}).items():
            for iddia in varlik.get("claims", {}).get("P345", []):
                deger = iddia.get("mainsnak", {}).get("datavalue", {}).get("value", "")
                if deger.startswith("tt"):
                    sonuc[q] = deger
                    break
        time.sleep(1)
    return sonuc


def main() -> int:
    maddeler = {orj: WIKI_MADDE[orj] for _, orj, *_ in FILMLER if orj in WIKI_MADDE}
    log(f"{len(maddeler)} film için Wikidata kimlikleri alınıyor...")
    q_map = wikidata_kimlikleri(sorted(set(maddeler.values())))
    tt_map = imdb_kimlikleri(sorted(set(q_map.values())))
    film_tt = {orj: tt_map.get(q_map.get(m, "")) for orj, m in maddeler.items()}
    film_tt.update(ELLE)
    istenen = {tt for tt in film_tt.values() if tt}
    log(f"{len(istenen)} IMDb kimliği bulundu; puan dosyası indiriliyor...")

    puan = {}
    veri = gzip.decompress(getir(PUANLAR))
    for satir in csv.reader(io.StringIO(veri.decode("utf-8")), delimiter="\t"):
        if satir and satir[0] in istenen:
            puan[satir[0]] = (float(satir[1]), int(satir[2]))

    cikti = {"kaynak": PUANLAR, "tarih": datetime.date.today().isoformat(), "filmler": {}}
    for orj, tt in film_tt.items():
        if tt and tt in puan:
            cikti["filmler"][orj] = {"imdb_id": tt, "puan": puan[tt][0], "oy": puan[tt][1]}
        else:
            log(f"  bulunamadı: {orj} (tt={tt})")
    log(f"Bitti: {len(cikti['filmler'])}/{len(FILMLER)} film.")
    json.dump(cikti, sys.stdout, ensure_ascii=False, indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
