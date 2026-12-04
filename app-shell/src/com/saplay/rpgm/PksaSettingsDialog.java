package com.saplay.rpgm;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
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
 * SAplay settings sheet, Pokemon-themed.
 *
 * Layout: gradient background, rounded cards per group, red/yellow headers,
 * one add*() call per row so the menu stays editable in a single file.
 * Groups: 背景 / 虚拟按键 / 存档 / 云存档 / 其它.
 *
 * Save import/export uses SAF via PksaFilePicker; cloud save is backed by the
 * thin HTTP API (server/ dir) and stores a token in SharedPreferences.
 */
public final class PksaSettingsDialog {
    private static final String PREFS = "pksa_cloud";
    private static final String KEY_TOKEN = "token";
    private static final String KEY_USER = "user";

    private static final int BG_DARK = Color.rgb(18, 20, 38);
    private static final int BG_CARD = 0xF21E2138;
    private static final int ACCENT_RED = Color.rgb(238, 78, 78);
    private static final int ACCENT_YELLOW = Color.rgb(255, 203, 5);
    private static final int TEXT_MAIN = Color.rgb(240, 240, 245);
    private static final int TEXT_DIM = Color.rgb(170, 175, 195);

    private PksaSettingsDialog() {
    }

    private static int dp(Activity a, int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                a.getResources().getDisplayMetrics());
    }

    // ---------------------------------------------------------------- style ---
    private static GradientDrawable cardBg(Activity a) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(BG_CARD);
        d.setCornerRadius(dp(a, 14));
        d.setStroke(dp(a, 1), 0x33FFFFFF);
        return d;
    }

    private static GradientDrawable buttonBg(Activity a, int color) {
        GradientDrawable d = new GradientDrawable(
                GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{color, blend(color, Color.BLACK, 0.25f)});
        d.setCornerRadius(dp(a, 12));
        return d;
    }

    private static int blend(int c1, int c2, float ratio) {
        float ir = 1.0f - ratio;
        int r = (int) (Color.red(c1) * ir + Color.red(c2) * ratio);
        int g = (int) (Color.green(c1) * ir + Color.green(c2) * ratio);
        int b = (int) (Color.blue(c1) * ir + Color.blue(c2) * ratio);
        return Color.rgb(r, g, b);
    }

    private static LinearLayout newCard(Activity a) {
        LinearLayout card = new LinearLayout(a);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(a, 14), dp(a, 10), dp(a, 14), dp(a, 12));
        card.setBackground(cardBg(a));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(a, 12);
        card.setLayoutParams(lp);
        return card;
    }

    private static void addCardTitle(Activity a, LinearLayout card, String text, int color) {
        TextView tv = new TextView(a);
        tv.setText(text);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        tv.setTextColor(color);
        tv.setPadding(0, 0, 0, dp(a, 6));
        card.addView(tv);
    }

    private static void addRow(Activity a, LinearLayout card, String label, String value,
                               final Runnable action) {
        LinearLayout row = new LinearLayout(a);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(android.view.Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(a, 10), 0, dp(a, 10));
        TextView l = new TextView(a);
        l.setText(label);
        l.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        l.setTextColor(TEXT_MAIN);
        l.setLayoutParams(new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        row.addView(l);
        if (value != null) {
            TextView v = new TextView(a);
            v.setText(value);
            v.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            v.setTextColor(TEXT_DIM);
            row.addView(v);
        }
        if (action != null) {
            row.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    try {
                        action.run();
                    } catch (Throwable ignored) {
                    }
                }
            });
            row.setBackground(null);
        }
        card.addView(row);
        TextView line = new TextView(a);
        line.setHeight(dp(a, 1));
        line.setBackgroundColor(0x22FFFFFF);
        card.addView(line);
    }

    private static void addFilledButton(Activity a, LinearLayout card, String label, int color,
                                        final Runnable action) {
        Button b = new Button(a);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        b.setBackground(buttonBg(a, color));
        b.setPadding(dp(a, 8), 0, dp(a, 8), 0);
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    action.run();
                } catch (Throwable ignored) {
                }
            }
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(a, 44));
        lp.topMargin = dp(a, 6);
        b.setLayoutParams(lp);
        card.addView(b);
    }

    private interface IntConsumer {
        void accept(int value);
    }

    private static void addSlider(Activity a, LinearLayout card, String label, int min, int max,
                                  int value, final IntConsumer onChange) {
        final TextView tv = new TextView(a);
        tv.setText(label + "：" + value);
        tv.setTextColor(TEXT_MAIN);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        tv.setPadding(0, dp(a, 6), 0, 0);
        card.addView(tv);
        SeekBar sb = new SeekBar(a);
        sb.setMax(Math.max(1, max - min));
        sb.setProgress(Math.max(0, Math.min(max - min, value - min)));
        sb.setProgressTintList(android.content.res.ColorStateList.valueOf(ACCENT_RED));
        sb.setThumbTintList(android.content.res.ColorStateList.valueOf(ACCENT_YELLOW));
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
        card.addView(sb);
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

    private static String keyLabel(int code) {
        if (code >= 0 && code <= 0x200) {
            try {
                return KeyEvent.keyCodeToString(code);
            } catch (Throwable ignored) {
            }
        }
        return "slot " + code;
    }

    // ----------------------------------------------------------- background ---
    private static File userBgFile(Activity a) {
        return new File(a.getFilesDir(), "game/pksa_bg_user.png");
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
            PksaBackground.apply(a);
            Toast.makeText(a, black ? "背景：纯黑（重启生效）" : "背景：默认图（重启生效）",
                    Toast.LENGTH_SHORT).show();
        } catch (Throwable ignored) {
        }
    }

    // ------------------------------------------------------------- cloud UI ---
    private static String cloudUser(Activity a) {
        try {
            return a.getSharedPreferences(PREFS, 0).getString(KEY_USER, null);
        } catch (Throwable t) {
            return null;
        }
    }

    private static boolean cloudLoggedIn(Activity a) {
        try {
            return a.getSharedPreferences(PREFS, 0).getString(KEY_TOKEN, null) != null;
        } catch (Throwable t) {
            return false;
        }
    }

    private static void toast(Activity a, String s) {
        Toast.makeText(a, s, Toast.LENGTH_SHORT).show();
    }

    private static void showCloudLogin(final Activity a, final boolean register) {
        final LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(a, 18), dp(a, 10), dp(a, 18), dp(a, 10));
        final android.widget.EditText user = new android.widget.EditText(a);
        user.setHint("用户名");
        final android.widget.EditText pass = new android.widget.EditText(a);
        pass.setHint("密码");
        pass.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        box.addView(user);
        box.addView(pass);
        new AlertDialog.Builder(a)
                .setTitle(register ? "注册账号" : "登录云存档")
                .setView(box)
                .setPositiveButton("确定", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        String u = user.getText().toString().trim();
                        String p = pass.getText().toString();
                        if (u.isEmpty() || p.isEmpty()) {
                            toast(a, "用户名/密码不能为空");
                            return;
                        }
                        /* HTTP call is wired by PksaCloud (next step); for now
                         * store locally so the UI flow can be exercised. */
                        a.getSharedPreferences(PREFS, 0).edit()
                                .putString(KEY_USER, u)
                                .putString(KEY_TOKEN, "local-" + System.currentTimeMillis())
                                .apply();
                        toast(a, (register ? "注册成功（离线占位）" : "已登录（离线占位）") + "：" + u);
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    // ------------------------------------------------------------- import/export ---
    private static void exportSave(final Activity a) {
        try {
            PksaFilePicker.exportSaveDir(a, new File(a.getFilesDir(), "game/存档"));
        } catch (Throwable t) {
            toast(a, "导出失败：" + t.getMessage());
        }
    }

    private static void importSave(final Activity a) {
        try {
            PksaFilePicker.importSaveDir(a, new File(a.getFilesDir(), "game/存档"));
        } catch (Throwable t) {
            toast(a, "导入失败：" + t.getMessage());
        }
    }

    // ------------------------------------------------------------------ show ---
    public static void show(final Activity activity) {
        if (activity == null) {
            return;
        }
        final Object cfg = config(activity);

        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        GradientDrawable bg = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{BG_DARK, Color.rgb(30, 22, 46), Color.rgb(40, 20, 30)});
        scroll.setBackground(bg);

        LinearLayout root = new LinearLayout(activity);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(activity, 16);
        root.setPadding(pad, pad, pad, pad);
        scroll.addView(root);

        // header
        TextView title = new TextView(activity);
        title.setText("宝可梦SA · 设置");
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22);
        title.setTextColor(ACCENT_YELLOW);
        title.setPadding(dp(activity, 4), dp(activity, 4), 0, dp(activity, 14));
        root.addView(title);

        // ---- background card
        LinearLayout bgCard = newCard(activity);
        addCardTitle(activity, bgCard, "背景", ACCENT_RED);
        addRow(activity, bgCard, "使用默认背景图", null, new Runnable() {
            public void run() {
                setBg(activity, false);
            }
        });
        addRow(activity, bgCard, "无背景（纯黑）", null, new Runnable() {
            public void run() {
                setBg(activity, true);
            }
        });
        root.addView(bgCard);

        // ---- gamepad card
        LinearLayout padCard = newCard(activity);
        addCardTitle(activity, padCard, "虚拟按键", ACCENT_RED);
        if (cfg != null) {
            addSlider(activity, padCard, "手柄大小", 50, 220, getScale(cfg), new IntConsumer() {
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
        addSlider(activity, padCard, "按键不透明度", 40, 255, PksaGamepadAlpha.getAlpha(activity),
                new IntConsumer() {
                    public void accept(int value) {
                        try {
                            activity.getSharedPreferences(PksaGamepadAlpha.PREFS, 0)
                                    .edit().putInt(PksaGamepadAlpha.KEY, value).apply();
                            Object gp = gamepad(activity);
                            if (gp != null) {
                                PksaGamepadAlpha.applyToGamepad(gp);
                            }
                        } catch (Throwable ignored) {
                        }
                    }
                });
        addRow(activity, padCard, "按键绑定（原版）", null, new Runnable() {
            public void run() {
                try {
                    activity.getClass().getMethod("pksaOpenStockSettings").invoke(activity);
                } catch (Throwable ignored) {
                }
            }
        });
        root.addView(padCard);

        // ---- save import/export card
        LinearLayout saveCard = newCard(activity);
        addCardTitle(activity, saveCard, "存档", ACCENT_RED);
        addRow(activity, saveCard, "导出存档（备份到本机）", null, new Runnable() {
            public void run() {
                exportSave(activity);
            }
        });
        addRow(activity, saveCard, "导入存档（从本机恢复）", null, new Runnable() {
            public void run() {
                importSave(activity);
            }
        });
        root.addView(saveCard);

        // ---- cloud card
        LinearLayout cloudCard = newCard(activity);
        addCardTitle(activity, cloudCard, "云存档", ACCENT_RED);
        String user = cloudUser(activity);
        addRow(activity, cloudCard, "账号",
                cloudLoggedIn(activity) ? (user == null ? "已登录" : user) : "未登录", null);
        addFilledButton(activity, cloudCard, cloudLoggedIn(activity) ? "退出登录" : "登录", ACCENT_RED,
                new Runnable() {
                    public void run() {
                        if (cloudLoggedIn(activity)) {
                            activity.getSharedPreferences(PREFS, 0).edit().clear().apply();
                            toast(activity, "已退出登录");
                        } else {
                            showCloudLogin(activity, false);
                        }
                    }
                });
        if (!cloudLoggedIn(activity)) {
            addFilledButton(activity, cloudCard, "注册新账号", ACCENT_YELLOW, new Runnable() {
                public void run() {
                    showCloudLogin(activity, true);
                }
            });
        }
        addRow(activity, cloudCard, "上传存档到云端", null, new Runnable() {
            public void run() {
                PksaCloud.upload(activity);
            }
        });
        addRow(activity, cloudCard, "从云端下载存档", null, new Runnable() {
            public void run() {
                PksaCloud.download(activity);
            }
        });
        root.addView(cloudCard);

        // ---- misc card
        LinearLayout miscCard = newCard(activity);
        addCardTitle(activity, miscCard, "其它", ACCENT_RED);
        addRow(activity, miscCard, "退出游戏", null, new Runnable() {
            public void run() {
                activity.finishAffinity();
            }
        });
        root.addView(miscCard);

        new AlertDialog.Builder(activity)
                .setView(scroll)
                .setNegativeButton("关闭", null)
                .show();
    }
}