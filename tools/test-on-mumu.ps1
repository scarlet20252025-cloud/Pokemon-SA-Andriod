# Install a PKSA/SAplay APK on MuMu and capture evidence. ASCII-only.
#   -Apk <path>      APK to install (uninstalls previous com.saplay.rpgm first: signature differs)
#   -Activity <name> activity to start (MainActivity for SAplay/direct, DeployActivity for deploy)
#   -WaitSec <n>     seconds to wait before screencap (deploy first-run extraction needs 240+)
#   -Shot <path>     output png
param(
    [Parameter(Mandatory=$true)][string]$Apk,
    [string]$Activity = 'MainActivity',
    [int]$WaitSec = 60,
    [string]$Shot = 'E:\Games\Pokemon-SA-Andriod\work\shot.png',
    [string]$Serial = '127.0.0.1:16416'
)
$ErrorActionPreference = 'Continue'
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$s = $Serial
if ($s -match ':') { & $adb connect $s 2>&1 | Out-Null }
Write-Output '[1] uninstall previous'
& $adb -s $s uninstall com.saplay.rpgm 2>&1
Write-Output '[2] install'
& $adb -s $s install -r $Apk 2>&1 | Select-Object -Last 2
if ($LASTEXITCODE -ne 0) { throw 'install failed' }
Write-Output '[3] grant + launch'
& $adb -s $s shell 'appops set com.saplay.rpgm MANAGE_EXTERNAL_STORAGE allow' 2>&1
& $adb -s $s shell "am force-stop com.saplay.rpgm; am start -n com.saplay.rpgm/.$Activity" 2>&1
Write-Output ('[4] wait ' + $WaitSec + 's')
Start-Sleep -Seconds $WaitSec
Write-Output '[5] screencap'
& $adb -s $s shell 'screencap -p /data/local/tmp/shot.png' 2>&1
& $adb -s $s pull /data/local/tmp/shot.png $Shot 2>&1 | Select-Object -Last 1
Write-Output '[6] logcat tail'
& $adb -s $s shell 'logcat -d -t 800' 2>&1 | Select-String -Pattern 'mkxp|saplay|ppguard|PKSA-Deploy|FATAL|AndroidRuntime|SDL|RGSS|Ruby|printFPS' | Select-Object -Last 40 | ForEach-Object { $_.Line }
Write-Output 'TEST DONE'
