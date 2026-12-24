# Desktop Clock

A free digital clock for your Windows desktop, with timer, stopwatch, alarms,
world clocks and music controls.

## ⬇️ Download

**[Download the latest version](https://github.com/forsakenstudioz/clock/releases/latest)**. Pick your system under **Assets**:

### Windows 10 / 11
- **DesktopClockSetup.exe**: the installer (recommended). Double-click it and follow the steps.
- **DesktopClock-windows-portable.zip**: no installation needed. Unzip it anywhere and run `DesktopClock.exe`.

> Windows may say **"Windows protected your PC"** because the app isn't code-signed.
> Click **More info** → **Run anyway**.

### Linux (64-bit)
- **DesktopClock-x86_64.AppImage**: one file, nothing to install. Make it executable
  (right-click → Properties → *Allow executing as program*, or `chmod +x DesktopClock-x86_64.AppImage`)
  and double-click it.
- **DesktopClock-linux-x86_64.tar.gz**: a portable folder. Extract it and run `DesktopClock`.
  Run `./install-menu-shortcut.sh` in that folder to add it to your applications menu.

> If the AppImage doesn't open on Ubuntu: `sudo apt install libfuse2` (Ubuntu 24.04: `libfuse2t64`).
> For the music bar: `sudo apt install playerctl`.
> Works on Ubuntu 22.04+, Debian 12+, Fedora, Linux Mint and most other distros with X11 or XWayland.

## Features

- **Clock**: 12 or 24 hour, seconds and date on or off
- **Any size**: drag a corner and everything scales with it; when it gets very small, only the time is left
- **Looks**: floating borderless widget or normal window; solid, semi-transparent or fully transparent background; your own colours
- **Placement**: always on top, normal, or stay on the desktop behind your apps; snaps to the screen edges
- **Small clock over full-screen videos** (Windows): appears by itself with your timer and exam countdown, and remembers its own size and place
- **Timer**: with quick presets
- **Stopwatch**: with laps
- **Pomodoro**: focus sessions and breaks, with a daily total
- **Exam countdown**: shows the days left until your next exam
- **Alarms**: repeat on chosen days, snooze, auto-stop, auto-snooze, and a choice of sound (beep, Windows tone, or your own .wav/.mp3)
- **Next alarm** shown under the clock
- **World clocks**: add any city or time zone, with your own names
- **Music controls**: shows the song that's playing (Spotify, YouTube, VLC…) with previous, play/pause and next buttons
- **Running apps** (Windows): lists your open and background apps under the clock; click the **✕** next to one to close it
- **Start with Windows** / **Start when I log in** (Linux)

## How to use

- **Right-click** the clock for all settings.
- **Double-click** it to open Timer, Stopwatch, Pomodoro, Exams, Alarms and World clocks.
- **Drag** it anywhere. Drag a **corner** (or use **Ctrl + mouse wheel**) to resize it.
- To turn the small full-screen clock off: right-click → **Window** → **Small clock over full-screen videos**. A few games that take over the whole screen can still hide it.

Settings, alarms and the error log are saved in the `data` folder inside the
installation folder. With the Linux AppImage, they're saved in a `DesktopClock-data` folder next to the AppImage file.

### Differences on Linux

- The music bar uses `playerctl`, which works with Spotify, VLC, Firefox, Chrome, Rhythmbox and others.
- "Transparent (text only)" is Windows-only. Semi-transparent works if your desktop has a compositor.
- The alarm sound plays through PulseAudio/PipeWire (`paplay`/`pw-play`). `.mp3` files need `ffplay`, `mpv` or `mpg123`.

## Build it yourself

**Windows**: requires Python 3.10+ and [Inno Setup 6](https://jrsoftware.org/isdl.php).
Run `build.bat`. This creates `installer\DesktopClockSetup.exe`.

**Linux**: requires Python 3.10+ with tkinter (`sudo apt install python3-tk`).
Run `./build_linux.sh`. This creates `dist/DesktopClock/DesktopClock`.

## Publishing a new version

Change the number in the `VERSION` file (for example to `1.2.0`) and push to
`main`. GitHub Actions builds the Windows and Linux versions and publishes them on the Releases
page as `v1.2.0`.
