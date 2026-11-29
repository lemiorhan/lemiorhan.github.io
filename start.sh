#!/bin/sh
set -e
cd "$(dirname "$0")"
port="${1:-${PORT:-8000}}"
if [ -n "$DRAFTS" ]; then
  out="$(mktemp -d)"
  trap 'kill $server 2>/dev/null || :; rm -rf "$out"' EXIT
  trap 'exit 1' HUP INT TERM
  python3 build.py --drafts --out "$out"
  echo "http://127.0.0.1:$port/ (drafts, built in $out)"
  python3 -m http.server "$port" --bind 127.0.0.1 --directory "$out" &
  server=$!
  wait $server
  exit
fi
python3 build.py
echo "http://127.0.0.1:$port/"
exec python3 -m http.server "$port" --bind 127.0.0.1
