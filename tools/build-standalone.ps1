# Build standalone PKSA APK from decompiled SAplay (personal use). ASCII-only script.
#   -Mode direct : launcher = MainActivity, game data stays external (/storage/emulated/0/mkxp-z)
#   -Mode deploy : launcher = DeployActivity, embeds -GameZip into assets, first-run extract to private dir
#   -FromUnsigned: skip rebuild, reuse work/pksa-unsigned.apk (inject dex + align + sign only)
#   -CoverPng <path>: optional cover image; tools/apply-cover.py (Pillow) overwrites all
#          launcher icon densities in work/saplay-decompiled/res before the apktool build
#          (legacy + adaptive foreground/background/monochrome; previews in work/icon-preview).
# Prereqs: work/saplay-decompiled (apktool d), tools/apktool.jar,
#          E:\Android\Sdk (platforms;android-35, build-tools;35.0.0), JDK21.
# NOTE: app label (strings.xml app_name) is maintained directly in the decompiled tree, not here.
param(
    [ValidateSet('direct','deploy')][string]$Mode = 'direct',
    [string]$GameZip = 'E:\Games\Pokemon-SA-Andriod\work\game.zip',
    [string]$OutTag = '',
    [string]$ExtraLibDir = '',
    [switch]$BypassOfficial,
    [switch]$FromUnsigned,
    [string]$CoverPng = ''
)
$ErrorActionPreference = 'Continue'  # PS 5.1: native stderr + 2>&1 + Stop would throw on warnings
$repo = 'E:\Games\Pokemon-SA-Andriod'
$work = "$repo\work\saplay-decompiled"
$sdk  = 'E:\Android\Sdk'
$bt   = "$sdk\build-tools\35.0.0"
$ajar = "$sdk\platforms\android-35\android.jar"
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21'
$env:Path = "$env:JAVA_HOME\bin;$bt;$env:Path"
$unsigned = "$repo\work\pksa-unsigned.apk"
$dex = "$repo\work\deploy-dex"

