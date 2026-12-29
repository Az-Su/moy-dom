// Выноска: нажал на предмет — полка с названием, размерами и действиями.
import { app } from './main.js';
import { h, mm, num, phone, $ } from './dom.js';
import { ink, tag, drop } from './ink.js';
import { projector } from './pick.js';
import { groupsOf, lampBtn, toggle } from './hours.js';
import { add } from './notes.js';
let cur = null;

const matName = k => app.D.materials[k]?.name;
export function facts(o) {
  const M = [...new Set(o.mats.map(matName))].filter(n => n && !['Тень', o.name, 'Обложка', 'Светильник', 'Плафон', 'Лента'].includes(n)).slice(0, 4), src = app.D.src.find(q => q.id === o.id.split('.')[0]), d = o.dims.filter(v => v > 0), r = app.world.rooms[o.room]; let size = d.length === 3 ? d.map(mm).join(' × ') + ' мм' : d.map(mm).join(' × ') + ' мм', name = o.name;
  if (o.kind === 'wall' && /\.wall\./.test(o.id)) { name = 'Стена, ' + r.name.toLowerCase(); size = `${num(Math.max(o.dims[0], o.dims[1]) / 1000, 2)} × ${num(r.H, 2)} м`; } if (o.kind === 'ceiling') { name = 'Потолок, ' + r.name.toLowerCase(); size = `высота ${num(r.H, 2)} м`; } if (o.kind === 'floor') { name = 'Пол, ' + r.name.toLowerCase(); size = num(/floor-\d/.test(o.id) ? o.dims[0] * o.dims[1] / 1e6 : r.area) + ' м²'; if (/floor-\d/.test(o.id)) name = o.name; }
  const q = app.D.openings.find(q => q.id === (o.door || o.id.split('.')[0]) && q.kind !== 'portal'), g = q?.rough || q;       // двери и окна заказывают по полотну и проёму, а не по габариту с ручкой
  if (q) size = [q.size && `полотно ${mm(q.size[0])} × ${mm(q.size[1])}`, `проём ${mm(Math.max(g.rect[2] - g.rect[0], g.rect[3] - g.rect[1]))} × ${mm(g.z[1] - g.z[0])} мм`].filter(Boolean).join(', ').replace(/^./, c => c.toUpperCase());
  const w = app.finish?.wall(o.room); if (w && o.mats.includes('paint.beige') && o.kind !== 'ceiling') M.splice(0, M.length, 'Примерка: ' + w.name.toLowerCase() + ' ' + w.hex); return { name, size, mats: M, note: src?.note };
}
// карточка встаёт рядом с предметом, а не поверх него: справа, слева, сверху или снизу, где есть место
function beside(o, p, el, [l, t, r, b]) {
  const P = projector(app), [lo, hi] = o.box, c = []; for (let i = 0; i < 8; i++) c.push(P([i & 1 ? hi[0] : lo[0], i & 2 ? hi[1] : lo[1], i & 4 ? hi[2] : lo[2]])); const a = P(p); if (!a || c.some(q => !q)) return [54, -96];
  const x0 = Math.min(...c.map(q => q[0])), x1 = Math.max(...c.map(q => q[0])), y0 = Math.min(...c.map(q => q[1])), y1 = Math.max(...c.map(q => q[1])), w = el.offsetWidth, H = el.offsetHeight, g = 22, k = (v, m, M) => Math.max(m, Math.min(M, v)), y = k(a[1] - 34, t, b - H), x = k(a[0] - w / 2, l, r - w);
  const q = x1 + g + w <= r ? [x1 + g, y] : x0 - g - w >= l ? [x0 - g - w, y] : y0 - g - H >= t ? [x, y0 - g - H] : y1 + g + H <= b ? [x, y1 + g] : null; return q ? [q[0] - a[0], q[1] - a[1]] : [54, -96];
}
export function close() { if (!cur) return false; cur = null; drop('call'); app.R.sel = null; ink.refresh(); app.dirty(); return true; }
export function call(hit) {
  close(); const o = hit.obj, f = facts(o), sw = o.switch ? o.switch.split(',') : null, g = !sw && (o.group || app.D.materials[o.mats[0]]?.group), acts = [];
  if (g && groupsOf(o.room).includes(g)) { const b = h('button', { class: 'btn', type: 'button', onclick: () => { toggle(o.room, g); b.textContent = app.light.on[o.room][g] ? 'Выключить' : 'Включить'; } }, app.light.on[o.room][g] ? 'Выключить' : 'Включить'); acts.push(b); }
  const door = o.door && app.world.doors.find(d => d.id === o.door); if (door) { const b = h('button', { class: 'btn', type: 'button', onclick: () => { door.pin = !door.to; b.textContent = door.pin ? 'Закрыть' : 'Открыть'; app.dirty(); } }, door.to ? 'Закрыть' : 'Открыть'); acts.push(b); }
  acts.push(h('button', { class: 'btn red', type: 'button', onclick: () => { close(); add(hit); } }, 'Правка')); if (o.kind === 'item' && !sw) acts.push(h('button', { class: 'btn', type: 'button', onclick: () => { close(); app.go.object(o.id); } }, 'Подойти'));
  const rm = o.ctl || o.room, keys = sw && h('div', { class: 'acts' }, sw.filter((k, i) => sw.indexOf(k) === i && app.D.groups.some(g => g.id === k)).map(k => { const b = lampBtn(rm, k); b.addEventListener('click', () => b.setAttribute('aria-pressed', app.light.on[rm][k] ? 'true' : 'false')); return b; }));
  const el = h('div', { class: 'call sheet', role: 'dialog', 'aria-label': f.name }, h('div', { class: 'shelf' }, f.name), h('div', { class: 'under' }, sw ? `Клавиш: ${sw.length}` : f.size, f.mats.length && !sw ? h('div', null, f.mats.map((m, i) => i ? m[0].toLowerCase() + m.slice(1) : m).join('; ')) : null, f.note ? h('div', { style: { color: 'var(--soft)' } }, f.note) : null), keys, h('div', { class: 'acts' }, acts));
  const keep = () => { const ph = phone(), st = $('#stamp').getBoundingClientRect(); return ph ? [8, 62, app.vw - 8, st.top - 8] : [130, 72, st.left - 12, app.vh - 90]; };
  cur = { p: hit.p, el }; cur.tag = tag('call', { el, p: hit.p, dx: 54, dy: -96, keep }); [cur.tag.dx, cur.tag.dy] = beside(o, hit.p, el, keep());
  app.R.sel = (o.kind === 'wall' && /\.wall\./.test(o.id)) || o.kind === 'ceiling' ? null : siblings(o); app.dirty();
}
const siblings = o => { const b = o.id.split('.')[0]; return app.world.rooms[b] ? o.meshes : app.world.meshes.filter(m => m.visible && (m.obj === o || (m.obj.id.split('.')[0] === b && !/^(curtains|led)/.test(b)))); };
ink.draw.push(b => { if (!cur) return; const p = b.P(cur.p), t = cur.tag; if (!p || t.x == null) return; const w = cur.el.offsetWidth, y = t.y + 34, x = p[0] < t.x + w / 2 ? t.x : t.x + w, d = `M${p[0].toFixed(1)} ${p[1].toFixed(1)}L${x.toFixed(1)} ${y.toFixed(1)}`; b.raw('halo', d); b.raw('ink', d); b.raw('ink', `M${p[0] - 2.5} ${p[1]}a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0`); });
