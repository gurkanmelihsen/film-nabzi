"""Model servisi: yorumu sınıflandırır, güveni hesaplar, kararı etkileyen kelimeleri bulur
ve konu dışı / anlaşılamayan yorumları ayıklar.

Modeller:
  tr -> modeller/tr_model.joblib   (3 sınıf: olumsuz / nötr / olumlu)
  en -> modeller/imdb_model.joblib (2 sınıf: olumsuz / olumlu; düşük güvende "belirsiz")
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np

from metin import olumsuzluk_isaretle, temizle

MODEL_DOSYALARI = {"tr": "tr_model.joblib", "en": "imdb_model.joblib"}

# Eşikler — gerekçeleri ve doğrulama setindeki etkileri: egitim/esik_analizi.py
MIN_KELIME = 3            # bundan kısa yorumlar değerlendirilmez
MIN_KAPSAMA = 0.50        # kelimelerin en az yarısı modelin sözlüğünde olmalı
GUVEN_ESIGI = {"tr": 0.50, "en": 0.65}  # altında sonuç "belirsiz"
DIL_UYARI_KAPSAMA = 0.90  # diğer dilin sözlüğü yorumu en az bu kadar kapsıyorsa...
DIL_UYARI_FARKI = 0.10    # ...ve seçilen dilden bu kadar iyiyse "yanlış dil" uyarısı
ALAN_GUVEN_ESIGI = 0.80   # film kelimesi yoksa ve güven bunun altındaysa "konu dışı olabilir" uyarısı

# Film/dizi alanını işaret eden kelime kökleri (kelime bu köklerden biriyle başlıyorsa sayılır).
# Bilinçli olarak basit tutuldu.
ALAN_KOKLERI = {
    "tr": ("film", "dizi", "sinema", "oyuncu", "oyunculu", "rol", "sahne", "senaryo", "yönetmen",
           "izle", "izledi", "izlen", "seyret", "karakter", "kurgu", "final", "sezon", "bölüm",
           "efekt", "müzik", "konu", "hikaye", "hikâye", "aksiyon", "komedi", "dram", "korku",
           "gerilim", "animasyon", "başrol", "kadro", "jenerik", "fragman", "vizyon", "imdb",
           "oscar", "serinin", "seri", "çekim", "görüntü", "replik"),
    "en": ("film", "movie", "cinema", "actor", "actress", "acting", "cast", "role", "scene", "plot",
           "script", "screenplay", "director", "directed", "watch", "watched", "character", "story",
           "ending", "season", "episode", "series", "sequel", "effects", "soundtrack", "score",
           "comedy", "drama", "horror", "thriller", "animation", "performance", "imdb", "oscar",
           "cinematography", "dialogue", "trailer", "theater", "theatre", "show"),
}

_KELIME = re.compile(r"(?u)\b\w+\b")

# Otomatik dil tespiti için ipuçları: her dilin en sık işlev kelimeleri ve Türkçeye özgü harfler.
# Ölçüm (3000 TR + 3000 IMDb test yorumu): tam yorumda 1/6000, ilk 8 kelimede 8/6000,
# ilk 4 kelimede 135/6000 hata. İpuçları eşitse iki modelin sözlük kapsaması karşılaştırılır.
_TR_IPUCU = frozenset("ve bir bu çok da de ama ile için gibi ben ne daha değil mi mı mu mü kadar her şey hiç "
                      "iyi güzel olmuş olarak var yok ki diye sonra bence filmi filmin oldu ise".split())
_EN_IPUCU = frozenset("the a an and is it this of to was i in that but not very good bad movie its it's with "
                      "for as on are be have you all so just one".split())
_TR_HARF = frozenset("çğıöşüâî")
ACIKLAMA_ORANI = 0.15     # en güçlü kelimenin katkısının bu oranından zayıf kelimeler gösterilmez

# "Seyirci neyi sevdi?" — konu (yön) bazlı analiz. Yorum cümlelere ve "ama/fakat/but" ile ayrılan
# yan cümlelere bölünür; bir konunun anahtar kelimesini içeren her parça modele ayrı sorulur.
# Anahtar kelimeye dayalı, bilinçli olarak basit bir yaklaşımdır.
# Değerler kelime başlangıcıdır ("oyuncu" -> oyuncular, oyunculuk); tek kelime "=" ile tam eşleşir.
YONLER = {
    "Oyunculuk": {"tr": ("oyuncu", "oyunculu", "oynam", "oynay", "performans", "başrol", "rolü", "rolün",
                         "rolde", "rolle", "kadro"),
                  "en": ("acting", "actor", "actress", "performance", "cast")},
    "Hikâye": {"tr": ("senaryo", "hikaye", "hikâye", "öykü", "kurgu", "diyalog", "replik", "=konu", "konusu",
                      "konuyu", "konusunu"),
               "en": ("plot", "story", "script", "screenplay", "writing", "dialogue", "dialog")},
    "Müzik": {"tr": ("müzik", "soundtrack", "şarkı", "beste"),
              "en": ("music", "soundtrack", "=score", "song")},
    "Görüntü": {"tr": ("görüntü", "görsel", "efekt", "sinematograf", "kamera", "çekim", "fotoğraf"),
                "en": ("visual", "cinematograph", "effects", "camera", "photography", "shot")},
    "Final": {"tr": ("=sonu", "=sonunu", "=sonundaki", "final", "son sahne"),
              "en": ("ending", "=end", "finale", "climax")},
}
_PARCALA = re.compile(r"[.!?;\n]+|\s(?:ama|fakat|ancak|lakin|but|however|although)\s", re.IGNORECASE)


def alan_kelimesi_var(temiz: str, dil: str) -> bool:
    return any(k.startswith(ALAN_KOKLERI[dil]) for k in _KELIME.findall(temiz))


@dataclass
class Sonuc:
    durum: str                       # "tamam" | "belirsiz" | "kisa" | "konu_disi"
    etiket: str | None = None        # olumsuz / nötr / olumlu (durum "tamam" veya "belirsiz" ise)
    guven: float | None = None       # tahmin edilen sınıfın olasılığı
    olasiliklar: dict = field(default_factory=dict)
    destekleyen: list = field(default_factory=list)   # [(kelime, katkı)] — kararı destekleyen
    karsi: list = field(default_factory=list)         # [(kelime, katkı)] — karara karşı çıkan
    kapsama: float | None = None
    dil_uyarisi: str | None = None
    mesaj: str = ""
    alan_uyarisi: str | None = None  # film/dizi hakkında görünmüyorsa


class _DilModeli:
    def __init__(self, dil: str, yol: Path):
        self.dil = dil
        self.pipeline = joblib.load(yol)
        tfidf = self.pipeline.named_steps["tfidf"]
        clf = self.pipeline.named_steps["clf"]
        self.siniflar = list(clf.classes_)

        # Kelime özelliklerini ayıkla (TR'de FeatureUnion'ın ilk parçası, EN'de tamamı)
        if hasattr(tfidf, "transformer_list"):
            self.kelime_vec = dict(tfidf.transformer_list)["kelime"]
        else:
            self.kelime_vec = tfidf
        self.n_kelime = len(self.kelime_vec.vocabulary_)
        self.ozellik_adlari = self.kelime_vec.get_feature_names_out()
        self.tekil_sozluk = {k for k in self.kelime_vec.vocabulary_ if " " not in k}

        # Doğrusal ağırlıklar: sınıf başına bir satır (n_sinif x n_ozellik)
        if hasattr(clf, "coef_"):
            coef = clf.coef_
        else:  # CalibratedClassifierCV: 5 katlamanın ağırlık ortalaması
            coef = np.mean([c.estimator.coef_ for c in clf.calibrated_classifiers_], axis=0)
        if coef.shape[0] == 1:
            # İkili sınıflandırmada tek satır, siniflar[1] yönünü gösterir; diğer sınıf için ters işaret
            coef = np.vstack([-coef[0], coef[0]])
        self.agirlik = coef[:, : self.n_kelime]
        # Röntgen için tek eksen: olumlu ağırlığı eksi olumsuz ağırlığı (nötr sınıfı bu eksende ortada kalır)
        self.yon = self.agirlik[self.siniflar.index("olumlu")] - self.agirlik[self.siniflar.index("olumsuz")]
        # Model olumsuzluk işaretlemeyle eğitildiyse (egitim/olumsuzluk_deney.py) girdi de işaretlenir
        self.isaretli = getattr(self.pipeline, "olumsuzluk_isaretli", False)

    def girdi(self, temiz: str) -> str:
        return olumsuzluk_isaretle(temiz, self.dil) if self.isaretli else temiz

    def rontgen(self, temiz: str, sinir: int = 150) -> list[tuple[str, float, bool]]:
        """Metindeki her kelimenin olumlu (+) / olumsuz (-) yöndeki katkısı: [(kelime, katkı, olumsuzlanmış)].

        Yalnızca kelime ve kelime ikilisi özellikleri hesaba girer; TR modelindeki karakter parçaları
        gösterilemez, bu yüzden toplam modelin kararıyla birebir aynı değildir. İkili özelliğin
        katkısı iki kelimeye yarı yarıya paylaştırılır.
        """
        metin = self.girdi(temiz)
        kelimeler = _KELIME.findall(metin.lower())[:sinir]
        sozluk = self.kelime_vec.vocabulary_
        x = self.kelime_vec.transform([metin]).tocoo()
        deger = dict(zip(x.col, x.data))

        def katki(ozellik: str) -> float:
            j = sozluk.get(ozellik)
            return float(deger.get(j, 0.0) * self.yon[j]) if j is not None else 0.0

        sonuc = []
        for i, k in enumerate(kelimeler):
            s = katki(k)
            if i:
                s += katki(f"{kelimeler[i - 1]} {k}") / 2
            if i + 1 < len(kelimeler):
                s += katki(f"{k} {kelimeler[i + 1]}") / 2
            olumsuz = k.startswith("neg_")
            sonuc.append((k[4:] if olumsuz else k, round(s, 4), olumsuz))
        return sonuc

    def kapsama(self, temiz: str) -> float:
        kelimeler = _KELIME.findall(temiz)
        if not kelimeler:
            return 0.0
        return sum(k in self.tekil_sozluk for k in kelimeler) / len(kelimeler)

    def aciklama(self, temiz: str, sinif: str, adet: int = 6):
        x = self.kelime_vec.transform([temiz]).tocoo()
        i = self.siniflar.index(sinif)
        katki = {self.ozellik_adlari[j]: float(v * self.agirlik[i, j]) for j, v in zip(x.col, x.data)}
        sirali = sorted(katki.items(), key=lambda kv: kv[1], reverse=True)
        en_guclu = sirali[0][1] if sirali and sirali[0][1] > 0 else 0
        destek = [(k, round(v, 3)) for k, v in sirali if v > 0 and v >= en_guclu * ACIKLAMA_ORANI][:adet]
        karsi = [(k, round(v, 3)) for k, v in reversed(sirali) if v < 0][:3]
        return destek, karsi


class TahminServisi:
    def __init__(self, model_klasoru: Path):
        self.klasor = Path(model_klasoru)
        self._kilit = threading.Lock()
        self.modeller: dict[str, _DilModeli] = {}
        self.yukle()

    def yukle(self, dil: str | None = None) -> None:
        """Modelleri diskten (yeniden) yükler; yeniden eğitimden sonra da çağrılır."""
        for d in ([dil] if dil else MODEL_DOSYALARI):
            yeni = _DilModeli(d, self.klasor / MODEL_DOSYALARI[d])
            with self._kilit:
                self.modeller[d] = yeni

    def dil_tespit(self, metin: str) -> str:
        """Yorumun Türkçe mi İngilizce mi olduğunu tahmin eder."""
        kucuk_tr = temizle(metin, "tr")
        kucuk_en = temizle(metin, "en")
        tr = sum(k in _TR_IPUCU for k in _KELIME.findall(kucuk_tr)) + 2 * sum(h in _TR_HARF for h in kucuk_tr)
        en = sum(k in _EN_IPUCU for k in _KELIME.findall(kucuk_en))
        if tr != en:
            return "tr" if tr > en else "en"
        if len(self.modeller) < 2:
            return next(iter(self.modeller))
        return "tr" if self.modeller["tr"].kapsama(kucuk_tr) >= self.modeller["en"].kapsama(kucuk_en) else "en"

    def tahmin(self, metin: str, dil: str) -> Sonuc:
        model = self.modeller[dil]
        temiz = temizle(metin, dil)
        kelime_sayisi = len(_KELIME.findall(temiz))
        if kelime_sayisi < MIN_KELIME:
            return Sonuc("kisa", mesaj=f"Yorum çok kısa (en az {MIN_KELIME} kelime gerekli).")

        kapsama = model.kapsama(temiz)
        diger = "en" if dil == "tr" else "tr"
        dil_uyarisi = None
        if diger in self.modeller:
            diger_kapsama = self.modeller[diger].kapsama(temizle(metin, diger))
            if diger_kapsama >= DIL_UYARI_KAPSAMA and diger_kapsama - kapsama >= DIL_UYARI_FARKI:
                dil_uyarisi = ("Bu yorum İngilizce görünüyor; dil olarak English seçmeyi deneyin."
                               if diger == "en" else
                               "Bu yorum Türkçe görünüyor; dil olarak Türkçe seçmeyi deneyin.")
        if kapsama < MIN_KAPSAMA:
            return Sonuc("konu_disi", kapsama=round(kapsama, 2), dil_uyarisi=dil_uyarisi,
                         mesaj="Yorumdaki kelimelerin çoğu modelin tanıdığı film yorumu "
                               "kelimeleri arasında değil; sonuç güvenilir olmayacağı için gösterilmiyor.")

        olasilik = model.pipeline.predict_proba([model.girdi(temiz)])[0]
        olasiliklar = {s: round(float(p), 4) for s, p in zip(model.siniflar, olasilik)}
        etiket = model.siniflar[int(np.argmax(olasilik))]
        guven = float(np.max(olasilik))
        destek, karsi = model.aciklama(model.girdi(temiz), etiket)
        durum = "tamam" if guven >= GUVEN_ESIGI[dil] else "belirsiz"
        mesaj = "" if durum == "tamam" else (
            "Model bu yorum için kararsız; sonuç düşük güvenle verildi.")
        alan_uyarisi = None
        if not alan_kelimesi_var(temiz, dil) and guven < ALAN_GUVEN_ESIGI:
            alan_uyarisi = ("Bu yorum bir film hakkında görünmüyor; "
                            "sonuç anlamsız olabilir.")
        return Sonuc(durum, etiket, round(guven, 4), olasiliklar, destek, karsi,
                     round(kapsama, 2), dil_uyarisi, mesaj, alan_uyarisi)

    def yon_analizi(self, metin: str, dil: str) -> dict:
        """Konu -> etiket. Bir konu birden çok parçada geçerse çoğunluk; eşitlikte son parça."""
        model = self.modeller[dil]
        bulunan: dict[str, list[str]] = {}
        for parca in _PARCALA.split(metin):
            temiz = temizle(parca, dil)
            kelimeler = _KELIME.findall(temiz)
            if len(kelimeler) < 2:                    # "oyunculuk harikaydı" gibi iki kelimelik parça yeterli
                continue
            konular = [ad for ad, kokler in YONLER.items() if _konu_var(temiz, kelimeler, kokler[dil])]
            if not konular:
                continue
            olasilik = model.pipeline.predict_proba([model.girdi(temiz)])[0]
            if float(np.max(olasilik)) < GUVEN_ESIGI[dil]:
                continue                                  # kararsız parçalar sayılmaz
            etiket = model.siniflar[int(np.argmax(olasilik))]
            for ad in konular:
                bulunan.setdefault(ad, []).append(etiket)
        sonuc = {}
        for ad, etiketler in bulunan.items():
            sonuc[ad] = max(reversed(etiketler), key=etiketler.count)
        return sonuc


def _konu_var(temiz: str, kelimeler: list[str], kokler: tuple) -> bool:
    for kok in kokler:
        if kok.startswith("="):
            if kok[1:] in kelimeler:
                return True
        elif " " in kok:
            if kok in temiz:
                return True
        elif any(k.startswith(kok) for k in kelimeler):
            return True
    return False
