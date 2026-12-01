# pull-save.ps1 - backup game saves from the app-private ext4 dir (MuMu: adb root works).
# Usage: .\pull-save.ps1 [-OutDir work\save-backup] [-Serial 127.0.0.1:16416]
param(
    [string]$OutDir = 'E:\Games\Pokemon-SA-Andriod\work\save-backup',
    [string]$Serial = '127.0.0.1:16416'
)
$adb = 'E:\Android\Sdk\platform-tools\adb.exe'
& $adb -s $Serial root | Out-Null
Start-Sleep -Seconds 3
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$dst = Join-Path $OutDir $stamp
New-Item -ItemType Directory -Force -Path $dst | Out-Null
& $adb -s $Serial pull /data/data/com.saplay.rpgm/files/game/Save $dst
Write-Output ("saved to " + $dst)
Get-ChildItem $dst -Recurse -File | Measure-Object Length -Sum | ForEach-Object { '{0} files, {1:N1} MB' -f $_.Count, ($_.Sum/1MB) }
