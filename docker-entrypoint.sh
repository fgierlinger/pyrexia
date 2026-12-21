#!/bin/sh
set -eu

python manage.py migrate --noinput

# The scheduler runs next to the web server; if it ever crashes, it starts again.
while true; do
  python manage.py scheduler || true
  sleep 60
done &

# The control socket would go to $HOME (/app, read-only for pyrexia); unused.
exec gunicorn pyrexia.wsgi --bind 0.0.0.0:8000 --workers 2 --access-logfile - \
  --no-control-socket
