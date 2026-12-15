@echo off
REM Builds the Desktop Clock app and its installer:
REM   installer\DesktopClockSetup.exe
cd /d "%~dp0"

echo [1/3] Installing build tools...
python -m pip install --upgrade pyinstaller
python -m pip install -r requirements.txt

echo.
echo [2/3] Building the app...
python -m PyInstaller --noconfirm --clean --onedir --noconsole ^
  --name DesktopClock --icon clock.ico --add-data "clock.ico;." ^
  --collect-all winrt --collect-all tzdata desktop_clock.py
if errorlevel 1 goto failed

echo.
echo [3/3] Building the installer...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" goto no_inno

"%ISCC%" installer.iss
if errorlevel 1 goto failed

echo.
echo Done! Your installer is here:
echo   %~dp0installer\DesktopClockSetup.exe
goto end

:no_inno
echo.
echo Inno Setup 6 was not found, so only the app was built
echo (in the dist\DesktopClock folder).
echo.
echo To make the installer, install Inno Setup 6 (free) from
echo   https://jrsoftware.org/isdl.php
echo or run:   winget install --id JRSoftware.InnoSetup -e
echo then run build.bat again.
goto end

:failed
echo.
echo Build failed - see the messages above.

:end
pause
