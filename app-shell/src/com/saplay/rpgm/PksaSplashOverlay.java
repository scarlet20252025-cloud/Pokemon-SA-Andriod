package com.saplay.rpgm;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.ImageView;

import java.io.File;

/**
 * Splash overlay shown while the engine initialises.
 *
 * SDL's SurfaceView is opaque from creation, so the theme background is hidden
 * for the ~5s the engine needs before its first frame. This overlay sits ON TOP
 * of the SurfaceView showing the same letterbox art, and is removed by the
 * engine's first-frame callback (native -> dismiss()) so the game appears
 * seamlessly.
 */
public final class PksaSplashOverlay {
    private static View sOverlay;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    private PksaSplashOverlay() {
    }

    private static Drawable loadArt(Activity a) {
        try {
            File user = new File(a.getFilesDir(), "game/pksa_bg_user.png");
            if (user.isFile()) {
                Bitmap bmp = BitmapFactory.decodeFile(user.getAbsolutePath());
                if (bmp != null) {
                    return new BitmapDrawable(a.getResources(), bmp);
                }
            }
        } catch (Throwable ignored) {
        }
        try {
            int id = a.getResources().getIdentifier("pksa_bg", "drawable",
                    a.getPackageName());
            if (id != 0) {
                return a.getResources().getDrawable(id, null);
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    /** Add the overlay to the activity's decor view (above the SurfaceView). */
    public static void install(final Activity activity) {
        if (activity == null) {
            return;
        }
        try {
            final ViewGroup decor = (ViewGroup) activity.getWindow().getDecorView();
            final Drawable art = loadArt(activity);
            ImageView iv = new ImageView(activity);
            iv.setScaleType(ImageView.ScaleType.FIT_XY);
            if (art != null) {
                iv.setImageDrawable(art);
            } else {
                iv.setBackgroundColor(Color.BLACK);
            }
            iv.setLayoutParams(new FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT,
                    FrameLayout.LayoutParams.MATCH_PARENT));
            decor.addView(iv);
            sOverlay = iv;
            /* Fallback: the native first-frame callback runs on an SDL thread
             * where FindClass() can return null (no Java class loader), so
             * also remove the overlay after 6s no matter what (engine usually presents by ~5s). */
            MAIN.postDelayed(new Runnable() {
                @Override
                public void run() {
                    dismiss();
                }
            }, 6000);
        } catch (Throwable ignored) {
        }
    }

    /** Called from native once the engine has presented its first frame. */
    public static void dismiss() {
        MAIN.post(new Runnable() {
            @Override
            public void run() {
                try {
                    View v = sOverlay;
                    sOverlay = null;
                    if (v != null) {
                        ViewGroup parent = (ViewGroup) v.getParent();
                        if (parent != null) {
                            parent.removeView(v);
                        }
                    }
                } catch (Throwable ignored) {
                }
            }
        });
    }
}