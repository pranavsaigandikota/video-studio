@echo off
rem Says what Video Studio still needs on this computer. It only looks and changes nothing.
if not exist "%~dp0app\ComfyUI_windows_portable\python_embeded\python.exe" (
  echo Nothing is installed yet. Double-click "Set up Video Studio.bat" first.
  pause
  exit /b 1
)
"%~dp0app\ComfyUI_windows_portable\python_embeded\python.exe" -s -X utf8 "%~dp0studio\check_setup.py"
pause
