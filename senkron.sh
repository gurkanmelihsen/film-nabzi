#!/usr/bin/env bash
# Windows'taki proje kodunu VM'deki ~/proje klasörüne aktarır (Git Bash'ten çalıştırın).
#   ./senkron.sh          -> kodu VM'e gönder
#   ./senkron.sh geri     -> VM'de üretilen metrik/rapor dosyalarını Windows'a al
set -euo pipefail
cd "$(dirname "$0")"
HEDEF=ubuntu-vm

if [[ "${1:-}" == "geri" ]]; then
  ssh "$HEDEF" 'cd ~/proje && tar cf - modeller/*.json modeller/*.png 2>/dev/null || true' | tar xf -
  echo "Metrik dosyaları alındı."
  exit 0
fi

tar cf - --exclude=.git --exclude=veri/ham --exclude=veri/islenmis \
  --exclude='modeller/*.joblib' --exclude=ekran_goruntuleri --exclude='*.pdf' --exclude='*.docx' \
  --exclude=__pycache__ --exclude=afisler . \
  | ssh "$HEDEF" 'mkdir -p ~/proje && tar xf - -C ~/proje'
echo "Kod VM'e aktarıldı: ~/proje"
