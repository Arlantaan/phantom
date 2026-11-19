@echo off
title PHANTOM LAMIN-01 :8080
cd /d "%~dp0"
set PHANTOM_NODE_NAME=LAMIN-01
set PHANTOM_PEERS=http://127.0.0.1:8081
.venv\Scripts\python.exe -m uvicorn phantom_node.app:app --host 0.0.0.0 --port 8080
