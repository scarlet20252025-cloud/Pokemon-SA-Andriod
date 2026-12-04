#!/usr/bin/env python3
"""Minimal TCP forwarder, used to give USB-only test phones access to the
cloud-save API while their Wi-Fi is down.

    python tools/tcp-forward.py [--listen 127.0.0.1:18087] [--target 10.13.24.1:18087]

Then on the host:  adb reverse tcp:18087 tcp:18087
and in the game's settings sheet set 服务器地址 = http://127.0.0.1:18087

Only for local verification; the shipped app talks to the frp/公网 address.
"""
import argparse
import socket
import sys
import threading


def pipe(src, dst):
    try:
        while True:
            chunk = src.recv(65536)
            if not chunk:
                break
            dst.sendall(chunk)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def handle(client, target):
    try:
        upstream = socket.create_connection(target, timeout=8)
    except OSError as exc:
        sys.stderr.write("connect %s: %s\n" % (target, exc))
        client.close()
        return
    threading.Thread(target=pipe, args=(client, upstream), daemon=True).start()
    threading.Thread(target=pipe, args=(upstream, client), daemon=True).start()


def hostport(s):
    host, _, port = s.rpartition(":")
    return host, int(port)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", default="127.0.0.1:18087")
    ap.add_argument("--target", default="10.13.24.1:18087")
    args = ap.parse_args()
    listen = hostport(args.listen)
    target = hostport(args.target)

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(listen)
    srv.listen(64)
    print("forwarding %s:%d -> %s:%d" % (listen + target), flush=True)
    while True:
        client, _ = srv.accept()
        threading.Thread(target=handle, args=(client, target), daemon=True).start()


if __name__ == "__main__":
    main()