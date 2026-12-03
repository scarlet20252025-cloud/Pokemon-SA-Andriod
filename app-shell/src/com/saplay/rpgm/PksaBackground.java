package com.saplay.rpgm;

import android.app.Activity;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.drawable.BitmapDrawable;
import android.util.Log;

/**
 * Letterbox background: an image drawn behind the 4:3 game frame so the side
 * bars are not pure black. The player can point it at any image on storage
 * (path persisted in SharedPreferences) and set an opacity; without a custom
 * image the bundled assets/letterbox.jpg is used.
 *
 * The SDL surface is made translucent by the shell patch so this window
 * background shows through wherever the engine clears with alpha 0 (and from
 * the very first frame, including the pre-engine splash).
 */
public final class PksaBackground {
    public static final String PREFS = "pksa_bg";
    public static final String KEY_PATH = "path";
    public static final String KEY_ALPHA = "alpha"; // 0..255

    private PksaBackground() {
    }

    /** Apply the configured background to the activity window. */
    public static void apply(Activity activity) {
        if (activity == null) {
            return;
        }
        try {
            SharedPreferences p = activity.getSharedPreferences(PREFS, 0);
            int alpha = p.getInt(KEY_ALPHA, 255);
            String path = p.getString(KEY_PATH, null);
            Bitmap bmp = null;
            if (path != null && path.length() > 0) {
                try {
                    bmp = BitmapFactory.decodeFile(path);
                } catch (Throwable ignored) {
                }
            }
            if (bmp == null) {
                /* Menu background switch writes files/game/pksa_bg_user.png;
                 * the window background must follow it or the first frame still
                 * shows the old art. */
                try {
                    java.io.File user = new java.io.File(activity.getFilesDir(),
                            "game/pksa_bg_user.png");
                    if (user.isFile()) {
                        bmp = BitmapFactory.decodeFile(user.getAbsolutePath());
                    }
                } catch (Throwable ignored) {
                }
            }
            if (bmp == null) {
                try {
                    bmp = BitmapFactory.decodeStream(activity.getAssets().open("letterbox.jpg"));
                } catch (Throwable ignored) {
                }
            }
            if (bmp == null) {
                Log.e("PKSA-BG", "no bitmap (path=" + path + ")");
                return;
            }
            BitmapDrawable d = new BitmapDrawable(activity.getResources(), bmp);
            d.setAlpha(alpha);
            activity.getWindow().setBackgroundDrawable(d);
            Log.e("PKSA-BG", "apply ok alpha=" + alpha + " path=" + path + " bmp=" + bmp.getWidth() + "x" + bmp.getHeight());
        } catch (Throwable t) {
            Log.e("PKSA-BG", "apply failed", t);
        }
    }

    /** Current alpha (0..255) for the settings UI. */
    public static int getAlpha(Activity activity) {
        try {
            return activity.getSharedPreferences(PREFS, 0).getInt(KEY_ALPHA, 255);
        } catch (Throwable t) {
            return 255;
        }
    }

    /** Current custom image path, or null for the bundled one. */
    public static String getPath(Activity activity) {
        try {
            return activity.getSharedPreferences(PREFS, 0).getString(KEY_PATH, null);
        } catch (Throwable t) {
            return null;
        }
    }

    public static void set(Activity activity, String path, int alpha) {
        try {
            SharedPreferences.Editor e = activity.getSharedPreferences(PREFS, 0).edit();
            if (path == null) {
                e.remove(KEY_PATH);
            } else {
                e.putString(KEY_PATH, path);
            }
            e.putInt(KEY_ALPHA, Math.max(0, Math.min(255, alpha)));
            e.apply();
        } catch (Throwable ignored) {
        }
        apply(activity);
    }

    /* Background switch used by the stock settings dialog. */
    public static android.view.View.OnClickListener bgClickListener(final Activity activity,
                                                                     final boolean black) {
        return new android.view.View.OnClickListener() {
            @Override
            public void onClick(android.view.View v) {
                setMode(activity, black);
            }
        };
    }

    /** black=true writes a pure-black override; false removes it (default art). */
    public static void setMode(Activity activity, boolean black) {
        if (activity == null) {
            return;
        }
        try {
            java.io.File f = new java.io.File(activity.getFilesDir(), "game/pksa_bg_user.png");
            if (black) {
                java.io.File dir = f.getParentFile();
                if (dir != null && !dir.isDirectory()) {
                    dir.mkdirs();
                }
                Bitmap bmp = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888);
                android.graphics.Canvas c = new android.graphics.Canvas(bmp);
                c.drawColor(android.graphics.Color.BLACK);
                java.io.FileOutputStream os = new java.io.FileOutputStream(f);
                try {
                    bmp.compress(Bitmap.CompressFormat.PNG, 100, os);
                } finally {
                    os.close();
                    bmp.recycle();
                }
            } else if (f.exists()) {
                f.delete();
            }
            String msg = black ? "背景：纯黑（重启游戏后生效）" : "背景：默认图（重启游戏后生效）";
            android.widget.Toast.makeText(activity, msg, android.widget.Toast.LENGTH_SHORT).show();
        } catch (Throwable ignored) {
        }
    }
}
