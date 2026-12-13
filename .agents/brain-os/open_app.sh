#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VAULT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
DESKTOP_APP="$HOME/Desktop/wasdelo brain OS.app"

if [ -d "$DESKTOP_APP" ]; then
  /usr/bin/open -a "$DESKTOP_APP"
  exit 0
fi

URL="http://127.0.0.1:4321"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

PYTHON_BIN="$HOME/.local/bin/python3"
[ -x "$PYTHON_BIN" ] || PYTHON_BIN="python3"
"$PYTHON_BIN" "$VAULT_ROOT/.agents/hooks/brain_os_lifecycle.py" ensure >/dev/null 2>&1

if [ -x "$CHROME" ]; then
  "$CHROME" --app="$URL" >/dev/null 2>&1 &
else
  /usr/bin/open "$URL"
fi
