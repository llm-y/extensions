// background.js: service worker ekstensi llmy.
// Ekstensi ini hanya "tangan": permintaan datang dari llmy lewat native messaging (PROTOKOL.md).
// Galat untuk model ditulis dalam bahasa Inggris; teks untuk pengguna dalam bahasa Indonesia.

const HOST = 'id.ll.llmy';
const PROTO = 1;
const VERSI = chrome.runtime.getManifest().version;
const NAMA_GRUP = 'llmy';
const MUAT_MAKS = 20000;

const tidur = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------- Sambungan ke host ----------

let port = null;
let sejak = 0; // waktu port dibuka
let galat = ''; // sebab putus terakhir
let jeda = 1000;
let timer = null;

function sambung() {
  if (port) return;
  clearTimeout(timer);
  timer = null;
  try {
    port = chrome.runtime.connectNative(HOST);
  } catch (e) {
    galat = String(e?.message || e);
    jadwal();
    return;
  }
  sejak = Date.now();
  const p = port;
  p.onMessage.addListener(terima);
  p.onDisconnect.addListener(() => {
    galat = chrome.runtime.lastError?.message || 'host berhenti';
    if (port === p) port = null;
    if (Date.now() - sejak > 10000) jeda = 1000;
    jadwal();
  });
  kirimHalo();
}

// Sambung ulang dengan jeda 1, 2, 4 … 60 dtk.
function jadwal() {
  clearTimeout(timer);
  timer = setTimeout(sambung, jeda);
  jeda = Math.min(jeda * 2, 60000);
}

async function aktif() {
  const { enabled } = await chrome.storage.local.get({ enabled: true });
  return enabled !== false;
}

async function kirimHalo() {
  const enabled = await aktif();
  port?.postMessage({ hello: { ext: VERSI, proto: PROTO, ua: navigator.userAgent, enabled } });
}

function kirim(pesan) {
  try {
    port?.postMessage(pesan);
  } catch {
    // port sudah putus; llmy akan kena batas waktu
  }
}

function terima(pesan) {
  if (!pesan || pesan.id === undefined || typeof pesan.tool !== 'string') return;
  jalankan(pesan).then(
    (result) => kirim({ id: pesan.id, ok: true, result }),
    (e) => kirim({ id: pesan.id, ok: false, error: String(e?.message || e) }),
  );
}

async function jalankan({ tool, args }) {
  if (!(await aktif())) {
    throw new Error('browser control is switched off in the llmy Chrome extension; ask the user to turn on ' +
      '"Izinkan llmy mengendalikan browser" in the extension popup');
  }
  const f = Object.hasOwn(ALAT, tool) ? ALAT[tool] : null;
  if (!f) throw new Error(`unknown browser tool "${tool}"`);
  return f(args && typeof args === 'object' ? args : {});
}

// ---------- Grup tab "llmy" ----------

let antre = Promise.resolve();
// Menjalankan f satu per satu (pembuatan grup tidak boleh balapan).
function berurutan(f) {
  const p = antre.then(f);
  antre = p.catch(() => {});
  return p;
}

async function grupLlmy() {
  const { grup } = await chrome.storage.session.get('grup');
  if (grup != null) {
    try {
      await chrome.tabGroups.get(grup);
      return grup;
    } catch {
      // grup sudah tidak ada
    }
  }
  const ada = await chrome.tabGroups.query({ title: NAMA_GRUP });
  const id = ada.length ? ada[0].id : null;
  await chrome.storage.session.set({ grup: id });
  return id;
}

function masukkanKeGrup(tabId) {
  return berurutan(async () => {
    let g = await grupLlmy();
    if (g != null) {
      await chrome.tabs.group({ groupId: g, tabIds: [tabId] });
    } else {
      g = await chrome.tabs.group({ tabIds: [tabId] });
      await chrome.tabGroups.update(g, { title: NAMA_GRUP, color: 'blue' });
      await chrome.storage.session.set({ grup: g });
    }
    await chrome.storage.session.set({ terakhir: tabId });
    return g;
  });
}

// Tab milik llmy: `id` harus di grup "llmy"; tanpa id = tab aktif terakhir di grup.
async function tabLlmy(id) {
  const g = await grupLlmy();
  if (id == null) {
    const tabs = g == null ? [] : await chrome.tabs.query({ groupId: g });
    if (!tabs.length) throw new Error('there is no llmy tab yet; use open first');
    const { terakhir } = await chrome.storage.session.get('terakhir');
    return tabs.find((t) => t.id === terakhir) || tabs.find((t) => t.active) || tabs[0];
  }
  let tab = null;
  try {
    tab = await chrome.tabs.get(Number(id));
  } catch {
    // tab tidak ada: galat sama dengan tab di luar grup
  }
  if (!tab || g == null || tab.groupId !== g) {
    throw new Error(`tab ${id} is not in the "llmy" tab group; llmy can only use tabs in that group ` +
      '(the user can drag a tab into it or press "Serahkan tab ini ke llmy" in the extension popup)');
  }
  return tab;
}

