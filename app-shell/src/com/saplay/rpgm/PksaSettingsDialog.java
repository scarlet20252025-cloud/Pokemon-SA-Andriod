package com.saplay.rpgm;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;

/**
 * SAplay settings sheet — sidebar layout.
 *
 * Left: a narrow navigation rail (外观 / 控制 / 存档 / 云存档 / 其它).
 * Right: the selected page, scrolling on its own.
 * Header: one compact 46dp strip so the content keeps the space.
 *
 * Everything the stock menu offered is folded in here: background, picture
 * orientation / fullscreen, gamepad scale / opacity / diagonal / dpad /
 * vibration / physical controller, per-slot rebinding (through the stock
 * picker, not the stock menu), save export/import, cloud save, quit-to-menu.
 */
public final class PksaSettingsDialog {
    private static final String PREFS = "pksa_cloud";
    private static final String KEY_TOKEN = "token";
    private static final String KEY_USER = "user";

    private static final int BG = Color.rgb(14, 13, 17);
    private static final int RAIL = Color.rgb(21, 20, 26);
    private static final int SURFACE = Color.rgb(30, 28, 37);
    private static final int TEXT = Color.rgb(233, 229, 237);
    private static final int MUTED = Color.rgb(146, 143, 156);
    private static final int PRIMARY = Color.rgb(227, 53, 13);

    private static final int C_APPEAR = Color.rgb(227, 53, 13);
    private static final int C_CONTROL = Color.rgb(255, 203, 5);
    private static final int C_SAVE = Color.rgb(76, 154, 255);
    private static final int C_CLOUD = Color.rgb(155, 123, 255);
    private static final int C_MISC = Color.rgb(125, 122, 136);

    private static final int I_BG = 0;
    private static final int I_PAD = 1;
    private static final int I_SAVE = 2;
    private static final int I_CLOUD = 3;
    private static final int I_MISC = 4;
    private static final int I_USER = 5;
    private static final int I_SCREEN = 6;
    private static final int I_KEY = 7;
    private static final int I_PADX = 8;
    private static final int I_POWER = 9;

    private static final String[] TAB_NAMES = {"外观", "控制", "按键", "存档", "云存档", "其它"};
    private static final int[] TAB_ICONS = {I_BG, I_PAD, I_KEY, I_SAVE, I_CLOUD, I_MISC};
    private static final int[] TAB_TINTS = {C_APPEAR, C_CONTROL, C_CONTROL, C_SAVE, C_CLOUD, C_MISC};

    private static final int HEAD_H = 46;   /* dp */
    private static final int RAIL_W = 152;  /* dp */
    private static final int ROW_H = 54;    /* dp */

    private PksaSettingsDialog() {
    }

