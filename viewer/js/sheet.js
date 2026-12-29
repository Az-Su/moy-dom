// Ведомость: объёмы считаются из геометрии, цены вписываешь ты.
import { app } from './main.js';
import { h, num, store, mm } from './dom.js';
import { tables, redraw } from './stamp.js';
let price = store.get('price', {}), db = null, timer = 0; const typed = new Set();      // typed: что вписали, пока база ещё не ответила
const cur = () => app.D.project.currency || 'руб.', money = v => Math.round(v).toLocaleString('ru-RU') + '\u00a0' + cur();

export async function sheetConnect() {
  let d = null; try { d = await window.claude?.use?.('db'); } catch { /* без базы цены живут в браузере */ } if (!d) return;
  d.doc('sheet/prices').onSnapshot(s => {
    if (s.metadata?.fromCache) return; const list = s.exists ? { ...(s.data().list || {}) } : null, first = !db; db = d; if (list) { for (const k of typed) if (price[k]) list[k] = price[k]; else delete list[k]; price = list; store.set('price', price); }
    if (first && typed.size) keep(); if (!document.activeElement?.matches?.('#body input')) redraw('sheet');
  }, () => { db = null; });
}
function keep(k) { if (k) typed.add(k); store.set('price', price); clearTimeout(timer); timer = setTimeout(async () => { if (!db) return; const n = [...typed]; try { await db.doc('sheet/prices').set({ list: { ...price } }); for (const q of n) typed.delete(q); } catch { /* копия в браузере уже есть */ } }, 900); }

export function rooms() {
  return app.D.rooms.map(r => {
    const q = app.world.rooms[r.id], E = q.P.map((p, i) => [p, q.P[(i + 1) % q.P.length]]), P = E.reduce((a, [p, s]) => a + Math.hypot(s[0] - p[0], s[1] - p[1]), 0); let holes = 0, doors = 0, H = q.H;
    // проём вычитаем из той стены комнаты, на которой он лежит: стена параллельна проёму и касается его
    for (const o of app.D.openings) { const c = o.rect.map(v => v / 1000); let w = 0; for (const [p, s] of E) for (const k of [0, 1]) if (Math.abs(p[1 - k] - s[1 - k]) < .002 && p[1 - k] > c[1 - k] - .02 && p[1 - k] < c[3 - k] + .02) w = Math.max(w, Math.min(c[k + 2], Math.max(p[k], s[k])) - Math.max(c[k], Math.min(p[k], s[k]))); if (w < .3) continue; holes += w * (Math.min(H, o.z[1] / 1000) - o.z[0] / 1000); if (o.z[0] < 50) doors += w; }
    return { id: r.id, name: r.name, skins: (app.D.skins || []).filter(s => s.room === r.id), floor: r.floor.mat, zones: (r.floor.zones || []).map(z => ({ name: r.name, mat: z.mat, area: (z.rect[2] - z.rect[0]) * (z.rect[3] - z.rect[1]) / 1e6 })), wall: r.wall, area: q.area, per: P, walls: P * H - holes - (app.D.skins || []).reduce((a, s) => a + (s.room === r.id ? s.area : 0), 0), plinth: r.plinth ? P - doors : 0, H };
  });
}
function rows() {
  const R = rooms(), M = app.D.materials, out = [], add = (k, n, v, u, res = 0, note = '') => v > 0 && out.push({ k, n, v, u, res, note }), sum = (L, f) => L.reduce((a, r) => a + f(r), 0), V = app.finish?.floor(), fl = r => V && V.rooms.includes(r.id) ? V.mat : r.floor;
  const by = (f, g, k) => { const m = new Map(); for (const r of R) { const q = f(r); if (!m.has(q)) m.set(q, []); m.get(q).push(r); } for (const [q, L] of m) add(k + ':' + q, ...g(q, L)); };
  const G = new Map(); for (const r of R) for (const [m, a] of [[fl(r), r.area - sum(r.zones, z => z.area)], ...r.zones.map(z => [z.mat, z.area])]) { const g = G.get(m) || [0, []]; g[0] += a; g[1].push(r.name.toLowerCase()); G.set(m, g); }      // плитка у входа лежит в той же комнате, что и ламинат
  for (const [m, [a, L]] of G) add('floor:' + m, M[m].name, a, 'м²', .1, 'Пол: ' + L.join(', '));
  const col = r => r.wall.startsWith('paint') ? 'paint|' + (app.finish?.wall(r.id)?.name || M[r.wall].name.replace('Краска, ', '')).toLowerCase() : r.wall;
  by(col, (m, L) => m.startsWith('paint|') ? ['Краска для стен, ' + m.slice(6), sum(L, r => r.walls) * 2 / 10, 'л', .1, `${num(sum(L, r => r.walls))} м² в два слоя, 10 м²/л`] : [M[m].name, sum(L, r => r.walls), 'м²', .1, 'Стены: ' + L.map(r => r.name.toLowerCase()).join(', ')], 'wall');
  { const m = new Map(); for (const r of R) for (const s of r.skins){ const e = m.get(s.mat) || [0, new Set()]; e[0] += s.area; e[1].add(r.name.toLowerCase()); m.set(s.mat, e); } for (const [k, [a, L]] of m) add('skin:' + k, M[k].name, a, 'м²', .1, 'Стены: ' + [...L].join(', ')); }
  add('ceil', 'Краска для потолков', sum(R, r => r.area) * 2 / 10, 'л', .1, `${num(sum(R, r => r.area))} м² в два слоя`); add('plinth', 'Плинтус', sum(R, r => r.plinth), 'м', .05, 'Без дверных проёмов');
  add('led', 'Светодиодная лента', app.D.objects.filter(o => /^led/.test(o.id)).reduce((a, o) => a + Math.max(...o.dims) / 1000, 0), 'м', .05);
  add('spot', 'Встроенные светильники', app.D.lamps.spots.reduce((a, s) => a + s.at.length, 0), 'шт.'); add('track', 'Головы на магнитном треке', app.D.lamps.tracks.reduce((a, t) => a + t.heads.length, 0), 'шт.'); add('sock', 'Розетки, механизмы', app.D.electrics.sockets.reduce((a, s) => a + s.set.length, 0), 'шт.'); add('sw', 'Клавиши выключателей', app.D.electrics.switches.reduce((a, s) => a + s.keys.flat().length, 0), 'шт.');
  return out;
}
function items() { const m = new Map(); for (const q of app.D.src) { const o = app.world.obj[q.id]; if (!o || q.sheet === false || /^(books|bowl|decor|led)/.test(q.id)) continue; const k = o.name + '|' + o.dims.join('×'); if (!m.has(k)) m.set(k, { k: 'item:' + o.name + ':' + o.dims.map(v => Math.round(v / 20)).join('x'), n: o.name, d: o.dims, v: 0, u: 'шт.', res: 0, room: app.world.rooms[o.room].name, ids: [] }); const e = m.get(k); e.v++; e.ids.push(q.id); } return [...m.values()]; }
const qty = r => r.u === 'шт.' ? r.v : Math.ceil(r.v * (1 + r.res) * 10) / 10;
export function tsv() { return [['Наименование', 'Количество с запасом', 'Ед.', 'Цена', 'Сумма'], ...[...rows(), ...items()].map(r => [r.n + (r.d ? ` ${r.d.map(mm).join('×')} мм` : ''), num(qty(r), r.u === 'шт.' ? 0 : 1), r.u, price[r.k] || '', price[r.k] ? Math.round(price[r.k] * qty(r)) : ''])].map(r => r.join('\t')).join('\n'); }

