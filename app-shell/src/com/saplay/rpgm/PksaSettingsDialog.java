package com.saplay.rpgm;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.util.TypedValue;
import android.view.KeyEvent;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/**
 * Full Java replacement for the stock SAplay settings sheet (GamepadSettings).
 *
 * Original options rebuilt here, plus a background switch; every entry is one
 * add*() call so extending the sheet is a single-file edit:
 *   - background: default art / pure black (files/game/pksa_bg_user.png)
 *   - virtual pad scale (GamepadConfig.scale, persisted via GamepadPrefs.save)
 *   - pad opacity (SharedPreferences pksa_bg/gamepad_alpha)
 *   - physical key binding (GamepadConfig.keys[slot], captured by a listening dialog)
 *   - stock dialog fallback, exit game, close
 *
 * The gear button opens this sheet; MainActivity.pksaOpenStockSettings() still
 * opens the original dialog as a fallback.
 */
public final class PksaSettingsDialog {
    private static final String PREFS_ALPHA = "pksa_bg";
    private static final String KEY_ALPHA = "gamepad_alpha";
    private static final String USER_BG = "pksa_bg_user.png";

    private PksaSettingsDialog() {
    }

    private static int dp(Activity a, int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                a.getResources().getDisplayMetrics());
    }

    private static void addSection(LinearLayout root, Activity a, String title) {
        TextView tv = new TextView(a);
        tv.setText(title);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        tv.setTextColor(Color.WHITE);
        tv.setPadding(0, dp(a, 14), 0, dp(a, 4));
        root.addView(tv);
    }

    private static void addButton(LinearLayout root, Activity a, String label, final Runnable action) {
        Button b = new Button(a);
        b.setText(label);
        b.setAllCaps(false);
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    action.run();
                } catch (Throwable ignored) {
                }
            }
        });
        root.addView(b);
    }

    private interface IntConsumer {
        void accept(int value);
    }

    private static void addSlider(LinearLayout root, Activity a, String label, int min, int max,
                                  int value, final IntConsumer onChange) {
        final TextView tv = new TextView(a);
        tv.setText(label + "：" + value);
        tv.setTextColor(Color.WHITE);
        tv.setPadding(0, dp(a, 10), 0, 0);
        root.addView(tv);
        SeekBar sb = new SeekBar(a);
        sb.setMax(Math.max(1, max - min));
        sb.setProgress(Math.max(0, Math.min(max - min, value - min)));
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                int v = min + progress;
                tv.setText(label + "：" + v);
                if (fromUser) {
                    try {
                        onChange.accept(v);
                    } catch (Throwable ignored) {
                    }
                }
            }

            @Override
            public void onStartTrackingTouch(SeekBar seekBar) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar seekBar) {
            }
        });
        root.addView(sb);
    }

    // ---------------------------------------------------------------- refs ---
    private static Object config(Activity a) {
        try {
            Field f = a.getClass().getDeclaredField("mGamepadConfig");
            f.setAccessible(true);
            return f.get(a);
        } catch (Throwable t) {
            return null;
        }
    }

    private static Object gamepad(Activity a) {
        try {
            Field f = a.getClass().getDeclaredField("mGamepad");
            f.setAccessible(true);
            return f.get(a);
        } catch (Throwable t) {
            return null;
        }
    }

    private static void savePrefs(Activity a) {
        try {
            Object cfg = config(a);
            if (cfg == null) {
                return;
            }
            Class<?> prefs = Class.forName("com.saplay.rpgm.gamepad.GamepadPrefs");
            Method save = prefs.getMethod("save", android.content.Context.class, cfg.getClass());
            save.invoke(null, a, cfg);
        } catch (Throwable ignored) {
        }
    }

    private static int getScale(Object cfg) {
        try {
            Field f = cfg.getClass().getDeclaredField("scale");
            f.setAccessible(true);
            return f.getInt(cfg);
        } catch (Throwable t) {
            return 100;
        }
    }

    private static void setScale(Object cfg, int value) {
        try {
            Field f = cfg.getClass().getDeclaredField("scale");
            f.setAccessible(true);
            f.setInt(cfg, value);
        } catch (Throwable ignored) {
        }
    }

    private static int getAlpha(Activity a) {
        try {
            return a.getSharedPreferences(PREFS_ALPHA, 0).getInt(KEY_ALPHA, 255);
        } catch (Throwable t) {
            return 255;
        }
    }

    // ------------------------------------------------------------ background ---
    private static File userBgFile(Activity a) {
        return new File(a.getFilesDir(), "game/" + USER_BG);
    }

    private static void setBg(Activity a, boolean black) {
        try {
            File f = userBgFile(a);
            if (black) {
                File dir = f.getParentFile();
                if (dir != null && !dir.isDirectory()) {
                    dir.mkdirs();
                }
                Bitmap bmp = Bitmap.createBitmap(8, 8, Bitmap.Config.ARGB_8888);
                Canvas c = new Canvas(bmp);
                c.drawColor(Color.BLACK);
                FileOutputStream os = new FileOutputStream(f);
                try {
                    bmp.compress(Bitmap.CompressFormat.PNG, 100, os);
                } finally {
                    os.close();
                    bmp.recycle();
                }
            } else if (f.exists()) {
                f.delete();
            }
            Toast.makeText(a, black ? "背景：纯黑（重启生效）" : "背景：默认图（重启生效）",
                    Toast.LENGTH_SHORT).show();
        } catch (Throwable ignored) {
        }
    }

    // ---------------------------------------------------------- key binding ---
    private static String keyLabel(int code) {
        if (code >= 0 && code <= 0x200) {
            try {
                return KeyEvent.keyCodeToString(code);
            } catch (Throwable ignored) {
            }
        }
        if (code == 0x3e8) return "方向上";
        if (code == 0x3e9) return "方向下";
        if (code == 0x3ea) return "方向左";
        if (code == 0x3eb) return "方向右";
        return "未绑定(" + code + ")";
    }

    private interface KeyConsumer {
        void accept(int code);
    }

    /** Modal "press a physical key" dialog. */
    private static void askKey(final Activity a, String hintText, final KeyConsumer consumer) {
        final TextView hint = new TextView(a);
        hint.setText("请按下要绑定的物理按键…\n（" + hintText + "）");
        hint.setTextColor(Color.WHITE);
        hint.setPadding(dp(a, 20), dp(a, 20), dp(a, 20), dp(a, 20));
        final AlertDialog dlg = new AlertDialog.Builder(a)
                .setTitle("按键绑定")
                .setView(hint)
                .setNegativeButton("取消", null)
                .create();
        dlg.setOnKeyListener(new DialogInterface.OnKeyListener() {
            @Override
            public boolean onKey(DialogInterface d, int keyCode, KeyEvent event) {
                if (event.getAction() == KeyEvent.ACTION_DOWN && keyCode != KeyEvent.KEYCODE_BACK) {
                    try {
                        consumer.accept(keyCode);
                    } catch (Throwable ignored) {
                    }
                    dlg.dismiss();
                    return true;
                }
                return false;
            }
        });
        dlg.show();
    }

    private static void bindKey(Activity a, int slot) {
        final Object cfg = config(a);
        if (cfg == null) {
            return;
        }
        String label;
        try {
            Field keys = cfg.getClass().getDeclaredField("keys");
            keys.setAccessible(true);
            int[] arr = (int[]) keys.get(cfg);
            label = keyLabel(arr != null && slot < arr.length ? arr[slot] : -1);
        } catch (Throwable t) {
            label = "slot " + slot;
        }
        askKey(a, "槽位 " + slot + "，当前 " + label, new KeyConsumer() {
            @Override
            public void accept(int code) {
                try {
                    Field keys = cfg.getClass().getDeclaredField("keys");
                    keys.setAccessible(true);
                    int[] arr = (int[]) keys.get(cfg);
                    if (arr != null && slot < arr.length) {
                        arr[slot] = code;
                    }
                    savePrefs(a);
                    Object gp = gamepad(a);
                    if (gp != null) {
                        try {
                            gp.getClass().getMethod("applyConfig").invoke(gp);
                        } catch (Throwable ignored) {
                        }
                    }
                    Toast.makeText(a, "已绑定 " + keyLabel(code), Toast.LENGTH_SHORT).show();
                } catch (Throwable ignored) {
                }
            }
        });
    }

    // ------------------------------------------------------------------ show ---
    public static void show(final Activity activity) {
        if (activity == null) {
            return;
        }
        final Object cfg = config(activity);
        final LinearLayout root = new LinearLayout(activity);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(activity, 18);
        root.setPadding(pad, pad, pad, pad);
        root.setBackgroundColor(0xF0202020);

        addSection(root, activity, "背景");
        addButton(root, activity, "使用默认背景图", new Runnable() {
            public void run() {
                setBg(activity, false);
            }
        });
        addButton(root, activity, "无背景（纯黑）", new Runnable() {
            public void run() {
                setBg(activity, true);
            }
        });

        addSection(root, activity, "虚拟按键");
        if (cfg != null) {
            addSlider(root, activity, "手柄大小", 50, 220, getScale(cfg), new IntConsumer() {
                public void accept(int value) {
                    setScale(cfg, value);
                    savePrefs(activity);
                    try {
                        Object gp = gamepad(activity);
                        if (gp != null) {
                            gp.getClass().getMethod("applyConfig").invoke(gp);
                        }
                    } catch (Throwable ignored) {
                    }
                }
            });
        }
        addSlider(root, activity, "按键不透明度", 40, 255, getAlpha(activity), new IntConsumer() {
            public void accept(int value) {
                try {
                    activity.getSharedPreferences(PREFS_ALPHA, 0)
                            .edit().putInt(KEY_ALPHA, value).apply();
                    Object gp = gamepad(activity);
                    if (gp != null) {
                        PksaGamepadAlpha.applyToGamepad(gp);
                    }
                } catch (Throwable ignored) {
                }
            }
        });

        addSection(root, activity, "按键绑定");
        if (cfg != null) {
            int count = 14;
            try {
                Field c = cfg.getClass().getDeclaredField("keys");
                c.setAccessible(true);
                int[] arr = (int[]) c.get(cfg);
                if (arr != null) {
                    count = arr.length;
                }
            } catch (Throwable ignored) {
            }
            for (int i = 0; i < count; i++) {
                final int slot = i;
                String label;
                try {
                    Field keys = cfg.getClass().getDeclaredField("keys");
                    keys.setAccessible(true);
                    int[] arr = (int[]) keys.get(cfg);
                    label = "槽位 " + slot + "：" + keyLabel(arr != null && slot < arr.length ? arr[slot] : -1);
                } catch (Throwable t) {
                    label = "槽位 " + slot;
                }
                addButton(root, activity, label, new Runnable() {
                    public void run() {
                        bindKey(activity, slot);
                    }
                });
            }
        }

        addSection(root, activity, "其它");
        addButton(root, activity, "原版设置（备用入口）", new Runnable() {
            public void run() {
                try {
                    activity.getClass().getMethod("pksaOpenStockSettings").invoke(activity);
                } catch (Throwable ignored) {
                }
            }
        });
        addButton(root, activity, "退出游戏", new Runnable() {
            public void run() {
                activity.finishAffinity();
            }
        });

        ScrollView scroll = new ScrollView(activity);
        scroll.addView(root);
        int h = (int) (activity.getResources().getDisplayMetrics().heightPixels * 0.72f);
        scroll.setLayoutParams(new android.view.ViewGroup.LayoutParams(
                android.view.ViewGroup.LayoutParams.MATCH_PARENT, h));
        AlertDialog dialog = new AlertDialog.Builder(activity)
                .setTitle("宝可梦SA 设置")
                .setView(scroll)
                .setNegativeButton("关闭", null)
                .show();
        /* setView() replaces the view's LayoutParams with a wrap-content one, so
         * the height must be re-applied after show() or the sheet cannot
         * scroll and the lower entries stay clipped. */
        try {
            android.view.ViewGroup.LayoutParams lp = scroll.getLayoutParams();
            if (lp != null) {
                lp.height = h;
                scroll.setLayoutParams(lp);
                scroll.requestLayout();
            }
        } catch (Throwable ignored) {
        }
    }
}