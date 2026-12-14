package com.saplay.rpgm;

import android.app.Activity;
import android.os.Handler;
import android.os.Looper;
import android.util.Base64;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;

/**
 * Cloud save client for the thin Python API (server/pksa_cloud_server.py).
 *
 * All calls run on a worker thread; results are posted back to the main thread
 * for Toasts. The token + username live in SharedPreferences("pksa_cloud").
 */
public final class PksaCloud {
    public static final String PREFS = "pksa_cloud";
    public static final String KEY_TOKEN = "token";
    public static final String KEY_USER = "user";
    public static final String KEY_BASE = "base";

    /* Point this at your server. The pcs LAN host runs the default.
     * TEST BUILD: 127.0.0.1 works through `adb reverse tcp:18087 tcp:18087`
     * when the test phone has no Wi-Fi. Restore the LAN/public address for
     * the release build. */
    public static final String DEFAULT_BASE = "http://39.108.93.52:10023";

    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    private PksaCloud() {
    }

    /**
     * The server address is fixed at build time; there is no in-game editor.
     * A leftover "base" preference from an older build is ignored on purpose.
     */
    private static String base(Activity a) {
        return DEFAULT_BASE;
    }

    /**
     * Cloud slot namespace. One account serves several ports; the server keeps
     * a separate slot list per game so the Pokemon SA saves and the Mind & Body
     * saves never overwrite each other.
     */
    private static String game(Activity a) {
        String pkg = a.getPackageName();
        if (pkg == null) {
            return "pksa";
        }
        return pkg.endsWith("mindbody") ? "mindbody" : "pksa";
    }

    private static void toast(final Activity a, final String msg) {
        MAIN.post(new Runnable() {
            @Override
            public void run() {
                Toast.makeText(a, msg, Toast.LENGTH_LONG).show();
            }
        });
    }

