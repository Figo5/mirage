#!/bin/sh
set -eu

if [ "${1:-}" = dashboard ]; then
    exec python -m mirage.dashboard
fi

if [ -z "${MIRAGE_UPSTREAM:-}" ]; then
    printf '%s\n' 'MIRAGE_UPSTREAM is required. Set it to the origin URL, such as http://app:3000.' >&2
    exit 1
fi

# Refuse to start on a bad config: mitmproxy would otherwise skip the addon
# and keep forwarding traffic as a plain, unprotected proxy.
python -m mirage.config

exec mitmdump --mode "reverse:$MIRAGE_UPSTREAM" \
    --listen-host 0.0.0.0 --listen-port 8080 --set block_global=false \
    -s /app/mirage/addon.py "$@"
