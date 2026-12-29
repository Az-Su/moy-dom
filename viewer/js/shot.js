// Снимок: кадр без интерфейса, внизу штамп с подписью.
import { app, draw } from './main.js';
import { h, num, clock, $ } from './dom.js';
import { drop, tag } from './ink.js';
let dl = null; window.claude?.use?.('downloads').then(d => { dl = d; }, () => {});

async function compose() {
  app.still = Math.max(app.still, 3); draw(); const c = $('#gl'), W = c.width, H = c.height, k = Math.max(1, W / 1500), m = Math.round(22 * k), f = Math.round(78 * k), o = document.createElement('canvas'); o.width = W + 2 * m; o.height = H + m + f; const x = o.getContext('2d'); x.fillStyle = app.rig.mode === 'walk' ? '#f6f7f5' : '#e9ecea'; x.fillRect(0, 0, o.width, o.height); x.drawImage(c, m, m);
  x.strokeStyle = '#14191d'; x.lineWidth = 1.6 * k; x.strokeRect(m, m, W, H + f - m); x.beginPath(); x.moveTo(m, m + H); x.lineTo(m + W, m + H); x.stroke(); await document.fonts.load(`${20 * k}px Osi`).catch(() => {}); x.fillStyle = '#14191d'; x.textBaseline = 'middle'; const y = m + H + (f - m) / 2, w = app.rig.mode === 'walk', T = [[w ? app.room.name : app.D.project.title, 26], [`${num(w ? app.room.area : Object.values(app.world.rooms).reduce((a, r) => a + r.area, 0))} м²`, 20], [clock(app.hour), 20], [new Date().toLocaleDateString('ru-RU'), 20], [app.D.project.demo ? 'Образец' : '', 20]];
  let X = m + 16 * k; for (const [t, s] of T) { if (!t) continue; x.font = `${s * k}px Osi, sans-serif`; const tw = x.measureText(t).width; if (X + tw > m + W) break; x.fillText(t, X, y); X += tw + 18 * k; x.lineWidth = k; x.beginPath(); x.moveTo(X, m + H); x.lineTo(X, m + H + f - m); x.stroke(); X += 18 * k; }
  return new Promise((r, j) => o.toBlob(b => b ? r(b) : j(new Error('blob')), 'image/jpeg', .93));
}
export async function shot() {
  const b = await compose(), url = URL.createObjectURL(b), name = `kvartira-${app.rig.mode === 'walk' ? app.room.id : app.rig.mode}-${clock(app.hour).replace(':', '')}.jpg`;
  const close = () => { drop('shot'); setTimeout(() => URL.revokeObjectURL(url), 500); }, say = h('small', { style: { display: 'block', marginTop: '6px', color: 'var(--soft)' } }, dl ? '' : 'Сохрани картинку долгим нажатием или правой кнопкой мыши.');
  const el = h('div', { class: 'call sheet', role: 'dialog', 'aria-label': 'Снимок', style: { maxWidth: 'min(460px, 88vw)' } }, h('img', { src: url, alt: 'Снимок вида', style: { display: 'block', width: '100%', userSelect: 'auto', WebkitUserSelect: 'auto', pointerEvents: 'auto' } }), h('div', { class: 'acts' }, dl ? h('button', { class: 'btn main', type: 'button', onclick: async () => { try { await dl.save({ filename: name, data: b }); say.textContent = 'Файл отдан браузеру: ' + name; } catch { say.textContent = 'Сохранение отменено. Можно сохранить картинку долгим нажатием.'; } } }, 'Сохранить') : null, h('button', { class: 'btn', type: 'button', onclick: close }, 'Закрыть')), say);
  tag('shot', { el, mid: true, at: () => [app.vw / 2, app.vh / 2] }); app.nudge(); el.querySelector('button')?.focus();
}