    // ---------------------------------------------------------------- http ---
    private static String postJson(String url, JSONObject body) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(8000);
        c.setReadTimeout(15000);
        c.setRequestMethod("POST");
        c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "application/json");
        OutputStream os = c.getOutputStream();
        try {
            os.write(body.toString().getBytes("UTF-8"));
        } finally {
            os.close();
        }
        int code = c.getResponseCode();
        if (code >= 400) {
            // getInputStream() on a 4xx throws FileNotFoundException whose
            // message is just the URL - which then surfaced as "网络错误:
            // http://.../login" for a plain wrong password. Read the error
            // body and let callers branch on the status.
            throw new HttpException(code, errorText(c, "HTTP " + code));
        }
        InputStream is = c.getInputStream();
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = is.read(buf)) > 0) {
            bo.write(buf, 0, n);
        }
        is.close();
        return new String(bo.toByteArray(), "UTF-8");
    }

    /** Server {"error": "..."} text for a failed request, with a fallback. */
    private static String errorText(HttpURLConnection c, String fallback) {
        try {
            InputStream es = c.getErrorStream();
            if (es != null) {
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                byte[] buf = new byte[4096];
                int n;
                while ((n = es.read(buf)) > 0) {
                    bo.write(buf, 0, n);
                }
                es.close();
                String body = new String(bo.toByteArray(), "UTF-8");
                try {
                    String e = new JSONObject(body).optString("error", "");
                    if (!e.isEmpty()) {
                        return e;
                    }
                } catch (Throwable ignored) {
                }
                if (!body.isEmpty()) {
                    return body;
                }
            }
        } catch (Throwable ignored) {
        }
        return fallback;
    }

    public static void login(final Activity a, final String user, final String pass,
                             final boolean register) {
        final String base = base(a);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    JSONObject body = new JSONObject();
                    body.put("user", user);
                    body.put("pass", pass);
                    String resp = postJson(base + (register ? "/register" : "/login"), body);
                    JSONObject j = new JSONObject(resp);
                    String token = j.optString("token", "");
                    if (token.isEmpty()) {
                        toast(a, "失败：" + j.optString("error", resp));
                        return;
                    }
                    a.getSharedPreferences(PREFS, 0).edit()
                            .putString(KEY_TOKEN, token)
                            .putString(KEY_USER, user)
                            .apply();
                    toast(a, (register ? "注册成功：" : "登录成功：") + user);
                    PksaSettingsDialog.refresh(a);
                } catch (Throwable t) {
                    if (t instanceof HttpException) {
                        int code = ((HttpException) t).code;
                        if (code == 401) {
                            toast(a, register ? "注册失败：用户名或密码不合法"
                                    : "登录失败：用户名或密码错误");
                            return;
                        }
                        if (code == 409) {
                            toast(a, "注册失败：用户名已存在");
                            return;
                        }
                        toast(a, (register ? "注册失败：" : "登录失败：") + t.getMessage());
                    } else if (t instanceof java.net.SocketTimeoutException) {
                        toast(a, "连接超时，请重试");
                    } else if (t instanceof java.net.ConnectException) {
                        toast(a, "连不上服务器，请检查网络");
                    } else {
                        toast(a, "网络错误：" + t.getMessage());
                    }
                }
            }
        }).start();
    }

    private static File saveDir(Activity a) {
        if ("mindbody".equals(game(a))) {
            // The engine's cwd is files/ (.mkxp_pathcache.bin sits there and
            // Ruby's relative File paths resolve against it), while the game
            // assets live in files/game. Auto Multi Save therefore writes
            // "File A/Auto N.rxdata" straight into files/.
            return a.getFilesDir();
        }
        return new File(a.getFilesDir(), "game/存档");
    }

    /** True for Auto Multi Save slot names, never for Data/*.rxdata game files. */
    private static boolean isSaveSlot(String name) {
        return name.matches("^(Game|File [A-H]|Auto [1-3]|Backup\\d+)\\.rxdata$");
    }

    /** Mind & Body saves live in files/, but scan the old spots too. */
    private static java.util.List<File> saveFiles(Activity a) {
        java.util.List<File> out = new java.util.ArrayList<File>();
        File base = a.getFilesDir();
        File[] dirs = {base, new File(base, "game"), new File(base, "game/Data")};
        for (File dir : dirs) {
            File[] files = dir == null ? null : dir.listFiles();
            if (files == null) {
                continue;
            }
            for (File f : files) {
                if (f.isFile() && isSaveSlot(f.getName())) {
                    out.add(f);
                }
            }
        }
        return out;
    }

    /** Upload every *.rxdata in files/game/存档 as individual slots. */
    public static void upload(final Activity a) {
        final String token = a.getSharedPreferences(PREFS, 0).getString(KEY_TOKEN, null);
        if (token == null) {
            toast(a, "请先登录");
            return;
        }
        final String base = base(a);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    java.util.List<File> files = saveFiles(a);
                    android.util.Log.d("PKSA-cloud", "saveDir=" + saveDir(a)
                            + " exists=" + saveDir(a).isDirectory()
                            + " root=" + new File(a.getFilesDir(), "game")
                            + " slots=" + files.size());
                    for (File f : files) {
                        android.util.Log.d("PKSA-cloud", "slot " + f.getAbsolutePath()
                                + " " + f.length());
                    }
                    if (files.isEmpty()) {
                        toast(a, "本地没有存档文件");
                        return;
                    }
                    int ok = 0;
                    for (File f : files) {
                        byte[] raw = readAll(f);
                        JSONObject body = new JSONObject();
                        body.put("token", token);
                        body.put("game", game(a));
                        body.put("slot", f.getName());
                        body.put("data", Base64.encodeToString(raw, Base64.NO_WRAP));
                        String resp = postJson(base + "/upload", body);
                        if (resp.contains("\"ok\": true") || resp.contains("\"ok\":true")) {
                            ok++;
                        }
                    }
                    toast(a, "上传完成：" + ok + " 个存档");
                } catch (Throwable t) {
                    if (t instanceof HttpException && ((HttpException) t).code == 401) {
                        a.getSharedPreferences(PREFS, 0).edit().remove(KEY_TOKEN).apply();
                        toast(a, "上传失败：登录已失效，请重新登录");
                    } else {
                        toast(a, "上传失败：" + t.getMessage());
                    }
                }
            }
        }).start();
    }

    /** Download every slot the account has and write it into files/game/存档. */
    public static void download(final Activity a) {
        final String token = a.getSharedPreferences(PREFS, 0).getString(KEY_TOKEN, null);
        if (token == null) {
            toast(a, "请先登录");
            return;
        }
        final String base = base(a);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    String list = get(base + "/list?token=" + URLEncoder.encode(token, "UTF-8")
                            + "&game=" + URLEncoder.encode(game(a), "UTF-8"));
                    JSONObject j = new JSONObject(list);
                    org.json.JSONArray slots = j.optJSONArray("slots");
                    if (slots == null || slots.length() == 0) {
                        toast(a, "云端没有存档");
                        return;
                    }
                    File dir = saveDir(a);
                    if (!dir.isDirectory()) {
                        dir.mkdirs();
                    }
                    int ok = 0;
                    for (int i = 0; i < slots.length(); i++) {
                        String slot = slots.getJSONObject(i).optString("slot", "");
                        if (slot.isEmpty()) {
                            continue;
                        }
                        byte[] blob = getBytes(base + "/download?token="
                                + URLEncoder.encode(token, "UTF-8")
                                + "&game=" + URLEncoder.encode(game(a), "UTF-8")
                                + "&slot=" + URLEncoder.encode(slot, "UTF-8"));
                        File out = new File(dir, slot);
                        FileOutputStream os = new FileOutputStream(out);
                        try {
                            os.write(blob);
                        } finally {
                            os.close();
                        }
                        ok++;
                    }
                    toast(a, "下载完成：" + ok + " 个存档");
                } catch (Throwable t) {
                    if (t instanceof HttpException && ((HttpException) t).code == 401) {
                        a.getSharedPreferences(PREFS, 0).edit().remove(KEY_TOKEN).apply();
                        toast(a, "下载失败：登录已失效，请重新登录");
                    } else {
                        toast(a, "下载失败：" + t.getMessage());
                    }
                }
            }
        }).start();
    }

    /**
     * Fetch the slot list (name/size/updated) for the settings sheet.
     * Callback always runs on the main thread.
     */
    public interface SlotsCallback {
        void onSlots(org.json.JSONArray slots, String error);
    }

    public static void list(final Activity a, final SlotsCallback cb) {
        final String token = a.getSharedPreferences(PREFS, 0).getString(KEY_TOKEN, null);
        if (token == null) {
            cb.onSlots(null, "未登录");
            return;
        }
        final String base = base(a);
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    String resp = get(base + "/list?token=" + URLEncoder.encode(token, "UTF-8")
                            + "&game=" + URLEncoder.encode(game(a), "UTF-8"));
                    final org.json.JSONArray slots = new JSONObject(resp).optJSONArray("slots");
                    MAIN.post(new Runnable() {
                        @Override
                        public void run() {
                            cb.onSlots(slots, null);
                        }
                    });
                } catch (final Throwable t) {
                    final String msg;
                    if (t instanceof HttpException && ((HttpException) t).code == 401) {
                        a.getSharedPreferences(PREFS, 0).edit().remove(KEY_TOKEN).apply();
                        msg = "登录已失效，请重新登录";
                    } else if (t instanceof HttpException) {
                        msg = "服务器返回 HTTP " + ((HttpException) t).code;
                    } else {
                        msg = "连接失败，请检查网络";
                    }
                    MAIN.post(new Runnable() {
                        @Override
                        public void run() {
                            cb.onSlots(null, msg);
                        }
                    });
                }
            }
        }).start();
    }

    private static byte[] readAll(File f) throws Exception {
        FileInputStream is = new FileInputStream(f);
        try {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) > 0) {
                bo.write(buf, 0, n);
            }
            return bo.toByteArray();
        } finally {
            is.close();
        }
    }

    private static String get(String url) throws Exception {
        return new String(getBytes(url), "UTF-8");
    }

    /** HTTP status error (so callers can tell 401 from a dead network). */
    public static class HttpException extends Exception {
        public final int code;

        public HttpException(int code, String msg) {
            super(msg);
            this.code = code;
        }
    }

    private static byte[] getBytes(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(8000);
        c.setReadTimeout(20000);
        int code = c.getResponseCode();
        if (code >= 400) {
            throw new HttpException(code, "HTTP " + code);
        }
        InputStream is = c.getInputStream();
        try {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) > 0) {
                bo.write(buf, 0, n);
            }
            return bo.toByteArray();
        } finally {
            is.close();
        }
    }
}