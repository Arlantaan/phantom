@echo off
title PHANTOM LAMIN-01 :8080
cd /d "%~dp0"
set PHANTOM_NODE_NAME=LAMIN-01
set PHANTOM_PEERS=http://127.0.0.1:8081
rem start-phantom.bat demo hands this station a fresh, empty data folder
if defined PHANTOM_LAMIN_DATA set PHANTOM_DATA_DIR=%PHANTOM_LAMIN_DATA%
.venv\Scripts\python.exe -m uvicorn phantom_node.app:app --host 0.0.0.0 --port 8080
