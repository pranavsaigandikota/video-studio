@echo off
cd /d "%~dp0studio"
"%~dp0app\ComfyUI_windows_portable\python_embeded\python.exe" -s stop_safely.py
timeout /t 6 >nul
