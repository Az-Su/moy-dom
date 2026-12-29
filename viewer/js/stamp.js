// Штамп листа — главный пульт. Любая таблица открывается над ним, как спецификация на чертеже.
import { app } from './main.js';
import { $, h, num, clock, X, plural, phone } from './dom.js';

export const tables = {};                  // id -> {title, render(body), close()}
export const ui = { open: null, notes: 0 };
const grid = $('#grid'), box = $('#table'), cells = {};
let back = null;

export function openTable(id, from) {
  if (ui.open === id) return closeTable(); if (ui.open) tables[ui.open].close?.(); const t = tables[id], body = h('div', { id: 'body', tabindex: -1 }); ui.open = id; back = from || document.activeElement;
  box.replaceChildren(h('header', null, h('h2', null, t.title), h('button', { class: 'x', type: 'button', 'aria-label': 'Закрыть таблицу', onclick: () => closeTable() }, X())), body); box.hidden = false; document.body.classList.add('open'); t.render(body); mark(); app.emit('table', id);
}
export function closeTable() { if (!ui.open) return; const t = tables[ui.open]; ui.open = null; box.hidden = true; box.replaceChildren(); document.body.classList.remove('open'); t.close?.(); mark(); app.emit('table', null); if (back?.isConnected) back.focus({ preventScroll: true }); back = null; }
export function redraw(id) { if (ui.open !== id) return; const b = $('#body'), y = b.scrollTop; b.replaceChildren(); tables[id].render(b); b.scrollTop = y; }
function mark() { for (const k in cells) cells[k].hasAttribute('aria-expanded') && cells[k].setAttribute('aria-expanded', ui.open === cells[k].dataset.t); app.emit('marks'); }

function cell(id, label, cls, table) {
  const b = h('b'), e = table ? h('button', { class: 'cell ' + cls, type: 'button', 'aria-expanded': 'false', 'data-t': table, onclick: () => openTable(e.dataset.t, e) }, h('span', null, label), b) : h('div', { class: 'cell ' + cls }, h('span', null, label), b);
  e.val = b; e.lab = e.firstChild; cells[id] = e; grid.append(e); return e;
}
export function set(id, v, label) { const c = cells[id]; if (!c) return; if (c.val.textContent !== v) c.val.textContent = v; if (label && c.lab.textContent !== label) c.lab.textContent = label; }

export function stamp() {
  grid.replaceChildren(); cell('room', 'Помещение', 'wide', 'rooms'); cell('area', 'Площадь', 'area'); cell('time', 'Время', 'l s3', 'time'); cell('lamps', 'Свет', 's5', 'lamps'); cell('eye', 'Взгляд', '', 'eye'); cell('notes', 'Правки', 'half l', 'notes'); cell('scale', 'Масштаб', 'half scale');
  const D = app.D, total = Object.values(app.world.rooms).reduce((a, r) => a + r.area, 0);
  const room = () => { const w = app.rig.mode === 'walk'; set('room', w ? app.room.name : D.project.title, w ? 'Помещение' : 'Объект'); set('area', num(w ? app.room.area : total) + ' м²'); };
  app.listen('room', room); app.listen('mode', () => { room(); eye(); scale(); if (ui.open === 'eye') redraw('eye'); }); room();
  const eye = () => { const m = app.rig.mode; if (m === 'walk') set('eye', Math.round(app.rig.eye * 100) + ' см', 'Взгляд'); else set('eye', num(m === 'plan' ? app.planCut ?? 1.1 : app.modelCut ?? app.world.top, 2) + ' м', 'Срез'); }; app.listen('eye', eye); eye();
  const scale = () => { const r = app.rig; if (r.mode === 'walk') return set('scale', '1:1'); const o = r[r.mode], px = app.vh / (o.size * r.frame(r.mode)); set('scale', '1:' + Math.round(1000 / (px * .26458))); }; app.listen('frame', scale);
  notesCell(0, 0);
}
export function notesCell(open, all) { ui.notes = open; set('notes', phone() ? String(open || (all ? 'внесены' : 0)) : open ? `${open} ${plural(open, 'открытая', 'открытые', 'открытых')}` : all ? 'все внесены' : 'пока нет'); }

// ---- помещения
tables.rooms = { title: 'Помещения', render(b) {
  for (const r of Object.values(app.world.rooms)) b.append(h('button', { class: 'row', type: 'button', 'aria-current': app.rig.mode === 'walk' && r === app.room ? 'true' : null, onclick: () => { app.go.room(r.id); if (phone()) closeTable(); else redraw('rooms'); } }, h('span', { class: 'g' }, r.name, h('small', { style: { display: 'block' } }, `${r.area > .93 * (r.x1 - r.x0) * (r.y1 - r.y0) ? '' : 'Г-образная, '}${num(r.x1 - r.x0, 2)} × ${num(r.y1 - r.y0, 2)} м, потолок ${num(r.H, 2)} м`)), h('span', { class: 'num' }, num(r.area) + ' м²')));
  const t = Object.values(app.world.rooms).reduce((a, r) => a + r.area, 0); b.append(h('div', { class: 'row' }, h('span', { class: 'g' }, 'Всего по полу'), h('span', { class: 'num' }, num(t) + ' м²')));
} };

// ---- высота глаз или разреза
tables.eye = { get title() { return app.rig.mode === 'walk' ? 'Высота глаз' : 'Высота разреза'; }, render(b) {
  const w = app.rig.mode === 'walk', L = w ? [[1.75, 'Высокий рост'], [1.6, 'Стоя'], [1.1, 'Сидя'], [1.0, 'Ребёнок 5 лет']] : [[app.world.top, 'Под потолком'], [1.6, 'Над мебелью'], [1.1, 'Как на плане'], [.5, 'По сиденьям']], cur = w ? app.rig.eye : app.rig.mode === 'plan' ? app.planCut ?? 1.1 : app.modelCut ?? app.world.top;
  for (const [v, n] of L) b.append(h('button', { class: 'row', type: 'button', 'aria-pressed': Math.abs(cur - v) < .02 ? 'true' : 'false', onclick: () => { if (w) app.setEye(v); else app.setCut(v); redraw('eye'); } }, h('span', { class: 'g' }, n), h('span', { class: 'num' }, w ? Math.round(v * 100) + ' см' : num(v, 2) + ' м')));
} };
