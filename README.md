# llmy untuk Chrome

Ekstensi Chrome (Manifest V3) yang menjadi **tangan** [llmy](https://ll.my.id) di browser. Ekstensi ini tidak punya model,
kunci API, atau loop agen: llmy (CLI) mengirim permintaan tool lewat native messaging, ekstensi membaca dan mengendalikan tab,
lalu mengirim hasilnya kembali. Kontraknya ada di [PROTOKOL.md](PROTOKOL.md).

- ID ekstensi (tetap, dari `key` di `manifest.json`): `dnekbgilkmbbefgiahafboigkapfjbcg`
- Nama host native messaging: `id.ll.llmy`
- Versi: 0.1.0, lisensi GPL-3.0

## Yang bisa dilakukan
llmy hanya mengendalikan tab di grup tab **"llmy"** (biru), yang dibuat ekstensi saat llmy membuka halaman. Tab lain milik
pengguna tidak dibaca dan tidak disentuh. Tool: `tabs`, `open`, `navigate`, `read` (snapshot teks dengan ref `e1`, `e2`, ...),
`click`, `type`, `key`, `select`, `scroll`, `wait`, `shot` (JPEG), `close`.

Popup ekstensi:
- status sambungan ke llmy;
- sakelar **Izinkan llmy mengendalikan browser** (mati = semua permintaan ditolak);
- tombol **Serahkan tab ini ke llmy** (memasukkan tab yang sedang dibuka ke grup "llmy").

## Pasang
Halaman pasang: https://ll.my.id/extensions/

1. Di terminal: `llmy chrome install` (llmy v0.57.0 ke atas). Perintah ini mendaftarkan llmy sebagai host native messaging
   `id.ll.llmy` (Linux/macOS: berkas di tabel di bawah; Windows: registry) dan mengunduh rilis terbaru ekstensi
   (`llmy-chrome.tar.gz`, checksum `SHA256SUMS` dan ID dari `key` diperiksa) ke `<state llmy>/chrome/llmy-chrome`, lalu menampilkan
   folder itu. `--no-download` hanya mendaftarkan host. llmy v0.56.0 hanya mendaftarkan host: unduh `llmy-chrome.zip` sendiri.
2. Buka `chrome://extensions`, nyalakan **Developer mode**, **Load unpacked**, pilih folder tadi. ID-nya harus
   `dnekbgilkmbbefgiahafboigkapfjbcg`. Buka ulang Chrome.
3. Popup ekstensi harus menulis "Tersambung ke llmy"; `llmy chrome status` memeriksa dari terminal.

Versi baru: jalankan lagi `llmy chrome install`, lalu muat ulang ekstensi di `chrome://extensions`. Pasang sekali klik hanya bisa
lewat Chrome Web Store (bahan listing: [STORE.md](STORE.md)); Chrome menolak `.crx` dari luar store (`CRX_REQUIRED_PROOF_MISSING`)
kecuali lewat kebijakan organisasi (lihat halaman pasang).

## Rilis
`.github/workflows/release.yml`: push ke `main` yang mengubah berkas ekstensi (atau jalankan manual) -> uji `test/uji.py` di Chrome for
Testing -> `tools/rilis.py paket` -> tag + GitHub Release berisi `llmy-chrome.zip`, `llmy-chrome.tar.gz`,
`llmy-chrome-webstore.zip` (tanpa `key`), `llmy-chrome.crx` + `updates.xml` (bila secret `CRX_KEY` = kunci privat ekstensi ada),
`SHA256SUMS`. Versi dari pesan commit: `feat:`/`#minor` minor, `#major` major, lainnya patch. Commit yang mengubah workflow jangan
sekaligus mengubah berkas ekstensi. Halaman `index.html`/`privasi.html` tayang lewat GitHub Pages (`.nojekyll`).

Letak manifest host (`id.ll.llmy.json`) per pengguna:

| Browser | Linux | macOS |
|---|---|---|
| Chrome | `~/.config/google-chrome/NativeMessagingHosts/` | `~/Library/Application Support/Google/Chrome/NativeMessagingHosts/` |
| Chrome for Testing | `~/.config/google-chrome-for-testing/NativeMessagingHosts/` | `~/Library/Application Support/Google/Chrome for Testing/NativeMessagingHosts/` |
| Chromium | `~/.config/chromium/NativeMessagingHosts/` | `~/Library/Application Support/Chromium/NativeMessagingHosts/` |
| Brave | `~/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/` | `~/Library/Application Support/BraveSoftware/Brave-Browser/NativeMessagingHosts/` |
| Edge | `~/.config/microsoft-edge/NativeMessagingHosts/` | `~/Library/Application Support/Microsoft Edge/NativeMessagingHosts/` |

Aturannya: `<user-data-dir>/NativeMessagingHosts/`. Dengan `--user-data-dir=<folder>` Chrome membaca `<folder>/NativeMessagingHosts/`
(terbukti di uji, Chrome for Testing 150, Linux). Windows memakai registry, nilai bawaan kunci = path manifest:
`HKCU\Software\Google\Chrome\NativeMessagingHosts\id.ll.llmy` (Chrome), `HKCU\Software\Chromium\...`,
`HKCU\Software\Microsoft\Edge\...`; di Windows `path` di manifest boleh relatif terhadap folder manifest. Di Linux dan macOS
`path` harus absolut.

## Keamanan
- Hanya tab di grup "llmy". Tab yang tidak ada dan tab di luar grup mendapat galat yang sama.
- Isi `input type=password` dan kolom kartu/CVV tidak pernah dikirim ke llmy (`value=•••`); `type` ke password ditolak.
- Tanpa `eval` JavaScript bebas. Kode halaman (`page.js`) berjalan di dunia terisolasi ekstensi: skrip halaman tidak bisa
  memanggilnya.
- Hanya halaman `http`/`https`. `chrome://`, `chrome-extension://`, `file://`, `data:`, `javascript:`, dan toko ekstensi ditolak.
- Izin per domain ditanya di llmy, bukan di ekstensi. Halaman bisa berisi instruksi palsu untuk model; llmy menandai hasil `read`
  sebagai data.
- Kunci privat untuk `key` tidak ada di repo ini. Kunci itu hanya dibutuhkan untuk mengemas `.crx`/Chrome Web Store; ID ekstensi
  unpacked cukup dari `key` publik di `manifest.json`.

## Uji
Butuh Chrome for Testing (bawaan: `~/.cache/puppeteer/chrome/linux-150.0.7871.24/chrome-linux64/chrome`, atau `LLMY_CHROME`)
dan Python 3 tanpa paket tambahan.

```sh
export TMPDIR=<akar llmy>/scratch
timeout 180 python3 -u test/uji.py
```

`test/uji.py` menjalankan server web untuk `test/halaman/`, Chrome `--headless=new --no-sandbox` dengan `--load-extension` dan
`--user-data-dir` di `scratch/ext/uji/`, memasang manifest host ke `<user-data-dir>/NativeMessagingHosts/` (bukan ke `~/.config`),
lalu menjalankan semua tool lewat soket Unix host tiruan `test/host_tiruan.py`. CDP (`--remote-debugging-pipe`) hanya meniru tindakan
pengguna: membuka tab di luar grup, membuka popup, menekan sakelar, menyerahkan tab, menutup browser. Hasil: satu baris
`LULUS`/`GAGAL` per pemeriksaan, exit 1 bila ada yang gagal.

`--no-sandbox` dibutuhkan di Ubuntu 23.10+ yang membatasi user namespace lewat AppArmor ("No usable sandbox").

Ikon dibuat ulang dengan `python3 tools/ikon.py` (Pillow) dari topeng lambang LLM-Y `tools/lambang.png`; ikon 128 mengikuti panduan
Chrome Web Store (lingkaran 112 px di kanvas 128, sisanya transparan).

Uji yang sama dengan host llmy sungguhan (TCP loopback + token, `llmy chrome install`, tool `browser` lewat `llmy -p` dengan
model tiruan): `scripts/uji-chrome.py` di repo induk llmy.
