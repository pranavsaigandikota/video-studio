# A computer that has Video Studio, the app's old name: update it, look that nothing is lost and nothing is there twice, uninstall.
# It really installs and uninstalls, so don't run it where the app is in use.
param([Parameter(Mandatory)] [string] $Old, [Parameter(Mandatory)] [string] $New, [string] $Dir = "C:\Video Studio's update test",
      [string] $OldName = "Video Studio", [string] $NewName = "FilmasticAI", [string] $AppId = "{B5B4B0E9-7C1D-4C7E-9D0B-56E1F2A7C0D4}")
$ErrorActionPreference = "Stop"
$menu, $desktop = [Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Desktop")
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\${AppId}_is1"
if (Test-Path $key) { throw "The app is installed here. This test would replace and remove it." }

function Start-Program([string] $File, [string] $With) {
    $p = Start-Process $File "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART $With" -Wait -PassThru
    if ($p.ExitCode) { throw "$File ended with code $($p.ExitCode)" }
}
function Assert-There([string[]] $Paths) { foreach ($p in $Paths) { if (-not (Test-Path -LiteralPath $p)) { throw "Missing: $p" } } }
function Assert-Gone([string[]] $Paths) { foreach ($p in $Paths) { if (Test-Path -LiteralPath $p) { throw "Still there: $p" } } }

Write-Host "== Install the old version"
Start-Program $Old "/DIR=`"$Dir`" /TASKS=desktopicon"
$oldFiles = "Set up", "Start", "Stop" | ForEach-Object { "$Dir\$_ Video Studio.bat" }
Assert-There ($oldFiles + "$menu\$OldName" + "$desktop\$OldName.lnk")

$mine = "models\vae\a.safetensors", "app\ComfyUI_windows_portable\ComfyUI\extra_model_paths.yaml", "input\ann.png", "uploads\ann.wav", "output\studio\film\job.json",
        "Finished videos\film.mp4", "studio\scripts\my own.json", "logs\studio.log", "Start my Video Studio.bat" | ForEach-Object { "$Dir\$_" }
foreach ($f in $mine) { New-Item -ItemType Directory -Force (Split-Path $f) | Out-Null; Set-Content -LiteralPath $f "mine" }

Write-Host "== Update it, without naming the folder"
Start-Program $New ""
$newFiles = "Set up", "Start", "Stop" | ForEach-Object { "$Dir\$_ FilmasticAI.bat" }
Assert-There ($newFiles + "$Dir\studio\server.py" + "$menu\$NewName\$NewName.lnk" + "$desktop\$NewName.lnk")
Assert-Gone ($oldFiles + "$menu\$OldName" + "$desktop\$OldName.lnk")
if ((Get-ItemProperty $key).DisplayName -ne $NewName) { throw "Windows lists it as $((Get-ItemProperty $key).DisplayName)" }
foreach ($f in $mine) { if ((Get-Content -LiteralPath $f) -ne "mine") { throw "Changed: $f" } }

Write-Host "== Uninstall it"
Start-Program "$Dir\unins000.exe" ""
Start-Sleep 5
Assert-There $mine
Assert-Gone ($newFiles + "$Dir\studio\server.py" + "$menu\$NewName" + "$desktop\$NewName.lnk" + $key)
Write-Host "The update keeps everything and leaves nothing twice."
