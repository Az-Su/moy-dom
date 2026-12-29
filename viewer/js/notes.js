// Правки: метка в точке комнаты и текст. Хранятся в базе страницы, чтобы Клод мог их прочитать; без базы — в браузере.
import { app } from './main.js';
import { h, s, store, phone, num, clock } from './dom.js';
import { ink, tag, drop, dropAll, veil } from './ink.js';
import { tables, openTable, closeTable, redraw, notesCell, ui } from './stamp.js';

export const notes = { list: [], db: null, tried: false, sel: null };
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6), sorted = () => [...notes.list].sort((a, b) => a.n - b.n), queue = new Map();
const openN = () => notes.list.filter(n => n.status !== 'done').length;

const typing = () => !!notes.edit && document.activeElement?.matches?.('#body textarea');
function changed(quiet) { notesCell(openN(), notes.list.length); pins(); if (!(quiet && typing())) redraw('notes'); app.dirty(); app.emit('notes'); }      // ответ базы не выбивает из-под рук поле, в котором пишут
function local() { store.set('notes', notes.list); }
// черновик переживает перезагрузку страницы, пока правку не сохранили
const keep = n => store.set('draft', n ? { ...clean(n), fresh: !!n.fresh } : null);
function resume() {
  const d = store.get('draft', null); if (!d?.text || notes.edit) return; let n = notes.list.find(q => q.id === d.id);
  if (n) n.text = d.text; else { n = { ...d, fresh: true, n: Math.max(0, ...notes.list.map(q => q.n)) + 1 }; notes.list.push(n); } edit(n);
}
async function push(n) {                    // по одному сохранению на метку за раз, последняя правка побеждает
  if (!notes.db) return local(); const run = async () => { const { id, ...d } = n; await notes.db.doc('notes/' + id).set(d); }; const p = (queue.get(n.id) || Promise.resolve()).then(run); queue.set(n.id, p.catch(() => {}));
  try { await p; notes.err = null; } catch (e) { notes.err = 'Не сохранилось в базе. Правка осталась в этом браузере.'; local(); redraw('notes'); }
}
async function wipe(n) { notes.list = notes.list.filter(q => q !== n); changed(); if (notes.db) { try { await notes.db.doc('notes/' + n.id).delete(); } catch { notes.err = 'Не удалилось из базы, попробуй ещё раз.'; notes.list.push(n); changed(); } } else local(); }

export async function connect() {
  notes.list = store.get('notes', []); changed(); let db = null; try { db = await window.claude?.use?.('db'); } catch { /* базы нет */ } notes.tried = true; if (!db) { redraw('notes'); return resume(); }
  const old = notes.list; let first = true, back = false;
  db.collection('notes').onSnapshot(q => {
    const got = q.docs.map(d => ({ id: d.id, ...d.data() })); if (first && !q.metadata?.fromCache) { first = false; notes.db = db; const ids = new Set(got.map(n => n.id)); for (const n of old) if (!ids.has(n.id)) { got.push(n); push(n); } store.set('notes', []); }
    if (!first) { const ed = notes.edit; notes.list = got.map(n => ed && ed.id === n.id ? ed : n); if (ed && !got.some(n => n.id === ed.id)) notes.list.push(ed); changed(true); if (!back) { back = true; resume(); } }
  }, () => { notes.err = 'База правок не отвечает. Пока сохраняю в браузере.'; redraw('notes'); });
}

const TRI = 'M18 2L34 31H2Z';
function pins() {
  dropAll('pin:'); for (const n of notes.list) { const el = h('button', { class: 'pin' + (n.status === 'done' ? ' done' : '') + (notes.sel === n.id ? ' on' : ''), type: 'button', 'aria-label': `Правка ${n.n}: ${n.text || 'без текста'}`, onclick: () => show(n) }, s('svg', { viewBox: '0 0 36 34' }, s('path', { d: TRI }), s('text', { x: 18, y: 27 }, String(n.n)))); n.tag = tag('pin:' + n.id, { el, p: n.point, obj: n.object?.id, hide: () => app.rig.mode !== 'walk' && n.point[2] > app.cut + .02 }); }
  wait = 6;
}
let wait = 0; app.listen('tick', () => { if (!notes.list.length || app.rig.mode !== 'walk') return; if (app.still === 0) wait = 6; else if (wait > 0 && --wait === 0) veil(notes.list.map(n => n.tag).filter(Boolean)); });

export function add(hit) {
  const w = app.rig.walk, n = { id: uid(), n: Math.max(0, ...notes.list.map(q => q.n)) + 1, text: '', status: 'open', created: new Date().toISOString(), room: app.world.roomAt(hit.p[0], hit.p[1])?.id || app.room.id, object: { id: hit.obj.id, name: hit.obj.name }, point: hit.p.map(v => +v.toFixed(3)), normal: hit.n.map(v => +v.toFixed(2)), view: { mode: app.rig.mode, x: +w.x.toFixed(3), y: +w.y.toFixed(3), z: +w.z.toFixed(3), yaw: +w.yaw.toFixed(4), pitch: +w.pitch.toFixed(4), fov: +w.fov.toFixed(1), shift: +w.shift.toFixed(3), ...(app.view ? { id: app.view.id } : {}), ...(w.gate ? { gate: { q: w.gate.q, n: w.gate.n, room: w.gate.room } } : {}) }, hour: +app.hour.toFixed(2), finish: app.finish?.state?.() || null };
  n.fresh = true; notes.list.push(n); edit(n);
}
const clean = n => { const { tag, fresh, ...d } = n; return d; };
function edit(n) { notes.sel = n.id; notes.edit = n; changed(); if (ui.open !== 'notes') openTable('notes'); else redraw('notes'); }
function show(n) { notes.sel = n.id; notes.edit = null; pins(); if (ui.open !== 'notes') openTable('notes'); else redraw('notes'); document.getElementById('n-' + n.id)?.scrollIntoView({ block: 'nearest' }); }
export function visit(n) { notes.sel = n.id; pins(); app.go.pose(n.view, n.point); if (phone()) closeTable(); else redraw('notes'); }
const place = n => `${app.world.rooms[n.room]?.name || ''}, ${(n.object?.name || '').toLowerCase()}`;