    private static int dp(Activity a, int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                a.getResources().getDisplayMetrics());
    }

    private static GradientDrawable round(Activity a, int color, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(a, radiusDp));
        return d;
    }

    private static int withAlpha(int color, int alpha) {
        return (color & 0x00FFFFFF) | (alpha << 24);
    }

    // ------------------------------------------------------------- widgets ---

    private static LinearLayout card(Activity a) {
        LinearLayout c = new LinearLayout(a);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setBackground(round(a, SURFACE, 16));
        c.setClipToOutline(true);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(a, 14);
        c.setLayoutParams(lp);
        return c;
    }

    private static TextView pageTitle(Activity a, String text) {
        TextView tv = new TextView(a);
        tv.setText(text);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 19);
        tv.setTextColor(TEXT);
        tv.setPadding(dp(a, 2), dp(a, 2), 0, dp(a, 14));
        return tv;
    }

    private static View divider(Activity a) {
        View v = new View(a);
        v.setBackgroundColor(0x12FFFFFF);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(a, 1));
        lp.leftMargin = dp(a, 60);
        v.setLayoutParams(lp);
        return v;
    }

    private static View iconTile(final Activity a, final int tint, final int kind) {
        final int size = dp(a, 32);
        View v = new View(a) {
            @Override
            protected void onDraw(Canvas c) {
                float w = getWidth(), h = getHeight();
                Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
                p.setColor(withAlpha(tint, 0x3A));
                c.drawRoundRect(new RectF(0, 0, w, h), w * 0.28f, w * 0.28f, p);

                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(Math.max(1.8f, w * 0.066f));
                p.setStrokeCap(Paint.Cap.ROUND);
                p.setStrokeJoin(Paint.Join.ROUND);
                p.setColor(Color.WHITE);
                float cx = w / 2f, cy = h / 2f, r = w * 0.27f;

                switch (kind) {
                    case I_BG:
                        c.drawRoundRect(new RectF(cx - r, cy - r * 0.8f, cx + r, cy + r * 0.8f),
                                r * 0.3f, r * 0.3f, p);
                        c.drawLine(cx - r, cy + r * 0.25f, cx + r, cy - r * 0.5f, p);
                        break;
                    case I_PAD:
                        c.drawCircle(cx, cy, r * 0.8f, p);
                        c.drawLine(cx, cy - r * 0.45f, cx, cy - r * 0.15f, p);
                        c.drawLine(cx - r * 0.45f, cy, cx - r * 0.15f, cy, p);
                        c.drawLine(cx + r * 0.15f, cy, cx + r * 0.45f, cy, p);
                        c.drawLine(cx, cy + r * 0.15f, cx, cy + r * 0.45f, p);
                        break;
                    case I_SAVE:
                        c.drawLine(cx, cy - r, cx, cy + r * 0.3f, p);
                        c.drawLine(cx, cy + r * 0.3f, cx - r * 0.42f, cy - r * 0.12f, p);
                        c.drawLine(cx, cy + r * 0.3f, cx + r * 0.42f, cy - r * 0.12f, p);
                        c.drawLine(cx - r * 0.7f, cy + r * 0.9f, cx + r * 0.7f, cy + r * 0.9f, p);
                        break;
                    case I_CLOUD:
                        c.drawCircle(cx - r * 0.42f, cy + r * 0.08f, r * 0.40f, p);
                        c.drawCircle(cx + r * 0.08f, cy - r * 0.16f, r * 0.52f, p);
                        c.drawCircle(cx + r * 0.52f, cy + r * 0.16f, r * 0.34f, p);
                        c.drawLine(cx - r * 0.8f, cy + r * 0.78f, cx + r * 0.8f, cy + r * 0.78f, p);
                        break;
                    case I_USER:
                        c.drawCircle(cx, cy - r * 0.32f, r * 0.40f, p);
                        c.drawArc(new RectF(cx - r * 0.72f, cy + r * 0.04f,
                                cx + r * 0.72f, cy + r * 1.40f), 180, 180, false, p);
                        break;
                    case I_SCREEN:
                        c.drawRoundRect(new RectF(cx - r, cy - r * 0.72f, cx + r, cy + r * 0.72f),
                                r * 0.22f, r * 0.22f, p);
                        c.drawLine(cx - r * 0.45f, cy + r * 0.98f, cx + r * 0.45f, cy + r * 0.98f, p);
                        break;
                    case I_KEY:
                        c.drawCircle(cx, cy, r * 0.95f, p);
                        c.drawLine(cx - r * 0.36f, cy, cx + r * 0.36f, cy, p);
                        c.drawLine(cx, cy - r * 0.36f, cx, cy + r * 0.36f, p);
                        break;
                    case I_PADX:
                        c.drawRoundRect(new RectF(cx - r, cy - r * 0.62f, cx + r, cy + r * 0.62f),
                                r * 0.3f, r * 0.3f, p);
                        c.drawLine(cx - r * 0.5f, cy, cx - r * 0.15f, cy, p);
                        c.drawCircle(cx + r * 0.42f, cy - r * 0.2f, r * 0.14f, p);
                        break;
                    case I_POWER:
                        c.drawArc(new RectF(cx - r * 0.85f, cy - r * 0.75f,
                                cx + r * 0.85f, cy + r * 0.95f), -60, 300, false, p);
                        c.drawLine(cx, cy - r * 1.0f, cx, cy - r * 0.2f, p);
                        break;
                    default:
                        c.drawCircle(cx - r * 0.6f, cy, r * 0.15f, p);
                        c.drawCircle(cx, cy, r * 0.15f, p);
                        c.drawCircle(cx + r * 0.6f, cy, r * 0.15f, p);
                        break;
                }
            }
        };
        v.setLayoutParams(new LinearLayout.LayoutParams(size, size));
        return v;
    }

    /** Plain row: icon + label + value + chevron. */
    private static void row(Activity a, LinearLayout parent, int tint, int icon,
                            String title, String value, final Runnable action) {
        LinearLayout r = new LinearLayout(a);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(dp(a, 14), 0, dp(a, 12), 0);
        r.setMinimumHeight(dp(a, ROW_H));
        r.setBackgroundColor(Color.TRANSPARENT);
        r.addView(iconTile(a, tint, icon));

        TextView t = new TextView(a);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        t.setTextColor(TEXT);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        tlp.leftMargin = dp(a, 12);
        r.addView(t, tlp);

        if (value != null) {
            TextView v = new TextView(a);
            v.setText(value);
            v.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            v.setTextColor(MUTED);
            v.setPadding(dp(a, 8), 0, dp(a, 4), 0);
            r.addView(v);
        }
        if (action != null) {
            TextView chev = new TextView(a);
            chev.setText("\u203A");
            chev.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
            chev.setTextColor(0x66FFFFFF);
            r.addView(chev);
            r.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    try {
                        action.run();
                    } catch (Throwable ignored) {
                    }
                }
            });
        }
        parent.addView(r);
    }

    private interface BoolConsumer {
        void accept(boolean value);
    }

    private static void switchRow(Activity a, LinearLayout parent, int tint, int icon,
                                  String title, boolean checked, final BoolConsumer onChange) {
        LinearLayout r = new LinearLayout(a);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(dp(a, 14), 0, dp(a, 10), 0);
        r.setMinimumHeight(dp(a, ROW_H));
        r.addView(iconTile(a, tint, icon));

        TextView t = new TextView(a);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        t.setTextColor(TEXT);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        tlp.leftMargin = dp(a, 12);
        r.addView(t, tlp);

        Switch sw = new Switch(a);
        sw.setChecked(checked);
        sw.setShowText(false);
        try {
            sw.setThumbTintList(android.content.res.ColorStateList.valueOf(tint));
        } catch (Throwable ignored) {
        }
        sw.setOnCheckedChangeListener(new android.widget.CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(android.widget.CompoundButton buttonView, boolean isChecked) {
                try {
                    onChange.accept(isChecked);
                } catch (Throwable ignored) {
                }
            }
        });
        r.addView(sw);
        parent.addView(r);
    }

    private interface IntConsumer {
        void accept(int value);
    }

    private static void sliderRow(Activity a, LinearLayout parent, int tint, int icon,
                                  final String label, final int min, final int max,
                                  int value, final IntConsumer onChange) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(a, 14), dp(a, 12), dp(a, 14), dp(a, 6));

        LinearLayout head = new LinearLayout(a);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.addView(iconTile(a, tint, icon));

        TextView t = new TextView(a);
        t.setText(label);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        t.setTextColor(TEXT);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        tlp.leftMargin = dp(a, 12);
        head.addView(t, tlp);

        final TextView val = new TextView(a);
        val.setText(String.valueOf(value));
        val.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        val.setTextColor(MUTED);
        head.addView(val);
        box.addView(head);

        SeekBar sb = new SeekBar(a);
        sb.setMax(Math.max(1, max - min));
        sb.setProgress(Math.max(0, Math.min(max - min, value - min)));
        sb.setPadding(dp(a, 44), dp(a, 2), 0, 0);
        try {
            sb.setProgressTintList(android.content.res.ColorStateList.valueOf(tint));
            sb.setThumbTintList(android.content.res.ColorStateList.valueOf(tint));
            sb.setProgressBackgroundTintList(android.content.res.ColorStateList.valueOf(0x22FFFFFF));
        } catch (Throwable ignored) {
        }
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                int v = min + progress;
                val.setText(String.valueOf(v));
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
        box.addView(sb, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(a, 28)));
        parent.addView(box);
    }

    private static void pill(Activity a, LinearLayout parent, String label, int color,
                             final Runnable action) {
        Button b = new Button(a);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        b.setTextColor(Color.WHITE);
        b.setBackground(round(a, color, 20));
        b.setMinHeight(0);
        b.setMinWidth(0);
        b.setStateListAnimator(null);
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
                LinearLayout.LayoutParams.MATCH_PARENT, dp(a, 40));
        lp.leftMargin = dp(a, 14);
        lp.rightMargin = dp(a, 14);
        lp.topMargin = dp(a, 8);
        b.setLayoutParams(lp);
        parent.addView(b);
    }

    /** Flat text button used inside styled dialogs. */
    private static TextView dialogButton(Activity a, String label, int color,
                                         final Runnable action) {
        TextView tv = new TextView(a);
        tv.setText(label);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        tv.setTextColor(color);
        tv.setGravity(Gravity.CENTER);
        tv.setPadding(dp(a, 18), dp(a, 10), dp(a, 6), dp(a, 10));
        tv.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    action.run();
                } catch (Throwable ignored) {
                }
            }
        });
        return tv;
    }

    /**
     * Dark rounded dialog that matches the settings sheet instead of the grey
     * platform AlertDialog. Content is optional; buttons are flat text.
     */
    private static Dialog styledDialog(final Activity a, String title, View content,
                                       String positive, final Runnable onPositive,
                                       String negative, final Runnable onNegative) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(a, 22), dp(a, 20), dp(a, 14), dp(a, 6));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(SURFACE);
        bg.setCornerRadius(dp(a, 22));
        bg.setStroke(dp(a, 1), 0x1FFFFFFF);
        box.setBackground(bg);

        TextView t = new TextView(a);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        t.setTextColor(TEXT);
        t.setPadding(0, 0, dp(a, 8), dp(a, 10));
        box.addView(t);

        if (content != null) {
            box.addView(content);
        }

        LinearLayout btns = new LinearLayout(a);
        btns.setOrientation(LinearLayout.HORIZONTAL);
        btns.setGravity(Gravity.END);
        btns.setPadding(0, dp(a, 8), 0, 0);

        final Dialog dialog = new Dialog(a);
        if (negative != null) {
            btns.addView(dialogButton(a, negative, MUTED, new Runnable() {
                public void run() {
                    dialog.dismiss();
                    if (onNegative != null) {
                        onNegative.run();
                    }
                }
            }));
        }
        if (positive != null) {
            btns.addView(dialogButton(a, positive, 0xFF6FA8FF, new Runnable() {
                public void run() {
                    dialog.dismiss();
                    if (onPositive != null) {
                        onPositive.run();
                    }
                }
            }));
        }
        box.addView(btns);

        dialog.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        dialog.setContentView(box);
        dialog.show();
        try {
            android.view.Window w = dialog.getWindow();
            if (w != null) {
                w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(
                        Color.TRANSPARENT));
                int sw = a.getResources().getDisplayMetrics().widthPixels;
                w.setLayout((int) (sw * 0.66f), LinearLayout.LayoutParams.WRAP_CONTENT);
            }
        } catch (Throwable ignored) {
        }
        return dialog;
    }

    // ---------------------------------------------------------- config refs ---
    private static Object ref(Activity a, String field) {
        try {
            Field f = a.getClass().getDeclaredField(field);
            f.setAccessible(true);
            return f.get(a);
        } catch (Throwable t) {
            return null;
        }
    }

    private static Object config(Activity a) {
        return ref(a, "mGamepadConfig");
    }

    private static Object screen(Activity a) {
        return ref(a, "mScreenConfig");
    }

    private static Object gamepad(Activity a) {
        return ref(a, "mGamepad");
    }

    private static boolean getBool(Object o, String field, boolean def) {
        if (o == null) {
            return def;
        }
        try {
            Field f = o.getClass().getField(field);
            return f.getBoolean(o);
        } catch (Throwable t) {
            return def;
        }
    }

    private static void setBool(Object o, String field, boolean v) {
        if (o == null) {
            return;
        }
        try {
            Field f = o.getClass().getField(field);
            f.setBoolean(o, v);
        } catch (Throwable ignored) {
        }
    }

    private static int getInt(Object o, String field, int def) {
        if (o == null) {
            return def;
        }
        try {
            Field f = o.getClass().getField(field);
            return f.getInt(o);
        } catch (Throwable t) {
            return def;
        }
    }

    private static void setInt(Object o, String field, int v) {
        if (o == null) {
            return;
        }
        try {
            Field f = o.getClass().getField(field);
            f.setInt(o, v);
        } catch (Throwable ignored) {
        }
    }

    private static void persist(Activity a) {
        try {
            Object cfg = config(a);
            Class<?> prefs = Class.forName("com.saplay.rpgm.gamepad.GamepadPrefs");
            if (cfg != null) {
                Method save = prefs.getMethod("save", Context.class, cfg.getClass());
                save.invoke(null, a, cfg);
            }
            Object scr = screen(a);
            if (scr != null) {
                Method save = prefs.getMethod("saveScreen", Context.class, scr.getClass());
                save.invoke(null, a, scr);
            }
        } catch (Throwable ignored) {
        }
    }

    /** Ask the live Gamepad to re-apply scale/visibility; try a few names. */
    private static void rebuildPad(Activity a) {
        try {
            Object gp = gamepad(a);
            if (gp == null) {
                return;
            }
            Class<?> c = gp.getClass();
            String[] names = {"applyConfig", "relayout", "rebuild", "refresh"};
            for (String n : names) {
                try {
                    c.getMethod(n).invoke(gp);
                    return;
                } catch (NoSuchMethodException ignored) {
                }
            }
        } catch (Throwable ignored) {
        }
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
            toast(a, black ? "背景已切换为纯黑（重启生效）" : "背景已恢复默认图（重启生效）");
        } catch (Throwable ignored) {
        }
    }

    // -------------------------------------------------------------- cloud ---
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
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(a, 20), dp(a, 8), dp(a, 20), 0);
        final EditText user = new EditText(a);
        user.setHint("用户名");
        user.setSingleLine(true);
        final EditText pass = new EditText(a);
        pass.setHint("密码");
        pass.setSingleLine(true);
        pass.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        box.addView(user);
        box.addView(pass);
        styledDialog(a, register ? "注册账号" : "登录云存档", box, "确定",
                new Runnable() {
                    public void run() {
                        String u = user.getText().toString().trim();
                        String p = pass.getText().toString();
                        if (u.isEmpty() || p.isEmpty()) {
                            toast(a, "用户名和密码不能为空");
                            return;
                        }
                        PksaCloud.login(a, u, p, register);
                    }
                }, "取消", null);
    }

    // -------------------------------------------------------- import/export ---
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

    // ------------------------------------------------------- stock subpages ---
    /** Proxy for GamepadSettings$Listener so stock sub-dialogs never NPE. */
    private static Object stockListener() {
        try {
            final Class<?> lc = Class.forName("com.saplay.rpgm.gamepad.GamepadSettings$Listener");
            return Proxy.newProxyInstance(lc.getClassLoader(), new Class<?>[]{lc},
                    new InvocationHandler() {
                        @Override
                        public Object invoke(Object proxy, Method method, Object[] args) {
                            return null;
                        }
                    });
        } catch (Throwable t) {
            return null;
        }
    }

    /** "逐颗改键" list from the stock implementation (not the stock menu). */
    private static void openRebindList(final Activity a) {
        try {
            Object cfg = config(a);
            Object gp = gamepad(a);
            if (cfg == null || gp == null) {
                toast(a, "按键配置还没就绪");
                return;
            }
            Class<?> gs = Class.forName("com.saplay.rpgm.gamepad.GamepadSettings");
            Method m = gs.getDeclaredMethod("showAllSlots", Activity.class,
                    cfg.getClass(), gp.getClass(),
                    Class.forName("com.saplay.rpgm.gamepad.GamepadSettings$Listener"));
            m.setAccessible(true);
            m.invoke(null, a, cfg, gp, stockListener());
        } catch (Throwable t) {
            toast(a, "打开改键失败：" + t.getMessage());
        }
    }

    /** Physical-controller binder from the stock implementation. */
    private static void openPhysicalBinder(final Activity a) {
        try {
            Object cfg = config(a);
            if (cfg == null) {
                return;
            }
            Class<?> gs = Class.forName("com.saplay.rpgm.gamepad.GamepadSettings");
            Method m = gs.getDeclaredMethod("showPhysicalBinder", Activity.class,
                    cfg.getClass(),
                    Class.forName("com.saplay.rpgm.gamepad.GamepadSettings$Listener"));
            m.setAccessible(true);
            m.invoke(null, a, cfg, stockListener());
        } catch (Throwable t) {
            toast(a, "打开外接手柄设置失败：" + t.getMessage());
        }
    }

    // --------------------------------------------------------------- window ---
    /** Relaunch the whole process so orientation / fullscreen / wallpaper apply. */
    private static void restartApp(final Activity a) {
        try {
            Intent i = a.getPackageManager().getLaunchIntentForPackage(a.getPackageName());
            if (i != null) {
                i.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_NEW_TASK);
                /* Relaunch through AlarmManager: startActivity() + System.exit()
                 * leaves the launcher on screen instead of the game. */
                try {
                    android.app.PendingIntent pi = android.app.PendingIntent.getActivity(
                            a, 0, i, android.app.PendingIntent.FLAG_CANCEL_CURRENT
                                    | android.app.PendingIntent.FLAG_IMMUTABLE);
                    android.app.AlarmManager am = (android.app.AlarmManager)
                            a.getSystemService(Context.ALARM_SERVICE);
                    if (am != null) {
                        /* setAlarmClock is exempt from doze/inexact batching,
                         * so the relaunch always fires even without the
                         * SCHEDULE_EXACT_ALARM permission. */
                        long at = System.currentTimeMillis() + 1200;
                        am.setAlarmClock(new android.app.AlarmManager.AlarmClockInfo(at, pi), pi);
                    } else {
                        a.startActivity(i);
                    }
                } catch (Throwable ignored) {
                    a.startActivity(i);
                }
            }
            a.finishAffinity();
            new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(
                    new Runnable() {
                        public void run() {
                            System.exit(0);
                        }
                    }, 400);
        } catch (Throwable t) {
            try {
                a.recreate();
            } catch (Throwable ignored) {
            }
        }
    }

    /** "This needs a restart — restart now?" */
    private static void confirmRestart(final Activity a, String why) {
        TextView msg = new TextView(a);
        msg.setText(why + "\n\n现在重启以立即生效吗？");
        msg.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        msg.setTextColor(0xFFB9B5C4);
        msg.setLineSpacing(0, 1.3f);
        msg.setPadding(0, 0, dp(a, 8), dp(a, 2));
        styledDialog(a, "需要重启游戏", msg, "立即重启", new Runnable() {
            public void run() {
                restartApp(a);
            }
        }, "稍后", null);
    }

    private static String fmtTime(long epochSec) {
        try {
            return new java.text.SimpleDateFormat("MM-dd HH:mm", java.util.Locale.US)
                    .format(new java.util.Date(epochSec * 1000L));
        } catch (Throwable t) {
            return "";
        }
    }

    /** Fill the cloud-slot list; call again to refresh. */
    private static void loadSlots(final Activity a, final LinearLayout box) {
        box.removeAllViews();
        TextView hint = new TextView(a);
        hint.setText("加载云端列表…");
        hint.setTextColor(MUTED);
        hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        hint.setPadding(dp(a, 14), dp(a, 8), dp(a, 14), dp(a, 8));
        box.addView(hint);

        PksaCloud.list(a, new PksaCloud.SlotsCallback() {
            @Override
            public void onSlots(org.json.JSONArray slots, String error) {
                box.removeAllViews();
                if (error != null) {
                    TextView err = new TextView(a);
                    err.setText("云端列表获取失败：" + error);
                    err.setTextColor(0xFFEF7F6F);
                    err.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                    err.setPadding(dp(a, 14), dp(a, 8), dp(a, 14), dp(a, 8));
                    box.addView(err);
                    return;
                }
                if (slots == null || slots.length() == 0) {
                    TextView none = new TextView(a);
                    none.setText("云端还没有存档");
                    none.setTextColor(MUTED);
                    none.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                    none.setPadding(dp(a, 14), dp(a, 8), dp(a, 14), dp(a, 8));
                    box.addView(none);
                    return;
                }
                for (int i = 0; i < slots.length(); i++) {
                    try {
                        org.json.JSONObject o = slots.getJSONObject(i);
                        String slot = o.optString("slot", "");
                        long size = o.optLong("size", 0);
                        long updated = o.optLong("updated", 0);
                        LinearLayout line = new LinearLayout(a);
                        line.setOrientation(LinearLayout.HORIZONTAL);
                        line.setGravity(Gravity.CENTER_VERTICAL);
                        line.setPadding(dp(a, 28), dp(a, 7), dp(a, 14), dp(a, 7));

                        TextView name = new TextView(a);
                        name.setText(slot);
                        name.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
                        name.setTextColor(TEXT);
                        name.setLayoutParams(new LinearLayout.LayoutParams(0,
                                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
                        line.addView(name);

                        TextView meta = new TextView(a);
                        meta.setText(Math.max(1, size / 1024) + " KB · " + fmtTime(updated));
                        meta.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
                        meta.setTextColor(MUTED);
                        line.addView(meta);
                        box.addView(line);
                    } catch (Throwable ignored) {
                    }
                }
            }
        });
    }

    private static void setSettingsOpen(Activity a, boolean open) {
        try {
            Field f = a.getClass().getDeclaredField("mSettingsOpen");
            f.setAccessible(true);
            f.setBoolean(a, open);
        } catch (Throwable ignored) {
        }
    }

    private static void backToMainMenu(final Activity a) {
        try {
            Method m = a.getClass().getDeclaredMethod("confirmQuitToMenu");
            m.setAccessible(true);
            m.invoke(a);
        } catch (Throwable t) {
            toast(a, "当前场景无法返回主菜单");
        }
    }

    // ----------------------------------------------------------------- pages ---
    private static LinearLayout pageAppearance(final Activity a) {
        LinearLayout page = new LinearLayout(a);
        page.setOrientation(LinearLayout.VERTICAL);
        page.addView(pageTitle(a, "外观"));

        LinearLayout bg = card(a);
        row(a, bg, C_APPEAR, I_BG, "默认背景图", null, new Runnable() {
            public void run() {
                setBg(a, false);
            }
        });
        bg.addView(divider(a));
        row(a, bg, C_APPEAR, I_BG, "自定义背景图", "从相册选", new Runnable() {
            public void run() {
                PksaFilePicker.importBackground(a);
            }
        });
        bg.addView(divider(a));
        row(a, bg, C_APPEAR, I_BG, "纯黑背景", null, new Runnable() {
            public void run() {
                setBg(a, true);
            }
        });
        page.addView(bg);

        LinearLayout screenCard = card(a);
        switchRow(a, screenCard, C_APPEAR, I_SCREEN, "竖屏布局",
                getBool(screen(a), "portrait", false), new BoolConsumer() {
                    public void accept(boolean v) {
                        setBool(screen(a), "portrait", v);
                        persist(a);
                        confirmRestart(a, "画面方向已改为" + (v ? "竖屏" : "横屏") + "。");
                    }
                });
        screenCard.addView(divider(a));
        switchRow(a, screenCard, C_APPEAR, I_SCREEN, "随手机方向翻转",
                getBool(screen(a), "autoRotate", true), new BoolConsumer() {
                    public void accept(boolean v) {
                        setBool(screen(a), "autoRotate", v);
                        persist(a);
                    }
                });
        screenCard.addView(divider(a));
        switchRow(a, screenCard, C_APPEAR, I_SCREEN, "全屏（隐藏状态栏）",
                getBool(screen(a), "immersive", true), new BoolConsumer() {
                    public void accept(boolean v) {
                        setBool(screen(a), "immersive", v);
                        persist(a);
                        confirmRestart(a, "全屏设置已" + (v ? "开启" : "关闭") + "。");
                    }
                });
        page.addView(screenCard);
        return page;
    }

    private static LinearLayout pageControl(final Activity a) {
        LinearLayout page = new LinearLayout(a);
        page.setOrientation(LinearLayout.VERTICAL);
        page.addView(pageTitle(a, "控制"));

        final Object cfg = config(a);
        LinearLayout pad = card(a);
        sliderRow(a, pad, C_CONTROL, I_PAD, "手柄大小", 50, 220, getInt(cfg, "scale", 100),
                new IntConsumer() {
                    public void accept(int v) {
                        setInt(cfg, "scale", v);
                        persist(a);
                        rebuildPad(a);
                    }
                });
        pad.addView(divider(a));
        sliderRow(a, pad, C_CONTROL, I_PAD, "按键不透明度", 40, 255, getInt(cfg, "opacity", 255),
                new IntConsumer() {
                    public void accept(int v) {
                        setInt(cfg, "opacity", v);
                        persist(a);
                        rebuildPad(a);
                    }
                });
        page.addView(pad);

        LinearLayout toggles = card(a);
        switchRow(a, toggles, C_CONTROL, I_PAD, "八方向移动",
                getBool(cfg, "diagonalMovement", true), new BoolConsumer() {
                    public void accept(boolean v) {
                        setBool(cfg, "diagonalMovement", v);
                        persist(a);
                    }
                });
        toggles.addView(divider(a));
        switchRow(a, toggles, C_CONTROL, I_PAD, "显示方向键",
                getBool(cfg, "dpadVisible", true), new BoolConsumer() {
                    public void accept(boolean v) {
                        setBool(cfg, "dpadVisible", v);
                        persist(a);
                        rebuildPad(a);
                    }
                });
        toggles.addView(divider(a));
        switchRow(a, toggles, C_CONTROL, I_PAD, "按键震动反馈",
                getBool(cfg, "vibrate", true), new BoolConsumer() {
                    public void accept(boolean v) {
                        setBool(cfg, "vibrate", v);
                        persist(a);
                    }
                });
        page.addView(toggles);

        LinearLayout keys = card(a);
        row(a, keys, C_CONTROL, I_KEY, "逐颗改键", null, new Runnable() {
            public void run() {
                openRebindList(a);
            }
        });
        keys.addView(divider(a));
        switchRow(a, keys, C_CONTROL, I_PADX, "使用外接手柄",
                getBool(cfg, "physicalController", false), new BoolConsumer() {
                    public void accept(boolean v) {
                        setBool(cfg, "physicalController", v);
                        persist(a);
                    }
                });
        keys.addView(divider(a));
        row(a, keys, C_CONTROL, I_PADX, "自定义手柄按键", null, new Runnable() {
            public void run() {
                openPhysicalBinder(a);
            }
        });
        page.addView(keys);
        return page;
    }

    private static Dialog lastDialog;

    private static Object fieldValue(Object o, String name) {
        if (o == null) {
            return null;
        }
        try {
            Field f = o.getClass().getField(name);
            return f.get(o);
        } catch (Throwable t) {
            return null;
        }
    }

    private static float getFloatAt(Object arr, int i, float def) {
        try {
            return java.lang.reflect.Array.getFloat(arr, i);
        } catch (Throwable t) {
            return def;
        }
    }

    private static void setFloatAt(Object arr, int i, float v) {
        try {
            java.lang.reflect.Array.setFloat(arr, i, v);
        } catch (Throwable ignored) {
        }
    }

    private static boolean getBoolAt(Object arr, int i, boolean def) {
        try {
            return java.lang.reflect.Array.getBoolean(arr, i);
        } catch (Throwable t) {
            return def;
        }
    }

    private static void setBoolAt(Object arr, int i, boolean v) {
        try {
            java.lang.reflect.Array.setBoolean(arr, i, v);
        } catch (Throwable ignored) {
        }
    }

    private static void refreshSizes(Activity a) {
        try {
            Object gp = gamepad(a);
            if (gp != null) {
                gp.getClass().getMethod("refreshItemSizes").invoke(gp);
            }
        } catch (Throwable ignored) {
        }
    }

    private static void enterEditMode(final Activity a, final String method) {
        try {
            Object gp = gamepad(a);
            if (gp == null) {
                return;
            }
            gp.getClass().getMethod(method, boolean.class).invoke(gp, true);
            if (lastDialog != null) {
                lastDialog.dismiss();
            }
            toast(a, "拖动按键调整，点齿轮回到设置");
        } catch (Throwable t) {
            toast(a, "进入编辑失败：" + t.getMessage());
        }
    }

    private static void showSizeDialog(final Activity a, final Object cfg, final int idx,
                                       final TextView label) {
        final Object arr = fieldValue(cfg, "itemScale");
        float cur = getFloatAt(arr, idx, 1f);
        final SeekBar sb = new SeekBar(a);
        sb.setMax(17);
        sb.setProgress(Math.max(0, Math.min(17, Math.round((cur - 0.5f) * 10f))));
        final TextView tip = new TextView(a);
        tip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tip.setPadding(dp(a, 22), dp(a, 10), 0, 0);
        tip.setText(String.format("%.1f×", cur));
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.addView(tip);
        box.addView(sb);
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                tip.setText(String.format("%.1f×", 0.5f + progress * 0.1f));
            }

            @Override
            public void onStartTrackingTouch(SeekBar seekBar) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar seekBar) {
            }
        });
        styledDialog(a, "按键大小", box, "确定", new Runnable() {
            public void run() {
                float v = 0.5f + sb.getProgress() * 0.1f;
                setFloatAt(arr, idx, v);
                label.setText(String.format("%.1f×", v));
                persist(a);
                refreshSizes(a);
            }
        }, "取消", null);
    }

    private static void openKeyPicker(final Activity a, final Object cfg, final int slot) {
        try {
            Class<?> gs = Class.forName("com.saplay.rpgm.gamepad.GamepadSettings");
            Method m = gs.getDeclaredMethod("showKeyPicker", Activity.class,
                    cfg.getClass(), int.class, Runnable.class);
            m.setAccessible(true);
            m.invoke(null, a, cfg, slot, new Runnable() {
                public void run() {
                    persist(a);
                }
            });
        } catch (Throwable t) {
            toast(a, "改键失败：" + t.getMessage());
        }
    }

    private static LinearLayout keyRow(final Activity a, final Object cfg, final int idx,
                                       String name) {
        LinearLayout r = new LinearLayout(a);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(dp(a, 14), 0, dp(a, 8), 0);
        r.setMinimumHeight(dp(a, 48));

        TextView label = new TextView(a);
        label.setText(name);
        label.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        label.setTextColor(TEXT);
        r.addView(label, new LinearLayout.LayoutParams(dp(a, 58),
                LinearLayout.LayoutParams.WRAP_CONTENT));

        final TextView size = new TextView(a);
        size.setText(String.format("%.1f×", getFloatAt(fieldValue(cfg, "itemScale"), idx, 1f)));
        size.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        size.setTextColor(MUTED);
        size.setPadding(dp(a, 4), dp(a, 6), dp(a, 10), dp(a, 6));
        size.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                showSizeDialog(a, cfg, idx, size);
            }
        });
        r.addView(size);

        if (idx > 0) {
            TextView rebind = new TextView(a);
            rebind.setText("改键");
            rebind.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            rebind.setTextColor(0xFF60A5FA);
            rebind.setPadding(dp(a, 4), dp(a, 6), dp(a, 10), dp(a, 6));
            rebind.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    openKeyPicker(a, cfg, idx - 1);
                }
            });
            r.addView(rebind);
        }

        View spacer = new View(a);
        spacer.setLayoutParams(new LinearLayout.LayoutParams(0, 1, 1f));
        r.addView(spacer);

        final Object visible = fieldValue(cfg, "buttonVisible");
        Switch sw = new Switch(a);
        sw.setChecked(getBoolAt(visible, idx, true));
        sw.setShowText(false);
        try {
            sw.setThumbTintList(android.content.res.ColorStateList.valueOf(C_CONTROL));
        } catch (Throwable ignored) {
        }
        sw.setOnCheckedChangeListener(new android.widget.CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(android.widget.CompoundButton buttonView, boolean isChecked) {
                setBoolAt(visible, idx, isChecked);
                persist(a);
                rebuildPad(a);
            }
        });
        r.addView(sw);
        return r;
    }

    private static LinearLayout pageKeys(final Activity a) {
        LinearLayout page = new LinearLayout(a);
        page.setOrientation(LinearLayout.VERTICAL);
        page.addView(pageTitle(a, "按键"));

        final Object cfg = config(a);
        if (cfg == null) {
            TextView t = new TextView(a);
            t.setText("手柄配置还没就绪");
            t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            t.setTextColor(MUTED);
            page.addView(t);
            return page;
        }

        final String[] names = {"方向键", "A", "B", "C", "X", "Y", "Z", "L", "R",
                "CTRL", "ALT", "ENTER", "M", "N"};

        LinearLayout list = card(a);
        for (int i = 0; i < names.length; i++) {
            if (i > 0) {
                list.addView(divider(a));
            }
            list.addView(keyRow(a, cfg, i, names[i]));
        }
        page.addView(list);

        LinearLayout tools = card(a);
        row(a, tools, C_CONTROL, I_KEY, "调整按键位置", "拖动", new Runnable() {
            public void run() {
                enterEditMode(a, "setEditMode");
            }
        });
        tools.addView(divider(a));
        row(a, tools, C_CONTROL, I_KEY, "调整按键大小", "拖动", new Runnable() {
            public void run() {
                enterEditMode(a, "setEditResizeMode");
            }
        });
        tools.addView(divider(a));
        row(a, tools, C_CONTROL, I_KEY, "恢复默认布局", null, new Runnable() {
            public void run() {
                try {
                    Object gp = gamepad(a);
                    if (gp != null) {
                        gp.getClass().getMethod("resetItemLayout").invoke(gp);
                    }
                    toast(a, "已恢复默认布局");
                } catch (Throwable t) {
                    toast(a, "恢复失败：" + t.getMessage());
                }
            }
        });
        page.addView(tools);
        return page;
    }

    private static LinearLayout pageSave(final Activity a) {
        LinearLayout page = new LinearLayout(a);
        page.setOrientation(LinearLayout.VERTICAL);
        page.addView(pageTitle(a, "存档"));

        LinearLayout save = card(a);
        row(a, save, C_SAVE, I_SAVE, "导出存档", "备份到本机", new Runnable() {
            public void run() {
                exportSave(a);
            }
        });
        save.addView(divider(a));
        row(a, save, C_SAVE, I_SAVE, "导入存档", "从本机恢复", new Runnable() {
            public void run() {
                importSave(a);
            }
        });
        page.addView(save);

        TextView hint = new TextView(a);
        hint.setText("导出的文件可以用文件管理器拷到电脑，\n也可以在新手机上重新导入。");
        hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        hint.setTextColor(MUTED);
        hint.setLineSpacing(0, 1.3f);
        hint.setPadding(dp(a, 4), 0, 0, 0);
        page.addView(hint);
        return page;
    }

    private static LinearLayout pageCloud(final Activity a) {
        LinearLayout page = new LinearLayout(a);
        page.setOrientation(LinearLayout.VERTICAL);
        page.addView(pageTitle(a, "云存档"));

        LinearLayout cloud = card(a);
        final String user = cloudUser(a);
        row(a, cloud, C_CLOUD, I_USER, "账号",
                cloudLoggedIn(a) ? (user == null ? "已登录" : user) : "未登录", null);
        cloud.addView(divider(a));
        if (cloudLoggedIn(a)) {
            row(a, cloud, C_CLOUD, I_USER, "退出登录", null, new Runnable() {
                public void run() {
                    a.getSharedPreferences(PREFS, 0).edit().clear().apply();
                    toast(a, "已退出登录");
                }
            });
        } else {
            pill(a, cloud, "登录", PRIMARY, new Runnable() {
                public void run() {
                    showCloudLogin(a, false);
                }
            });
            pill(a, cloud, "注册新账号", 0xFF2A2733, new Runnable() {
                public void run() {
                    showCloudLogin(a, true);
                }
            });
        }
        cloud.addView(divider(a));
        final LinearLayout slotBox = new LinearLayout(a);
        slotBox.setOrientation(LinearLayout.VERTICAL);
        row(a, cloud, C_CLOUD, I_CLOUD, "云端存档", "点此刷新", new Runnable() {
            public void run() {
                loadSlots(a, slotBox);
            }
        });
        cloud.addView(slotBox);
        if (cloudLoggedIn(a)) {
            loadSlots(a, slotBox);
        }
        cloud.addView(divider(a));
        row(a, cloud, C_CLOUD, I_CLOUD, "上传存档到云端", null, new Runnable() {
            public void run() {
                PksaCloud.upload(a);
            }
        });
        cloud.addView(divider(a));
        row(a, cloud, C_CLOUD, I_CLOUD, "从云端下载存档", null, new Runnable() {
            public void run() {
                PksaCloud.download(a);
            }
        });
        page.addView(cloud);
        return page;
    }

    private static LinearLayout pageMisc(final Activity a) {
        LinearLayout page = new LinearLayout(a);
        page.setOrientation(LinearLayout.VERTICAL);
        page.addView(pageTitle(a, "其它"));

        LinearLayout misc = card(a);
        row(a, misc, C_MISC, I_MISC, "回到主菜单", null, new Runnable() {
            public void run() {
                backToMainMenu(a);
            }
        });
        misc.addView(divider(a));
        row(a, misc, C_MISC, I_POWER, "退出游戏", null, new Runnable() {
            public void run() {
                a.finishAffinity();
            }
        });
        page.addView(misc);
        return page;
    }

    // ------------------------------------------------------------------ show ---
    public static void show(final Activity activity) {
        if (activity == null) {
            return;
        }

        LinearLayout sheet = new LinearLayout(activity);
        sheet.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable sheetBg = new GradientDrawable();
        sheetBg.setColor(BG);
        sheetBg.setCornerRadius(dp(activity, 22));
        sheet.setBackground(sheetBg);
        sheet.setClipToPadding(false);

        /* ---- compact header ---- */
        LinearLayout header = new LinearLayout(activity);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(activity, 16), 0, dp(activity, 8), 0);
        header.setMinimumHeight(dp(activity, HEAD_H));

        pumpBall(activity, header, 24);

        TextView title = new TextView(activity);
        title.setText("设置");
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        title.setTextColor(TEXT);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        tlp.leftMargin = dp(activity, 10);
        header.addView(title, tlp);

        TextView ver = new TextView(activity);
        ver.setText("v1.3.2");
        ver.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        ver.setTextColor(MUTED);
        ver.setPadding(dp(activity, 8), 0, dp(activity, 8), 0);
        header.addView(ver);

        final TextView close = new TextView(activity);
        close.setText("\u2715");
        close.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        close.setTextColor(MUTED);
        close.setGravity(Gravity.CENTER);
        close.setPadding(dp(activity, 12), dp(activity, 12), dp(activity, 12), dp(activity, 12));
        header.addView(close);
        sheet.addView(header);

        View hrule = new View(activity);
        hrule.setBackgroundColor(0x14FFFFFF);
        sheet.addView(hrule, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(activity, 1)));

        /* ---- body: rail + pages ---- */
        LinearLayout body = new LinearLayout(activity);
        body.setOrientation(LinearLayout.HORIZONTAL);

        final LinearLayout rail = new LinearLayout(activity);
        rail.setOrientation(LinearLayout.VERTICAL);
        rail.setBackgroundColor(RAIL);
        rail.setPadding(0, dp(activity, 8), 0, dp(activity, 8));
        int screenW = activity.getResources().getDisplayMetrics().widthPixels;
        int railW = Math.min(dp(activity, RAIL_W), (int) (screenW * 0.32f));
        body.addView(rail, new LinearLayout.LayoutParams(
                railW, LinearLayout.LayoutParams.MATCH_PARENT));

        final LinearLayout content = new LinearLayout(activity);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(activity, 16), dp(activity, 12), dp(activity, 16), dp(activity, 14));
        body.addView(content, new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.MATCH_PARENT, 1f));

        final LinearLayout[] pages = {
                pageAppearance(activity),
                pageControl(activity),
                pageKeys(activity),
                pageSave(activity),
                pageCloud(activity),
                pageMisc(activity)
        };

        final ScrollView[] scrollers = new ScrollView[pages.length];
        for (int i = 0; i < pages.length; i++) {
            ScrollView sc = new ScrollView(activity);
            sc.setFillViewport(true);
            sc.addView(pages[i]);
            sc.setVisibility(i == 0 ? View.VISIBLE : View.GONE);
            content.addView(sc, new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.MATCH_PARENT));
            scrollers[i] = sc;
        }

        final LinearLayout[] items = new LinearLayout[pages.length];
        final View[] bars = new View[pages.length];
        final TextView[] labels = new TextView[pages.length];

        for (int i = 0; i < TAB_NAMES.length; i++) {
            final int idx = i;
            LinearLayout item = new LinearLayout(activity);
            item.setOrientation(LinearLayout.HORIZONTAL);
            item.setGravity(Gravity.CENTER_VERTICAL);
            item.setPadding(dp(activity, 12), 0, dp(activity, 10), 0);
            item.setMinimumHeight(dp(activity, 46));

            View bar = new View(activity);
            bar.setBackgroundColor(TAB_TINTS[i]);
            LinearLayout.LayoutParams barLp = new LinearLayout.LayoutParams(
                    dp(activity, 3), dp(activity, 20));
            barLp.rightMargin = dp(activity, 10);
            bar.setVisibility(i == 0 ? View.VISIBLE : View.INVISIBLE);
            item.addView(bar, barLp);

            item.addView(iconTile(activity, TAB_TINTS[i], TAB_ICONS[i]));

            TextView label = new TextView(activity);
            label.setText(TAB_NAMES[i]);
            label.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            label.setTextColor(i == 0 ? TEXT : MUTED);
            LinearLayout.LayoutParams llp = new LinearLayout.LayoutParams(0,
                    LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
            llp.leftMargin = dp(activity, 10);
            item.addView(label, llp);

            item.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    for (int k = 0; k < scrollers.length; k++) {
                        scrollers[k].setVisibility(k == idx ? View.VISIBLE : View.GONE);
                        bars[k].setVisibility(k == idx ? View.VISIBLE : View.INVISIBLE);
                        labels[k].setTextColor(k == idx ? TEXT : MUTED);
                        items[k].setBackground(k == idx
                                ? round(activity, 0x1FFFFFFF, 10) : null);
                    }
                }
            });

            LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, dp(activity, 46));
            ilp.leftMargin = dp(activity, 6);
            ilp.rightMargin = dp(activity, 6);
            rail.addView(item, ilp);
            items[i] = item;
            bars[i] = bar;
            labels[i] = label;
            if (i == 0) {
                item.setBackground(round(activity, 0x1FFFFFFF, 10));
            }
        }

        sheet.addView(body, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        final Dialog dialog = new Dialog(activity);
        dialog.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        dialog.setContentView(sheet);
        dialog.setCanceledOnTouchOutside(true);
        dialog.setOnDismissListener(new DialogInterface.OnDismissListener() {
            @Override
            public void onDismiss(DialogInterface d) {
                setSettingsOpen(activity, false);
            }
        });
        dialog.show();
        lastDialog = dialog;
        try {
            android.view.Window w = dialog.getWindow();
            if (w != null) {
                w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(
                        Color.TRANSPARENT));
                int sw = activity.getResources().getDisplayMetrics().widthPixels;
                int sh = activity.getResources().getDisplayMetrics().heightPixels;
                w.setLayout((int) (sw * 0.96f), (int) (sh * 0.94f));
            }
        } catch (Throwable ignored) {
        }
        close.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    dialog.dismiss();
                } catch (Throwable ignored) {
                }
            }
        });
    }

    // ------------------------------------------------------------- artwork ---
    private static void pumpBall(Activity a, LinearLayout parent, int sizeDp) {
        final int size = dp(a, sizeDp);
        View v = new View(a) {
            @Override
            protected void onDraw(Canvas c) {
                float w = getWidth(), h = getHeight();
                float cx = w / 2f, cy = h / 2f;
                float r = Math.min(w, h) / 2f;
                Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
                RectF oval = new RectF(cx - r, cy - r, cx + r, cy + r);
                p.setStyle(Paint.Style.FILL);
                p.setColor(Color.rgb(226, 48, 42));
                c.drawArc(oval, 180, 180, true, p);
                p.setColor(Color.rgb(242, 241, 245));
                c.drawArc(oval, 0, 180, true, p);
                p.setColor(Color.rgb(22, 22, 30));
                c.drawRect(cx - r, cy - r * 0.085f, cx + r, cy + r * 0.085f, p);
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(Math.max(1.6f, r * 0.10f));
                c.drawCircle(cx, cy, r - Math.max(1f, r * 0.06f), p);
                p.setStyle(Paint.Style.FILL);
                c.drawCircle(cx, cy, r * 0.30f, p);
                p.setColor(Color.rgb(242, 241, 245));
                c.drawCircle(cx, cy, r * 0.19f, p);
            }
        };
        v.setLayoutParams(new LinearLayout.LayoutParams(size, size));
        parent.addView(v);
    }
}