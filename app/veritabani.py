"""SQLite veritabanı: filmler, yorumlar, model sürümleri."""
from __future__ import annotations

import html
import json
import random
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

import ayarlar
from katalog_verisi import FILMLER, ORNEK_YORUMLAR, TOP250_ADEDI, VERI_FILTRESI

EN_AZ_YORUM = 5          # veri setinde bundan az gerçek yorumu olan film demo yorumla tamamlanır
IMDB_DOSYASI = Path(__file__).with_name("imdb_puanlari.json")   # imdb_guncelle.py üretir
TOP250_DOSYASI = Path(__file__).with_name("imdb_top250.json")   # isteğe bağlı: {"tarih": ..., "sira": {orijinal ad: sıra}}
SIRA_TOHUMU = 55         # Top 250 dışındaki filmlerin karışık sırası hep aynı olsun

YON_ISARETI = re.compile(r"&#?\d+;|[" + chr(0x200E) + chr(0x200F) + "]")  # HTML kalıntıları ve yön işaretleri

SEMA = """
CREATE TABLE IF NOT EXISTS filmler (
    id INTEGER PRIMARY KEY,
    ad TEXT NOT NULL,
    orijinal_ad TEXT,
    yil INTEGER,
    turler TEXT,                                -- "Dram, Suç"
    yonetmen TEXT,
    veri_seti_adi TEXT,
    imdb_id TEXT,
    imdb_puan REAL,
    imdb_oy INTEGER,
    sira INTEGER,                               -- katalog sırası (NULL: sona)
    imdb_sira INTEGER,                          -- IMDb Top 250 sırası (listede değilse NULL)
    eklenme TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS yorumlar (
    id INTEGER PRIMARY KEY,
    film_id INTEGER NOT NULL REFERENCES filmler(id) ON DELETE CASCADE,
    metin TEXT NOT NULL,
    dil TEXT NOT NULL,                          -- tr | en
    kaynak TEXT NOT NULL DEFAULT 'kullanici',   -- kullanici | veri_seti | ornek (demo)
    durum TEXT NOT NULL,                        -- tamam | belirsiz | kisa | konu_disi
    etiket TEXT,                                -- modelin tahmini
    guven REAL,
    olasiliklar TEXT,                           -- JSON
    destekleyen TEXT,                           -- JSON [[kelime, katkı], ...]
    alan_uyarisi INTEGER NOT NULL DEFAULT 0,
    gercek_etiket TEXT,                         -- veri setinde gerçek etiket; demo yorumda yazarın kastı
    egitimde INTEGER NOT NULL DEFAULT 0,        -- 1: veri seti yorumu modelin eğitiminde görüldü
    admin_etiketi TEXT,                         -- admin düzeltmesi (yeniden eğitimde kullanılır)
    yonler TEXT,                                -- JSON {"Oyunculuk": "olumlu", ...} konu bazlı analiz
    tarih TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS ix_yorum_film ON yorumlar(film_id);
CREATE TABLE IF NOT EXISTS model_surumleri (
    id INTEGER PRIMARY KEY,
    dil TEXT NOT NULL,
    tarih TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    aciklama TEXT,
    egitim_adedi INTEGER,
    duzeltme_adedi INTEGER,
    metrikler TEXT                              -- JSON (test seti)
);
"""


def baglan() -> sqlite3.Connection:
    ayarlar.VERI_KLASORU.mkdir(parents=True, exist_ok=True)
    bag = sqlite3.connect(ayarlar.VERITABANI, timeout=10)
    bag.row_factory = sqlite3.Row
    bag.execute("PRAGMA foreign_keys = ON")
    bag.execute("PRAGMA journal_mode = WAL")
    return bag


@contextmanager
def islem():
    bag = baglan()
    try:
        yield bag
        bag.commit()
    finally:
        bag.close()


