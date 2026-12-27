"""Duman testi: tüm sayfaların açıldığını ve temel akışların çalıştığını kontrol eder.

Gerçek veritabanına dokunmaz: geçici bir klasör ve teste özel rastgele bir admin şifresi kullanır.
Çalıştırma (VM'de, proje klasöründe):
    docker compose run --rm --no-deps web python duman_testi.py
"""
import os
import re
import secrets
import tempfile

os.environ["VERI_KLASORU"] = tempfile.mkdtemp()
os.environ["ADMIN_KULLANICI"] = "test"
os.environ["ADMIN_SIFRE"] = SIFRE = secrets.token_urlsafe(12) + "ş"  # Türkçe karakterli şifreyi de dene

import veritabani  # noqa: E402
from uygulama import create_app  # noqa: E402

app = create_app()
c = app.test_client()
with veritabani.islem() as bag:
    FILM = "/film/%d" % bag.execute("SELECT id FROM filmler WHERE ad = 'Esaretin Bedeli'").fetchone()[0]
hatalar = []


def kontrol(ad, kosul, ayrinti=""):
    print(("  OK  " if kosul else "  HATA") + f" {ad} {ayrinti}")
    if not kosul:
        hatalar.append(ad)


def csrf(yanit):
    m = re.search(r'name="_csrf" value="([^"]+)"', yanit.get_data(as_text=True))
    return m.group(1) if m else ""


r = c.get("/")
kontrol("katalog", r.status_code == 200 and "Esaretin Bedeli" in r.get_data(as_text=True))
kontrol("arama", "Kara Şövalye" in c.get("/?ara=Nolan").get_data(as_text=True))
kontrol("olmayan film 404", c.get("/film/99999").status_code == 404)

r = c.get(FILM)
kontrol("film sayfası", r.status_code == 200)
kontrol("CSRF olmadan POST reddedilir", c.post(FILM + "/yorum", data={"metin": "x", "dil": "tr"}).status_code == 400)
for dil, metin, beklenen in [("tr", "Senaryo berbattı, oyunculuklar da çok kötüydü, hiç beğenmedim.", "Olumsuz"),
                             ("oto", "A masterpiece. The acting and the story are absolutely wonderful.", "Olumlu"),
                             ("oto", "Abartıldığı kadar iyi değil, ben beğenmedim.", "Olumsuz"),
                             ("tr", "çok iyi", "Çok kısa")]:
    r = c.post(FILM + "/yorum", data={"metin": metin, "dil": dil, "_csrf": csrf(c.get(FILM))},
               follow_redirects=True)
    # Yalnızca sonuç kutusunun başlığına bak (sayfadaki diğer yorumların etiketleri karışmasın)
    kutu = re.search(r'<section id="sonuc".*?<div class="sonuc-bas">(.*?)</div>', r.get_data(as_text=True), re.S)
    bas = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", kutu.group(1))).strip() if kutu else ""
    kontrol(f"yorum [{dil}] -> {beklenen}", bas.startswith(beklenen), f"({bas[:60]})")
    if dil == "oto":
        sayfa = r.get_data(as_text=True)
        bekl_dil = "English" if "masterpiece" in metin else "Türkçe"
        kontrol(f"  otomatik dil -> {bekl_dil}", f"Dil otomatik algılandı: {bekl_dil}" in sayfa)
        kontrol("  kelime vurgusu", "<mark>" in sayfa)

# Katalog sıralamaları ve film sayfasındaki yeni bölümler
for anahtar in ("katalog", "puan", "nabiz", "yeni", "eski", "gecersiz"):
    kontrol(f"katalog sıralama [{anahtar}]", c.get(f"/?sirala={anahtar}").status_code == 200)
sayfa = c.get(FILM).get_data(as_text=True)
kontrol("film sayfası: nabız monitörü", 'class="monitor"' in sayfa)
kontrol("film sayfası: konu analizi", "Seyirci neyi sevdi?" in sayfa)
kontrol("film sayfası: canlı tahmin kutusu", 'id="canli"' in sayfa)
kontrol("IMDb puanı yalnızca puan dosyası varsa görünür",
        ("imdb-rozet" in sayfa) == veritabani.IMDB_DOSYASI.exists())
with veritabani.islem() as bag:
    sira = [r[0] for r in bag.execute("SELECT sira FROM filmler ORDER BY sira")]
kontrol("katalog: 304 filmin sırası eksiksiz", sira == list(range(1, 305)), str(len(sira)))

# Canlı tahmin API'si
def canli(metin, dil="oto"):
    return c.post("/api/analiz", data={"metin": metin, "dil": dil, "_csrf": csrf(c.get(FILM))}).get_json()

kontrol("canlı API: CSRF olmadan reddedilir", c.post("/api/analiz", data={"metin": "güzel film"}).status_code == 400)
v = canli("Film çok güzeldi, oyunculuklar harikaydı, bayıldım.")
kontrol("canlı API: olumlu", v["durum"] == "tamam" and v["etiket"] == "olumlu", str(v.get("etiket")))
kontrol("canlı API: kısa", canli("çok iyi")["durum"] == "kisa")
v = canli("The acting was brilliant but the ending was boring.")
r = v.get("rontgen", [])
kontrol("canlı API: röntgen kelime katkıları", len(r) == 9 and dict((k, s) for k, s, _ in r)["brilliant"] > 0
        and dict((k, s) for k, s, _ in r)["boring"] < 0, str(r))