tables.sheet = { title: 'Ведомость', render(b) {
  const tot = h('span', { class: 'num' }), all = [], calc = () => { const s = all.reduce((a, r) => a + (price[r.k] || 0) * qty(r), 0), n = all.filter(r => price[r.k]).length; tot.textContent = s ? money(s) : 'цены не вписаны'; cnt.textContent = s ? `Цены есть у ${n} из ${all.length} строк` : 'Впиши цену за единицу, сумма посчитается сама'; }, cnt = h('small', { style: { display: 'block' } });
  const line = r => { all.push(r); const s = h('small', null, ''), f = () => { s.textContent = price[r.k] ? money(price[r.k] * qty(r)) : ''; calc(); }, i = h('input', { type: 'number', min: 0, inputmode: 'decimal', placeholder: cur() + '/' + r.u.replace('.', ''), 'aria-label': `Цена за единицу: ${r.n}`, value: price[r.k] || null, style: { width: '104px', height: '38px' }, oninput: () => { const v = parseFloat(i.value); if (v > 0) price[r.k] = v; else delete price[r.k]; keep(r.k); f(); } });
    const e = h('div', { class: 'row', style: { alignItems: 'flex-start' } }, h('span', { class: 'g' }, r.ids ? h('button', { type: 'button', style: { textDecoration: 'underline', textDecorationThickness: '1px', textUnderlineOffset: '3px', minHeight: '28px' }, onclick: () => app.go.object(r.ids[0]) }, r.n) : r.n, h('small', { style: { display: 'block' } }, r.d ? r.d.map(mm).join(' × ') + ' мм' : r.note)), h('span', { style: { textAlign: 'right', display: 'grid', gap: '3px', justifyItems: 'end' } }, h('span', { class: 'num' }, num(qty(r), r.u === 'шт.' ? 0 : 1) + ' ' + r.u), i, s)); setTimeout(f); return e; };
  b.append(h('div', { class: 'cap' }, 'Отделка и электрика'), h('p', { class: 'note', style: { paddingTop: 0 } }, 'Площади и длины — из модели, количество уже с запасом: 10 % на подрезку, 5 % на погонаж.'), ...rows().map(line), h('div', { class: 'cap' }, 'Мебель и свет'), ...items().map(line));
  const c = h('button', { class: 'btn main', type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(tsv()); c.textContent = 'Скопировано'; } catch { c.textContent = 'Браузер не дал скопировать'; } setTimeout(() => { c.textContent = 'Скопировать для таблицы'; }, 2400); } }, 'Скопировать для таблицы');
  b.append(h('div', { class: 'row' }, h('span', { class: 'g' }, 'Итого', cnt), tot), h('div', { class: 'btns' }, c)); calc();
} };
app.listen('finish', () => redraw('sheet'));
