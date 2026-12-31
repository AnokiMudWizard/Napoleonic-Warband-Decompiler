@echo off
setlocal
pushd "%~dp0" || exit /b 1
python -B -c "import sys, tkinter, PIL.ImageTk; sys.exit(sys.version_info < (3,10))"
if errorlevel 1 (
    echo This launcher requires Python 3.10 or later with Tk and Pillow.
    echo See "Run from source" in README.md for installation instructions.
    popd
    pause
    exit /b 1
)
python -B warband.py gui
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%
