"""Rapor ekranı hesapları: toplamlar, sınıf dağılımı, en sık kelimeler, grafikler, kelime bulutu."""
from __future__ import annotations

import io
import re
import threading
from collections import Counter
from functools import lru_cache
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from wordcloud import WordCloud  # noqa: E402

import ayarlar  # noqa: E402
import veritabani  # noqa: E402
from metin import temizle  # noqa: E402

YAZI_TIPI = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
RENK = {"olumlu": "#077e74", "nötr": "#e0a100", "olumsuz": "#8a0f0f"}  # renk körlüğüne uygun (stil.css ile aynı aile)
SINIFLAR = ["olumlu", "nötr", "olumsuz"]
KAYNAKLAR = {
    "kullanici": "Kullanıcı yorumları",
    "veri_tr": "Eğitim verisi · Türkçe",
    "veri_en": "Eğitim verisi · İngilizce (IMDb)",
}

# Duygu taşımayan sık kelimeler. Olumsuzluk bildirenler (değil, yok, not, no...) bilerek listede DEĞİL.
DURAK = {
    "tr": set("""acaba ama ancak artık aslında az bana bazen bazı belki ben beni benim bence bile bir biraz birçok
    biri birkaç birşey biz bize bizi bu buna bunda bundan bunu bunun burada çok çünkü da daha de defa diye
    en gibi göre hem hep hepsi her hiç için ile ise işte kadar ki kim kimse mi mı mu mü na nasıl ne neden
    nerede neyse niçin o olan olarak oldu olduğu olduğunu olsa olur on ona ondan onlar onu onun öyle
    sanki şey şu şunu tabi tüm ve veya ya yani zaten da de bi film filmi filmin filme filmde filmden
    filmler izledim izle izlemek""".split()),
    "en": set("""a about above after again all also am an and any are as at be been before being below
    between both but by can could did do does doing down during each few for from further had has have
    having he her here hers him his how i if in into is it its itself just me more most my myself of off
    on once only or other our out over own same she should so some such than that the their them then
    there these they this those through to too under until up very was we were what when where which
    while who whom why will with would you your film films movie movies one br""".split()),
}
_KELIME = re.compile(r"(?u)\b[^\W\d_]{2,}\b")
_kilit = threading.Lock()


def _kelime_sayimi(metinler, dil: str) -> Counter:
    sayac = Counter()
    for m in metinler:
        sayac.update(k for k in _KELIME.findall(temizle(m, dil)) if k not in DURAK[dil])
    return sayac


@lru_cache(maxsize=4)
def _egitim_verisi(dil: str) -> pd.DataFrame:
    dosya = "tr_egitim.csv" if dil == "tr" else "imdb_egitim.csv"
    df = pd.read_csv(Path(ayarlar.EGITIM_VERISI) / dosya)
    return df.sample(min(len(df), 15000), random_state=0)  # rapor için hızlı ve temsilî örnek


def kaynak_verisi(kaynak: str) -> tuple[pd.DataFrame, dict]:
    """(metin, etiket, dil) sütunlu tablo ve kaynak hakkında ek bilgi döndürür."""
    if kaynak == "kullanici":
        with veritabani.islem() as bag:
            df = pd.read_sql_query(
                "SELECT metin, COALESCE(admin_etiketi, etiket) AS etiket, dil, durum FROM yorumlar "
                "WHERE kaynak = 'kullanici'", bag)
        ek = {"durumlar": df.durum.value_counts().to_dict(),
              "diller": df.dil.value_counts().to_dict(), "toplam_gonderilen": len(df)}
        df = df[df.durum.isin(["tamam", "belirsiz"])]
        return df[["metin", "etiket", "dil"]], ek
    dil = "tr" if kaynak == "veri_tr" else "en"
    with _kilit:
        df = _egitim_verisi(dil).copy()
    df["dil"] = dil
    return df[["metin", "etiket", "dil"]], {"ornekleme": len(df)}


@lru_cache(maxsize=32)
def _en_sik_onbellekli(kaynak: str, surum: int, adet: int):
    df, _ = kaynak_verisi(kaynak)
    sonuc = {}
    for sinif in SINIFLAR:
        alt = df[df.etiket == sinif]
        sayac = Counter()
        for dil, grup in alt.groupby("dil"):
            sayac.update(_kelime_sayimi(grup.metin, dil))
        sonuc[sinif] = sayac.most_common(adet)
    return sonuc


def surum_anahtari(kaynak: str) -> int:
    """Kullanıcı yorumu eklendikçe önbelleği geçersiz kılmak için yorum sayısı + son id."""
    if kaynak != "kullanici":
        return 0
    with veritabani.islem() as bag:
        a, b = bag.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM yorumlar").fetchone()
        c = bag.execute("SELECT COUNT(*) FROM yorumlar WHERE admin_etiketi IS NOT NULL").fetchone()[0]
    return a * 1_000_003 + b * 1009 + c


def ozet(kaynak: str) -> dict:
    df, ek = kaynak_verisi(kaynak)
    dagilim = df.etiket.value_counts().reindex(SINIFLAR).fillna(0).astype(int).to_dict()
    toplam = int(len(df))
    return {
        "kaynak": kaynak, "kaynak_adi": KAYNAKLAR[kaynak], "toplam": toplam, "dagilim": dagilim,
        "oranlar": {k: (v / toplam if toplam else 0) for k, v in dagilim.items()},
        "en_sik": _en_sik_onbellekli(kaynak, surum_anahtari(kaynak), 15), **ek,
    }


def _png(fig) -> bytes:
    tampon = io.BytesIO()
    fig.savefig(tampon, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    return tampon.getvalue()


@lru_cache(maxsize=32)
def dagilim_grafigi(kaynak: str, surum: int) -> bytes:
    d = ozet(kaynak)["dagilim"]
    fig, ax = plt.subplots(figsize=(5.2, 3.1))
    cubuklar = ax.bar([s.capitalize() for s in SINIFLAR], [d[s] for s in SINIFLAR],
                      color=[RENK[s] for s in SINIFLAR], width=0.6)
    ax.bar_label(cubuklar, padding=3, fontsize=9)
    ax.set_ylabel("Yorum sayısı")
    ax.set_title(f"Sınıf dağılımı — {KAYNAKLAR[kaynak]}", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.margins(y=0.15)
    return _png(fig)


@lru_cache(maxsize=32)
def kelime_bulutu(kaynak: str, sinif: str, surum: int) -> bytes:
    en_sik = dict(_en_sik_onbellekli(kaynak, surum, 150)[sinif])
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    ax.axis("off")
    if not en_sik:
        ax.text(0.5, 0.5, "Bu sınıfta henüz yorum yok", ha="center", va="center", color="#888")
    else:
        renk = RENK[sinif]
        bulut = WordCloud(width=900, height=520, background_color="white", font_path=YAZI_TIPI,
                          prefer_horizontal=0.95, max_words=80, color_func=lambda *a, **k: renk,
                          random_state=1).generate_from_frequencies(en_sik)
        ax.imshow(bulut, interpolation="bilinear")
    ax.set_title(f"{sinif.capitalize()} yorumlar", fontsize=10)
    return _png(fig)
