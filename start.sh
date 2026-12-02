#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  StudioBook - start on macOS or Linux.
#
#    ./start.sh          this computer only
#    ./start.sh lan      let other devices on the same network connect
#
#  The first run creates .venv and installs Flask + segno, so it needs a moment
#  and an internet connection. Later runs start straight away.
# ---------------------------------------------------------------------------
set -e
cd "$(dirname "$0")"

ARGS=""
if [ "${1:-}" = "lan" ]; then
  export STUDIOBOOK_HOST=0.0.0.0
  ARGS="--lan"
else
  export STUDIOBOOK_HOST="${STUDIOBOOK_HOST:-127.0.0.1}"
fi
export STUDIOBOOK_DB="$PWD/studiobook.db"
if [ -n "${PORT:-}" ]; then ARGS="$ARGS --port $PORT"; fi
if [ -n "${STUDIOBOOK_NO_BROWSER:-}" ]; then ARGS="$ARGS --no-window"; fi

if [ ! -x ".venv/bin/python" ]; then
  echo "  First run: creating a private environment in .venv ..."
  python3 -m venv .venv
fi

if ! .venv/bin/python -c "import flask, segno" >/dev/null 2>&1; then
  echo "  Installing dependencies ..."
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -e .
fi

exec .venv/bin/python -m studiobook.desktop $ARGS
