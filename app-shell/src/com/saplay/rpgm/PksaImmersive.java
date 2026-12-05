package com.saplay.rpgm;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;

import java.lang.ref.WeakReference;

/**
 * Immersive-mode helper for the SAplay/mkxp shell.
 *
 * Why this class exists (measured on vivo V1824A / Android 11):
 *
 *  - SDLActivity.onCreate() ends with setWindowStyle(false). That call goes
 *    through sendCommand(), i.e. it is POSTED to the main looper, so it runs
 *    AFTER MainActivity.onCreate() -> applyFullscreen(). The command does
 *    addFlags(FLAG_FORCE_NOT_FULLSCREEN) + clearFlags(FLAG_FULLSCREEN) and
 *    setSystemUiVisibility(LAYOUT_STABLE). FLAG_FORCE_NOT_FULLSCREEN
 *    overrides FLAG_FULLSCREEN, so the status bar comes back and stays.
 *  - On the next onResume (home -> back) SDL does not post that command again,
 *    which is exactly why "background then foreground" looked fixed.
 *
 * So apply() must (a) clear the stale FORCE_NOT_FULLSCREEN flag, (b) ask for
 * immersive mode with the modern WindowInsetsController, and (c) re-apply
 * after the posted SDL command and after the launch transition settles.
 *
 * The class is compiled into classes2.dex by tools/build-standalone.ps1 and is
 * called from MainActivity.smali (see tools/patch_immersive.py) and from
 * DeployActivity.
 */
public final class PksaImmersive {

    private static final String TAG = "PKSA-Immersive";

    /** GamepadPrefs stores the player's screen options in this file. */
    private static final String PREFS = "saplay_gamepad";
    /** ScreenConfig.immersive default is true; same key/prefs as GamepadPrefs. */
    private static final String KEY_IMMERSIVE = "screen_immersive";

    /**
     * WindowManager.LayoutParams.FLAG_FORCE_NOT_FULLSCREEN (0x800).
     * Not exposed as a public constant on API 30+, hence the literal.
     */
    private static final int FLAG_FORCE_NOT_FULLSCREEN = 0x00000800;

    /**
     * Legacy immersive-sticky bit set, used below API 30 only:
     * LAYOUT_STABLE | LAYOUT_HIDE_NAVIGATION | LAYOUT_FULLSCREEN |
     * HIDE_NAVIGATION | FULLSCREEN | IMMERSIVE_STICKY.
     */
    private static final int SYSTEM_UI_IMMERSIVE_STICKY = 0x00001706;

    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static WeakReference<Activity> sActivity = new WeakReference<Activity>(null);

    private static final Runnable REAPPLY = new Runnable() {
        @Override
        public void run() {
            Activity a = sActivity.get();
            if (a != null && !a.isFinishing() && !a.isDestroyed()) {
                applyNow(a, isImmersive(a));
            }
        }
    };

    private PksaImmersive() {
    }

    /**
     * Apply the player's immersive preference and schedule re-applies.
     * Safe to call from onCreate/onResume/onWindowFocusChanged/onConfigurationChanged.
     */
    public static void apply(Activity activity) {
        if (activity == null) {
            return;
        }
        final boolean immersive = isImmersive(activity);
        sActivity = new WeakReference<Activity>(activity);
        applyNow(activity, immersive);

        /* The Gamepad is created during gameplay startup, so apply the global
         * hide once things have settled (d8 already sits near the 64K method
         * limit, so keep this to a single delayed runnable). */
        MAIN.postDelayed(new Runnable() {
            @Override
            public void run() {
                try {
                    PksaSettingsDialog.applyGlobalPadHide(activity);
                } catch (Throwable ignored) {
                }
            }
        }, 2500);

        // (1) Run behind the setWindowStyle(false) command SDL posted during
        //     super.onCreate (same looper, FIFO -> this message runs after it).
        // (2) Run after the activity transition / first traversal, which is
        //     where Android 11 re-evaluates system bar visibility.
        MAIN.removeCallbacks(REAPPLY);
        MAIN.post(REAPPLY);
        MAIN.postDelayed(REAPPLY, 300);
        MAIN.postDelayed(REAPPLY, 1200);
        Log.i(TAG, "apply: immersive=" + immersive + " sdk=" + Build.VERSION.SDK_INT);
    }

