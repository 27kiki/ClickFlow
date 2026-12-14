#!/bin/sh
set -eu
cd "$(dirname "$0")"
prefix=${PREFIX:-"$HOME/.local"}
id=app.clickflow.ClickFlow
exe="$prefix/bin/clickflow"
desktop="$prefix/share/applications/$id.desktop"
icon="$prefix/share/icons/hicolor/scalable/apps/$id.svg"
case ${1:-install} in
  install)
    ./clickflow --check
    install -Dm755 clickflow "$exe"
    install -Dm644 "$id.desktop" "$desktop"
    install -Dm644 "$id.svg" "$icon"
    python3 - "$desktop" "$exe" <<'PY'
from pathlib import Path
import sys
p,exe = Path(sys.argv[1]),sys.argv[2]
exe = exe.replace('\\','\\\\').replace('"','\\"').replace('%','%%').replace('$','\\$').replace(chr(96),'\\'+chr(96))
p.write_text(p.read_text().replace('Exec=clickflow',f'Exec="{exe}"'))
PY
    printf 'Installed %s\n' "$exe"
    ;;
  uninstall)
    if [ -f "$exe" ] && ! cmp -s clickflow "$exe"; then
        echo 'A different executable is present. Use the matching archive to uninstall.' >&2
        exit 1
    fi
    rm -f -- "$exe" "$desktop" "$icon"
    ;;
  *) echo "Use install or uninstall" >&2; exit 2 ;;
esac
