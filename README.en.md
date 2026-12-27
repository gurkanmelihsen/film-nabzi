[Türkçe](README.md) | English

# Film Nabzı

A web app that predicts whether a Turkish or English film review is positive or negative. It also shows which words influenced the decision.

The name means "film pulse". The interface and the code comments are in Turkish.

![Live prediction screen in Turkish. A sample review is rated 86 percent likely to be positive. Words that pushed the result towards positive are green, words that pushed it towards negative are red.](gorseller/rontgen.png)

*The sample review says: "The acting was great, Marlon Brando is superb. But the film is a bit long and the ending did not satisfy me at all." The result reads "Positive, 86%".*

## What it does

- **Live prediction:** The result changes as you type. The "Röntgen" (X-ray) view colours each word by the direction it pulled the decision.
- **Audience pulse:** Works out the share of positive, neutral and negative reviews for a film and breaks them down by topic, such as acting, story and music.
- **Says when it is not sure:** At low confidence the answer is "Kararsız" (undecided). Text that is very short or makes no sense gets no label.
- **Admin panel:** Reports and charts, fixing wrong labels, retraining with those fixes, and live resource usage of the container.

![Catalogue screen in Turkish. Each film has a drawn cover with the share of positive reviews and the number of reviews below it.](gorseller/katalog.png)

## Results

Scores on reviews the models did not see during training:

| Model | Data | Accuracy | Macro F1 | Always guessing the most common class |
|---|---|---|---|---|
| Turkish: TF-IDF (word + character) + Logistic Regression | 69,797 reviews, 3 classes | 85.2% | 0.698 | 72.5% |
| English: TF-IDF (word) + LinearSVC | IMDb Large Movie Review Dataset, 2 classes | 91.2% | 0.912 | 50.2% |

![Confusion matrix of the Turkish model on the test set. Correct predictions: 2121 negative, 381 neutral, 9393 positive. 539 neutral reviews were predicted as positive and 169 as negative.](modeller/tr_karisiklik_matrisi.png)

*Rows are the actual class, columns the predicted one. Olumsuz: negative, nötr: neutral, olumlu: positive.*

**Weak spot:** The Turkish model recognises only 35% of neutral reviews, because the data set has few neutral examples. The English model has no neutral class. Short negated sentences such as "Hiç de kötü değildi" ("It wasn't bad at all") can also be misread.

## How it works

```
Windows 11 → VirtualBox → Ubuntu 26.04 LTS → Docker → Flask + Gunicorn (8080)
```

It was built on this setup as the final project of a virtualization course. Any Linux machine with Docker is enough; the virtual machine is not required.

| Path | Contents |
|---|---|
| `app/` | Flask app, templates, styles and scripts |
| `egitim/` | Data download, cleaning, model training and experiments |
| `modeller/` | Scores and confusion matrices |
| `senkron.sh` | Copies the code from Windows to the virtual machine |

## Running it

The trained models and the data sets are not in the repository, so you have to produce them first. Run the commands in the project folder.

**1. Download the data and train the models**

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

The last two lines retrain the English model with negations like "not good" marked. The app uses this model.

**2. Start the app**

```bash
cp .env.ornek .env        # set a password on the ADMIN_SIFRE line
mkdir -p afisler
docker compose up -d --build
```

The site opens at http://localhost:8080. The first start can take a few minutes, because the reviews in the data set are processed one by one.

**3. Test**

```bash
docker compose run --rm --no-deps web python duman_testi.py
```

**Optional:** Film posters and IMDb ratings are not in the repository either. The app works without them and draws a cover coloured by the film's genre instead of a poster. To download them:

```bash
docker compose exec web python afis_indir.py
docker compose exec -T web python imdb_guncelle.py > app/imdb_puanlari.json
```

The ratings are added to the image and read when the database is first created. To see them you have to delete the database and create it again, which also deletes any reviews you entered:

```bash
docker compose down -v && docker compose up -d --build
```

## Data sources

- [TFLai/turkish_movie_sentiment](https://huggingface.co/datasets/TFLai/turkish_movie_sentiment): Turkish film reviews and their ratings
- [stanfordnlp/imdb](https://huggingface.co/datasets/stanfordnlp/imdb): Maas et al., 2011
- [SetFit/sst5](https://huggingface.co/datasets/SetFit/sst5): only in the comparison experiment
- [IMDb Non-Commercial Datasets](https://developer.imdb.com/non-commercial-datasets/): ratings and vote counts, optional
- Wikidata and Wikipedia: Turkish film titles, directors, optional posters

Gürkan Melih Şen, December 2026. All rights reserved.
