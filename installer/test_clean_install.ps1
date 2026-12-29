# A computer that has never had FilmasticAI: install it, get every program it needs, look whether they work, uninstall.
# Only the models are left out, because of their size. Their addresses and checksums are looked up instead.
param([Parameter(Mandatory)] [string] $Setup, [string] $Dir = "C:\FilmasticAI's test")
$ErrorActionPreference = "Stop"
$python = "$Dir\app\ComfyUI_windows_portable\python_embeded\python.exe"

function Invoke-Checked([string] $What, [scriptblock] $Run) {
    Write-Host "== $What"
    $began = Get-Date
    $global:LASTEXITCODE = 0
    & $Run
    if ($LASTEXITCODE) { throw "$What failed with code $LASTEXITCODE" }
    Write-Host ("   ok, {0:n0} s" -f ((Get-Date) - $began).TotalSeconds)
}

Invoke-Checked "Install" { $p = Start-Process $Setup "/VERYSILENT /SUPPRESSMSGBOXES /DIR=`"$Dir`" /LOG=`"$env:TEMP\filmasticai-install.log`"" -Wait -PassThru; $global:LASTEXITCODE = $p.ExitCode }
Set-Location $Dir
Invoke-Checked "Every download is still there" { & ".\Set up FilmasticAI.bat" --check-links }
Invoke-Checked "Get the programs" { & ".\Set up FilmasticAI.bat" --programs-only --yes }
Invoke-Checked "A second run has nothing left to do" {
    $began = Get-Date
    & ".\Set up FilmasticAI.bat" --programs-only --yes
    if (((Get-Date) - $began).TotalSeconds -gt 120) { throw "The second run did work again" }
}
Invoke-Checked "ComfyUI starts, and knows the models folder" {
    # through cmd: Windows PowerShell turns the first line a program writes to its error stream into a failure
    $log = "$env:TEMP\comfy-start.log"
    cmd /c "`"$python`" -s app\ComfyUI_windows_portable\ComfyUI\main.py --cpu --quick-test-for-ci > `"$log`" 2>&1"
    $out = Get-Content $log -Raw
    if ($out -notmatch [regex]::Escape("models")) { Write-Host $out; throw "ComfyUI said nothing about the models folder" }
}
Invoke-Checked "The speech check hears words" {
    Add-Type -AssemblyName System.Speech
    $voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $voice.SetOutputToWaveFile("$env:TEMP\hello.wav"); $voice.Speak("You kept the letter."); $voice.Dispose()
    $env:SOUND = "$env:TEMP\hello.wav"
    & $python -s -X utf8 -c "import os, sys; sys.path.insert(0, 'studio'); import checks; heard = checks.listen([os.environ['SOUND']]); print(heard); sys.exit('letter' not in str(heard).lower())"
}
Invoke-Checked "The lip check loads" { & "tools\eyes\Scripts\python.exe" -c "import cv2, dlib, face_recognition_models; cv2.FaceDetectorYN.create('tools/eyes/yunet.onnx', '', (320, 320)); print('ok')" }
Invoke-Checked "The voice program loads" {
    $env:PYTHONPATH = "$Dir\tools\dramabox\db\src"
    & "tools\dramabox\env\Scripts\python.exe" -c "import torch, transformers, bitsandbytes; from importlib.util import find_spec; assert find_spec('inference_server'); print(torch.__version__)"
    $env:PYTHONPATH = ""
}
Invoke-Checked "The tests pass with the installed Python and ffmpeg" { $env:PATH = "$Dir\tools\ffmpeg\bin;$env:PATH"; & $python -s -X utf8 tests\run.py }
Invoke-Checked "The app answers, and Stop closes it" {
    $app = Start-Process $python "-s -u server.py" -WorkingDirectory "$Dir\studio" -PassThru -WindowStyle Hidden
    foreach ($n in 1..40) { try { $state = Invoke-RestMethod http://127.0.0.1:8191/api/state; break } catch { Start-Sleep 1 } }
    if (-not $state) { throw "The app didn't answer" }
    & $python -s studio\stop_safely.py
    if (-not $app.WaitForExit(20000)) { throw "Stop left the app running" }
    $global:LASTEXITCODE = 0
}
New-Item -ItemType Directory -Force "Finished videos" | Out-Null
Set-Content "Finished videos\film.txt" "mine"
Set-Location $env:TEMP
Invoke-Checked "Uninstall keeps the films" {
    $p = Start-Process "$Dir\unins000.exe" "/VERYSILENT /SUPPRESSMSGBOXES" -Wait -PassThru
    Start-Sleep 5
    if ($p.ExitCode -or (Test-Path "$Dir\studio\server.py") -or -not (Test-Path "$Dir\Finished videos\film.txt")) { throw "The uninstall went wrong" }
}
Write-Host "Everything works on a clean computer."
