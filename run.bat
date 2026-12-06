@echo off
cd /d "%~dp0"
python backend\app.py || py backend\app.py
pause
