// popup.js: status sambungan, sakelar izin, dan tombol serahkan tab.
const $ = (id) => document.getElementById(id);

async function tanya(perintah, data = {}) {
  try {
    return await chrome.runtime.sendMessage({ perintah, ...data });
  } catch (e) {
    return { ok: false, galat: String(e?.message || e) };
  }
}

async function segarkan() {
  const s = await tanya('status');
  if (!s || s.galat && s.ok === false) {
    $('status').textContent = 'Service worker tidak menjawab';
    return;
  }
  $('sakelar').disabled = false;
  const lampu = $('lampu');
  lampu.className = s.tersambung ? 'ok' : s.menyambung ? '' : 'putus';
  $('status').textContent = s.tersambung ? 'Tersambung ke llmy'
    : s.menyambung ? 'Menyambung ke llmy…' : 'Belum tersambung ke llmy';
  $('saran').hidden = !!(s.tersambung || s.menyambung);
  $('galat').textContent = s.galat ? `Sebab: ${s.galat}` : '';
  $('sakelar').checked = s.enabled !== false;
  $('serahkan').title = s.tabLlmy ? `${s.tabLlmy} tab di grup llmy` : '';
}

$('sakelar').addEventListener('change', async (e) => {
  await chrome.storage.local.set({ enabled: e.target.checked });
  $('pesan').textContent = e.target.checked ? 'llmy boleh mengendalikan tab di grup llmy.' : 'llmy dimatikan.';
});

$('sambung').addEventListener('click', async () => {
  await tanya('sambung');
  setTimeout(segarkan, 1000);
});

$('serahkan').addEventListener('click', async () => {
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!tab) return;
  const r = await tanya('serahkan', { tab: tab.id });
  $('pesan').textContent = r.ok ? 'Tab ini sekarang di grup llmy.' : 'Tab ini tidak bisa diserahkan (hanya halaman http/https).';
  segarkan();
});

segarkan();
setInterval(segarkan, 1000);
