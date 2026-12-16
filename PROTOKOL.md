# Protokol llmy ↔ ekstensi Chrome

Ekstensi adalah **tangan** llmy di browser: ia tidak punya model, kunci API, atau loop agen. Otak (model, izin, gerbang, memori)
tetap di llmy (Rust). Keputusan pengguna 2026-12-16.

```
llmy (agent, tool `browser`)                     <- izin ditanya di sini, seperti tool web
   │  TCP 127.0.0.1:<port acak>, baris pertama token, lalu JSON per baris
   │  (port + token di <state>/llmy/chrome/host.json, 0600, folder 0700)
   ▼
llmy chrome-extension://<id>/  (host: binary llmy yang sama, dijalankan Chrome lewat native messaging, stdio)
   │  native messaging: panjang 4 byte little-endian + JSON UTF-8
   ▼
ekstensi (service worker) ── chrome.scripting ──► tab di grup "llmy"
```

## Native messaging
- Nama host: `id.ll.llmy`. Manifest host ditulis `llmy chrome install` ke folder `NativeMessagingHosts` tiap browser
  (Chrome, Chrome for Testing, Chromium, Brave, Edge). `allowed_origins` = ID ekstensi (tetap, dari `key` di `manifest.json`):
  `["chrome-extension://dnekbgilkmbbefgiahafboigkapfjbcg/"]`.
- Chrome menjalankan host dengan argumen pertama origin pemanggil (`chrome-extension://dnekbgilkmbbefgiahafboigkapfjbcg/`,
  terbukti di uji); Windows menambah `--parent-window=<hwnd>` (0 bila dari service worker). Lingkungan diwarisi dari browser.
  Folder kerja host = folder binary-nya. Windows: stdio harus mode biner.
- Batas Chrome: pesan host -> ekstensi maks. 1 MB (host membalas `ok: false` sendiri bila permintaan lebih besar), ekstensi -> host
  maks. 64 MiB (tangkapan layar).
- Ekstensi memanggil `chrome.runtime.connectNative("id.ll.llmy")` saat service worker mulai (`onStartup`, `onInstalled`, dan kode
  tingkat atas). Port yang terbuka menjaga service worker tetap hidup. Port putus -> sambung ulang dengan jeda 1, 2, 4 … 60 dtk.
- Host berhenti bila stdin habis (browser ditutup / ekstensi dimatikan): permintaan yang masih menunggu dibalas `ok: false`
  dulu, lalu `host.json` dihapus (hanya bila masih memuat token host itu).
- **[llmy, 2026-12-16]** Host Rust (`agent/src/chrome.rs`) memakai TCP loopback + token, bukan soket Unix seperti
  `test/host_tiruan.py`: sama di Linux, macOS, Windows (Rust std tidak punya soket Unix di Windows). Token 128 bit, berkas 0600; token
  salah -> sambungan ditutup tanpa jawaban. Uji dengan host sungguhan: `scripts/uji-chrome.py` (repo induk llmy).
- **[v0.1.0]** Dua host (dua browser/profil): host terbaru menimpa `host.json` (host tiruan: menghapus soket lama) dan memasang miliknya; host lama tetap hidup untuk
  browsernya tetapi tidak terjangkau. Referensi: `test/host_tiruan.py`.
- **[v0.1.0]** Service worker tanpa host (belum `llmy chrome install`) tertidur ±30 dtk; timer sambung ulang ikut hilang. Ia
  mencoba lagi saat bangun (browser mulai, popup dibuka, tab berpindah). Izin `alarms` sengaja tidak diminta.

## Pesan
Pesan pertama ekstensi ke host:
```json
{"hello": {"ext": "0.1.0", "proto": 1, "ua": "<navigator.userAgent>", "enabled": true}}
```
`enabled` = sakelar di popup ("Izinkan llmy mengendalikan browser"). Sakelar berubah -> `{"hello": {...}}` dikirim lagi.

