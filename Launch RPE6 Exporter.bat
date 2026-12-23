@echo off
setlocal
cd /d "%~dp0"
title RPE6 Standalone Engine Exporter
where python >nul 2>nul
if %errorlevel%==0 (
    python rpe6_exporter.py %*
) else (
    py -3 rpe6_exporter.py %*
)
if errorlevel 1 pause
