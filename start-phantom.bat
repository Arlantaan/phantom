@echo off
rem Start PHANTOM on this laptop. Each part runs in its own window; close a window to stop that part.
rem   start-phantom.bat        the station with all its history (data\, data2\)
rem   start-phantom.bat demo   a clean station for filming: new, empty folders; the old data is left untouched
cd /d "%~dp0"
if /i "%~1"=="demo" (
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
start "" http://localhost:8080
