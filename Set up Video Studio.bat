@echo off
rem Gets everything Video Studio needs into this folder. Close it whenever you like: the next run carries on.
rem First it gets uv, a small program (17 MB) that brings its own Python, and then studio\setup.py does the rest.
setlocal
cd /d "%~dp0"
title Video Studio setup
set "UV=%~dp0tools\uv\uv.exe"
set "UV_PYTHON_INSTALL_DIR=%~dp0tools\python"
set "UV_CACHE_DIR=%~dp0tools\uv\cache"
set "SUM=a86c9dc7bad9b03f388583b7187c05fe9951c2e0d392217e8fd43d97787f6ec2"
set "SYS=%SystemRoot%\System32"
if not exist "%UV%" (
  echo Getting uv...
  if not exist "tools\uv" mkdir "tools\uv"
  "%SYS%\curl.exe" -fL --retry 5 --progress-bar -o "tools\uv\uv.zip" https://github.com/astral-sh/uv/releases/download/0.12.13/uv-x86_64-pc-windows-msvc.zip || goto offline
  "%SYS%\certutil.exe" -hashfile "tools\uv\uv.zip" SHA256 | "%SYS%\findstr.exe" /i "%SUM%" >nul || goto damaged
  "%SYS%\tar.exe" -xf "tools\uv\uv.zip" -C "tools\uv" || goto damaged
  del "tools\uv\uv.zip"
)
"%UV%" run --no-project --no-config --python 3.12 python -X utf8 "studio\setup.py" %*
set "RESULT=%errorlevel%"
if "%~1"=="" pause
exit /b %RESULT%

:offline
echo The download did not work. Check the internet connection and run this again.
if "%~1"=="" pause
exit /b 1

:damaged
del "tools\uv\uv.zip" 2>nul
echo The download arrived damaged. Run this again.
if "%~1"=="" pause
exit /b 1
