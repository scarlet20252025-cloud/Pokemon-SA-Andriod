# real-ingame-chain.ps1 - restart app, capture first-boot misalignment, then
# navigate title -> menu -> new game -> in-game, and measure FPS (idle + walk).
# Touch overlay is a virtual KEY pad (game is not touch-UI): only key buttons work.
# ASCII-only source (PS 5.1 ANSI pitfall).
param(
    [string]$Serial = '6e870b85',
    [string]$Tag = 'b6',
    [string]$Activity = 'DeployActivity'
)
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$root = 'E:\Games\Pokemon-SA-Andriod'
function Shot([string]$name) {
    & $adb -s $Serial shell screencap -p /data/local/tmp/c.png 2>$null | Out-Null
    & $adb -s $Serial pull /data/local/tmp/c.png "$root\work\$name.png" 2>$null | Out-Null
}
function Key([int]$x, [int]$y) { & $adb -s $Serial shell input tap $x $y | Out-Null }
# virtual key pad coords (2340x1080 landscape): confirm Z / cancel X / dpad
$CONF = @(1930, 965); $DOWN = @(310, 985); $UP = @(310, 715)

& $adb -s $Serial shell input keyevent KEYCODE_WAKEUP | Out-Null
& $adb -s $Serial shell am force-stop com.saplay.rpgm | Out-Null
Start-Sleep -Seconds 2
$t0 = Get-Date
& $adb -s $Serial shell am start -n "com.saplay.rpgm/.$Activity" | Out-Null
Start-Sleep -Seconds 30
Shot "misalign-$Tag"
Write-Output ("misalign shot at {0:N1}s after start" -f ((Get-Date) - $t0).TotalSeconds)

# title -> menu
Key $CONF[0] $CONF[1]; Start-Sleep -Seconds 3
# menu cursor: autosave box is item 0; new game is item 1 -> one DOWN then confirm
Key $DOWN[0] $DOWN[1]; Start-Sleep -Seconds 1
Key $CONF[0] $CONF[1]; Start-Sleep -Seconds 8
Shot "newgame-$Tag"
# advance intro / naming dialogs with confirm presses
for ($i = 0; $i -lt 10; $i++) { Key $CONF[0] $CONF[1]; Start-Sleep -Seconds 2 }
Shot "ingame-$Tag"

# walk FPS: measure job concurrent with a 12s DOWN hold
$mj = Start-Job -ScriptBlock {
    param($r, $s) & "$r\tools\measure-fps.ps1" -Serial $s -Label "$using:Tag-ingame-walk" -Seconds 14
} -ArgumentList $root, $Serial
Start-Sleep -Seconds 2
& $adb -s $Serial shell input motionevent DOWN $DOWN[0] $DOWN[1] | Out-Null
Start-Sleep -Seconds 12
& $adb -s $Serial shell input motionevent UP $DOWN[0] $DOWN[1] | Out-Null
Wait-Job $mj | Out-Null
Receive-Job $mj
Remove-Job $mj -Force
# idle FPS
& "$root\tools\measure-fps.ps1" -Serial $Serial -Label "$Tag-ingame-idle2" -Seconds 15
Shot "ingame-end-$Tag"
Write-Output 'INGAME CHAIN DONE'