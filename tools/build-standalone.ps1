# Build standalone PKSA APK from decompiled SAplay (personal use).
#   -Mode direct : launcher = MainActivity, game data stays external (/storage/emulated/0/mkxp-z)
#   -Mode deploy : launcher = DeployActivity, embeds -GameZip into assets, first-run extract to private dir
# Prereqs: work/saplay-decompiled (apktool d), tools/apktool.jar, tools/baksmali.jar,
#          E:\Android\Sdk (platforms;android-35, build-tools;35.0.0), JDK21.
param(
    [ValidateSet('direct','deploy')][string]$Mode = 'direct',
    [string]$GameZip = 'E:\Games\宝可梦SA2.3\PKSA-final-2-3-1.zip'
)
$ErrorActionPreference = 'Stop'
$repo = 'E:\Games\Pokemon-SA-Andriod'
$work = "$repo\work\saplay-decompiled"
$sdk  = 'E:\Android\Sdk'
$bt   = "$sdk\build-tools\35.0.0"
$ajar = "$sdk\platforms\android-35\android.jar"
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21'
$env:Path = "$env:JAVA_HOME\bin;$bt;$env:Path"

Write-Output "[1] manifest + label ($Mode)"
Copy-Item "$repo\app-shell\manifests\AndroidManifest-$Mode.xml" "$work\AndroidManifest.xml" -Force
$strings = "$work\res\values\strings.xml"
if (Test-Path $strings) {
    $c = Get-Content $strings -Raw -Encoding UTF8
    $c = $c -replace '(<string name="app_name">)[^<]*', '${1}宝可梦SA'
    [System.IO.File]::WriteAllText($strings, $c, (New-Object System.Text.UTF8Encoding $true))
}

if ($Mode -eq 'deploy') {
    Write-Output '[2] compile DeployActivity (javac -> d8 -> baksmali)'
    $cls = "$repo\work\deploy-classes"
    $dex = "$repo\work\deploy-dex"
    if (Test-Path $cls) { Remove-Item $cls -Recurse -Force }
    if (Test-Path $dex) { Remove-Item $dex -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $cls, $dex | Out-Null
    $srcs = @(
        "$repo\app-shell\src\com\saplay\rpgm\DeployActivity.java",
        "$repo\app-shell\stubs\com\saplay\rpgm\GameLibrary.java",
        "$repo\app-shell\stubs\com\saplay\rpgm\MainActivity.java"
    )
    & javac -encoding UTF-8 -source 8 -target 8 -bootclasspath $ajar -d $cls $srcs 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw 'javac failed' }
    $classFiles = Get-ChildItem $cls -Recurse -Filter *.class | ForEach-Object { $_.FullName }
    & "$bt\d8.bat" --release --lib $ajar --output $dex $classFiles 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw 'd8 failed' }
    if (Test-Path "$work\smali_classes2") { Remove-Item "$work\smali_classes2" -Recurse -Force }
    & java -jar "$repo\tools\baksmali.jar" d "$dex\classes.dex" -o "$work\smali_classes2"
    if ($LASTEXITCODE -ne 0) { throw 'baksmali failed' }

    Write-Output '[3] embed game.zip into assets (no-compress)'
    New-Item -ItemType Directory -Force -Path "$work\assets" | Out-Null
    $dst = "$work\assets\game.zip"
    if (-not (Test-Path $dst) -or (Get-Item $dst).Length -ne (Get-Item $GameZip).Length) {
        Copy-Item $GameZip $dst -Force
    }
    $yml = "$work\apktool.yml"
    $y = Get-Content $yml -Raw
    if ($y -notmatch '(?m)^- zip$') {
        $y = $y -replace '(doNotCompress:\r?\n)', "`$1- zip`n"
        [System.IO.File]::WriteAllText($yml, $y)
    }
}

Write-Output '[4] bump versionCode'
$yml = "$work\apktool.yml"
$y = Get-Content $yml -Raw
if ($y -match "versionCode:\s*'?(\d+)'?") {
    $vc = [int]$Matches[1] + 1
    $y = $y -replace "versionCode:\s*'?\d+'?", "versionCode: '$vc'"
    [System.IO.File]::WriteAllText($yml, $y)
    Write-Output "  versionCode -> $vc"
}

Write-Output '[5] apktool build (may take minutes with embedded data)'
$unsigned = "$repo\work\pksa-unsigned.apk"
& java -Xmx4g -jar "$repo\tools\apktool.jar" b "$work" -o $unsigned 2>&1 | Select-Object -Last 6
if ($LASTEXITCODE -ne 0) { throw 'apktool build failed' }

Write-Output '[6] zipalign'
$aligned = "$repo\work\pksa-aligned.apk"
& "$bt\zipalign.exe" -f 4 $unsigned $aligned
if ($LASTEXITCODE -ne 0) { throw 'zipalign failed' }

Write-Output '[7] sign'
$ks = "$repo\work\pksa.keystore"
if (-not (Test-Path $ks)) {
    & keytool -genkeypair -keystore $ks -alias pksa -keyalg RSA -keysize 2048 -validity 10000 -storepass pksa123 -keypass pksa123 -dname 'CN=PKSA Personal, OU=Personal, O=Personal, C=CN'
    if ($LASTEXITCODE -ne 0) { throw 'keytool failed' }
}
$out = "$repo\work\PKSA-$Mode.apk"
& "$bt\apksigner.bat" sign --ks $ks --ks-pass pass:pksa123 --key-pass pass:pksa123 --out $out $aligned
if ($LASTEXITCODE -ne 0) { throw 'apksigner failed' }
Write-Output ('DONE: ' + $out + ' (' + [math]::Round((Get-Item $out).Length/1MB,1) + ' MB)')
