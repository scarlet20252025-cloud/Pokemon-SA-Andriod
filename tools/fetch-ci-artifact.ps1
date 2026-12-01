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
    try {
        Invoke-WebRequest -UseBasicParsing -Headers $h -TimeoutSec 300 -Uri $a.archive_download_url -OutFile $zip
    } catch {
        # PS 5.1 Invoke-WebRequest intermittently dies with TLS EOF on large
        # artifact downloads; curl.exe (schannel, HTTP/1.1) is the fallback.
        Write-Output ("iwr failed ({0}); retry with curl.exe" -f $_.Exception.Message)
        & curl.exe -sS -L --http1.1 --retry 3 --max-time 600 -H "Authorization: Bearer $tok" -H "Accept: application/vnd.github+json" -o $zip $a.archive_download_url
        if ($LASTEXITCODE -ne 0) { throw "curl artifact download failed: $LASTEXITCODE" }
    }
    Expand-Archive -Path $zip -DestinationPath $OutDir -Force
    Remove-Item $zip
}
Get-ChildItem $OutDir -Recurse -File | ForEach-Object { '{0,10} {1}' -f $_.Length, $_.FullName.Substring($OutDir.Length) }