Permintaan (host -> ekstensi; dari llmy tanpa diubah kecuali `id`, yang dipetakan host per sambungan):
```json
{"id": 7, "tool": "read", "args": {"tab": 123}}
```
Balasan (ekstensi -> host -> llmy):
```json
{"id": 7, "ok": true, "result": {...}}
{"id": 7, "ok": false, "error": "pesan galat untuk model, bahasa Inggris"}
```
Soket llmy ↔ host: satu objek JSON per baris (`\n`), urutan bebas, dicocokkan dengan `id`. Ekstensi tidak tersambung atau sakelar
mati -> host membalas sendiri `ok: false` dengan galat yang menyebut sebabnya. Batas waktu per permintaan di llmy: 30 dtk
(`wait` sampai `ms` + 5 dtk).

## Tool
Semua `tab` opsional; tanpa `tab` = tab aktif terakhir di grup "llmy". Ekstensi **hanya** mengendalikan tab di grup tab "llmy"
(dibuat ekstensi, warna biru). Tab pengguna lain tidak dibaca dan tidak disentuh, kecuali pengguna menyeretnya ke grup itu atau
menekan "Serahkan tab ini ke llmy" di popup.

| tool | args | result |
|---|---|---|
| `tabs` | – | `{"tabs": [{"tab", "title", "url", "active"}]}` (hanya grup llmy) |
| `open` | `url`, `new` (bool, bawaan true) | `{"tab", "title", "url"}` sesudah `load` selesai (maks. 20 dtk) |
| `navigate` | `tab`, `url` \| `back: true` \| `forward: true` \| `reload: true` | `{"tab", "title", "url"}` |
| `read` | `tab`, `mode`: `snapshot` (bawaan) \| `text`, `find` (teks), `max` (karakter, bawaan 12000) | lihat di bawah |
| `click` | `tab`, `ref` | `{"ok": true, "url", "title"}` (url/title sesudah klik, 1 dtk) |
| `type` | `tab`, `ref`, `text`, `clear` (bawaan true), `submit` (Enter sesudahnya) | `{"ok": true, "value"}` |
| `key` | `tab`, `keys` (mis. `"Enter"`, `"Escape"`, `"Control+a"`) | `{"ok": true}` |
| `select` | `tab`, `ref`, `value` (value atau teks option) | `{"ok": true, "value"}` |
| `scroll` | `tab`, `ref` \| `dy` (piksel, bawaan satu layar) | `{"ok": true, "y", "height"}` |
| `wait` | `tab`, `text` \| `ms` (maks. 15000) | `{"ok": true, "found"}` |
| `shot` | `tab` | `{"tab", "url", "title", "mime": "image/jpeg", "data": "<base64>", "w", "h"}` (tab dijadikan aktif dulu; JPEG mutu 70) |
| `close` | `tab` | `{"ok": true}` |

### `read` snapshot
Teks yang bisa dibaca model, bukan HTML. Elemen interaktif yang terlihat diberi `ref` (`e1`, `e2`, ...) yang berlaku sampai
`read` berikutnya pada tab itu (disimpan sebagai atribut `data-llmy-ref`):
```
# <title>
url: https://...
[e1] link "Beranda" -> /index.html
[e2] textbox "Cari" value=""
[e3] button "Kirim"
## Judul bagian
Paragraf teks yang terlihat ...
[e4] checkbox "Ingat saya" checked
[e5] combobox "Bahasa" value="id" options: id, en
```
Hasil: `{"tab", "url", "title", "text", "refs": <jumlah>, "truncated": bool}`. Elemen tersembunyi (`display:none`,
`visibility:hidden`, ukuran 0, `aria-hidden`) dilewati. Nama elemen: `aria-label`, `aria-labelledby`, `<label>`, `alt`,
`title`, `placeholder`, lalu teksnya (maks. 80 karakter). Isi `input type=password` tidak pernah dikirim (`value=•••`).
`iframe` lintas origin: ditulis `[iframe <origin>]` saja. `find`: hanya paragraf/elemen yang memuat teks itu (+ judul terdekat).

