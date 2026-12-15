#!/bin/sh
# Builds the Linux version into dist/DesktopClock (run DesktopClock there).
# Needs: python3 with tkinter (Ubuntu/Debian: sudo apt install python3-tk)
set -e
cd "$(dirname "$0")"
python3 -m pip install --upgrade pyinstaller tzdata
python3 -m PyInstaller --noconfirm --clean --onedir --windowed \
  --name DesktopClock --add-data "clock.png:." --add-data "clock.ico:." \
  --collect-all tzdata desktop_clock.py
cp packaging/linux/install-menu-shortcut.sh dist/DesktopClock/
echo
echo "Done! Run: dist/DesktopClock/DesktopClock"
