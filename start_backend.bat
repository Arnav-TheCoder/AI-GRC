@echo off
cd /d "%~dp0Backend"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
