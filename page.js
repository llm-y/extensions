// page.js: disuntikkan ke tab lewat chrome.scripting (frame utama saja).
// Berjalan di dunia terisolasi ekstensi: skrip halaman tidak melihat fungsi ini.
// Galat ditulis dalam bahasa Inggris karena dibaca model.
(() => {
  if (globalThis.__llmy) return;

  const LEWATI = new Set(['script', 'style', 'noscript', 'template', 'head', 'meta', 'link', 'title']);
  const PERAN = new Set(['button', 'link', 'checkbox', 'radio', 'switch', 'tab', 'menuitem', 'menuitemcheckbox',
    'menuitemradio', 'option', 'textbox', 'searchbox', 'combobox', 'slider', 'spinbutton', 'treeitem']);
  const BIDANG = new Set(['textbox', 'searchbox', 'combobox', 'slider', 'spinbutton', 'file']);
  const MAX_NAMA = 80;
  const MAX_NILAI = 200;

  let peta = new Map(); // ref -> elemen, berlaku sampai read berikutnya

  const rapikan = (s) => String(s ?? '').replace(/\s+/g, ' ').trim();
  const potong = (s, n) => (s.length > n ? s.slice(0, n - 1) + '…' : s);
  const gaya = (el) => (el.ownerDocument.defaultView || window).getComputedStyle(el);

  // Peran elemen interaktif, atau null bila bukan.
  function peran(el) {
    const r = (el.getAttribute('role') || '').trim().split(/\s+/)[0];
    if (PERAN.has(r)) return r;
    const t = el.localName;
    if (t === 'a' && el.hasAttribute('href')) return 'link';
    if (t === 'button' || t === 'summary') return 'button';
    if (t === 'select') return 'combobox';
    if (t === 'textarea') return 'textbox';
    if (t === 'input') {
      const ty = el.type;
      if (ty === 'hidden') return null;
      if (['button', 'submit', 'reset', 'image'].includes(ty)) return 'button';
      if (ty === 'checkbox' || ty === 'radio') return ty;
      if (ty === 'range') return 'slider';
      if (ty === 'file') return 'file';
      return 'textbox';
    }
    if (el.isContentEditable && !el.parentElement?.isContentEditable) return 'textbox';
    if (el.hasAttribute('onclick')) return 'button';
    return null;
  }

  // Teks <label> tanpa isi kontrol di dalamnya (mis. option dari <select>).
  function teksLabel(label) {
    const c = label.cloneNode(true);
    c.querySelectorAll('input, select, textarea, button').forEach((x) => x.remove());
    return c.textContent;
  }

  // Nama: aria-label, aria-labelledby, <label>, alt, title, placeholder, lalu teks.
  function nama(el, r) {
    let n = el.getAttribute('aria-label');
    const ids = el.getAttribute('aria-labelledby');
    if (!rapikan(n) && ids) {
      n = ids.split(/\s+/).map((id) => el.ownerDocument.getElementById(id)?.textContent || '').join(' ');
    }
    if (!rapikan(n) && el.labels?.length) n = [...el.labels].map(teksLabel).join(' ');
    if (!rapikan(n)) n = el.getAttribute('alt') || el.getAttribute('title') || el.getAttribute('placeholder');
    if (!rapikan(n) && el.localName === 'input' && ['submit', 'button', 'reset'].includes(el.type)) {
      n = el.value || { submit: 'Submit', reset: 'Reset' }[el.type];
    }
    if (!rapikan(n) && !BIDANG.has(r)) {
      n = el.innerText || el.querySelector('img[alt]')?.getAttribute('alt');
    }
    return potong(rapikan(n), MAX_NAMA);
  }

  // Kolom yang isinya tidak boleh keluar: password, kartu, CVV.
  function rahasia(el) {
    if (el.localName === 'input' && el.type === 'password') return true;
    const ac = (el.getAttribute('autocomplete') || '').toLowerCase();
    if (/\bcc-(number|csc|exp)/.test(ac)) return true;
    const label = el.labels ? [...el.labels].map(teksLabel).join(' ') : '';
    const s = [el.name, el.id, el.getAttribute('aria-label'), el.getAttribute('placeholder'), label].join(' ');
    return /(cvv|cvc|\bcsc\b|card.?number|cardnum|cc-?num|nomor.?kartu|kartu.?kredit|credit.?card)/i.test(s);
  }

  function alamat(href) {
    try {
      const u = new URL(href, location.href);
      if (u.protocol === 'javascript:') return '';
      return u.origin === location.origin ? u.pathname + u.search + u.hash : u.href;
    } catch {
      return '';
    }
  }

  // Satu baris untuk elemen interaktif (tanpa ref).
  function uraian(el, r) {
    let s = `${r} ${JSON.stringify(nama(el, r))}`;
    const t = el.localName;
    if (r === 'link' && t === 'a') {
      const a = alamat(el.getAttribute('href'));
      if (a) s += ` -> ${a}`;
    }
    if (t === 'input' && !['text', 'checkbox', 'radio', 'submit', 'button', 'reset'].includes(el.type)) {
      s += ` type=${el.type}`;
    }
    if (t === 'select') {
      const op = [...el.options];
      s += ` value=${JSON.stringify(el.value)} options: ` +
        op.slice(0, 30).map((o) => rapikan(o.text) || o.value).join(', ') + (op.length > 30 ? ', …' : '');
    } else if (r === 'checkbox' || r === 'radio' || r === 'switch') {
      const on = 'checked' in el ? el.checked : el.getAttribute('aria-checked') === 'true';
      if (on) s += ' checked';
    } else if (BIDANG.has(r) && r !== 'file') {
      let v = 'value' in el && t !== 'div' ? el.value : el.innerText;
      if (rahasia(el)) s += v ? ' value=•••' : ' value=""';
      else s += ` value=${JSON.stringify(potong(String(v ?? ''), MAX_NILAI))}`;
    }
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') s += ' disabled';
    return s;
  }

  // Anak yang dirender: isi shadow root terbuka dan node yang di-slot.
  function anak(el) {
    if (el.shadowRoot) return [...el.shadowRoot.childNodes];
    if (el.localName === 'slot') {
      const a = el.assignedNodes();
      if (a.length) return a;
    }
    return [...el.childNodes];
  }

  // Menyusun baris teks halaman. denganRef: snapshot (ref baru), tanpa: mode teks.
  function susun(denganRef) {
    const baris = [];
    let buf = '';
    let judul = false;
    let senyap = 0; // >0: di dalam <label> yang kontrolnya sudah bernama
    let n = 0;
    const flush = () => {
      const t = rapikan(buf).replace(/^\|\s*|\s*\|$/g, '');
      buf = '';
      if (t && t !== '-') baris.push({ t: (judul ? '## ' : '') + t, h: judul });
    };

    const jalan = (node, tampak) => {
      for (const c of anak(node)) {
        if (c.nodeType === Node.TEXT_NODE) {
          if (tampak && !senyap) buf += c.data;
          continue;
        }
        if (c.nodeType !== Node.ELEMENT_NODE) continue;
        const el = c;
        const t = el.localName;
        if (LEWATI.has(t) || el.getAttribute('aria-hidden') === 'true') continue;
        const st = gaya(el);
        if (st.display === 'none') continue;
        const isi = st.display === 'contents';
        if (!isi && !el.checkVisibility()) continue;
        const lihat = st.visibility === 'visible';

        if (t === 'iframe' || t === 'frame') {
          flush();
          let doc = null;
          try { doc = el.contentDocument; } catch { /* lintas origin */ }
          if (doc?.body) {
            jalan(doc.body, lihat);
            flush();
          } else if (lihat) {
            let asal = 'unknown';
            try { asal = new URL(el.src || 'about:blank', location.href).origin; } catch { /* biarkan */ }
            baris.push({ t: `[iframe ${asal}]` });
          }
          continue;
        }
        if (t === 'svg' || t === 'img' || t === 'video' || t === 'canvas') continue;

        const r = peran(el);
        if (r) {
          if (!lihat) continue;
          const kotak = el.getBoundingClientRect();
          if (kotak.width === 0 && kotak.height === 0) continue;
          if (denganRef) {
            flush();
            const ref = 'e' + ++n;
            el.setAttribute('data-llmy-ref', ref);
            peta.set(ref, el);
            baris.push({ t: (judul ? '## ' : '') + `[${ref}] ` + uraian(el, r), h: judul });
          } else if (!BIDANG.has(r)) {
            buf += ' ' + nama(el, r) + ' ';
          }
          continue;
        }

        if (/^h[1-6]$/.test(t)) {
          flush();
          judul = true;
          jalan(el, lihat);
          flush();
          judul = false;
          continue;
        }
        // Teks <label> sudah menjadi nama kontrolnya; di snapshot tidak ditulis dua kali.
        if (t === 'label' && denganRef && el.control) {
          senyap++;
          jalan(el, lihat);
          senyap--;
          continue;
        }
        if (t === 'br') {
          flush();
          continue;
        }
        const blok = !isi && !st.display.startsWith('inline');
        if (blok) flush();
        if (t === 'li') buf += '- ';
        jalan(el, lihat);
        if (st.display === 'table-cell') buf += ' | ';
        else if (blok) flush();
      }
    };

    jalan(document.body || document.documentElement, true);
    flush();
    return { baris, refs: n };
  }

  function hapusRef() {
    for (const el of peta.values()) el.removeAttribute?.('data-llmy-ref');
    document.querySelectorAll('[data-llmy-ref]').forEach((el) => el.removeAttribute('data-llmy-ref'));
    peta = new Map();
  }

  // read: snapshot (bawaan) atau teks.
  function baca({ mode = 'snapshot', find, max = 12000 } = {}) {
    const snap = mode !== 'text';
    if (snap) hapusRef();
    let { baris, refs } = susun(snap);
    if (find) {
      const q = String(find).toLowerCase();
      const pilih = [];
      let judulTerakhir = null;
      for (const b of baris) {
        if (b.h) judulTerakhir = b;
        if (b.t.toLowerCase().includes(q)) {
          if (judulTerakhir && judulTerakhir !== b && !pilih.includes(judulTerakhir)) pilih.push(judulTerakhir);
          if (!pilih.includes(b)) pilih.push(b);
        }
      }
      baris = pilih.length ? pilih : [{ t: `(no text matching ${JSON.stringify(String(find))})` }];
    }
    const kepala = `# ${rapikan(document.title)}\nurl: ${location.href}\n`;
    let text = kepala + baris.map((b) => b.t).join('\n');
    const batas = Math.max(200, Number(max) || 12000);
    let truncated = false;
    if (text.length > batas) {
      const sisa = text.length - batas;
      let cut = text.lastIndexOf('\n', batas);
      if (cut < kepala.length) cut = batas;
      text = text.slice(0, cut) + `\n[truncated: ${sisa} more characters; use find, scroll, or a larger max]`;
      truncated = true;
    }
    return { url: location.href, title: document.title, text, refs, truncated };
  }

  function cari(ref) {
    let el = peta.get(String(ref));
    if (!el?.isConnected) el = document.querySelector(`[data-llmy-ref="${CSS.escape(String(ref))}"]`);
    if (!el) throw new Error(`ref ${ref} not found on this page; read the page again to get fresh refs`);
    return el;
  }

  const ke = (el) => el.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });

  function klik({ ref }) {
    const el = cari(ref);
    if (el.disabled) throw new Error(`${ref} is disabled`);
    ke(el);
    const k = el.getBoundingClientRect();
    const x = k.left + k.width / 2;
    const y = k.top + k.height / 2;
    const kena = el.ownerDocument.elementFromPoint(x, y);
    const sasaran = kena && el.contains(kena) ? kena : el;
    const o = { bubbles: true, cancelable: true, composed: true, clientX: x, clientY: y, button: 0 };
    const p = { ...o, pointerId: 1, pointerType: 'mouse', isPrimary: true };
    sasaran.dispatchEvent(new PointerEvent('pointerdown', { ...p, buttons: 1 }));
    sasaran.dispatchEvent(new MouseEvent('mousedown', { ...o, buttons: 1 }));
    el.focus?.({ preventScroll: true });
    sasaran.dispatchEvent(new PointerEvent('pointerup', p));
    sasaran.dispatchEvent(new MouseEvent('mouseup', o));
    sasaran.dispatchEvent(new MouseEvent('click', o));
    return { ok: true };
  }

  // Mengisi nilai lewat setter bawaan agar input gaya React ikut berubah.
  function isiNilai(el, v, data) {
    const proto = el.localName === 'textarea' ? HTMLTextAreaElement.prototype
      : el.localName === 'select' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, v);
    el.dispatchEvent(new InputEvent('input', { bubbles: true, composed: true, inputType: 'insertText', data }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }

  const kolomTeks = (el) => el.localName === 'textarea' ||
    (el.localName === 'input' && !['checkbox', 'radio', 'submit', 'button', 'reset', 'image', 'file', 'range',
      'color', 'hidden'].includes(el.type));

  function ketik({ ref, text = '', clear = true, submit = false }) {
    const el = cari(ref);
    if (el.localName === 'input' && el.type === 'password') {
      throw new Error('refusing to type into a password field; ask the user to type the password themselves');
    }
    if (el.disabled || el.readOnly) throw new Error(`${ref} is disabled or read-only`);
    const s = String(text);
    ke(el);
    el.focus();
    if (kolomTeks(el)) {
      isiNilai(el, clear ? s : el.value + s, s);
    } else if (el.isContentEditable) {
      if (clear) {
        const r = document.createRange();
        r.selectNodeContents(el);
        getSelection().removeAllRanges();
        getSelection().addRange(r);
      }
      document.execCommand('insertText', false, s);
    } else {
      throw new Error(`${ref} is not a text field`);
    }
    if (submit) tekan({ keys: 'Enter' });
    return { ok: true, value: 'value' in el && el.localName !== 'div' ? el.value : el.innerText };
  }

  const KODE = { Enter: 13, Escape: 27, Tab: 9, Backspace: 8, Delete: 46, ' ': 32, ArrowLeft: 37, ArrowUp: 38,
    ArrowRight: 39, ArrowDown: 40, Home: 36, End: 35, PageUp: 33, PageDown: 34 };
  const NAMA_TOMBOL = { esc: 'Escape', space: ' ', spasi: ' ', return: 'Enter', up: 'ArrowUp', down: 'ArrowDown',
    left: 'ArrowLeft', right: 'ArrowRight', del: 'Delete' };

  function fokus() {
    let el = document.activeElement;
    while (el) {
      if (el.shadowRoot?.activeElement) el = el.shadowRoot.activeElement;
      else if ((el.localName === 'iframe') && el.contentDocument?.activeElement) el = el.contentDocument.activeElement;
      else break;
    }
    return el || document.body;
  }

  function satuTombol(kombo) {
    const bagian = kombo.split('+');
    let key = bagian.pop() || '+';
    const mod = new Set(bagian.map((m) => m.toLowerCase()));
    key = NAMA_TOMBOL[key.toLowerCase()] || key;
    const ctrl = mod.has('control') || mod.has('ctrl');
    const meta = mod.has('meta') || mod.has('cmd') || mod.has('command');
    const alt = mod.has('alt') || mod.has('option');
    const shift = mod.has('shift');
    const huruf = key.length === 1;
    const code = huruf ? (/[a-z]/i.test(key) ? 'Key' + key.toUpperCase() : /\d/.test(key) ? 'Digit' + key
      : key === ' ' ? 'Space' : '') : key;
    const keyCode = KODE[key] ?? (huruf ? key.toUpperCase().charCodeAt(0) : 0);
    const el = fokus();
    const o = { key, code, keyCode, which: keyCode, bubbles: true, cancelable: true, composed: true,
      ctrlKey: ctrl, metaKey: meta, altKey: alt, shiftKey: shift };
    let bebas = el.dispatchEvent(new KeyboardEvent('keydown', o));
    if (bebas && (huruf || key === 'Enter') && !ctrl && !meta) {
      const c = key === 'Enter' ? 13 : key.charCodeAt(0);
      bebas = el.dispatchEvent(new KeyboardEvent('keypress', { ...o, charCode: c, keyCode: c, which: c }));
    }
    if (bebas) bawaan(el, key, { ctrl, meta, alt });
    el.dispatchEvent(new KeyboardEvent('keyup', o));
  }

  // Aksi bawaan browser yang tidak terjadi dari event sintetis.
  function bawaan(el, key, { ctrl, meta, alt }) {
    const teks = kolomTeks(el);
    if (key === 'Enter') {
      if (el.localName === 'textarea') return isiNilai(el, el.value + '\n', '\n');
      if (teks && el.form) {
        const tombol = [...el.form.elements].find((b) =>
          (b.localName === 'button' && b.type === 'submit') || (b.localName === 'input' && ['submit', 'image'].includes(b.type)));
        if (tombol && !tombol.disabled) tombol.click();
        else el.form.requestSubmit();
        return;
      }
      if (['a', 'button', 'summary'].includes(el.localName) || el.getAttribute('role') === 'button') el.click();
      return;
    }
    if (key === ' ' && !teks && (['button', 'summary'].includes(el.localName) ||
      ['checkbox', 'radio'].includes(el.type) || ['button', 'checkbox', 'switch'].includes(el.getAttribute('role')))) {
      el.click();
      return;
    }
    if (!teks || el.type === 'password') return;
    if ((ctrl || meta) && key.toLowerCase() === 'a') el.select();
    else if (key === 'Backspace') isiNilai(el, el.value.slice(0, -1), null);
    else if (key.length === 1 && !ctrl && !meta && !alt) isiNilai(el, el.value + key, key);
  }

  function tekan({ keys }) {
    const daftar = Array.isArray(keys) ? keys : String(keys ?? '').trim().split(/\s+/);
    if (!daftar.length || !daftar[0]) throw new Error('keys is empty');
    daftar.forEach((k) => satuTombol(String(k)));
    return { ok: true };
  }

  function pilih({ ref, value }) {
    const el = cari(ref);
    if (el.localName !== 'select') throw new Error(`${ref} is not a select element`);
    const v = rapikan(value);
    const op = [...el.options];
    const o = op.find((x) => x.value === String(value)) || op.find((x) => rapikan(x.text) === v) ||
      op.find((x) => rapikan(x.text).toLowerCase() === v.toLowerCase());
    if (!o) throw new Error(`no option ${JSON.stringify(String(value))} in ${ref}; options: ` +
      op.map((x) => rapikan(x.text)).join(', '));
    if (o.disabled || el.disabled) throw new Error(`option ${JSON.stringify(String(value))} is disabled`);
    el.focus();
    isiNilai(el, o.value, null);
    return { ok: true, value: el.value };
  }

  // Elemen tergulir terbesar, untuk halaman yang menggulir di dalam kotak.
  function kotakGulir() {
    let best = null;
    let luas = 0;
    for (const el of document.querySelectorAll('body *')) {
      if (el.scrollHeight <= el.clientHeight + 1) continue;
      const oy = gaya(el).overflowY;
      if (oy !== 'auto' && oy !== 'scroll') continue;
      const a = el.clientWidth * el.clientHeight;
      if (a > luas) { luas = a; best = el; }
    }
    return best;
  }

  function gulir({ ref, dy }) {
    if (ref) {
      ke(cari(ref));
    } else {
      const d = Number(dy ?? innerHeight) || innerHeight;
      const akar = document.scrollingElement || document.documentElement;
      if (akar.scrollHeight > innerHeight + 1) {
        scrollBy({ top: d, behavior: 'instant' });
      } else {
        const k = kotakGulir();
        if (k) {
          k.scrollBy({ top: d, behavior: 'instant' });
          return { ok: true, y: Math.round(k.scrollTop), height: k.scrollHeight };
        }
      }
    }
    return { ok: true, y: Math.round(scrollY), height: document.documentElement.scrollHeight };
  }

  // Mundur/maju lewat history halaman: tabs.goBack melewati entri yang dibuat tanpa
  // aktivasi pengguna (event sintetis tidak memberi aktivasi), sehingga sering gagal.
  function riwayat({ arah }) {
    history.go(arah);
    return { ok: true };
  }

  function ada({ text }) {
    return (document.body?.innerText || '').includes(String(text));
  }

  const FUNGSI = { baca, klik, ketik, tekan, pilih, gulir, riwayat, ada };

  globalThis.__llmy = {
    panggil(nama, args) {
      try {
        return { hasil: FUNGSI[nama](args || {}) };
      } catch (e) {
        return { galat: String(e?.message || e) };
      }
    },
  };
})();
