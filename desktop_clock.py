"""
Desktop Clock - a digital clock for Windows with timer, stopwatch,
alarms and music controls.

Right-click the clock for all settings. Double-click it to open
Clock Tools (Timer / Stopwatch / Alarms). Settings, alarms and the error
log are saved in the "data" folder inside the installation folder.

Run:   pythonw desktop_clock.py      (no console window)
Build: build.bat                     (makes installer\\DesktopClockSetup.exe)
"""

import asyncio
import ctypes
import datetime as dt
import json
import math
import os
import re
import sys
import threading
import time
import tkinter as tk
import uuid
from tkinter import colorchooser, filedialog, ttk

APP_NAME = "DesktopClock"
IS_WIN = sys.platform == "win32"
FONT = "Segoe UI"
SYMBOL_FONT = "Segoe UI Symbol"

# Colour used as the "see-through" key in transparent mode.
TRANSPARENT_KEY = "#010203"

# Font sizes: (time, small text)
SIZES = {
    "small": (22, 10),
    "medium": (36, 12),
    "large": (56, 16),
    "huge": (84, 22),
}
SIZE_ORDER = ["small", "medium", "large", "huge"]
MIN_FONT, MAX_FONT = 9, 200     # limits when dragging a corner
FULLSCREEN_FONT = 14            # small clock over full-screen videos
GRIP = 14                       # how close to a corner counts as "corner"
SNAP = 14                       # how close to a screen edge it snaps
# Small-text size for a time size; sizes in between are interpolated.
SMALL_TEXT = [(9, 6), (14, 8), (22, 10), (36, 12), (56, 16), (84, 22),
              (200, 50)]
# When the clock gets small, extras disappear below these time sizes.
HIDE_BELOW = {"apps": 18, "music": 18, "world": 15, "alarm": 15, "date": 12,
              "countdown": 11}
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# ------------------------------------------------------- Windows API setup
if IS_WIN:
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.GetWindow.restype = wintypes.HWND
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND,
                                    ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int,
                                    wintypes.UINT]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetForegroundWindow.argtypes = []
    user32.GetWindowRect.argtypes = [wintypes.HWND,
                                     ctypes.POINTER(wintypes.RECT)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR,
                                     ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE,
                                       ctypes.POINTER(MONITORINFO)]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                    wintypes.WPARAM, wintypes.LPARAM]
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                     wintypes.LPARAM)
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR,
                                      ctypes.c_int]
    dwmapi = ctypes.windll.dwmapi
    dwmapi.DwmGetWindowAttribute.argtypes = [
        wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

    # Own copy of kernel32, so these types don't affect other code.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL,
                                     wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD)]
    kernel32.K32EnumProcesses.argtypes = [
        ctypes.POINTER(wintypes.DWORD), wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD)]
    kernel32.ProcessIdToSessionId.argtypes = [
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
HWND_TOPMOST = -1
GW_HWNDPREV = 3
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010

# Media keys (work with Spotify, browsers, VLC, Windows Media Player...)
VK_MEDIA = {"next": 0xB0, "prev": 0xB1, "play": 0xB3}

DEFAULTS = {
    "mode": "widget",          # widget | window
    "layer": "top",            # top | normal | desktop
    "hour_24": False,
    "show_seconds": True,
    "show_date": True,
    "background": "semi",      # solid | semi | transparent
    "opacity": 0.85,
    "text_color": "#FFFFFF",
    "bg_color": "#1E1E1E",
    "size": "medium",          # small | medium | large | huge
    "font_size": None,         # own size (dragged corner); None = "size"
    "snap": True,              # line up with the screen edges
    "fs_mini": True,           # small clock over full-screen videos
    "fs_size": FULLSCREEN_FONT,
    "fs_x": None,              # None = top-right corner
    "fs_y": None,
    "show_countdown": True,    # days left until the next exam
    "countdowns": [],          # {"name": "Exam", "date": "2027-02-28"}
    "pomo_focus": 25,          # minutes
    "pomo_break": 5,
    "pomo_long": 15,           # break after every 4th focus session
    "pomo_log": {},            # {"2026-12-23": {"sessions": 4, "seconds": 6000}}
    "locked": False,
    "x": None,
    "y": None,
    "show_status": True,       # running timer / stopwatch under the clock
    "music_bar": "auto",       # auto | always | off
    "timer_last": [0, 5, 0],   # h, m, s
    "alarms": [],              # {id, time "HH:MM", label, days[], enabled}
    "show_next_alarm": True,   # upcoming alarm under the clock
    "ring_seconds": 60,        # auto-cut after this long
    "after_ring": "snooze",    # snooze | stop   (when nobody responds)
    "escalate": True,          # start gentle, get more urgent
    "sound": "beep",           # beep | windows | file
    "sound_file": "",
    "show_world": True,        # world clocks under the main clock
    "world_clocks": [],        # {"zone": "Europe/London", "name": "London"}
    "show_apps": True,         # running apps with a close button (Windows)
    "apps_background": True,   # also apps without a window (Discord...)
    "hidden_apps": [],         # {"key", "name"} not shown in that line
}

# Popular cities shown first when adding a world clock: (city, country, zone)
CITIES = [
    ("New York", "USA", "America/New_York"),
    ("Los Angeles", "USA", "America/Los_Angeles"),
    ("Chicago", "USA", "America/Chicago"),
    ("Denver", "USA", "America/Denver"),
    ("Phoenix", "USA", "America/Phoenix"),
    ("Anchorage", "USA", "America/Anchorage"),
    ("Honolulu", "USA", "Pacific/Honolulu"),
    ("Toronto", "Canada", "America/Toronto"),
    ("Vancouver", "Canada", "America/Vancouver"),
    ("Mexico City", "Mexico", "America/Mexico_City"),
    ("Sao Paulo", "Brazil", "America/Sao_Paulo"),
    ("Buenos Aires", "Argentina", "America/Argentina/Buenos_Aires"),
    ("London", "UK", "Europe/London"),
    ("Dublin", "Ireland", "Europe/Dublin"),
    ("Paris", "France", "Europe/Paris"),
    ("Berlin", "Germany", "Europe/Berlin"),
    ("Amsterdam", "Netherlands", "Europe/Amsterdam"),
    ("Madrid", "Spain", "Europe/Madrid"),
    ("Rome", "Italy", "Europe/Rome"),
    ("Zurich", "Switzerland", "Europe/Zurich"),
    ("Stockholm", "Sweden", "Europe/Stockholm"),
    ("Warsaw", "Poland", "Europe/Warsaw"),
    ("Athens", "Greece", "Europe/Athens"),
    ("Istanbul", "Turkey", "Europe/Istanbul"),
    ("Moscow", "Russia", "Europe/Moscow"),
    ("Cairo", "Egypt", "Africa/Cairo"),
    ("Johannesburg", "South Africa", "Africa/Johannesburg"),
    ("Lagos", "Nigeria", "Africa/Lagos"),
    ("Nairobi", "Kenya", "Africa/Nairobi"),
    ("Dubai", "UAE", "Asia/Dubai"),
    ("Abu Dhabi", "UAE", "Asia/Dubai"),
    ("Riyadh", "Saudi Arabia", "Asia/Riyadh"),
    ("Doha", "Qatar", "Asia/Qatar"),
    ("Kuwait City", "Kuwait", "Asia/Kuwait"),
    ("Muscat", "Oman", "Asia/Muscat"),
    ("Bahrain", "Bahrain", "Asia/Bahrain"),
    ("Tehran", "Iran", "Asia/Tehran"),
    ("Karachi", "Pakistan", "Asia/Karachi"),
    ("Chennai", "India", "Asia/Kolkata"),
    ("New Delhi", "India", "Asia/Kolkata"),
    ("Mumbai", "India", "Asia/Kolkata"),
    ("Kathmandu", "Nepal", "Asia/Kathmandu"),
    ("Colombo", "Sri Lanka", "Asia/Colombo"),
    ("Dhaka", "Bangladesh", "Asia/Dhaka"),
    ("Yangon", "Myanmar", "Asia/Yangon"),
    ("Bangkok", "Thailand", "Asia/Bangkok"),
    ("Ho Chi Minh City", "Vietnam", "Asia/Ho_Chi_Minh"),
    ("Singapore", "Singapore", "Asia/Singapore"),
    ("Kuala Lumpur", "Malaysia", "Asia/Kuala_Lumpur"),
    ("Jakarta", "Indonesia", "Asia/Jakarta"),
    ("Manila", "Philippines", "Asia/Manila"),
    ("Hong Kong", "China", "Asia/Hong_Kong"),
    ("Beijing", "China", "Asia/Shanghai"),
    ("Shanghai", "China", "Asia/Shanghai"),
    ("Taipei", "Taiwan", "Asia/Taipei"),
    ("Seoul", "South Korea", "Asia/Seoul"),
    ("Tokyo", "Japan", "Asia/Tokyo"),
    ("Perth", "Australia", "Australia/Perth"),
    ("Adelaide", "Australia", "Australia/Adelaide"),
    ("Brisbane", "Australia", "Australia/Brisbane"),
    ("Sydney", "Australia", "Australia/Sydney"),
    ("Melbourne", "Australia", "Australia/Melbourne"),
    ("Auckland", "New Zealand", "Pacific/Auckland"),
    ("UTC", "Universal time", "UTC"),
]


# ------------------------------------------------------------- time zones
_zone_cache = {}


def get_zone(name):
    """ZoneInfo for a zone name, or None if it isn't available.
    (Windows needs the 'tzdata' package from requirements.txt.)"""
    if name in _zone_cache:
        return _zone_cache[name]
    try:
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(name)
    except Exception:
        zone = None
    _zone_cache[name] = zone
    return zone


def all_zone_names():
    try:
        from zoneinfo import available_timezones
        return sorted(z for z in available_timezones()
                      if "/" in z and not z.startswith(("Etc/", "SystemV/")))
    except Exception:
        return []


def utc_offset_text(zone):
    off = dt.datetime.now(zone).utcoffset() or dt.timedelta(0)
    mins = int(off.total_seconds() // 60)
    sign = "+" if mins >= 0 else "-"
    h, m = divmod(abs(mins), 60)
    return f"UTC{sign}{h}" + (f":{m:02d}" if m else "")


def difference_text(zone):
    """How far ahead/behind of this computer's time, e.g. '-5:30 hrs'."""
    there = dt.datetime.now(zone).utcoffset() or dt.timedelta(0)
    here = dt.datetime.now().astimezone().utcoffset() or dt.timedelta(0)
    mins = int((there - here).total_seconds() // 60)
    if mins == 0:
        return "Same time"
    sign = "+" if mins > 0 else "-"
    h, m = divmod(abs(mins), 60)
    return f"{sign}{h}:{m:02d} hrs"


def world_time_text(zone, hour_24, local_day=None):
    now = dt.datetime.now(zone)
    text = fmt_wall(now, hour_24)
    local_day = local_day or dt.date.today()
    if now.date() != local_day:
        text += f" ({DAY_NAMES[now.weekday()]})"
    return text

SNOOZE_MINUTES = 5
MAX_AUTO_SNOOZES = 3
WINDOWS_ALARM_TONE = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                                  "Media", "Alarm01.wav")


# ---------------------------------------------------------------- settings
def app_dir():
    """Folder the clock is installed in (next to the .exe or script).
    For a Linux AppImage: the folder the .AppImage file is in."""
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        return os.path.dirname(os.path.abspath(appimage))
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def clean_env():
    """Environment for starting other programs (paplay, playerctl...).
    A packaged app changes LD_LIBRARY_PATH, which can crash them."""
    env = dict(os.environ)
    if getattr(sys, "frozen", False) and not IS_WIN:
        orig = env.get("LD_LIBRARY_PATH_ORIG")
        if orig is not None:
            env["LD_LIBRARY_PATH"] = orig
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


def run_quiet(cmd, timeout=3):
    """Run a command, return its output (or None if it failed)."""
    import subprocess
    try:
        out = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=timeout, env=clean_env())
        return out.stdout if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def resource_path(name):
    """Files bundled with the app (e.g. the icon)."""
    base = getattr(sys, "_MEIPASS", app_dir())
    return os.path.join(base, name)


def _old_data_dir():
    """Fallback location: %APPDATA% on Windows, ~/.config on Linux."""
    if IS_WIN:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = (os.environ.get("XDG_CONFIG_HOME")
                or os.path.join(os.path.expanduser("~"), ".config"))
    return os.path.join(base, APP_NAME)


def data_dir():
    """Settings, alarms and error log live in <install folder>/data
    (next to an AppImage: DesktopClock-data). If that folder can't be
    written to, fall back to %APPDATA% / ~/.config."""
    if getattr(data_dir, "cached", None):
        return data_dir.cached
    name = "DesktopClock-data" if os.environ.get("APPIMAGE") else "data"
    folder = os.path.join(app_dir(), name)
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
    except OSError:
        folder = _old_data_dir()
        os.makedirs(folder, exist_ok=True)
    # One-time move of settings from the old location (%APPDATA%).
    old = os.path.join(_old_data_dir(), "settings.json")
    new = os.path.join(folder, "settings.json")
    if (os.path.normcase(old) != os.path.normcase(new)
            and os.path.exists(old) and not os.path.exists(new)):
        try:
            import shutil
            shutil.copy2(old, new)
        except OSError:
            pass
    data_dir.cached = folder
    return folder


def config_path():
    return os.path.join(data_dir(), "settings.json")


def log_path():
    return os.path.join(data_dir(), "error.log")


_instance_mutex = None


def already_running():
    """True if another Desktop Clock is already open.
    On Windows the mutex name is also used by the installer."""
    global _instance_mutex
    if not IS_WIN:
        import fcntl
        import tempfile
        lock = os.path.join(os.environ.get("XDG_RUNTIME_DIR")
                            or tempfile.gettempdir(),
                            f"desktopclock-{os.getuid()}.lock")
        try:
            _instance_mutex = open(lock, "w")
            fcntl.flock(_instance_mutex, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except OSError:
            return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool,
                                      ctypes.c_wchar_p]
    _instance_mutex = kernel32.CreateMutexW(None, False, "DesktopClockMutex")
    return ctypes.get_last_error() == 183   # ERROR_ALREADY_EXISTS


def log_error(where=""):
    """Append the current error to error.log (for bug reports)."""
    import traceback
    try:
        with open(log_path(), "a", encoding="utf-8") as f:
            f.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {where}\n")
            f.write(traceback.format_exc())
    except OSError:
        pass


def setup_crash_logging():
    import faulthandler
    try:  # also records hard crashes that close the app instantly
        setup_crash_logging.file = open(log_path(), "a", encoding="utf-8")
        faulthandler.enable(setup_crash_logging.file)
    except (OSError, ValueError, RuntimeError):
        pass


def load_settings():
    cfg = json.loads(json.dumps(DEFAULTS))  # deep copy
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            saved = json.load(f)
        for key in DEFAULTS:
            if key in saved:
                cfg[key] = saved[key]
    except (OSError, ValueError):
        pass
    if cfg["size"] not in SIZES:
        cfg["size"] = DEFAULTS["size"]
    if not isinstance(cfg["alarms"], list):
        cfg["alarms"] = []
    cfg["alarms"] = [a for a in cfg["alarms"]
                     if isinstance(a, dict) and re.match(
                         r"^\d{2}:\d{2}$", str(a.get("time", "")))]
    if not isinstance(cfg["world_clocks"], list):
        cfg["world_clocks"] = []
    cfg["world_clocks"] = [w for w in cfg["world_clocks"]
                           if isinstance(w, dict) and w.get("zone")]
    for w in cfg["world_clocks"]:
        w["name"] = str(w.get("name") or w["zone"].split("/")[-1]
                        .replace("_", " "))
    clean_new_settings(cfg)
    return cfg


def clamp_font(value):
    return max(MIN_FONT, min(MAX_FONT, int(value)))


def small_text_size(font_size):
    """Size of the small text that suits this time size."""
    for (t0, s0), (t1, s1) in zip(SMALL_TEXT, SMALL_TEXT[1:]):
        if font_size <= t1:
            return max(6, round(s0 + (font_size - t0) * (s1 - s0)
                                / (t1 - t0)))
    return SMALL_TEXT[-1][1]


def parse_date(text):
    try:
        return dt.date.fromisoformat(str(text))
    except ValueError:
        return None


def days_left_text(day, today=None):
    n = (day - (today or dt.date.today())).days
    if n < 0:
        return "passed"
    return "today!" if n == 0 else "tomorrow" if n == 1 else f"{n} days"


def clean_new_settings(cfg):
    """Repair hand-edited or damaged values of the newer settings."""
    def number(key, lo, hi):
        v = cfg[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            v = DEFAULTS[key]
        cfg[key] = max(lo, min(hi, int(v)))
    if cfg["font_size"] is not None:
        try:
            cfg["font_size"] = clamp_font(cfg["font_size"])
        except (TypeError, ValueError):
            cfg["font_size"] = None
    number("fs_size", MIN_FONT, MAX_FONT)
    number("pomo_focus", 1, 180)
    number("pomo_break", 1, 60)
    number("pomo_long", 1, 120)
    if not all(isinstance(cfg[k], int) for k in ("fs_x", "fs_y")):
        cfg["fs_x"] = cfg["fs_y"] = None
    items = cfg["countdowns"] if isinstance(cfg["countdowns"], list) else []
    cfg["countdowns"] = [{"name": str(c.get("name") or "Exam"),
                          "date": c["date"]} for c in items
                         if isinstance(c, dict) and parse_date(c.get("date"))]
    hidden = cfg["hidden_apps"] if isinstance(cfg["hidden_apps"], list) else []
    cfg["hidden_apps"] = [{"key": str(h["key"]),
                           "name": str(h.get("name") or h["key"])}
                          for h in hidden if isinstance(h, dict)
                          and h.get("key")]
    log = cfg["pomo_log"] if isinstance(cfg["pomo_log"], dict) else {}
    cfg["pomo_log"] = {
        day: v for day, v in log.items()
        if parse_date(day) and isinstance(v, dict)
        and all(isinstance(v.get(k), int) for k in ("sessions", "seconds"))}


# -------------------------------------------------------- screen helpers
# Windows' own full-screen surfaces: desktop, Alt+Tab, Start, lock screen.
NOT_FULLSCREEN = {"Progman", "WorkerW", "Shell_TrayWnd",
                  "XamlExplorerHostIslandWindow", "MultitaskingViewFrame",
                  "ForegroundStaging", "Windows.UI.Core.CoreWindow"}


def window_rect(hwnd):
    r = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return r.left, r.top, r.right, r.bottom


def monitor_rects(hwnd):
    """(whole monitor, area without the taskbar) for a window."""
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    monitor = user32.MonitorFromWindow(hwnd, 2)       # 2 = nearest
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    return tuple((r.left, r.top, r.right, r.bottom)
                 for r in (info.rcMonitor, info.rcWork))


def is_fullscreen(hwnd):
    """True if this window covers its whole monitor (video, game...)."""
    if not hwnd or not user32.IsWindowVisible(hwnd):
        return False
    name = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, name, 64)
    if name.value in NOT_FULLSCREEN:
        return False
    r, rects = window_rect(hwnd), monitor_rects(hwnd)
    if not r or not rects:
        return False
    m = rects[0]
    if r == m:
        return True
    # Bigger than the monitor: full screen, unless it has a title bar
    # (a maximised window when the taskbar hides itself).
    has_title = (user32.GetWindowLongW(hwnd, -16) & 0xC00000) == 0xC00000
    return (r[0] <= m[0] and r[1] <= m[1] and r[2] >= m[2] and r[3] >= m[3]
            and not has_title)


def save_settings(cfg):
    try:
        with open(config_path(), "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except OSError:
        pass


# ------------------------------------------------------ start with Windows
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def startup_command():
    if getattr(sys, "frozen", False):          # running as the .exe
        return f'"{sys.executable}"'
    exe = sys.executable
    pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pythonw):                # avoid a console window
        exe = pythonw
    return f'"{exe}" "{os.path.abspath(__file__)}"'


def _autostart_file():
    base = (os.environ.get("XDG_CONFIG_HOME")
            or os.path.join(os.path.expanduser("~"), ".config"))
    return os.path.join(base, "autostart", "DesktopClock.desktop")


def _linux_exec_line():
    if os.environ.get("APPIMAGE"):
        return f'"{os.environ["APPIMAGE"]}"'
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{os.path.abspath(__file__)}"'


def _linux_set_startup(enabled):
    path = _autostart_file()
    try:
        if enabled:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nType=Application\n"
                        "Name=Desktop Clock\n"
                        f"Exec={_linux_exec_line()}\n"
                        "X-GNOME-Autostart-enabled=true\n")
        elif os.path.exists(path):
            os.remove(path)
        return True
    except OSError:
        return False


