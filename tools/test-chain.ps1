# test-chain.ps1 - unattended MuMu acceptance chain for the three deliverable variants.
# Each stage: install+launch+wait+screenshot, then hot-boot measurement, then a crash guard.
# Aborts on FATAL/AndroidRuntime crash or deploy failure so a broken stage does not waste the rest.
$ErrorActionPreference = 'Continue'
$repo = 'E:\Games\Pokemon-SA-Andriod'
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$s = '127.0.0.1:16416'

function Guard($label) {
    $p1 = -join [char[]]@(0x90E8, 0x7F72, 0x4E0D, 0x5B8C, 0x6574)
    $p2 = -join [char[]]@(0x89E3, 0x7801, 0x635F, 0x574F)
    $bad = & $adb -s $s logcat -d -t 400 2>$null | Select-String -Pattern ('FATAL EXCEPTION|AndroidRuntime.*Process: com.saplay.rpgm|deploy failed|' + $p1 + '|' + $p2)
    if ($bad) {
        Write-Output "GUARD FAIL at $label :"
        $bad | Select-Object -First 6 | ForEach-Object { Write-Output $_.Line }
        exit 1
    }
    Write-Output "guard ok: $label"
}

Write-Output '=== stage 1: plain + fluidsynth (SAplay engine) ==='
& "$repo\tools\test-on-mumu.ps1" -Apk "$repo\work\PKSA-deploy-plain.apk" -Activity DeployActivity -WaitSec 300 -Shot "$repo\work\shot-plain.png"
Guard 'plain'
& "$repo\tools\measure-boot.ps1" -Label plain-ext4-hot

Write-Output '=== stage 2: plain + fluidsynth + self-built engine (2-so drop-in) ==='
& "$repo\tools\inject-libs.ps1" -Apk "$repo\work\PKSA-deploy-plain.apk" -LibDir "$repo\work\engine-lib2" -Out "$repo\work\PKSA-deploy-plain-b.apk"
& "$repo\tools\test-on-mumu.ps1" -Apk "$repo\work\PKSA-deploy-plain-b.apk" -Activity DeployActivity -WaitSec 300 -Shot "$repo\work\shot-plain-b.png"
Guard 'plain-b'
& "$repo\tools\measure-boot.ps1" -Label plain-b-ext4-hot

Write-Output '=== stage 3: encrypted + fluidsynth (SAplay engine, protection intact) ==='
& "$repo\tools\test-on-mumu.ps1" -Apk "$repo\work\PKSA-deploy.apk" -Activity DeployActivity -WaitSec 300 -Shot "$repo\work\shot-enc.png"
Guard 'encrypted'
& $adb -s $s root | Out-Null
Start-Sleep -Seconds 3
& $adb -s $s shell 'find /data/data/com.saplay.rpgm/files/game -type f | wc -l'
& "$repo\tools\measure-boot.ps1" -Label enc-ext4-hot
Write-Output 'CHAIN DONE'
