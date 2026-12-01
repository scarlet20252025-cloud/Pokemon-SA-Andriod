# inject-libs.ps1 - add native libs to an already-built APK without a full rebuild.
# Usage: .\inject-libs.ps1 -Apk work\PKSA-deploy-plain.apk -LibDir work\extra-libs -Out work\PKSA-deploy-plain-midi.apk
# LibDir must contain lib/<abi>/... ; files are added as-is (name = SONAME for dlopen-by-name).
param(
    [Parameter(Mandatory=$true)][string]$Apk,
    [Parameter(Mandatory=$true)][string]$LibDir,
    [Parameter(Mandatory=$true)][string]$Out
)
$repo = 'E:\Games\Pokemon-SA-Andriod'
$bt = 'E:\Android\Sdk\build-tools\35.0.0'
$nlib = @(Get-ChildItem (Join-Path $LibDir 'lib') -Recurse -File -ErrorAction SilentlyContinue).Count
if ($nlib -eq 0) { throw "LibDir has no lib/<abi> files: $LibDir (refusing to emit a fake engine-swapped APK)" }
$tmp = "$repo\work\inject-tmp.apk"
$aligned = "$repo\work\inject-aligned.apk"
Copy-Item $Apk $tmp -Force
Write-Output '[1] jar --update (single consistent zip writer)'
& jar --update --file $tmp -C $LibDir lib
if ($LASTEXITCODE -ne 0) { throw 'jar update failed' }
Write-Output '[2] zipalign'
& "$bt\zipalign.exe" -f 4 $tmp $aligned
if ($LASTEXITCODE -ne 0) { throw 'zipalign failed' }
Write-Output '[3] sign'
& "$bt\apksigner.bat" sign --ks "$repo\work\pksa.keystore" --ks-pass pass:pksa123 --key-pass pass:pksa123 --out $Out $aligned
if ($LASTEXITCODE -ne 0) { throw 'apksigner failed' }
Write-Output ('DONE: ' + $Out + ' (' + [math]::Round((Get-Item $Out).Length/1MB,1) + ' MB)')