if (-not $FromUnsigned) {
    Write-Output "[1] manifest ($Mode)"
    Copy-Item "$repo\app-shell\manifests\AndroidManifest-$Mode.xml" "$work\AndroidManifest.xml" -Force

    if ($CoverPng -ne '') {
        Write-Output '[1c] cover -> launcher icons (all densities)'
        $cover = $CoverPng
        if (-not (Test-Path $cover)) { $cover = Join-Path $repo $CoverPng }
        if (-not (Test-Path $cover)) { throw "CoverPng not found: $CoverPng" }
        $cover = (Resolve-Path $cover).ProviderPath
        & python "$repo\tools\apply-cover.py" $cover "$work\res" --preview "$repo\work\icon-preview"
        if ($LASTEXITCODE -ne 0) { throw 'apply-cover.py failed' }
    }

    Write-Output '[1a] immersive patch (smali + styles, docs/13)'
    & python "$repo\tools\patch_immersive.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_immersive.py failed' }

    if ($BypassOfficial) {
        # Plaintext-script variant: author's verify() rejects plain scripts (sha256 + firstPlainSample).
        # Personal use only: force the isOfficial result to true in MainActivity.onCreate.
        Write-Output '[1b] bypass isOfficial gate (plain variant)'
        $sm = "$work\smali\com\saplay\rpgm\MainActivity.smali"
        $c = Get-Content $sm -Raw
        $pattern = 'invoke-static \{v0\}, Lcom/saplay/rpgm/SaplayPackage;->isOfficial\(Ljava/io/File;\)Z\s*move-result v0'
        $marker = 'const/4 v0, 0x1\s+nop\s+if-nez v0, :cond_0'
        if ($c -match $pattern) {
            $c = $c -replace $pattern, "const/4 v0, 0x1`n`n    nop"
            [System.IO.File]::WriteAllText($sm, $c)
            Write-Output '  gate patched'
        } elseif ($c -match $marker) {
            Write-Output '  gate already patched'
        } else {
            throw 'isOfficial gate pattern not found in MainActivity.smali'
        }
    } else {
        # restore the gate if a previous plain build patched it
        $sm = "$work\smali\com\saplay\rpgm\MainActivity.smali"
        $c = Get-Content $sm -Raw
        $marker = 'const/4 v0, 0x1\s+nop\s+if-nez v0, :cond_0'
        if ($c -match $marker) {
            $c = $c -replace $marker, "invoke-static {v0}, Lcom/saplay/rpgm/SaplayPackage;->isOfficial(Ljava/io/File;)Z`n`n    move-result v0`n`n    if-nez v0, :cond_0"
            [System.IO.File]::WriteAllText($sm, $c)
            Write-Output '  gate restored'
        }
    }

    Write-Output '[2] compile shell classes (javac -> d8)'
    $cls = "$repo\work\deploy-classes"
    if (Test-Path $cls) { Remove-Item $cls -Recurse -Force }
    if (Test-Path $dex) { Remove-Item $dex -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $cls, $dex | Out-Null
    $srcs = @(
        "$repo\app-shell\src\com\saplay\rpgm\DeployActivity.java",
        "$repo\app-shell\src\com\saplay\rpgm\PksaImmersive.java",
        "$repo\app-shell\stubs\com\saplay\rpgm\GameLibrary.java",
        "$repo\app-shell\stubs\com\saplay\rpgm\MainActivity.java"
    )
    if ($Mode -eq 'deploy') {
        # inject expected file count so a partial deploy fails loudly
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        # .NET static APIs use PROCESS cwd, not the PS location -> resolve first
        $GameZip = (Resolve-Path $GameZip).ProviderPath
        $za = [System.IO.Compression.ZipFile]::OpenRead($GameZip)
        $nfiles = @($za.Entries | Where-Object { -not $_.FullName.EndsWith('/') }).Count
        $za.Dispose()
        $dj = "$repo\app-shell\src\com\saplay\rpgm\DeployActivity.java"
        $jc = [System.IO.File]::ReadAllText($dj)
        $jc = $jc -replace 'private static int expectedFiles = -?\d+;', "private static int expectedFiles = $nfiles;"
        [System.IO.File]::WriteAllText($dj, $jc)
        Write-Output "  expectedFiles = $nfiles"
    }
    & javac -encoding UTF-8 -source 8 -target 8 -bootclasspath $ajar -d $cls $srcs 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw 'javac failed' }
    $classFiles = Get-ChildItem $cls -Recurse -Filter *.class | ForEach-Object { $_.FullName }
    & "$bt\d8.bat" --release --lib $ajar --output $dex $classFiles 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw 'd8 failed' }

    if ($Mode -eq 'deploy') {
        Write-Output '[3] embed game.zip into assets (no-compress)'
        New-Item -ItemType Directory -Force -Path "$work\assets" | Out-Null
        $dst = "$work\assets\game.zip"
        if (-not (Test-Path $dst) -or (Get-Item $dst).Length -ne (Get-Item $GameZip).Length) {
            Copy-Item $GameZip $dst -Force
        }
        if (-not (Test-Path $dst)) { throw 'game.zip missing' }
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
        $y = $y -replace "versionCode:\s*'?\d+'?", "versionCode: $vc"
        [System.IO.File]::WriteAllText($yml, $y)
        Write-Output "  versionCode -> $vc"
    }

    Write-Output '[5] apktool build (may take minutes with embedded data)'
    & java -Xmx4g -jar "$repo\tools\apktool.jar" b "$work" -o $unsigned 2>&1 | Select-Object -Last 6
    if ($LASTEXITCODE -ne 0) { throw 'apktool build failed' }
}

Write-Output '[5b] inject classes2.dex (shell classes) via JDK jar rewrite'
if (Test-Path "$dex\classes.dex") {
    # .NET Update mode and python append both corrupt this large zip for zipalign;
    # jar --update rewrites the whole archive with a single consistent writer.
    Copy-Item "$dex\classes.dex" "$dex\classes2.dex" -Force
    & jar --update --file $unsigned -C $dex classes2.dex
    if ($LASTEXITCODE -ne 0) { throw 'dex inject failed' }
} elseif ($FromUnsigned) {
    Write-Output '  WARNING: no work\deploy-dex\classes.dex; reusing the dex already inside the unsigned APK'
} else {
    throw 'classes2.dex missing: PksaImmersive would be absent at runtime'
}

if ($ExtraLibDir -ne '') {
    Write-Output '[5c] inject extra native libs (e.g. fluidsynth for MIDI)'
    & jar --update --file $unsigned -C $ExtraLibDir lib
    if ($LASTEXITCODE -ne 0) { throw 'extra lib inject failed' }
}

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
$out = "$repo\work\PKSA-$Mode$OutTag.apk"
& "$bt\apksigner.bat" sign --ks $ks --ks-pass pass:pksa123 --key-pass pass:pksa123 --out $out $aligned
if ($LASTEXITCODE -ne 0) { throw 'apksigner failed' }
Write-Output ('DONE: ' + $out + ' (' + [math]::Round((Get-Item $out).Length/1MB,1) + ' MB)')
