# test-chain2.ps1 - final acceptance: MIDI load + boot timing for the three deliverables.
# ASCII-only source (PS 5.1 ANSI pitfall); CJK matched via runtime char codes.
$ErrorActionPreference = 'Continue'
$repo = 'E:\Games\Pokemon-SA-Andriod'
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$s = '127.0.0.1:16416'
$failWord = -join [char[]]@(0x5931, 0x8D25)   # shibai
$loadWord = -join [char[]]@(0x8F7D, 0x5165)   # zairu (load)

function Check($label) {
    $log = & $adb -s $s logcat -d -t 600 2>$null
    $bad = $log | Select-String -Pattern ('FATAL EXCEPTION|AndroidRuntime.*Process: com.saplay.rpgm|deploy failed|' + $failWord)
    if ($bad) {
        Write-Output "CHECK FAIL at $label :"
        $bad | Select-Object -First 5 | ForEach-Object { Write-Output $_.Line }
        exit 1
    }
    $midi = $log | Select-String -Pattern 'Failed to load libfluidsynth'
    if ($midi) { Write-Output "MIDI STILL DISABLED at $label" } else { Write-Output "MIDI loaded ok: $label" }
    $cache = $log | Select-String -Pattern 'pathCache' | Select-Object -Last 1
    if ($cache) { Write-Output $cache.Line }
    Write-Output "check ok: $label"
}

Write-Output '=== final 1: plain + fluidsynth preload ==='
& "$repo\tools\test-on-mumu.ps1" -Apk "$repo\work\PKSA-deploy-plain.apk" -Activity DeployActivity -WaitSec 240 -Shot "$repo\work\shot-final-plain.png"
Check 'plain'
& "$repo\tools\measure-boot.ps1" -Label plain-hot

Write-Output '=== final 2: plain + self-built engine + fluidsynth ==='
& "$repo\tools\inject-libs.ps1" -Apk "$repo\work\PKSA-deploy-plain.apk" -LibDir "$repo\work\engine-lib2" -Out "$repo\work\PKSA-deploy-plain-b.apk"
& "$repo\tools\test-on-mumu.ps1" -Apk "$repo\work\PKSA-deploy-plain-b.apk" -Activity DeployActivity -WaitSec 240 -Shot "$repo\work\shot-final-plain-b.png"
Check 'plain-b'
& "$repo\tools\measure-boot.ps1" -Label plain-b-hot

Write-Output '=== final 3: encrypted + fluidsynth (protection intact) ==='
& "$repo\tools\test-on-mumu.ps1" -Apk "$repo\work\PKSA-deploy.apk" -Activity DeployActivity -WaitSec 240 -Shot "$repo\work\shot-final-enc.png"
Check 'enc'
& $adb -s $s root | Out-Null
Start-Sleep -Seconds 3
& $adb -s $s shell 'find /data/data/com.saplay.rpgm/files/game -type f | wc -l'
& "$repo\tools\measure-boot.ps1" -Label enc-hot
Write-Output 'CHAIN2 DONE'
