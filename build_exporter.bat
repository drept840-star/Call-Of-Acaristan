@echo off
setlocal
cd /d "%~dp0"
title Build RPE6 Exporter EXE
where python >nul 2>nul
if %errorlevel%==0 (
    python tools/build_rpe6_exporter_exe.py %*
) else (
    py -3 tools/build_rpe6_exporter_exe.py %*
)
if errorlevel 1 pause
