@echo off
rem Klik dua kali untuk menjalankan CekTTD. Browser terbuka otomatis ke http://localhost:5000
cd /d "%~dp0"
set PY=python
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "output\model.pkl" (
  echo Model belum ada, melatih dulu dengan latih.py ...
  %PY% latih.py
)
%PY% app.py
pause
