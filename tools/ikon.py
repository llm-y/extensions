#!/usr/bin/env python3
"""Gambar ikon llmy (PNG 16/32/48/128) dari lambang LLM-Y (`tools/lambang.png`, topeng putih).

Lambang lingkaran: cakram gradien ungu-koral merek LLM-Y dengan garis lambang putih.
Ikon 128 mengikuti panduan Chrome Web Store (developer.chrome.com/docs/webstore/images):
lingkaran berdiameter 112 px (±88% lebar) di tengah, sisanya transparan, tanpa bingkai
dan tanpa bayangan besar. Ikon kecil (16/32/48, toolbar dan halaman ekstensi) memakai
hampir seluruh kanvas agar tetap terbaca.

Butuh Pillow. Jalankan dari mana saja:
    python3 tools/ikon.py
"""
import os

from PIL import Image, ImageChops, ImageDraw

UNGU = (107, 79, 138)   # sudut kiri atas latar merek
KORAL = (200, 96, 90)   # sudut kanan bawah latar merek
SKALA = 8               # digambar besar lalu diperkecil (anti-alias)

# ukuran kanvas -> diameter lingkaran
DIAMETER = {16: 16, 32: 31, 48: 46, 128: 112}


def gradien(n):
    """Gradien diagonal UNGU -> KORAL, n x n."""
    t = Image.linear_gradient("L").resize((n, n))
    t = ImageChops.add(t, t.rotate(90), scale=2)  # diagonal kiri atas -> kanan bawah
    return Image.composite(Image.new("RGB", (n, n), KORAL), Image.new("RGB", (n, n), UNGU), t)


def ikon(n, lambang):
    besar = n * SKALA
    d = DIAMETER[n] * SKALA
    o = (besar - d) // 2
    # RGB transparan = putih (warna cincin luar), agar rata-rata di tepi tidak menggelap
    kanvas = Image.new("RGBA", (besar, besar), (255, 255, 255, 0))

    cakram = Image.new("L", (besar, besar), 0)
    ImageDraw.Draw(cakram).ellipse((o, o, o + d - 1, o + d - 1), fill=255)
    kanvas.paste(gradien(besar), (0, 0), cakram)

    garis = lambang.resize((d, d), Image.LANCZOS)
    putih = Image.new("RGBA", (d, d), (255, 255, 255, 255))
    kanvas.paste(putih, (o, o), garis)
    return kanvas.reduce(SKALA)  # rata-rata kotak: tanpa riak alfa di luar lingkaran


if __name__ == "__main__":
    sini = os.path.dirname(os.path.abspath(__file__))
    lambang = Image.open(os.path.join(sini, "lambang.png")).convert("L")
    folder = os.path.join(sini, "..", "icons")
    os.makedirs(folder, exist_ok=True)
    for n in DIAMETER:
        ikon(n, lambang).save(os.path.join(folder, f"{n}.png"), optimize=True)
    print("ikon ditulis ke", os.path.normpath(folder))
