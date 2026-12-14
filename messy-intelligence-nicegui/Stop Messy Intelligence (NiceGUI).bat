@echo off
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8505 ^| findstr LISTENING') do taskkill /PID %%a /F
echo Stopped anything listening on port 8505.
pause
