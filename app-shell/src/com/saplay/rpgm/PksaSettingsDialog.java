package com.saplay.rpgm;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.util.TypedValue;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;

/**
 * Data-driven settings sheet, replacing the stock smali GamepadSettings dialog.
 *
 * Every entry is described by one add*() call; adding a new option means adding
 * one line here (plus whatever it writes), which is the whole point of the
 * refactor: the UI no longer lives in hand-written smali.
 *
 * Kept features: physical key binding is delegated to the original
 * GamepadSettings.show through MainActivity.pksaOpenStockSettings() (a smali
 * bridge), and "exit game" finishes the task as before.
 */
public final class PksaSettingsDialog {
    private static final String TAG = "PksaSettings";
    private static final String USER_BG_PNG = "pksa_bg_user.png";

    private PksaSettingsDialog() {
    }

    private static int dp(Activity a, int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                a.getResources().getDisplayMetrics());
    }

    private static void addSection(LinearLayout root, Activity a, String title) {
        TextView tv = new TextView(a);
        tv.setText(title);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        tv.setTextColor(Color.WHITE);
        tv.setPadding(0, dp(a, 16), 0, dp(a, 4));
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

    private static View addSlider(LinearLayout root, Activity a, String label, int max, int value,
                                  final IntConsumer onChange) {
        TextView tv = new TextView(a);
        tv.setText(label + "：" + value);
        tv.setTextColor(Color.WHITE);
        tv.setPadding(0, dp(a, 12), 0, 0);
        root.addView(tv);
        SeekBar sb = new SeekBar(a);
        sb.setMax(max);
        sb.setProgress(value);
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                tv.setText(label + "：" + progress);
                try {
                    onChange.accept(progress);
                } catch (Throwable ignored) {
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
        return sb;
    }

    private static File userBgFile(Activity a) {
        return new File(a.getFilesDir(), "game/" + USER_BG_PNG);
    }

    private static void writeBlackBg(Activity a) {
        try {
            File f = userBgFile(a);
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
        } catch (Throwable ignored) {
        }
    }

    private static void deleteUserBg(Activity a) {
        try {
            File f = userBgFile(a);
            if (f.exists()) {
                f.delete();
            }
        } catch (Throwable ignored) {
        }
    }

    public static void show(final Activity activity) {
        if (activity == null) {
            return;
        }
        final LinearLayout root = new LinearLayout(activity);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(activity, 20);
        root.setPadding(pad, pad, pad, pad);
        root.setBackgroundColor(0xF0202020);

        addSection(root, activity, "背景");
        addButton(root, activity, "使用默认背景图", new Runnable() {
            @Override
            public void run() {
                deleteUserBg(activity);
                Toast.makeText(activity, "已恢复默认背景，重启游戏后生效", Toast.LENGTH_SHORT).show();
            }
        });
        addButton(root, activity, "无背景（纯黑）", new Runnable() {
            @Override
            public void run() {
                writeBlackBg(activity);
                Toast.makeText(activity, "已设为纯黑背景，重启游戏后生效", Toast.LENGTH_SHORT).show();
            }
        });

        addSection(root, activity, "虚拟按键");
        addSlider(root, activity, "按键不透明度", 255, PksaGamepadAlpha.getAlpha(activity),
                new IntConsumer() {
                    @Override
                    public void accept(int value) {
                        try {
                            activity.getSharedPreferences(PksaGamepadAlpha.PREFS, 0)
                                    .edit().putInt(PksaGamepadAlpha.KEY, value).apply();
                            java.lang.reflect.Field gf =
                                    activity.getClass().getDeclaredField("mGamepad");
                            gf.setAccessible(true);
                            PksaGamepadAlpha.applyToGamepad(gf.get(activity));
                        } catch (Throwable ignored) {
                        }
                    }
                });

        addSection(root, activity, "其它");
        addButton(root, activity, "按键绑定（原版设置）", new Runnable() {
            @Override
            public void run() {
                try {
                    activity.getClass().getMethod("pksaOpenStockSettings").invoke(activity);
                } catch (Throwable ignored) {
                }
            }
        });
        addButton(root, activity, "退出游戏", new Runnable() {
            @Override
            public void run() {
                activity.finishAffinity();
            }
        });

        ScrollView scroll = new ScrollView(activity);
        scroll.addView(root);
        new AlertDialog.Builder(activity)
                .setTitle("宝可梦SA 设置")
                .setView(scroll)
                .setNegativeButton("关闭", null)
                .show();
    }
}