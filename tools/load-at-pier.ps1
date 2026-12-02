# load-at-pier.ps1 - relaunch, load the MANUAL save (存档1 = bridge side) and
# screenshot, so data variants can be checked without walking.
# ASCII-only source (PS 5.1 ANSI pitfall).
param(
    [string]$Serial = '6e870b85',
    [string]$Tag = 'now',
    [int]$BootWait = 26,
    [int]$LoadWait = 14
)
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$root = 'E:\Games\Pokemon-SA-Andriod'
$shot = Join-Path $root "work\shots\pier-$Tag.png"

& $adb -s $Serial shell am force-stop com.saplay.rpgm | Out-Null
& $adb -s $Serial shell input keyevent KEYCODE_WAKEUP | Out-Null
& $adb -s $Serial shell am start -n com.saplay.rpgm/.DeployActivity | Out-Null
Start-Sleep -Seconds $BootWait
& $adb -s $Serial shell input tap 1930 965 | Out-Null   # confirm -> save menu
Start-Sleep -Seconds 3
& $adb -s $Serial shell input tap 513 160 | Out-Null    # left arrow: 自动存档1 -> 存档1
Start-Sleep -Seconds 2
& $adb -s $Serial shell input tap 1930 965 | Out-Null   # load 存档1
Start-Sleep -Seconds $LoadWait
& $adb -s $Serial shell screencap -p /data/local/tmp/pier.png | Out-Null
& $adb -s $Serial pull /data/local/tmp/pier.png $shot | Out-Null
Write-Output "shot: $shot"