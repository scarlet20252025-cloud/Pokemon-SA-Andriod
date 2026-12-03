# auto-menu-timing.ps1 - measure the pbStartScene (load-menu build) cost on a real device.
#
# One run:
#   force-stop -> am start DeployActivity -> settle on the title (~25s)
#   -> long-press the virtual confirm key (swipe-hold) up to 3 times, a few seconds apart
#   -> the instrumented data pack appends one line "pbStartScene <ms>ms" to
#      files/game/pksa_timing.log when the load menu opens
#   -> read that file through `run-as` and print the milliseconds
#
# Usage:
#   .\tools\auto-menu-timing.ps1 -Serial 6e870b85 -Runs 1 -TimeoutSec 60
#
# Exit code 0 = at least one fresh pbStartScene line was read; 1 = failure.
# -TimeoutSec bounds the press/probe phase; -DeployWaitSec covers the first-run
# "deploying game data" window that a fresh install shows for 1-2 minutes.
# The last output line is always one of:
#   RESULT pbStartScene=<ms>
#   RESULT FAIL reason=<why>
#
# This script does not install or build anything; it only runs the installed app
# and reads its log. Source is ASCII-only on purpose: PowerShell 5.1 reads a
# BOM-less UTF-8 file as ANSI and would mangle any CJK text.

param(
    [string]$Serial = '6e870b85',
    [int]$Runs = 1,
    [int]$TimeoutSec = 60,
    [int]$TitleWaitSec = 25,
    [int]$MaxPresses = 3,
    [int]$PressGapSec = 4,
    [int]$DeployWaitSec = 180
)

# Keep going on native stderr: PS 5.1 turns `adb ... 2>$null` into a
# terminating NativeCommandError under 'Stop', which would kill the run
# before a clean RESULT FAIL line could be printed.
$ErrorActionPreference = 'Continue'

$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$Pkg = 'com.saplay.rpgm'
$Act = 'com.saplay.rpgm/.DeployActivity'
$TimingRel = 'files/game/pksa_timing.log'

# Virtual confirm key centre on the 2400x1080 panel. fd mode swallows keyevents,
# so a long swipe-hold is the only reliable confirm.
$ConfirmX = 1900
$ConfirmY = 1025
# Dialog buttons seen on this vivo device.
$GateX = 540
$GateY = 2207
$NotifyX = 1170
$NotifyY = 660


function Fail([string]$reason) {
    Write-Output ('RESULT FAIL reason=' + $reason)
    exit 1
}

function Invoke-AdbShell([string]$cmd) {
    # One adb shell command. Returns stdout+stderr as one newline-joined string:
    # returning an array here would be re-wrapped by @(...) at the call site and
    # stringify to "System.Object[]" (that bug made the first version report
    # package_not_installed while `pm path` was fine).
    $out = & $adb -s $Serial shell $cmd 2>&1
    $lines = @()
    foreach ($o in @($out)) {
        if ($o -is [System.Management.Automation.ErrorRecord]) {
            $lines += [string]$o.Exception.Message
        } elseif ($null -ne $o) {
            $lines += [string]$o
        }
    }
    return ($lines -join "`n")
}

function Get-TimingValues {
    # Returns every pbStartScene value in the timing log, oldest first.
    # Callers wrap it in @(...) so an empty log yields an empty array.
    $raw = Invoke-AdbShell ('run-as ' + $Pkg + ' cat ' + $TimingRel)
    $vals = @()
    foreach ($l in ($raw -split "`n")) {
        if ($l -match 'pbStartScene\s+([0-9]+)ms') {
            $vals += [int]$Matches[1]
        }
    }
    return $vals
}

function Get-Focus {
    $w = Invoke-AdbShell 'dumpsys window | grep mCurrentFocus'
    if (-not $w) { return '' }
    return $w
}

function Clear-BlockingDialog {
    # First install / reinstall leaves a notification-permission prompt and the
    # vivo install gate behind. Both steal focus and block the title screen.
    $f = Get-Focus
    if ($f -match 'PackageIntercept') {
        Write-Output ('  dialog: vivo install gate -> tap ' + $GateX + ',' + $GateY)
        & $adb -s $Serial shell input tap $GateX $GateY 2>$null | Out-Null
        Start-Sleep -Seconds 1
        return
    }
    if ($f -match 'systemui|PermissionController') {
        Write-Output ('  dialog: system prompt -> tap ' + $NotifyX + ',' + $NotifyY)
        & $adb -s $Serial shell input tap $NotifyX $NotifyY 2>$null | Out-Null
        Start-Sleep -Seconds 1
    }
}

function Wait-Poll([int]$seconds) {
    # Sleep, but keep clearing dialogs and never run past the deadline slice.
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) {
        Clear-BlockingDialog
        $left = ($end - (Get-Date)).TotalSeconds
        if ($left -le 0) { break }
        $chunk = [int][Math]::Ceiling([Math]::Min(2, $left))
        if ($chunk -lt 1) { $chunk = 1 }
        Start-Sleep -Seconds $chunk
    }
}


# ---------- preflight ----------
if (-not (Test-Path $adb)) { Fail 'adb_not_found' }
if ($Runs -lt 1) { Fail 'runs_must_be_at_least_1' }

$state = (& $adb -s $Serial get-state 2>$null | Select-Object -First 1)
if ([string]$state -ne 'device') { Fail ('device_not_online:' + [string]$state) }

$pmPath = Invoke-AdbShell ('pm path ' + $Pkg)
if ($pmPath -notmatch 'package:') { Fail ('package_not_installed:' + $Pkg) }

