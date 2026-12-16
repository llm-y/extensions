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
1. Buka `chrome://extensions`, nyalakan **Developer mode**.
2. **Load unpacked**, pilih folder ini (`extensions/`). ID-nya harus `dnekbgilkmbbefgiahafboigkapfjbcg`.
3. Di terminal: `llmy chrome install` (llmy v0.56.0 ke atas). Perintah ini menulis manifest host `id.ll.llmy` untuk browser
   yang terpasang (Linux/macOS: berkas di tabel di bawah; Windows: registry). Host-nya binary llmy itu sendiri. Buka ulang Chrome.
   `llmy chrome status` memeriksa sambungan, `llmy chrome remove` membatalkan.
4. Buka popup ekstensi: statusnya harus "Tersambung ke llmy".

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

Ikon dibuat ulang dengan `python3 tools/ikon.py` (hanya `zlib` dan `struct`).

Uji yang sama dengan host llmy sungguhan (TCP loopback + token, `llmy chrome install`, tool `browser` lewat `llmy -p` dengan
model tiruan): `scripts/uji-chrome.py` di repo induk llmy.
