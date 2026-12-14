@echo off
title Stop Messy Intelligence
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8504 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"
echo Messy Intelligence engine stopped (port 8504).
timeout /t 3 >nul
