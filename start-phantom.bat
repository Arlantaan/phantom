@echo off
rem Start PHANTOM on this laptop. Each part runs in its own window; close a window to stop that part.
cd /d "%~dp0"
start "PHANTOM LAMIN-01 :8080" cmd /k "%~dp0run-lamin.bat"
start "PHANTOM AWA-02 :8081" cmd /k "%~dp0run-awa.bat"
ping -n 4 127.0.0.1 >nul
start "PHANTOM Bluetooth" cmd /k "%~dp0run-bluetooth.bat"
start "PHANTOM Wi-Fi Direct" cmd /k "%~dp0run-wifi-direct.bat"
start "" http://localhost:8080
