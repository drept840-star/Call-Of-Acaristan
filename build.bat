@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul || set "PY=py -3"
%PY% tools\build_windows.py %*
if errorlevel 1 (echo BUILD FAILED & exit /b 1)
echo.
echo Done: dist\Call of Acaristan\  (all-in-one folder, no admin needed)
echo   Launcher: dist\Call of Acaristan\Call of Acaristan Launcher.exe
echo   Game:     dist\Call of Acaristan\Call of Acaristan.exe
pause