def startup_enabled():
    if not IS_WIN:
        return os.path.exists(_autostart_file())
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
        return True
    except OSError:
        return False


def startup_target_exists():
    """Does the autostart entry point at files that still exist?"""
    if not IS_WIN:
        return False               # always rewritten on Linux
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            command = str(winreg.QueryValueEx(key, APP_NAME)[0])
    except OSError:
        return False
    paths = re.findall(r'"([^"]+)"', command)
    return bool(paths) and all(os.path.exists(p) for p in paths)


def set_startup(enabled):
    if not IS_WIN:
        return _linux_set_startup(enabled)
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ,
                                  startup_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


# ------------------------------------------------------------ small helpers
def fmt_duration(seconds, centis=False):
    """1:05  /  1:02:05  (optionally with .cc hundredths)."""
    seconds = max(0.0, seconds)
    whole = int(seconds)
    h, rem = divmod(whole, 3600)
    m, s = divmod(rem, 60)
    text = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
    if centis:
        text += f".{int((seconds - whole) * 100):02d}"
    return text


def fmt_countdown(seconds):
    return fmt_duration(math.ceil(max(0.0, seconds) - 1e-6))


def fmt_alarm_time(hhmm, hour_24):
    h, m = map(int, hhmm.split(":"))
    if hour_24:
        return f"{h:02d}:{m:02d}"
    return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def fmt_days(days):
    days = sorted(set(days))
    if not days:
        return "Once"
    if days == list(range(7)):
        return "Every day"
    if days == [0, 1, 2, 3, 4]:
        return "Weekdays"
    if days == [5, 6]:
        return "Weekends"
    return ", ".join(DAY_NAMES[d] for d in days)


PLAYERCTL_CMD = {"play": "play-pause", "next": "next", "prev": "previous"}


def press_media_key(name):
    if not IS_WIN:
        # Linux: playerctl talks to any MPRIS player (Spotify, VLC,
        # Firefox, Chrome, Rhythmbox...).
        threading.Thread(target=run_quiet,
                         args=(["playerctl", PLAYERCTL_CMD[name]],),
                         daemon=True).start()
        return
    vk = VK_MEDIA[name]
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)   # KEYEVENTF_KEYUP


_beeping = threading.Lock()
BEEP_PATTERN = ((988, 150), (1319, 150), (988, 150), (1319, 300))

# Linux: system alarm sounds that most desktops ship with.
LINUX_ALARM_TONES = [
    "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga",
    "/usr/share/sounds/freedesktop/stereo/complete.oga",
    "/usr/share/sounds/freedesktop/stereo/bell.oga",
]


def linux_beep_file():
    """Write the two-tone beep as a small .wav once, return its path."""
    import tempfile
    import wave
    path = os.path.join(tempfile.gettempdir(),
                        f"desktopclock-beep-{os.getuid()}.wav")
    if os.path.exists(path):
        return path
    rate = 22050
    frames = bytearray()
    for freq, ms in BEEP_PATTERN:
        n = int(rate * ms / 1000)
        for i in range(n):
            fade = min(1.0, i / 200, (n - i) / 200)   # no clicks
            v = int(12000 * fade * math.sin(2 * math.pi * freq * i / rate))
            frames += v.to_bytes(2, "little", signed=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return path


def linux_player_command(path):
    """A command that plays this sound file, using whatever player
    is installed (PulseAudio / PipeWire / ALSA / ffmpeg / mpv...)."""
    import shutil
    ext = os.path.splitext(path)[1].lower()
    candidates = []
    if ext in (".wav", ".oga", ".ogg", ".flac"):
        candidates += [["paplay"], ["pw-play"]]
    if ext == ".wav":
        candidates.append(["aplay", "-q"])
    candidates += [["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"],
                   ["mpv", "--no-video", "--really-quiet"],
                   ["mpg123", "-q"],
                   ["cvlc", "--play-and-exit", "--quiet"],
                   ["pw-play"]]
    for cmd in candidates:
        if shutil.which(cmd[0]):
            return cmd + [path]
    return None


def play_alert():
    """A short two-tone beep, played in the background."""
    def worker():
        if not _beeping.acquire(blocking=False):
            return
        try:
            if IS_WIN:
                import winsound
                for freq, ms in BEEP_PATTERN:
                    winsound.Beep(freq, ms)
            else:
                cmd = linux_player_command(linux_beep_file())
                if cmd:
                    run_quiet(cmd, timeout=5)
                else:
                    print("\a", end="", flush=True)
        except Exception:
            pass
        finally:
            _beeping.release()
    threading.Thread(target=worker, daemon=True).start()


class AlarmSound:
    """Plays the chosen alarm sound: built-in beep, the system alarm
    tone, or the user's own .wav / .mp3 file (Windows: MCI; Linux:
    paplay / pw-play / ffplay / mpv...)."""
    ALIAS = "dclock_alarm"

    def __init__(self, cfg):
        self.cfg = cfg
        self._open = None
        self._proc = None          # Linux player process

    def _mci(self, command):
        buf = ctypes.create_unicode_buffer(128)
        err = ctypes.windll.winmm.mciSendStringW(command, buf, 128, 0)
        return err, buf.value

    def _path(self):
        kind = self.cfg["sound"]
        if kind == "windows":
            tones = [WINDOWS_ALARM_TONE] if IS_WIN else LINUX_ALARM_TONES
            for tone in tones:
                if os.path.exists(tone):
                    return tone
        if kind == "file" and os.path.exists(self.cfg["sound_file"]):
            return self.cfg["sound_file"]
        return None

    def uses_file(self):
        return self._path() is not None

    def play_once(self):
        path = self._path()
        if not path:
            play_alert()
            return
        if not IS_WIN:
            self._linux_play(path)
            return
        try:
            if self._open != path:
                self.stop()
                err, _ = self._mci(
                    f'open "{path}" type mpegvideo alias {self.ALIAS}')
                if err:
                    play_alert()
                    return
                self._open = path
            _, mode = self._mci(f"status {self.ALIAS} mode")
            if mode != "playing":            # loop the file
                self._mci(f"play {self.ALIAS} from 0")
        except Exception:
            log_error("alarm sound")
            play_alert()

    def _linux_play(self, path):
        import subprocess
        if self._proc and self._proc.poll() is None:
            return                          # still playing: keep looping
        cmd = linux_player_command(path)
        if not cmd:
            play_alert()
            return
        try:
            self._proc = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=clean_env())
        except OSError:
            log_error("alarm sound")
            play_alert()

    def stop(self):
        if self._open and IS_WIN:
            try:
                self._mci(f"stop {self.ALIAS}")
                self._mci(f"close {self.ALIAS}")
            except Exception:
                pass
        self._open = None
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except OSError:
                pass
        self._proc = None


def pick_fonts(root):
    """Use Segoe UI on Windows, a good installed font on Linux."""
    global FONT, SYMBOL_FONT
    from tkinter import font as tkfont
    families = set(tkfont.families(root))
    for name in ("Segoe UI", "Ubuntu", "Cantarell", "Noto Sans",
                 "DejaVu Sans", "Liberation Sans"):
        if name in families:
            FONT = name
            break
    if "Segoe UI Symbol" in families:
        SYMBOL_FONT = "Segoe UI Symbol"
    elif "DejaVu Sans" in families:
        SYMBOL_FONT = "DejaVu Sans"
    else:
        SYMBOL_FONT = FONT


def fmt_wall(when, hour_24):
    """Clock time of a datetime, e.g. 7:05 AM or 07:05."""
    return fmt_alarm_time(f"{when.hour:02d}:{when.minute:02d}", hour_24)


# ----------------------------------------------------- now-playing watcher
class MediaWatcher(threading.Thread):
    """Reads what's playing from Windows (needs the optional 'winrt'
    packages from requirements.txt). Without them, music buttons still
    work - only the song title and auto show/hide are missing."""

    def __init__(self):
        super().__init__(daemon=True)
        self.available = False
        self.info = None   # {"title", "artist", "playing"}

    def run(self):
        if not IS_WIN:
            self._linux_loop()
            return
        try:
            from winrt.windows.media.control import \
                GlobalSystemMediaTransportControlsSessionManager as Manager
        except Exception:
            return
        try:
            asyncio.run(self._loop(Manager))
        except Exception:
            log_error("media watcher stopped")

    def _linux_loop(self):
        """Linux: ask playerctl (MPRIS) what's playing."""
        import shutil
        if not shutil.which("playerctl"):
            return
        self.available = True
        fmt = "{{status}}\t{{title}}\t{{artist}}"
        while True:
            out = run_quiet(["playerctl", "metadata", "--format", fmt])
            info = None
            if out:
                parts = (out.rstrip("\n").split("\t") + ["", "", ""])[:3]
                status, title, artist = parts
                if status in ("Playing", "Paused") and (title or artist):
                    info = {"title": title, "artist": artist,
                            "playing": status == "Playing"}
            self.info = info
            time.sleep(0.8)

    async def _loop(self, Manager):
        manager = await Manager.request_async()
        self.available = True
        logged = False
        while True:
            try:
                session = manager.get_current_session()
                if session is None:
                    self.info = None
                else:
                    props = await session.try_get_media_properties_async()
                    status = int(session.get_playback_info().playback_status)
                    self.info = {
                        "title": props.title or "",
                        "artist": props.artist or "",
                        "playing": status == 4,   # 4 = Playing
                    }
            except Exception:
                self.info = None
                if not logged:
                    log_error("media watcher")
                    logged = True
            await asyncio.sleep(0.7)


# ----------------------------------------------------------- running apps
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe",
            "opera.exe", "vivaldi.exe"}
APP_NAMES = {"chrome.exe": "Chrome", "msedge.exe": "Edge",
             "explorer.exe": "File Explorer",
             "windowsterminal.exe": "Terminal",
             "telegram.exe": "Telegram", "code.exe": "VS Code"}
# Drivers and parts of Windows: never listed as background apps.
NOT_BACKGROUND = re.compile(
    r"\\(windows|razer|nvidia corporation|lenovo|clicktorun"
    r"|windowsapps\\(microsoft\.|microsoftwindows\.|advancedmicrodevices)[^\\]*)"
    r"\\", re.I)
