package com.saplay.rpgm;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.util.TypedValue;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;

/**
 * Injects a "背景" section into the stock SAplay settings dialog.
 *
 * The smali patch only calls attach(activity, rootLayout) right before the
 * dialog is returned, using the two registers that already hold the activity
 * and the root LinearLayout (no new registers, no type changes -> no
 * VerifyError). All UI and click handling lives here in Java.
 */
public final class PksaBgMenu {
    private static final String USER_BG = "pksa_bg_user.png";

    private PksaBgMenu() {
    }

    private static int dp(Activity a, int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                a.getResources().getDisplayMetrics());
    }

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
            Toast.makeText(a, black ? "背景：纯黑（重启游戏后生效）" : "背景：默认图（重启游戏后生效）",
                    Toast.LENGTH_SHORT).show();
            /* Keep the window background (and the splash overlay source) in
             * sync immediately so a later restart never flashes the old art. */
            PksaBackground.apply(a);
        } catch (Throwable ignored) {
        }
    }

    private static void addButton(Activity a, LinearLayout parent, String label, final boolean black) {
        Button b = new Button(a);
        b.setText(label);
        b.setAllCaps(false);
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                setBg(a, black);
            }
        });
        parent.addView(b);
    }

    /**
     * Called from GamepadSettings.show() just before it returns the dialog.
     * Appends a background section to the stock settings layout.
     */
    public static void attach(Activity activity, ViewGroup root) {
        if (activity == null || root == null) {
            return;
        }
        try {
            if (!(root instanceof LinearLayout)) {
                return;
            }
            LinearLayout parent = (LinearLayout) root;
            TextView title = new TextView(activity);
            title.setText("背景");
            title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
            title.setTextColor(Color.WHITE);
            title.setPadding(0, dp(activity, 14), 0, dp(activity, 4));
            parent.addView(title);
            addButton(activity, parent, "使用默认背景图", false);
            addButton(activity, parent, "无背景（纯黑）", true);
        } catch (Throwable ignored) {
        }
    }
}