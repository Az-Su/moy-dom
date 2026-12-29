// Линейка часов (движок логарифмической линейки), рейка разреза и лампы.
import { app } from './main.js';
import { sunAt, dayOf } from './sky.js';
import { $, h, s, clock, clamp, num, phone } from './dom.js';
import { tables, set, redraw, closeTable } from './stamp.js';
const H0 = 6, H1 = 24, MON = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];

export const lamps = { auto: true };
const rulers = new Set();
const noWin = r => !app.D.openings.some(o => ['window', 'balcony'].includes(o.kind) && o.room === r), has = {};

export function lampsInit() {
  for (const o of app.D.objects) { const g = (app.D.materials[o.mats?.[0]] || {}).group || o.group; if (g) (has[o.room] ||= new Set()).add(g); for (const m of o.mats) { const q = app.D.materials[m]?.group; if (q) (has[o.room] ||= new Set()).add(q); } }
  autoLamps(); if (app.D.site.lampsOn) allLamps(1);      // на рендерах дизайнера горит всё, и днём тоже
}
function allLamps(v) { for (const r of app.light.ids) for (const k of ['general', 'led', 'decor']) app.light.on[r][k] = v && has[r]?.has(k) ? 1 : 0; lamps.auto = false; lampsText(); }
function autoLamps() { const n = app.light.sun.alt < 3; for (const r of app.light.ids) { const w = noWin(r); for (const g of ['general', 'led', 'decor']) app.light.on[r][g] = has[r]?.has(g) && (n || w) ? 1 : 0; } lampsText(); }
export function toggle(room, g, v) { const o = app.light.on[room]; o[g] = v ?? (o[g] ? 0 : 1); lamps.auto = false; lampsText(); app.dirty(); redraw('lamps'); app.emit('lamps'); }
export const groupsOf = r => ['general', 'led', 'decor'].filter(g => has[r]?.has(g));
function lampsText() { let n = 0; for (const r of app.light.ids) for (const g in app.light.on[r]) n += app.light.on[r][g] ? 1 : 0; const w = app.rig?.mode !== 'walk' ? null : app.room?.id, k = w ? Object.values(app.light.on[w]).filter(Boolean).length : n; set('lamps', k ? (app.light.sun.alt < 3 ? 'лампы' : w && noWin(w) ? 'лампы' : 'смешанный') : app.light.sun.alt < 1 ? 'темно' : 'дневной'); }

export function setHour(t, { still } = {}) { t = clamp(t, H0, H1); app.light.setHour(t); app.hour = t; if (lamps.auto) autoLamps(); else lampsText(); set('time', clock(t)); for (const r of rulers) r(t); app.dirty(); app.emit('hour', t); if (!still) redrawPresets(); }
function redrawPresets() { document.querySelectorAll('#body [data-h]').forEach(e => e.setAttribute('aria-pressed', Math.abs(+e.dataset.h - app.hour) < .02)); }

