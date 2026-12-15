#!/bin/sh
# Adds Desktop Clock to your applications menu (run from this folder).
# Remove it again with:  ./install-menu-shortcut.sh --remove
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
FILE="$APPS/desktopclock.desktop"

if [ "$1" = "--remove" ]; then
    rm -f "$FILE"
    echo "Removed Desktop Clock from the app menu."
    exit 0
fi

mkdir -p "$APPS"
cat > "$FILE" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Desktop Clock
Comment=Desktop clock with timer, stopwatch, alarms and world clocks
Exec="$HERE/DesktopClock"
Icon=$HERE/_internal/clock.png
Categories=Utility;Clock;
StartupWMClass=DesktopClock
Terminal=false
DESKTOP
chmod +x "$FILE"
echo "Desktop Clock added to your app menu."
