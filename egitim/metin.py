"""Eğitimde ve web uygulamasında AYNI şekilde kullanılan metin temizleme."""
import re

_URL = re.compile(r"https?://\S+|www\.\S+|\S+\.(?:com|net|org)\S*")
_TEKRAR = re.compile(r"(.)\1{2,}")  # "çooook" -> "çook"


def turkce_kucuk(s: str) -> str:
    # Python'un lower() fonksiyonu 'I' -> 'i' ve 'İ' -> 'i̇' yapar; Türkçe için düzeltilir.
    return s.replace("I", "ı").replace("İ", "i").lower()


def temizle(metin: str, dil: str) -> str:
    s = str(metin)
    s = turkce_kucuk(s) if dil == "tr" else s.lower()
    s = _URL.sub(" ", s)
    s = _TEKRAR.sub(r"\1\1", s)
    return " ".join(s.split())


# --- Olumsuzluk işaretleme -------------------------------------------------------------------
# Torba-kelime modeli "didn't like" içindeki "like"ı olumlu sayar. Klasik çözüm (Das & Chen 2001,
# Pang vd. 2002): olumsuzluk kelimesinden sonraki birkaç kelimeyi "neg_" önekiyle ayrı kelime yapmak.
# İngilizcede olumsuzluk kelimesi önce gelir (not good), Türkçede "değil" sonra gelir (iyi değil);
# Türkçenin ek ile yapılan olumsuzluğu (beğenmedim) zaten ayrı kelime olduğu için dokunulmaz.
_EN_OLUMSUZ = frozenset("not no never nothing nobody none nor neither cannot without hardly barely".split())
_EN_KESICI = frozenset("but however although though yet".split())   # olumsuzluğun etkisini bitirir
_TR_BAGLAC = frozenset("de da bile hiç".split())
_KISALTMA = re.compile(r"(\w)n't\b")                                   # didn't -> did not
_PARCA = re.compile(r"\w+|[^\w\s]")
OLUMSUZ_KAPSAM = 3


def olumsuzluk_isaretle(metin: str, dil: str) -> str:
    """temizle() çıktısına uygulanır. Örn: "i didn't like it" -> "i did not neg_like neg_it"."""
    if dil != "tr":
        metin = _KISALTMA.sub(r"\1 not", metin)
    cikti, kalan = [], 0
    for p in _PARCA.findall(metin):
        if not (p[0].isalnum() or p[0] == "_"):      # noktalama olumsuzluğun etkisini bitirir
            cikti.append(p)
            kalan = 0
        elif dil == "tr":
            if p.startswith("değil"):
                i = len(cikti) - 1                   # "iyi de değil": "de/da/bile" bağlacını atla
                while i >= 0 and cikti[i] in _TR_BAGLAC:
                    i -= 1
                if i >= 0 and cikti[i][0].isalnum() and not cikti[i].startswith("neg_"):
                    cikti[i] = "neg_" + cikti[i]     # "kötü değildi" -> "neg_kötü değildi"
            cikti.append(p)
        elif p in _EN_OLUMSUZ:
            cikti.append(p)
            kalan = OLUMSUZ_KAPSAM
        elif p in _EN_KESICI:
            cikti.append(p)
            kalan = 0
        else:
            cikti.append("neg_" + p if kalan else p)
            kalan = max(0, kalan - 1)
    return " ".join(cikti)
