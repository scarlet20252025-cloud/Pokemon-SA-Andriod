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
    [switch]$LegacyWindowStyle,
    [switch]$LegacyImmersive,
    [switch]$Debuggable,
    [switch]$TouchDebug,
    [string]$CoverPng = '',
    [string]$AppId = '',
    [string]$VersionName = ''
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

    if ($AppId -ne '') {
        # Only the application id changes: the Java/smali classes stay
        # com.saplay.rpgm.* so the engine's JNI exports and the shell's
        # class lookups keep working. This lets another game coexist with PKSA.
        $m0 = [System.IO.File]::ReadAllText("$work\AndroidManifest.xml")
        $m0 = $m0 -replace 'package="com\.saplay\.rpgm"', ('package="' + $AppId + '"')
        [System.IO.File]::WriteAllText("$work\AndroidManifest.xml", $m0)
        Write-Output "  app id -> $AppId (classes stay com.saplay.rpgm)"
    }

    if ($VersionName -ne '') {
        $m0 = [System.IO.File]::ReadAllText("$work\AndroidManifest.xml")
        $m0 = $m0 -replace 'android:versionName="[^"]*"', ('android:versionName="' + $VersionName + '"')
        [System.IO.File]::WriteAllText("$work\AndroidManifest.xml", $m0)
        $y0 = [System.IO.File]::ReadAllText("$work\apktool.yml")
        $y0 = $y0 -replace '(?m)^versionName:.*', ('versionName: ' + $VersionName)
        [System.IO.File]::WriteAllText("$work\apktool.yml", $y0)
        Write-Output "  versionName -> $VersionName"
    }

    if ($CoverPng -ne '') {
        Write-Output '[1c] cover -> launcher icons (all densities)'
        $cover = $CoverPng
        if (-not (Test-Path $cover)) { $cover = Join-Path $repo $CoverPng }
        if (-not (Test-Path $cover)) { throw "CoverPng not found: $CoverPng" }
        $cover = (Resolve-Path $cover).ProviderPath
        & python "$repo\tools\apply-cover.py" $cover "$work\res" --preview "$repo\work\icon-preview"
        if ($LASTEXITCODE -ne 0) { throw 'apply-cover.py failed' }
    }

    if ($LegacyImmersive) {
        Write-Output '[1a] immersive patch: REVERTED for A/B (author applyFullscreen)'
        & python "$repo\tools\patch_immersive.py" --revert
    } else {
        Write-Output '[1a] immersive patch (smali + styles, docs/13)'
        & python "$repo\tools\patch_immersive.py"
    }
    if ($LASTEXITCODE -ne 0) { throw 'patch_immersive.py failed' }

    Write-Output '[1a1] gamepad touch: GamepadButton clickable (vc10361 regression)'
    & python "$repo\tools\patch_gamepad_touch.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_gamepad_touch.py failed' }

    Write-Output '[1a1b] gear overlay: reparent out of the pad layout, drop software layer'
    & python "$repo\tools\patch_gear_overlay.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_gear_overlay.py failed' }

    Write-Output '[1a1c] gear singleton: drop stale gear on pad reload'
    & python "$repo\tools\patch_gear_singleton.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_gear_singleton.py failed' }

    Write-Output '[1a1d] baked default keys (assets/default-keys.json)'
    & python "$repo\tools\patch_default_keys.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_default_keys.py failed' }

    Write-Output '[1a1d2] slot labels (port branch)'
    & python "$repo\tools\patch_slot_labels.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_slot_labels.py failed' }

    Write-Output '[1a1e] visual assets: Pokeball logo, edit-bar palette'
    & python "$repo\tools\patch_visual_assets.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_visual_assets.py failed' }

    Write-Output '[1a1f] resume: keep screen on + re-push surface size'
    & python "$repo\tools\patch_resume_keepon.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_resume_keepon.py failed' }

    Write-Output '[1a1g] touch -> mouse for mouse-driven scenes'
    & python "$repo\tools\patch_touch_mouse.py"
    if ($LASTEXITCODE -ne 0) { throw 'patch_touch_mouse.py failed' }

    if ($LegacyWindowStyle) {
        Write-Output '[1a2] SDL setWindowStyle: REVERTED for A/B'
        & python "$repo\tools\patch_sdl_windowstyle.py" --revert
    } else {
        Write-Output '[1a2] SDL setWindowStyle patch (status bar, docs/13)'
        & python "$repo\tools\patch_sdl_windowstyle.py"
    }
    if ($LASTEXITCODE -ne 0) { throw 'patch_sdl_windowstyle.py failed' }

    if ($Mode -eq 'deploy') {
        Write-Output '[1a2b] drop all-files access gate (deploy keeps data in files/game)'
        & python "$repo\tools\patch_no_allfiles.py"
        if ($LASTEXITCODE -ne 0) { throw 'patch_no_allfiles.py failed' }
    }

    if ($TouchDebug) {
        Write-Output '[1a3] touch-chain logging (diagnostic only)'
        & python "$repo\tools\patch_touch_debug.py"
        if ($LASTEXITCODE -ne 0) { throw 'patch_touch_debug.py failed' }
    } else {
        # Any normal build must not carry diagnostic Log.i calls from a
        # previous -TouchDebug build.
        & python "$repo\tools\patch_touch_debug.py" --revert | Out-Null
    }

    if ($Debuggable) {
        # Diagnostic builds only: run-as needs android:debuggable. The shipped
        # manifest intentionally omits it.
        $man = "$work\AndroidManifest.xml"
        $m = [System.IO.File]::ReadAllText($man)
        if ($m -notmatch 'android:debuggable=') {
            $m = $m -replace '<application ', '<application android:debuggable="true" '
            [System.IO.File]::WriteAllText($man, $m)
            Write-Output '  android:debuggable=true (diagnostic only)'
        }
    }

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

    Write-Output '[1d] settings icons (tools/fetch-icons.py)'
    if (-not (Test-Path "$repo/work/saplay-decompiled/res/drawable/pksa_ic_cloud.xml")) {
        & python "$repo/tools/fetch-icons.py" | ForEach-Object { "  $_" }
    }

    Write-Output '[2] compile shell classes (javac -> d8)'
    $cls = "$repo\work\deploy-classes"
    if (Test-Path $cls) { Remove-Item $cls -Recurse -Force }
    if (Test-Path $dex) { Remove-Item $dex -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $cls, $dex | Out-Null
    # Compile a disposable copy: the old script rewrote expectedFiles in the
    # tracked source, leaving the repo dirty and the next build pinned to a
    # stale count if GameZip changed.
    $srcRoot = "$repo\work\deploy-src\com\saplay\rpgm"
    if (Test-Path "$repo\work\deploy-src") { Remove-Item "$repo\work\deploy-src" -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $srcRoot | Out-Null
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\DeployActivity.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaImmersive.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaBackground.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaGamepadAlpha.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaSettingsDialog.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaBgMenu.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaSplashOverlay.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaFilePicker.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaCloud.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\src\com\saplay\rpgm\PksaPickerActivity.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\stubs\com\saplay\rpgm\GameLibrary.java" $srcRoot -Force
    Copy-Item "$repo\app-shell\stubs\com\saplay\rpgm\MainActivity.java" $srcRoot -Force
    $srcs = @(
        "$srcRoot\DeployActivity.java",
        "$srcRoot\PksaImmersive.java",
        "$srcRoot\PksaBackground.java",
        "$srcRoot\PksaGamepadAlpha.java",
        "$srcRoot\PksaSettingsDialog.java",
        "$srcRoot\PksaBgMenu.java",
        "$srcRoot\PksaSplashOverlay.java",
        "$srcRoot\PksaFilePicker.java",
        "$srcRoot\PksaCloud.java",
        "$srcRoot\PksaPickerActivity.java",
        "$srcRoot\GameLibrary.java",
        "$srcRoot\MainActivity.java"
    )
    if ($Mode -eq 'deploy') {
        # inject expected file count so a partial deploy fails loudly
        if (-not (Test-Path $GameZip)) { throw "GameZip not found: $GameZip" }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        # .NET static APIs use PROCESS cwd, not the PS location -> resolve first
        $GameZip = (Resolve-Path $GameZip).ProviderPath
        $za = [System.IO.Compression.ZipFile]::OpenRead($GameZip)
        $nfiles = @($za.Entries | Where-Object { -not $_.FullName.EndsWith('/') }).Count
        $za.Dispose()
        if ($nfiles -le 0) { throw "GameZip has no file entries: $GameZip" }
        $dj = "$srcRoot\DeployActivity.java"
        $jc = [System.IO.File]::ReadAllText($dj)
        $jc = $jc -replace 'private static int expectedFiles = -?\d+;', "private static int expectedFiles = $nfiles;"
        [System.IO.File]::WriteAllText($dj, $jc)
        Write-Output "  expectedFiles = $nfiles"
    }
    & javac -encoding UTF-8 -source 8 -target 8 -bootclasspath $ajar -d $cls $srcs 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw 'javac failed' }
    # Do NOT ship the compile-time stubs: classes.dex already has the real
    # MainActivity/GameLibrary, and a duplicate in classes2 would win only if
    # ART ever changed its classes.dex -> classes2.dex resolution order. javac
    # needs them, d8 does not.
    $classFiles = Get-ChildItem $cls -Recurse -Filter *.class |
        Where-Object { $_.Name -notlike 'GameLibrary*' -and $_.Name -notlike 'MainActivity*' } |
        ForEach-Object { $_.FullName }
    # Feed d8 an @argfile: passing 90 absolute Windows paths on one command line
    # makes cmd.exe mangle them and d8 then chokes on a bogus duplicate set.
    $listFile = "$work\d8-classes.txt"
    $classFiles | Set-Content -Path $listFile -Encoding ASCII
    & "$bt\d8.bat" --release --lib $ajar --output $dex "@$listFile" 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw 'd8 failed' }

    if ($Mode -eq 'deploy') {
        Write-Output '[3] embed game.zip into assets (no-compress)'
        New-Item -ItemType Directory -Force -Path "$work\assets" | Out-Null
        $dst = "$work\assets\game.zip"
        $needCopy = -not (Test-Path $dst)
        if (-not $needCopy) {
            # Length alone can keep a stale asset of the same size (different
            # build/content); hash decides.
            if ((Get-Item $dst).Length -ne (Get-Item $GameZip).Length) {
                $needCopy = $true
            } elseif ((Get-FileHash $dst).Hash -ne (Get-FileHash $GameZip).Hash) {
                $needCopy = $true
            }
        }
        if ($needCopy) {
            Copy-Item $GameZip $dst -Force
            Write-Output '  assets/game.zip refreshed'
        }
        if (-not (Test-Path $dst)) { throw 'game.zip missing' }
        $yml = "$work\apktool.yml"
        $y = Get-Content $yml -Raw
        if ($y -notmatch '(?m)^- zip$') {
            $y = $y -replace '(doNotCompress:\r?\n)', "`$1- zip`n"
            [System.IO.File]::WriteAllText($yml, $y)
        }
    }

    Write-Output '[4] bump versionCode (apktool.yml + AndroidManifest.xml, one source)'
    $yml = "$work\apktool.yml"
    $man = "$work\AndroidManifest.xml"
    $y = [System.IO.File]::ReadAllText($yml)
    $m = [System.IO.File]::ReadAllText($man)
    $vc = 0
    if ($y -match "versionCode:\s*'?(\d+)'?") { $vc = [int]$Matches[1] }
    if ($m -match 'android:versionCode="(\d+)"') {
        $mvc = [int]$Matches[1]
        if ($mvc -gt $vc) { $vc = $mvc }
    }
    $vc = $vc + 1
    # apktool.yml versionInfo and the decoded manifest can disagree (the old
    # workflow hand-edited the manifest to force a redeploy). Writing both to
    # the same value makes the installed versionCode deterministic, so the
    # DeployActivity marker cannot silently skip a needed redeploy.
    $y = $y -replace "versionCode:\s*'?\d+'?", "versionCode: $vc"
    [System.IO.File]::WriteAllText($yml, $y)
    $m = $m -replace 'android:versionCode="\d+"', ('android:versionCode="' + $vc + '"')
    [System.IO.File]::WriteAllText($man, $m)
    Write-Output "  versionCode -> $vc (apktool.yml + manifest)"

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

Write-Output '[8] shell/engine/data contract check'
& python "$repo\tools\verify_apk_zipasset.py" $out
if ($LASTEXITCODE -ne 0) {
    # build-standalone intentionally emits the decompiled (old) lib; the real
    # engine arrives via inject-libs.ps1. Do not fail the build, but make the
    # "pre-injection APK must not be installed" rule loud (docs/12 §10).
    Write-Warning ("Shell/engine contract is NOT satisfied for " + $out + ". If this is the pre-injection build, run tools\inject-libs.ps1 and install THAT output; otherwise do not install this APK.")
    Write-Warning 'Use -FromUnsigned only to re-sign an already injected APK.'
}
