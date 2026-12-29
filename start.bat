@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\CompetitiveFriends\venv"
if exist "%VENV%\ready.txt" goto menu
where py >nul 2>nul
if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
%PY% -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>nul
if errorlevel 1 (
  echo You need Python 3.11 or later: https://www.python.org/downloads/
  echo When installing, tick "Add python.exe to PATH".
  pause
  exit /b 1
)
echo First run: getting things ready...
%PY% -m venv "%VENV%" || goto failed
"%VENV%\Scripts\python.exe" -m pip install -q -r requirements.txt || goto failed
echo ok> "%VENV%\ready.txt"
:menu
echo.
echo  1. Demo with made-up people
echo  2. My real score (API key, Hevy Pro)
echo  3. Set up the bot
echo  4. Start the bot
echo  5. Exit
choice /c 12345 /n /m "Choose: "
set "OP=%errorlevel%"
if "%OP%"=="5" exit /b 0
if "%OP%"=="0" exit /b 0
if "%OP%"=="1" "%VENV%\Scripts\python.exe" main.py demo
if "%OP%"=="2" "%VENV%\Scripts\python.exe" main.py score
if "%OP%"=="3" "%VENV%\Scripts\python.exe" main.py setup
if "%OP%"=="4" "%VENV%\Scripts\python.exe" main.py bot
goto menu
:failed
echo Setup failed. Check your connection and try again.
pause
exit /b 1
