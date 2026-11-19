@echo off
title PHANTOM Wi-Fi Direct
cd /d "%~dp0"
set PYTHONUNBUFFERED=1
.venv\Scripts\python.exe -m phantom_node.wifi_direct
