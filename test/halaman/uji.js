// Skrip halaman uji (dunia utama).
// Bingkai lintas origin: host berbeda (127.0.0.1 <-> localhost).
const lain = location.hostname === 'localhost' ? '127.0.0.1' : 'localhost';
document.getElementById('bingkai').src = `${location.protocol}//${lain}:${location.port}/bingkai.html`;

// Pelacak nilai ala React: setter di instance mencatat nilai; event input yang nilainya
// sama dengan catatan dianggap tidak berubah. Mengisi lewat `el.value = x` di dunia ini
// tidak memperbarui gema; setter bawaan + event input memperbaruinya.
const nama = document.getElementById('nama');
const asli = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
let lacak = nama.value;
Object.defineProperty(nama, 'value', {
  configurable: true,
  get() { return asli.get.call(this); },
  set(v) { lacak = String(v); asli.set.call(this, v); },
});
nama.addEventListener('input', () => {
  const v = asli.get.call(nama);
  if (v !== lacak) {
    lacak = v;
    document.getElementById('gema').textContent = 'gema: ' + v;
  }
});

document.getElementById('daftar').addEventListener('submit', (e) => {
  e.preventDefault();
  const bahasa = document.getElementById('bahasa').value;
  const ingat = document.getElementById('ingat').checked;
  document.getElementById('status-daftar').textContent = `Terkirim: ${asli.get.call(nama)} bahasa=${bahasa} ingat=${ingat}`;
});
document.getElementById('ubah').addEventListener('click', () => {
  document.getElementById('sasaran').textContent = 'Teks sudah diubah';
});
document.getElementById('tunda').addEventListener('click', () => {
  setTimeout(() => {
    const p = document.createElement('p');
    p.textContent = 'Muncul belakangan';
    document.body.appendChild(p);
  }, 1500);
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') document.getElementById('sasaran').textContent = `Escape ditekan keyCode=${e.keyCode}`;
});
