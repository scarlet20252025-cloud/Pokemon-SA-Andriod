package com.saplay.rpgm;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.widget.Toast;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

/**
 * SAF import/export for save files.
 *
 * The actual pick runs in PksaPickerActivity (a transparent trampoline) because
 * MainActivity.smali has no onActivityResult override. Export writes the first
 * 存档*.rxdata; import copies the chosen document into files/game/存档.
 */
public final class PksaFilePicker {
    private static final String EXTRA_SOURCE = "sourcePath";
    private static final String EXTRA_DEST = "destDir";

    private PksaFilePicker() {
    }

    private static File firstSave(File dir) {
        File[] files = dir.listFiles();
        if (files == null) {
            return null;
        }
        for (File f : files) {
            if (f.isFile() && f.getName().endsWith(".rxdata")) {
                return f;
            }
        }
        return null;
    }

    public static void exportSaveDir(Activity activity, File saveDir) {
        try {
            File f = firstSave(saveDir);
            if (f == null) {
                Toast.makeText(activity, "本地没有可导出的存档", Toast.LENGTH_SHORT).show();
                return;
            }
            Intent i = new Intent(activity, PksaPickerActivity.class);
            i.putExtra(PksaPickerActivity.EXTRA_MODE, "export");
            i.putExtra(PksaPickerActivity.EXTRA_TYPE, "application/octet-stream");
            i.putExtra(PksaPickerActivity.SOURCE_FILE, f.getName());
            i.putExtra(EXTRA_SOURCE, f.getAbsolutePath());
            activity.startActivity(i);
        } catch (Throwable t) {
            Toast.makeText(activity, "导出失败：" + t.getMessage(), Toast.LENGTH_SHORT).show();
        }
    }

    public static void importSaveDir(Activity activity, File saveDir) {
        try {
            if (!saveDir.isDirectory()) {
                saveDir.mkdirs();
            }
            Intent i = new Intent(activity, PksaPickerActivity.class);
            i.putExtra(PksaPickerActivity.EXTRA_MODE, "import");
            i.putExtra(EXTRA_DEST, saveDir.getAbsolutePath());
            activity.startActivity(i);
        } catch (Throwable t) {
            Toast.makeText(activity, "导入失败：" + t.getMessage(), Toast.LENGTH_SHORT).show();
        }
    }

    /** Pick an image and copy it over files/game/pksa_bg_user.png. */
    public static void importBackground(Activity activity) {
        try {
            Intent i = new Intent(activity, PksaPickerActivity.class);
            i.putExtra(PksaPickerActivity.EXTRA_MODE, "bg");
            activity.startActivity(i);
        } catch (Throwable t) {
            Toast.makeText(activity, "选图失败：" + t.getMessage(), Toast.LENGTH_SHORT).show();
        }
    }

    /** Called from PksaPickerActivity.onActivityResult. */
    public static void onResult(Activity ctx, Intent request, int requestCode,
                                int resultCode, Intent data) {
        if (resultCode != Activity.RESULT_OK || data == null || data.getData() == null) {
            return;
        }
        Uri uri = data.getData();
        String mode = request.getStringExtra(PksaPickerActivity.EXTRA_MODE);
        try {
            if ("bg".equals(mode)) {
                File dest = new File(ctx.getFilesDir(), "game/pksa_bg_user.png");
                File dir = dest.getParentFile();
                if (dir != null && !dir.isDirectory()) {
                    dir.mkdirs();
                }
                readFromUri(ctx, uri, dest);
                Toast.makeText(ctx, "背景已替换，重启游戏后生效", Toast.LENGTH_LONG).show();
                return;
            }
            if ("export".equals(mode)) {
                String src = request.getStringExtra(EXTRA_SOURCE);
                if (src == null) {
                    return;
                }
                writeToUri(ctx, uri, new File(src));
                Toast.makeText(ctx, "存档已导出", Toast.LENGTH_SHORT).show();
            } else {
                String destDir = request.getStringExtra(EXTRA_DEST);
                if (destDir == null) {
                    return;
                }
                String name = displayName(uri);
                if (name == null || !name.endsWith(".rxdata")) {
                    name = "导入存档" + System.currentTimeMillis() + ".rxdata";
                }
                File dest = new File(destDir, name);
                readFromUri(ctx, uri, dest);
                Toast.makeText(ctx, "已导入：" + name, Toast.LENGTH_SHORT).show();
            }
        } catch (Throwable t) {
            Toast.makeText(ctx, "文件操作失败：" + t.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private static String displayName(Uri uri) {
        try {
            String path = uri.getLastPathSegment();
            if (path == null) {
                return null;
            }
            int slash = Math.max(path.lastIndexOf('/'), path.lastIndexOf(':'));
            return slash >= 0 ? path.substring(slash + 1) : path;
        } catch (Throwable t) {
            return null;
        }
    }

    private static void writeToUri(Activity ctx, Uri uri, File src) throws Exception {
        InputStream in = new FileInputStream(src);
        OutputStream out;
        try {
            out = ctx.getContentResolver().openOutputStream(uri, "wt");
        } catch (Throwable modeError) {
            out = ctx.getContentResolver().openOutputStream(uri);
        }
        if (out == null) {
            in.close();
            throw new Exception("cannot open output");
        }
        try {
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
        } finally {
            in.close();
            out.close();
        }
    }

    private static void readFromUri(Activity ctx, Uri uri, File dest) throws Exception {
        InputStream in = ctx.getContentResolver().openInputStream(uri);
        if (in == null) {
            throw new Exception("cannot open input");
        }
        FileOutputStream out = new FileOutputStream(dest);
        try {
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
        } finally {
            in.close();
            out.close();
        }
    }
}