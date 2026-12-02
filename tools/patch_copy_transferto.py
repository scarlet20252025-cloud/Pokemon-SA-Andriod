"""Replace DeployActivity.copyAssetZip with a FileChannel.transferTo version.

Uses exact index anchors (method start -> next method start) so nothing is
duplicated. Idempotent: refuses if transferTo is already present.
"""
import io, sys

P = r"E:\Games\Pokemon-SA-Andriod\app-shell\src\com\saplay\rpgm\DeployActivity.java"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

s = io.open(P, encoding="utf-8", newline="").read()
if "transferTo" in s:
    print("already patched")
    sys.exit(0)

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
        java.io.FileInputStream fis = new java.io.FileInputStream(afd.getFileDescriptor());
        try {
            java.nio.channels.FileChannel src = fis.getChannel();
            java.io.FileOutputStream fos = new java.io.FileOutputStream(tmp);
            try {
                java.nio.channels.FileChannel out = fos.getChannel();
                long total = 0;
                int lastPct = -5;
                while (size > 0 && total < size) {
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
                out.force(true);
            } finally {
                fos.close();
            }
        } finally {
            fis.close();
            afd.close();
        }
        long expected = size;
        if (expected > 0 && tmp.length() != expected) {
            throw new IllegalStateException("zip 复制不完整: " + tmp.length() + "/" + expected);
        }
    }

    '''

s = s[:i] + NEW + s[j:]
io.open(P, "w", encoding="utf-8", newline="").write(s)
print("patched; new method length:", len(NEW))