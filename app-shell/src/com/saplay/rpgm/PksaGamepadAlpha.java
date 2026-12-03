package com.saplay.rpgm;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.view.View;
import android.widget.SeekBar;

import java.lang.reflect.Field;

/**
 * Virtual gamepad opacity: the on-screen buttons are a shell ViewGroup
 * (com.saplay.rpgm.gamepad.Gamepad) whose button array is not exposed, so the
 * alpha is applied reflectively. The chosen value lives in SharedPreferences
 * and is re-applied on every launch and right after the dialog closes.
 */
public final class PksaGamepadAlpha {
    public static final String PREFS = "pksa_bg";
    public static final String KEY = "gamepad_alpha";

    private PksaGamepadAlpha() {
    }

    public static int getAlpha(Context context) {
        try {
            return context.getSharedPreferences(PREFS, 0).getInt(KEY, 255);
        } catch (Throwable t) {
            return 255;
        }
    }

    /** Set alpha on every non-null GamepadButton of a Gamepad instance. */
    public static void applyToGamepad(Object gamepad) {
        if (gamepad == null) {
            return;
        }
        try {
            Context context = ((View) gamepad).getContext();
            float alpha = getAlpha(context) / 255.0f;
            Field f = gamepad.getClass().getDeclaredField("mButtons");
            f.setAccessible(true);
            Object[] buttons = (Object[]) f.get(gamepad);
            if (buttons == null) {
                return;
            }
            for (Object b : buttons) {
                if (b instanceof View) {
                    ((View) b).setAlpha(alpha);
                }
            }
        } catch (Throwable ignored) {
        }
    }

    private static void reapply(Activity activity) {
        try {
            Field gf = activity.getClass().getDeclaredField("mGamepad");
            gf.setAccessible(true);
            applyToGamepad(gf.get(activity));
        } catch (Throwable ignored) {
        }
    }

    /** Opacity dialog (0..255); persists and re-applies immediately. */
    public static void showSettings(final Activity activity) {
        if (activity == null) {
            return;
        }
        try {
            final SeekBar bar = new SeekBar(activity);
            bar.setMax(255);
            bar.setProgress(getAlpha(activity));
            new AlertDialog.Builder(activity)
                    .setTitle("按键不透明度 (" + getAlpha(activity) + ")")
                    .setView(bar)
                    .setPositiveButton("保存", new DialogInterface.OnClickListener() {
                        @Override
                        public void onClick(DialogInterface dialog, int which) {
                            int v = bar.getProgress();
                            try {
                                activity.getSharedPreferences(PREFS, 0)
                                        .edit().putInt(KEY, v).apply();
                            } catch (Throwable ignored) {
                            }
                            reapply(activity);
                        }
                    })
                    .setNegativeButton("取消", null)
                    .show();
        } catch (Throwable ignored) {
        }
    }
}