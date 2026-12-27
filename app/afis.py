"""Film afişleri.

Afişler depoya eklenmez (telif hakkı afiş sahiplerine aittir). İsteğe bağlı olarak Wikipedia'dan
bir kez indirilir (afis_indir.py) ve AFIS_KLASORU'nde tutulur. Afişi olmayan film için şablon,
türüne göre renklenen tipografik bir afiş çizer; uygulama afişsiz de eksiksiz çalışır.
"""
import colorsys
import os
import re
import unicodedata

from flask import Blueprint, abort, send_from_directory

AFIS_KLASORU = os.environ.get("AFIS_KLASORU", "/afisler")

afis_bp = Blueprint("afis", __name__)

# Tipografik afiş renkleri: filmin ilk türüne göre (zemin, ikinci ton)
TUR_RENKLERI = {
    "Dram": ("#5b1f2a", "#2b0f15"), "Suç": ("#2a2a2e", "#0e0e10"), "Bilim Kurgu": ("#1d3557", "#0b1626"),
    "Fantastik": ("#1f4a3a", "#0c1f18"), "Korku": ("#3b0d0d", "#0a0303"), "Komedi": ("#b07a12", "#5a3c05"),
    "Animasyon": ("#1b6b6b", "#0a3030"), "Western": ("#8a4a1f", "#3e1f0a"), "Gizem": ("#33384a", "#14161e"),
    "Gerilim": ("#3a3f4b", "#121419"), "Savaş": ("#4a4f2a", "#1e200f"), "Biyografi": ("#6b5536", "#2d2416"),
    "Romantik": ("#8a3a4f", "#3d1621"), "Macera": ("#7a5a1a", "#33250a"), "Müzik": ("#4b2a6b", "#1e1030"),
    "Aksiyon": ("#7a1f1f", "#300a0a"),
}


def dosya_adi(film) -> str:
    """Film için kararlı afiş dosya adı: orijinal ad + yıl (veritabanı sıfırlansa da değişmez)."""
    ad = film["orijinal_ad"] or film["ad"]
    ad = unicodedata.normalize("NFKD", ad).encode("ascii", "ignore").decode().lower()
    ad = re.sub(r"[^a-z0-9]+", "-", ad).strip("-") or "film"
    return f"{ad}-{film['yil'] or 'x'}.jpg"


def afis_var(film) -> str | None:
    ad = dosya_adi(film)
    return ad if os.path.isfile(os.path.join(AFIS_KLASORU, ad)) else None


def surum(ad: str) -> int:
    """Önbellek kırıcı: afiş dosyası değişirse adres de değişir."""
    try:
        return int(os.path.getmtime(os.path.join(AFIS_KLASORU, ad)))
    except OSError:
        return 0


def klasor_dolu() -> bool:
    try:
        return any(ad.endswith(".jpg") for ad in os.listdir(AFIS_KLASORU))
    except OSError:
        return False


def renkler(film) -> tuple[str, str]:
    ilk = (film["turler"] or "").split(",")[0].strip()
    return TUR_RENKLERI.get(ilk, ("#3a342b", "#16130f"))


_renk_onbellegi: dict[tuple[str, int], str | None] = {}


def baskin_renk(film) -> str | None:
    """Afişin karakteristik rengi (film sayfasının zemin tonu için). Afiş yoksa None.
    Küçültülmüş afiş 8 renge indirgenir; çok koyu/açık/gri tonlar elenir, kalanlardan
    (piksel payı x doygunluk) en yüksek olan seçilir; okunurluk için parlaklık sınırlanır."""
    ad = afis_var(film)
    if not ad:
        return None
    anahtar = (ad, surum(ad))
    if anahtar in _renk_onbellegi:
        return _renk_onbellegi[anahtar]
    renk = None
    try:
        from PIL import Image
        with Image.open(os.path.join(AFIS_KLASORU, ad)) as resim:
            kucuk = resim.convert("RGB").resize((40, 60)).quantize(colors=8)
            palet = kucuk.getpalette()
            en_iyi = 0.0
            for adet, i in kucuk.getcolors():
                r, g, b = (palet[3 * i + k] / 255 for k in range(3))
                h, l, s = colorsys.rgb_to_hls(r, g, b)
                if l < 0.12 or l > 0.9 or s < 0.18:
                    continue
                puan = adet * s
                if puan > en_iyi:
                    en_iyi = puan
                    r2, g2, b2 = colorsys.hls_to_rgb(h, min(max(l, 0.32), 0.5), min(s, 0.65))
                    renk = "#{:02x}{:02x}{:02x}".format(*(round(c * 255) for c in (r2, g2, b2)))
    except Exception:  # bozuk dosya sayfayı düşürmesin
        renk = None
    _renk_onbellegi[anahtar] = renk
    return renk


@afis_bp.get("/afis/<ad>")
def afis(ad):
    if not re.fullmatch(r"[a-z0-9-]+-(\d{4}|x)\.jpg", ad):
        abort(404)
    yanit = send_from_directory(AFIS_KLASORU, ad, max_age=7 * 24 * 3600)
    return yanit