# The timing log is read through run-as, which only works on a debuggable build.
# Failing here beats a confusing empty baseline + timeout later.
$idProbe = Invoke-AdbShell ('run-as ' + $Pkg + ' id')
if ($idProbe -notmatch 'uid=') {
    Write-Output ('  probe: ' + $idProbe)
    if ($idProbe -match 'not debuggable') { Fail 'run_as_unavailable:package_not_debuggable' }
    Fail 'run_as_unavailable'
}

$titleWait = $TitleWaitSec
if ($titleWait -ge $TimeoutSec) {
    $titleWait = [Math]::Max(5, $TimeoutSec - 10)
    Write-Output ('  titleWait clamped to ' + $titleWait + 's (must stay under the timeout)')
}

$vcLine = (& $adb -s $Serial shell ('dumpsys package ' + $Pkg + ' | grep versionCode') 2>$null | Select-Object -First 1)
Write-Output ('device=' + $Serial + ' pkg=' + $Pkg)
if ($vcLine) { Write-Output ('  ' + ([string]$vcLine).Trim()) }
Write-Output ('plan: runs=' + $Runs + ' timeout=' + $TimeoutSec + 's titleWait=' + $titleWait + 's maxPresses=' + $MaxPresses)


# ---------- runs ----------
$lastMs = 0

for ($run = 1; $run -le $Runs; $run++) {
    Write-Output ('--- run ' + $run + '/' + $Runs + ' ---')

    $baseVals = @(Get-TimingValues)
    $baseCount = [int]$baseVals.Count
    Write-Output ('  baseline: ' + $baseCount + ' pbStartScene line(s) in ' + $TimingRel)

    & $adb -s $Serial shell am force-stop $Pkg 2>$null | Out-Null
    Start-Sleep -Seconds 1

    $t0 = Get-Date
    & $adb -s $Serial shell am start -n $Act 2>$null | Out-Null

    # Wait for the app window to take focus, clearing any permission prompt on the way.
    # A fresh install first shows a "deploying game data" window that has no package
    # name and can run for 1-2 minutes; that phase gets its own budget so a reinstall
    # does not blow the whole probe timeout.
    $upDeadline = $t0.AddSeconds($titleWait)
    $appUp = $false
    while ((Get-Date) -lt $upDeadline) {
        $f = Get-Focus
        if ($f -match 'com\.saplay\.rpgm') { $appUp = $true; break }
        Clear-BlockingDialog
        Start-Sleep -Milliseconds 800
    }
    if (-not $appUp) {
        Write-Output ('  app window not up yet; waiting for first-run data deploy (up to ' + $DeployWaitSec + 's)')
        $deployDeadline = (Get-Date).AddSeconds($DeployWaitSec)
        while ((Get-Date) -lt $deployDeadline) {
            $f = Get-Focus
            if ($f -match 'com\.saplay\.rpgm') { $appUp = $true; break }
            Clear-BlockingDialog
            Start-Sleep -Seconds 2
        }
        if ($appUp) { Write-Output '  data deploy finished' }
        else { Write-Output '  warn: no app window after deploy wait (probing anyway)' }
    }

    # Cold start needs ~25s before the title is interactive. Anchor this window to
    # "now", so a long first-run deploy does not consume the title budget.
    Write-Output ('  settling ' + $titleWait + 's for the title screen')
    Wait-Poll $titleWait

    # The probe budget starts here, not at app launch.
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    $presses = 0
    $hitVals = $null

    # Each press either advances title -> load menu or (if the first press only got
    # past the title) does it on the next try. Stop as soon as a fresh line appears:
    # pressing again after the menu is open would walk back out of it.
    while ($presses -lt $MaxPresses -and (Get-Date) -lt $deadline) {
        $presses++
        Write-Output ('  long-press confirm #' + $presses + ' at ' + $ConfirmX + ',' + $ConfirmY)
        & $adb -s $Serial shell input swipe $ConfirmX $ConfirmY $ConfirmX $ConfirmY 800 2>$null | Out-Null

        $gap = $PressGapSec
        if ($presses -ge $MaxPresses) { $gap = $PressGapSec + 1 }
        $gapEnd = (Get-Date).AddSeconds($gap)
        while ((Get-Date) -lt $gapEnd -and (Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 500
            $f = Get-Focus
            if ($f -match 'PackageIntercept|systemui') { Clear-BlockingDialog }
        }

        $cur = @(Get-TimingValues)
        if ([int]$cur.Count -gt $baseCount) {
            $hitVals = $cur
            break
        }
        Write-Output '  no new timing line yet'
    }

    if ($null -eq $hitVals) {
        Write-Output ('  FAIL: no new pbStartScene line after ' + $presses + ' press(es)')
        Write-Output ('  focus: ' + (Get-Focus))
        $tail = @(Get-TimingValues)
        if ([int]$tail.Count -gt 0) {
            Write-Output ('  last known line: pbStartScene ' + $tail[$tail.Count - 1] + 'ms')
        }
        Fail ('no_new_timing_line run=' + $run + ' presses=' + $presses)
    }

    $vals = @($hitVals)
    $from = [Math]::Max(0, $vals.Count - 3)
    Write-Output ('  pbStartScene lines (last ' + ($vals.Count - $from) + ' of ' + $vals.Count + '):')
    for ($i = $from; $i -lt $vals.Count; $i++) {
        Write-Output ('    ' + ($i + 1) + ': ' + $vals[$i] + 'ms')
    }
    $lastMs = [int]$vals[$vals.Count - 1]
    Write-Output ('  run ' + $run + ' -> pbStartScene=' + $lastMs + 'ms')
}

Write-Output ('RESULT pbStartScene=' + $lastMs)
exit 0