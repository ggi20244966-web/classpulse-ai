@echo off
REM One-time install. Double-click, or run:  setup.bat
cd /d "%~dp0"
echo === ClassPulse AI setup ===

if exist ".venv\Scripts\python.exe" goto install
for %%V in (3.12 3.11 3.10 3.13) do (
    if not exist ".venv\Scripts\python.exe" (
        py -%%V -m venv .venv >nul 2>nul
    )
)
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo Python 3.10 or newer was not found. Install it with:
    echo     winget install Python.Python.3.12
    echo then close and reopen this window and run setup.bat again.
    exit /b 1
)

:install
echo Installing packages. This can take several minutes...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install --default-timeout=300 --retries 10 -r requirements.txt
if errorlevel 1 (
    echo.
    echo Install failed. Check your internet connection, then run setup.bat again.
    exit /b 1
)

echo Running self-checks...
".venv\Scripts\python.exe" -m unittest
if errorlevel 1 (
    echo.
    echo Some checks failed. Send a photo of this window.
    exit /b 1
)
echo.
echo Setup finished. Next:  run zone
