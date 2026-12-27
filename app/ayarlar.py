"""Uygulama ayarları — ortam değişkenlerinden okunur (compose.yaml / .env)."""
import os
import secrets
from pathlib import Path

VERI_KLASORU = Path(os.environ.get("VERI_KLASORU", "/veri"))          # kalıcı: SQLite, gizli anahtar
MODEL_KLASORU = Path(os.environ.get("MODEL_KLASORU", "/modeller"))    # eğitilmiş modeller (okuma/yazma)
EGITIM_VERISI = Path(os.environ.get("EGITIM_VERISI", "/egitim_verisi"))  # veri/islenmis (salt okunur)
VERITABANI = VERI_KLASORU / "uygulama.db"

ADMIN_KULLANICI = os.environ.get("ADMIN_KULLANICI", "admin")
ADMIN_SIFRE = os.environ.get("ADMIN_SIFRE", "")  # boşsa admin girişi kapalıdır


def gizli_anahtar() -> str:
    """Oturum çerezlerini imzalayan anahtar; ilk açılışta üretilir ve kalıcı klasörde saklanır."""
    yol = VERI_KLASORU / "gizli_anahtar"
    if not yol.exists():
        VERI_KLASORU.mkdir(parents=True, exist_ok=True)
        yol.write_text(secrets.token_hex(32))
        yol.chmod(0o600)
    return yol.read_text().strip()
