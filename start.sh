#!/bin/sh
set -eu
python manage.py collectstatic --noinput
exec gunicorn privacy_shield.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 2 --timeout 120 --access-logfile /dev/null
