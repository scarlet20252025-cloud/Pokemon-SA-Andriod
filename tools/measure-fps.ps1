# measure-fps.ps1 - rendered FPS of the game layer via SurfaceFlinger present timestamps.
# Works on production devices (no root): dumpsys SurfaceFlinger --latency <layer>.
# Usage: .\measure-fps.ps1 -Serial 6e870b85 -Label title-idle -Seconds 20
# ASCII-only source (PS 5.1 ANSI pitfall).
param(
    [string]$Serial = '6e870b85',
    [string]$Label = 'fps',
    [int]$Seconds = 20,
    [string]$LayerMatch = 'saplay'
)
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
$list = & $adb -s $Serial shell dumpsys SurfaceFlinger --list 2>$null
$layer = $list | Where-Object { $_ -match '^SurfaceView - .*' -and $_ -match $LayerMatch } | Select-Object -First 1
if (-not $layer) {
    $layer = $list | Where-Object { $_ -match $LayerMatch -and $_ -match 'MainActivity#0$' -and $_ -notmatch 'ActivityRecord|Background|Bounds' } | Select-Object -First 1
}
if (-not $layer) {
    Write-Output ("{0}: NO LAYER (list: {1})" -f $Label, (($list | Select-Object -First 6) -join ' | '))
    exit 1
}
$layer = $layer.Trim()
$ts = @{}
$deadline = (Get-Date).AddSeconds($Seconds)
while ((Get-Date) -lt $deadline) {
    $raw = & $adb -s $Serial shell dumpsys SurfaceFlinger --latency "'$layer'" 2>$null
    foreach ($line in $raw) {
        $parts = $line -split "\s+" | Where-Object { $_ -ne '' }
        if ($parts.Count -ge 2) {
            $v = 0L
            if ([long]::TryParse($parts[1], [ref]$v) -and $v -gt 0 -and $v -lt 9223372036854775807) {
                $ts[$v] = 1
            }
        }
    }
    Start-Sleep -Seconds 2
}
$keys = $ts.Keys | Sort-Object
if ($keys.Count -lt 8) {
    Write-Output ("{0}: TOO FEW FRAMES ({1}) layer={2}" -f $Label, $keys.Count, $layer)
    exit 1
}
$span = ($keys[-1] - $keys[0]) / 1e9
$fps = ($keys.Count - 1) / $span
$jank = 0; $maxgap = 0.0
for ($i = 1; $i -lt $keys.Count; $i++) {
    $gap = ($keys[$i] - $keys[$i - 1]) / 1e6
    if ($gap -gt $maxgap) { $maxgap = $gap }
    if ($gap -gt 33.4) { $jank++ }
}
Write-Output ("{0}: fps={1:N1} frames={2} span={3:N1}s jank>33ms={4} maxgap={5:N0}ms layer={6}" -f $Label, $fps, $keys.Count, $span, $jank, $maxgap, $layer)