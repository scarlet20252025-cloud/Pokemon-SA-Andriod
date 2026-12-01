# real-slim-verify.ps1 - install an APK on vivo with concurrent install-gate tap,
# then first-boot screenshot + E-level error log + in-game FPS chain.
# ASCII-only source (PS 5.1 ANSI pitfall).
param(
    [string]$Serial = '6e870b85',
    [Parameter(Mandatory=$true)][string]$Apk,
    [string]$Tag = 'slim'
)
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$root = 'E:\Games\Pokemon-SA-Andriod'
& $adb -s $Serial uninstall com.saplay.rpgm | Out-Null
$ij = Start-Job -ScriptBlock {
    param($a, $s, $p) & $a -s $s install -r $p
} -ArgumentList $adb, $Serial, $Apk
Start-Sleep -Seconds 20
# vivo "continue install" GUI gate blocks adb install; tap concurrently.
& $adb -s $Serial shell input keyevent KEYCODE_WAKEUP | Out-Null
& $adb -s $Serial shell input tap 540 2210 | Out-Null
Wait-Job $ij | Out-Null
Receive-Job $ij
Remove-Job $ij -Force
& $adb -s $Serial shell appops set com.saplay.rpgm MANAGE_EXTERNAL_STORAGE allow | Out-Null
& $adb -s $Serial logcat -c | Out-Null
& $adb -s $Serial shell am start -n com.saplay.rpgm/.DeployActivity | Out-Null
Start-Sleep -Seconds 100
& $adb -s $Serial shell input tap 540 1930 | Out-Null
Start-Sleep -Seconds 5
& $adb -s $Serial shell screencap -p /data/local/tmp/v.png | Out-Null
& $adb -s $Serial pull /data/local/tmp/v.png "$root\work\verify-$Tag.png" 2>$null | Out-Null
Write-Output '--- E-level errors (deploy/runtime) ---'
& $adb -s $Serial logcat -d -v time -s PKSA-Deploy:E AndroidRuntime:E 2>$null | Select-Object -Last 10
& "$root\tools\real-ingame-chain.ps1" -Serial $Serial -Tag $Tag
Write-Output 'SLIM VERIFY DONE'