export function brief() {
  return ['Правки по квартире:', ...sorted().filter(n => n.status !== 'done').map(n => `${n.n}. ${place(n)}: ${n.text || 'без текста'} [${n.object?.id}, точка ${n.point.map(v => num(v, 2)).join('; ')} м]`)].join('\n');
}

tables.notes = { title: 'Правки', close() { const e = notes.edit; if (e) finish(e); notes.sel = null; pins(); }, render(b) {
  const L = sorted(), err = notes.err && h('p', { class: 'note', style: { color: 'var(--red)' } }, notes.err); if (err) b.append(err);
  if (!L.length) b.append(h('p', { class: 'note', style: { fontSize: '15px', color: 'inherit' } }, 'Возьми красный карандаш и нажми на то, что нужно поменять: мебель, стену, розетку, лампу. Напиши, что не так, — остальное сделает Клод.'));
  for (const n of L) {
    const ed = notes.edit === n, top = h('div', { style: { display: 'flex', gap: '10px', alignItems: 'baseline' } }, h('b', { class: 'num', style: { color: n.status === 'done' ? 'var(--blue)' : 'var(--red)', fontWeight: 400, fontSize: '21px' } }, String(n.n)), h('span', { class: 'g' }, h('small', { style: { display: 'block' } }, place(n) + (n.status === 'done' ? ', внесена' : '')), ed ? null : n.text || 'Без текста'));
    const row = h(ed ? 'div' : 'button', { class: 'row', id: 'n-' + n.id, type: ed ? null : 'button', 'aria-current': notes.sel === n.id ? 'true' : null, style: { display: 'block' }, onclick: ed ? null : () => visit(n) }, top, n.reply ? h('small', { style: { display: 'block', marginTop: '4px', color: 'var(--blue)' } }, 'Клод: ' + n.reply) : null);
    if (ed) { const ta = h('textarea', { 'aria-label': 'Что поменять', placeholder: 'Например: консоль короче на 40 см и без ручек', maxlength: 2000, onkeydown: e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) finish(n); if (e.key === 'Escape') { e.stopPropagation(); finish(n); } }, oninput: () => { n.text = ta.value; keep(n); } }); ta.value = n.text; ta.style.marginTop = '8px'; row.append(ta, h('div', { class: 'btns', style: { padding: '8px 0 4px' } }, h('button', { class: 'btn main', type: 'button', onclick: () => finish(n) }, 'Сохранить'), h('button', { class: 'btn', type: 'button', onclick: () => { notes.edit = null; keep(null); if (n.fresh) { notes.list = notes.list.filter(q => q !== n); changed(); } else wipe(n); } }, n.fresh ? 'Отменить' : 'Удалить'))); setTimeout(() => ta.isConnected && ta.focus({ preventScroll: phone() }), 60); }
    b.append(row); if (!ed && notes.sel === n.id) b.append(h('div', { class: 'btns' }, h('button', { class: 'btn', type: 'button', onclick: () => edit(n) }, 'Изменить'), h('button', { class: 'btn', type: 'button', onclick: () => { n.status = n.status === 'done' ? 'open' : 'done'; push(clean(n)); changed(); } }, n.status === 'done' ? 'Вернуть в работу' : 'Готово'), h('button', { class: 'btn', type: 'button', onclick: () => wipe(n) }, 'Удалить')));
  }
  if (openN()) { const c = h('button', { class: 'btn main', type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(brief()); c.textContent = 'Скопировано'; } catch { t.hidden = false; t.value = brief(); t.select(); } setTimeout(() => { c.textContent = 'Скопировать для Клода'; }, 2400); } }, 'Скопировать для Клода'), t = h('textarea', { hidden: true, readonly: true, 'aria-label': 'Текст правок', style: { marginTop: '8px' } }); b.append(h('div', { class: 'btns' }, c, t)); }
  if (L.length) b.append(h('p', { class: 'note', style: { paddingTop: 0 } }, notes.db ? 'Правки лежат в базе этой страницы. Напиши Клоду в чат «внеси правки» — он прочитает их сам.' : notes.tried ? 'Правки хранятся в этом браузере. Скопируй их и вставь Клоду в чат.' : 'Подключаю базу правок…'));
} };
function finish(n) { notes.edit = null; keep(null); n.text = n.text.trim(); if (!n.text) { if (n.fresh) notes.list = notes.list.filter(q => q !== n); changed(); return; } delete n.fresh; push(clean(n)); changed(); }

app.listen('mode', pins);
