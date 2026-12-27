"""Flask uygulaması: create_app() gunicorn tarafından çağrılır."""
from __future__ import annotations

import json
import secrets

from flask import Flask, abort, request, session

import afis
import ayarlar
import veritabani
from tahmin import TahminServisi

ETIKET_ADI = {"olumlu": "Olumlu", "nötr": "Nötr", "olumsuz": "Olumsuz"}
DURUM_ADI = {"tamam": "Değerlendirildi", "belirsiz": "Belirsiz", "kisa": "Çok kısa",
             "konu_disi": "Anlaşılamadı"}
DIL_ADI = {"tr": "Türkçe", "en": "English"}


def csrf_token() -> str:
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=ayarlar.gizli_anahtar(),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=64 * 1024,
        JSON_AS_ASCII=False,
    )
    app.servis = TahminServisi(ayarlar.MODEL_KLASORU)
    veritabani.hazirla(app.servis)

    @app.before_request
    def csrf_kontrol():
        if request.method == "POST":
            gelen = request.form.get("_csrf", "")
            if not gelen or not secrets.compare_digest(gelen, session.get("_csrf", "")):
                abort(400, "Form süresi doldu ya da geçersiz. Sayfayı yenileyip tekrar deneyin.")

    @app.context_processor
    def sablon_yardimcilari():
        return {"csrf_token": csrf_token, "ETIKET_ADI": ETIKET_ADI, "DURUM_ADI": DURUM_ADI,
                "DIL_ADI": DIL_ADI, "admin_mi": bool(session.get("admin")),
                "afis_var": afis.afis_var, "afis_surum": afis.surum, "afis_renkleri": afis.renkler,
                "afis_klasoru_dolu": afis.klasor_dolu(), "afis_rengi": afis.baskin_renk,
                "imdb_bilgisi": veritabani.imdb_bilgisi()}

    @app.template_filter("json_yukle")
    def json_yukle(deger):
        return json.loads(deger) if deger else None

    @app.template_filter("oy")
    def oy_bicimi(deger):
        """3271970 -> "3,3 milyon", 27222 -> "27 bin" (Türkçe gösterim)."""
        if not deger:
            return "–"
        if deger >= 1_000_000:
            return f"{deger / 1_000_000:.1f}".replace(".", ",") + " milyon"
        if deger >= 1000:
            return f"{round(deger / 1000)} bin"
        return str(deger)

    @app.template_filter("ondalik")
    def ondalik(deger):
        return "–" if deger is None else f"{deger:.1f}".replace(".", ",")

    @app.template_filter("yuzde")
    def yuzde(deger, basamak=0):
        return "–" if deger is None else f"%{deger * 100:.{basamak}f}"

    @app.errorhandler(400)
    @app.errorhandler(404)
    def hata(e):
        from flask import render_template
        return render_template("hata.html", hata=e), e.code

    from admin import admin_bp
    app.register_blueprint(afis.afis_bp)
    from kullanici import kullanici_bp
    app.register_blueprint(kullanici_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    return app
