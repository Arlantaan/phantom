@echo off
rem Start PHANTOM on this laptop. Each part runs in its own window; close a window to stop that part.
rem   start-phantom.bat        the station with all its history (data\, data2\)
rem   start-phantom.bat demo   a clean station for filming: new, empty folders; the old data is left untouched,
rem                            and no map, so answers never name real places near this laptop
cd /d "%~dp0"
if /i "%~1"=="demo" (
  set PHANTOM_MAP=none
  for /f %%t in ('powershell -nop -c "Get-Date -f yyyyMMdd-HHmmss"') do (
    set PHANTOM_LAMIN_DATA=data-demo-%%t
    set PHANTOM_AWA_DATA=data-demo-%%t-peer
  )
)
if defined PHANTOM_LAMIN_DATA echo Clean demo station: %PHANTOM_LAMIN_DATA%
start "PHANTOM LAMIN-01 :8080" cmd /k "%~dp0run-lamin.bat"
start "PHANTOM AWA-02 :8081" cmd /k "%~dp0run-awa.bat"
ping -n 4 127.0.0.1 >nul
start "PHANTOM Bluetooth" cmd /k "%~dp0run-bluetooth.bat"
start "PHANTOM Wi-Fi Direct" cmd /k "%~dp0run-wifi-direct.bat"
rem The console IS the station's AI (Gemini Nano runs in Chrome), so it must open in Chrome, not the default
rem browser: in another browser the station takes questions and never answers them.
set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if exist "%CHROME%" (
  start "" "%CHROME%" http://localhost:8080
) else (
  echo.
  echo  Google Chrome was not found. Open http://localhost:8080 in Chrome yourself:
  echo  the station's AI runs only there.
  start "" http://localhost:8080
)
