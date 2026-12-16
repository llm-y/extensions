#!/usr/bin/env python3
"""Gambar ikon llmy (PNG 16/32/48/128) hanya dengan zlib dan struct.

Kotak biru membulat dengan huruf "L" putih. Jalankan dari folder ekstensi:
    python3 tools/ikon.py
"""
import os
import struct
import zlib

BIRU = (26, 115, 232)
PUTIH = (255, 255, 255)


def png(w, h, piksel):
    """piksel: daftar baris, tiap baris daftar (r, g, b, a)."""
    def potong(jenis, isi):
        badan = jenis + isi
        return struct.pack(">I", len(isi)) + badan + struct.pack(">I", zlib.crc32(badan) & 0xFFFFFFFF)

    mentah = b"".join(b"\x00" + bytes(c for p in baris for c in p) for baris in piksel)
    return (b"\x89PNG\r\n\x1a\n"
            + potong(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + potong(b"IDAT", zlib.compress(mentah, 9))
            + potong(b"IEND", b""))


def ikon(n):
    r = n * 0.22  # jari-jari sudut
    tebal = max(2, round(n * 0.14))
    x0, x1 = round(n * 0.32), round(n * 0.70)
    y0, y1 = round(n * 0.22), round(n * 0.78)
    baris = []
    for y in range(n):
        b = []
        for x in range(n):
            # di luar sudut membulat -> transparan
            cx = min(max(x + 0.5, r), n - r)
            cy = min(max(y + 0.5, r), n - r)
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 > r * r:
                b.append((0, 0, 0, 0))
                continue
            huruf = (x0 <= x < x0 + tebal and y0 <= y < y1) or (x0 <= x < x1 and y1 - tebal <= y < y1)
            b.append((*(PUTIH if huruf else BIRU), 255))
        baris.append(b)
    return png(n, n, baris)


if __name__ == "__main__":
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "icons")
    os.makedirs(folder, exist_ok=True)
    for n in (16, 32, 48, 128):
        with open(os.path.join(folder, f"{n}.png"), "wb") as f:
            f.write(ikon(n))
    print("ikon ditulis ke", os.path.normpath(folder))
