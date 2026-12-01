# Wait for MuMu nx_main self-update to finish, then launch instance 1,
# wait for Android boot, install SAplay 1.3.0, grant all-files access, probe.
$ErrorActionPreference = 'Continue'
$mm  = 'E:\Program Files\Netease\MuMu Player 12\nx_main\MuMuManager.exe'
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
Write-Output '[1] wait for MuMu setup processes to exit (max 5 min)'
for ($i = 0; $i -lt 60; $i++) {
    $p = Get-Process | Where-Object { $_.Name -match 'MuMu-setup' }
    if (-not $p) { break }
    Start-Sleep -Seconds 5
}
Write-Output ('setup still running: ' + [bool](Get-Process | Where-Object { $_.Name -match 'MuMu-setup' }))
Start-Sleep -Seconds 5
Write-Output '[2] launch instance 1'
& $mm control -v 1 launch 2>&1 | Out-String
Write-Output '[3] read adb port from vm_config'
$cfg = Get-Content 'E:\Program Files\Netease\MuMu Player 12\vms\MuMuPlayer-15.0-1\configs\vm_config.json' -Raw | ConvertFrom-Json
$port = $cfg.adb.host_port
if (-not $port) { $port = 16416 }
Write-Output ("adb port: " + $port)
$s = "127.0.0.1:$port"
Write-Output '[4] wait for boot (max 4 min)'
$booted = $false
for ($i = 0; $i -lt 80; $i++) {
    Start-Sleep -Seconds 3
    & $adb connect $s 2>&1 | Out-Null
    $b = (& $adb -s $s shell getprop sys.boot_completed 2>&1 | Out-String).Trim()
    if ($b -eq '1') { $booted = $true; break }
}
Write-Output ("booted: " + $booted)
if ($booted) {
    Write-Output '--- props ---'
    & $adb -s $s shell 'getprop ro.build.version.sdk; getprop ro.product.cpu.abilist; which unzip; id' 2>&1
    Write-Output '--- install SAplay ---'
    & $adb -s $s install -r 'E:\Games\宝可梦SA2.3\SAplay\SAplay1-3-0.apk' 2>&1
    Write-Output '--- grant all-files ---'
    & $adb -s $s shell 'appops set com.saplay.rpgm MANAGE_EXTERNAL_STORAGE allow; appops get com.saplay.rpgm MANAGE_EXTERNAL_STORAGE' 2>&1
    Write-Output '--- storage ---'
    & $adb -s $s shell 'df -h /storage/emulated/0' 2>&1
}
Write-Output 'MUMU RELAUNCH DONE'