CLOSE_GRACE = 4           # seconds an app gets to exit by itself...
CLOSE_GRACE_BROWSER = 12  # ...browsers may still be saving the session
WM_CLOSE = 0x0010


def app_path_key(path):
    """A path without version numbers, so it survives app updates:
    ...\\Discord\\app-1.0.9\\Discord.exe -> ...\\discord\\*\\discord.exe"""
    return "\\".join("*" if re.search(r"\d+\.\d+", part) else part
                     for part in path.lower().split("\\"))


def tray_app_keys():
    """Programs that Windows remembers having a tray icon."""
    import winreg
    keys = set()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Control Panel\NotifyIconSettings") as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i)) as k:
                        path = winreg.QueryValueEx(k, "ExecutablePath")[0]
                except OSError:
                    continue
                # Known folders are stored as {GUID}\...: drop that part.
                keys.add(app_path_key(re.sub(r"^\{[^}]*\}", "", str(path))))
    except OSError:
        pass                      # Windows 10 doesn't have this list
    return tuple(k for k in keys if k)


def process_path(pid):
    handle = kernel32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf,
                                                 ctypes.byref(size))
        return buf.value if ok else ""
    finally:
        kernel32.CloseHandle(handle)


def own_session_pids():
    """Processes of the person who is logged in here."""
    pids = (wintypes.DWORD * 8192)()
    used = wintypes.DWORD()
    if not kernel32.K32EnumProcesses(pids, ctypes.sizeof(pids),
                                     ctypes.byref(used)):
        return []
    mine, other = wintypes.DWORD(), wintypes.DWORD()
    kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(mine))
    return [pid for pid in pids[:used.value // 4]
            if pid and kernel32.ProcessIdToSessionId(pid, ctypes.byref(other))
            and other.value == mine.value]


_app_names = {}


def app_name(path):
    """Friendly name of a program, e.g. 'Discord'."""
    if path in _app_names:
        return _app_names[path]
    exe = os.path.basename(path)
    name = APP_NAMES.get(exe.lower(), "")
    if not name:
        try:
            ver = ctypes.windll.version
            size = ver.GetFileVersionInfoSizeW(path, None)
            data = ctypes.create_string_buffer(size)
            ptr, n = ctypes.c_void_p(), ctypes.c_uint()
            if size and ver.GetFileVersionInfoW(path, 0, size, data) and \
                    ver.VerQueryValueW(data, r"\VarFileInfo\Translation",
                                       ctypes.byref(ptr), ctypes.byref(n)) \
                    and n.value >= 4:
                lang = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_ushort))
                key = (rf"\StringFileInfo\{lang[0]:04x}{lang[1]:04x}"
                       r"\FileDescription")
                if ver.VerQueryValueW(data, key, ctypes.byref(ptr),
                                      ctypes.byref(n)) and n.value:
                    name = ctypes.wstring_at(ptr).strip()
        except (OSError, ValueError):
            pass
    _app_names[path] = name or os.path.splitext(exe)[0]
    return _app_names[path]


def app_windows():
    """(hwnd, title, class) of every window that has a taskbar button."""
    found = []

    def check(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        style = user32.GetWindowLongW(hwnd, -20)
        if not style & 0x40000 and (        # WS_EX_APPWINDOW
                style & 0x08000080          # tool window / never active
                or user32.GetWindow(hwnd, 4)):         # has an owner
            return True
        title = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 256)
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if not title.value or cls.value in NOT_FULLSCREEN:
            return True
        cloaked = wintypes.DWORD()
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
        # Hidden by Windows: a suspended Store app - or, for a normal
        # program, a window on another virtual desktop (2), which counts.
        if cloaked.value and (cloaked.value != 2 or cls.value
                              == "ApplicationFrameWindow"):
            return True
        found.append((hwnd, title.value, cls.value))
        return True

    user32.EnumWindows(WNDENUMPROC(check), 0)
    return found


def running_apps(background=True):
    """Open apps, then apps that only run in the background. Each is
    {"key", "name", "hwnds", "pids", "background"}; pids are only filled
    in for apps that may be ended when closing the window isn't enough."""
    apps = {}
    for hwnd, title, cls in app_windows():
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            continue
        path = process_path(pid.value)
        if cls == "ApplicationFrameWindow" or not path:
            # Store apps share one host process: tell them apart by title.
            key, name = "title:" + title, title
        else:
            key, name = app_path_key(path), app_name(path)
        app = apps.setdefault(key, {"key": key, "name": name, "hwnds": [],
                                    "pids": [], "background": False})
        app["hwnds"].append(hwnd)
    if background:
        tray = tray_app_keys()
        for pid in own_session_pids():
            path = process_path(pid)
            if pid == os.getpid() or not path or NOT_BACKGROUND.search(path):
                continue
            key = app_path_key(path)
            if not (os.path.basename(key) in BROWSERS or key.endswith(tray)):
                continue
            app = apps.setdefault(key, {
                "key": key, "name": app_name(path), "hwnds": [],
                "pids": [], "background": True})
            app["pids"].append(pid)
    return sorted(apps.values(),
                  key=lambda a: (a["background"], a["name"].lower()))


def end_process(pid, key):
    """End a process, if it still is the program we think it is."""
    if app_path_key(process_path(pid)) != key:
        return True
    handle = kernel32.OpenProcess(0x0001, False, pid)    # TERMINATE
    if not handle:
        return False
    try:
        return bool(kernel32.TerminateProcess(handle, 0))
    finally:
        kernel32.CloseHandle(handle)


def close_app(key):
    """Close one app completely. Its windows are asked to close, so it
    can still offer to save your work. It's only ended by force when no
    window is left and it keeps running in the background."""
    def find():
        return next((a for a in running_apps() if a["key"] == key), None)

    app = find()
    if app and app["hwnds"]:
        for hwnd in app["hwnds"]:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        grace = (CLOSE_GRACE_BROWSER if os.path.basename(key) in BROWSERS
                 else CLOSE_GRACE)
        until = time.monotonic() + grace
        while time.monotonic() < until:
            time.sleep(0.3)
            app = find()
            if not app:
                return
        if app["hwnds"]:
            return              # asking to save, or it refused: leave it
    if app:
        for pid in app["pids"]:
            end_process(pid, key)


class AppWatcher(threading.Thread):
    """Keeps the list of running apps up to date in the background."""

    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.apps = []
        self.closing = set()       # keys of apps being closed right now
        self._wake = threading.Event()

    def refresh(self):
        self._wake.set()

    def run(self):
        logged = False
        while True:
            try:
                self.apps = (running_apps(self.cfg["apps_background"])
                             if self.cfg["show_apps"] else [])
            except Exception:
                if not logged:
                    log_error("app watcher")
                    logged = True
            self._wake.wait(2)
            self._wake.clear()

    def close(self, key):
        if key in self.closing:
            return
        self.closing.add(key)

        def worker():
            try:
                close_app(key)
                time.sleep(0.3)
            except Exception:
                log_error("closing an app")
            finally:
                self.closing.discard(key)
                self.refresh()
        threading.Thread(target=worker, daemon=True).start()


# ------------------------------------------------------------------- clock
class ClockMenu(tk.Menu):
    """A menu whose commands run after it has closed. On Windows Tk runs
    them while the menu is still open, and replacing the clock's labels
    at that moment crashes the whole app."""

    def __init__(self, parent, run_later):
        super().__init__(parent, tearoff=0)
        self._run_later = run_later

    def add(self, itemType, cnf={}, **kw):
        options = {**cnf, **kw}
        command = options.get("command")
        if command:
            options["command"] = lambda: self._run_later(command)
        super().add(itemType, options)


