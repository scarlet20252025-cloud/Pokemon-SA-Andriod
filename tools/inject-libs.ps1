# inject-libs.ps1 - add native libs to an already-built APK without a full rebuild.
# Usage: .\inject-libs.ps1 -Apk work\PKSA-deploy-plain.apk -LibDir work\extra-libs -Out work\PKSA-deploy-plain-midi.apk
# LibDir must contain lib/<abi>/... ; files are added as-is (name = SONAME for dlopen-by-name).
#
# After signing, the output is checked with tools/verify_apk_zipasset.py: a new
# shell (classes2.dex contains ZIPFD) paired with an old libmkxp-z.so would
# boot into "Unable to open Data/Scripts.rxdata" (docs/12 §10). Use
# -SkipVerify only for deliberate legacy experiments.
param(
    [Parameter(Mandatory=$true)][string]$Apk,
    [Parameter(Mandatory=$true)][string]$LibDir,
    [Parameter(Mandatory=$true)][string]$Out,
    [switch]$SkipVerify
)
$repo = 'E:\Games\Pokemon-SA-Andriod'
$bt = 'E:\Android\Sdk\build-tools\35.0.0'
if (-not (Test-Path $Apk)) { throw "input APK not found: $Apk" }
if (-not (Test-Path (Join-Path $LibDir 'lib'))) { throw "LibDir has no lib/: $LibDir" }
if (-not (Test-Path "$repo\work\pksa.keystore")) { throw "signing keystore missing: $repo\work\pksa.keystore (run build-standalone.ps1 once)" }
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
if (-not $SkipVerify) {
    Write-Output '[4] verify shell/engine contract (docs/12)'
    & python "$repo\tools\verify_apk_zipasset.py" $Out
    if ($LASTEXITCODE -ne 0) {
        throw "APK shell/engine contract mismatch: do NOT install this $Out. See the report above (or pass -SkipVerify for a deliberate legacy build)."
    }
}
Write-Output ('DONE: ' + $Out + ' (' + [math]::Round((Get-Item $Out).Length/1MB,1) + ' MB)')