export function ruler(el, W, H) {
  const x = t => 16 + (t - H0) / (H1 - H0) * (W - 32), base = H - 21, svg = s('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', 'aria-hidden': 'true' }), S = app.D.site, [rise, dusk] = dayOf(S), top = sunAt(12, S).alt, y = t => base - 9 - Math.max(-7, sunAt(t, S).alt) / top * (H - 40);
  svg.append(s('rect', { class: 'night', x: x(dusk), y: 0, width: W - x(dusk), height: H })); let d = ''; for (let t = Math.max(H0, rise); t < dusk + .24; t += .25) d += (d ? 'L' : 'M') + x(t).toFixed(1) + ' ' + y(t).toFixed(1); svg.append(s('path', { class: 'sun', d }));
  let k = ''; for (let i = 0; i <= (H1 - H0) * 4; i++) { const t = H0 + i / 4, l = i % 12 === 0 ? 10 : i % 4 === 0 ? 7 : 3.5; k += `M${x(t).toFixed(1)} ${base}v${-l}`; if (i % 12 === 0) svg.append(s('text', { x: x(t), y: H - 6 }, String(t % 24))); } svg.append(s('path', { class: 'tick', d: k + `M${x(H0)} ${base}H${x(H1)}`, fill: 'none' }));
  const n = new Date(), nt = n.getHours() + n.getMinutes() / 60; if (nt >= H0) svg.append(s('path', { class: 'now', d: `M${x(nt)} ${base + 1}l4 6h-8z` }));
  const hair = s('path', { class: 'hair' }), ball = s('circle', { class: 'ball', r: 5 }), lab = s('text', { class: 'lab' }); svg.append(hair, ball, lab); el.classList.add('ruler'); el.append(svg);
  Object.entries({ role: 'slider', tabindex: 0, 'aria-label': 'Время суток', 'aria-valuemin': H0, 'aria-valuemax': H1 }).forEach(([a, v]) => el.setAttribute(a, v));
  const put = t => { const X = x(t); hair.setAttribute('d', `M${X} 3V${base + 4}`); ball.setAttribute('cx', X); ball.setAttribute('cy', clamp(y(t), 8, base - 6)); const r = X > W - 76; lab.setAttribute('x', X + (r ? -10 : 10)); lab.setAttribute('y', 18); lab.style.textAnchor = r ? 'end' : 'start'; lab.textContent = clock(t); el.setAttribute('aria-valuenow', t.toFixed(2)); el.setAttribute('aria-valuetext', clock(t)); };
  const at = e => { const b = el.getBoundingClientRect(); return Math.round((H0 + ((e.clientX - b.left) / b.width * W - 16) / (W - 32) * (H1 - H0)) * 12) / 12; }; let on = false;
  el.addEventListener('pointerdown', e => { on = true; app.budget = -1; el.setPointerCapture(e.pointerId); setHour(at(e)); }); el.addEventListener('pointermove', e => { if (on) setHour(at(e)); }); for (const q of ['pointerup', 'pointercancel']) el.addEventListener(q, () => { on = false; app.budget = 1; app.dirty(); });
  el.addEventListener('keydown', e => { const q = { ArrowLeft: -.25, ArrowDown: -.25, ArrowRight: .25, ArrowUp: .25, PageUp: 1, PageDown: -1 }[e.key]; if (q) { setHour(app.hour + q); e.preventDefault(); } else if (e.key === 'Home') setHour(H0); else if (e.key === 'End') setHour(H1); });
  rulers.add(put); put(app.hour ?? 13); return () => rulers.delete(put);
}
const q5 = v => Math.round(v * 12) / 12, pre = () => { const [a, b] = dayOf(app.D.site), d = app.D.site.day; return [[q5(a + 1), 'Утро'], ...(d ? [[d, 'Как на рендерах']] : []), [13, 'День'], [q5(b - .9), 'К закату'], [q5(b + .45), 'Сумерки'], [21, 'Вечер']]; };
// день года, у которого солнце на той же высоте: до летнего солнцестояния и после
function days(decl) { const k = Math.acos(Math.max(-1, Math.min(1, -decl / 23.44))) * 365 / 2 / Math.PI, f = n => { const d = new Date(Date.UTC(2025, 0, 1 + Math.round((n + 365) % 365))); return d.getUTCDate() + ' ' + MON[d.getUTCMonth()]; }; return [f(k - 11), f(354 - k)]; }
let off = null;
tables.time = { title: 'Время суток', close() { off?.(); off = null; }, render(b) {
  off?.(); if (phone() || innerWidth <= 940 || innerHeight <= 520) { const r = h('div', { style: { position: 'relative', height: '66px', margin: '4px 6px', touchAction: 'none' } }); b.append(r); off = ruler(r, Math.max(300, $('#table').clientWidth - 12), 66); }
  for (const [t, n] of pre()) b.append(h('button', { class: 'row', type: 'button', 'data-h': t, 'aria-pressed': Math.abs(t - app.hour) < .02 ? 'true' : 'false', onclick: () => glide(t) }, h('span', { class: 'g' }, n), h('span', { class: 'num' }, clock(t))));
  const n = new Date(), t = n.getHours() + n.getMinutes() / 60; b.append(h('button', { class: 'row', type: 'button', onclick: () => glide(clamp(t, H0, H1)) }, h('span', { class: 'g' }, 'Сейчас'), h('span', { class: 'num' }, clock(t))), h('p', { class: 'note' }, `Солнце как ${days(app.D.site.decl || 0).join(' и ')} на широте ${num(app.D.site.lat, 1)}°.` + (app.D.site.orientation ? ' Стороны света пока условные: взяты по теням на рендерах дизайнера.' : '')));
} };
let g = null; export function glide(t) { g = { a: app.hour, b: t, k: 0 }; }          // солнце проходит путь, а не прыгает
app.listen('tick', dt => { if (!g) return; g.k = Math.min(1, g.k + dt / clamp(Math.abs(g.b - g.a) * .16, .3, 1.4)); const e = g.k * g.k * (3 - 2 * g.k), end = g.k >= 1; app.budget = end ? 1 : -1; setHour(end ? g.b : g.a + (g.b - g.a) * e, { still: !end }); if (end) g = null; });

