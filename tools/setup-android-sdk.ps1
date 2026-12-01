# Setup Android SDK cmdline-tools + platform-tools + platform + build-tools on E:
# ASCII-only on purpose (PS 5.1 BOM issues). Run with pwsh/powershell, background.
$ErrorActionPreference = 'Stop'
$root = 'E:\Android\Sdk'
Write-Output "[1/5] prepare dirs"
New-Item -ItemType Directory -Force -Path $root | Out-Null
New-Item -ItemType Directory -Force -Path 'E:\Android' | Out-Null

$zip = 'E:\Android\cmdline-tools.zip'
if (-not (Test-Path $zip)) {
    Write-Output "[2/5] download cmdline-tools"
    curl.exe -L --retry 2 --max-time 900 -o $zip 'https://dl.google.com/android/repository/commandlinetools-win-11076708_latest.zip'
    if ($LASTEXITCODE -ne 0) { throw "download failed: $LASTEXITCODE" }
} else { Write-Output "[2/5] zip already present, skip download" }

Write-Output "[3/5] expand to cmdline-tools\latest"
$tmp = 'E:\Android\ct-tmp'
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
Expand-Archive -Path $zip -DestinationPath $tmp -Force
New-Item -ItemType Directory -Force -Path "$root\cmdline-tools" | Out-Null
if (Test-Path "$root\cmdline-tools\latest") { Remove-Item "$root\cmdline-tools\latest" -Recurse -Force }
Move-Item "$tmp\cmdline-tools" "$root\cmdline-tools\latest" -Force

$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21'
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
$sdk = "$root\cmdline-tools\latest\bin\sdkmanager.bat"

Write-Output "[4/5] accept licenses"
(1..30 | ForEach-Object { 'y' }) | & $sdk --sdk_root=$root --licenses 2>&1 | Select-Object -Last 3

Write-Output "[5/5] install platform-tools / android-35 / build-tools 35.0.0"
& $sdk --sdk_root=$root 'platform-tools' 'platforms;android-35' 'build-tools;35.0.0' 2>&1 | ForEach-Object { "$_" } | Select-Object -Last 30
Write-Output 'SDK SETUP DONE'
