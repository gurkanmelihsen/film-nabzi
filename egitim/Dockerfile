# Model eğitimi ve veri inceleme için ortam.
# Proje klasörü çalışma anında /proje olarak bağlanır (volume), imaja kopyalanmaz.
FROM python:3.12-slim

WORKDIR /proje
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

CMD ["python", "--version"]
