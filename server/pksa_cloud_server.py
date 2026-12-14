#!/usr/bin/env python3
"""PKSA cloud save API (stdlib only: http.server + sqlite3).

Endpoints (JSON unless noted):
  POST /register  {"user":"..","pass":".."}            -> {"token":"..","user":".."}
  POST /login     {"user":"..","pass":".."}            -> {"token":"..","user":".."}
  POST /upload    {"token":"..","slot":"自动存档1","data":"<base64>"} -> {"ok":true,"size":N}
  GET  /download?token=..&slot=..                      -> raw bytes (application/octet-stream)
  GET  /list?token=..                                  -> {"slots":[{slot,size,updated}]}
  GET  /health                                         -> {"ok":true}

Storage: saves.db (SQLite) next to this file. Passwords use PBKDF2-HMAC-SHA256
with a per-user salt; tokens are random 32-byte hex strings stored in the DB.
"""
import base64
import hashlib
import json
import os
import secrets
import sqlite3
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "saves.db")
PORT = int(os.environ.get("PKSA_PORT", "18087"))
ITER = 120_000
MAX_BODY = 16 * 1024 * 1024  # 16 MB per save upload


def db():
    conn = sqlite3.connect(DB, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS users(
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             name TEXT UNIQUE NOT NULL,
             salt TEXT NOT NULL,
             hash TEXT NOT NULL,
             token TEXT,
             created INTEGER NOT NULL)"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS tokens(
             token TEXT PRIMARY KEY,
             user_id INTEGER NOT NULL,
             created INTEGER NOT NULL)"""
    )
    # One-time migration: keep whatever single token older builds already had.
    try:
        conn.execute(
            """INSERT OR IGNORE INTO tokens(token,user_id,created)
               SELECT token,id,created FROM users WHERE token IS NOT NULL""")
        # Clear the legacy column so later connections do not re-seed revoked rows.
        conn.execute("UPDATE users SET token=NULL")
        conn.commit()
    except Exception:
        pass
    conn.execute(
        """CREATE TABLE IF NOT EXISTS saves(
             user_id INTEGER NOT NULL,
             game TEXT NOT NULL DEFAULT 'pksa',
             slot TEXT NOT NULL,
             data BLOB NOT NULL,
             updated INTEGER NOT NULL,
             PRIMARY KEY(user_id, game, slot))"""
    )
    # One-time migration for databases created before slots were per-game:
    # rebuild the table because SQLite cannot change a primary key in place.
    cols = [r[1] for r in conn.execute("PRAGMA table_info(saves)")]
    if "game" not in cols:
        conn.execute("ALTER TABLE saves RENAME TO saves_old")
        conn.execute(
            """CREATE TABLE saves(
                 user_id INTEGER NOT NULL,
                 game TEXT NOT NULL DEFAULT 'pksa',
                 slot TEXT NOT NULL,
                 data BLOB NOT NULL,
                 updated INTEGER NOT NULL,
                 PRIMARY KEY(user_id, game, slot))"""
        )
        conn.execute(
            """INSERT INTO saves(user_id, game, slot, data, updated)
               SELECT user_id, 'pksa', slot, data, updated FROM saves_old""")
        conn.execute("DROP TABLE saves_old")
        conn.commit()
    return conn


def game_of(value):
    """Slot namespace: one account can keep separate saves per game."""
    g = str(value or "pksa").strip().lower()
    if not g or len(g) > 32 or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for c in g):
        g = "pksa"
    return g


def pw_hash(password: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                               bytes.fromhex(salt_hex), ITER).hex()


class Handler(BaseHTTPRequestHandler):
    server_version = "PKSACloud/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def _send(self, code, body=b"", ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return None
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return None

    def _auth(self, token):
        if not token:
            return None
        conn = db()
        try:
            row = conn.execute(
                "SELECT u.id,u.name FROM tokens t JOIN users u ON u.id=t.user_id "
                "WHERE t.token=?", (token,)).fetchone()
            return row
        finally:
            conn.close()

    # ------------------------------------------------------------- handlers ---
    def do_POST(self):
        path = urlparse(self.path).path
        body = self._body()
        if body is None:
            return self._json(400, {"error": "bad json"})
        if path in ("/register", "/login"):
            user = str(body.get("user", "")).strip()
            pwd = str(body.get("pass", ""))
            if not user or not pwd:
                return self._json(400, {"error": "user/pass required"})
            conn = db()
            try:
                row = conn.execute("SELECT id,salt,hash FROM users WHERE name=?",
                                   (user,)).fetchone()
                if path == "/register":
                    if row:
                        return self._json(409, {"error": "user exists"})
                    salt = secrets.token_hex(16)
                    token = secrets.token_hex(32)
                    now = int(time.time())
                    conn.execute(
                        "INSERT INTO users(name,salt,hash,token,created) VALUES(?,?,?,?,?)",
                        (user, salt, pw_hash(pwd, salt), token, now))
                    uid = conn.execute("SELECT id FROM users WHERE name=?", (user,)).fetchone()[0]
                    conn.execute("INSERT INTO tokens(token,user_id,created) VALUES(?,?,?)",
                                 (token, uid, now))
                    conn.commit()
                    return self._json(200, {"token": token, "user": user})
                if not row or pw_hash(pwd, row[1]) != row[2]:
                    return self._json(401, {"error": "bad credentials"})
                token = secrets.token_hex(32)
                now = int(time.time())
                conn.execute("INSERT INTO tokens(token,user_id,created) VALUES(?,?,?)",
                             (token, row[0], now))
                # keep the newest 8 tokens per user, drop the rest
                conn.execute(
                    """DELETE FROM tokens WHERE user_id=? AND token NOT IN (
                         SELECT token FROM tokens WHERE user_id=?
                         ORDER BY created DESC, rowid DESC LIMIT 8)""",
                    (row[0], row[0]))
                conn.commit()
                return self._json(200, {"token": token, "user": user})
            finally:
                conn.close()

        if path == "/upload":
            who = self._auth(body.get("token"))
            if not who:
                return self._json(401, {"error": "bad token"})
            game = game_of(body.get("game"))
            slot = str(body.get("slot", "")).strip()
            raw = body.get("data")
            if not slot or not isinstance(raw, str):
                return self._json(400, {"error": "slot/data required"})
            try:
                blob = base64.b64decode(raw)
            except Exception:
                return self._json(400, {"error": "bad base64"})
            if len(blob) > MAX_BODY:
                return self._json(413, {"error": "too large"})
            conn = db()
            try:
                conn.execute(
                    "INSERT INTO saves(user_id,game,slot,data,updated) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(user_id,game,slot) DO UPDATE SET data=excluded.data, "
                    "updated=excluded.updated",
                    (who[0], game, slot, blob, int(time.time())))
                conn.commit()
            finally:
                conn.close()
            return self._json(200, {"ok": True, "size": len(blob)})

        return self._json(404, {"error": "not found"})

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/health":
            return self._json(200, {"ok": True, "time": int(time.time())})
        who = self._auth((q.get("token") or [None])[0])
        if not who:
            return self._json(401, {"error": "bad token"})
        conn = db()
        try:
            if u.path == "/list":
                game = game_of((q.get("game") or [None])[0])
                rows = conn.execute(
                    "SELECT slot,length(data),updated FROM saves "
                    "WHERE user_id=? AND game=? ORDER BY updated DESC",
                    (who[0], game)).fetchall()
                return self._json(200, {"slots": [
                    {"slot": r[0], "size": r[1], "updated": r[2]} for r in rows]})
            if u.path == "/download":
                game = game_of((q.get("game") or [None])[0])
                slot = (q.get("slot") or [""])[0]
                row = conn.execute(
                    "SELECT data FROM saves WHERE user_id=? AND game=? AND slot=?",
                    (who[0], game, slot)).fetchone()
                if not row:
                    return self._json(404, {"error": "no such slot"})
                return self._send(200, bytes(row[0]), "application/octet-stream")
        finally:
            conn.close()
        return self._json(404, {"error": "not found"})


def main():
    db().close()
    class Server(ThreadingHTTPServer):
        # Refuse a second bind on the same port instead of silently sharing it
        # (Windows SO_REUSEADDR would let several instances listen and only one
        # would get connections, which made the API look "up but dead").
        allow_reuse_address = False

    srv = Server(("0.0.0.0", PORT), Handler)
    try:
        print("PKSA cloud API listening on 0.0.0.0:%d (db=%s)" % (PORT, DB), flush=True)
    except Exception:
        pass
    srv.serve_forever()


if __name__ == "__main__":
    main()