async function jendela() {
  const g = await grupLlmy();
  if (g != null) return (await chrome.tabGroups.get(g)).windowId;
  try {
    return (await chrome.windows.getLastFocused({ windowTypes: ['normal'] })).id;
  } catch {
    return null;
  }
}

chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  try {
    const tab = await chrome.tabs.get(tabId);
    const g = await grupLlmy();
    if (g != null && tab.groupId === g) await chrome.storage.session.set({ terakhir: tabId });
  } catch {
    // tab sudah ditutup
  }
});

// ---------- URL ----------

const TOKO = [/^chromewebstore\.google\.com$/, /^chrome\.google\.com$/, /^microsoftedge\.microsoft\.com$/];

// URL yang boleh dibuka llmy: hanya http dan https, bukan toko ekstensi.
function cekUrl(url) {
  const s = String(url ?? '').trim();
  if (!s) throw new Error('url is empty');
  const skema = s.match(/^([a-z][a-z0-9+.-]*):/i);
  let u;
  try {
    u = new URL(skema && !/^\d/.test(s.slice(skema[0].length)) ? s : 'https://' + s);
  } catch {
    throw new Error(`invalid URL: ${s}`);
  }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') {
    throw new Error(`${u.protocol}// URLs are not allowed; llmy can only open http and https pages`);
  }
  if (TOKO.some((r) => r.test(u.hostname)) && (u.hostname !== 'chrome.google.com' || u.pathname.startsWith('/webstore'))) {
    throw new Error('extension store pages are not allowed');
  }
  return u.href;
}

function urlTab(tab) {
  return tab.pendingUrl || tab.url || '';
}

function cekHalaman(tab) {
  try {
    cekUrl(urlTab(tab));
  } catch {
    throw new Error(`tab ${tab.id} shows ${urlTab(tab) || 'a page'} which llmy cannot control (only http and https pages)`);
  }
}

// ---------- Menunggu muat ----------

const muat = new Map(); // tabId -> {mulai, selesai}
chrome.tabs.onUpdated.addListener((id, info) => {
  const m = muat.get(id);
  if (!m) return;
  if (info.status === 'loading') m.mulai = true;
  if (info.status === 'complete' && m.mulai) m.selesai = true;
});

// Menjalankan aksi, lalu menunggu muat bila dalam `awal` ms ada navigasi.
async function sambilMuat(tabId, aksi, awal) {
  const m = { mulai: false, selesai: false };
  muat.set(tabId, m);
  try {
    const hasil = await aksi();
    const t0 = Date.now();
    while (!m.selesai && Date.now() - t0 < MUAT_MAKS) {
      if (!m.mulai && Date.now() - t0 > awal) break;
      await tidur(100);
    }
    return { hasil, loading: m.mulai && !m.selesai };
  } finally {
    if (muat.get(tabId) === m) muat.delete(tabId);
  }
}

async function tungguTabBaru(tabId) {
  const t0 = Date.now();
  while (Date.now() - t0 < MUAT_MAKS) {
    const tab = await chrome.tabs.get(tabId);
    if (tab.status === 'complete' && tab.url && tab.url !== 'about:blank') return false;
    await tidur(100);
  }
  return true;
}

async function infoTab(tabId, loading) {
  const tab = await chrome.tabs.get(tabId);
  const r = { tab: tab.id, title: tab.title || '', url: tab.url || urlTab(tab) };
  if (loading) r.loading = true;
  return r;
}

// ---------- Kode halaman ----------

async function diHalaman(tab, fungsi, args) {
  cekHalaman(tab);
  const target = { tabId: tab.id, frameIds: [0] };
  await chrome.scripting.executeScript({ target, files: ['page.js'] });
  const [r] = await chrome.scripting.executeScript({
    target,
    func: (f, a) => globalThis.__llmy.panggil(f, a),
    args: [fungsi, args],
  });
  const h = r?.result;
  if (!h) throw new Error('the page did not answer (it may still be loading)');
  if (h.galat) throw new Error(h.galat);
  await chrome.storage.session.set({ terakhir: tab.id });
  return h.hasil;
}

// ---------- Tool ----------

