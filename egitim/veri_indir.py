"""Veri setlerini Hugging Face'ten indirir (yalnızca Python standart kütüphanesi).

Kullanım:  python veri_indir.py            -> veri/ham/ altına indirir
Zaten inmiş dosyaları atlar; yeniden indirmek için dosyayı silin.
"""
from pathlib import Path
import urllib.request

KOK = Path(__file__).resolve().parent.parent
HAM = KOK / "veri" / "ham"

HF = "https://huggingface.co/datasets/{repo}/resolve/main/{dosya}"
KAYNAKLAR = {
    # Türkçe film yorumları — Kaggle (mkeskin) kaynaklı, CC0 lisans
    "tr_film_yorumlari.csv": ("TFLai/turkish_movie_sentiment", "data.csv"),
    # Stanford Sentiment Treebank, 5 sınıflı (SST-5)
    "sst5_train.jsonl": ("SetFit/sst5", "train.jsonl"),
    "sst5_dev.jsonl": ("SetFit/sst5", "dev.jsonl"),
    "sst5_test.jsonl": ("SetFit/sst5", "test.jsonl"),
    # IMDb Large Movie Review Dataset (Maas vd., 2011) — ikili: olumsuz/olumlu
    "imdb_train.parquet": ("stanfordnlp/imdb", "plain_text/train-00000-of-00001.parquet"),
    "imdb_test.parquet": ("stanfordnlp/imdb", "plain_text/test-00000-of-00001.parquet"),
}


def main() -> None:
    HAM.mkdir(parents=True, exist_ok=True)
    for hedef, (repo, dosya) in KAYNAKLAR.items():
        yol = HAM / hedef
        if yol.exists() and yol.stat().st_size > 0:
            print(f"[atla] {hedef} zaten var ({yol.stat().st_size:,} bayt)")
            continue
        url = HF.format(repo=repo, dosya=dosya)
        print(f"[indir] {url}")
        urllib.request.urlretrieve(url, yol)
        print(f"        -> {hedef} ({yol.stat().st_size:,} bayt)")


if __name__ == "__main__":
    main()
