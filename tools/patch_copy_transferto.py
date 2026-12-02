"""Rewrite copyAssetZip: transferTo first, full-stream fallback if short.

Keeps the no-fsync behaviour (the fsync was what stalled at 99%) and adds a
robust fallback so a partial sendfile never triggers the whole 90 s extract.
"""
import io, sys

P = r"E:\Games\Pokemon-SA-Andriod\app-shell\src\com\saplay\rpgm\DeployActivity.java"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

s = io.open(P, encoding="utf-8", newline="").read()
i = s.index("private void copyAssetZip")
j = s.index("private void extractBootstrap", i)

NEW = '''private void copyAssetZip(File dst) throws Exception {
        File tmp = new File(dst.getPath() + ".part");
        if (tmp.exists()) {
            tmp.delete();
        }
        android.content.res.AssetFileDescriptor afd = getAssets().openFd(ASSET_ZIP);
        long size = afd.getLength();
        long startOff = afd.getStartOffset();
        boolean ok = false;
        if (size > 0) {
            java.io.FileInputStream fis = new java.io.FileInputStream(afd.getFileDescriptor());
            try {
                java.nio.channels.FileChannel src = fis.getChannel();
                java.io.FileOutputStream fos = new java.io.FileOutputStream(tmp);
                try {
                    java.nio.channels.FileChannel out = fos.getChannel();
                    long total = 0;
                    int lastPct = -5;
                    while (total < size) {
                        long n = src.transferTo(startOff + total, size - total, out);
                        if (n <= 0) {
                            break;
                        }
                        total += n;
                        int pct = (int) Math.min(99, total * 100 / size);
                        if (pct >= lastPct + 5) {
                            lastPct = pct;
                            final int shown = pct;
                            runOnUiThread(new Runnable() {
                                @Override
                                public void run() {
                                    if (dialog != null) {
                                        dialog.setMessage("正在复制游戏数据 " + shown + "%…");
                                    }
                                }
                            });
                        }
                    }
                } finally {
                    fos.close();
                }
            } finally {
                fis.close();
            }
            ok = (tmp.length() == size);
        }
        if (!ok) {
            // Fallback: plain stream copy (some devices return a short transferTo).
            if (tmp.exists()) {
                tmp.delete();
            }
            java.io.InputStream in = getAssets().open(ASSET_ZIP);
            try {
                java.io.FileOutputStream os = new java.io.FileOutputStream(tmp);
                try {
                    byte[] buf = new byte[4 * 1024 * 1024];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        os.write(buf, 0, n);
                    }
                } finally {
                    os.close();
                }
            } finally {
                in.close();
            }
        }
        afd.close();
        if (size > 0 && tmp.length() != size) {
            throw new IllegalStateException("zip 复制不完整: " + tmp.length() + "/" + size);
        }
    }

    '''

s = s[:i] + NEW + s[j:]
io.open(P, "w", encoding="utf-8", newline="").write(s)
print("rewrote copyAssetZip with transferTo + stream fallback")