const ALAT = {
  async tabs() {
    const g = await grupLlmy();
    const tabs = g == null ? [] : await chrome.tabs.query({ groupId: g });
    return { tabs: tabs.map((t) => ({ tab: t.id, title: t.title || '', url: urlTab(t), active: t.active })) };
  },

  async open({ url, new: baru = true }) {
    const u = cekUrl(url);
    if (baru === false) {
      let tab = null;
      try {
        tab = await tabLlmy();
      } catch {
        // belum ada tab llmy: buat baru
      }
      if (tab) return ALAT.navigate({ tab: tab.id, url: u });
    }
    const windowId = await jendela();
    let id;
    if (windowId == null) {
      const w = await chrome.windows.create({ url: u, focused: false });
      id = w.tabs[0].id;
    } else {
      id = (await chrome.tabs.create({ url: u, windowId, active: false })).id;
    }
    await masukkanKeGrup(id);
    return infoTab(id, await tungguTabBaru(id));
  },

  async navigate({ tab, url, back, forward, reload }) {
    const t = await tabLlmy(tab);
    let aksi;
    if (back || forward) aksi = () => diHalaman(t, 'riwayat', { arah: back ? -1 : 1 });
    else if (reload) aksi = () => chrome.tabs.reload(t.id);
    else {
      const u = cekUrl(url);
      aksi = () => chrome.tabs.update(t.id, { url: u });
    }
    const sebelum = t.url;
    const { loading } = await sambilMuat(t.id, aksi, 1500);
    await chrome.storage.session.set({ terakhir: t.id });
    const i = await infoTab(t.id, loading);
    if ((back || forward) && i.url === sebelum) {
      throw new Error(`there is no ${back ? 'previous' : 'next'} page in this tab's history`);
    }
    return i;
  },

  async read({ tab, mode, find, max }) {
    const t = await tabLlmy(tab);
    const r = await diHalaman(t, 'baca', { mode, find, max });
    return { tab: t.id, ...r };
  },

  async click({ tab, ref }) {
    const t = await tabLlmy(tab);
    const { loading } = await sambilMuat(t.id, () => diHalaman(t, 'klik', { ref }), 1000);
    const i = await infoTab(t.id, loading);
    return { ok: true, url: i.url, title: i.title, ...(loading ? { loading } : {}) };
  },

  async type({ tab, ref, text, clear = true, submit = false }) {
    const t = await tabLlmy(tab);
    const { hasil } = await sambilMuat(t.id, () => diHalaman(t, 'ketik', { ref, text, clear, submit }), submit ? 1000 : 0);
    return hasil;
  },

  async key({ tab, keys }) {
    const t = await tabLlmy(tab);
    const { hasil } = await sambilMuat(t.id, () => diHalaman(t, 'tekan', { keys }), 500);
    return hasil;
  },

  async select({ tab, ref, value }) {
    return diHalaman(await tabLlmy(tab), 'pilih', { ref, value });
  },

  async scroll({ tab, ref, dy }) {
    return diHalaman(await tabLlmy(tab), 'gulir', { ref, dy });
  },

  async wait({ tab, text, ms }) {
    const t = await tabLlmy(tab);
    const batas = Math.min(Math.max(Number(ms) || (text ? 10000 : 1000), 0), 15000);
    if (!text) {
      await tidur(batas);
      return { ok: true, found: false };
    }
    const t0 = Date.now();
    for (;;) {
      try {
        if (await diHalaman(await chrome.tabs.get(t.id), 'ada', { text })) return { ok: true, found: true };
      } catch (e) {
        // halaman sedang berganti: coba lagi
        if (/cannot control|not in the/.test(String(e?.message))) throw e;
      }
      if (Date.now() - t0 >= batas) return { ok: true, found: false };
      await tidur(250);
    }
  },

  async shot({ tab }) {
    const t = await tabLlmy(tab);
    cekHalaman(t);
    await chrome.windows.update(t.windowId, { focused: true });
    if (!t.active) {
      await chrome.tabs.update(t.id, { active: true });
      await tidur(300);
    }
    const url = await chrome.tabs.captureVisibleTab(t.windowId, { format: 'jpeg', quality: 70 });
    const gambar = await createImageBitmap(await (await fetch(url)).blob());
    return { tab: t.id, url: t.url, title: t.title, mime: 'image/jpeg', data: url.slice(url.indexOf(',') + 1), w: gambar.width, h: gambar.height };
  },

  async close({ tab }) {
    const t = await tabLlmy(tab);
    await chrome.tabs.remove(t.id);
    return { ok: true };
  },
};

// ---------- Popup ----------

chrome.runtime.onMessage.addListener((pesan, pengirim, balas) => {
  // Hanya halaman ekstensi sendiri (popup), bukan skrip di halaman web.
  if (pengirim.id !== chrome.runtime.id || !(pengirim.url || '').startsWith(chrome.runtime.getURL(''))) return false;
  const kerja = {
    async status() {
      const g = await grupLlmy();
      const tabs = g == null ? [] : await chrome.tabs.query({ groupId: g });
      return {
        tersambung: !!port && Date.now() - sejak > 800,
        menyambung: !!port && Date.now() - sejak <= 800,
        galat: port ? '' : galat,
        enabled: await aktif(),
        tabLlmy: tabs.length,
      };
    },
    async sambung() {
      jeda = 1000;
      sambung();
      return { ok: true };
    },
    async serahkan() {
      const tab = await chrome.tabs.get(Number(pesan.tab));
      cekHalaman(tab);
      await masukkanKeGrup(tab.id);
      return { ok: true };
    },
  }[pesan?.perintah];
  if (!kerja) return false;
  kerja().then(balas, (e) => balas({ ok: false, galat: String(e?.message || e) }));
  return true;
});

chrome.storage.onChanged.addListener((ubah, area) => {
  if (area === 'local' && 'enabled' in ubah) kirimHalo();
});

chrome.runtime.onStartup.addListener(sambung);
chrome.runtime.onInstalled.addListener(sambung);
sambung();
