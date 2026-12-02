package com.saplay.rpgm;

import android.app.Activity;
import android.app.ProgressDialog;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * PKSA standalone launcher: deploys assets/game.zip into app-private storage
 * on first run (no storage permission needed), then hands off to the
 * unmodified SAplay MainActivity (which keeps the author's engine + POKE-PROTECT).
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
    private static final String MARKER = ".pksa_deploy_version";
    private ProgressDialog dialog;
    private volatile int deployedFiles = 0;
    // set by build-standalone.ps1 from the zip central directory; -1 = unchecked
    private static int expectedFiles = 46291;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        final File target = new File(getFilesDir(), "game");
        File marker = new File(target, MARKER);
        File scripts = new File(target, "Data/Scripts.rxdata");
        int vc = 1;
        try {
            vc = getPackageManager().getPackageInfo(getPackageName(), 0).versionCode;
        } catch (Exception ignored) {
        }
        if (scripts.exists() && marker.exists() && readMarker(marker) == vc) {
            launch(target);
            return;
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
        dialog.setMessage("首次启动需部署" + sizeHint + " 数据，请保持前台等待…");
        dialog.setCancelable(false);
        dialog.show();
        final int fvc = vc;
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    // Re-deploy must start clean: leftover files from an older
                    // package (e.g. .webp or mojibake names) otherwise shadow the
                    // new assets via basename matching and corrupt rendering.
                    // Preserve player saves (存档 / Save).
                    cleanTarget(target);
                    extract(target);
                    writeMarker(marker, fvc);
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            dialog.dismiss();
                            launch(target);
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

    private void extract(File target) throws Exception {
        if (!target.exists() && !target.mkdirs()) {
            throw new IllegalStateException("mkdir failed: " + target);
        }
        InputStream in = getAssets().open(ASSET_ZIP);
        // Author's zip stores GBK names WITHOUT the UTF-8 flag; Java's default
        // UTF-8 decode turns them into U+FFFD and collides 401 files away.
        // Entries that do carry the UTF-8 flag still decode as UTF-8.
        ZipInputStream zis = new ZipInputStream(in, java.nio.charset.Charset.forName("GBK"));
        byte[] buf = new byte[262144];
        try {
            ZipEntry e;
            while ((e = zis.getNextEntry()) != null) {
                String name = e.getName();
                if (name.indexOf(0xFFFD) >= 0) {
                    throw new IllegalStateException("zip 文件名解码损坏: " + name);
                }
                File out = new File(target, name);
                // zip-slip guard: canonical containment, NOT a naive ".." substring
                // check (legit names like "Silph Co..ogg" contain "..").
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

    private void launch(File target) {
        // Best-effort save auto-backup to shared storage so uninstalling the
        // app (which wipes the private dir) does not lose progress.
        final File t = target;
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    File dst = new File(android.os.Environment.getExternalStorageDirectory(),
                            "PKSA-save/backup");
                    for (String sub : new String[]{"存档", "Save"}) {
                        File src = new File(t, sub);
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
        applyOverrides(target);
        GameLibrary.setGamePath(this, target.getAbsolutePath());
        startActivity(new Intent(this, MainActivity.class));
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
            InputStream in = new java.io.FileInputStream(src);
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

    private static int readMarker(File f) {
        try {
            InputStream in = new java.io.FileInputStream(f);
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
