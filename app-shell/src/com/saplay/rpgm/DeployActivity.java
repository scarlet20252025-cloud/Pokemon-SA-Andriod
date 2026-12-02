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
        File marker = new File(target, MARKER);
        File scripts = new File(target, "Data/Scripts.rxdata");
        int vc = 1;
        try {
            vc = getPackageManager().getPackageInfo(getPackageName(), 0).versionCode;
        } catch (Exception ignored) {
        }
        if (marker.exists() && readMarker(marker) == vc) {
            // Zip-mount deploy: require the copied archive to still match the
            // APK asset (a truncated copy must not silently become game data).
            if (ZIP_MOUNT && zip.isFile()) {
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
        dialog.setMessage("首次启动需部署" + sizeHint + " 数据（复制 zip，无需解压），请保持前台等待…");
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
                    if (ZIP_MOUNT) {
                        try {
                            copyAssetZip(zip);
                            extractBootstrap(target);
                            enableZipMount(target);
                            verifyZip(zip);
                            gamePath = zip;
                            Log.i(TAG, "zip ready: " + zip + " (" + zip.length() + " bytes)");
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
                    } else {
                        // Rollback switch: drop any stale zip copy, then extract.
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
        if (!target.exists() && !target.mkdirs()) {
            throw new IllegalStateException("mkdir failed: " + target);
        }
        InputStream in = getAssets().open(ASSET_ZIP);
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
        }
        if (count < 3) {
            throw new IllegalStateException("zip 根目录引导文件缺失: " + count);
        }
        Log.i(TAG, "extracted " + count + " bootstrap files into " + target);
    }

    /** Open the engine's opt-in zip mount in the extracted mkxp.json. */
    private static void enableZipMount(File target) throws Exception {
        File conf = new File(target, "mkxp.json");
        if (!conf.isFile()) {
            throw new IllegalStateException("zip 内缺少 mkxp.json 引导副本");
        }
        byte[] raw = readAll(conf);
        String text = new String(raw, Charset.forName("UTF-8"));
        if (text.contains("\"zipMount\"")) {
            text = text.replaceFirst("\"zipMount\"\\s*:\\s*(true|false)",
                    "\"zipMount\": true");
        } else {
            int brace = text.indexOf('{');
            if (brace < 0) {
                throw new IllegalStateException("mkxp.json 格式异常");
            }
            text = text.substring(0, brace + 1)
                    + "\n    \"zipMount\": true,"
                    + text.substring(brace + 1);
        }
        OutputStream os = new FileOutputStream(conf);
        try {
            os.write(text.getBytes(Charset.forName("UTF-8")));
        } finally {
            os.close();
        }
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