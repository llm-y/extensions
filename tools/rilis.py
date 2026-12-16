#!/usr/bin/env python3
"""Paket rilis ekstensi llmy (dipakai `.github/workflows/release.yml`, bisa dijalankan lokal).

  python3 tools/rilis.py versi                      -> versi berikutnya dari tag + pesan commit (feat:/#minor, #major, lainnya patch)
  python3 tools/rilis.py paket <versi> <out> [--chrome <bin> --key <pem>]

Isi <out>:
- llmy-chrome.zip          untuk Load unpacked (dengan `key`: ID tetap dnekbgilkmbbefgiahafboigkapfjbcg)
- llmy-chrome.tar.gz       sama, untuk `llmy chrome install` (tar ada di Linux, macOS, Windows 10+; GNU tar tidak membaca zip)
- llmy-chrome-webstore.zip tanpa `key` (Chrome Web Store menolak manifest ber-`key`; ID store ditentukan store)
- llmy-chrome.crx          CRX3 ditandatangani kunci ekstensi (bila --chrome dan --key), untuk pemasangan lewat kebijakan
- updates.xml              manifest pembaruan untuk `update_url` kebijakan (menunjuk crx rilis ini)
- SHA256SUMS
Hanya berkas ekstensi yang ikut (bukan test/, tools/, .github/).
"""
import base64, hashlib, io, json, os, re, shutil, struct, subprocess, sys, tarfile, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ["manifest.json", "background.js", "page.js", "popup.html", "popup.js", "LICENSE", "icons/16.png", "icons/32.png",
         "icons/48.png", "icons/128.png"]
REPO = "llm-y/extensions"


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def versi():
    man = json.loads((ROOT / "manifest.json").read_text())["version"]
    tags = [t for t in git("tag", "--list", "v*", "--sort=-v:refname").splitlines() if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    if not tags:
        return man
    a, b, c = map(int, tags[0][1:].split("."))
    log = git("log", f"{tags[0]}..HEAD", "--format=%s%n%b")
    if "#major" in log:
        a, b, c = a + 1, 0, 0
    elif re.search(r"(?m)^feat(\(.*\))?!?:", log) or "#minor" in log:
        b, c = b + 1, 0
    else:
        c += 1
    v = f"{a}.{b}.{c}"
    # manifest.json yang dinaikkan manual (lebih tinggi) didahulukan
    return man if tuple(map(int, man.split("."))) > (a, b, c) else v


def ext_id(key_b64):
    return "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(base64.b64decode(key_b64)).hexdigest()[:32])


def zip_dir(src, dst):
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(src).as_posix())


def crx_id(crx):
    """crx_id dari header CRX3 (SignedData field 1 di field 10000), untuk memastikan tanda tangan memakai kunci yang benar."""
    b = crx.read_bytes()
    assert b[:4] == b"Cr24" and struct.unpack("<I", b[4:8])[0] == 3, "bukan CRX3"
    hl = struct.unpack("<I", b[8:12])[0]
    h = b[12:12 + hl]
    i = 0
    while i < len(h):
        tag, i = varint(h, i)
        n, i = varint(h, i)
        if tag >> 3 == 10000:
            sd = h[i:i + n]
            assert sd[0] == 0x0a
            return "".join(chr(ord("a") + (x >> 4)) + chr(ord("a") + (x & 15)) for x in sd[2:2 + sd[1]])
        i += n
    raise ValueError("signed_header_data tidak ada")


def varint(b, i):
    v = s = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7f) << s
        s += 7
        if x < 0x80:
            return v, i


def paket(v, out, chrome=None, key=None):
    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as t:
        src = Path(t) / "llmy-chrome"
        for f in FILES:
            (src / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / f, src / f)
        man = json.loads((src / "manifest.json").read_text())
        man["version"] = v
        (src / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False) + "\n")
        eid = ext_id(man["key"])
        zip_dir(src, out / "llmy-chrome.zip")
        with tarfile.open(out / "llmy-chrome.tar.gz", "w:gz") as tz:
            tz.add(src, arcname="llmy-chrome")
        store = Path(t) / "store"
        shutil.copytree(src, store)
        ms = dict(man)
        ms.pop("key")
        (store / "manifest.json").write_text(json.dumps(ms, indent=2, ensure_ascii=False) + "\n")
        zip_dir(store, out / "llmy-chrome-webstore.zip")
        if chrome and key:
            r = subprocess.run([chrome, "--headless=new", "--no-sandbox", f"--user-data-dir={t}/profil", f"--pack-extension={src}",
                                f"--pack-extension-key={os.path.abspath(key)}"], capture_output=True, text=True, timeout=120)
            crx = Path(t) / "llmy-chrome.crx"
            if not crx.exists():
                sys.exit(f"Chrome tidak membuat crx: {r.stderr[-800:]}")
            got = crx_id(crx)
            if got != eid:
                sys.exit(f"crx ditandatangani kunci lain: {got} != {eid}")
            shutil.copy(crx, out / "llmy-chrome.crx")
            (out / "updates.xml").write_text(
                "<?xml version='1.0' encoding='UTF-8'?>\n"
                "<gupdate xmlns='http://www.google.com/update2/response' protocol='2.0'>\n"
                f"  <app appid='{eid}'>\n"
                f"    <updatecheck codebase='https://github.com/{REPO}/releases/download/v{v}/llmy-chrome.crx' version='{v}' />\n"
                "  </app>\n</gupdate>\n")
    sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in sorted(out.iterdir()))
    (out / "SHA256SUMS").write_text(sums)
    print(f"v{v} ({eid}) -> {out}: " + ", ".join(sorted(f.name for f in out.iterdir())))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["versi"]:
        print(versi())
    elif a[:1] == ["paket"] and len(a) >= 3:
        opt = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
        paket(a[1], a[2], opt("--chrome"), opt("--key"))
    else:
        sys.exit(__doc__)