class DesktopClock:
    def __init__(self):
        if IS_WIN:
            try:  # sharp text on high-DPI screens
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass

        self.cfg = load_settings()
        self._drag_dx = self._drag_dy = 0
        self._dragging = False
        self._drag_from = None
        self._borderless = None   # unknown until first applied
        self._hover = False
        self._hover_until = 0.0
        self._resize = None       # details of a corner drag in progress
        self._menu_open = False
        self._menu_commands = []  # chosen in the menu, run once it closes
        self._mini = False        # small clock over a full-screen window
        self._fs_hwnd = None      # that full-screen window
        self._fs_seen = 0
        self._fs_checked = 0.0
        # Pomodoro: phase is None | "focus" | "break" | "long"
        self.pomo = {"phase": None, "running": False, "end": 0.0,
                     "remaining": 0.0, "done": 0}

        # Timer / stopwatch / alarm state
        self.timer = {"running": False, "end": 0.0, "remaining": 0.0,
                      "total": 0.0}
        self.sw = {"running": False, "start": 0.0, "elapsed": 0.0,
                   "laps": []}
        self._fired = set()        # alarm firings already handled
        self._rings = []           # Ring objects (popups, snoozed alarms)
        self._sound_on = False
        self.sound = AlarmSound(self.cfg)
        self.tools = None

        self.media = MediaWatcher()
        self.media.start()
        self.apps = AppWatcher(self.cfg)
        if IS_WIN:
            self.apps.start()

        self.root = tk.Tk(className="DesktopClock")
        self.root.report_callback_exception = \
            lambda *a: log_error("callback error")
        self.root.title("Desktop Clock")
        self.root.resizable(False, False)
        pick_fonts(self.root)
        try:   # icon used by every window of the app
            if IS_WIN:
                if os.path.exists(resource_path("clock.ico")):
                    self.root.iconbitmap(default=resource_path("clock.ico"))
            elif os.path.exists(resource_path("clock.png")):
                self._icon = tk.PhotoImage(file=resource_path("clock.png"))
                self.root.iconphoto(True, self._icon)
        except tk.TclError:
            pass
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        self._build_face()
        self._build_menu()
        self.rebuild_world_rows()

        self.apply_settings()
        self._place_initially()

        # Repair the autostart entry if the app was moved. An entry that
        # still works is left alone: it may belong to another copy.
        if startup_enabled() and not startup_target_exists():
            set_startup(True)
        self.v_startup.set(startup_enabled())

        if IS_WIN:
            threading.Thread(target=self._keep_awake, daemon=True,
                             args=(self.root.winfo_id(),)).start()
        self._tick()
        self._fast_loop()

    @staticmethod
    def _keep_awake(hwnd):
        """Tk can miss its own timer when another program captures the
        window (screenshots, previews). The clock would then stand still,
        and alarms ring late, until the next mouse move. An empty message
        twice a second wakes it up."""
        while user32.PostMessageW(hwnd, 0, 0, 0):      # 0 = WM_NULL
            time.sleep(0.5)

    # ------------------------------------------------------------- face
    def _build_face(self):
        r = self.root
        self.frame = tk.Frame(r, padx=18, pady=8)
        self.frame.pack(fill="both", expand=True)
        self.frame.columnconfigure(0, weight=1)

        self.time_label = tk.Label(self.frame)
        self.time_label.grid(row=0, column=0)
        self.date_label = tk.Label(self.frame)
        self.date_label.grid(row=1, column=0)
        self.status_label = tk.Label(self.frame)
        self.status_label.grid(row=2, column=0)
        self.count_label = tk.Label(self.frame)
        self.count_label.grid(row=3, column=0)
        self.alarm_label = tk.Label(self.frame)
        self.alarm_label.grid(row=4, column=0)

        # World clocks: one row per city (filled by rebuild_world_rows)
        self.world_frame = tk.Frame(self.frame)
        self.world_frame.grid(row=5, column=0, pady=(4, 0))
        self._world_rows = []          # (name_label, time_label, zone)

        # Music bar: song title + buttons
        self.media_frame = tk.Frame(self.frame)
        self.media_frame.grid(row=6, column=0, pady=(4, 0))
        self.song_label = tk.Label(self.media_frame)
        self.song_label.pack()
        self.btn_frame = tk.Frame(self.media_frame)
        self.btn_frame.pack()
        self.btn_prev = tk.Label(self.btn_frame, text="⏮",
                                 cursor="hand2", padx=6)
        self.btn_play = tk.Label(self.btn_frame, text="⏯",
                                 cursor="hand2", padx=6)
        self.btn_next = tk.Label(self.btn_frame, text="⏭",
                                 cursor="hand2", padx=6)
        for b, key in ((self.btn_prev, "prev"), (self.btn_play, "play"),
                       (self.btn_next, "next")):
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, k=key: self.media_button(k))
            b.bind("<Button-3>", self._show_menu)

        # Running apps, each with a close button (see update_apps)
        self.apps_frame = tk.Frame(self.frame)
        self.apps_frame.grid(row=7, column=0, pady=(6, 0))
        self._apps_shown = None        # what the line shows now

        # Small handle in the corner, visible while the mouse is over
        # the clock. (All four corners can be dragged.)
        self.grip = tk.Label(r, text="◢", bd=0, padx=0, pady=0)

        self._bg_widgets = [r, self.frame, self.time_label, self.date_label,
                            self.status_label, self.alarm_label,
                            self.count_label, self.grip,
                            self.world_frame,
                            self.media_frame, self.song_label,
                            self.btn_frame, self.btn_prev, self.btn_play,
                            self.btn_next, self.apps_frame]

        for w in (r, self.frame, self.time_label, self.date_label,
                  self.status_label, self.alarm_label, self.song_label,
                  self.media_frame, self.world_frame, self.count_label,
                  self.apps_frame, self.grip):
            self._bind_face(w)
        for w in (self.time_label, self.date_label, self.status_label):
            w.bind("<Double-Button-1>", lambda e: self.open_tools())
        self.alarm_label.bind("<Double-Button-1>",
                              lambda e: self.open_tools("alarms"))
        self.count_label.bind("<Double-Button-1>",
                              lambda e: self.open_tools("countdown"))
        r.bind("<FocusIn>", lambda e: self._send_to_back())

    def _bind_face(self, w):
        """Drag to move, drag a corner (or Ctrl+wheel) to resize,
        right-click for the menu."""
        w.bind("<Button-1>", self._start_drag)
        w.bind("<B1-Motion>", self._drag)
        w.bind("<ButtonRelease-1>", self._end_drag)
        w.bind("<Motion>", self._update_cursor)
        w.bind("<Button-3>", self._show_menu)
        w.bind("<Control-MouseWheel>", self._wheel_resize)

    # ------------------------------------------------------- world clocks
    def rebuild_world_rows(self):
        """Create one row per world clock on the clock face."""
        for name_lbl, time_lbl, _ in self._world_rows:
            name_lbl.destroy()
            time_lbl.destroy()
        self._world_rows = []
        for i, wc in enumerate(self.cfg["world_clocks"]):
            zone = get_zone(wc["zone"])
            if zone is None:
                continue
            name_lbl = tk.Label(self.world_frame, text=wc["name"],
                                anchor="w")
            time_lbl = tk.Label(self.world_frame, anchor="e")
            name_lbl.grid(row=i, column=0, sticky="w")
            time_lbl.grid(row=i, column=1, sticky="e", padx=(16, 0))
            for w in (name_lbl, time_lbl):
                self._bind_face(w)
                w.bind("<Double-Button-1>",
                       lambda e: self.open_tools("world"))
            self._world_rows.append((name_lbl, time_lbl, zone))
        self._style_world_rows()
        self.update_world_clocks()

    def _style_world_rows(self):
        small = small_text_size(self.font_size())
        fg = self.cfg["text_color"]
        bg = self.world_frame.cget("bg")
        for name_lbl, time_lbl, _ in self._world_rows:
            name_lbl.config(font=(FONT, small), fg=fg, bg=bg)
            time_lbl.config(font=(FONT, small, "bold"), fg=fg, bg=bg)

    def update_world_clocks(self):
        show = (self.cfg["show_world"] and self._world_rows
                and self._fits("world"))
        if not show:
            self.world_frame.grid_remove()
            return
        local_day = dt.date.today()
        for _, time_lbl, zone in self._world_rows:
            text = world_time_text(zone, self.cfg["hour_24"], local_day)
            if time_lbl.cget("text") != text:
                time_lbl.config(text=text)
        self.world_frame.grid()

    # ------------------------------------------------------ running apps
    def update_apps(self, force=False):
        """One "name ✕" per running app, wrapped to the clock's width."""
        if self._menu_open:
            return                 # _menu_closed() catches up
        from tkinter import font as tkfont
        hidden = {h["key"] for h in self.cfg["hidden_apps"]}
        apps = [a for a in self.apps.apps if a["key"] not in hidden]
        if not (self.cfg["show_apps"] and self._fits("apps")):
            apps = []
        shown = [(a["key"], a["name"], a["background"],
                  a["key"] in self.apps.closing) for a in apps]
        if shown == self._apps_shown and not force:
            return
        size = max(small_text_size(self.font_size()) - 2, 6)
        if self._dragging:
            # Don't replace labels under the mouse: that would end the
            # drag. Only scale them; _end_drag() does the rest.
            if force:
                for row in self.apps_frame.winfo_children():
                    for w in row.winfo_children():
                        w.config(font=(w.font_family, size, *w.font_style))
                if shown:
                    self.apps_frame.grid()
                else:
                    self.apps_frame.grid_remove()
            return
        self._apps_shown = shown
        for child in self.apps_frame.winfo_children():
            child.destroy()
        if not shown:
            self.apps_frame.grid_remove()
            return
        fg, bg = self.cfg["text_color"], self.apps_frame.cget("bg")
        limit = max(self.time_label.winfo_reqwidth(),
                    self.date_label.winfo_reqwidth())
        row, used = None, 0
        for key, name, background, closing in shown:
            text = name if len(name) <= 20 else name[:19] + "…"
            style = (FONT, size, "italic") if background else (FONT, size)
            width = (tkfont.Font(font=style).measure(text)
                     + tkfont.Font(font=(SYMBOL_FONT, size)).measure("✕")
                     + 26)
            if row is None or used + width > limit:
                row, used = tk.Frame(self.apps_frame, bg=bg), 0
                row.pack()
                self._bind_face(row)
            used += width
            name_lbl = tk.Label(row, text=text, font=style, fg=fg, bg=bg,
                                padx=0, pady=0)
            name_lbl.pack(side="left", padx=(6, 0))
            self._bind_face(name_lbl)
            x_lbl = tk.Label(row, text="…" if closing else "✕", fg=fg,
                             bg=bg, font=(SYMBOL_FONT, size), padx=5, pady=0,
                             cursor="" if closing else "hand2")
            x_lbl.pack(side="left", padx=(0, 4))
            if not closing:
                x_lbl.bind("<Enter>", lambda e: e.widget.config(fg="#FF5555"))
                x_lbl.bind("<Leave>", lambda e: e.widget.config(
                    fg=self.cfg["text_color"]))
                x_lbl.bind("<Button-1>", lambda e, k=key: self._close_app(k))
            name_lbl.font_family, x_lbl.font_family = FONT, SYMBOL_FONT
            name_lbl.font_style = style[2:]
            x_lbl.font_style = ()
            # "break": the clock itself must not react to the click too.
            for w in (name_lbl, x_lbl):
                w.bind("<Button-3>", lambda e, k=key, n=name:
                       self._show_app_menu(e, k, n))
        self.apps_frame.grid()

    def _close_app(self, key):
        self.apps.close(key)
        self.root.after_idle(self.update_apps)
        return "break"

    def _show_app_menu(self, event, key, name):
        m = self.app_menu
        m.delete(0, "end")
        m.add_command(label=f"Close {name}",
                      command=lambda: self._close_app(key))
        m.add_command(label=f"Don't show {name} here",
                      command=lambda: self._hide_app(key, name))
        self._popup(m, event)
        return "break"

    def _hide_app(self, key, name):
        self.cfg["hidden_apps"].append({"key": key, "name": name})
        save_settings(self.cfg)
        self.update_apps()

    def _unhide_apps(self):
        self.cfg["hidden_apps"] = []
        save_settings(self.cfg)
        self.update_apps()

    # ------------------------------------------------------------- menu
    def _build_menu(self):
        c = self.cfg
        self.v_mode = tk.StringVar(value=c["mode"])
        self.v_layer = tk.StringVar(value=c["layer"])
        self.v_24 = tk.BooleanVar(value=c["hour_24"])
        self.v_sec = tk.BooleanVar(value=c["show_seconds"])
        self.v_date = tk.BooleanVar(value=c["show_date"])
        self.v_bg = tk.StringVar(value=c["background"])
        self.v_opacity = tk.DoubleVar(value=c["opacity"])
        self.v_size = tk.StringVar(
            value="" if c["font_size"] else c["size"])
        self.v_snap = tk.BooleanVar(value=c["snap"])
        self.v_fs = tk.BooleanVar(value=c["fs_mini"])
        self.v_count = tk.BooleanVar(value=c["show_countdown"])
        self.v_locked = tk.BooleanVar(value=c["locked"])
        self.v_status = tk.BooleanVar(value=c["show_status"])
        self.v_music = tk.StringVar(value=c["music_bar"])
        self.v_next = tk.BooleanVar(value=c["show_next_alarm"])
        self.v_world = tk.BooleanVar(value=c["show_world"])
        self.v_apps = tk.BooleanVar(value=c["show_apps"])
        self.v_apps_bg = tk.BooleanVar(value=c["apps_background"])
        self.app_menu = ClockMenu(self.root, self._after_menu)
        self.v_ring = tk.IntVar(value=c["ring_seconds"])
        self.v_after = tk.StringVar(value=c["after_ring"])
        self.v_escalate = tk.BooleanVar(value=c["escalate"])
        self.v_sound = tk.StringVar(value=c["sound"])
        self.v_startup = tk.BooleanVar(value=False)

        m = ClockMenu(self.root, self._after_menu)
        ch = self._on_menu_change

        m.add_command(label="Timer...",
                      command=lambda: self.open_tools("timer"))
        m.add_command(label="Stopwatch...",
                      command=lambda: self.open_tools("stopwatch"))
        m.add_command(label="Pomodoro...",
                      command=lambda: self.open_tools("pomodoro"))
        m.add_command(label="Exam countdown...",
                      command=lambda: self.open_tools("countdown"))
        m.add_command(label="Alarms...",
                      command=lambda: self.open_tools("alarms"))
        m.add_command(label="World clocks...",
                      command=lambda: self.open_tools("world"))

        al = ClockMenu(m, self._after_menu)
        for secs, text in ((30, "30 seconds"), (60, "1 minute"),
                           (120, "2 minutes"), (300, "5 minutes")):
            al.add_radiobutton(label=f"Ring for {text}, then auto-stop",
                               variable=self.v_ring, value=secs, command=ch)
        al.add_separator()
        al.add_radiobutton(
            label=f"No response: snooze {SNOOZE_MINUTES} min "
                  f"(up to {MAX_AUTO_SNOOZES} times)",
            variable=self.v_after, value="snooze", command=ch)
        al.add_radiobutton(label="No response: stop and show 'Missed alarm'",
                           variable=self.v_after, value="stop", command=ch)
        al.add_separator()
        al.add_checkbutton(label="Start gentle, get more urgent",
                           variable=self.v_escalate, command=ch)
        al.add_separator()
        al.add_radiobutton(label="Sound: Beep", variable=self.v_sound,
                           value="beep", command=ch)
        al.add_radiobutton(label="Sound: Windows alarm tone" if IS_WIN
                           else "Sound: System alarm tone",
                           variable=self.v_sound, value="windows",
                           command=ch)
        al.add_radiobutton(label="Sound: My own file (.wav / .mp3)",
                           variable=self.v_sound, value="file",
                           command=self._sound_file_chosen)
        al.add_command(label="Choose sound file...",
                       command=self._choose_sound_file)
        al.add_command(label="Test sound", command=self._test_sound)
        m.add_cascade(label="Alarm settings", menu=al)

        music = ClockMenu(m, self._after_menu)
        music.add_command(label="Play / Pause",
                          command=lambda: self.media_button("play"))
        music.add_command(label="Next track",
                          command=lambda: self.media_button("next"))
        music.add_command(label="Previous track",
                          command=lambda: self.media_button("prev"))
        music.add_separator()
        music.add_radiobutton(label="Show music bar when music is playing",
                              variable=self.v_music, value="auto",
                              command=ch)
        music.add_radiobutton(label="Always show music bar",
                              variable=self.v_music, value="always",
                              command=ch)
        music.add_radiobutton(label="Hide music bar",
                              variable=self.v_music, value="off",
                              command=ch)
        m.add_cascade(label="Music", menu=music)
        m.add_checkbutton(label="Show running timer / stopwatch / Pomodoro on clock",
                          variable=self.v_status, command=ch)
        m.add_checkbutton(label="Show exam countdown on clock",
                          variable=self.v_count, command=ch)
        m.add_checkbutton(label="Show next alarm on clock",
                          variable=self.v_next, command=ch)
        m.add_checkbutton(label="Show world clocks on clock",
                          variable=self.v_world, command=ch)
        if IS_WIN:
            apps = ClockMenu(m, self._after_menu)
            apps.add_checkbutton(label="Show running apps on clock",
                                 variable=self.v_apps, command=ch)
            apps.add_checkbutton(label="Include apps without a window "
                                       "(Discord, Telegram...)",
                                 variable=self.v_apps_bg, command=ch)
            apps.add_separator()
            apps.add_command(label="Show hidden apps again",
                             command=self._unhide_apps)
            m.add_cascade(label="Running apps", menu=apps)
        m.add_separator()

        view = ClockMenu(m, self._after_menu)
        view.add_radiobutton(label="Floating widget (no border)",
                             variable=self.v_mode, value="widget",
                             command=ch)
        view.add_radiobutton(label="Normal window",
                             variable=self.v_mode, value="window",
                             command=ch)
        view.add_separator()
        view.add_radiobutton(label="Always on top",
                             variable=self.v_layer, value="top", command=ch)
        view.add_radiobutton(label="Normal (other windows can cover it)",
                             variable=self.v_layer, value="normal",
                             command=ch)
        view.add_radiobutton(label="Stay on desktop (behind other windows)",
                             variable=self.v_layer, value="desktop",
                             command=ch)
        view.add_separator()
        view.add_checkbutton(label="Small clock over full-screen videos"
                             if IS_WIN else
                             "Small clock over full-screen videos "
                             "(Windows only)",
                             variable=self.v_fs, command=ch,
                             state="normal" if IS_WIN else "disabled")
        view.add_command(label="Reset the full-screen clock's size and place",
                         command=self._reset_fullscreen_clock,
                         state="normal" if IS_WIN else "disabled")
        view.add_separator()
        view.add_checkbutton(label="Snap to screen edges",
                             variable=self.v_snap, command=ch)
        m.add_cascade(label="Window", menu=view)

        fmt = ClockMenu(m, self._after_menu)
        fmt.add_checkbutton(label="24-hour format", variable=self.v_24,
                            command=ch)
        fmt.add_checkbutton(label="Show seconds", variable=self.v_sec,
                            command=ch)
        fmt.add_checkbutton(label="Show date", variable=self.v_date,
                            command=ch)
        m.add_cascade(label="Time format", menu=fmt)

        bg = ClockMenu(m, self._after_menu)
        bg.add_radiobutton(label="Solid", variable=self.v_bg,
                           value="solid", command=ch)
        bg.add_radiobutton(label="Semi-transparent", variable=self.v_bg,
                           value="semi", command=ch)
        bg.add_radiobutton(label="Transparent (text only)" if IS_WIN
                           else "Transparent (text only - Windows only)",
                           variable=self.v_bg, value="transparent",
                           command=ch,
                           state="normal" if IS_WIN else "disabled")
        bg.add_separator()
        for pct in (95, 85, 70, 50):
            bg.add_radiobutton(label=f"Opacity {pct}% (semi-transparent)",
                               variable=self.v_opacity, value=pct / 100,
                               command=ch)
        m.add_cascade(label="Background", menu=bg)

        colours = ClockMenu(m, self._after_menu)
        colours.add_command(label="Text colour...",
                            command=lambda: self._pick_colour("text_color"))
        colours.add_command(label="Background colour...",
                            command=lambda: self._pick_colour("bg_color"))
        colours.add_command(label="Reset colours",
                            command=self._reset_colours)
        m.add_cascade(label="Colours", menu=colours)

        size = ClockMenu(m, self._after_menu)
        for name in SIZE_ORDER:
            size.add_radiobutton(label=name.capitalize(),
                                 variable=self.v_size, value=name,
                                 command=ch)
        m.add_cascade(label="Size  (or drag a corner of the clock)", menu=size)
        m.add_separator()

        m.add_checkbutton(label="Lock position and size", variable=self.v_locked,
                          command=ch)
        m.add_command(label="Move to top-right corner",
                      command=self._move_to_corner)
        m.add_checkbutton(label="Start with Windows" if IS_WIN
                          else "Start when I log in",
                          variable=self.v_startup,
                          command=self._toggle_startup)
        m.add_separator()
        m.add_command(label="Exit", command=self.quit)
        self.menu = m

    def _show_menu(self, event):
        self._popup(self.menu, event)

    def _popup(self, menu, event):
        """Open a menu once the click has been handled. Opened from inside
        the click event, Tk 9 leaves it on screen after a choice."""
        x, y = event.x_root, event.y_root
        self.root.after(1, lambda: self._open_menu(menu, x, y))

    def _open_menu(self, menu, x, y):
        if self._menu_open:
            return
        self._menu_open = True
        try:
            menu.tk_popup(x, y)    # on Windows: returns when it closes
        finally:
            menu.grab_release()
            self._menu_open = False
            self.root.after(1, self._menu_closed)

    def _after_menu(self, command):
        """Run a menu command, but not while the menu is still open."""
        self._menu_commands.append(command)
        if not self._menu_open:
            self.root.after(1, self._menu_closed)

    def _menu_closed(self):
        if self._menu_open:        # opened again already: wait for that
            return
        self.update_apps(force=True)
        commands, self._menu_commands = self._menu_commands, []
        for command in commands:
            command()

    def _on_menu_change(self):
        c = self.cfg
        c["mode"] = self.v_mode.get()
        c["layer"] = self.v_layer.get()
        c["hour_24"] = self.v_24.get()
        c["show_seconds"] = self.v_sec.get()
        c["show_date"] = self.v_date.get()
        c["background"] = self.v_bg.get()
        c["opacity"] = round(self.v_opacity.get(), 2)
        if self.v_size.get():              # "" = own size, keep it
            c["size"] = self.v_size.get()
            c["font_size"] = None
        c["snap"] = self.v_snap.get()
        c["fs_mini"] = self.v_fs.get()
        c["show_countdown"] = self.v_count.get()
        c["locked"] = self.v_locked.get()
        c["show_status"] = self.v_status.get()
        c["music_bar"] = self.v_music.get()
        c["show_next_alarm"] = self.v_next.get()
        c["show_world"] = self.v_world.get()
        c["show_apps"] = self.v_apps.get()
        c["apps_background"] = self.v_apps_bg.get()
        self.apps.refresh()
        c["ring_seconds"] = self.v_ring.get()
        c["after_ring"] = self.v_after.get()
        c["escalate"] = self.v_escalate.get()
        c["sound"] = self.v_sound.get()
        save_settings(c)           # first, so the choice is never lost
        self.apply_settings()
        if self.tools:
            self.tools.refresh_alarms()   # 12/24h display may change
            self.tools.refresh_world()

    def _pick_colour(self, key):
        title = "Text colour" if key == "text_color" else "Background colour"
        result = colorchooser.askcolor(color=self.cfg[key], title=title,
                                       parent=self.root)
        if result and result[1]:
            self.cfg[key] = result[1]
            self.apply_settings()
            save_settings(self.cfg)

    def _reset_colours(self):
        self.cfg["text_color"] = DEFAULTS["text_color"]
        self.cfg["bg_color"] = DEFAULTS["bg_color"]
        self.apply_settings()
        save_settings(self.cfg)

    def _choose_sound_file(self):
        path = filedialog.askopenfilename(
            parent=self.root, title="Choose alarm sound",
            filetypes=[("Sound files", "*.wav *.mp3"), ("All files", "*.*")])
        if path:
            self.cfg["sound_file"] = os.path.normpath(path)
            self.v_sound.set("file")
        elif not self.cfg["sound_file"]:
            self.v_sound.set(self.cfg["sound"] if self.cfg["sound"] != "file"
                             else "beep")
        self._on_menu_change()
        self.sound.stop()

    def _sound_file_chosen(self):
        if not os.path.exists(self.cfg["sound_file"]):
            self._choose_sound_file()
        else:
            self._on_menu_change()
            self.sound.stop()

    def _test_sound(self):
        self.sound.play_once()
        self.root.after(4000, self.update_sound)

    def _toggle_startup(self):
        wanted = self.v_startup.get()
        if not set_startup(wanted):
            self.v_startup.set(not wanted)

    # ------------------------------------------------------------ size
    def font_size(self):
        c = self.cfg
        if self._mini:
            return c["fs_size"]
        return c["font_size"] or SIZES[c["size"]][0]

    def _set_font_size(self, size):
        """Change the size of whichever clock is showing now."""
        size = clamp_font(size)
        if size == self.font_size():
            return
        if self._mini:
            self.cfg["fs_size"] = size
        else:
            self.cfg["font_size"] = size
            self.v_size.set("")
        self._apply_sizes()
        self.root.update_idletasks()

    def _fits(self, part):
        """Is there room for this extra at the current size?"""
        if self._mini and part != "countdown":
            return False           # over a video: time and countdowns only
        return self.font_size() >= HIDE_BELOW[part]

    def _apply_sizes(self):
        """Scale every font and gap to the current size."""
        c, t_size = self.cfg, self.font_size()
        small = small_text_size(t_size)
        fg = c["text_color"]
        self.time_label.config(font=(FONT, t_size, "bold"), fg=fg)
        self.date_label.config(font=(FONT, small), fg=fg)
        self.status_label.config(font=(FONT, small, "bold"), fg=fg)
        self.count_label.config(font=(FONT, small, "bold"), fg=fg)
        self.alarm_label.config(font=(FONT, max(small - 1, 6)), fg=fg)
        self.song_label.config(font=(FONT, max(small - 2, 6)), fg=fg)
        self.grip.config(font=(SYMBOL_FONT, max(6, min(small - 2, 12))),
                         fg=fg)
        for b in (self.btn_prev, self.btn_play, self.btn_next):
            b.config(font=(SYMBOL_FONT, small + 2), fg=fg,
                     padx=max(2, small // 2))
        self.frame.config(padx=max(4, min(18, t_size // 2)),
                          pady=max(1, min(8, t_size // 4)))
        # Labels keep a 1px border by default; drop it on tiny clocks.
        for w in (self.time_label, self.date_label, self.status_label,
                  self.count_label, self.alarm_label):
            w.config(pady=0 if t_size < 18 else 1)
        if c["show_date"] and self._fits("date"):
            self.date_label.grid()
        else:
            self.date_label.grid_remove()
        self._style_world_rows()
        self._update_status()
        self.update_countdown()
        self.update_next_alarm()
        self.update_world_clocks()
        self._update_media_bar(force=True)
        self.update_apps(force=True)

    def _wheel_resize(self, event):
        if self.cfg["locked"] or not event.delta:
            return
        size = self.font_size()
        step = max(1, round(size * 0.08))
        self._set_font_size(size + (step if event.delta > 0 else -step))
        save_settings(self.cfg)

    def _corner_at(self, x_root, y_root):
        """Which corner the mouse is on, as (-1|1, -1|1), or None."""
        r = self.root
        x, y = x_root - r.winfo_rootx(), y_root - r.winfo_rooty()
        w, h = r.winfo_width(), r.winfo_height()
        reach = max(5, min(GRIP, h // 3))
        sx = -1 if 0 <= x < reach else 1 if w - reach <= x < w else 0
        sy = -1 if 0 <= y < reach else 1 if h - reach <= y < h else 0
        return (sx, sy) if sx and sy else None

    def _update_cursor(self, event):
        corner = None if self.cfg["locked"] else \
            self._corner_at(event.x_root, event.y_root)
        if not corner:
            cursor = ""
        elif IS_WIN:
            cursor = ("size_nw_se" if corner[0] == corner[1]
                      else "size_ne_sw")
        else:
            cursor = {(1, 1): "bottom_right_corner",
                      (-1, -1): "top_left_corner",
                      (1, -1): "top_right_corner",
                      (-1, 1): "bottom_left_corner"}[corner]
        if str(event.widget.cget("cursor")) != cursor:
            event.widget.config(cursor=cursor)

    def _drag_corner(self, event):
        z = self._resize
        want_w = z["w"] + (event.x_root - z["px"]) * z["sx"]
        want_h = z["h"] + (event.y_root - z["py"]) * z["sy"]
        # Follow the mouse along the diagonal, so the shape is kept.
        factor = ((want_w * z["w"] + want_h * z["h"])
                  / (z["w"] ** 2 + z["h"] ** 2))
        self._set_font_size(round(z["font"] * factor))
        # The opposite corner stays where it is.
        r = self.root
        x = z["x"] + (z["w"] - r.winfo_reqwidth() if z["sx"] < 0 else 0)
        y = z["y"] + (z["h"] - r.winfo_reqheight() if z["sy"] < 0 else 0)
        self._move_to(x, y)

    def open_tools(self, tab=None):
        if self.tools is None:
            self.tools = ToolsWindow(self)
        self.tools.show(tab)

    def media_button(self, key):
        press_media_key(key)
        # Flip the play/pause icon straight away; the watcher confirms it.
        if key == "play" and self.media.info:
            self.media.info["playing"] = not self.media.info["playing"]
            self._update_media_bar()

    # ---------------------------------------------------------- applying
    def apply_settings(self):
        c, r = self.cfg, self.root

        # Border / no border
        # (We remember the border state ourselves: asking Tk for it with
        #  r.overrideredirect() fails on some Python versions.)
        borderless = c["mode"] == "widget"
        if self._borderless != borderless:
            if self._borderless is not None:
                r.withdraw()
            r.overrideredirect(1 if borderless else 0)
            if self._borderless is not None:
                r.deiconify()
            self._borderless = borderless

        self._apply_background()
        self._apply_layer()
        self._update_text()
        self._apply_sizes()

    def _apply_background(self):
        c, r = self.cfg, self.root
        transparent = c["background"] == "transparent" and IS_WIN
        if transparent and not self._hover:
            # Fully see-through background (only the digits show).
            bg = TRANSPARENT_KEY
            r.attributes("-transparentcolor", TRANSPARENT_KEY)
            alpha = 1.0
        else:
            # Solid / semi-transparent - or transparent mode while the
            # mouse is over the clock, so the whole box can be grabbed.
            bg = c["bg_color"]
            if IS_WIN:
                r.attributes("-transparentcolor", "")
            if transparent:
                alpha = 0.6
            elif c["background"] in ("semi", "transparent"):
                # ("transparent" on Linux, which can't do text-only)
                alpha = c["opacity"]
            else:
                alpha = 1.0
        r.attributes("-alpha", alpha)
        for w in self._bg_widgets:
            w.config(bg=bg)
        self._style_world_rows()
        self.update_apps(force=True)

    def _hover_step(self):
        """In transparent mode, show a faint box while the mouse is over
        the clock, because see-through pixels can't be clicked."""
        if self.cfg["background"] == "transparent" and IS_WIN:
            r = self.root
            px, py = r.winfo_pointerxy()
            x, y = r.winfo_rootx(), r.winfo_rooty()
            inside = (x <= px < x + r.winfo_width()
                      and y <= py < y + r.winfo_height())
            if inside or self._dragging:
                self._hover_until = time.time() + 0.4
            hover = time.time() < self._hover_until
            if hover != self._hover:
                self._hover = hover
                self._apply_background()
        elif self._hover:
            self._hover = False

    def _grip_step(self):
        """Show the corner handle only while the mouse is over the clock."""
        r = self.root
        px, py = r.winfo_pointerxy()
        x, y = r.winfo_rootx(), r.winfo_rooty()
        inside = (x <= px < x + r.winfo_width()
                  and y <= py < y + r.winfo_height())
        show = bool(self._resize or (inside and not self.cfg["locked"]))
        if show != bool(self.grip.place_info()):
            if show:
                self.grip.place(relx=1.0, rely=1.0, anchor="se")
                self.grip.lift()
            else:
                self.grip.place_forget()

    def _move_to(self, x, y):
        self.root.geometry(f"+{x}+{y}")
        # Apply it now: Tk only queues the move, and _send_to_back()
        # (SetWindowPos) would cancel it, leaving the clock at 0,0.
        self.root.update_idletasks()

    def _place_initially(self):
        self.root.update_idletasks()
        x, y = self.cfg["x"], self.cfg["y"]
        if x is None or y is None:
            self._move_to_corner()
        else:
            self._move_to(x, y)

    def _move_to_corner(self):
        if self._mini:
            self.cfg["fs_x"] = self.cfg["fs_y"] = None
            self._place_mini()
            save_settings(self.cfg)
            return
        self.root.update_idletasks()
        x = self.root.winfo_screenwidth() - self.root.winfo_reqwidth() - 40
        self._move_to(max(x, 0), 40)
        self._save_position()

    # ----------------------------------------------------------- layer
    def _hwnd(self):
        """Handle of the real top-level Windows window."""
        try:
            return int(self.root.wm_frame(), 16)
        except (ValueError, tk.TclError):
            return self.root.winfo_id()

    def _apply_layer(self):
        self.root.attributes("-topmost",
                             self._mini or self.cfg["layer"] == "top")
        self._send_to_back()

    def _send_to_back(self):
        """Desktop mode: put the clock just above the desktop - not below
        it, which would hide it and make it unclickable."""
        if self.cfg["layer"] != "desktop" or self._dragging or self._mini:
            return
        if not IS_WIN:
            try:              # Linux: keep it below other windows
                self.root.lower()
            except tk.TclError:
                pass
            return
        try:
            desktop = user32.FindWindowW("Progman", None)
            if not desktop:
                return
            hwnd = self._hwnd()
            above = user32.GetWindow(desktop, GW_HWNDPREV)
            if not above or above == hwnd:
                return
            user32.SetWindowPos(hwnd, above, 0, 0, 0, 0,
                                SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
        except Exception:
            log_error("send_to_back failed")

    # ------------------------------- small clock over full-screen windows
    def _find_fullscreen(self):
        """The full-screen window the small clock belongs on, or None."""
        front = user32.GetForegroundWindow()
        if not front:
            return self._fs_hwnd if is_fullscreen(self._fs_hwnd) else None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(front, ctypes.byref(pid))
        own = pid.value == os.getpid()
        if not own and is_fullscreen(front):
            return front
        # Still show it after clicking the clock itself, or while working
        # on another monitor with the video playing on this one.
        if self._fs_hwnd and is_fullscreen(self._fs_hwnd) and (
                own or user32.MonitorFromWindow(front, 2)
                != user32.MonitorFromWindow(self._fs_hwnd, 2)):
            return self._fs_hwnd
        return None

    def _fullscreen_step(self):
        if not IS_WIN or self._dragging:
            return
        if time.monotonic() - self._fs_checked >= 0.4:
            self._fs_checked = time.monotonic()
            found = self._find_fullscreen() if self.cfg["fs_mini"] else None
            # Two checks in a row, so passing effects don't trigger it.
            self._fs_seen = self._fs_seen + 1 if found else 0
            if found and (self._mini or self._fs_seen >= 2):
                self._fs_hwnd = found
                if not self._mini:
                    self._set_mini(True)
                else:          # stay above a video that raises itself
                    user32.SetWindowPos(
                        self._hwnd(), HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
            elif not found and self._mini:
                self._fs_hwnd = None
                self._set_mini(False)
        if self._mini:
            self._place_mini()

    def _set_mini(self, on):
        if on:
            self._save_position()       # so it returns to the same place
        self._mini = on
        self._apply_sizes()
        self.root.update_idletasks()
        if on:
            self._place_mini()
        else:
            self._move_to(self.cfg["x"], self.cfg["y"])
        self._apply_layer()

    def _place_mini(self):
        """Keep the small clock inside the full-screen monitor, also when
        a timer line makes it wider."""
        rects = monitor_rects(self._fs_hwnd)
        if not rects:
            return
        left, top, right, bottom = rects[0]
        w, h = self._outer_size()
        x, y = self.cfg["fs_x"], self.cfg["fs_y"]
        if x is None or not (left <= x < right and top <= y < bottom):
            x, y = right - w - 16, top + 16
        x = max(left, min(x, right - w))
        y = max(top, min(y, bottom - h))
        if (x, y) != self._position():
            self._move_to(x, y)

    def _reset_fullscreen_clock(self):
        for key in ("fs_size", "fs_x", "fs_y"):
            self.cfg[key] = DEFAULTS[key]
        save_settings(self.cfg)
        if self._mini:
            self._apply_sizes()
            self.root.update_idletasks()
            self._place_mini()

    # ------------------------------------------------------------ drag
    def _outer_size(self):
        """Size on screen, including the border in normal-window mode."""
        r = self.root
        side = max(0, r.winfo_rootx() - r.winfo_x())
        title = max(0, r.winfo_rooty() - r.winfo_y())
        return (r.winfo_reqwidth() + 2 * side,
                r.winfo_reqheight() + title + side)

    def _snapped(self, x, y):
        """Line up with the screen edges when close to them."""
        if not self.cfg["snap"]:
            return x, y
        r = self.root
        areas = [(0, 0, r.winfo_screenwidth(), r.winfo_screenheight())]
        if IS_WIN:
            areas = monitor_rects(self._hwnd()) or areas
        if self._mini:
            areas = areas[:1]           # no taskbar over a video
        w, h = self._outer_size()
        for left, top, right, bottom in reversed(areas):
            if x + w > left and x < right:
                for edge in (top, bottom - h):
                    if abs(y - edge) <= SNAP:
                        y = edge
                        break
            if y + h > top and y < bottom:
                for edge in (left, right - w):
                    if abs(x - edge) <= SNAP:
                        x = edge
                        break
        return x, y

    def _position(self):
        m = re.match(r"\d+x\d+([+-]-?\d+)([+-]-?\d+)", self.root.geometry())
        if not m:
            return self.root.winfo_x(), self.root.winfo_y()
        return (int(m.group(1).replace("+-", "-")),
                int(m.group(2).replace("+-", "-")))

    def _start_drag(self, event):
        x, y = self._position()
        self._drag_dx = event.x_root - x
        self._drag_dy = event.y_root - y
        self._dragging = True
        self._drag_from = (x, y, self.font_size())
        corner = None if self.cfg["locked"] else \
            self._corner_at(event.x_root, event.y_root)
        if corner:
            r = self.root
            self._resize = {"sx": corner[0], "sy": corner[1],
                            "px": event.x_root, "py": event.y_root,
                            "x": x, "y": y, "w": r.winfo_width(),
                            "h": r.winfo_height(), "font": self.font_size()}

    def _drag(self, event):
        if self.cfg["locked"] or not self._dragging:
            return
        if self._resize:
            self._drag_corner(event)
            return
        x = event.x_root - self._drag_dx
        y = event.y_root - self._drag_dy
        x, y = self._snapped(x, y)
        self.root.geometry(f"+{x}+{y}")

    def _end_drag(self, event):
        self._dragging = False
        self._resize = None
        self.update_apps(force=True)
        self.root.update_idletasks()
        if self._drag_from != (*self._position(), self.font_size()):
            self._save_position()      # not after a plain click
        self._send_to_back()

    def _save_position(self):
        keys = ("fs_x", "fs_y") if self._mini else ("x", "y")
        self.cfg[keys[0]], self.cfg[keys[1]] = self._position()
        save_settings(self.cfg)

    # ------------------------------------------------- timer & stopwatch
    def timer_left(self):
        t = self.timer
        if t["running"]:
            return max(0.0, t["end"] - time.monotonic())
        return t["remaining"]

    def timer_start(self, total=None):
        t = self.timer
        if total is not None:
            t["total"] = t["remaining"] = float(total)
        if t["remaining"] <= 0:
            return
        t["end"] = time.monotonic() + t["remaining"]
        t["running"] = True

    def timer_pause(self):
        t = self.timer
        if t["running"]:
            t["remaining"] = self.timer_left()
            t["running"] = False

    def timer_reset(self):
        self.timer.update(running=False, remaining=0.0)

    def _check_timer(self):
        t = self.timer
        if t["running"] and time.monotonic() >= t["end"]:
            t["running"] = False
            t["remaining"] = 0.0
            Ring(self, "timer", "Timer",
                 f"Timer finished ({fmt_duration(t['total'])})")

    def sw_elapsed(self):
        s = self.sw
        extra = time.monotonic() - s["start"] if s["running"] else 0.0
        return s["elapsed"] + extra

    def sw_toggle(self):
        s = self.sw
        if s["running"]:
            s["elapsed"] = self.sw_elapsed()
            s["running"] = False
        else:
            s["start"] = time.monotonic()
            s["running"] = True

    def sw_lap(self):
        if self.sw["running"]:
            self.sw["laps"].append(self.sw_elapsed())

    def sw_reset(self):
        self.sw.update(running=False, elapsed=0.0, laps=[])

    # ---------------------------------------------------------- pomodoro
    def pomo_left(self):
        p = self.pomo
        if p["running"]:
            return max(0.0, p["end"] - time.monotonic())
        return p["remaining"]

    def _pomo_minutes(self, phase):
        return self.cfg["pomo_" + phase]

    def _pomo_begin(self, phase):
        p = self.pomo
        p["phase"] = phase
        p["total"] = p["remaining"] = self._pomo_minutes(phase) * 60.0
        p["end"] = time.monotonic() + p["remaining"]
        p["running"] = True

    def pomo_toggle(self):
        p = self.pomo
        if p["phase"] is None:
            self._pomo_begin("focus")
        elif p["running"]:
            p["remaining"] = self.pomo_left()
            p["running"] = False
        else:
            p["end"] = time.monotonic() + p["remaining"]
            p["running"] = True

    def _pomo_record(self, finished):
        """Add the focus time that just ended to today's total."""
        p = self.pomo
        if p["phase"] != "focus":
            return
        seconds = int(p["total"] - self.pomo_left())
        log = self.cfg["pomo_log"]
        day = log.setdefault(dt.date.today().isoformat(),
                             {"sessions": 0, "seconds": 0})
        day["seconds"] += seconds
        day["sessions"] += 1 if finished else 0
        for old in sorted(log)[:-90]:         # keep the last 90 days
            del log[old]
        save_settings(self.cfg)

    def _pomo_next(self, finished):
        p = self.pomo
        self._pomo_record(finished)
        if p["phase"] == "focus":
            if finished:
                p["done"] += 1
            long_break = finished and p["done"] % 4 == 0
            self._pomo_begin("long" if long_break else "break")
        else:
            self._pomo_begin("focus")

    def pomo_skip(self):
        if self.pomo["phase"]:
            self._pomo_next(finished=False)

    def pomo_stop(self):
        if self.pomo["phase"]:
            self._pomo_record(finished=False)
        self.pomo.update(phase=None, running=False, remaining=0.0, done=0)

    def _check_pomo(self):
        """Move on to the break / next session with a beep. No popup, so
        it never takes the keyboard away from what you're doing."""
        p = self.pomo
        if p["running"] and time.monotonic() >= p["end"]:
            self._pomo_next(finished=True)
            play_alert()

    def pomo_today(self):
        """(finished sessions, focused seconds) today, including now."""
        day = self.cfg["pomo_log"].get(dt.date.today().isoformat(), {})
        seconds = day.get("seconds", 0)
        if self.pomo["phase"] == "focus":
            seconds += int(self.pomo["total"] - self.pomo_left())
        return day.get("sessions", 0), seconds

    # ---------------------------------------------------- exam countdown
    def next_countdown(self):
        """(date, name) of the nearest exam that hasn't passed, or None."""
        today = dt.date.today()
        coming = [(parse_date(c["date"]), c["name"])
                  for c in self.cfg["countdowns"]]
        return min((c for c in coming if c[0] >= today), default=None)

    def update_countdown(self):
        item = self.next_countdown() if (self.cfg["show_countdown"]
                                         and self._fits("countdown")) else None
        if not item:
            self.count_label.grid_remove()
            return
        name = item[1] if len(item[1]) <= 28 else item[1][:27] + "…"
        text = f"{name}: {days_left_text(item[0])}"
        if self.count_label.cget("text") != text:
            self.count_label.config(text=text)
        self.count_label.grid()

    # ------------------------------------------------------------ alarms
    def _check_alarms(self):
        now = time.localtime()
        hhmm = f"{now.tm_hour:02d}:{now.tm_min:02d}"
        minute_key = time.strftime("%Y%m%d%H%M", now)
        changed = False
        for a in self.cfg["alarms"]:
            if not a.get("enabled", True) or a["time"] != hhmm:
                continue
            days = a.get("days", [])
            if days and now.tm_wday not in days:
                continue
            key = f"{a['id']}-{minute_key}"
            if key in self._fired:
                continue
            self._fired.add(key)
            if not days:            # one-time alarm switches itself off
                a["enabled"] = False
                changed = True
            label = a.get("label") or "Alarm"
            Ring(self, "alarm", "Alarm", f"{label}  -  "
                 f"{fmt_alarm_time(a['time'], self.cfg['hour_24'])}")
        if changed:
            save_settings(self.cfg)
            if self.tools:
                self.tools.refresh_alarms()

    def next_alarm(self):
        """(when, text) of the next alarm to ring, or None."""
        now = dt.datetime.now()
        best = None
        for a in self.cfg["alarms"]:
            if not a.get("enabled", True):
                continue
            h, m = map(int, a["time"].split(":"))
            days = a.get("days", [])
            for offset in range(8):
                day = now.date() + dt.timedelta(days=offset)
                when = dt.datetime.combine(day, dt.time(h, m))
                if when <= now or (days and day.weekday() not in days):
                    continue
                if best is None or when < best[0]:
                    best = (when, a.get("label", ""), False)
                break
        for ring in self._rings:          # snoozed alarms count too
            if ring.next_ring and (best is None or ring.next_ring < best[0]):
                best = (ring.next_ring, ring.message.split("  -  ")[0], True)
        return best

    def update_next_alarm(self):
        info = self.next_alarm() if (self.cfg["show_next_alarm"]
                                     and self._fits("alarm")) else None
        if not info:
            self.alarm_label.grid_remove()
            return
        when, label, snoozed = info
        today = dt.date.today()
        if when.date() == today:
            day = ""
        elif when.date() == today + dt.timedelta(days=1):
            day = " tomorrow"
        else:
            day = " " + DAY_NAMES[when.weekday()]
        text = ("Snoozed until " if snoozed else "Next alarm ") + \
            fmt_wall(when, self.cfg["hour_24"]) + day
        if label and label != "Alarm":
            text += f"  -  {label}"
        if len(text) > 48:
            text = text[:47] + "…"
        if self.alarm_label.cget("text") != text:
            self.alarm_label.config(text=text)
        self.alarm_label.grid()

    # ------------------------------------------------------------ sound
    def update_sound(self):
        """Start the sound loop if anything is ringing; stop it if not."""
        if any(r.ringing for r in self._rings):
            if not self._sound_on:
                self._sound_on = True
                self._sound_loop()
        else:
            self.sound.stop()

    def _sound_loop(self):
        ringing = [r for r in self._rings if r.ringing]
        if not ringing:
            self._sound_on = False
            self.sound.stop()
            return
        self.sound.play_once()
        if self.sound.uses_file():
            delay = 500                    # just keeps the file looping
        elif self.cfg["escalate"]:
            elapsed = time.monotonic() - min(r.started for r in ringing)
            delay = 3000 if elapsed < 15 else 2000 if elapsed < 30 else 1000
        else:
            delay = 1500
        self.root.after(delay, self._sound_loop)

    # ------------------------------------------------------- face updates
    def _update_text(self):
        c = self.cfg
        now = time.localtime()
        fmt = "%H:%M" if c["hour_24"] else "%I:%M"
        if c["show_seconds"]:
            fmt += ":%S"
        text = time.strftime(fmt, now)
        if not c["hour_24"]:
            text = text.lstrip("0") + time.strftime(" %p", now)
        self.time_label.config(text=text)
        self.date_label.config(text=time.strftime("%A, %d %B %Y", now))

    def _update_status(self):
        parts = []
        phase = self.pomo["phase"]
        if phase:
            parts.append(("Focus " if phase == "focus" else "Break ")
                         + fmt_countdown(self.pomo_left())
                         + ("" if self.pomo["running"] else " (paused)"))
        t = self.timer
        if t["running"] or t["remaining"] > 0:
            parts.append("Timer " + fmt_countdown(self.timer_left())
                         + ("" if t["running"] else " (paused)"))
        sw = self.sw_elapsed()
        if self.sw["running"] or sw > 0:
            parts.append("Stopwatch " + fmt_duration(sw)
                         + ("" if self.sw["running"] else " (paused)"))
        # Small clock: one per line, so it stays narrow.
        text = ("\n" if self.font_size() < 22 else "    ").join(parts)
        if self.cfg["show_status"] and parts:
            if self.status_label.cget("text") != text:
                self.status_label.config(text=text)
            self.status_label.grid()
        else:
            self.status_label.grid_remove()

    def _update_media_bar(self, force=False):
        mode = self.cfg["music_bar"]
        info = self.media.info
        has_song = bool(info and (info["title"] or info["artist"]))
        show = self._fits("music") and (
            mode == "always" or (mode == "auto" and has_song))
        if not show:
            self.media_frame.grid_remove()
            return
        if has_song:
            song = info["title"]
            if info["artist"]:
                song = f"{song} - {info['artist']}" if song else info["artist"]
            if len(song) > 40:
                song = song[:39] + "…"
            play_icon = "⏸" if info["playing"] else "▶"
        else:
            song = "Music controls"
            play_icon = "⏯"
        if force or self.song_label.cget("text") != song:
            self.song_label.config(text=song)
        if force or self.btn_play.cget("text") != play_icon:
            self.btn_play.config(text=play_icon)
        self.media_frame.grid()

    # ------------------------------------------------------------- loops
    def _tick(self):
        try:
            self._update_text()
            self._check_alarms()
            self.update_next_alarm()
            self.update_countdown()
            self.update_world_clocks()
            self._send_to_back()
        except Exception:
            log_error("tick")
        # Wake up just after the next full second so seconds never skip.
        delay = 1000 - int((time.time() % 1) * 1000) + 10
        self.root.after(delay, self._tick)

    def _fast_loop(self):
        try:
            self._check_timer()
            self._check_pomo()
            self._update_status()
            self._update_media_bar()
            self.update_apps()
            self._hover_step()
            self._grip_step()
            self._fullscreen_step()
            if self.tools:
                self.tools.update_displays()
        except Exception:
            log_error("fast loop")
        self.root.after(100, self._fast_loop)

    # ------------------------------------------------------------- exit
    def quit(self):
        self.pomo_stop()          # counts the unfinished session's minutes
        if not self._mini:        # the small clock's place is saved on drag
            self._save_position()
        self.sound.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ------------------------------------------------- alarm / timer popup
class Ring:
    """One ringing alarm or finished timer.

    Rings for the chosen time, then auto-stops. For alarms, if nobody
    responds it can auto-snooze (up to MAX_AUTO_SNOOZES times) before
    showing 'Missed alarm'."""

    def __init__(self, app, kind, title, message):
        self.app = app
        self.kind = kind              # "alarm" | "timer"
        self.title = title
        self.message = message
        self.auto_snoozes = 0
        self.ringing = False
        self.started = 0.0
        self.next_ring = None         # datetime while snoozed
        self.rang_at = None
        self._after = None

        w = self.win = tk.Toplevel(app.root)
        w.title(title)
        w.attributes("-topmost", True)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.close)
        body = ttk.Frame(w, padding=24)
        body.pack(fill="both", expand=True)
        self.head = ttk.Label(body, font=(FONT, 20, "bold"))
        self.head.pack()
        ttk.Label(body, text=message, font=(FONT, 13), wraplength=380,
                  justify="center").pack(pady=(8, 4))
        self.info = ttk.Label(body, font=(FONT, 10), wraplength=380,
                              justify="center")
        self.info.pack(pady=(0, 14))
        self.buttons = ttk.Frame(body)
        self.buttons.pack()

        app._rings.append(self)
        self.start()

    # -------------------------------------------------------- helpers
    def _set_buttons(self, specs):
        for child in self.buttons.winfo_children():
            child.destroy()
        for text, cmd in specs:
            ttk.Button(self.buttons, text=text, width=12,
                       command=cmd).pack(side="left", padx=6)

    def _cancel_timer(self):
        if self._after:
            try:
                self.app.root.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def _show(self):
        w = self.win
        w.deiconify()
        w.update_idletasks()
        x = (w.winfo_screenwidth() - w.winfo_reqwidth()) // 2
        y = (w.winfo_screenheight() - w.winfo_reqheight()) // 3
        w.geometry(f"+{x}+{y}")
        w.lift()
        w.focus_force()

    # --------------------------------------------------------- states
    def start(self):
        """Ring now."""
        self._cancel_timer()
        self.ringing = True
        self.started = time.monotonic()
        self.next_ring = None
        self.rang_at = dt.datetime.now()
        self.head.config(text="⏰  " + self.title)
        secs = self.app.cfg["ring_seconds"]
        if secs >= 60:
            mins = secs // 60
            length = f"{mins} minute{'s' if mins > 1 else ''}"
        else:
            length = f"{secs} seconds"
        self.info.config(text=f"Stops by itself after {length}")
        specs = [("Stop", self.close)]
        if self.kind == "alarm":
            specs.append((f"Snooze {SNOOZE_MINUTES} min",
                          lambda: self.snooze(auto=False)))
        self._set_buttons(specs)
        self._show()
        self._after = self.app.root.after(secs * 1000, self._timed_out)
        self.app.update_sound()

    def _timed_out(self):
        """Nobody responded within the ring time."""
        self._after = None
        if (self.kind == "alarm"
                and self.app.cfg["after_ring"] == "snooze"
                and self.auto_snoozes < MAX_AUTO_SNOOZES):
            self.auto_snoozes += 1
            self.snooze(auto=True)
            return
        self.ringing = False
        self.app.update_sound()
        rang = fmt_wall(self.rang_at, self.app.cfg["hour_24"])
        if self.kind == "alarm":
            self.head.config(text="Missed alarm")
            extra = (f" (also snoozed {self.auto_snoozes} times)"
                     if self.auto_snoozes else "")
            self.info.config(text=f"Last rang at {rang} - "
                                  f"no response{extra}")
        else:
            self.head.config(text="Timer finished")
            self.info.config(text=f"Rang at {rang} - stopped automatically")
        self._set_buttons([("OK", self.close)])

    def snooze(self, auto):
        self._cancel_timer()
        self.ringing = False
        self.next_ring = (dt.datetime.now()
                          + dt.timedelta(minutes=SNOOZE_MINUTES))
        self._after = self.app.root.after(int(SNOOZE_MINUTES * 60 * 1000),
                                          self.start)
        self.app.update_sound()
        self.app.update_next_alarm()
        when = fmt_wall(self.next_ring, self.app.cfg["hour_24"])
        if auto:
            # Keep the popup visible so you see it when you're back.
            self.head.config(text="Alarm snoozed")
            self.info.config(text=f"No response - ringing again at {when} "
                                  f"(auto-snooze {self.auto_snoozes} of "
                                  f"{MAX_AUTO_SNOOZES})")
            self._set_buttons([("Turn off alarm", self.close)])
        else:
            self.win.withdraw()

    def close(self):
        self._cancel_timer()
        self.ringing = False
        self.next_ring = None
        if self in self.app._rings:
            self.app._rings.remove(self)
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.app.update_sound()
        self.app.update_next_alarm()


# ------------------------------------------------------- Clock Tools window
class ToolsWindow:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("Clock Tools")
        self.win.minsize(380, 420)
        self.win.protocol("WM_DELETE_WINDOW", self.win.withdraw)

        self.nb = ttk.Notebook(self.win)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.tabs = {}
        self._world_refreshed = 0.0
        self._build_timer()
        self._build_stopwatch()
        self._build_pomodoro()
        self._build_countdown()
        self._build_alarms()
        self._build_world()
        self._shown_laps = -1

    def show(self, tab=None):
        if tab in self.tabs:
            self.nb.select(self.tabs[tab])
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def visible(self):
        return self.win.winfo_viewable()

    # ------------------------------------------------------------ timer
    def _build_timer(self):
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text="Timer")
        self.tabs["timer"] = f

        self.t_display = ttk.Label(f, text="0:00", font=(FONT, 40, "bold"),
                                   anchor="center")
        self.t_display.pack(fill="x", pady=(4, 12))

        inputs = ttk.Frame(f)
        inputs.pack()
        h, m, s = (self.app.cfg.get("timer_last") or [0, 5, 0])[:3]
        self.t_h = self._spin(inputs, 0, 99, h)
        ttk.Label(inputs, text="h").pack(side="left", padx=(2, 10))
        self.t_m = self._spin(inputs, 0, 59, m)
        ttk.Label(inputs, text="m").pack(side="left", padx=(2, 10))
        self.t_s = self._spin(inputs, 0, 59, s)
        ttk.Label(inputs, text="s").pack(side="left", padx=(2, 0))

        presets = ttk.Frame(f)
        presets.pack(pady=12)
        for label, secs in (("1 min", 60), ("5 min", 300), ("10 min", 600),
                            ("15 min", 900), ("30 min", 1800),
                            ("1 hour", 3600)):
            ttk.Button(presets, text=label, width=7,
                       command=lambda s=secs: self._preset(s)).pack(
                side="left", padx=2)

        controls = ttk.Frame(f)
        controls.pack(pady=6)
        self.t_start_btn = ttk.Button(controls, text="Start", width=10,
                                      command=self._timer_start_pause)
        self.t_start_btn.pack(side="left", padx=4)
        ttk.Button(controls, text="Reset", width=10,
                   command=self.app.timer_reset).pack(side="left", padx=4)

    def _spin(self, parent, lo, hi, value):
        sp = ttk.Spinbox(parent, from_=lo, to=hi, width=4, wrap=True,
                         format="%02.0f", justify="center",
                         font=(FONT, 14))
        sp.set(f"{int(value):02d}")
        sp.pack(side="left")
        return sp

    @staticmethod
    def _int(spin, hi):
        try:
            return max(0, min(hi, int(float(spin.get()))))
        except ValueError:
            return 0

    def _preset(self, secs):
        h, rem = divmod(secs, 3600)
        m, s = divmod(rem, 60)
        for sp, v in ((self.t_h, h), (self.t_m, m), (self.t_s, s)):
            sp.set(f"{v:02d}")
        self.app.timer_reset()
        self._timer_start_pause()

    def _timer_start_pause(self):
        app = self.app
        t = app.timer
        if t["running"]:
            app.timer_pause()
        elif t["remaining"] > 0:
            app.timer_start()            # resume
        else:
            h = self._int(self.t_h, 99)
            m = self._int(self.t_m, 59)
            s = self._int(self.t_s, 59)
            total = h * 3600 + m * 60 + s
            if total <= 0:
                return
            app.cfg["timer_last"] = [h, m, s]
            save_settings(app.cfg)
            app.timer_start(total)

    # -------------------------------------------------------- stopwatch
    def _build_stopwatch(self):
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text="Stopwatch")
        self.tabs["stopwatch"] = f

        self.sw_display = ttk.Label(f, text="0:00.00",
                                    font=(FONT, 40, "bold"),
                                    anchor="center")
        self.sw_display.pack(fill="x", pady=(4, 12))

        controls = ttk.Frame(f)
        controls.pack(pady=4)
        self.sw_start_btn = ttk.Button(controls, text="Start", width=10,
                                       command=self.app.sw_toggle)
        self.sw_start_btn.pack(side="left", padx=4)
        ttk.Button(controls, text="Lap", width=10,
                   command=self.app.sw_lap).pack(side="left", padx=4)
        ttk.Button(controls, text="Reset", width=10,
                   command=self.app.sw_reset).pack(side="left", padx=4)

        cols = ("lap", "split", "total")
        self.laps = ttk.Treeview(f, columns=cols, show="headings", height=8)
        for col, title, w in (("lap", "Lap", 60), ("split", "Lap time", 120),
                              ("total", "Total", 120)):
            self.laps.heading(col, text=title)
            self.laps.column(col, width=w, anchor="center")
        self.laps.pack(fill="both", expand=True, pady=(12, 0))

    def _refresh_laps(self):
        laps = self.app.sw["laps"]
        if len(laps) == self._shown_laps:
            return
        self._shown_laps = len(laps)
        self.laps.delete(*self.laps.get_children())
        prev = 0.0
        rows = []
        for i, total in enumerate(laps, 1):
            rows.append((i, fmt_duration(total - prev, True),
                         fmt_duration(total, True)))
            prev = total
        for row in reversed(rows):           # newest lap on top
            self.laps.insert("", "end", values=row)

    # --------------------------------------------------------- pomodoro
    def _build_pomodoro(self):
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text="Pomodoro")
        self.tabs["pomodoro"] = f

        self.p_phase = ttk.Label(f, font=(FONT, 14), anchor="center")
        self.p_phase.pack(fill="x")
        self.p_display = ttk.Label(f, font=(FONT, 40, "bold"),
                                   anchor="center")
        self.p_display.pack(fill="x", pady=(0, 12))

        controls = ttk.Frame(f)
        controls.pack(pady=6)
        self.p_start_btn = ttk.Button(controls, width=10,
                                      command=self._pomo_start_pause)
        self.p_start_btn.pack(side="left", padx=4)
        ttk.Button(controls, text="Skip", width=10,
                   command=self.app.pomo_skip).pack(side="left", padx=4)
        ttk.Button(controls, text="Stop", width=10,
                   command=self.app.pomo_stop).pack(side="left", padx=4)

        lengths = ttk.LabelFrame(f, text="Minutes", padding=10)
        lengths.pack(pady=14)
        self.p_spins = {}
        for key, label, hi in (("focus", "Focus", 180), ("break", "Break", 60),
                               ("long", "Long break", 120)):
            ttk.Label(lengths, text=label).pack(side="left", padx=(8, 4))
            sp = self._spin(lengths, 1, hi, self.app.cfg["pomo_" + key])
            sp.config(command=self._save_pomo_lengths)
            sp.bind("<FocusOut>", lambda e: self._save_pomo_lengths())
            self.p_spins[key] = (sp, hi)
        ttk.Label(f, text="The long break comes after every 4th session. "
                          "New lengths apply from the next session.",
                  wraplength=380, justify="center").pack()
        self.p_today = ttk.Label(f, font=(FONT, 12), anchor="center")
        self.p_today.pack(fill="x", pady=(14, 0))

    def _save_pomo_lengths(self):
        for key, (sp, hi) in self.p_spins.items():
            self.app.cfg["pomo_" + key] = max(1, self._int(sp, hi))
        save_settings(self.app.cfg)

    def _pomo_start_pause(self):
        self._save_pomo_lengths()
        self.app.pomo_toggle()

    def _refresh_pomo(self):
        app, p = self.app, self.app.pomo
        names = {None: "Ready", "focus": "Focus", "break": "Break",
                 "long": "Long break"}
        self.p_phase.config(text=names[p["phase"]])
        self.p_display.config(text=fmt_countdown(
            app.pomo_left() if p["phase"] else app.cfg["pomo_focus"] * 60))
        self.p_start_btn.config(text="Pause" if p["running"] else
                                "Resume" if p["phase"] else "Start")
        sessions, seconds = app.pomo_today()
        h, m = divmod(seconds // 60, 60)
        self.p_today.config(
            text=f"Today: {sessions} session{'' if sessions == 1 else 's'}"
                 f",  {f'{h} h ' if h else ''}{m} min of focus")

    # --------------------------------------------------- exam countdown
    def _build_countdown(self):
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text="Exams")
        self.tabs["countdown"] = f
        self.exam_list = ttk.Treeview(f, columns=("name", "date", "left"),
                                      show="headings", height=10,
                                      selectmode="browse")
        for col, title, w in (("name", "Name", 170), ("date", "Date", 120),
                              ("left", "Left", 90)):
            self.exam_list.heading(col, text=title)
            self.exam_list.column(col, width=w,
                                  anchor="w" if col == "name" else "center")
        self.exam_list.pack(fill="both", expand=True)
        self.exam_list.bind("<Double-Button-1>", lambda e: self._edit_exam())
        ttk.Label(f, text="The nearest date is shown on the clock.").pack(
            pady=(8, 0))
        buttons = ttk.Frame(f)
        buttons.pack(pady=(10, 0))
        for text, cmd in (("Add", self._add_exam), ("Edit", self._edit_exam),
                          ("Delete", self._delete_exam)):
            ttk.Button(buttons, text=text, width=9, command=cmd).pack(
                side="left", padx=3)
        self._exam_day = None
        self.refresh_exams()

    def refresh_exams(self):
        self._exam_day = dt.date.today()
        self.exam_list.delete(*self.exam_list.get_children())
        for i, c in enumerate(self.app.cfg["countdowns"]):
            day = parse_date(c["date"])
            self.exam_list.insert("", "end", iid=str(i), values=(
                c["name"], day.strftime("%d %b %Y"), days_left_text(day)))

    def _save_exams(self):
        self.app.cfg["countdowns"].sort(key=lambda c: c["date"])
        save_settings(self.app.cfg)
        self.refresh_exams()
        self.app.update_countdown()

    def _add_exam(self):
        result = ExamDialog(self.win).result
        if result:
            self.app.cfg["countdowns"].append(result)
            self._save_exams()

    def _edit_exam(self):
        sel = self.exam_list.selection()
        if not sel:
            return
        item = self.app.cfg["countdowns"][int(sel[0])]
        result = ExamDialog(self.win, item).result
        if result:
            item.update(result)
            self._save_exams()

    def _delete_exam(self):
        sel = self.exam_list.selection()
        if sel:
            del self.app.cfg["countdowns"][int(sel[0])]
            self._save_exams()

    # ----------------------------------------------------------- alarms
    def _build_alarms(self):
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text="Alarms")
        self.tabs["alarms"] = f

        cols = ("time", "label", "repeat", "on")
        self.alarm_list = ttk.Treeview(f, columns=cols, show="headings",
                                       height=10, selectmode="browse")
        for col, title, w in (("time", "Time", 90), ("label", "Label", 130),
                              ("repeat", "Repeat", 110), ("on", "On", 50)):
            self.alarm_list.heading(col, text=title)
            self.alarm_list.column(col, width=w,
                                   anchor="w" if col == "label" else "center")
        self.alarm_list.pack(fill="both", expand=True)
        self.alarm_list.bind("<Double-Button-1>",
                             lambda e: self._edit_selected())

        buttons = ttk.Frame(f)
        buttons.pack(pady=(10, 0))
        for text, cmd in (("Add", self._add_alarm),
                          ("Edit", self._edit_selected),
                          ("On / Off", self._toggle_selected),
                          ("Delete", self._delete_selected)):
            ttk.Button(buttons, text=text, width=9, command=cmd).pack(
                side="left", padx=3)
        self.refresh_alarms()

    def refresh_alarms(self):
        sel = self.alarm_list.selection()
        self.alarm_list.delete(*self.alarm_list.get_children())
        h24 = self.app.cfg["hour_24"]
        alarms = sorted(self.app.cfg["alarms"], key=lambda a: a["time"])
        for a in alarms:
            self.alarm_list.insert(
                "", "end", iid=a["id"],
                values=(fmt_alarm_time(a["time"], h24),
                        a.get("label", ""), fmt_days(a.get("days", [])),
                        "On" if a.get("enabled", True) else "Off"))
        for iid in sel:
            if self.alarm_list.exists(iid):
                self.alarm_list.selection_set(iid)

    def _selected_alarm(self):
        sel = self.alarm_list.selection()
        if not sel:
            return None
        for a in self.app.cfg["alarms"]:
            if a["id"] == sel[0]:
                return a
        return None

    def _save_alarms(self):
        save_settings(self.app.cfg)
        self.refresh_alarms()
        self.app.update_next_alarm()

    def _add_alarm(self):
        result = AlarmDialog(self.win, self.app.cfg["hour_24"]).result
        if result:
            result["id"] = uuid.uuid4().hex[:8]
            result["enabled"] = True
            self.app.cfg["alarms"].append(result)
            self._save_alarms()
            self.alarm_list.selection_set(result["id"])

    def _edit_selected(self):
        a = self._selected_alarm()
        if not a:
            return
        result = AlarmDialog(self.win, self.app.cfg["hour_24"], a).result
        if result:
            a.update(result)
            a["enabled"] = True
            self._save_alarms()

    def _toggle_selected(self):
        a = self._selected_alarm()
        if a:
            a["enabled"] = not a.get("enabled", True)
            self._save_alarms()

    def _delete_selected(self):
        a = self._selected_alarm()
        if a:
            self.app.cfg["alarms"].remove(a)
            self._save_alarms()

    # ----------------------------------------------------- world clocks
    def _build_world(self):
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text="World clocks")
        self.tabs["world"] = f

        cols = ("name", "time", "diff", "zone")
        self.world_list = ttk.Treeview(f, columns=cols, show="headings",
                                       height=10, selectmode="browse")
        for col, title, w in (("name", "Name", 110), ("time", "Time", 100),
                              ("diff", "Difference", 85),
                              ("zone", "Time zone", 150)):
            self.world_list.heading(col, text=title)
            self.world_list.column(col, width=w,
                                   anchor="w" if col in ("name", "zone")
                                   else "center")
        self.world_list.pack(fill="both", expand=True)
        self.world_list.bind("<Double-Button-1>",
                             lambda e: self._edit_world())

        self.world_note = ttk.Label(f, foreground="#a33", wraplength=420)
        self.world_note.pack()
        if get_zone("Europe/London") is None:
            self.world_note.config(
                text="Time zone data is missing. Run:  pip install tzdata  "
                     "(build.bat does this for the installer).")

        buttons = ttk.Frame(f)
        buttons.pack(pady=(10, 0))
        for text, cmd in (("Add", self._add_world),
                          ("Edit", self._edit_world),
                          ("Delete", self._delete_world),
                          ("Move up", lambda: self._move_world(-1)),
                          ("Move down", lambda: self._move_world(1))):
            ttk.Button(buttons, text=text, width=9, command=cmd).pack(
                side="left", padx=2)
        self.refresh_world()

    def refresh_world(self):
        sel = self.world_list.selection()
        self.world_list.delete(*self.world_list.get_children())
        h24 = self.app.cfg["hour_24"]
        for i, wc in enumerate(self.app.cfg["world_clocks"]):
            zone = get_zone(wc["zone"])
            if zone is None:
                values = (wc["name"], "-", "-", wc["zone"])
            else:
                values = (wc["name"], world_time_text(zone, h24),
                          difference_text(zone), wc["zone"])
            self.world_list.insert("", "end", iid=str(i), values=values)
        for iid in sel:
            if self.world_list.exists(iid):
                self.world_list.selection_set(iid)

    def _world_index(self):
        sel = self.world_list.selection()
        return int(sel[0]) if sel else None

    def _save_world(self, select=None):
        save_settings(self.app.cfg)
        self.app.rebuild_world_rows()
        self.refresh_world()
        if select is not None and self.world_list.exists(str(select)):
            self.world_list.selection_set(str(select))

    def _add_world(self):
        result = WorldClockDialog(self.win).result
        if result:
            self.app.cfg["world_clocks"].append(result)
            self._save_world(len(self.app.cfg["world_clocks"]) - 1)

    def _edit_world(self):
        i = self._world_index()
        if i is None:
            return
        result = WorldClockDialog(self.win,
                                  self.app.cfg["world_clocks"][i]).result
        if result:
            self.app.cfg["world_clocks"][i] = result
            self._save_world(i)

    def _delete_world(self):
        i = self._world_index()
        if i is not None:
            del self.app.cfg["world_clocks"][i]
            self._save_world()

    def _move_world(self, step):
        i = self._world_index()
        clocks = self.app.cfg["world_clocks"]
        if i is None or not 0 <= i + step < len(clocks):
            return
        clocks[i], clocks[i + step] = clocks[i + step], clocks[i]
        self._save_world(i + step)

    # ---------------------------------------------------------- updates
    def update_displays(self):
        if not self.visible():
            return
        app = self.app
        t = app.timer
        self.t_display.config(text=fmt_countdown(app.timer_left())
                              if (t["running"] or t["remaining"] > 0)
                              else "0:00")
        self.t_start_btn.config(
            text="Pause" if t["running"]
            else ("Resume" if t["remaining"] > 0 else "Start"))
        self.sw_display.config(text=fmt_duration(app.sw_elapsed(), True))
        self.sw_start_btn.config(
            text="Pause" if app.sw["running"]
            else ("Resume" if app.sw["elapsed"] > 0 else "Start"))
        self._refresh_laps()
        self._refresh_pomo()
        if self._exam_day != dt.date.today():      # past midnight
            self.refresh_exams()
        if (self.nb.select() == str(self.tabs["world"])
                and time.time() - self._world_refreshed >= 1):
            self._world_refreshed = time.time()
            self.refresh_world()


class ExamDialog:
    """Name and date of one exam. Sets .result (or None)."""

    MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    def __init__(self, parent, exam=None):
        self.result = None
        day = parse_date(exam["date"]) if exam else \
            dt.date.today() + dt.timedelta(days=30)

        d = self.d = tk.Toplevel(parent)
        d.title("Exam countdown")
        d.resizable(False, False)
        d.transient(parent)
        body = ttk.Frame(d, padding=16)
        body.pack(fill="both", expand=True)

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(0, 10))
        ttk.Label(row, text="Name:").pack(side="left", padx=(0, 8))
        self.name = ttk.Entry(row, width=28)
        self.name.insert(0, exam["name"] if exam else "")
        self.name.pack(side="left", fill="x", expand=True)

        row = ttk.Frame(body)
        row.pack(pady=(0, 4))
        ttk.Label(row, text="Date:").pack(side="left", padx=(0, 8))
        self.day = ttk.Spinbox(row, from_=1, to=31, width=3, wrap=True,
                               justify="center", font=(FONT, 12))
        self.day.set(day.day)
        self.month = ttk.Combobox(row, values=self.MONTHS, width=5,
                                  state="readonly", font=(FONT, 12))
        self.month.current(day.month - 1)
        self.year = ttk.Spinbox(row, from_=2020, to=2100, width=5,
                                justify="center", font=(FONT, 12))
        self.year.set(day.year)
        for w in (self.day, self.month, self.year):
            w.pack(side="left", padx=2)
        self.error = ttk.Label(body, foreground="#a33")
        self.error.pack(pady=(0, 6))

        buttons = ttk.Frame(body)
        buttons.pack()
        ttk.Button(buttons, text="Save", width=10,
                   command=self._save).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancel", width=10,
                   command=d.destroy).pack(side="left", padx=4)
        d.bind("<Return>", lambda e: self._save())
        d.bind("<Escape>", lambda e: d.destroy())

        d.update_idletasks()
        d.geometry(f"+{parent.winfo_rootx() + 30}+{parent.winfo_rooty() + 30}")
        try:      # Linux: a window must be visible before grabbing
            d.wait_visibility()
            d.grab_set()
        except tk.TclError:
            pass
        self.name.focus_set()
        d.wait_window()

    def _save(self):
        try:
            day = dt.date(int(self.year.get()), self.month.current() + 1,
                          int(self.day.get()))
        except ValueError:
            self.error.config(text="That date doesn't exist.")
            return
        self.result = {"name": self.name.get().strip() or "Exam",
                       "date": day.isoformat()}
        self.d.destroy()


class WorldClockDialog:
    """Pick a city / time zone and a display name. Sets .result."""

    def __init__(self, parent, current=None):
        self.result = None
        self.options = self._build_options()
        self.shown = []

        d = self.d = tk.Toplevel(parent)
        d.title("World clock")
        d.resizable(False, False)
        d.transient(parent)
        body = ttk.Frame(d, padding=16)
        body.pack(fill="both", expand=True)

        ttk.Label(body, text="Search city, country or time zone:").pack(
            anchor="w")
        self.search = ttk.Entry(body, width=48)
        self.search.pack(fill="x", pady=(2, 6))
        self.search.bind("<KeyRelease>", lambda e: self._filter())

        list_row = ttk.Frame(body)
        list_row.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(list_row, height=12, width=52,
                                  activestyle="none", exportselection=False,
                                  font=(FONT, 10))
        scroll = ttk.Scrollbar(list_row, orient="vertical",
                               command=self.listbox.yview)
        self.listbox.config(yscrollcommand=scroll.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._picked())
        self.listbox.bind("<Double-Button-1>", lambda e: self._save())

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(10, 10))
        ttk.Label(row, text="Name to show:").pack(side="left", padx=(0, 8))
        self.name = ttk.Entry(row, width=24)
        self.name.pack(side="left", fill="x", expand=True)
        self._auto_name = ""

        buttons = ttk.Frame(body)
        buttons.pack()
        ttk.Button(buttons, text="Save", width=10,
                   command=self._save).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancel", width=10,
                   command=d.destroy).pack(side="left", padx=4)
        d.bind("<Return>", lambda e: self._save())
        d.bind("<Escape>", lambda e: d.destroy())

        self._filter()
        if current:
            self.name.insert(0, current["name"])
            self._auto_name = None          # keep the user's own name
            for i, (_, zone, _) in enumerate(self.shown):
                if zone == current["zone"]:
                    self.listbox.selection_set(i)
                    self.listbox.see(i)
                    break

        d.update_idletasks()
        d.geometry(f"+{parent.winfo_rootx() + 30}+{parent.winfo_rooty() + 30}")
        try:      # Linux: a window must be visible before grabbing
            d.wait_visibility()
            d.grab_set()
        except tk.TclError:
            pass
        self.search.focus_set()
        d.wait_window()

    @staticmethod
    def _build_options():
        """(display text, zone, default name) - cities first, then every
        other time zone."""
        options = []
        used = set()
        for city, country, zone_name in CITIES:
            zone = get_zone(zone_name)
            if zone is None:
                continue
            options.append((f"{city}, {country}   ({utc_offset_text(zone)})",
                            zone_name, city))
            used.add(zone_name)
        for zone_name in all_zone_names():
            if zone_name in used:
                continue
            zone = get_zone(zone_name)
            if zone is None:
                continue
            place = zone_name.split("/")[-1].replace("_", " ")
            options.append((f"{place}   [{zone_name}]   "
                            f"({utc_offset_text(zone)})", zone_name, place))
        return options

    def _filter(self):
        words = self.search.get().lower().split()
        self.shown = [o for o in self.options
                      if all(w in (o[0] + " " + o[1]).lower() for w in words)]
        self.listbox.delete(0, "end")
        for text, _, _ in self.shown:
            self.listbox.insert("end", text)
        if len(self.shown) == 1:
            self.listbox.selection_set(0)
            self._picked()

    def _picked(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        _, _, default_name = self.shown[sel[0]]
        current = self.name.get().strip()
        # Fill in the city name unless the user typed their own.
        if self._auto_name is not None and current in ("", self._auto_name):
            self.name.delete(0, "end")
            self.name.insert(0, default_name)
            self._auto_name = default_name

    def _save(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        _, zone, default_name = self.shown[sel[0]]
        self.result = {"zone": zone,
                       "name": self.name.get().strip() or default_name}
        self.d.destroy()


class AlarmDialog:
    """Small window to add or edit one alarm. Sets .result (or None)."""

    def __init__(self, parent, hour_24, alarm=None):
        self.result = None
        self.hour_24 = hour_24
        alarm = alarm or {"time": "07:00", "label": "", "days": []}
        h, m = map(int, alarm["time"].split(":"))

        d = self.d = tk.Toplevel(parent)
        d.title("Alarm")
        d.resizable(False, False)
        d.transient(parent)
        body = ttk.Frame(d, padding=16)
        body.pack(fill="both", expand=True)

        row = ttk.Frame(body)
        row.pack(pady=(0, 10))
        ttk.Label(row, text="Time:").pack(side="left", padx=(0, 8))
        if hour_24:
            self.hour = self._spin(row, 0, 23, h)
        else:
            self.hour = self._spin(row, 1, 12, h % 12 or 12)
        ttk.Label(row, text=":", font=(FONT, 14)).pack(side="left")
        self.minute = self._spin(row, 0, 59, m)
        if not hour_24:
            self.ampm = ttk.Combobox(row, values=["AM", "PM"], width=4,
                                     state="readonly", font=(FONT, 12))
            self.ampm.set("AM" if h < 12 else "PM")
            self.ampm.pack(side="left", padx=(8, 0))

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(0, 10))
        ttk.Label(row, text="Label:").pack(side="left", padx=(0, 8))
        self.label = ttk.Entry(row, width=28)
        self.label.insert(0, alarm.get("label", ""))
        self.label.pack(side="left", fill="x", expand=True)

        ttk.Label(body, text="Repeat on (leave empty for once):").pack(
            anchor="w")
        days_row = ttk.Frame(body)
        days_row.pack(pady=4)
        self.days = []
        for i, name in enumerate(DAY_NAMES):
            v = tk.BooleanVar(value=i in alarm.get("days", []))
            ttk.Checkbutton(days_row, text=name, variable=v).pack(
                side="left", padx=2)
            self.days.append(v)
        quick = ttk.Frame(body)
        quick.pack(pady=(0, 10))
        for text, sel in (("Every day", range(7)), ("Weekdays", range(5)),
                          ("Weekends", (5, 6)), ("Once", ())):
            ttk.Button(quick, text=text, width=9,
                       command=lambda s=sel: self._set_days(s)).pack(
                side="left", padx=2)

        buttons = ttk.Frame(body)
        buttons.pack()
        ttk.Button(buttons, text="Save", width=10,
                   command=self._save).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancel", width=10,
                   command=d.destroy).pack(side="left", padx=4)
        d.bind("<Return>", lambda e: self._save())
        d.bind("<Escape>", lambda e: d.destroy())

        d.update_idletasks()
        d.geometry(f"+{parent.winfo_rootx() + 30}+{parent.winfo_rooty() + 30}")
        try:      # Linux: a window must be visible before grabbing
            d.wait_visibility()
            d.grab_set()
        except tk.TclError:
            pass
        self.label.focus_set()
        d.wait_window()

    def _spin(self, parent, lo, hi, value):
        sp = ttk.Spinbox(parent, from_=lo, to=hi, width=3, wrap=True,
                         format="%02.0f", justify="center",
                         font=(FONT, 14))
        sp.set(f"{value:02d}")
        sp.pack(side="left")
        return sp

    def _set_days(self, selected):
        for i, v in enumerate(self.days):
            v.set(i in selected)

    def _save(self):
        try:
            h = int(float(self.hour.get()))
            m = int(float(self.minute.get()))
        except ValueError:
            return
        if self.hour_24:
            h = max(0, min(23, h))
        else:
            h = max(1, min(12, h)) % 12
            if self.ampm.get() == "PM":
                h += 12
        m = max(0, min(59, m))
        self.result = {
            "time": f"{h:02d}:{m:02d}",
            "label": self.label.get().strip(),
            "days": [i for i, v in enumerate(self.days) if v.get()],
        }
        self.d.destroy()


if __name__ == "__main__":
    if already_running():
        _r = tk.Tk()
        _r.withdraw()
        from tkinter import messagebox
        messagebox.showinfo("Desktop Clock",
                            "Desktop Clock is already running.\n\n"
                            "Right-click the clock to change its settings.")
        _r.destroy()
        sys.exit(0)
    setup_crash_logging()
    try:
        DesktopClock().run()
    except Exception:
        log_error("fatal error")
        raise
