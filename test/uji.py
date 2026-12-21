#!/usr/bin/env python3
"""Uji ekstensi llmy di Chrome for Testing tanpa layar (headless=new).

Semua tool dijalankan lewat soket Unix host tiruan, seperti llmy nanti. CDP (lewat
--remote-debugging-pipe) hanya dipakai untuk meniru tindakan pengguna: membuka tab di luar
grup, membuka popup, menekan sakelar dan tombol serahkan, serta menutup browser.

    timeout 180 python3 -u test/uji.py

Lingkungan: LLMY_CHROME (binary Chrome), LLMY_UJI_DIR (folder kerja, bawaan scratch/ext/uji).
"""
import base64
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

FOLDER = os.path.dirname(os.path.abspath(__file__))
EKSTENSI = os.path.dirname(FOLDER)
AKAR = os.path.dirname(EKSTENSI)
KERJA = os.environ.get("LLMY_UJI_DIR") or os.path.join(AKAR, "scratch", "ext", "uji")
CHROME = os.environ.get("LLMY_CHROME") or os.path.expanduser(
    "~/.cache/puppeteer/chrome/linux-150.0.7871.24/chrome-linux64/chrome")
HOST = os.path.join(FOLDER, "host_tiruan.py")

HASIL = []


def cek(nama, ok, detail=""):
    HASIL.append(bool(ok))
    print(("LULUS " if ok else "GAGAL ") + nama + ("" if ok or not detail else f"  -- {str(detail)[:600]}"))
    return ok


def id_ekstensi():
    """ID dari `key` manifest: sha256 DER, 32 hex pertama, 0-f -> a-p."""
    with open(os.path.join(EKSTENSI, "manifest.json"), encoding="utf-8") as f:
        der = base64.b64decode(json.load(f)["key"])
    return "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(der).hexdigest()[:32])


# ---------- Klien soket (meniru llmy) ----------

class Llmy:
    def __init__(self, path):
        self.sok = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sok.connect(path)
        self.f = self.sok.makefile("rb")
        self.n = 0

    def kirim_mentah(self, baris):
        self.sok.sendall(baris)

    def balasan(self, batas=30):
        self.sok.settimeout(batas)
        baris = self.f.readline()
        if not baris:
            raise ConnectionError("soket ditutup host")
        return json.loads(baris)

    def __call__(self, tool, batas=30, **args):
        self.n += 1
        self.kirim_mentah((json.dumps({"id": self.n, "tool": tool, "args": args}) + "\n").encode())
        r = self.balasan(batas)
        if r.get("id") != self.n:
            raise AssertionError(f"id balasan {r.get('id')} != {self.n}")
        return r

    def tutup(self):
        self.sok.close()


# ---------- CDP lewat pipa (tindakan pengguna) ----------

class Cdp:
    def __init__(self, tulis, baca):
        self.tulis = tulis
        self.baca = baca
        self.n = 0
        self.balas = {}
        self.syarat = threading.Condition()
        threading.Thread(target=self._baca, daemon=True).start()

    def _baca(self):
        buf = b""
        while True:
            try:
                data = os.read(self.baca, 65536)
            except OSError:
                data = b""
            if not data:
                with self.syarat:
                    self.syarat.notify_all()
                return
            buf += data
            while b"\0" in buf:
                pesan, buf = buf.split(b"\0", 1)
                obj = json.loads(pesan)
                if "id" in obj:
                    with self.syarat:
                        self.balas[obj["id"]] = obj
                        self.syarat.notify_all()

    def __call__(self, method, params=None, sesi=None, batas=15):
        self.n += 1
        n = self.n
        pesan = {"id": n, "method": method, "params": params or {}}
        if sesi:
            pesan["sessionId"] = sesi
        os.write(self.tulis, json.dumps(pesan).encode() + b"\0")
        akhir = time.time() + batas
        with self.syarat:
            while n not in self.balas:
                sisa = akhir - time.time()
                if sisa <= 0:
                    raise TimeoutError(method)
                self.syarat.wait(sisa)
        r = self.balas.pop(n)
        if "error" in r:
            raise RuntimeError(f"{method}: {r['error']}")
        return r["result"]

    def halaman(self, url):
        """Buka tab lewat CDP (di luar grup llmy), kembalikan sesi."""
        t = self("Target.createTarget", {"url": url})["targetId"]
        return self("Target.attachToTarget", {"targetId": t, "flatten": True})["sessionId"]

    def eval(self, sesi, expr, batas=15):
        r = self("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True},
                 sesi=sesi, batas=batas)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")

    def tunggu(self, sesi, expr, batas=10):
        akhir = time.time() + batas
        while time.time() < akhir:
            try:
                if self.eval(sesi, expr):
                    return True
            except RuntimeError:
                pass
            time.sleep(0.2)
        return False