def yorum_ekle(bag, film_id: int, metin: str, dil: str, sonuc, kaynak="kullanici", gercek=None,
               egitimde=False, yonler=None) -> int:
    imlec = bag.execute(
        """INSERT INTO yorumlar (film_id, metin, dil, kaynak, durum, etiket, guven, olasiliklar,
                                 destekleyen, alan_uyarisi, gercek_etiket, egitimde, yonler)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (film_id, metin, dil, kaynak, sonuc.durum, sonuc.etiket, sonuc.guven,
         json.dumps(sonuc.olasiliklar, ensure_ascii=False),
         json.dumps(sonuc.destekleyen, ensure_ascii=False), int(bool(sonuc.alan_uyarisi)), gercek,
         int(bool(egitimde)), json.dumps(yonler or {}, ensure_ascii=False)))
    return imlec.lastrowid


def _siralar() -> list[int]:
    """FILMLER'deki her filmin katalog sırası. İlk TOP250_ADEDI film IMDb Top 250 sırasına göre dizilir;
    imdb_top250.json yoksa FILMLER'deki sırayı korur. Diğer filmler (Türk filmleri ve keşif filmleri)
    bu grubun ardından sabit tohumla karıştırılmış sırayla gelir; araya girmezler."""
    top = _top250_sirasi()
    dizi = sorted(range(min(TOP250_ADEDI, len(FILMLER))), key=lambda i: (top.get(FILMLER[i][1], 10**6), i))
    geri_kalan = list(range(TOP250_ADEDI, len(FILMLER)))
    random.Random(SIRA_TOHUMU).shuffle(geri_kalan)
    dizi += geri_kalan
    sira = [0] * len(FILMLER)
    for yer, i in enumerate(dizi, 1):
        sira[i] = yer
    return sira


def _top250_sirasi() -> dict:
    """{orijinal_ad: IMDb Top 250 sırası}"""
    if not TOP250_DOSYASI.exists():
        return {}
    return json.loads(TOP250_DOSYASI.read_text(encoding="utf-8")).get("sira", {})


def _imdb_verisi() -> dict:
    if not IMDB_DOSYASI.exists():
        return {}
    return json.loads(IMDB_DOSYASI.read_text(encoding="utf-8")).get("filmler", {})


def imdb_bilgisi() -> dict:
    """Kaynak ve tarih (sitenin altbilgisinde gösterilir)."""
    if not IMDB_DOSYASI.exists():
        return {}
    d = json.loads(IMDB_DOSYASI.read_text(encoding="utf-8"))
    bilgi = {"kaynak": d.get("kaynak"), "tarih": d.get("tarih")}
    if TOP250_DOSYASI.exists():
        bilgi["top250_tarih"] = json.loads(TOP250_DOSYASI.read_text(encoding="utf-8")).get("tarih")
    return bilgi


def _sutunlari_tamamla(bag) -> None:
    """Eski sürümle oluşturulmuş veritabanına yeni sütunları ekler (veri silinmez)."""
    for tablo, sutun, tur in (("filmler", "imdb_id", "TEXT"), ("filmler", "imdb_puan", "REAL"),
                              ("filmler", "imdb_oy", "INTEGER"), ("filmler", "sira", "INTEGER"), ("filmler", "imdb_sira", "INTEGER"),
                              ("yorumlar", "yonler", "TEXT")):
        if sutun not in {r[1] for r in bag.execute(f"PRAGMA table_info({tablo})")}:
            bag.execute(f"ALTER TABLE {tablo} ADD COLUMN {sutun} {tur}")


def hazirla(tahmin_servisi) -> None:
    """Tabloları oluşturur; veritabanı boşsa kataloğu ekler ve veri setindeki tüm gerçek yorumları ekler (EN_AZ_YORUM altındaysa demo yorumla tamamlar)."""
    with islem() as bag:
        bag.executescript(SEMA)
        _sutunlari_tamamla(bag)
        if bag.execute("SELECT COUNT(*) FROM filmler").fetchone()[0]:
            return
        imdb, top = _imdb_verisi(), _top250_sirasi()
        for (ad, orj, yil, turler, yonetmen, vs_adi), sira in zip(FILMLER, _siralar()):
            i = imdb.get(orj, {})
            bag.execute("""INSERT INTO filmler (ad, orijinal_ad, yil, turler, yonetmen, veri_seti_adi,
                                                imdb_id, imdb_puan, imdb_oy, sira, imdb_sira)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                        (ad, orj, yil, turler, yonetmen, vs_adi, i.get("imdb_id"), i.get("puan"), i.get("oy"), sira,
                         top.get(orj)))
        veri = _veri_seti()
        for film in bag.execute("SELECT id, ad, veri_seti_adi FROM filmler ORDER BY id").fetchall():
            eklenen = 0
            if film["veri_seti_adi"] and veri is not None:
                for _, satir in _film_yorumlari(veri, film["ad"], film["veri_seti_adi"]).iterrows():
                    # Görüntüleme için HTML kalıntılarını temizle ("&#8206;", "&8206;" gibi yön işaretleri)
                    metin = YON_ISARETI.sub("", html.unescape(satir.metin)).strip()
                    sonuc = tahmin_servisi.tahmin(metin, "tr")
                    yorum_ekle(bag, film["id"], metin, "tr", sonuc, "veri_seti", satir.etiket,
                               egitimde=satir.bolum != "test", yonler=tahmin_servisi.yon_analizi(metin, "tr"))
                    eklenen += 1
            for metin, niyet in ORNEK_YORUMLAR.get(film["ad"], [])[: max(0, EN_AZ_YORUM - eklenen)]:
                dil = tahmin_servisi.dil_tespit(metin)
                yorum_ekle(bag, film["id"], metin, dil, tahmin_servisi.tahmin(metin, dil), "ornek", niyet,
                           yonler=tahmin_servisi.yon_analizi(metin, dil))


def _veri_seti() -> pd.DataFrame | None:
    """Türkçe veri setinin üç bölümünü 'bolum' sütunuyla birleştirir (test önce gelir)."""
    klasor = Path(ayarlar.EGITIM_VERISI)
    parcalar = []
    for bolum in ("test", "dogrulama", "egitim"):
        yol = klasor / f"tr_{bolum}.csv"
        if yol.exists():
            parcalar.append(pd.read_csv(yol).assign(bolum=bolum))
    if not parcalar:
        return None
    veri = pd.concat(parcalar, ignore_index=True)
    veri["film"] = veri.film.astype(str).str.strip()
    return veri


def _film_yorumlari(veri: pd.DataFrame, film_adi: str, veri_seti_adi: str) -> pd.DataFrame:
    """Bir filmin veri setindeki tüm yorumları: önce test (model görmedi), sonra eğitim/doğrulama."""
    secim = veri[veri.film == veri_seti_adi]
    dahil, haric = VERI_FILTRESI.get(film_adi, (None, None))
    kucuk = secim.metin.astype(str).str.lower()
    if dahil:
        secim = secim[kucuk.str.contains(dahil, regex=True)]
        kucuk = secim.metin.astype(str).str.lower()
    if haric:
        secim = secim[~kucuk.str.contains(haric, regex=True)]
    return secim  # veri zaten test, doğrulama, eğitim sırasında
