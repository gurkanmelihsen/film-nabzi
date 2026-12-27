"""Admin paneli: giriş, rapor ekranı, yorum yönetimi, model ve film yönetimi."""
from __future__ import annotations

import json
import secrets
import time
from functools import wraps
from pathlib import Path

from flask import (Blueprint, Response, abort, current_app, flash, jsonify, redirect, render_template, request,
                   send_file, session, url_for)

import altyapi
import ayarlar
import rapor
import veritabani
import yeniden_egitim

admin_bp = Blueprint("admin", __name__)
SAYFA_BOYUTU = 30


def giris_gerekli(f):
    @wraps(f)
    def sarmal(*a, **k):
        if not session.get("admin"):
            return redirect(url_for("admin.giris", sonra=request.path))
        return f(*a, **k)
    return sarmal


@admin_bp.route("/giris", methods=["GET", "POST"])
def giris():
    if not ayarlar.ADMIN_SIFRE:
        return render_template("admin/giris.html", kapali=True)
    if request.method == "POST":
        kullanici = request.form.get("kullanici", "")
        sifre = request.form.get("sifre", "")
        # bayt karşılaştırması: Türkçe karakterli şifrelerde de çalışır, süre sabittir
        dogru = (secrets.compare_digest(kullanici.encode(), ayarlar.ADMIN_KULLANICI.encode())
                 & secrets.compare_digest(sifre.encode(), ayarlar.ADMIN_SIFRE.encode()))
        if dogru:
            session.clear()
            session["admin"] = True
            session.permanent = False
            sonra = request.args.get("sonra", "")
            return redirect(sonra if sonra.startswith("/admin") else url_for("admin.panel"))
        time.sleep(1.0)  # kaba kuvvet denemelerini yavaşlatır
        flash("Kullanıcı adı ya da şifre hatalı.", "hata")
    return render_template("admin/giris.html", kapali=False)


@admin_bp.post("/cikis")
def cikis():
    session.clear()
    flash("Çıkış yapıldı.", "tamam")
    return redirect(url_for("kullanici.katalog"))


# ---------------------------------------------------------------- Rapor ekranı
@admin_bp.get("/")
@giris_gerekli
def panel():
    kaynak = request.args.get("kaynak", "kullanici")
    if kaynak not in rapor.KAYNAKLAR:
        abort(404)
    with veritabani.islem() as bag:
        genel = bag.execute("""
            SELECT (SELECT COUNT(*) FROM filmler) AS film,
                   (SELECT COUNT(*) FROM yorumlar WHERE kaynak = 'kullanici') AS kullanici_yorum,
                   (SELECT COUNT(*) FROM yorumlar WHERE kaynak = 'veri_seti') AS ornek_yorum,
                   (SELECT COUNT(*) FROM yorumlar WHERE admin_etiketi IS NOT NULL) AS duzeltme
        """).fetchone()
        ornek_basari = bag.execute("""
            SELECT COUNT(*) AS n, SUM(etiket = gercek_etiket) AS dogru FROM yorumlar
            WHERE kaynak = 'veri_seti' AND egitimde = 0 AND durum IN ('tamam', 'belirsiz')""").fetchone()
        # İngilizce eğitim verisinde yorumun hangi filme ait olduğu yok; o sekmede tablo gösterilmez
        yorum_kaynagi = {"kullanici": "kullanici", "veri_tr": "veri_seti"}.get(kaynak)
        en_cok = bag.execute("""
            SELECT f.id, f.ad, COUNT(y.id) AS n, SUM(y.etiket='olumlu') AS olumlu FROM filmler f
            JOIN yorumlar y ON y.film_id = f.id AND y.kaynak = ? AND y.durum IN ('tamam','belirsiz')
            GROUP BY f.id ORDER BY n DESC, f.sira LIMIT 5""", (yorum_kaynagi,)).fetchall() if yorum_kaynagi else []
    return render_template("admin/panel.html", o=rapor.ozet(kaynak), kaynak=kaynak, KAYNAKLAR=rapor.KAYNAKLAR,
                           genel=genel, ornek_basari=ornek_basari, en_cok=en_cok,
                           surum=rapor.surum_anahtari(kaynak))


