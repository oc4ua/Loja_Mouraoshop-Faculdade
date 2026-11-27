@echo off
cd /d "%~dp0"
pip install -r requirements.txt
start "" http://127.0.0.1:5000
start "" http://127.0.0.2:5000
start "" http://127.0.0.3:5000
python app.py
pause
