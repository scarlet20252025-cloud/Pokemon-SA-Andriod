# fetch-ci-artifact.ps1 - download a GitHub Actions artifact using the stored git credential.
# Usage: .\fetch-ci-artifact.ps1 -RunId 46613990578 -OutDir work\fs-ci
# Artifact zip is expanded into OutDir (keeps internal lib/<abi>/ layout).
param(
    [Parameter(Mandatory=$true)][string]$RunId,
    [Parameter(Mandatory=$true)][string]$OutDir,
    [string]$Repo = 'scarlet20252025-cloud/Pokemon-SA-Andriod'
)
$ErrorActionPreference = 'Stop'
$cred = ("protocol=https`nhost=github.com`n" | git credential fill) | Out-String
$tok = (($cred -split "`n") | Where-Object { $_ -like 'password=*' }) -replace '^password=', ''
$tok = $tok.Trim()
if (-not $tok) { throw 'no github token from credential manager' }
$h = @{ Authorization = "Bearer $tok"; Accept = 'application/vnd.github+json' }
$arts = Invoke-RestMethod -Headers $h -Uri "https://api.github.com/repos/$Repo/actions/runs/$RunId/artifacts"
foreach ($a in $arts.artifacts) {
    Write-Output ("artifact: {0} ({1} bytes)" -f $a.name, $a.size_in_bytes)
    $zip = Join-Path $env:TEMP ("ci-art-" + $a.id + ".zip")
    Invoke-WebRequest -UseBasicParsing -Headers $h -TimeoutSec 300 -Uri $a.archive_download_url -OutFile $zip
    Expand-Archive -Path $zip -DestinationPath $OutDir -Force
    Remove-Item $zip
}
Get-ChildItem $OutDir -Recurse -File | ForEach-Object { '{0,10} {1}' -f $_.Length, $_.FullName.Substring($OutDir.Length) }
