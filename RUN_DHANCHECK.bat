@echo off
chcp 65001 >nul
cd /d "%~dp0"
title DhanCheck
echo ============================================
echo   DhanCheck - dhan pata rog checker (demo)
echo ============================================
where python >nul 2>nul
if %errorlevel%==0 (set PY=python) else (set PY=py)
if not exist "models\efficientnet_b0.pt" (
  echo [ERROR] models\efficientnet_b0.pt file nai. Zip theke puro folder unzip korecho to?
  pause
  exit /b 1
)
if not exist "frontend\dist\index.html" (
  echo [ERROR] frontend\dist folder nai. Zip theke puro folder unzip korecho to?
  pause
  exit /b 1
)
echo [1/2] Dorkari package check hocche (prothombar ekto somoy lagte pare)...
%PY% -m pip install -q -r requirements-api.txt
rem Demo mode: nokol (simulated) payment + nokol area data + demo accounts (password Demo@12345).
rem Real use-er age DHAN_DEMO ar DHAN_DEMO_SEED 0 kore dao.
set DHAN_DEMO=1
set DHAN_DEMO_SEED=1
echo [2/2] Server chalu hocche. Browser 7 second pore nijei khulbe.
echo       Bondho korte hole ei window-e Ctrl+C chapo, ba window-ta bondho koro.
start "" cmd /c "timeout /t 7 >nul & start http://127.0.0.1:8000"
%PY% -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
pause
