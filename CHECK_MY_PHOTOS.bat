@echo off
chcp 65001 >nul
cd /d "%~dp0"
title DhanCheck - check my photos
where python >nul 2>nul
if %errorlevel%==0 (set PY=python) else (set PY=py)
if not exist "my_photos" mkdir my_photos
echo my_photos folder-e jei chobigulo rekhecho segulo model ke diye check kora hocche...
echo.
%PY% -m ml.predict_folder my_photos --ckpt models\efficientnet_b0.pt --calib configs\efficientnet_b0_calibration.json --out results\field_check
echo.
echo Result file: results\field_check\predictions.csv
pause