const ICON = { general: 'M11 3v4M5 7h12l-2 6H7zM8 16l-1 3M11 16v3M14 16l1 3', led: 'M3 9h16M3 12h16M5 15v3M9 15v3M13 15v3M17 15v3', decor: 'M11 2v5M11 7a5.5 5.5 0 105.5 5.5A5.5 5.5 0 0011 7z' };
export const lampBtn = (r, k) => h('button', { class: 'lamp', type: 'button', 'aria-pressed': app.light.on[r][k] ? 'true' : 'false', title: app.D.groups.find(q => q.id === k).name, 'aria-label': `${app.D.groups.find(q => q.id === k).name}, ${app.world.rooms[r].name}`, onclick: () => toggle(r, k) }, s('svg', { viewBox: '0 0 22 22' }, s('path', { d: ICON[k] })));
tables.lamps = { title: 'Лампы', render(b) {
  for (const r of app.light.ids) b.append(h('div', { class: 'row' }, h('span', { class: 'g' }, app.world.rooms[r].name), ...['general', 'led', 'decor'].map(k => has[r]?.has(k) ? lampBtn(r, k) : h('span', { style: { width: '46px' } }))));
  const all = v => () => { allLamps(v); app.dirty(); redraw('lamps'); app.emit('lamps'); };
  b.append(h('div', { class: 'btns' }, h('button', { class: 'btn', type: 'button', onclick: all(1) }, 'Включить все'), h('button', { class: 'btn', type: 'button', onclick: all(0) }, 'Погасить'), h('button', { class: 'btn', type: 'button', 'aria-pressed': lamps.auto ? 'true' : 'false', onclick: () => { lamps.auto = true; autoLamps(); app.dirty(); redraw('lamps'); } }, 'По солнцу')), h('p', { class: 'note', style: { paddingTop: 0 } }, 'Слева направо: общий свет, подсветка, лампы. «По солнцу» — включаются сами в сумерках. В комнате можно нажать и на выключатель: он управляет тем же светом, что в проекте.'));
} };
app.listen('room', lampsText); app.listen('mode', lampsText);

// ---- рейка разреза в макете
export function cutter() {
  const el = $('#cutter'), W = 62, H = 300, y = v => H - 14 - v / 3 * (H - 28), svg = s('svg', { viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' }); el.classList.add('ruler', 'sheet'); let k = `M22 ${y(0)}V${y(3)}`; for (let i = 0; i <= 30; i++) k += `M22 ${y(i / 10).toFixed(1)}h${i % 10 === 0 ? 12 : i % 5 === 0 ? 9 : 5}`; svg.append(s('path', { class: 'tick', d: k, fill: 'none' })); for (const v of [0, 1, 2, 3]) svg.append(s('text', { x: 12, y: y(v) + 5 }, String(v)));
  const hair = s('path', { class: 'hair' }), lab = s('text', { class: 'lab' }); svg.append(hair, lab); el.append(svg); Object.entries({ role: 'slider', tabindex: 0, 'aria-label': 'Высота разреза, м', 'aria-orientation': 'vertical', 'aria-valuemin': .2, 'aria-valuemax': 2.95 }).forEach(([a, v]) => el.setAttribute(a, v));
  const put = () => { const v = app.modelCut ?? app.world.top; hair.setAttribute('d', `M4 ${y(v)}H${W - 2}`); lab.setAttribute('x', -8); lab.setAttribute('y', y(v) + 6); lab.style.textAnchor = 'end'; lab.textContent = num(v, 2); el.setAttribute('aria-valuenow', v.toFixed(2)); }; app.listen('eye', put); put();
  const at = e => { const b = el.getBoundingClientRect(); return clamp((H - 14 - (e.clientY - b.top) / b.height * H) / (H - 28) * 3, .2, 2.95); }; let on = false; el.addEventListener('pointerdown', e => { on = true; el.setPointerCapture(e.pointerId); app.setCut(at(e)); }); el.addEventListener('pointermove', e => on && app.setCut(at(e))); for (const q of ['pointerup', 'pointercancel']) el.addEventListener(q, () => { on = false; });
  el.addEventListener('keydown', e => { const q = { ArrowUp: .1, ArrowRight: .1, ArrowDown: -.1, ArrowLeft: -.1 }[e.key]; if (q) { app.setCut(clamp((app.modelCut ?? app.world.top) + q, .2, 2.95)); e.preventDefault(); } });
}
