@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Demo data (accounts, bookings, area reports) muche notun kore banano hobe.
echo Age RUN_DHANCHECK.bat er black window bondho koro.
pause
if exist "data\dhancheck.db" del /q "data\dhancheck.db"
echo Hoye geche. Ekhon RUN_DHANCHECK.bat chalao.
pause