    /**
     * Called once at the very start of MainActivity.onCreate (smali patch).
     * Kept here so the smali only needs one stable helper class; DeployActivity
     * owns the fd and the once-only guard.
     */
    public static void markEngineStart(Activity activity) {
        try {
            DeployActivity.markEngineStart(activity);
        } catch (Throwable t) {
            Log.w(TAG, "fd attempt arm failed", t);
        }
    }

    /** Synchronous part: set window flags and request/restore system bars. */
    public static void applyNow(Activity activity, boolean immersive) {
        Window window = activity.getWindow();
        if (window == null) {
            return;
        }
        if (immersive && Build.VERSION.SDK_INT >= 24 && activity.isInMultiWindowMode()) {
            // Split screen / freeform: the game is resized by the system and
            // hiding the bars here would fight the window manager. MainActivity
            // handles the layout via pushRealScreenSize().
            Log.i(TAG, "skip: multi-window");
            return;
        }
        View decor = window.getDecorView();
        if (immersive) {
            // SDL's posted setWindowStyle(false) leaves this behind; while it is
            // set, FLAG_FULLSCREEN is ignored by the window manager.
            window.clearFlags(FLAG_FORCE_NOT_FULLSCREEN);
            window.addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);
            if (Build.VERSION.SDK_INT >= 30) {
                Api30.hide(window);
            } else {
                decor.setSystemUiVisibility(SYSTEM_UI_IMMERSIVE_STICKY);
            }
        } else {
            window.clearFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);
            window.addFlags(FLAG_FORCE_NOT_FULLSCREEN);
            if (Build.VERSION.SDK_INT >= 30) {
                Api30.show(window);
            } else {
                decor.setSystemUiVisibility(0);
            }
        }

        // fd-mode cold start can leave SDL's keyboard focus NULL even though the
        // Android window is focused (dumpsys input shows MainActivity as the
        // focused window, but keyevent / virtual-key input is dropped by SDL).
        // Re-assert focus once the surface is up; idempotent and safe to repeat.
        try {
            final Activity act = activity;
            MAIN.postDelayed(new Runnable() {
                @Override
                public void run() {
                    try {
                        View d = act.getWindow().getDecorView();
                        d.setFocusableInTouchMode(true);
                        d.requestFocus();
                    } catch (Throwable ignored) {
                    }
                    try {
                        Class<?> sdl = Class.forName("org.libsdl.app.SDLActivity");
                        sdl.getMethod("nativeFocusChanged", boolean.class).invoke(null, true);
                    } catch (Throwable ignored) {
                    }
                }
            }, 1500);
        } catch (Throwable ignored) {
        }
    }

    private static boolean isImmersive(Context context) {
        try {
            SharedPreferences p = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            return p.getBoolean(KEY_IMMERSIVE, true);
        } catch (Throwable t) {
            // Never let a prefs failure cost us the fullscreen window.
            return true;
        }
    }

    /**
     * API 30+ calls live in a nested class so ART on older devices never has to
     * resolve WindowInsetsController while verifying PksaImmersive.
     */
    private static final class Api30 {
        static void hide(Window window) {
            window.setDecorFitsSystemWindows(false);
            android.view.WindowInsetsController c = window.getInsetsController();
            if (c == null) {
                return;
            }
            c.setSystemBarsBehavior(
                    android.view.WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            c.hide(android.view.WindowInsets.Type.systemBars());
        }

        static void show(Window window) {
            window.setDecorFitsSystemWindows(true);
            android.view.WindowInsetsController c = window.getInsetsController();
            if (c != null) {
                c.show(android.view.WindowInsets.Type.systemBars());
            }
        }
    }
}