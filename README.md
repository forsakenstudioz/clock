# Desktop Clock

A free digital clock for your Windows desktop, with timer, stopwatch, alarms,
world clocks and music controls.

## ⬇️ Download

**[Download the latest version](https://github.com/forsakenstudioz/clock/releases/latest)**

On that page, under **Assets**:

- **DesktopClockSetup.exe**: the installer (recommended). Double-click it and follow the steps.
- **DesktopClock-portable.zip**: no installation needed. Unzip it anywhere and run `DesktopClock.exe`.

> Windows may say **"Windows protected your PC"** because the app isn't code-signed.
> Click **More info** → **Run anyway**.

Works on Windows 10 and 11 (64-bit).

## Features

- **Clock**: 12 or 24 hour, seconds and date on or off, four sizes
- **Looks**: floating borderless widget or normal window; solid, semi-transparent or fully transparent background; your own colours
- **Placement**: always on top, normal, or stay on the desktop behind your apps
- **Timer**: with quick presets
- **Stopwatch**: with laps
- **Alarms**: repeat on chosen days, snooze, auto-stop, auto-snooze, and a choice of sound (beep, Windows tone, or your own .wav/.mp3)
- **Next alarm** shown under the clock
- **World clocks**: add any city or time zone, with your own names
- **Music controls**: shows the song that's playing (Spotify, YouTube, VLC…) with previous, play/pause and next buttons
- **Start with Windows**

## How to use

- **Right-click** the clock for all settings.
- **Double-click** it to open Timer, Stopwatch, Alarms and World clocks.
- **Drag** it anywhere. Use **Ctrl + mouse wheel** to resize it.

Settings, alarms and the error log are saved in the `data` folder inside the
installation folder.

## Build it yourself

Requires Python 3.10+ and [Inno Setup 6](https://jrsoftware.org/isdl.php).

```
build.bat
```

This creates `installer\DesktopClockSetup.exe`.

## Publishing a new version

Change the number in the `VERSION` file (for example to `1.2.0`) and push to
`main`. GitHub Actions builds the installer and publishes it on the Releases
page as `v1.2.0`.
