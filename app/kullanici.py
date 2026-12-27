"""Kullanıcı tarafı: katalog, film sayfası, yorum gönderme."""
import json

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session,
                   url_for)
from markupsafe import Markup, escape

import veritabani
from metin import temizle
from tahmin import _KELIME, YONLER

# Katalog sıralama seçenekleri: anahtar -> (görünen ad, SQL ORDER BY)
SIRALAMA = {
    "katalog": ("Katalog sırası", "f.sira IS NULL, f.sira, f.id"),
    "puan": ("IMDb puanı", "f.imdb_puan IS NULL, f.imdb_puan DESC, f.imdb_oy DESC"),
    "nabiz": ("Seyirci nabzı", "yorum = 0, 1.0 * olumlu / MAX(yorum, 1) DESC, yorum DESC"),
    "yeni": ("En yeni", "f.yil IS NULL, f.yil DESC, f.id"),
    "eski": ("En eski", "f.yil IS NULL, f.yil, f.id"),
}
ILK_GOSTERILEN = 8   # film sayfasında ilk açılışta gösterilen yorum sayısı; gerisi "tümünü göster" ile

kullanici_bp = Blueprint("kullanici", __name__)

# Bir filmin "seyirci nabzı": yalnızca değerlendirilebilen (tamam/belirsiz) yorumlar sayılır
OZET_SQL = """
SELECT f.*,
       COUNT(y.id) AS yorum,
       SUM(y.etiket = 'olumlu') AS olumlu,
       SUM(y.etiket = 'nötr') AS notr,
       SUM(y.etiket = 'olumsuz') AS olumsuz
FROM filmler f
LEFT JOIN yorumlar y ON y.film_id = f.id AND y.durum IN ('tamam', 'belirsiz')
"""


def _siralama_secenekleri() -> dict:
    """IMDb puan dosyası indirilmemişse puana göre sıralama sunulmaz."""
    if veritabani.imdb_bilgisi():
        return SIRALAMA
    return {k: v for k, v in SIRALAMA.items() if k != "puan"}


@kullanici_bp.get("/")
def katalog():
    ara = request.args.get("ara", "").strip()
    tur = request.args.get("tur", "")
    sirala = request.args.get("sirala", "katalog")
    siralama = _siralama_secenekleri()
    if sirala not in siralama:
        sirala = "katalog"
    kosul, param = [], []
    if ara:
        kosul.append("(f.ad LIKE ? OR f.orijinal_ad LIKE ? OR f.yonetmen LIKE ?)")
        param += [f"%{ara}%"] * 3
    if tur:
        kosul.append("f.turler LIKE ?")
        param.append(f"%{tur}%")
    sql = OZET_SQL + (" WHERE " + " AND ".join(kosul) if kosul else "") + \
        " GROUP BY f.id ORDER BY " + SIRALAMA[sirala][1]
    with veritabani.islem() as bag:
        filmler = bag.execute(sql, param).fetchall()
        turler = sorted({t.strip() for (s,) in bag.execute("SELECT turler FROM filmler")
                         for t in (s or "").split(",") if t.strip()})
    return render_template("katalog.html", filmler=filmler, turler=turler, ara=ara, tur=tur,
                           sirala=sirala, siralama=siralama)


@kullanici_bp.get("/film/<int:film_id>")
def film(film_id):
    with veritabani.islem() as bag:
        film = bag.execute(OZET_SQL + " WHERE f.id = ? GROUP BY f.id", (film_id,)).fetchone()
        if film is None or film["id"] is None:
            abort(404)
        yorumlar = bag.execute(
            "SELECT * FROM yorumlar WHERE film_id = ? ORDER BY kaynak != 'kullanici', id DESC",
            # kullanıcı yorumları en üstte (yeniden eskiye), sonra veri seti/demo yorumları
            (film_id,)).fetchall()
        sonuc = None
        if request.args.get("sonuc", "").isdigit():
            sonuc = bag.execute("SELECT * FROM yorumlar WHERE id = ? AND film_id = ?",
                                (int(request.args["sonuc"]), film_id)).fetchone()
    vurgulu = None
    if sonuc is not None and sonuc["durum"] in ("tamam", "belirsiz"):
        vurgulu = vurgula(sonuc["metin"], json.loads(sonuc["destekleyen"] or "[]"), sonuc["dil"])
    return render_template("film.html", film=film, yorumlar=yorumlar, sonuc=sonuc, vurgulu=vurgulu,
                           son_dil=request.args.get("dil", "oto"),
                           konular=konu_ozeti(yorumlar), ilk_gosterilen=ILK_GOSTERILEN)


