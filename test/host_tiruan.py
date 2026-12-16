#!/usr/bin/env python3
"""Host native messaging tiruan untuk ekstensi llmy; acuan host Rust `llmy chrome host`.

Chrome menjalankan program ini (manifest host `id.ll.llmy`) dengan argumen origin pemanggil
(`chrome-extension://<id>/`; di Windows ditambah `--parent-window=<hwnd>`). Lingkungan diwarisi dari Chrome.

- stdin/stdout ke ekstensi: panjang 4 byte little-endian + JSON UTF-8. Pesan host -> ekstensi maks. 1 MB
  (batas Chrome); ekstensi -> host boleh besar (tangkapan layar).
- Soket Unix ke llmy (`LLMY_CHROME_SOCK`): satu objek JSON per baris. `id` dari llmy diganti id host
  agar beberapa klien boleh memakai id yang sama; balasan dikembalikan dengan id aslinya.
- Ekstensi belum mengirim `hello` atau sakelarnya mati -> host membalas sendiri `ok: false`.
- stdin habis (browser ditutup, ekstensi dimatikan) -> permintaan yang masih menunggu dibalas `ok: false`,
  soket ditutup dan dihapus, program keluar.
- `LLMY_CHROME_LOG` (opsional): catatan JSON per baris (argumen, hello), untuk uji.
"""
import json
import os
import signal
import socket
import struct
import sys
import threading

BATAS_KE_EKSTENSI = 1024 * 1024
AKAR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOKET = os.environ.get("LLMY_CHROME_SOCK") or os.path.join(AKAR, "scratch", "ext", "chrome.sock")
LOG = os.environ.get("LLMY_CHROME_LOG")


def catat(**isi):
    if LOG:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(isi, ensure_ascii=False) + "\n")


def baca_pas(f, n):
    data = b""
    while len(data) < n:
        potong = f.read(n - len(data))
        if not potong:
            return None
        data += potong
    return data


class Klien:
    """Satu sambungan llmy di soket."""

    def __init__(self, sok):
        self.sok = sok
        self.kunci = threading.Lock()

    def kirim(self, obj):
        baris = (json.dumps(obj, ensure_ascii=False) + "\n").encode()
        try:
            with self.kunci:
                self.sok.sendall(baris)
        except OSError:
            pass  # klien sudah pergi


class Host:
    def __init__(self):
        self.kunci = threading.Lock()
        self.halo = None  # isi pesan hello terakhir
        self.menunggu = {}  # id host -> (klien, id asli)
        self.id_berikut = 1
        self.kunci_tulis = threading.Lock()
        self.keluar = sys.stdout.buffer

    # --- ke ekstensi ---
    def ke_ekstensi(self, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        if len(data) > BATAS_KE_EKSTENSI:
            raise ValueError("request is larger than 1 MB, the native messaging limit")
        with self.kunci_tulis:
            self.keluar.write(struct.pack("<I", len(data)) + data)
            self.keluar.flush()

    # --- dari llmy ---
    def permintaan(self, klien, baris):
        try:
            req = json.loads(baris)
        except ValueError:
            klien.kirim({"id": None, "ok": False, "error": "invalid JSON line"})
            return
        if not isinstance(req, dict) or "id" not in req or not isinstance(req.get("tool"), str):
            rid = req.get("id") if isinstance(req, dict) else None
            klien.kirim({"id": rid, "ok": False, "error": "request needs id and tool"})
            return
        rid = req["id"]
        with self.kunci:
            halo = self.halo
            if halo is None:
                galat = "the llmy Chrome extension has not connected yet"
            elif not halo.get("enabled", False):
                galat = ("browser control is switched off in the llmy Chrome extension; ask the user to turn on "
                         "\"Izinkan llmy mengendalikan browser\" in the extension popup")
            else:
                galat = None
                hid = self.id_berikut
                self.id_berikut += 1
                self.menunggu[hid] = (klien, rid)
        if galat:
            klien.kirim({"id": rid, "ok": False, "error": galat})
            return
        try:
            self.ke_ekstensi({**req, "id": hid})
        except (OSError, ValueError) as e:
            with self.kunci:
                self.menunggu.pop(hid, None)
            klien.kirim({"id": rid, "ok": False, "error": str(e)})

    def layani(self, sok):
        klien = Klien(sok)
        try:
            with sok.makefile("rb") as f:
                for baris in f:
                    if baris.strip():
                        self.permintaan(klien, baris)
        except OSError:
            pass
        finally:
            with self.kunci:
                for hid in [h for h, (k, _) in self.menunggu.items() if k is klien]:
                    del self.menunggu[hid]
            sok.close()

    # --- dari ekstensi ---
    def dari_ekstensi(self, pesan):
        if not isinstance(pesan, dict):
            return
        if isinstance(pesan.get("hello"), dict):
            with self.kunci:
                self.halo = pesan["hello"]
            catat(hello=pesan["hello"])
            return
        with self.kunci:
            tujuan = self.menunggu.pop(pesan.get("id"), None)
        if tujuan:
            klien, rid = tujuan
            klien.kirim({**pesan, "id": rid})

    def tutup_semua(self):
        with self.kunci:
            sisa = list(self.menunggu.values())
            self.menunggu.clear()
        for klien, rid in sisa:
            klien.kirim({"id": rid, "ok": False, "error": "the browser closed or the llmy extension disconnected"})


def buka_soket(path):
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    # Soket lama (host lain atau sisa): yang terbaru menang.
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    sok = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    lama = os.umask(0o177)
    try:
        sok.bind(path)
    finally:
        os.umask(lama)
    sok.listen(8)
    return sok, os.stat(path).st_ino


def main():
    catat(argv=sys.argv[1:])
    host = Host()
    server, inode = buka_soket(SOKET)

    def terima():
        while True:
            try:
                sok, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=host.layani, args=(sok,), daemon=True).start()

    threading.Thread(target=terima, daemon=True).start()

    def selesai(*_):
        catat(selesai=True)
        bersihkan(host, server, inode)
        os._exit(0)

    # Chrome mengirim SIGTERM bila host tidak keluar sendiri sesudah port ditutup.
    signal.signal(signal.SIGTERM, selesai)

    masuk = sys.stdin.buffer
    while True:
        kepala = baca_pas(masuk, 4)
        if kepala is None:
            break
        n = struct.unpack("<I", kepala)[0]
        data = baca_pas(masuk, n)
        if data is None:
            break
        try:
            host.dari_ekstensi(json.loads(data))
        except ValueError:
            catat(galat="pesan ekstensi bukan JSON")

    selesai()


def bersihkan(host, server, inode):
    """Balas yang masih menunggu, tutup soket, hapus berkasnya bila masih milik kita."""
    host.tutup_semua()
    server.close()
    try:
        if os.stat(SOKET).st_ino == inode:
            os.unlink(SOKET)
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    main()
