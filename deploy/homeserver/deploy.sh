#!/bin/sh
# Деплой сайту на домашній сервер (ssh homeserver, ~/apps/bmc-site). Секрети (.env) на сервері не чіпаються.
# Запуск з Мака в домашній мережі: sh deploy/homeserver/deploy.sh
set -e
cd "$(dirname "$0")/../.."
rsync -az --delete --exclude-from=.dockerignore --exclude deploy ./ homeserver:apps/bmc-site/src/
rsync -az deploy/homeserver/compose.yml homeserver:apps/bmc-site/compose.yml
ssh homeserver 'set -e
  cd ~/apps/bmc-site
  mkdir -p data
  nice -n 10 docker build -q -t bmc-site:home src >/dev/null
  docker compose up -d
  docker image prune -f >/dev/null
  sleep 4; curl -fsS -o /dev/null -w "luts %{http_code}\n" http://127.0.0.1:8081/luts
  docker compose ps'
python3 deploy/homeserver/tunnel.py
