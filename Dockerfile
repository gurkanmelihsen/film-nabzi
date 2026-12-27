# Film Nabzı web uygulaması
FROM python:3.12-slim

# Kelime bulutunda Türkçe karakterler için DejaVu yazı tipi
RUN apt-get update \
 && apt-get install -y --no-install-recommends fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

# Uygulama root olmayan bir kullanıcıyla çalışır
RUN useradd --uid 1000 --create-home uygulama \
 && mkdir -p /veri /afisler && chown uygulama:uygulama /veri /afisler   # adlandırılmış volume bu sahipliği devralır
WORKDIR /uygulama

COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Eğitimdeki metin temizleme ve pipeline tanımı uygulamayla birebir aynı olsun diye buradan kopyalanır
COPY egitim/metin.py egitim/egit.py ./
COPY app/ ./

ENV PYTHONUNBUFFERED=1 MPLCONFIGDIR=/tmp/matplotlib \
    VERI_KLASORU=/veri MODEL_KLASORU=/modeller EGITIM_VERISI=/egitim_verisi \
    UYGULAMA_IMAJI=film-nabzi:1.0
USER uygulama
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/', timeout=8)"

# Modeller bellekte büyük olduğu için tek süreç + iş parçacıkları (her süreç modelleri ayrıca yüklerdi)
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "1", "--threads", "4", "--timeout", "180", \
     "--access-logfile", "-", "uygulama:create_app()"]
