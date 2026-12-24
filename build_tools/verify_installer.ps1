# Installs the setup package silently, runs it, uninstalls it and checks that
# nothing is left behind. Meant for CI; it changes the current user's profile.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$RunKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$ValueName = "QBTranslator"
$Work = Join-Path ([IO.Path]::GetTempPath()) "qb_installer_check"
$Target = Join-Path $Work "app"
$env:QB_DATA_DIR = Join-Path $Work "data"
Remove-Item Env:QB_DISABLE_AUTOSTART -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force $Work -ErrorAction SilentlyContinue

function Get-RunValue {
    (Get-ItemProperty -Path $RunKey -Name $ValueName -ErrorAction SilentlyContinue).$ValueName
}

$setup = Get-ChildItem (Join-Path $Root "release") -Filter "QBTranslator-Setup-*.exe" | Select-Object -First 1
if (-not $setup) { throw "Setup package not found" }

$install = Start-Process $setup.FullName -Wait -PassThru -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=`"$Target`""
if ($install.ExitCode -ne 0) { throw "Setup failed with exit code $($install.ExitCode)" }
$exe = Join-Path $Target "QBTranslator.exe"
if (-not (Test-Path $exe)) { throw "Application was not installed" }
if (-not (Test-Path (Join-Path $Target "_internal"))) { throw "Setup does not contain the onedir package" }
Write-Host "install: OK"

$selftest = Start-Process $exe -ArgumentList "--selftest" -Wait -PassThru
if ($selftest.ExitCode -ne 0) { throw "Installed selftest failed" }
Write-Host "selftest: OK"

# Autostart is off by default, so nothing may be registered on a first start.
Start-Process $exe -ArgumentList "--background"
Start-Sleep -Seconds 8
if (-not (Get-Process QBTranslator -ErrorAction SilentlyContinue)) { throw "Application did not start" }
if (Get-RunValue) { throw "Autostart was enabled without asking" }
Start-Process $exe -ArgumentList "--quit" -Wait
for ($i = 0; $i -lt 20 -and (Get-Process QBTranslator -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 500 }
if (Get-Process QBTranslator -ErrorAction SilentlyContinue) { throw "Application did not quit" }
Write-Host "first start: OK"

# With the setting on, the entry must be created and then removed by the uninstaller.
New-Item -ItemType Directory -Force $env:QB_DATA_DIR | Out-Null
[IO.File]::WriteAllText((Join-Path $env:QB_DATA_DIR "config.json"), '{"autostart": true}')
Start-Process $exe -ArgumentList "--background"
Start-Sleep -Seconds 8
if (-not (Get-Process QBTranslator -ErrorAction SilentlyContinue)) { throw "Application did not stay in the background" }
if (-not (Get-RunValue)) { throw "Autostart entry was not created" }
Write-Host "background and autostart: OK"

Start-Process (Join-Path $Target "unins000.exe") -Wait -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"
for ($i = 0; $i -lt 20 -and (Test-Path $exe); $i++) { Start-Sleep -Milliseconds 500 }
if (Get-Process QBTranslator -ErrorAction SilentlyContinue) { throw "Application is still running after uninstall" }
if (Test-Path $exe) { throw "Files were left behind after uninstall" }
if (Get-RunValue) { throw "Autostart entry was left behind after uninstall" }
Write-Host "uninstall: OK"

Remove-Item -Recurse -Force $Work -ErrorAction SilentlyContinue