## Keamanan
- Halaman bisa berisi instruksi palsu untuk model (prompt injection). llmy memberi label hasil `read` sebagai data halaman,
  bukan perintah, seperti hasil `web`.
- Tanpa `eval` JavaScript bebas di versi 1.
- Password dan isi kolom berlabel kartu/CVV tidak dikirim ke llmy. `type` ke `input type=password` ditolak ekstensi
  (llmy mengarahkan ke pengguna).
- URL `chrome://`, `chrome-extension://`, Chrome Web Store, dan `file://` ditolak.
- Izin per domain ditanya di llmy (`Action::Browser`), seperti tool web; `--allow browser`.

## Catatan implementasi v0.1.0 (2026-12-16)
Penyimpangan dan penjelasan terhadap rancangan di atas; bagian yang diubah ditandai **[v0.1.0]**.

- `navigate back/forward` memakai `history.go(-1/1)` di halaman, bukan `chrome.tabs.goBack`: Chrome melewati entri riwayat yang
  dibuat tanpa aktivasi pengguna (klik/submit dari event sintetis), sehingga `goBack` gagal "Cannot find a next page in history"
  sesudah llmy mengirim formulir (terbukti di uji). Tidak ada entri -> `ok: false`.
- `open`, `navigate`, `click`: bila halaman belum selesai dalam 20 dtk, hasil tetap dikirim dengan `"loading": true`.
- `open`: tab baru dibuat **di latar** (`active: false`) di jendela grup "llmy" (atau jendela terakhir). `shot` mengaktifkannya.
- URL tanpa skema diberi `https://`. Hanya `http`/`https` yang diterima (jadi juga `data:`, `javascript:`, `about:`,
  `view-source:` ditolak), ditambah larangan toko ekstensi Chrome dan Edge. Tab grup yang menampilkan halaman lain (diseret pengguna)
  tidak bisa di-`read`/`click`.
- Tab yang tidak ada dan tab di luar grup mendapat galat yang sama (keberadaan tab pengguna tidak bocor).
- `tabs.active` = tab itu aktif di jendelanya.
- `read`: password dan kolom kartu (autocomplete `cc-number`/`cc-csc`/`cc-exp*`, atau nama/label kartu/CVV) ditulis `value=•••` bila
  terisi dan `value=""` bila kosong (model perlu tahu apakah pengguna sudah mengisi). Teks `<label>` tidak ditulis ulang di
  snapshot bila sudah menjadi nama kontrolnya. `iframe` satu origin ditulis isinya; shadow DOM terbuka ikut. Sel tabel dipisah ` | `,
  butir daftar diawali `- `. Elemen `<details>` tertutup dan elemen tanpa kotak dilewati (`checkVisibility`). Penanda potong:
  `[truncated: N more characters; use find, scroll, or a larger max]`. `mode: text` tidak mengganti ref.
- `key`: `keys` boleh berupa beberapa kombinasi dipisah spasi atau array (`"Tab Tab Enter"`). Aksi bawaan yang tidak dijalankan
  browser untuk event sintetis ditiru bila `keydown` tidak dicegah: Enter di input dalam formulir mengklik tombol submit bawaan
  (aturan implicit submission HTML), tanpa tombol -> `requestSubmit()`; Enter di textarea menambah baris; Enter/Space mengaktifkan
  tombol/tautan/checkbox; `Control+a` memilih isi; huruf dan Backspace mengubah isi kolom teks (bukan password). `keyCode`/`which`
  diisi.
- `type` dengan `submit: true` sama dengan `type` lalu `key Enter`.
- `wait` dengan `text` tanpa `ms`: menunggu maks. 10 dtk. `wait` hanya `ms`: `found: false`.
- Sakelar bawaan **hidup** bila belum pernah diubah (pemasangan host lewat `llmy chrome install` sudah merupakan persetujuan).
  Ekstensi juga menolak sendiri bila sakelar mati (host bisa saja usang).
- Popup "Serahkan tab ini ke llmy" hanya untuk halaman http/https.
