@echo off
REM Shortcuts for ClassPulse AI.   Usage:  run <command> [room]
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Run setup.bat first.
    exit /b 1
)
set "CMD=%~1"
set "ROOM=%~2"
if "%ROOM%"=="" set "ROOM=R101"

if /i "%CMD%"=="zone"      goto zone
if /i "%CMD%"=="preview"   goto preview
if /i "%CMD%"=="livetest"  goto livetest
if /i "%CMD%"=="watch"     goto watch
if /i "%CMD%"=="dashboard" goto dashboard
if /i "%CMD%"=="timetable" goto timetable
if /i "%CMD%"=="classes"   goto classes
if /i "%CMD%"=="tests"     goto tests

echo Commands:
echo   run zone [room]       draw the teacher zone (click points, S saves)
echo   run preview [room]    camera view showing what the AI detects (Q closes)
echo   run livetest [room]   5-minute test class starting in 3 minutes, and watch it
echo   run watch [room]      monitor the room live (Ctrl+C stops)
echo   run dashboard         open the dashboard in your browser
echo   run timetable         load data\timetable.csv
echo   run classes           list loaded classes
echo   run tests             run the self-checks
exit /b 0

:zone
"%PY%" setup_zone.py --room %ROOM% --source 0
exit /b %errorlevel%

:preview
"%PY%" preview.py --room %ROOM%
exit /b %errorlevel%

:livetest
"%PY%" -m tools.live_test --room %ROOM%
if errorlevel 1 exit /b 1
"%PY%" main.py watch --room %ROOM% --grace 0.5 --absent-after 1.5
exit /b %errorlevel%

:watch
"%PY%" main.py watch --room %ROOM%
exit /b %errorlevel%

:dashboard
if "%CLASSPULSE_PASSWORD%"=="" set "CLASSPULSE_PASSWORD=classpulse"
echo Dashboard password: %CLASSPULSE_PASSWORD%
"%PY%" -m streamlit run app/dashboard.py --server.address localhost
exit /b %errorlevel%

:timetable
"%PY%" main.py import-timetable data/timetable.csv
exit /b %errorlevel%

:classes
"%PY%" main.py classes
exit /b %errorlevel%

:tests
"%PY%" -m unittest
exit /b %errorlevel%
