@echo off
rem Limits the graphics card to 200 W until the PC restarts. Windows asks for permission first.
powershell -NoProfile -Command "try { Start-Process nvidia-smi -ArgumentList '-pl 200' -Verb RunAs -WindowStyle Hidden -Wait -ErrorAction Stop } catch { Write-Host 'It was not allowed, so nothing changed.' }"
nvidia-smi --query-gpu=power.limit,temperature.gpu --format=csv
pause