@admin_bp.get("/grafik/dagilim.png")
@giris_gerekli
def grafik_dagilim():
    kaynak = request.args.get("kaynak", "kullanici")
    if kaynak not in rapor.KAYNAKLAR:
        abort(404)
    return Response(rapor.dagilim_grafigi(kaynak, rapor.surum_anahtari(kaynak)), mimetype="image/png")


@admin_bp.get("/grafik/bulut.png")
@giris_gerekli
def grafik_bulut():
    kaynak = request.args.get("kaynak", "kullanici")
    sinif = request.args.get("sinif", "olumlu")
    if kaynak not in rapor.KAYNAKLAR or sinif not in rapor.SINIFLAR:
        abort(404)
    return Response(rapor.kelime_bulutu(kaynak, sinif, rapor.surum_anahtari(kaynak)), mimetype="image/png")


# ---------------------------------------------------------------- Yorumlar
@admin_bp.get("/yorumlar")
@giris_gerekli
def yorumlar():
    f = {k: request.args.get(k, "") for k in ("durum", "etiket", "dil", "kaynak", "ara")}
    kosul, param = [], []
    for alan in ("durum", "etiket", "dil", "kaynak"):
        if f[alan]:
            kosul.append(f"y.{alan} = ?")
            param.append(f[alan])
    if f["ara"]:
        kosul.append("y.metin LIKE ?")
        param.append(f"%{f['ara']}%")
    where = (" WHERE " + " AND ".join(kosul)) if kosul else ""
    sayfa = max(1, request.args.get("sayfa", 1, type=int))
    with veritabani.islem() as bag:
        toplam = bag.execute(f"SELECT COUNT(*) FROM yorumlar y{where}", param).fetchone()[0]
        satirlar = bag.execute(
            f"""SELECT y.*, f.ad AS film_ad FROM yorumlar y JOIN filmler f ON f.id = y.film_id{where}
                ORDER BY y.id DESC LIMIT ? OFFSET ?""",
            param + [SAYFA_BOYUTU, (sayfa - 1) * SAYFA_BOYUTU]).fetchall()
    return render_template("admin/yorumlar.html", yorumlar=satirlar, f=f, sayfa=sayfa, toplam=toplam,
                           son_sayfa=max(1, -(-toplam // SAYFA_BOYUTU)))


@admin_bp.post("/yorumlar/<int:yorum_id>/etiket")
@giris_gerekli
def yorum_etiketle(yorum_id):
    etiket = request.form.get("etiket", "")
    with veritabani.islem() as bag:
        y = bag.execute("SELECT dil FROM yorumlar WHERE id = ?", (yorum_id,)).fetchone()
        if y is None:
            abort(404)
        gecerli = {"olumsuz", "nötr", "olumlu"} if y["dil"] == "tr" else {"olumsuz", "olumlu"}
        if etiket and etiket not in gecerli:
            abort(400, "Bu dil için geçersiz etiket.")
        bag.execute("UPDATE yorumlar SET admin_etiketi = ? WHERE id = ?", (etiket or None, yorum_id))
    flash("Etiket kaydedildi; bir sonraki yeniden eğitimde kullanılacak." if etiket else "Etiket kaldırıldı.",
          "tamam")
    return redirect(request.referrer or url_for("admin.yorumlar"))


@admin_bp.post("/yorumlar/<int:yorum_id>/sil")
@giris_gerekli
def yorum_sil(yorum_id):
    with veritabani.islem() as bag:
        bag.execute("DELETE FROM yorumlar WHERE id = ?", (yorum_id,))
    flash("Yorum silindi.", "tamam")
    return redirect(request.referrer or url_for("admin.yorumlar"))


# ---------------------------------------------------------------- Model
@admin_bp.get("/model")
@giris_gerekli
def model():
    klasor = Path(ayarlar.MODEL_KLASORU)
    metrikler = {}
    for dil, onek in (("tr", "tr"), ("en", "imdb")):
        yol = klasor / f"{onek}_metrikler.json"
        metrikler[dil] = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None
    capraz_yol = klasor / "en_capraz_karsilastirma.json"
    capraz = json.loads(capraz_yol.read_text(encoding="utf-8")) if capraz_yol.exists() else []
    with veritabani.islem() as bag:
        surumler = bag.execute("SELECT * FROM model_surumleri ORDER BY id DESC LIMIT 20").fetchall()
        duzeltme = {r["dil"]: r["n"] for r in bag.execute(
            "SELECT dil, COUNT(*) AS n FROM yorumlar WHERE admin_etiketi IS NOT NULL "
            "AND kaynak = 'kullanici' GROUP BY dil")}
    return render_template("admin/model.html", metrikler=metrikler, capraz=capraz, surumler=surumler,
                           duzeltme=duzeltme, egitim_durum=yeniden_egitim.durum,
                           calisiyor=yeniden_egitim.calisiyor_mu())


@admin_bp.get("/model/grafik/<ad>.png")
@giris_gerekli
def model_grafik(ad):
    if ad not in ("tr_karisiklik_matrisi", "imdb_karisiklik_matrisi"):
        abort(404)
    yol = Path(ayarlar.MODEL_KLASORU) / f"{ad}.png"
    if not yol.exists():
        abort(404)
    return send_file(yol, mimetype="image/png", max_age=0)


@admin_bp.post("/model/yeniden-egit")
@giris_gerekli
def yeniden_egit():
    dil = request.form.get("dil", "")
    if dil not in ("tr", "en"):
        abort(400)
    if yeniden_egitim.baslat(dil, current_app.servis):
        flash("Yeniden eğitim başladı. Sayfa kendini yenileyerek durumu gösterecek.", "tamam")
    else:
        flash("Şu anda başka bir eğitim çalışıyor; bitmesini bekleyin.", "uyari")
    return redirect(url_for("admin.model"))


# ---------------------------------------------------------------- Altyapı
@admin_bp.get("/altyapi")
@giris_gerekli
def altyapi_ekrani():
    return render_template("admin/altyapi.html", b=altyapi.bilgiler(request.host))


@admin_bp.get("/altyapi/olcum")
@giris_gerekli
def altyapi_olcum():
    return jsonify(altyapi.olcum())


# ---------------------------------------------------------------- Filmler
@admin_bp.route("/filmler", methods=["GET", "POST"])
@giris_gerekli
def filmler():
    if request.method == "POST":
        ad = request.form.get("ad", "").strip()
        yil = request.form.get("yil", "").strip()
        if not ad or len(ad) > 200:
            flash("Ad zorunludur (en fazla 200 karakter).", "hata")
        elif yil and not (yil.isdigit() and 1888 <= int(yil) <= 2100):
            flash("Yıl geçerli değil.", "hata")
        else:
            with veritabani.islem() as bag:
                bag.execute("""INSERT INTO filmler (ad, orijinal_ad, yil, turler, yonetmen)
                               VALUES (?,?,?,?,?)""",
                            (ad, request.form.get("orijinal_ad", "").strip() or None, int(yil) if yil else None,
                             request.form.get("turler", "").strip() or None,
                             request.form.get("yonetmen", "").strip() or None))
            flash(f"“{ad}” kataloğa eklendi.", "tamam")
            return redirect(url_for("admin.filmler"))
    with veritabani.islem() as bag:
        liste = bag.execute("""SELECT f.*, COUNT(y.id) AS yorum FROM filmler f
                               LEFT JOIN yorumlar y ON y.film_id = f.id GROUP BY f.id
                               ORDER BY f.id DESC""").fetchall()
    return render_template("admin/filmler.html", filmler=liste)


@admin_bp.post("/filmler/<int:film_id>/sil")
@giris_gerekli
def film_sil(film_id):
    with veritabani.islem() as bag:
        bag.execute("DELETE FROM filmler WHERE id = ?", (film_id,))
    flash("Film ve yorumları silindi.", "tamam")
    return redirect(url_for("admin.filmler"))