v = canli("I did not like this movie at all.")
kontrol("canlı API: röntgen olumsuzluk işareti", any(k == "like" and n for k, _, n in v.get("rontgen", [])), str(v.get("rontgen")))
v = canli("Oyunculuk harikaydı ama senaryo çok kötüydü.")
kontrol("konu analizi: oyunculuk olumlu, hikâye olumsuz",
        v["konular"].get("Oyunculuk") == "olumlu" and v["konular"].get("Hikâye") == "olumsuz", str(v["konular"]))
if app.servis.modeller["en"].isaretli:   # olumsuzluk işaretli model yüklüyse
    for metin, beklenen in (("I did not enjoy this movie.", "olumsuz"), ("Not a bad movie, quite enjoyable.", "olumlu")):
        v = canli(metin)
        kontrol(f"olumsuzluk: {metin!r} -> {beklenen}", v["etiket"] == beklenen, f"({v['etiket']} %{v['guven']})")

from kullanici import kelime_goster, vurgula  # noqa: E402
kontrol("olumsuz kelime gösterimi", kelime_goster("neg_kötü", "tr") == "kötü değil"
        and kelime_goster("neg_like neg_it", "en") == "not like it")
v = str(vurgula("I didn't like it", [["neg_like", 0.9]], "en"))
kontrol("vurgulama: neg_ önekli kelime metinde bulunur", "<mark>like</mark>" in v, v)
v = str(vurgula("Abartıldığı kadar <b>iyi değil</b>, ben BEĞENMEDİM.", [["beğenmedim", 0.8], ["iyi değil", 0.5]], "tr"))
kontrol("vurgulama + HTML kaçışı", "<mark>iyi</mark>&lt;/b&gt;" not in v and "<mark>BEĞENMEDİM</mark>" in v
        and "&lt;b&gt;" in v, v)

kontrol("admin korumalı", c.get("/admin/").status_code == 302)
r = c.post("/admin/giris", data={"kullanici": "test", "sifre": "yanlis", "_csrf": csrf(c.get("/admin/giris"))})
kontrol("yanlış şifre reddedilir", "hatalı" in r.get_data(as_text=True))
r = c.post("/admin/giris", data={"kullanici": "test", "sifre": SIFRE, "_csrf": csrf(c.get("/admin/giris"))})
kontrol("giriş (Türkçe karakterli şifre)", r.status_code == 302)

for kaynak in ("kullanici", "veri_tr", "veri_en"):
    r = c.get(f"/admin/?kaynak={kaynak}")
    kontrol(f"rapor ekranı [{kaynak}]", r.status_code == 200)
    g = c.get(f"/admin/grafik/dagilim.png?kaynak={kaynak}")
    kontrol(f"  dağılım grafiği [{kaynak}]", g.status_code == 200 and g.data[:4] == b"\x89PNG")
    b = c.get(f"/admin/grafik/bulut.png?kaynak={kaynak}&sinif=olumlu")
    kontrol(f"  kelime bulutu [{kaynak}]", b.status_code == 200 and b.data[:4] == b"\x89PNG", f"{len(b.data)} bayt")

r = c.get("/admin/yorumlar?kaynak=kullanici")
kontrol("yorum listesi", r.status_code == 200)
yorum_id = re.search(r"/admin/yorumlar/(\d+)/etiket", r.get_data(as_text=True)).group(1)
r = c.post(f"/admin/yorumlar/{yorum_id}/etiket", data={"etiket": "olumlu", "_csrf": csrf(r)}, follow_redirects=True)
kontrol("etiket düzeltme", "Etiket kaydedildi" in r.get_data(as_text=True))

r = c.get("/admin/model")
kontrol("model sayfası", r.status_code == 200 and "Makro-F1" in r.get_data(as_text=True))
r = c.get("/admin/altyapi")
kontrol("altyapı sayfası", r.status_code == 200 and "Docker container" in r.get_data(as_text=True)
        and 'id="canli-kaynak"' in r.get_data(as_text=True))
o = c.get("/admin/altyapi/olcum").get_json()
kontrol("altyapı canlı ölçüm", o is not None and o["cpu_siniri"] and o["bellek_siniri"], str(o))
kontrol("karışıklık matrisi", c.get("/admin/model/grafik/tr_karisiklik_matrisi.png").status_code == 200)

r = c.get("/admin/filmler")
r = c.post("/admin/filmler", data={"ad": "Test Filmi", "yil": "2024", "turler": "Dram",
                                   "_csrf": csrf(r)}, follow_redirects=True)
kontrol("film ekleme", "kataloğa eklendi" in r.get_data(as_text=True))
kontrol("geçersiz yıl reddedilir", "Yıl geçerli değil" in c.post(
    "/admin/filmler", data={"ad": "X", "yil": "12", "_csrf": csrf(c.get("/admin/filmler"))}
).get_data(as_text=True))

print("\nSONUÇ:", "TÜMÜ GEÇTİ" if not hatalar else f"{len(hatalar)} HATA: {hatalar}")
raise SystemExit(1 if hatalar else 0)
