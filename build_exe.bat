@echo off
REM Builds a standalone Windows program (no Python needed on the target laptop).
REM Run this on YOUR laptop (where Python is installed) by double-clicking it.
REM Result: the folder  dist\DiaryOfChitragupta  -> copy that whole folder to the other laptop.

py -m pip install -r requirements.txt
if errorlevel 1 goto :fail

py -m PyInstaller --noconfirm --clean --windowed --name DiaryOfChitragupta ^
    --add-data "app/static;app/static" --collect-data reportlab main.py
if errorlevel 1 goto :fail

echo.
echo Done. Copy the folder  dist\DiaryOfChitragupta  to the other laptop and
echo double-click DiaryOfChitragupta.exe inside it.
pause
exit /b 0

:fail
echo.
echo Something went wrong - take a screenshot of this window and send it to Claude.
pause
exit /b 1
