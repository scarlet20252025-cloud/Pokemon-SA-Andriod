# measure-boot-real.ps1 - wall time to title screen on logcat-restricted devices.
# Usage: .\measure-boot-real.ps1 -Serial 6e870b85 -Ref work\shot-real-plain.png -Label real-plain-hot-1
# Polls screencap and compares against a known-good title reference (imgdiff.py MAD).
# ASCII-only source (PS 5.1 ANSI pitfall).
param(
    [string]$Serial = '6e870b85',
    [string]$Activity = 'DeployActivity',
    [Parameter(Mandatory=$true)][string]$Ref,
    [Parameter(Mandatory=$true)][string]$Label,
    [int]$TimeoutSec = 180,
    [double]$MadMax = 8.0,
    [string]$Crop = ''
)
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$py = 'python'
$cur = 'E:\Games\Pokemon-SA-Andriod\work\mb-cur.png'
& $adb -s $Serial shell input keyevent KEYCODE_WAKEUP | Out-Null
& $adb -s $Serial shell am force-stop com.saplay.rpgm | Out-Null
Start-Sleep -Seconds 2
$t0 = Get-Date
& $adb -s $Serial shell am start -n "com.saplay.rpgm/.$Activity" | Out-Null
$deadline = $t0.AddSeconds($TimeoutSec)
$mad = 999.0
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 2
    & $adb -s $Serial shell screencap -p /data/local/tmp/mb.png 2>$null | Out-Null
    & $adb -s $Serial pull /data/local/tmp/mb.png $cur 2>$null | Out-Null
    if (Test-Path $cur) {
        $mad = [double](& $py 'E:\Games\Pokemon-SA-Andriod\tools\imgdiff.py' $cur $Ref $Crop 2>$null)
        if ($mad -le $MadMax) { break }
    }
}
$wall = ((Get-Date) - $t0).TotalSeconds
if ($mad -le $MadMax) {
    Write-Output ("{0}: wall-to-title={1:N1}s (mad={2:N1})" -f $Label, $wall, $mad)
} else {
    Write-Output ("{0}: TIMEOUT not-title (mad={1:N1})" -f $Label, $mad)
    exit 1
}