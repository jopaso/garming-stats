#!/bin/sh
set -eu

mkdir -p /data/garmin /data/gpx /data/backups
chown -R app:app /data

if [ "$(id -u)" = "0" ]; then
  exec runuser -u app -- "$@"
fi
exec "$@"
