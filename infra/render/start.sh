#!/bin/sh
set -e
export PORT="${PORT:-10000}"
envsubst '${PORT}' < /opt/render/nginx.conf.template > /etc/nginx/nginx.conf
python manage.py migrate --noinput
python manage.py seed_demo
exec supervisord -n -c /opt/render/supervisord.conf
