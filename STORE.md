# Chrome Web Store: bahan listing

Unggah `llmy-chrome-webstore.zip` dari GitHub Release (tanpa `key`; ID di store ditentukan store, jadi `llmy chrome install` perlu
tahu ID itu: setelah terbit, tambahkan ID store ke `allowed_origins` di `agent/src/chrome.rs`). Pendaftaran akun developer (biaya
sekali) dan pengunggahan pertama dilakukan pemilik akun.

## Gambar (folder `store/`)
| Kolom di dashboard | Berkas | Ukuran |
|---|---|---|
| Store icon | `icons/128.png` (juga di dalam zip) | 128×128, lingkaran 112 px, sisanya transparan |
| Screenshots | `store/screenshot-1.png` (llmy di terminal mengisi formulir di Chrome), `store/screenshot-2.png` (popup ekstensi) | 1280×800 |
| Small promo tile | `store/promo-kecil-440x280.png` | 440×280 |
| Marquee promo tile (opsional) | `store/promo-marquee-1400x560.png` | 1400×560 |

Screenshot diambil dari llmy rilis dan ekstensi rilis sungguhan (Chrome for Testing di Xvfb, model tiruan, halaman fiktif
`acara.example.com`); bilah "Chrome for Testing" yang tidak ada di Chrome biasa dibuang. Buat ulang dengan
`scripts/gambar-store/` di repo dev (lihat docstring `rekam.py`).

## Listing (Bahasa Indonesia, bahasa bawaan item)
- **Ringkasan (≤ 132):** Biarkan agen terminal llmy membuka, membaca, mengisi, dan mengklik halaman di Chrome Anda, hanya di grup tab "llmy".
- **Kategori:** Developer Tools
- **Deskripsi:**
  llmy adalah agen AI sumber terbuka untuk terminal (https://ll.my.id). Ekstensi ini menjadi tangannya di browser: saat Anda
  meminta llmy mencari sesuatu atau mengisi formulir, llmy membuka halaman di grup tab bernama "llmy", membacanya sebagai teks
  dengan elemen bernomor, lalu mengetik, mengklik, menggulir, menunggu, dan mengambil screenshot. Model, izin, dan pemeriksaan
  tetap berada di llmy di komputer Anda; setiap langkah disetujui di llmy, kecuali Anda mengizinkannya untuk satu sesi.
  - Hanya bekerja di tab grup "llmy"; tab Anda yang lain tidak pernah dibaca.
  - Satu sakelar di popup mematikannya.
  - Kolom kata sandi dan kartu pembayaran tidak pernah dikirim; llmy tidak bisa mengetik ke kolom kata sandi.
  - Hanya halaman http(s); chrome://, file://, dan toko ekstensi ditolak.
  - Butuh llmy v0.56.0 atau lebih baru: jalankan `llmy chrome install` sekali.

## Tujuan tunggal (ID)
Memungkinkan agen llmy di komputer pengguna membaca dan mengendalikan halaman web di grup tab khusus, atas permintaan pengguna.

## Justifikasi izin (ID)
- `nativeMessaging`: satu-satunya jalur ke program llmy di komputer pengguna, yang mengirim permintaan tool.
- `tabs`: membuka, berpindah halaman, mendaftar, dan menutup tab tempat llmy bekerja; membaca URL dan judulnya.
- `tabGroups`: menyatukan tab llmy dalam satu grup "llmy" dan menolak tab di luar grup itu.
- `scripting`: menyisipkan skrip halaman yang membuat cuplikan teks dan menjalankan klik/ketik/gulir di tab llmy.
- `storage`: mengingat posisi sakelar nyala/mati.
- Izin host `<all_urls>`: pengguna bisa meminta llmy bekerja di situs mana pun; skrip hanya disisipkan ke tab grup "llmy",
  atas permintaan llmy.
- Kode jarak jauh: tidak ada. Semua kode ada di dalam paket; tanpa eval.

## Listing (English)
- **Name:** llmy
- **Summary (≤ 132):** Lets the llmy terminal agent open, read, fill in, and click pages in your own Chrome, only in its "llmy" tab group.
- **Category:** Developer Tools
- **Description:**
  llmy is an open-source AI agent for the terminal (https://ll.my.id). This extension is its hands in the browser: when you ask llmy
  to look something up or fill in a form, it opens the page in a tab group named "llmy", reads it as text with numbered elements,
  types, clicks, scrolls, waits, and takes screenshots. The model, permissions, and checks stay in llmy on your computer; every step
  is approved in llmy unless you allow it for the session.
  - Works only in tabs of the "llmy" group; your other tabs are never read.
  - One switch in the popup turns it off.
  - Password and payment card fields are never sent; llmy cannot type into password fields.
  - Only http(s) pages; chrome://, file:// and extension stores are refused.
  - Requires llmy v0.56.0 or newer: run `llmy chrome install` once.
- **Privacy policy URL:** https://ll.my.id/extensions/privasi.html
- **Homepage:** https://ll.my.id/extensions/  **Support:** https://github.com/llm-y/extensions/issues

## Single purpose
Let the user's local llmy agent read and control web pages in a dedicated tab group, on the user's request.

## Permission justifications
- `nativeMessaging`: the only channel to the llmy program on the user's computer, which sends the tool requests.
- `tabs`: open, navigate, list, and close the tabs llmy works in; read their URL and title.
- `tabGroups`: keep llmy's tabs in one "llmy" group and refuse tabs outside it.
- `scripting`: inject the page script that builds the text snapshot and performs click/type/scroll in llmy's tabs.
- `storage`: remember the on/off switch.
- Host permission `<all_urls>`: the user can ask llmy to work on any website; scripts are only injected into tabs of the "llmy"
  group, at llmy's request.
- Remote code: none. All code is in the package; no eval.

## Data usage (form)
Website content: yes, sent only to the local llmy program on the user's device. Not sold, not used for unrelated purposes, not
used for creditworthiness. No personally identifiable information, health, financial, authentication, personal communications,
location, or web history collected by the developer.
