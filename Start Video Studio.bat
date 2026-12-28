@echo off
rem Starts ComfyUI (port 8192) and the Video Studio app (port 8191), then opens the app.
rem Both can only be reached from this computer. Close the two minimized windows to stop them.
setlocal
cd /d "%~dp0"
set "PY=%~dp0app\ComfyUI_windows_portable\python_embeded\python.exe"

netstat -ano | findstr /r /c:"127.0.0.1:8192 .*LISTENING" >nul
if errorlevel 1 (
  start "Video Studio - ComfyUI" /min /d "%~dp0app\ComfyUI_windows_portable" "%PY%" -s ComfyUI\main.py --windows-standalone-build --disable-auto-launch --listen 127.0.0.1 --port 8192 --reserve-vram 1.5 --input-directory "%~dp0input" --output-directory "%~dp0output"
)

netstat -ano | findstr /r /c:"127.0.0.1:8191 .*LISTENING" >nul
if errorlevel 1 (
  start "Video Studio - App" /min /d "%~dp0studio" "%PY%" -s -u server.py
)

rem Ollama writes the scripts and checks the pictures. It normally starts with Windows; this covers the times it was closed.
netstat -ano | findstr /r /c:"127.0.0.1:11434 .*LISTENING" >nul
if errorlevel 1 if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"

echo Starting Video Studio...
for /l %%i in (1,1,60) do (
  curl -s -o nul --max-time 1 http://127.0.0.1:8191/ && goto open
  timeout /t 1 /nobreak >nul
)
echo The app did not start. Look at the minimized "Video Studio - App" window for the reason.
pause
exit /b 1

:open
start "" http://127.0.0.1:8191/
