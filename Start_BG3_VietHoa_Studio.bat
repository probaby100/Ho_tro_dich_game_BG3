@echo off
chcp 65001 >nul
title BG3 Viet Hoa Studio
if not exist ".venv\Scripts\python.exe" cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay moi truong Python .venv\Scripts\python.exe
    pause
    exit /b 1
)

echo ====================================================================
echo  BG3 VIET HOA STUDIO - Cong cu Dich thuat Cong dong (http://127.0.0.1:8765)
echo  Che do CHI DOC (Read-Only) - Khong bao gio ghi de thu muc game goc!
echo  Nhan Ctrl+C hoac dong cua so nay de tat may chu cuc bo an toan.
echo ====================================================================
echo.

start "" /b cmd /c "timeout /t 2 /nobreak >nul & (where msedge >nul 2>&1 && start """" msedge --app=http://127.0.0.1:8765 --window-size=1440,900 || start """" http://127.0.0.1:8765)"

".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 --log-level warning
