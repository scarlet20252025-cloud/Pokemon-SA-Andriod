# apply-variant.ps1 - push the current override file, relaunch the game and
# grab a screenshot. Fast iteration loop (~40s), no APK rebuild/reinstall.
# ASCII-only source (PS 5.1 ANSI pitfall).
param(
    [string]$Serial = '6e870b85',
    [string]$Tag = 'v',
    [int]$BootWait = 26,
    [switch]$LoadSave
)
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$root = 'E:\Games\Pokemon-SA-Andriod'
$src = Join-Path $root 'work\ovr\Data\Map033.rxdata'

& $adb -s $Serial shell 'mkdir -p /sdcard/PKSA-dev/overrides/Data' | Out-Null
& $adb -s $Serial push $src '/sdcard/PKSA-dev/overrides/Data/Map033.rxdata' | Out-Null
& $adb -s $Serial shell am force-stop com.saplay.rpgm | Out-Null
& $adb -s $Serial shell input keyevent KEYCODE_WAKEUP | Out-Null
& $adb -s $Serial shell am start -n com.saplay.rpgm/.DeployActivity | Out-Null
Start-Sleep -Seconds $BootWait
if ($LoadSave) {
    & $adb -s $Serial shell input tap 1930 965 | Out-Null   # confirm -> menu
    Start-Sleep -Seconds 2
    & $adb -s $Serial shell input tap 1930 965 | Out-Null   # load autosave
    Start-Sleep -Seconds 12
}
& $adb -s $Serial shell screencap -p /data/local/tmp/var.png | Out-Null
& $adb -s $Serial pull /data/local/tmp/var.png "$root\work\shots\var-$Tag.png" | Out-Null
Write-Output "shot: work\shots\var-$Tag.png"