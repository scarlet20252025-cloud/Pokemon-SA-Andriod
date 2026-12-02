"""Add E-level timing logs to DeployActivity.copyAssetZip and extract()."""
import io, sys

P = r"E:\Games\Pokemon-SA-Andriod\app-shell\src\com\saplay\rpgm\DeployActivity.java"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
s = io.open(P, encoding="utf-8", newline="").read()
if "COPY done" in s:
    print("already logged")
    sys.exit(0)

a = '        File tmp = new File(dst.getPath() + ".part");'
b = ('        final long __copyT0 = android.os.SystemClock.elapsedRealtime();\n'
     '        android.util.Log.e("PKSA-Deploy", "COPY start");\n' + a)
if a not in s:
    sys.exit("copy anchor missing")
s = s.replace(a, b, 1)

c = ('        if (size > 0 && tmp.length() != size) {\n'
     '            throw new IllegalStateException("zip 复制不完整: " + tmp.length() + "/" + size);\n'
     '        }\n    }')
d = ('        if (size > 0 && tmp.length() != size) {\n'
     '            throw new IllegalStateException("zip 复制不完整: " + tmp.length() + "/" + size);\n'
     '        }\n'
     '        android.util.Log.e("PKSA-Deploy", "COPY done " + tmp.length() + " bytes in "\n'
     '                + (android.os.SystemClock.elapsedRealtime() - __copyT0) + " ms");\n    }')
if c not in s:
    sys.exit("copy tail anchor missing")
s = s.replace(c, d, 1)

e = '    private void extract(File target) throws Exception {'
f = ('    private void extract(File target) throws Exception {\n'
     '        final long __extT0 = android.os.SystemClock.elapsedRealtime();\n'
     '        android.util.Log.e("PKSA-Deploy", "EXTRACT start");')
if e not in s:
    sys.exit("extract anchor missing")
s = s.replace(e, f, 1)

io.open(P, "w", encoding="utf-8", newline="").write(s)
print("logging added (copy start/done, extract start)")