@kullanici_bp.post("/api/analiz")
def canli_analiz():
    """Yazarken canlı tahmin: sonucu döndürür, hiçbir şey kaydetmez."""
    metin = request.form.get("metin", "").strip()[:3000]
    secim = request.form.get("dil", "oto")
    if secim not in ("oto", "tr", "en"):
        abort(400)
    servis = current_app.servis
    dil = servis.dil_tespit(metin) if secim == "oto" else secim
    sonuc = servis.tahmin(metin, dil)
    degerlendi = sonuc.durum in ("tamam", "belirsiz")
    return jsonify({
        "durum": sonuc.durum, "etiket": sonuc.etiket, "guven": sonuc.guven, "dil": dil,
        "olasiliklar": sonuc.olasiliklar,
        "kelimeler": [kelime_goster(k, dil) for k, _ in sonuc.destekleyen][:5] if degerlendi else [],
        "konular": servis.yon_analizi(metin, dil) if degerlendi else {},
        "rontgen": servis.modeller[dil].rontgen(temizle(metin, dil)) if degerlendi else [],
    })


@kullanici_bp.post("/film/<int:film_id>/yorum")
def yorum_gonder(film_id):
    metin = request.form.get("metin", "").strip()
    secim = request.form.get("dil", "oto")
    if secim not in ("oto", "tr", "en"):
        abort(400)
    if not metin:
        flash("Yorum boş olamaz.", "uyari")
        return redirect(url_for(".film", film_id=film_id, dil=secim))
    if len(metin) > 3000:
        flash("Yorum en fazla 3000 karakter olabilir.", "uyari")
        return redirect(url_for(".film", film_id=film_id, dil=secim))
    servis = current_app.servis
    dil = servis.dil_tespit(metin) if secim == "oto" else secim
    sonuc = servis.tahmin(metin, dil)
    with veritabani.islem() as bag:
        if bag.execute("SELECT 1 FROM filmler WHERE id = ?", (film_id,)).fetchone() is None:
            abort(404)
        yonler = servis.yon_analizi(metin, dil) if sonuc.durum in ("tamam", "belirsiz") else {}
        yorum_id = veritabani.yorum_ekle(bag, film_id, metin, dil, sonuc, yonler=yonler)
    # Kullanıcıya gösterilen ek bilgiler veritabanında tutulmaz; bir sonraki sayfada gösterilir.
    # "Film dışı olabilir" uyarısı kullanıcıya gösterilmez (kısa ama filmle ilgili yorumlarda yanlış
    # alarm veriyordu); admin yorum listesinde işaret olarak görünür.
    session["son_sonuc"] = {"id": yorum_id, "dil_uyarisi": sonuc.dil_uyarisi, "mesaj": sonuc.mesaj,
                            "otomatik": secim == "oto"}
    return redirect(url_for(".film", film_id=film_id, sonuc=yorum_id, dil=secim) + "#sonuc")


def vurgula(metin: str, destekleyen: list, dil: str) -> Markup:
    """Kararı destekleyen kelime ve kelime çiftlerini yorumun kendi metni içinde işaretler."""
    parcalar = [(m.start(), m.end(), temizle(m.group(), dil)) for m in _KELIME.finditer(metin)]
    # Olumsuzluk işaretli modelde kelimeler "neg_" önekli gelir; metinde öneksiz hali aranır
    ifadeler = [[w.removeprefix("neg_") for w in k.split()] for k, _ in destekleyen]
    isaretli = [False] * len(parcalar)
    for ifade in ifadeler:
        n = len(ifade)
        for i in range(len(parcalar) - n + 1):
            if [p[2] for p in parcalar[i:i + n]] == ifade:
                for j in range(i, i + n):
                    isaretli[j] = True
    cikti, konum, i = [], 0, 0
    while i < len(parcalar):
        if not isaretli[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(parcalar) and isaretli[j + 1]:
            j += 1
        bas, son = parcalar[i][0], parcalar[j][1]
        cikti.append(escape(metin[konum:bas]))
        cikti.append(Markup("<mark>") + escape(metin[bas:son]) + Markup("</mark>"))
        konum, i = son, j + 1
    cikti.append(escape(metin[konum:]))
    return Markup("").join(cikti)


def kelime_goster(ifade: str, dil: str) -> str:
    """Modelin iç gösterimini okunur yapar: "neg_kötü" -> "kötü değil", "neg_like" -> "not like"."""
    kelimeler = ifade.split()
    if not any(k.startswith("neg_") for k in kelimeler):
        return ifade
    yalin = " ".join(k.removeprefix("neg_") for k in kelimeler)
    return f"{yalin} değil" if dil == "tr" else f"not {yalin}"


def konu_ozeti(yorumlar, en_az=2) -> list[dict]:
    """Yorumların konu bazlı sonuçlarını toplar: en az `en_az` yorumda geçen konular."""
    sayac = {ad: {"olumlu": 0, "nötr": 0, "olumsuz": 0} for ad in YONLER}
    for y in yorumlar:
        for ad, etiket in json.loads(y["yonler"] or "{}").items():
            if ad in sayac and etiket in sayac[ad]:
                sayac[ad][etiket] += 1
    ozet = []
    for ad, s in sayac.items():
        toplam = sum(s.values())
        if toplam >= en_az:
            ozet.append({"ad": ad, "toplam": toplam, **s, "oran": s["olumlu"] / toplam})
    return ozet
