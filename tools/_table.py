"""RGSS Table locator.

Verified layout on real maps:
  'Table' <3 bytes> <i32 ndims> <i32 w> <i32 h> <i32 d> <i32 count> <int16 data>
The 3 bytes after 'Table' vary (they are part of the marshalled length), so
they are skipped rather than pattern-matched. count must equal w*h*d.
"""
import struct


def parse_table(buf):
    i = buf.find(b"Table")
    if i < 0:
        return None
    p = i + 8
    if p + 20 > len(buf):
        return None
    ndims, w, h, d = struct.unpack_from("<4i", buf, p)
    if ndims not in (2, 3) or not (5 <= w <= 500) or not (5 <= h <= 500) or not (1 <= d <= 4):
        return None
    count = struct.unpack_from("<i", buf, p + 16)[0]
    payload = p + 20
    if count != w * h * d:
        return None
    if payload + count * 2 > len(buf):
        return None
    return w, h, d, payload, count * 2