# ---------- Persiapan ----------

class Diam(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def server_web():
    h = functools.partial(Diam, directory=os.path.join(FOLDER, "halaman"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def pasang_host(profil, ext_id):
    """Manifest host di <user-data-dir>/NativeMessagingHosts (dibaca Chrome bila --user-data-dir diberikan)."""
    folder = os.path.join(profil, "NativeMessagingHosts")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "id.ll.llmy.json"), "w", encoding="utf-8") as f:
        json.dump({"name": "id.ll.llmy", "description": "llmy (host tiruan untuk uji)", "path": HOST,
                   "type": "stdio", "allowed_origins": [f"chrome-extension://{ext_id}/"]}, f, indent=2)
    os.chmod(HOST, 0o755)


def jalankan_chrome(profil, log):
    ke_chrome_r, ke_chrome_w = os.pipe()
    dari_chrome_r, dari_chrome_w = os.pipe()

    def anak():
        os.dup2(ke_chrome_r, 3)
        os.dup2(dari_chrome_w, 4)

    argumen = [CHROME, "--headless=new", "--no-sandbox", f"--user-data-dir={profil}",
               f"--load-extension={EKSTENSI}", "--no-first-run", "--no-default-browser-check",
               "--disable-background-networking", "--disable-component-update", "--window-size=1200,900",
               "--remote-debugging-pipe", "about:blank"]
    p = subprocess.Popen(argumen, stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=False,
                         preexec_fn=anak, start_new_session=True)
    for fd in (ke_chrome_r, dari_chrome_w):
        os.close(fd)
    return p, Cdp(ke_chrome_w, dari_chrome_r)


def tunggu_berkas(path, batas):
    akhir = time.time() + batas
    while time.time() < akhir:
        if os.path.exists(path):
            return True
        time.sleep(0.1)
    return False


def baca_log(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [json.loads(b) for b in f if b.strip()]
    except FileNotFoundError:
        return []


def ukuran_jpeg(data):
    """(lebar, tinggi) dari penanda SOF JPEG, atau None."""
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        m = data[i + 1]
        n = int.from_bytes(data[i + 2:i + 4], "big")
        if m in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + n
    return None


# ---------- Uji ----------

def uji(llmy, cdp, web, ext_id, log_host, sok_path):
    asal = f"http://127.0.0.1:{web.server_port}"
    lain = f"http://localhost:{web.server_port}"

    log = baca_log(log_host)
    argv = next((x["argv"] for x in log if "argv" in x), [])
    cek("host dijalankan dengan origin ekstensi", argv[:1] == [f"chrome-extension://{ext_id}/"], argv)
    halo = next((x["hello"] for x in log if "hello" in x), {})
    cek("hello: ext 0.1.0, proto 1, enabled", halo.get("ext") == "0.1.0" and halo.get("proto") == 1
        and halo.get("enabled") is True and "Chrome" in halo.get("ua", ""), halo)

    r = llmy("tabs")
    cek("tabs kosong sebelum open", r.get("ok") and r["result"]["tabs"] == [], r)

    r = llmy("open", url=f"{asal}/index.html")
    tab = r.get("result", {}).get("tab")
    cek("open menunggu muat", r.get("ok") and r["result"]["title"] == "Halaman Uji"
        and r["result"]["url"] == f"{asal}/index.html", r)
    r = llmy("tabs")
    cek("tabs memuat tab grup", r.get("ok") and [t["tab"] for t in r["result"]["tabs"]] == [tab], r)

    # --- snapshot ---
    r = llmy("read")
    s = r.get("result", {})
    teks = s.get("text", "")
    print("  --- snapshot ---\n  " + teks.replace("\n", "\n  ")[:3000])

    def baris(awal):
        return next((b for b in teks.split("\n") if awal in b), "")

    def ref(potongan):
        """Ref dari baris elemen interaktif pertama yang memuat potongan."""
        for b in teks.split("\n"):
            m = re.match(r"(## )?\[(e\d+)\] ", b)
            if m and potongan in b:
                return m.group(2)
        return ""

    cek("read: judul, url, jumlah ref", r.get("ok") and teks.startswith("# Halaman Uji\nurl: ")
        and s.get("refs", 0) >= 10 and s.get("truncated") is False and s.get("tab") == tab, r)
    cek("read: judul bagian ##", "## Halaman uji llmy" in teks and "## Pendaftaran" in teks)
    cek("read: textbox berlabel", 'textbox "Nama" value=""' in teks and 'textbox "Cari" value=""' in teks, teks)
    cek("read: password disamarkan", 'textbox "Kata sandi" type=password value=•••' in teks
        and "rahasia-123" not in teks, baris("sandi"))
    cek("read: nomor kartu disamarkan", "4111111111111111" not in teks and 'Nomor kartu' in teks, baris("kartu"))
    cek("read: combobox dengan opsi", 'combobox "Bahasa" value="id" options: Indonesia, English' in teks, baris("Bahasa"))
    cek("read: checkbox", 'checkbox "Ingat saya"' in teks and "checked" not in baris("Ingat saya"), baris("Ingat"))
    cek("read: aria-label dan aria-labelledby", 'button "Tutup dialog"' in teks and 'button "Simpan draf"' in teks)
    cek("read: tautan dengan alamat", 'link "Ke halaman kedua" -> /kedua.html' in teks, baris("kedua"))
    cek("read: elemen tersembunyi dilewati", "TERSEMBUNYI" not in teks and "TOMBOL-NOL" not in teks)
    cek("read: iframe lintas origin", f"[iframe {lain}]" in teks and "ISI-BINGKAI" not in teks, baris("iframe"))
    cek("read: paragraf teks", "Paragraf pembuka untuk diuji." in teks and "Teks awal" in teks)
    refs = {k: ref(v) for k, v in {
        "nama": 'textbox "Nama"', "cari": 'textbox "Cari"', "sandi": "Kata sandi", "bahasa": "combobox",
        "ingat": "Ingat saya", "ubah": "Ubah teks", "tunda": 'button "Tunda"', "kedua": "Ke halaman kedua",
        "bawah": "Tautan bawah"}.items()}
    cek("read: ref e1, e2, ... tersusun", all(v.startswith("e") for v in refs.values()), refs)

    r = llmy("read", find="kucing")
    t = r.get("result", {}).get("text", "")
    cek("read find: hanya yang cocok + judul", "kucing oranye" in t and "## Halaman uji llmy" in t
        and "Paragraf pembuka" not in t and "Teks awal" not in t, t)
    r = llmy("read", max=300)
    t = r.get("result", {}).get("text", "")
    cek("read max: dipotong", r.get("ok") and r["result"]["truncated"] is True and len(t) < 450, (len(t), t[-120:]))
    r = llmy("read", mode="text")
    t = r.get("result", {}).get("text", "")
    cek("read text: tanpa ref, tanpa rahasia", r.get("ok") and "Teks awal" in t and "[e" not in t
        and "rahasia-123" not in t and "TERSEMBUNYI" not in t, t[:400])
    r = llmy("click", ref=refs["ubah"])
    cek("mode text tidak menghapus ref", r.get("ok"), r)

    # --- type, select, click, key ---
    r = llmy("type", ref=refs["nama"], text="Budi")
    cek("type: nilai terisi", r.get("ok") and r["result"].get("value") == "Budi", r)
    t = llmy("read", find="gema")["result"]["text"]
    cek("type: event input sampai ke pelacak ala React", "gema: Budi" in t, t)
    r = llmy("type", ref=refs["sandi"], text="x")
    cek("type ke password ditolak", not r.get("ok") and "password" in r.get("error", ""), r)
    r = llmy("select", ref=refs["bahasa"], value="English")
    cek("select menurut teks", r.get("ok") and r["result"]["value"] == "en", r)
    r = llmy("select", ref=refs["bahasa"], value="id")
    cek("select menurut value", r.get("ok") and r["result"]["value"] == "id", r)
    r = llmy("select", ref=refs["bahasa"], value="Jawa")
    cek("select opsi tak ada ditolak", not r.get("ok") and "Indonesia" in r.get("error", ""), r)
    r = llmy("click", ref=refs["ingat"])
    t = llmy("read", find="Ingat")["result"]["text"]
    cek("click checkbox", r.get("ok") and 'checkbox "Ingat saya" checked' in t, t)
    teks = llmy("read")["result"]["text"]
    refs.update({k: ref(v) for k, v in {"nama": 'textbox "Nama"', "cari": 'textbox "Cari"', "ubah": "Ubah teks",
                                         "tunda": 'button "Tunda"', "kedua": "Ke halaman kedua",
                                         "bawah": "Tautan bawah"}.items()})
    r = llmy("type", ref=refs["nama"], text="", clear=False)
    r = llmy("key", keys="Enter")
    w = llmy("wait", text="Terkirim: Budi", ms=3000)
    t = llmy("read", find="Terkirim")["result"]["text"]
    cek("key Enter mengirim formulir", r.get("ok") and w.get("result", {}).get("found") is True
        and "Terkirim: Budi bahasa=id ingat=true" in t, (r, t))
    r = llmy("key", keys="Escape")
    t = llmy("read", find="Escape")["result"]["text"]
    cek("key Escape dengan keyCode", r.get("ok") and "Escape ditekan keyCode=27" in t, t)
    r = llmy("click", ref=refs["ubah"])
    t = llmy("read", find="Teks")["result"]["text"]
    cek("click tombol mengubah teks", r.get("ok") and "Teks sudah diubah" in t
        and r["result"]["url"].endswith("/index.html"), (r, t))

    # --- wait ---
    llmy("click", ref=refs["tunda"])
    t0 = time.time()
    r = llmy("wait", text="Muncul belakangan", ms=6000)
    cek("wait teks yang muncul belakangan", r.get("ok") and r["result"]["found"] is True and time.time() - t0 < 6, r)
    r = llmy("wait", text="tidak akan ada", ms=800)
    cek("wait teks tak ada: found false", r.get("ok") and r["result"]["found"] is False, r)
    t0 = time.time()
    r = llmy("wait", ms=500)
    cek("wait ms", r.get("ok") and 0.45 <= time.time() - t0 < 3, r)

    # --- scroll ---
    r = llmy("scroll", dy=500)
    cek("scroll dy", r.get("ok") and r["result"]["y"] >= 400 and r["result"]["height"] > 3000, r)
    r = llmy("scroll", ref=refs["bawah"])
    cek("scroll ke ref", r.get("ok") and r["result"]["y"] > 2000, r)
    r = llmy("scroll", dy=-100000)
    cek("scroll kembali ke atas", r.get("ok") and r["result"]["y"] == 0, r)

    # --- shot ---
    r = llmy("shot")
    ok = r.get("ok") and r["result"].get("mime") == "image/jpeg"
    data = base64.b64decode(r["result"]["data"]) if ok else b""
    dim = ukuran_jpeg(data) if data[:2] == b"\xff\xd8" else None
    cek("shot: JPEG sah dengan ukuran", ok and data[-2:] == b"\xff\xd9" and dim
        and dim == (r["result"]["w"], r["result"]["h"]) and dim[0] > 100, (dim, len(data), r.get("error")))

    # --- type + submit, navigate ---
    r = llmy("type", ref=refs["cari"], text="kopi susu", submit=True)
    t = llmy("read")["result"]
    cek("type submit: formulir GET berpindah halaman", r.get("ok") and "hasil.html?q=kopi+susu" in t["url"]
        and "Kueri: kopi susu" in t["text"], (r, t.get("url")))
    r = llmy("click", ref=refs["ubah"])
    cek("ref lama sesudah pindah halaman ditolak", not r.get("ok") and "not found" in r.get("error", ""), r)
    r = llmy("navigate", back=True)
    cek("navigate back", r.get("ok") and r["result"]["url"] == f"{asal}/index.html", r)
    teks = llmy("read")["result"]["text"]
    r = llmy("click", ref=ref("Ke halaman kedua"))
    cek("click tautan berpindah halaman", r.get("ok") and r["result"]["url"] == f"{asal}/kedua.html"
        and r["result"]["title"] == "Kedua", r)
    r = llmy("navigate", back=True)
    r2 = llmy("navigate", forward=True)
    r3 = llmy("navigate", reload=True)
    cek("navigate back, forward, reload", r.get("ok") and r["result"]["url"].endswith("/index.html")
        and r2.get("ok") and r2["result"]["url"].endswith("/kedua.html") and r3.get("ok"), (r, r2, r3))
    r = llmy("navigate", url=f"{asal}/index.html")
    cek("navigate url", r.get("ok") and r["result"]["title"] == "Halaman Uji", r)
    r = llmy("click", ref="e999")
    cek("ref tak dikenal ditolak", not r.get("ok") and "e999" in r.get("error", ""), r)

    # --- tab kedua ---
    r = llmy("open", url=f"{asal}/kedua.html")
    tab2 = r.get("result", {}).get("tab")
    r = llmy("tabs")
    cek("open baru: dua tab di grup", r.get("ok") and sorted(t["tab"] for t in r["result"]["tabs"])
        == sorted([tab, tab2]) and tab2 != tab, r)
    r = llmy("read", tab=tab2)
    cek("read tab tertentu", r.get("ok") and "Halaman kedua" in r["result"]["text"], r)
    r = llmy("close", tab=tab2)
    r2 = llmy("tabs")
    cek("close", r.get("ok") and [t["tab"] for t in r2["result"]["tabs"]] == [tab], r2)
    r = llmy("open", url=f"{asal}/kedua.html", new=False)
    cek("open new=false memakai tab yang ada", r.get("ok") and r["result"]["tab"] == tab
        and r["result"]["title"] == "Kedua", r)

    # --- URL terlarang ---
    for url in ["chrome://settings", "chrome-extension://%s/popup.html" % ext_id, "file:///etc/passwd",
                "javascript:alert(1)", "https://chromewebstore.google.com/detail/abc",
                "https://chrome.google.com/webstore/detail/abc", "data:text/html,hai"]:
        r = llmy("open", url=url)
        r2 = llmy("navigate", url=url)
        cek(f"URL ditolak: {url[:40]}", not r.get("ok") and not r2.get("ok"), (r, r2))
    r = llmy("tabs")
    cek("URL terlarang tidak membuka tab", r.get("ok") and len(r["result"]["tabs"]) == 1, r)

    # --- tab di luar grup ---
    luar = cdp.halaman(f"{asal}/luar.html")
    popup = cdp.halaman(f"chrome-extension://{ext_id}/popup.html")
    cek("popup termuat", cdp.tunggu(popup, "document.readyState === 'complete' && !!chrome.tabs"))
    id_luar = cdp.eval(popup, "chrome.tabs.query({}).then(t => t.find(x => (x.url || '').endsWith('/luar.html'))?.id)")
    cdp.tunggu(luar, "document.readyState === 'complete'")
    r = llmy("tabs")
    cek("tabs tidak memuat tab di luar grup", r.get("ok") and id_luar not in [t["tab"] for t in r["result"]["tabs"]]
        and len(r["result"]["tabs"]) == 1, r)
    hasil = [llmy("read", tab=id_luar), llmy("read", tab=id_luar, mode="text"), llmy("click", tab=id_luar, ref="e1"),
             llmy("shot", tab=id_luar), llmy("navigate", tab=id_luar, url=f"{asal}/kedua.html"),
             llmy("close", tab=id_luar)]
    cek("tab di luar grup tidak bisa dibaca atau disentuh", id_luar and all(not x.get("ok") for x in hasil)
        and all("llmy" in x.get("error", "") for x in hasil)
        and not any("TEKS-LUAR" in json.dumps(x) for x in hasil), hasil)
    masih = cdp.eval(popup, f"chrome.tabs.get({int(id_luar or 0)}).then(t => t.url)")
    cek("tab di luar grup tetap utuh", (masih or "").endswith("/luar.html"), masih)
    r = llmy("read", tab=999999)
    cek("tab tak ada ditolak", not r.get("ok"), r)

    # --- popup ---
    ada = cdp.tunggu(popup, "document.getElementById('status').textContent === 'Tersambung ke llmy'")
    cek("popup: status tersambung", ada, cdp.eval(popup, "document.getElementById('status').textContent"))
    hasil = cdp.eval(popup, f"chrome.runtime.sendMessage({{perintah: 'serahkan', tab: {int(id_luar or 0)}}})")
    r = llmy("tabs")
    r2 = llmy("read", tab=id_luar)
    cek("serahkan: tab masuk grup dan bisa dibaca", (hasil or {}).get("ok") and r.get("ok")
        and id_luar in [t["tab"] for t in r["result"]["tabs"]] and r2.get("ok")
        and "TEKS-LUAR-GRUP" in r2["result"]["text"], (hasil, r, r2))

    cdp.eval(popup, "document.getElementById('sakelar').click()")
    time.sleep(0.5)
    log = baca_log(log_host)
    halo = [x["hello"] for x in log if "hello" in x]
    cek("sakelar mati: hello dikirim lagi", len(halo) >= 2 and halo[-1].get("enabled") is False, halo)
    r = llmy("read")
    r2 = llmy("tabs")
    cek("sakelar mati: ditolak dengan galat jelas", not r.get("ok") and "switched off" in r.get("error", "")
        and "Izinkan llmy" in r.get("error", "") and not r2.get("ok"), r)
    cdp.eval(popup, "document.getElementById('sakelar').click()")
    time.sleep(0.5)
    r = llmy("read")
    cek("sakelar hidup lagi", r.get("ok"), r)

    # --- protokol ---
    r = llmy("eval", code="1")
    cek("tool tak dikenal ditolak", not r.get("ok") and "unknown" in r.get("error", ""), r)
    llmy.kirim_mentah(b"bukan json\n")
    r = llmy.balasan()
    cek("baris bukan JSON dibalas galat", r.get("id") is None and not r.get("ok"), r)
    llmy.kirim_mentah(b'{"id": "x"}\n')
    r = llmy.balasan()
    cek("permintaan tanpa tool dibalas galat", r.get("id") == "x" and not r.get("ok"), r)

    a, b = Llmy(sok_path), Llmy(sok_path)
    a.kirim_mentah(b'{"id": 7, "tool": "wait", "args": {"ms": 700}}\n')
    b.kirim_mentah(b'{"id": 7, "tool": "tabs", "args": {}}\n')
    rb = b.balasan()
    ra = a.balasan()
    cek("id sama dari dua klien dipetakan host", rb.get("id") == 7 and "tabs" in rb.get("result", {})
        and ra.get("id") == 7 and ra.get("result", {}).get("found") is False, (ra, rb))
    a.tutup()
    b.tutup()


def main():
    if not os.path.exists(CHROME):
        print("Chrome tidak ditemukan:", CHROME)
        return 1
    shutil.rmtree(KERJA, ignore_errors=True)
    os.makedirs(KERJA)
    os.environ["TMPDIR"] = os.path.join(AKAR, "scratch")
    profil = os.path.join(KERJA, "profil")
    sok_path = os.path.join(KERJA, "sock", "chrome.sock")
    log_host = os.path.join(KERJA, "host.log")
    os.environ["LLMY_CHROME_SOCK"] = sok_path  # diwarisi Chrome, lalu host
    os.environ["LLMY_CHROME_LOG"] = log_host
    ext_id = id_ekstensi()
    pasang_host(profil, ext_id)
    web = server_web()
    log = open(os.path.join(KERJA, "chrome.log"), "wb")
    chrome, cdp = jalankan_chrome(profil, log)
    llmy = None
    try:
        if not cek("host membuat soket", tunggu_berkas(sok_path, 30), "lihat " + os.path.join(KERJA, "chrome.log")):
            return 1
        cek("soket hanya untuk pemilik (0600, folder 0700)",
            os.stat(sok_path).st_mode & 0o777 == 0o600 and os.stat(os.path.dirname(sok_path)).st_mode & 0o777 == 0o700)
        time.sleep(0.3)
        llmy = Llmy(sok_path)
        try:
            uji(llmy, cdp, web, ext_id, log_host, sok_path)
        except Exception as e:  # uji berhenti di tengah: catat sebagai gagal
            import traceback
            traceback.print_exc()
            cek("uji selesai tanpa pengecualian", False, e)

        # Browser ditutup: permintaan yang menunggu dibalas host, soket dihapus.
        llmy.kirim_mentah(b'{"id": 99, "tool": "wait", "args": {"ms": 10000}}\n')
        time.sleep(0.5)
        t0 = time.time()
        try:
            cdp("Browser.close", batas=5)
        except Exception:
            pass
        try:
            r = llmy.balasan(8)
        except Exception as e:
            r = {"error": repr(e)}
        cek("browser ditutup: permintaan dibalas host", r.get("id") == 99 and not r.get("ok")
            and "disconnected" in r.get("error", "") and time.time() - t0 < 8, r)
        akhir = time.time() + 5
        while os.path.exists(sok_path) and time.time() < akhir:
            time.sleep(0.1)
        cek("browser ditutup: soket dihapus", not os.path.exists(sok_path))
    finally:
        if llmy:
            llmy.tutup()
        try:
            chrome.wait(5)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(chrome.pid, signal.SIGKILL)  # grup proses milik Chrome yang dijalankan uji ini
        except ProcessLookupError:
            pass
        web.shutdown()
        log.close()

    gagal = HASIL.count(False)
    print(f"\n{len(HASIL) - gagal} lulus, {gagal} gagal")
    return 1 if gagal else 0


if __name__ == "__main__":
    sys.exit(main())
