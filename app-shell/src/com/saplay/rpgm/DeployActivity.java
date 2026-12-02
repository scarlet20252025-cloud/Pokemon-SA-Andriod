package com.saplay.rpgm;

import android.app.Activity;
import android.app.ProgressDialog;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;
import android.widget.Toast;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.Charset;
import java.util.Enumeration;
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
    private static final boolean ZIP_MOUNT = true;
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
        // Captured before the deploy thread runs cleanTarget(), which removes
        // the marker. It exists only if an fd launch of THIS version never
        // reached the end of engine init (native deletes it there), or if the
        // copied-zip fallback pinned this version to the copy path.
        final boolean skipFd = sameVersion && fdAttemptFlag.exists();
        if (sameVersion) {
            // Docs/12 first: prefer the in-APK asset even if an old 993 MB
            // copy is still lying around (a native mount failure sets skipFd,
            // which keeps this from looping).
            if (ZIP_MOUNT && ZIP_MOUNT_IO && canIo && !skipFd && attachAssetZipFd()) {
                // Arm before launching: native deletes it once engine init
                // finishes; if we die earlier, the next launch uses copy.
                armFdAttempt(fdAttemptFlag);
                deleteStaleZip(zip);
                launch(target);
                return;
            }
            // Copied-zip deploy (docs/11): require the copied archive to still
            // match the APK asset (a truncated copy must not silently become
            // game data).
            if (ZIP_MOUNT && canZip && zip.isFile()) {
                long assetLen = assetZipLength();
                if (assetLen <= 0 || zip.length() == assetLen) {
                    launch(zip);
                    return;
                }
            }
            // Legacy extracted deploy (scripts on disk) keeps the old path.
            if (scripts.exists()) {
                launch(target);
                return;
            }
        }
        dialog = new ProgressDialog(this);
        dialog.setProgressStyle(ProgressDialog.STYLE_SPINNER);
        dialog.setTitle("正在部署游戏数据");
        String sizeHint = "约 2.4GB";
        try {
            android.content.res.AssetFileDescriptor afd = getAssets().openFd("game.zip");
            double gb = afd.getLength() / 1e9;
            afd.close();
            sizeHint = String.format(java.util.Locale.US, "约 %.1fGB", gb);
        } catch (Exception ignore) {
            // compressed asset or missing fd: keep generic hint
        }
        dialog.setMessage("首次启动需部署" + sizeHint + " 数据（直接读取 APK 内 zip，无需复制），请保持前台等待…");
        dialog.setCancelable(false);
        dialog.show();
        final int fvc = vc;
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    // Re-deploy must start clean: leftover files from an older
                    // package otherwise shadow the zip via the "." mount.
                    // Preserve player saves (存档 / Save).
                    cleanTarget(target);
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
                            dialog.dismiss();
                            launch(launchPath);
                        }
                    });
                } catch (final Exception e) {
                    Log.e(TAG, "deploy failed", e);
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            dialog.dismiss();
                            Toast.makeText(DeployActivity.this,
                                    "数据部署失败: " + e.getMessage(), Toast.LENGTH_LONG).show();
                            finish();
                        }
                    });
                }
            }
        }).start();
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
                            || name.startsWith("Save/")) {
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
        OutputStream os = new FileOutputStream(out);
        try {
            os.write(data);
        } finally {
            os.close();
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
                if (materialized >= 256) {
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
        } catch (Exception e) {
            Log.e(TAG, "could not arm fd attempt marker", e);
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

    /** Copy assets/game.zip to files/game.zip (no decompression). */
    private void copyAssetZip(File dst) throws Exception {
        final long __copyT0 = android.os.SystemClock.elapsedRealtime();
        android.util.Log.e("PKSA-Deploy", "COPY start");
        File tmp = new File(dst.getPath() + ".part");
        if (tmp.exists()) {
            tmp.delete();
        }
        android.content.res.AssetFileDescriptor afd = getAssets().openFd(ASSET_ZIP);
        long size = afd.getLength();
        long startOff = afd.getStartOffset();
        boolean ok = false;
        if (size > 0) {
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
                                    if (dialog != null) {
                                        dialog.setMessage("正在复制游戏数据 " + shown + "%…");
                                    }
                                }
                            });
                        }
                    }
                } finally {
                    fos.close();
                }
            } finally {
                fis.close();
            }
            ok = (tmp.length() == size);
        }
        if (!ok) {
            // Fallback: plain stream copy (some devices return a short transferTo).
            if (tmp.exists()) {
                tmp.delete();
            }
            java.io.InputStream in = getAssets().open(ASSET_ZIP);
            try {
                java.io.FileOutputStream os = new java.io.FileOutputStream(tmp);
                try {
                    byte[] buf = new byte[4 * 1024 * 1024];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        os.write(buf, 0, n);
                    }
                } finally {
                    os.close();
                }
            } finally {
                in.close();
            }
        }
        afd.close();
        if (size > 0 && tmp.length() != size) {
            throw new IllegalStateException("zip 复制不完整: " + tmp.length() + "/" + size);
        }
        android.util.Log.e("PKSA-Deploy", "COPY done " + tmp.length() + " bytes in "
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
        OutputStream os = new FileOutputStream(conf);
        try {
            os.write(text.getBytes(Charset.forName("UTF-8")));
        } finally {
            os.close();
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
        try {
            android.content.res.AssetFileDescriptor afd = getAssets().openFd(ASSET_ZIP);
            long len = afd.getLength();
            afd.close();
            return len;
        } catch (Exception e) {
            return -1;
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
                try {
                    File dst = new File(android.os.Environment.getExternalStorageDirectory(),
                            "PKSA-save/backup");
                    for (String sub : new String[]{"存档", "Save"}) {
                        File src = new File(target, sub);
                        if (src.isDirectory()) {
                            copyTree(src, new File(dst, sub));
                        }
                    }
                    Log.i(TAG, "save backup -> " + dst);
                } catch (Exception e) {
                    Log.w(TAG, "save backup skipped: " + e);
                }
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
        File src = new File(android.os.Environment.getExternalStorageDirectory(),
                "PKSA-dev/overrides");
        if (!src.isDirectory()) {
            return;
        }
        try {
            copyTree(src, target);
            Log.i(TAG, "overrides applied from " + src);
        } catch (Exception e) {
            Log.w(TAG, "overrides failed: " + e);
        }
    }

    private static void cleanTarget(File target) {
        File[] kids = target.listFiles();
        if (kids == null) {
            return;
        }
        for (File k : kids) {
            String n = k.getName();
            if (n.equals("存档") || n.equals("Save")) {
                continue; // keep player progress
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

    private static void copyTree(File src, File dst) throws Exception {
        if (src.isDirectory()) {
            if (!dst.exists() && !dst.mkdirs()) {
                throw new IllegalStateException("mkdir failed: " + dst);
            }
            File[] kids = src.listFiles();
            if (kids != null) {
                for (File k : kids) {
                    copyTree(k, new File(dst, k.getName()));
                }
            }
        } else {
            InputStream in = new FileInputStream(src);
            try {
                OutputStream os = new FileOutputStream(dst);
                try {
                    byte[] b = new byte[65536];
                    int n;
                    while ((n = in.read(b)) > 0) {
                        os.write(b, 0, n);
                    }
                } finally {
                    os.close();
                }
            } finally {
                in.close();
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
        OutputStream os = new FileOutputStream(f);
        try {
            os.write(String.valueOf(vc).getBytes());
        } finally {
            os.close();
        }
    }
}