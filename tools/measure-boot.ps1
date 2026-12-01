# measure-boot.ps1 - cold/hot boot timing on MuMu via logcat epoch timestamps.
# Usage: .\measure-boot.ps1 -Activity DeployActivity -Label deploy-ext4-hot
# Requires: app already installed and (for deploy) data already extracted.
# ASCII-only source: PS 5.1 reads BOM-less UTF-8 as ANSI and would mangle CJK regexes.
param(
    [string]$Serial = '127.0.0.1:16416',
    [string]$Activity = 'DeployActivity',
    [string]$Label = 'boot',
    [int]$TimeoutSec = 180
)
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
& $adb -s $Serial shell am force-stop com.saplay.rpgm | Out-Null
Start-Sleep -Seconds 2
& $adb -s $Serial logcat -c | Out-Null
$t0epoch = [double](& $adb -s $Serial shell date +%s.%N)
& $adb -s $Serial shell am start -n "com.saplay.rpgm/.$Activity" | Out-Null
$sdl = $null; $cache = $null; $ruby = $null
$deadline = (Get-Date).AddSeconds($TimeoutSec)
while ((Get-Date) -lt $deadline -and (-not $ruby)) {
    Start-Sleep -Seconds 3
    $lines = & $adb -s $Serial logcat -d -v epoch -s SDL:V mkxp:D 2>$null
    foreach ($l in $lines) {
        if ($l -match '^\s*([\d.]+)\s+.*Running main function SDL_main') { if (-not $sdl) { $sdl = [double]$Matches[1] } }
        if ($l -match '^\s*([\d.]+)\s+.*pathCache') { if (-not $cache) { $cache = [double]$Matches[1] } }
        if ($l -match '^\s*([\d.]+)\s+.*SetPriorityClass') { if (-not $ruby) { $ruby = [double]$Matches[1] } }
    }
}
if (-not $sdl) { Write-Output "$Label : TIMEOUT (no SDL main)"; exit 1 }
# hot boot loads the cache (CJK verb built at runtime; source stays ASCII for PS 5.1)
$cacheMode = 'scan'
$loadWord = -join [char[]]@(0x8F7D, 0x5165)
$all = & $adb -s $Serial logcat -d -v epoch -s mkxp:D 2>$null
foreach ($l in $all) { if ($l -match ('pathCache:.*(' + $loadWord + '|load)')) { $cacheMode = 'load' } }
Write-Output ("{0}: pathCache({1})=+{2:N1}s ruby=+{3:N1}s wall={4:N1}s" -f $Label, $cacheMode, $(if ($cache) { $cache - $sdl } else { -1 }), $(if ($ruby) { $ruby - $sdl } else { -1 }), $(if ($ruby) { $ruby - $t0epoch } else { -1 }))
