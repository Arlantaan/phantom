@echo off
title PHANTOM Bluetooth
cd /d "%~dp0"
set PYTHONUNBUFFERED=1
.venv\Scripts\python.exe -m phantom_node.ble_bridge --gateway http://127.0.0.1:8080
