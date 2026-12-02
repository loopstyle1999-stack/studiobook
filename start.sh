#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  StudioBook - start the server on macOS or Linux.
#
#    ./start.sh          this computer only
#    ./start.sh lan      let other devices on the same network connect
#
#  The first run creates .venv and installs Flask, so it needs a moment and an
#  internet connection. Later runs start straight away.
# ---------------------------------------------------------------------------
set -e
cd "$(dirname "$0")"

if [ "${1:-}" = "lan" ]; then
  export STUDIOBOOK_HOST=0.0.0.0
else
  export STUDIOBOOK_HOST="${STUDIOBOOK_HOST:-127.0.0.1}"
fi
export STUDIOBOOK_DB="$PWD/studiobook.db"
export PORT="${PORT:-5000}"

if [ ! -x ".venv/bin/python" ]; then
  echo "  First run: creating a private environment in .venv ..."
  python3 -m venv .venv
fi

if ! .venv/bin/python -c "import flask" >/dev/null 2>&1; then
  echo "  Installing dependencies ..."
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -e .
fi

echo
echo "  Sign-in page : http://127.0.0.1:$PORT/login"
if [ "$STUDIOBOOK_HOST" = "0.0.0.0" ]; then
  LANIP="$(hostname -I 2>/dev/null | awk '{print $1}')"
  if [ -z "$LANIP" ]; then
    LANIP="$(ipconfig getifaddr en0 2>/dev/null || true)"
  fi
  if [ -n "$LANIP" ]; then
    echo "  Same network : http://$LANIP:$PORT/login"
  fi
fi
echo "  Keep this window open. Ctrl+C stops the server."
echo

# open the browser once the server has had a moment to bind the port
if [ -z "${STUDIOBOOK_NO_BROWSER:-}" ]; then
  ( sleep 2; (command -v xdg-open >/dev/null && xdg-open "http://127.0.0.1:$PORT/login") \
    || (command -v open >/dev/null && open "http://127.0.0.1:$PORT/login") || true ) >/dev/null 2>&1 &
fi

exec .venv/bin/python -m studiobook.app
