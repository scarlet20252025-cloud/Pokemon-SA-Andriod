package com.saplay.rpgm;

import android.Manifest;
import android.app.Activity;
import android.app.ProgressDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.util.Log;
import android.widget.Toast;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.Charset;
import java.util.Enumeration;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipInputStream;

/**
 * PKSA standalone launcher.
 *
 * Two deploy modes, chosen at first run:
 *
 *  - zip mount (default, docs/11): copy assets/game.zip to files/game.zip and
 *    let mkxp-z mount it through PhysFS. Only the handful of root-level
 *    bootstrap files (Game.ini, mkxp.json, preload *.rb, soundfont) are
 *    extracted for the engine's real-filesystem config/preload reads, and
 *    "zipMount": true is injected into mkxp.json. Saves, screenshots and
 *    /sdcard/PKSA-dev overrides keep writing into files/game (the cwd).
 *
 *  - full extract (fallback, and what older APKs did): if the copy or the
 *    archive sanity check fails, extract all ~46k entries as before. The
 *    engine then sees a plain directory and behaves exactly like upstream.
 *
 * Injected as smali_classes2 via javac -> d8 -> baksmali. Personal use only.
 */
public class DeployActivity extends Activity {
    static {
        // Preload fluidsynth (file libfluidsynth.so, SONAME libfluidsynth.so.3) so the
        // engine's dlopen("libfluidsynth.so.3") resolves by SONAME. Absent = MIDI off.
        try {
            System.loadLibrary("fluidsynth");
        } catch (UnsatisfiedLinkError e) {
            Log.w("PKSA-Deploy", "fluidsynth absent, MIDI disabled");
        }
    }
    private static final String TAG = "PKSA-Deploy";
    private static final String ASSET_ZIP = "game.zip";
    private static final String ZIP_NAME = "game.zip";
    private static final String MARKER = ".pksa_deploy_version";
    /** Docs/11 rollback switch: false = always full-extract (old behavior). */
    /** Port branch: extract the zip (raw File I/O in the game scripts, e.g.
     *  PBS/boss_stats.txt, cannot see zip-mounted files). */
    private static final boolean ZIP_MOUNT = false;
    /**
     * Docs/12 no-copy mount: keep assets/game.zip inside the APK and pass its
     * fd + startOffset + length to the engine (see zipassetio.h). The engine
     * duplicates the fd and pread()s it; the Java side must never close it.
     * Any failure here falls back to copyAssetZip(); a failed native mount (or
     * a crash before the engine finishes initialising) leaves FD_ATTEMPT_FLAG
     * behind so the next launch takes the copy path.
     */
    private static final boolean ZIP_MOUNT_IO = true;
    private static final String FD_ATTEMPT_FLAG = ".pksa_fd_attempt";
    /** Shell-private prefs: engine-contract cache, so the 100 MB .so is not
     *  re-scanned on every launch (only when its size/mtime or the APK changes). */
    private static final String SHELL_PREFS = "pksa_shell";
    private static final String KEY_ENGINE_CAPS = "engine_caps";
    private static final String KEY_ENGINE_CAPS_SIG = "engine_caps_sig";
    /** Public save backup; survives uninstall only when all-files access is granted. */
    private static final String BACKUP_REL = "PKSA-save/backup";
    private static final int OVERRIDE_MAX_FILES = 4096;
    private static final long OVERRIDE_MAX_BYTES = 512L * 1024 * 1024;
    /** One deploy at a time per process; a recreated Activity must not start a
     *  second writer on the same target. */
    private static final AtomicBoolean sDeploying = new AtomicBoolean(false);
    /** The fd-attempt flag must be armed exactly once, before engine init, and
     *  never re-armed after native deletes it on success. */
    private static final AtomicBoolean sFdArmedOnce = new AtomicBoolean(false);
    /* Engine drop-in contract levels, detected by scanning the .so that will
     * actually be loaded. Guards against building/installing a shell with an
     * old libmkxp-z.so (which silently ignores "zipMountIo"). */
    private static final int ENGINE_NONE = 0;
    private static final int ENGINE_ZIP_MOUNT = 1;
    private static final int ENGINE_ZIP_MOUNT_IO = 2;
    /** JNI contract read by main.cpp through DeployActivity's ClassLoader. */
    static int ZIP_ASSET_FD = -1;
    static long ZIP_ASSET_OFFSET = -1L;
    static long ZIP_ASSET_LENGTH = -1L;
    /**
     * Owns the handoff fd on the Java side (never closed while the game runs;
     * native dup()s it). Kept as a PFD so bootstrap can pread() through
     * getFileDescriptor() without closing the descriptor.
     */
    static android.os.ParcelFileDescriptor ZIP_ASSET_PFD = null;
    /** Parsed central directory: root bootstrap entries + archive invariants. */
    static ZipIndex ZIP_INDEX = null;
    private ProgressDialog dialog;
    private volatile int deployedFiles = 0;
    // set by build-standalone.ps1 from the zip central directory; -1 = unchecked
    private static int expectedFiles = 46291;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // The deploy screen is part of the game shell: keep the status bar hidden
        // here too, so the DeployActivity -> MainActivity handover never has a
        // visible bar to re-show (docs/13).
        try {
            PksaImmersive.apply(this);
        } catch (Throwable t) {
            Log.w(TAG, "immersive setup failed", t);
        }
        // Letterbox art from the very first screen: the window background shows
        // while the deploy/bootstrap runs, before the engine ever draws.
        try {
            PksaBackground.apply(this);
        } catch (Throwable t) {
            Log.w(TAG, "background setup failed", t);
        }
        final File target = new File(getFilesDir(), "game");
        final File zip = new File(getFilesDir(), ZIP_NAME);
        final File fdAttemptFlag = new File(target, FD_ATTEMPT_FLAG);
        File marker = new File(target, MARKER);
        File scripts = new File(target, "Data/Scripts.rxdata");
        int vc = 1;
        try {
            vc = getPackageManager().getPackageInfo(getPackageName(), 0).versionCode;
        } catch (Exception ignored) {
        }
        // The shell must never assume the injected engine understands
        // zipMountIo: scan the .so that will actually be loaded and pick the
        // best supported path (fd -> copy -> full extract). This makes a
        // mis-packaged APK slow but playable instead of a black screen.
        final int engineCaps = ZIP_MOUNT ? probeEngineCapabilities() : ENGINE_NONE;
        final boolean canIo = engineCaps >= ENGINE_ZIP_MOUNT_IO;
        final boolean canZip = engineCaps >= ENGINE_ZIP_MOUNT;
        if (ZIP_MOUNT && ZIP_MOUNT_IO && !canIo) {
            Log.e(TAG, "ZIPFD disabled: engine lacks zipMountIo (caps=" + engineCaps
                    + "); using " + (canZip ? "copy" : "full extract") + " path");
        }
        // A redeploy (versionCode change) wipes files/game via cleanTarget, so
        // an old attempt marker must not disable fd for the new package.
        final boolean sameVersion = marker.exists() && readMarker(marker) == vc;
        // Prefer the in-APK fd mount whenever the engine supports it: a copied
        // zip left over from an older copy-mode build (or a stale attempt flag)
        // must not pin this version to the slower copy path.
        if (ZIP_MOUNT && ZIP_MOUNT_IO && canIo) {
            if (zip.isFile() && zip.delete()) {
                Log.e(TAG, "removed stale copied zip; using fd mount");
            }
            if (fdAttemptFlag.exists() && fdAttemptFlag.delete()) {
                Log.e(TAG, "cleared fd attempt flag; using fd mount");
            }
        }
        // Captured before the deploy thread runs cleanTarget(), which removes
        // the marker. It exists only if an fd launch of THIS version never
        // reached the end of engine init (native deletes it there), or if the
        // copied-zip fallback pinned this version to the copy path.
        // Only honour a leftover fd-attempt flag when the copied-zip fallback
        // is actually available (docs/12 §4 ②). In APK-asset mode there is no
        // copied zip, so skipping fd would leave the engine on a bare cwd and
        // the game would boot black; retry fd instead.
        final boolean fdFallbackReady = zip.isFile() && zip.length() > 0;
        final boolean skipFd = sameVersion && fdAttemptFlag.exists() && fdFallbackReady;
        if (sameVersion && fdAttemptFlag.exists() && !fdFallbackReady) {
            fdAttemptFlag.delete();
            Log.e(TAG, "stale fd attempt flag removed (no copied zip fallback)");
        }
        if (sameVersion) {
            // A completed full extraction is a valid deployment on its own.
            // Check it BEFORE fd: attaching an fd on top of 46k extracted
            // files would mount "." first and silently ignore the asset, and
            // re-deploying would throw away a known-good 2.4 GB tree.
            if (scripts.exists() && new File(target, "mkxp.json").isFile()) {
                launch(target);
                return;
            }
            // Docs/12: prefer the in-APK asset even if an old 993 MB copy is
            // still lying around (a native mount failure sets skipFd, which
            // keeps this from looping).
            if (ZIP_MOUNT && ZIP_MOUNT_IO && canIo && !skipFd && attachAssetZipFd()) {
                // The marker only records "this version deployed". A crash
                // between bootstrap writes and the marker, a user-deleted
                // mkxp.json, or a power-loss truncation must not launch the
                // engine on an incomplete cwd: fall through to a fast redeploy
                // (bootstrap extraction is ~15 files, not a full extract).
                if (bootstrapLooksComplete(target, ZIP_INDEX)) {
                    // Do NOT arm here: tapping the launcher icon while the
                    // game is already running would arm a flag the existing
                    // engine never disarms, forcing a 1 GB copy on the next
                    // cold start. MainActivity.onCreate arms it only when a
                    // new engine is actually about to start.
                    deleteStaleZip(zip);
                    launch(target);
                    return;
                }
                Log.w(TAG, "bootstrap incomplete for v" + vc + "; redeploying");
                clearAssetZipFd();
            }
            // Copied-zip deploy (docs/11): require the copied archive to still
            // match the APK asset (a truncated copy must not silently become
            // game data). Length alone is not enough: an interrupted copy or
            // a same-size corruption would boot the engine on a broken zip.
            if (ZIP_MOUNT && canZip && zip.isFile()) {
                long assetLen = assetZipLength();
                if (assetLen > 0 && zip.length() == assetLen && zipHasScripts(zip)) {
                    launch(zip);
                    return;
                }
                Log.w(TAG, "copied zip invalid or stale; redeploying");
            }
        }
        // A recreated Activity (rotation / "don't keep activities" / split
        // screen) must not start a second deploy writer on the same directory.
        if (!sDeploying.compareAndSet(false, true)) {
            Log.w(TAG, "deploy already running in this process; not starting a second one");
            Toast.makeText(this, "正在部署游戏数据，请稍候再打开", Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        dialog = new ProgressDialog(this);
        dialog.setProgressStyle(ProgressDialog.STYLE_SPINNER);
        dialog.setTitle("正在部署游戏数据");
        String sizeHint = "约 2.4GB";
        android.content.res.AssetFileDescriptor hintAfd = null;
        try {
            hintAfd = getAssets().openFd("game.zip");
            double gb = hintAfd.getLength() / 1e9;
            sizeHint = String.format(java.util.Locale.US, "约 %.1fGB", gb);
        } catch (Exception ignore) {
            // compressed asset or missing fd: keep generic hint
        } finally {
            if (hintAfd != null) {
                try {
                    hintAfd.close();
                } catch (Throwable ignored) {
                }
            }
        }
        dialog.setMessage("首次启动需部署" + sizeHint + " 数据（直接读取 APK 内 zip，无需复制），请保持前台等待…");
        dialog.setCancelable(false);
        /* Silent deploy: no progress dialog. The bootstrap + Fonts/ materialize
         * takes 1-2s in fd mode; a dialog that flashes for under a second
         * looked like a glitch, so the window stays blank and the deploy
         * thread runs quietly. The dialog object is kept (never shown) so the
         * existing setMessage/dismiss call sites stay valid. */
        final int fvc = vc;
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    // Re-deploy must start clean: leftover files from an older
                    // package otherwise shadow the zip via the "." mount.
                    // Preserve player saves (存档 / Save).
                    cleanTarget(target);
                    // Fresh install / cleared data: pull the last /sdcard
                    // backup back in before the engine starts. Existing saves
                    // always win; restore never overwrites a non-empty dir.
                    restoreSavesIfEmpty(target);
                    File gamePath = target;
                    if (ZIP_MOUNT && canZip) {
                        boolean fdOk = false;
                        if (ZIP_MOUNT_IO && canIo && !skipFd) {
                            try {
                                if (attachAssetZipFd()) {
                                    // Arm immediately after the handoff: a
                                    // crash during bootstrap extraction must
                                    // also fall back to copy next launch.
                                    armFdAttempt(fdAttemptFlag);
                                    try {
                                        extractBootstrap(target);
                                        enableZipMount(target, true);
                                        deleteStaleZip(zip);
                                        fdOk = true;
                                        gamePath = target;
                                        Log.e(TAG, "zip ready (APK asset fd, no copy)");
                                // A path cache built for the extracted tree lists
                                // paths that do not exist inside the mounted zip;
                                // stale entries make the engine resolve some
                                // bitmaps to nil (AnimatedBitmap NoMethodError).
                                if (!sameVersion) {
                                    File cache = new File(getFilesDir(), ".mkxp_pathcache.bin");
                                    if (cache.isFile() && cache.delete()) {
                                        Log.e(TAG, "removed stale path cache for fd mount");
                                    }
                                }
                                    } catch (Exception fdErr) {
                                        // Bootstrap/mkxp.json write failed; the
                                        // copy path below is known-good.
                                        Log.e(TAG, "asset fd bootstrap failed", fdErr);
                                        clearAssetZipFd();
                                        cleanTarget(target);
                                    }
                                }
                            } catch (Throwable fdErr) {
                                Log.e(TAG, "asset fd setup failed", fdErr);
                                clearAssetZipFd();
                            }
                        }
                        if (!fdOk) {
                            try {
                                copyAssetZip(zip);
                                extractBootstrap(target);
                                enableZipMount(target, false);
                                verifyZip(zip);
                                // Sticky fallback: keep fd disabled for this
                                // versionCode. cleanTarget on the next APK
                                // update removes it, so a new package retries.
                                armFdAttempt(fdAttemptFlag);
                                gamePath = zip;
                                Log.e(TAG, "zip ready (copy): " + zip + " ("
                                        + zip.length() + " bytes)");
                            } catch (Exception zipErr) {
                                // Disk full / truncated copy / damaged central dir: fall
                                // back to the proven full extraction (slow but identical
                                // to the pre-zip behavior).
                                Log.w(TAG, "zip deploy failed, falling back to full extract", zipErr);
                                zip.delete();
                                new File(zip.getPath() + ".part").delete();
                                cleanTarget(target);
                                extract(target);
                                gamePath = target;
                            }
                        }
                    } else {
                        // ZIP_MOUNT off, or the loaded engine predates even
                        // the docs/11 copied-zip mount: full extraction works
                        // with any engine (slow but self-contained).
                        zip.delete();
                        new File(zip.getPath() + ".part").delete();
                        extract(target);
                    }
                    writeMarker(new File(target, MARKER), fvc);
                    final File launchPath = gamePath;
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            if (isFinishing() || isDestroyed()) {
                                // The work is complete and the marker is on
                                // disk; the next launch takes the fast path.
                                Log.w(TAG, "deploy finished after activity died; not launching");
                                return;
                            }
                            dismissDialog();
                            launch(launchPath);
                        }
                    });
                } catch (final Exception e) {
                    Log.e(TAG, "deploy failed", e);
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            if (isFinishing() || isDestroyed()) {
                                return;
                            }
                            dismissDialog();
                            Toast.makeText(DeployActivity.this,
                                    "数据部署失败: " + e.getMessage(), Toast.LENGTH_LONG).show();
                            finish();
                        }
                    });
                } finally {
                    sDeploying.set(false);
                }
            }
        }, "pksa-deploy").start();
    }

    @Override
    protected void onDestroy() {
        dismissDialog();
        super.onDestroy();
    }

    /** Dismiss without assuming the activity window is still alive. */
    private void dismissDialog() {
        ProgressDialog d = dialog;
        dialog = null;
        if (d != null) {
            try {
                d.dismiss();
            } catch (Throwable t) {
                Log.w(TAG, "progress dialog dismiss failed", t);
            }
        }
    }

    /**
     * Docs/12: expose assets/game.zip as fd + startOffset + length for the
     * engine. The fd is deliberately NOT closed on success (native dup()s it
     * into a PHYSFS_Io); only a previous handoff is closed when replacing it.
     */
    private boolean attachAssetZipFd() {
        clearAssetZipFd();
        android.content.res.AssetFileDescriptor afd = null;
        try {
            afd = getAssets().openFd(ASSET_ZIP);
            long len = afd.getLength();
            long off = afd.getStartOffset();
            if (len <= 0 || off < 0) {
                Log.e(TAG, "ZIPFD rejected: length=" + len + " offset=" + off);
                return false;
            }
            android.os.ParcelFileDescriptor pfd = afd.getParcelFileDescriptor();
            if (pfd == null) {
                Log.e(TAG, "ZIPFD rejected: no ParcelFileDescriptor");
                return false;
            }
            // Check the window before detaching: pread() does not move the
            // descriptor offset and afd.close() still owns cleanup on failure.
            if (!zipWindowLooksSane(pfd.getFileDescriptor(), off, len)) {
                Log.e(TAG, "ZIPFD rejected: zip header/EOCD check failed");
                return false;
            }
            // Parse the central directory *before* publishing the fd: this is
            // the same invariant check the copy path gets from verifyZip(), and
            // it gives bootstrap a fast root-entry list (no 993 MB walk).
            ZipIndex idx = readZipIndex(pfd.getFileDescriptor(), off, len);
            if (idx == null) {
                Log.e(TAG, "ZIPFD rejected: central directory parse failed");
                return false;
            }
            if (!idx.hasScripts) {
                Log.e(TAG, "ZIPFD rejected: zip has no Data/Scripts.rxdata");
                return false;
            }
            if (expectedFiles > 0 && idx.fileCount != expectedFiles) {
                Log.e(TAG, "ZIPFD rejected: zip entries " + idx.fileCount
                        + "/" + expectedFiles);
                return false;
            }
            int fd = pfd.detachFd();
            ZIP_ASSET_PFD = android.os.ParcelFileDescriptor.adoptFd(fd);
            ZIP_ASSET_FD = ZIP_ASSET_PFD.getFd();
            ZIP_ASSET_OFFSET = off;
            ZIP_ASSET_LENGTH = len;
            ZIP_INDEX = idx;
            Log.e(TAG, "ZIPFD ready: fd=" + ZIP_ASSET_FD + " offset=" + off
                    + " length=" + len + " entries=" + idx.fileCount
                    + " roots=" + idx.roots.size()
                    + " writable=" + idx.writable.size());
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "ZIPFD unavailable, falling back to copy", t);
            clearAssetZipFd();
            return false;
        } finally {
            if (afd != null) {
                try {
                    afd.close();
                } catch (Throwable ignored) {
                }
            }
        }
    }

    /** Close the Java-owned handoff fd (native holds its own dup()). */
    private static void clearAssetZipFd() {
        android.os.ParcelFileDescriptor p = ZIP_ASSET_PFD;
        ZIP_ASSET_PFD = null;
        ZIP_INDEX = null;
        ZIP_ASSET_FD = -1;
        ZIP_ASSET_OFFSET = -1L;
        ZIP_ASSET_LENGTH = -1L;
        if (p != null) {
            try {
                p.close();
            } catch (Throwable ignored) {
            }
        }
    }

    /**
     * The fast path skips bootstrap extraction entirely, so every root entry
     * that was extracted on deploy day must still be present and non-empty.
     * Deliberately not a size check: mkxp.json is rewritten by enableZipMount
     * and dev overrides may legitimately change a root file, and a length
     * mismatch must not turn every cold start into a redeploy loop.
     */
    private static boolean bootstrapLooksComplete(File target, ZipIndex idx) {
        if (idx == null || idx.roots.isEmpty()) {
            return false;
        }
        if (!new File(target, "mkxp.json").isFile()) {
            return false;
        }
        int checked = 0;
        for (ZipRootEntry e : idx.roots) {
            File f = new File(target, e.name);
            if (!f.isFile() || f.length() == 0) {
                Log.w(TAG, "bootstrap missing/empty: " + e.name);
                return false;
            }
            checked++;
        }
        return checked > 0;
    }

    /** Cheap copied-zip sanity check: central directory opens and scripts exist. */
    private static boolean zipHasScripts(File zip) {
        ZipFile zf = null;
        try {
            zf = new ZipFile(zip);
            return zf.getEntry("Data/Scripts.rxdata") != null;
        } catch (Throwable t) {
            Log.w(TAG, "copied zip unreadable: " + t);
            return false;
        } finally {
            if (zf != null) {
                try {
                    zf.close();
                } catch (Throwable ignored) {
                }
            }
        }
    }

    /**
     * First local header and a plausible EOCD must live inside the advertised
     * asset window. Guards against a truncated/compressed asset (openFd only
     * works for stored entries) and against a stale fd number.
     */
    private static boolean zipWindowLooksSane(java.io.FileDescriptor desc,
                                              long off, long len) {
        try {
            byte[] head = new byte[4];
            if (readAt(desc, head, 0, 4, off) != 4) {
                return false;
            }
            if (head[0] != 'P' || head[1] != 'K'
                    || ((head[2] != 3 || head[3] != 4) && (head[2] != 5 || head[3] != 6))) {
                return false;
            }
            int tailLen = (int) Math.min(len, 65557L);
            byte[] tail = new byte[tailLen];
            if (readAt(desc, tail, 0, tailLen, off + len - tailLen) != tailLen) {
                return false;
            }
            for (int i = tailLen - 22; i >= 0; i--) {
                if (tail[i] == 'P' && tail[i + 1] == 'K'
                        && tail[i + 2] == 5 && tail[i + 3] == 6) {
                    long eocdAbs = len - tailLen + i;
                    int commentLen = (tail[i + 20] & 0xFF) | ((tail[i + 21] & 0xFF) << 8);
                    if (eocdAbs + 22 + commentLen != len) {
                        continue; // signature inside the comment
                    }
                    long cdSize = u32(tail, i + 12);
                    long cdOff = u32(tail, i + 16);
                    return cdOff >= 0 && cdSize >= 0 && cdOff + cdSize <= eocdAbs;
                }
            }
            return false;
        } catch (Throwable t) {
            Log.e(TAG, "ZIPFD sanity check failed", t);
            return false;
        }
    }

    private static int readAt(java.io.FileDescriptor fd, byte[] buf, int at, int len, long pos) {
        int done = 0;
        while (done < len) {
            int n;
            try {
                n = android.system.Os.pread(fd, buf, at + done, len - done, pos + done);
            } catch (Exception e) {
                return -1;
            }
            if (n <= 0) {
                break;
            }
            done += n;
        }
        return done;
    }

    private static long u32(byte[] b, int i) {
        return (b[i] & 0xFFL) | ((b[i + 1] & 0xFFL) << 8)
                | ((b[i + 2] & 0xFFL) << 16) | ((b[i + 3] & 0xFFL) << 24);
    }

    private static int u16(byte[] b, int i) {
        return (b[i] & 0xFF) | ((b[i + 1] & 0xFF) << 8);
    }

    private static final class ZipRootEntry {
        final String name;
        final int method;
        final long crc;
        final long compSize;
        final long uncompSize;
        final long localOffset;

        ZipRootEntry(String name, int method, long crc, long compSize,
                     long uncompSize, long localOffset) {
            this.name = name;
            this.method = method;
            this.crc = crc;
            this.compSize = compSize;
            this.uncompSize = uncompSize;
            this.localOffset = localOffset;
        }
    }

    private static final class ZipIndex {
        final java.util.ArrayList<ZipRootEntry> roots = new java.util.ArrayList<ZipRootEntry>();
        /* Entries under runtime-writable prefixes (截图/ Save/ 存档/), tiny. */
        final java.util.ArrayList<ZipRootEntry> writable = new java.util.ArrayList<ZipRootEntry>();
        int fileCount;
        boolean hasScripts;
    }

    /**
     * Parse the EOCD + central directory through pread(fd). Returns null if the
     * archive needs Zip64 or looks inconsistent. Besides validation this gives
     * the root bootstrap entries directly, so extraction does not have to walk
     * (and decompress) all ~46k entries like ZipInputStream does.
     */
    private static ZipIndex readZipIndex(java.io.FileDescriptor desc, long off, long len) {
        try {
            int tailLen = (int) Math.min(len, 65557L);
            if (tailLen < 22) {
                return null;
            }
            byte[] tail = new byte[tailLen];
            if (readAt(desc, tail, 0, tailLen, off + len - tailLen) != tailLen) {
                return null;
            }
            int eocd = findEocd(tail, tailLen, len);
            if (eocd < 0) {
                return null;
            }
            int entries = u16(tail, eocd + 10);
            long cdSize = u32(tail, eocd + 12);
            long cdOff = u32(tail, eocd + 16);
            if (entries == 0xFFFF || cdSize == 0xFFFFFFFFL || cdOff == 0xFFFFFFFFL) {
                return null; // Zip64
            }
            if (cdSize < 46 || cdSize > (64L << 20) || cdOff + cdSize > len) {
                return null;
            }
            byte[] cd = new byte[(int) cdSize];
            if (readAt(desc, cd, 0, cd.length, off + cdOff) != cd.length) {
                return null;
            }
            ZipIndex idx = new ZipIndex();
            int p = 0;
            int seen = 0;
            while (p + 46 <= cd.length && u32(cd, p) == 0x02014b50L) {
                int flags = u16(cd, p + 8);
                int method = u16(cd, p + 10);
                long crc = u32(cd, p + 16);
                long comp = u32(cd, p + 20);
                long uncomp = u32(cd, p + 24);
                int nlen = u16(cd, p + 28);
                int elen = u16(cd, p + 30);
                int clen = u16(cd, p + 32);
                long lho = u32(cd, p + 42);
                if (p + 46 + nlen + elen + clen > cd.length) {
                    return null;
                }
                String name = decodeEntryName(cd, p + 46, nlen, flags);
                if (!name.endsWith("/")) {
                    idx.fileCount++;
                    if ("Data/Scripts.rxdata".equals(name)) {
                        idx.hasScripts = true;
                    }
                    if (name.indexOf('/') < 0) {
                        idx.roots.add(new ZipRootEntry(name, method, crc, comp, uncomp, lho));
                    }
                    if (name.startsWith("截图/") || name.startsWith("存档/")
                            || name.startsWith("Save/") || name.startsWith("Fonts/")
                            || name.startsWith("PBS/") || name.startsWith("Data/")
                            || name.startsWith("Graphics/Windowskins/")
                            || name.startsWith("Graphics/Pictures/")) {
                        /* PBS/ is read with plain File.readlines() by plugins
                         * (Idite boss stats etc.); PhysFS does not intercept
                         * those, so keep a real copy on disk (3.4 MB). */
                        /* Fonts/ is materialized too: reading the 3-9MB CJK TTFs
                         * through the fd-mounted zip costs ~1.5s per Font init
                         * in fd mode (8 panels => 12s load menu). A local copy
                         * in files/game/Fonts wins the search path and cuts it
                         * to ~100ms. ~31MB, one-time on first deploy. */
                        idx.writable.add(new ZipRootEntry(name, method, crc, comp, uncomp, lho));
                    }
                }
                seen++;
                p += 46 + nlen + elen + clen;
            }
            if (seen != entries) {
                return null;
            }
            return idx;
        } catch (Throwable t) {
            Log.e(TAG, "zip index parse failed", t);
            return null;
        }
    }

    private static int findEocd(byte[] tail, int tailLen, long windowLen) {
        for (int i = tailLen - 22; i >= 0; i--) {
            if (tail[i] == 'P' && tail[i + 1] == 'K'
                    && tail[i + 2] == 5 && tail[i + 3] == 6) {
                int commentLen = u16(tail, i + 20);
                if ((windowLen - tailLen + i) + 22 + commentLen == windowLen) {
                    return i;
                }
            }
        }
        return -1;
    }

    private static String decodeEntryName(byte[] b, int off, int len, int flags) {
        Charset cs = (flags & 0x800) != 0
                ? Charset.forName("UTF-8") : Charset.forName("GBK");
        return new String(b, off, len, cs);
    }

    /**
     * Mind & Body runs with cwd = files/ (saves land in files/File A.rxdata),
     * while the deploy target is files/game. Plugins read PBS/*.txt and
     * Data/*.dat with plain File calls, so those dirs must also exist next to
     * the cwd. Mirror them once after the deploy.
     */
    private static void mirrorToCwdParent(File target) {
        File parent = target.getParentFile();
        if (parent == null) {
            return;
        }
        for (String sub : new String[]{"PBS", "Data", "Fonts", "Graphics/Windowskins", "Graphics/Pictures"}) {
            File src = new File(target, sub);
            File dst = new File(parent, sub);
            if (!src.isDirectory()) {
                continue;
            }
            File dstParent = dst.getParentFile();
            if (dstParent != null && !dstParent.isDirectory() && !dstParent.mkdirs()) {
                continue;
            }
            try {
                copyTree(src, dst);
                Log.e(TAG, "mirror " + sub + " -> " + dst);
            } catch (Throwable t) {
                Log.w(TAG, "mirror " + sub + " failed: " + t);
            }
        }
    }

    private static void copyTree(File src, File dst) throws java.io.IOException {
        if (src.isDirectory()) {
            if (!dst.isDirectory() && !dst.mkdirs()) {
                throw new java.io.IOException("mkdir " + dst);
            }
            File[] kids = src.listFiles();
            if (kids != null) {
                for (File k : kids) {
                    copyTree(k, new File(dst, k.getName()));
                }
            }
        } else {
            java.io.InputStream in = new java.io.FileInputStream(src);
            try {
                java.io.OutputStream out = new java.io.FileOutputStream(dst);
                try {
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        out.write(buf, 0, n);
                    }
                } finally {
                    out.close();
                }
            } finally {
                in.close();
            }
        }
    }

    /** Extract just the root-level bootstrap entries listed in the index. */
    private static int extractBootstrapFromIndex(File target, ZipIndex idx) throws Exception {
        if (ZIP_ASSET_PFD == null || idx == null) {
            return -1;
        }
        java.io.FileDescriptor desc = ZIP_ASSET_PFD.getFileDescriptor();
        long off = ZIP_ASSET_OFFSET;
        if (!target.exists() && !target.mkdirs()) {
            throw new IllegalStateException("mkdir failed: " + target);
        }
        String canon = target.getCanonicalPath() + File.separator;
        int count = 0;
        for (ZipRootEntry e : idx.roots) {
            File out = new File(target, e.name);
            if (!out.getCanonicalPath().startsWith(canon)) {
                continue;
            }
            extractIndexedEntry(desc, off, e, out);
            count++;
        }
        return count;
    }

    /** Read one CD-listed entry through pread, verify CRC, write it. */
    private static void extractIndexedEntry(java.io.FileDescriptor desc, long off,
                                            ZipRootEntry e, File out) throws Exception {
        if (e.compSize < 0 || e.compSize > (64L << 20)
                || e.uncompSize < 0 || e.uncompSize > (64L << 20)) {
            throw new IllegalStateException("entry too large: " + e.name);
        }
        byte[] lh = new byte[30];
        if (readAt(desc, lh, 0, 30, off + e.localOffset) != 30) {
            throw new IllegalStateException("short local header: " + e.name);
        }
        if (u32(lh, 0) != 0x04034b50L) {
            throw new IllegalStateException("bad local header: " + e.name);
        }
        int nlen = u16(lh, 26);
        int elen = u16(lh, 28);
        long dataOff = off + e.localOffset + 30 + nlen + elen;
        byte[] raw = new byte[(int) e.compSize];
        if (readAt(desc, raw, 0, raw.length, dataOff) != raw.length) {
            throw new IllegalStateException("short read: " + e.name);
        }
        byte[] data;
        if (e.method == 0) {
            data = raw;
        } else if (e.method == 8) {
            data = inflateRaw(raw, e.uncompSize);
        } else {
            throw new IllegalStateException("unsupported compression " + e.method + ": " + e.name);
        }
        java.util.zip.CRC32 crc = new java.util.zip.CRC32();
        crc.update(data, 0, data.length);
        if ((crc.getValue() & 0xFFFFFFFFL) != e.crc) {
            throw new IllegalStateException("crc mismatch: " + e.name);
        }
        File parent = out.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IllegalStateException("mkdir failed: " + parent);
        }
        // Write + sync + rename: a crash/power loss must never leave a
        // truncated Game.ini / 存档 slot that the next launch trusts.
        File part = new File(out.getPath() + ".part");
        FileOutputStream fos = new FileOutputStream(part);
        try {
            fos.write(data);
            fos.getFD().sync();
        } finally {
            fos.close();
        }
        boolean ok = false;
        try {
            if (out.exists() && !out.delete()) {
                throw new IOException("cannot replace " + out);
            }
            ok = part.renameTo(out);
            if (!ok) {
                throw new IOException("rename failed: " + out);
            }
        } finally {
            if (!ok) {
                part.delete();
            }
        }
    }

    /**
     * docs/12 §11: fd mode leaves cwd with only ~15 bootstrap files, but the
     * game writes ./截图/errorlog.txt, screenshots and ./存档/*.rxdata while
     * the load screen runs. Create those real dirs and materialize the zip's
     * small 存档/ samples on first use. Existing player files are never
     * overwritten (the "." mount shadows the archive dirs from then on).
     */
    private static void ensureRuntimeDirs(File target) {
        try {
            if (!target.exists() && !target.mkdirs()) {
                Log.e(TAG, "runtime dirs: cannot create " + target);
                return;
            }
            String[] dirs = {"截图", "Save"};
            int created = 0;
            for (String d : dirs) {
                File f = new File(target, d);
                if (!f.isDirectory() && f.mkdirs()) {
                    created++;
                }
            }
            if (ZIP_ASSET_PFD == null || ZIP_INDEX == null) {
                Log.e(TAG, "runtime dirs: 截图/Save ensured (created=" + created
                        + "); 存档 left to the game in non-fd mode");
                return;
            }
            File saveDir = new File(target, "存档");
            if (!saveDir.isDirectory() && saveDir.mkdirs()) {
                created++;
            }
            java.io.FileDescriptor desc = ZIP_ASSET_PFD.getFileDescriptor();
            long off = ZIP_ASSET_OFFSET;
            String canon = target.getCanonicalPath() + File.separator;
            int materialized = 0;
            int skipped = 0;
            for (ZipRootEntry e : ZIP_INDEX.writable) {
                if (materialized >= 4096) {
                    Log.e(TAG, "runtime dirs: materialize cap reached");
                    break;
                }
                File out = new File(target, e.name);
                if (!out.getCanonicalPath().startsWith(canon)) {
                    continue;
                }
                if (out.isFile()) {
                    skipped++; // keep player saves / existing overrides
                    continue;
                }
                File parent = out.getParentFile();
                if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
                    Log.e(TAG, "runtime dirs: mkdir failed " + parent);
                    continue;
                }
                extractIndexedEntry(desc, off, e, out);
                materialized++;
            }
            Log.e(TAG, "runtime dirs: created=" + created
                    + " materialized=" + materialized
                    + " skipped=" + skipped
                    + " writable=" + ZIP_INDEX.writable.size());
            mirrorToCwdParent(target);
        } catch (Throwable t) {
            Log.e(TAG, "runtime dirs setup failed", t);
        }
    }

    private static byte[] inflateRaw(byte[] in, long outLen) throws Exception {
        if (outLen < 0 || outLen > (64L << 20)) {
            throw new IllegalStateException("bad inflate size " + outLen);
        }
        java.util.zip.Inflater inf = new java.util.zip.Inflater(true);
        try {
            inf.setInput(in);
            byte[] out = new byte[(int) outLen];
            int total = 0;
            while (total < out.length) {
                int n = inf.inflate(out, total, out.length - total);
                if (n == 0) {
                    break; // finished, needs input/dictionary, or no progress
                }
                total += n;
            }
            if (total != out.length) {
                throw new IllegalStateException("inflate short " + total + "/" + out.length);
            }
            return out;
        } finally {
            inf.end();
        }
    }

    /** Drop the old 993 MB copy once the APK asset is mounted. */
    private static void deleteStaleZip(File zip) {
        new File(zip.getPath() + ".part").delete();
        if (zip.exists() && zip.delete()) {
            Log.e(TAG, "removed stale copy " + zip);
        }
    }

    /**
     * Arm the fd-attempt marker before handing control to the engine. Native
     * deletes it only after SharedState finishes initialising; if the process
     * dies earlier (bad Io, mount crash, OOM) the marker survives and the
     * next launch uses the copied-zip path instead of crash-looping.
     */
    private static void armFdAttempt(File flag) {
        try {
            OutputStream os = new FileOutputStream(flag);
            try {
                os.write('1');
            } finally {
                os.close();
            }
            sFdArmedOnce.set(true);
        } catch (Exception e) {
            Log.e(TAG, "could not arm fd attempt marker", e);
        }
    }

    /**
     * Called from MainActivity.onCreate (smali patch) only. onCreate runs once
     * per real engine start; onNewIntent (launcher icon while the game is in
     * the background) does not, so an already-running engine never gets a flag
     * it cannot clear. The first deploy already armed the flag before the
     * process could die mid-bootstrap, so this is only for the fast path.
     */
    static void markEngineStart(android.app.Activity activity) {
        if (activity == null || ZIP_ASSET_FD < 0 || sFdArmedOnce.get()) {
            return;
        }
        // armFdAttempt only sets the once-only flag after the file was
        // actually written, so a failed write can be retried by the next
        // genuine onCreate instead of silently disabling the fallback.
        armFdAttempt(new File(new File(activity.getFilesDir(), "game"), FD_ATTEMPT_FLAG));
        if (sFdArmedOnce.get()) {
            Log.i(TAG, "fd attempt armed by MainActivity.onCreate (fd=" + ZIP_ASSET_FD + ")");
        }
    }

    /**
     * Detect which drop-in contract the engine .so actually implements by
     * scanning the file Android will load. A shell can then refuse to hand an
     * fd to an old engine and pick copy/full-extract instead of booting into
     * "Unable to open Data/Scripts.rxdata" (the docs/12 §10 failure).
     */
    private int probeEngineCapabilities() {
        java.io.File so = new java.io.File(getApplicationInfo().nativeLibraryDir,
                "libmkxp-z.so");
        // Scanning a 50-100 MB .so on the UI thread costs real cold-start time.
        // Cache by (size, mtime): an APK update always changes mtime, and the
        // versionCode is part of the key for safety.
        final long soLen = so.length();
        final long soMtime = so.lastModified();
        final String sig = soLen + ":" + soMtime;
        SharedPreferences prefs = null;
        try {
            prefs = getSharedPreferences(SHELL_PREFS, MODE_PRIVATE);
            if (soLen > 0 && sig.equals(prefs.getString(KEY_ENGINE_CAPS_SIG, ""))) {
                int cached = prefs.getInt(KEY_ENGINE_CAPS, -1);
                if (cached >= ENGINE_NONE && cached <= ENGINE_ZIP_MOUNT_IO) {
                    Log.i(TAG, "engine contract (cached): caps=" + cached);
                    return cached;
                }
            }
        } catch (Throwable t) {
            prefs = null; // prefs are an optimization, never a dependency
        }
        byte[] ioNeedle = "ZIPFD native: fd=".getBytes();
        byte[] zipNeedle = "GAME_PATH is a file but".getBytes();
        boolean io = false;
        boolean zip = false;
        InputStream in = null;
        try {
            in = new java.io.FileInputStream(so);
            int overlap = Math.max(ioNeedle.length, zipNeedle.length) - 1;
            byte[] buf = new byte[1 << 20];
            int kept = 0;
            int n;
            while ((n = in.read(buf, kept, buf.length - kept)) > 0) {
                int total = kept + n;
                if (!io && indexOf(buf, total, ioNeedle) >= 0) {
                    io = true;
                }
                if (!zip && indexOf(buf, total, zipNeedle) >= 0) {
                    zip = true;
                }
                if (io && zip) {
                    break;
                }
                kept = Math.min(overlap, total);
                System.arraycopy(buf, total - kept, buf, 0, kept);
            }
            int caps = io ? ENGINE_ZIP_MOUNT_IO
                    : (zip ? ENGINE_ZIP_MOUNT : ENGINE_NONE);
            Log.e(TAG, "engine contract: zipMount=" + zip + " zipMountIo=" + io
                    + " caps=" + caps + " (" + so + ")");
            if (prefs != null && soLen > 0) {
                try {
                    prefs.edit()
                            .putInt(KEY_ENGINE_CAPS, caps)
                            .putString(KEY_ENGINE_CAPS_SIG, sig)
                            .apply();
                } catch (Throwable ignored) {
                }
            }
            return caps;
        } catch (Throwable t) {
            Log.e(TAG, "engine contract probe failed; using full extract", t);
            return ENGINE_NONE;
        } finally {
            if (in != null) {
                try {
                    in.close();
                } catch (Throwable ignored) {
                }
            }
        }
    }

    private static int indexOf(byte[] hay, int hayLen, byte[] needle) {
        if (needle.length == 0) {
            return 0;
        }
        outer:
        for (int i = 0; i + needle.length <= hayLen; i++) {
            if (hay[i] != needle[0]) {
                continue;
            }
            for (int j = 1; j < needle.length; j++) {
                if (hay[i + j] != needle[j]) {
                    continue outer;
                }
            }
            return i;
        }
        return -1;
    }

    /**
     * Copy assets/game.zip to files/game.zip (no decompression), then publish
     * it with fsync + rename. The previous code only wrote files/game.zip.part
     * and returned, so the caller's verifyZip(zip) always failed and the "copy"
     * path silently degraded to a full 46k-file extraction. Keeping .part until
     * the bytes are synced also makes a power cut leave only a disposable file.
     */
    private void copyAssetZip(File dst) throws Exception {
        final long __copyT0 = android.os.SystemClock.elapsedRealtime();
        Log.e(TAG, "COPY start");
        File tmp = new File(dst.getPath() + ".part");
        if (tmp.exists() && !tmp.delete()) {
            throw new IOException("cannot remove stale " + tmp);
        }
        long size = -1;
        long startOff = 0;
        boolean ok = false;
        android.content.res.AssetFileDescriptor afd = null;
        try {
            afd = getAssets().openFd(ASSET_ZIP);
            size = afd.getLength();
            startOff = afd.getStartOffset();
            if (size <= 0 || startOff < 0) {
                throw new IOException("bad asset window: length=" + size + " offset=" + startOff);
            }
            java.io.FileInputStream fis = new java.io.FileInputStream(afd.getFileDescriptor());
            try {
                java.nio.channels.FileChannel src = fis.getChannel();
                java.io.FileOutputStream fos = new java.io.FileOutputStream(tmp);
                try {
                    java.nio.channels.FileChannel out = fos.getChannel();
                    long total = 0;
                    int lastPct = -5;
                    while (total < size) {
                        long n = src.transferTo(startOff + total, size - total, out);
                        if (n <= 0) {
                            break;
                        }
                        total += n;
                        int pct = (int) Math.min(99, total * 100 / size);
                        if (pct >= lastPct + 5) {
                            lastPct = pct;
                            final int shown = pct;
                            runOnUiThread(new Runnable() {
                                @Override
                                public void run() {
                                    if (dialog != null && !isFinishing() && !isDestroyed()) {
                                        dialog.setMessage("正在复制游戏数据 " + shown + "%…");
                                    }
                                }
                            });
                        }
                    }
                    if (total != size) {
                        throw new IOException("transferTo short: " + total + "/" + size);
                    }
                    fos.getFD().sync();
                } finally {
                    fos.close();
                }
            } finally {
                fis.close();
            }
            ok = tmp.length() == size;
        } catch (Exception e) {
            Log.w(TAG, "transferTo copy failed; trying stream fallback", e);
        } finally {
            if (afd != null) {
                try {
                    afd.close();
                } catch (Throwable ignored) {
                }
            }
        }
        if (!ok) {
            // Fallback: plain stream copy (some devices return a short transferTo).
            if (tmp.exists() && !tmp.delete()) {
                throw new IOException("cannot remove partial " + tmp);
            }
            InputStream in = getAssets().open(ASSET_ZIP);
            try {
                FileOutputStream os = new FileOutputStream(tmp);
                try {
                    byte[] buf = new byte[4 * 1024 * 1024];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        os.write(buf, 0, n);
                    }
                    os.getFD().sync();
                } finally {
                    os.close();
                }
            } finally {
                in.close();
            }
        }
        if (size > 0 && tmp.length() != size) {
            tmp.delete();
            throw new IllegalStateException("zip 复制不完整: " + tmp.length() + "/" + size);
        }
        if (dst.exists() && !dst.delete()) {
            tmp.delete();
            throw new IOException("cannot replace " + dst);
        }
        if (!tmp.renameTo(dst)) {
            tmp.delete();
            throw new IOException("cannot rename " + tmp + " -> " + dst);
        }
        Log.e(TAG, "COPY done " + dst.length() + " bytes in "
                + (android.os.SystemClock.elapsedRealtime() - __copyT0) + " ms");
    }

    private void extractBootstrap(File target) throws Exception {
        // fd mode: the central directory was parsed and validated in
        // attachAssetZipFd(); extract only the ~16 root entries by pread.
        // ZipInputStream would have to inflate/skip all 46k entries (~30 s
        // on vivo), which is what the stream fallback below still does.
        if (ZIP_INDEX != null) {
            int count = extractBootstrapFromIndex(target, ZIP_INDEX);
            if (count >= 0) {
                if (count < 3) {
                    throw new IllegalStateException("zip 根目录引导文件缺失: " + count);
                }
                Log.e(TAG, "bootstrap (cd): extracted " + count + " root files");
                return;
            }
        }
        extractBootstrapStream(target);
    }

    private void extractBootstrapStream(File target) throws Exception {
        if (!target.exists() && !target.mkdirs()) {
            throw new IllegalStateException("mkdir failed: " + target);
        }
        InputStream in = null;
        android.content.res.AssetFileDescriptor afd = null;
        try {
            // Prefer the AssetFileDescriptor stream: unlike getAssets().open()
            // it is a real FileInputStream window, so ZipInputStream can
            // lseek() over the stored payload instead of reading ~993 MB just
            // to reach the ~14 root-level bootstrap entries.
            afd = getAssets().openFd(ASSET_ZIP);
            in = afd.createInputStream();
        } catch (Exception e) {
            if (afd != null) {
                try {
                    afd.close();
                } catch (Exception ignored) {
                }
                afd = null;
            }
            in = getAssets().open(ASSET_ZIP);
        }
        // Author's zip stores GBK names WITHOUT the UTF-8 flag (docs/04).
        ZipInputStream zis = new ZipInputStream(in, Charset.forName("GBK"));
        int count = 0;
        try {
            ZipEntry e;
            while ((e = zis.getNextEntry()) != null) {
                String name = e.getName();
                if (name.indexOf(0xFFFD) >= 0) {
                    throw new IllegalStateException("zip 文件名解码损坏: " + name);
                }
                if (!e.isDirectory() && name.indexOf('/') < 0) {
                    File out = new File(target, name);
                    if (!out.getCanonicalPath().startsWith(target.getCanonicalPath() + File.separator)) {
                        continue;
                    }
                    OutputStream os = new FileOutputStream(out);
                    try {
                        byte[] buf = new byte[262144];
                        int n;
                        while ((n = zis.read(buf)) > 0) {
                            os.write(buf, 0, n);
                        }
                    } finally {
                        os.close();
                    }
                    count++;
                }
                zis.closeEntry();
            }
        } finally {
            zis.close();
            if (afd != null) {
                try {
                    afd.close();
                } catch (Exception ignored) {
                }
            }
        }
        if (count < 3) {
            throw new IllegalStateException("zip 根目录引导文件缺失: " + count);
        }
        Log.i(TAG, "extracted " + count + " bootstrap files into " + target);
    }

    /** Open the engine's opt-in zip mount in the extracted mkxp.json. */
    private static void enableZipMount(File target, boolean io) throws Exception {
        File conf = new File(target, "mkxp.json");
        if (!conf.isFile()) {
            throw new IllegalStateException("zip 内缺少 mkxp.json 引导副本");
        }
        byte[] raw = readAll(conf);
        String text = new String(raw, Charset.forName("UTF-8"));
        text = setJsonBool(text, "zipMount", true);
        text = setJsonBool(text, "zipMountIo", io);
        byte[] out = text.getBytes(Charset.forName("UTF-8"));
        OutputStream os = new FileOutputStream(conf);
        try {
            os.write(out);
        } finally {
            os.close();
        }
        // config.cpp opens "mkxp.json" relative to the process cwd. This game
        // runs with cwd = files/ (saves land in files/File A.rxdata), so the
        // engine would otherwise read a stale files/mkxp.json without
        // "zipMount" and the Ruby FileTest shim would never activate.
        File cwdConf = new File(target.getParentFile(), "mkxp.json");
        if (!cwdConf.getAbsoluteFile().equals(conf.getAbsoluteFile())) {
            OutputStream os2 = new FileOutputStream(cwdConf);
            try {
                os2.write(out);
            } finally {
                os2.close();
            }
            Log.e(TAG, "zip config also written to cwd: " + cwdConf);
        }
    }

    /** E-level read-back so logcat proves which mount config the engine sees. */
    private static void logZipMountConfig(File target) {
        try {
            String text = new String(readAll(new File(target, "mkxp.json")),
                    Charset.forName("UTF-8"));
            boolean zipMount = java.util.regex.Pattern
                    .compile("\"zipMount\"\\s*:\\s*true").matcher(text).find();
            boolean zipMountIo = java.util.regex.Pattern
                    .compile("\"zipMountIo\"\\s*:\\s*true").matcher(text).find();
            Log.e(TAG, "zip config readback: zipMount=" + zipMount
                    + " zipMountIo=" + zipMountIo);
        } catch (Throwable t) {
            Log.e(TAG, "zip config readback failed", t);
        }
    }

    /** Set (or insert) a top-level boolean key in the small mkxp.json text. */
    private static String setJsonBool(String text, String key, boolean value) {
        String pattern = "\"" + key + "\"\\s*:\\s*(true|false)";
        String repl = "\"" + key + "\": " + value;
        if (text.contains("\"" + key + "\"")) {
            return text.replaceFirst(pattern, repl);
        }
        int brace = text.indexOf('{');
        if (brace < 0) {
            throw new IllegalStateException("mkxp.json 格式异常");
        }
        return text.substring(0, brace + 1)
                + "\n    " + repl + ","
                + text.substring(brace + 1);
    }

    /** Sanity check the copied archive before the engine ever sees it. */
    private void verifyZip(File zip) throws Exception {
        ZipFile zf = new ZipFile(zip);
        try {
            if (zf.getEntry("Data/Scripts.rxdata") == null) {
                throw new IllegalStateException("zip 内缺少 Data/Scripts.rxdata");
            }
            int n = 0;
            Enumeration<? extends ZipEntry> en = zf.entries();
            while (en.hasMoreElements()) {
                ZipEntry e = en.nextElement();
                if (!e.isDirectory()) {
                    n++;
                }
            }
            if (expectedFiles > 0 && n != expectedFiles) {
                throw new IllegalStateException("zip 条目数不符: " + n + "/" + expectedFiles);
            }
            Log.i(TAG, "verified " + n + " zip entries");
        } finally {
            zf.close();
        }
    }

    private long assetZipLength() {
        android.content.res.AssetFileDescriptor afd = null;
        try {
            afd = getAssets().openFd(ASSET_ZIP);
            return afd.getLength();
        } catch (Exception e) {
            return -1;
        } finally {
            if (afd != null) {
                try {
                    afd.close();
                } catch (Throwable ignored) {
                }
            }
        }
    }

    /** Legacy full extraction (fallback path only). */
    private void extract(File target) throws Exception {
        final long __extT0 = android.os.SystemClock.elapsedRealtime();
        android.util.Log.e("PKSA-Deploy", "EXTRACT start");
        if (!target.exists() && !target.mkdirs()) {
            throw new IllegalStateException("mkdir failed: " + target);
        }
        InputStream in = getAssets().open(ASSET_ZIP);
        // Author's zip stores GBK names WITHOUT the UTF-8 flag; Java's default
        // UTF-8 decode turns them into U+FFFD and collides 401 files away.
        // Entries that do carry the UTF-8 flag still decode as UTF-8.
        ZipInputStream zis = new ZipInputStream(in, java.nio.charset.Charset.forName("GBK"));
        byte[] buf = new byte[262144];
        deployedFiles = 0;
        try {
            ZipEntry e;
            while ((e = zis.getNextEntry()) != null) {
                String name = e.getName();
                if (name.indexOf(0xFFFD) >= 0) {
                    throw new IllegalStateException("zip 文件名解码损坏: " + name);
                }
                File out = new File(target, name);
                // zip-slip guard: canonical containment, NOT a naive ".."
                // substring check (legit names like "Silph Co..ogg" contain "..").
                if (!out.getCanonicalPath().startsWith(target.getCanonicalPath() + File.separator)) {
                    continue;
                }
                if (e.isDirectory()) {
                    if (!out.exists() && !out.mkdirs()) {
                        throw new IllegalStateException("mkdir failed: " + out);
                    }
                } else {
                    File parent = out.getParentFile();
                    if (parent != null && !parent.exists() && !parent.mkdirs()) {
                        throw new IllegalStateException("mkdir failed: " + parent);
                    }
                    OutputStream os = new FileOutputStream(out);
                    try {
                        int n;
                        while ((n = zis.read(buf)) > 0) {
                            os.write(buf, 0, n);
                        }
                    } finally {
                        os.close();
                    }
                    deployedFiles++;
                    if (deployedFiles % 1000 == 0) {
                        final int c = deployedFiles;
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                if (dialog != null) {
                                    dialog.setMessage("已部署 " + c + " 个文件，请保持前台等待…");
                                }
                            }
                        });
                    }
                }
                zis.closeEntry();
            }
        } finally {
            zis.close();
        }
        File check = new File(target, "Data/Scripts.rxdata");
        if (!check.exists()) {
            throw new IllegalStateException("zip 内缺少 Data/Scripts.rxdata");
        }
        Log.i(TAG, "extracted " + deployedFiles + " files into " + target);
        if (expectedFiles > 0 && deployedFiles != expectedFiles) {
            throw new IllegalStateException("部署不完整: " + deployedFiles + "/" + expectedFiles);
        }
    }

    /** @param gamePath either files/game (extracted) or files/game.zip. */
    private void launch(File gamePath) {
        final File target = new File(getFilesDir(), "game");
        // docs/12 §11: fd mode has no extracted dirs; the game writes
        // ./截图/errorlog.txt + screenshots and ./存档/slot.rxdata at the title
        // screen. Must exist before the engine starts.
        ensureRuntimeDirs(target);
        // Best-effort save auto-backup to shared storage so uninstalling the
        // app (which wipes the private dir) does not lose progress.
        new Thread(new Runnable() {
            @Override
            public void run() {
                backupSaves(target);
            }
        }, "pksa-save-backup").start();
        // Dev overrides stay real files under files/game; the "." mount is
        // added before the zip, so they shadow archive entries.
        applyOverrides(target);
        // Re-assert AFTER overrides: an override mkxp.json must not silently
        // drop zipMount/zipMountIo, which would leave the engine with "." only
        // and no Data/Scripts.rxdata (observed failure mode, docs/12 §10).
        if (ZIP_MOUNT) {
            try {
                // io only when a valid fd was handed off AND this is the
                // directory (not the copied zip) launch.
                boolean io = ZIP_ASSET_FD >= 0 && !gamePath.isFile();
                enableZipMount(target, io);
            } catch (Throwable t) {
                Log.e(TAG, "zip config re-assert failed", t);
            }
            logZipMountConfig(target);
        }
        GameLibrary.setGamePath(this, gamePath.getAbsolutePath());
        // No window animation between the two activities: the launch transition
        // is what makes Android 11 re-show the status bar on a cold start (docs/13).
        Intent intent = new Intent(this, MainActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_NO_ANIMATION);
        startActivity(intent);
        try {
            overridePendingTransition(0, 0);
        } catch (Throwable ignore) {
            // best effort; never block the launch on a transition tweak
        }
        finish();
    }

    /**
     * Dev hook: copy /sdcard/PKSA-dev/overrides/** over the deployed game dir.
     * Lets a single map/asset file be swapped by "adb push + relaunch" instead
     * of rebuilding and reinstalling the whole ~1.2 GB APK each iteration.
     */
    private static void applyOverrides(File target) {
        File src = new File(Environment.getExternalStorageDirectory(),
                "PKSA-dev/overrides");
        if (!src.isDirectory()) {
            return;
        }
        // Dev hook, but it must not be able to eat player saves or the shell's
        // own markers, and a runaway tree must not fill /data silently.
        final int[] state = new int[]{0, 0};
        try {
            int n = copyOverrides(src, target, true, state);
            Log.i(TAG, "overrides applied from " + src + " files=" + n
                    + " bytes=" + state[1]);
        } catch (Exception e) {
            Log.w(TAG, "overrides failed (partial apply): " + e);
        }
    }

    private static int copyOverrides(File src, File dst, boolean top, int[] state)
            throws Exception {
        File[] kids = src.listFiles();
        if (kids == null) {
            return 0;
        }
        int copied = 0;
        for (File k : kids) {
            String name = k.getName();
            if (top && ("存档".equals(name) || "Save".equals(name))) {
                Log.w(TAG, "overrides: refusing to overwrite saves/" + name);
                continue;
            }
            if (name.startsWith(".pksa_")) {
                Log.w(TAG, "overrides: refusing to touch shell marker " + name);
                continue;
            }
            File out = new File(dst, name);
            if (k.isDirectory()) {
                if (!out.isDirectory() && !out.mkdirs()) {
                    throw new IOException("mkdir failed: " + out);
                }
                copied += copyOverrides(k, out, false, state);
            } else {
                long len = k.length();
                if (state[0] >= OVERRIDE_MAX_FILES
                        || state[1] + len > OVERRIDE_MAX_BYTES) {
                    throw new IOException("override tree too large (files=" + state[0]
                            + " bytes=" + state[1] + ")");
                }
                File parent = out.getParentFile();
                if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
                    throw new IOException("mkdir failed: " + parent);
                }
                copyFileAtomic(k, out);
                state[0]++;
                state[1] += len;
                copied++;
            }
        }
        return copied;
    }

    private static void cleanTarget(File target) {
        File[] kids = target.listFiles();
        if (kids == null) {
            return;
        }
        for (File k : kids) {
            String n = k.getName();
            // 存档/Save = progress; 截图 = player screenshots/errorlog;
            // pksa_bg_user.png = the player's custom wallpaper. A versionCode
            // bump must not wipe any of them.
            if (n.equals("存档") || n.equals("Save") || n.equals("截图")
                    || n.equals("pksa_bg_user.png")) {
                continue;
            }
            deleteTree(k);
        }
    }

    private static void deleteTree(File f) {
        if (f.isDirectory()) {
            File[] kids = f.listFiles();
            if (kids != null) {
                for (File k : kids) {
                    deleteTree(k);
                }
            }
        }
        // best-effort; ignore failures (read-only leftovers harmless if unused)
        f.delete();
    }

    /** /sdcard/PKSA-save/backup when all-files access is granted, else app-specific. */
    private File resolveBackupDir() {
        if (canUsePublicStorage()) {
            return new File(Environment.getExternalStorageDirectory(), BACKUP_REL);
        }
        File app = getExternalFilesDir(null);
        return app == null ? null : new File(app, BACKUP_REL);
    }

    /**
     * API 30+ ignores requestLegacyExternalStorage for targetSdk 30+; writing
     * /sdcard needs MANAGE_EXTERNAL_STORAGE (the base MainActivity already
     * sends the user to that settings page). Older devices need the normal
     * runtime WRITE permission, which the base app also requests.
     */
    private boolean canUsePublicStorage() {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                return Environment.isExternalStorageManager();
            }
            return checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                    == PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            return false;
        }
    }

    /**
     * Copy 存档/ and Save/ to shared storage so an uninstall (which wipes
     * files/) does not lose progress. Only newer/changed files are copied, and
     * each file is published atomically, so a backup thread that races the
     * engine's save write cannot leave a half-written backup.
     */
    private void backupSaves(File target) {
        File dstRoot = resolveBackupDir();
        if (dstRoot == null) {
            Log.w(TAG, "save backup: no writable location");
            return;
        }
        int copied = 0;
        try {
            for (String sub : new String[]{"存档", "Save"}) {
                File src = new File(target, sub);
                if (!src.isDirectory() || isDirEmpty(src)) {
                    continue;
                }
                copied += copyTreeNewer(src, new File(dstRoot, sub));
            }
            Log.i(TAG, "save backup -> " + dstRoot + " files=" + copied
                    + (canUsePublicStorage() ? "" : " (app-specific; lost on uninstall)"));
        } catch (Exception e) {
            Log.w(TAG, "save backup skipped: " + e);
        }
    }

    /**
     * Reinstall path: after cleanTarget (which keeps existing saves) fill an
     * empty 存档/Save from the last shared-storage backup. Never overwrites a
     * non-empty dir, so a newer local save always wins.
     */
    private void restoreSavesIfEmpty(File target) {
        File srcRoot = resolveBackupDir();
        if (srcRoot == null || !srcRoot.isDirectory()) {
            return;
        }
        for (String sub : new String[]{"存档", "Save"}) {
            File src = new File(srcRoot, sub);
            if (!src.isDirectory() || isDirEmpty(src)) {
                continue;
            }
            File dst = new File(target, sub);
            if (dst.isDirectory() && !isDirEmpty(dst)) {
                Log.i(TAG, "save restore: local " + sub + " not empty; keeping it");
                continue;
            }
            try {
                int n = copyTreeNewer(src, dst);
                Log.i(TAG, "save restore <- " + src + " files=" + n);
            } catch (Exception e) {
                Log.w(TAG, "save restore failed for " + sub, e);
            }
        }
    }

    private static boolean isDirEmpty(File dir) {
        File[] kids = dir.listFiles();
        return kids == null || kids.length == 0;
    }

    /** Recursive copy that skips destination files already as new as the source. */
    private static int copyTreeNewer(File src, File dst) throws Exception {
        if (src.isDirectory()) {
            if (!dst.isDirectory() && !dst.mkdirs()) {
                throw new IOException("mkdir failed: " + dst);
            }
            int n = 0;
            File[] kids = src.listFiles();
            if (kids != null) {
                for (File k : kids) {
                    n += copyTreeNewer(k, new File(dst, k.getName()));
                }
            }
            return n;
        }
        if (dst.isFile() && dst.length() == src.length()
                && dst.lastModified() >= src.lastModified()) {
            return 0;
        }
        File parent = dst.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IOException("mkdir failed: " + parent);
        }
        copyFileAtomic(src, dst);
        return 1;
    }

    private static void copyFileAtomic(File src, File dst) throws Exception {
        File part = new File(dst.getPath() + ".part");
        InputStream in = new FileInputStream(src);
        try {
            FileOutputStream out = new FileOutputStream(part);
            try {
                byte[] b = new byte[65536];
                int n;
                while ((n = in.read(b)) > 0) {
                    out.write(b, 0, n);
                }
                out.getFD().sync();
            } finally {
                out.close();
            }
        } finally {
            in.close();
        }
        boolean ok = false;
        try {
            if (dst.exists() && !dst.delete()) {
                throw new IOException("cannot replace " + dst);
            }
            ok = part.renameTo(dst);
            if (!ok) {
                throw new IOException("rename failed: " + dst);
            }
        } finally {
            if (!ok) {
                part.delete();
            }
        }
    }

    private static byte[] readAll(File f) throws Exception {
        InputStream in = new FileInputStream(f);
        try {
            byte[] buf = new byte[(int) f.length()];
            int off = 0;
            int n;
            while (off < buf.length && (n = in.read(buf, off, buf.length - off)) > 0) {
                off += n;
            }
            if (off != buf.length) {
                throw new IllegalStateException("short read: " + f);
            }
            return buf;
        } finally {
            in.close();
        }
    }

    private static int readMarker(File f) {
        try {
            InputStream in = new FileInputStream(f);
            try {
                byte[] b = new byte[16];
                int n = in.read(b);
                return Integer.parseInt(new String(b, 0, n).trim());
            } finally {
                in.close();
            }
        } catch (Exception e) {
            return -1;
        }
    }

    private static void writeMarker(File f, int vc) throws Exception {
        // The marker decides whether the expensive deploy is skipped, so it
        // must never be half-written: temp + fsync + rename.
        File part = new File(f.getPath() + ".tmp");
        FileOutputStream os = new FileOutputStream(part);
        try {
            os.write(String.valueOf(vc).getBytes(Charset.forName("US-ASCII")));
            os.getFD().sync();
        } finally {
            os.close();
        }
        if (f.exists() && !f.delete()) {
            part.delete();
            throw new IOException("cannot replace marker " + f);
        }
        if (!part.renameTo(f)) {
            part.delete();
            throw new IOException("cannot rename marker " + part);
        }
    }
}