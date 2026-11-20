@echo off
title PHANTOM AWA-02 :8081
cd /d "%~dp0"
set PHANTOM_NODE_NAME=AWA-02
set PHANTOM_DATA_DIR=data2
rem start-phantom.bat demo hands this station a fresh, empty data folder
if defined PHANTOM_AWA_DATA set PHANTOM_DATA_DIR=%PHANTOM_AWA_DATA%
set PHANTOM_PEERS=http://127.0.0.1:8080
.venv\Scripts\python.exe -m uvicorn phantom_node.app:app --host 127.0.0.1 --port 8081
