# Film Nabzı

Türkçe ve İngilizce film yorumlarının olumlu mu olumsuz mu olduğunu tahmin eden web uygulaması. Kararı hangi kelimelerin etkilediğini de gösterir.

*A Flask web app that predicts the sentiment of Turkish and English film reviews and shows which words drove the decision. The code and interface are in Turkish.*

![Canlı tahmin ekranı. Örnek yorum yüzde 86 olasılıkla olumlu bulunmuş; olumluya çeken kelimeler yeşil, olumsuza çekenler kırmızı.](gorseller/rontgen.png)

## Neler yapıyor?

- **Canlı tahmin:** Yorumu yazarken sonuç değişir. "Röntgen" her kelimenin kararı ne yöne çektiğini renkle gösterir.
- **Seyirci nabzı:** Bir filmin bütün yorumlarından olumlu, nötr ve olumsuz oranını çıkarır; oyunculuk, hikâye, müzik gibi konulara ayırır.
- **Emin değilse söyler:** Düşük güvende "Kararsız" der. Çok kısa ya da anlaşılmayan metne etiket vermez.
- **Yönetici paneli:** Rapor ve grafikler, yanlış etiketi düzeltme, düzeltmelerle yeniden eğitim ve container'ın canlı kaynak kullanımı.

![Katalog ekranı. Her filmin çizilmiş kapağı altında olumlu yorum oranı ve yorum sayısı var.](gorseller/katalog.png)

## Sonuçlar

Modellerin eğitimde görmediği yorumlardaki başarısı:

| Model | Veri | Doğruluk | Makro-F1 | Hep en sık sınıfı deseydi |
|---|---|---|---|---|
| Türkçe: TF-IDF (kelime + harf) + Logistic Regression | 69.797 yorum, 3 sınıf | %85,2 | 0,698 | %72,5 |
| İngilizce: TF-IDF (kelime) + LinearSVC | IMDb Large Movie Review Dataset, 2 sınıf | %91,2 | 0,912 | %50,2 |

![Türkçe modelin karışıklık matrisi](modeller/tr_karisiklik_matrisi.png)

**Zayıf yanı:** Türkçe model nötr yorumların yalnızca %35'ini tanıyor, çünkü veri setinde az nötr örnek var. İngilizce modelde nötr sınıfı yok. "Hiç de kötü değildi" gibi kısa olumsuzluk cümlelerini de yanlış okuyabiliyor.

## Nasıl çalışıyor?

```
Windows 11 → VirtualBox → Ubuntu 26.04 LTS → Docker → Flask + Gunicorn (8080)
```

Sanallaştırma dersinin final projesi olarak bu düzende geliştirildi. Docker kurulu bir Linux makine yeterli, sanal makine şart değil.

| Yol | İçerik |
|---|---|
| `app/` | Flask uygulaması, şablonlar, stil ve betikler |
| `egitim/` | Veri indirme, temizleme, model eğitimi ve deneyler |
| `modeller/` | Ölçüm sonuçları ve karışıklık matrisleri |
| `senkron.sh` | Kodu Windows'tan sanal makineye aktarır |

## Çalıştırma

Eğitilmiş modeller ve veri setleri depoda yok, önce onları üretmek gerekiyor. Komutlar proje klasöründe çalışır.

**1. Veriyi indir, modelleri eğit**

```bash
docker build -t film-nabzi-egitim egitim
docker run --rm -u "$(id -u):$(id -g)" -e MPLCONFIGDIR=/tmp \
  -v "$PWD:/proje" -w /proje/egitim film-nabzi-egitim sh -c "
    python veri_indir.py &&
    python hazirla.py tr imdb &&
    python egit.py tr imdb &&
    python olumsuzluk_deney.py imdb &&
    mv ../modeller/imdb_model_olumsuzluk.joblib ../modeller/imdb_model.joblib"
```

Son iki satır, İngilizce modeli "not good" gibi olumsuzlukları işaretleyerek yeniden eğitir. Uygulama bu modeli kullanır.

**2. Uygulamayı başlat**

```bash
cp .env.ornek .env        # ADMIN_SIFRE satırına bir şifre yaz
mkdir -p afisler
docker compose up -d --build
```

Site http://localhost:8080 adresinde açılır. İlk açılış birkaç dakika sürebilir, çünkü veri setindeki yorumlar tek tek işlenir.

**3. Test**

```bash
docker compose run --rm --no-deps web python duman_testi.py
```

**İsteğe bağlı:** Film afişleri ve IMDb puanları da depoda yok. Uygulama onlarsız da çalışır, afiş yerine filmin türüne göre renklenen bir kapak çizer. İndirmek için:

```bash
docker compose exec web python afis_indir.py
docker compose exec -T web python imdb_guncelle.py > app/imdb_puanlari.json
```

Puanlar imaja eklenir ve veritabanı ilk kez kurulurken okunur. Görünmeleri için veritabanını silip yeniden kurman gerekir; bu, girilen yorumları da siler:

```bash
docker compose down -v && docker compose up -d --build
```

## Veri kaynakları

- [TFLai/turkish_movie_sentiment](https://huggingface.co/datasets/TFLai/turkish_movie_sentiment): Türkçe film yorumları ve puanları
- [stanfordnlp/imdb](https://huggingface.co/datasets/stanfordnlp/imdb): Maas ve diğerleri, 2011
- [SetFit/sst5](https://huggingface.co/datasets/SetFit/sst5): yalnızca karşılaştırma deneyinde
- [IMDb Non-Commercial Datasets](https://developer.imdb.com/non-commercial-datasets/): puan ve oy sayıları, isteğe bağlı
- Wikidata ve Wikipedia: Türkçe film adları, yönetmenler, isteğe bağlı afişler

Gürkan Melih Şen, Aralık 2026. Tüm hakları saklıdır.
