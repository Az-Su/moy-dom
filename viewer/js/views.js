// Ракурсы проекта и сравнение: отпечаток рендера лежит поверх живого вида, черта сдвигается.
import { app } from './main.js';
import { $, h, clamp, phone, clock } from './dom.js';
import { tables, redraw, closeTable } from './stamp.js';
import { setHour, lamps, groupsOf } from './hours.js';
const D2R = Math.PI / 180; let idx = {}, cur = null, keep = null;
export const cmp = { get on() { return !!cur; } };

export async function viewsInit() { try { idx = await (await fetch(new URL('../data/stills/index.json', import.meta.url))).json(); } catch { idx = {}; } redraw('views'); }
const src = f => `data/stills/${f}`;

export function goView(v, fly = true) { stop(); app.setMode('walk'); app.view = v; app.rig.view(v, fly); app.input?.stop(); app.dirty(); redraw('views'); }
export function compare(v, kind) {
  const s = idx[v.id]?.[kind]; if (!s) return; if (!cur) keep = { hour: app.hour, auto: lamps.auto, on: JSON.parse(JSON.stringify(app.light.on)) }; else unmount(); app.setMode('walk'); app.view = v; app.rig.view(v, false); app.input?.stop();
  for (const r in app.light.on) for (const g in app.light.on[r]) app.light.on[r][g] = s.lamps === 'all' ? groupsOf(r).includes(g) ? 1 : 0 : s.lamps?.[r]?.[g] ?? 0; lamps.auto = false; setHour(s.hour);
  const im = new Image(); cur = { v, kind, s, x: .5, im }; im.onload = im.onerror = place; im.src = src(s.file); mount(); place(); redraw('views');
}
const asp = () => cur?.s.aspect || cur?.v.aspect || 1.6;      // пропорции рендера: у дизайнера кадры бывают разные
function frame() { const k = asp(), w = Math.min(app.vw, app.vh * k), H = w / k; return { w, H, x: (app.vw - w) / 2, y: (app.vh - H) / 2 }; }
let P, B;
function mount() {
  const box = $('#still'), c = cur; box.hidden = false; P = h('div', { class: 'print', role: 'img', 'aria-label': (c.kind === 'design' ? 'Рендер дизайнера: ' : 'Рендер: ') + c.v.name }); B = h('div', { class: 'bar', role: 'slider', tabindex: 0, 'aria-label': 'Граница: слева рендер, справа модель', 'aria-valuemin': 0, 'aria-valuemax': 100 }, h('span', { class: 'side sheet', style: { right: '30px', top: '76px', bottom: 'auto' } }, c.kind === 'design' ? 'Дизайнер' : 'Рендер'), h('span', { class: 'side sheet', style: { left: '30px', top: '76px', bottom: 'auto' } }, 'Модель'));
  let on = false; B.addEventListener('pointerdown', e => { on = true; B.setPointerCapture(e.pointerId); e.preventDefault(); }); B.addEventListener('pointermove', e => { if (on) { const f = frame(); c.x = clamp((e.clientX - f.x) / f.w, 0, 1); place(); } }); for (const n of ['pointerup', 'pointercancel']) B.addEventListener(n, () => { on = false; }); B.addEventListener('keydown', e => { const d = { ArrowLeft: -.04, ArrowRight: .04 }[e.key]; if (d) { c.x = clamp(c.x + d, 0, 1); place(); e.preventDefault(); } if (e.key === 'Escape') stop(); }); box.append(P, B);
}
function unmount() { P?.remove(); B?.remove(); P = B = null; if (!$('#still').children.length) $('#still').hidden = true; }
function place() {
  if (!cur || !P) return; const f = frame(), w = app.rig.walk, v = cur.v, q = app.rig.shot(v), T = Math.tan(v.fov * D2R / 2) / asp() * app.vh / f.H;
  Object.assign(w, { x: q.x, y: q.y, z: q.z, yaw: q.yaw, gate: q.gate, pitch: 0, fov: 2 * Math.atan(T) / D2R, shift: q.up / T }); app.rig.route = null; app.dirty();
  P.style.cssText = `left:${f.x}px;top:${f.y}px;width:${f.w}px;height:${f.H}px;clip-path:inset(0 ${((1 - cur.x) * 100).toFixed(2)}% 0 0);background-image:url(${src(cur.s.file)});opacity:${cur.im.complete ? 1 : 0}`; B.style.left = f.x + f.w * cur.x + 'px'; B.style.top = f.y + 'px'; B.style.bottom = 'auto'; B.style.height = f.H + 'px'; B.setAttribute('aria-valuenow', Math.round(cur.x * 100));
}
export function stop() { if (!cur) return; unmount(); const v = cur.v; cur = null; if (keep) { Object.assign(app.light.on, keep.on); lamps.auto = keep.auto; setHour(keep.hour); keep = null; } if (app.view === v && !app.rig.route) app.rig.view(v, false); app.dirty(); redraw('views'); }
app.listen('size', place);

// Кулисы. Камера дизайнера стоит за стеной комнаты, и на широком экране по бокам видно то, что за комнатой. Закрываем листом ровно по её стены
const mats = $('#mats').children; let was = '';
function walls(g) {
  const n = g.n, r = [n[1], -n[0]], solid = (x, y) => { let h = 0; for (const o of app.D.objects) { if (o.variant || o.kind === 'floor' || o.kind === 'ceiling' || /curtain|blinds|plant/.test(o.id)) continue; const [p, q] = o.box; if (x > p[0] && x < q[0] && y > p[1] && y < q[1]) h += q[2] - p[2]; } return h > 1.3; };      // срез идёт по толще шкафа или короба: внутри черно
  const go = k => { let t = 0; for (; t < 12; t += .02) { const x = g.q[0] + n[0] * .02 + r[0] * k * (t + .02), y = g.q[1] + n[1] * .02 + r[1] * k * (t + .02); if (app.world.roomAt(x, y, 0)?.id !== g.room || solid(x, y)) break; } return [g.q[0] + r[0] * k * t, g.q[1] + r[1] * k * t]; };
  return [go(-1), go(1)];
}
app.listen('frame', () => {
  const w = app.rig.walk, g = app.rig.mode === 'walk' && !app.rig.tr ? w.gate : null; let L = 0, R = app.vw;
  if (g) {
    const s = Math.sin(w.yaw), c = Math.cos(w.yaw), f = app.vh / 2 / Math.tan(w.fov * D2R / 2), X = (g.e ||= walls(g)).map(p => { const x = p[0] - w.x, y = p[1] - w.y, d = x * s + y * c; return d > .02 ? app.vw / 2 + (x * c - y * s) / d * f : null; });
    if (X[0] != null) L = clamp(X[0], 0, app.vw / 2); if (X[1] != null) R = clamp(X[1], app.vw / 2, app.vw);
  }
  const k = `${L.toFixed(1)} ${R.toFixed(1)}`; if (k === was) return; was = k; const on = [L > 1, R < app.vw - 1];
  mats[0].style.transform = `translateX(${(L - app.vw).toFixed(1)}px)`; mats[1].style.transform = `translateX(${R.toFixed(1)}px)`; on.forEach((v, i) => { mats[i].style.visibility = v ? 'visible' : 'hidden'; });
});

tables.views = { title: 'Ракурсы', close: stop, render(b) {
  const v = app.view, s = v && idx[v.id]; if (s) b.append(h('div', { class: 'cap' }, 'Сравнить с рендером: ' + v.name.toLowerCase()), h('div', { class: 'btns' }, Object.entries(s).map(([k, q]) => h('button', { class: 'btn', type: 'button', 'aria-pressed': cur?.v === v && cur.kind === k ? 'true' : 'false', onclick: () => cur?.v === v && cur.kind === k ? stop() : compare(v, k) }, q.name || (k === 'day' ? 'День, ' : 'Вечер, ') + clock(q.hour))), cur ? h('button', { class: 'btn', type: 'button', onclick: stop }, 'Убрать рендер') : null));
  b.append(h('div', { class: 'shots' }, app.D.views.map((v, i) => { const s = idx[v.id], th = s && (s.design || s.day || s.evening); return h('button', { type: 'button', 'aria-pressed': app.view === v && app.rig.mode === 'walk' ? 'true' : 'false', onclick: () => { goView(v); if (phone()) closeTable(); } }, h('span', { class: 'pic', style: th ? { backgroundImage: `url(${src(th.thumb)})`, ...(th.cell ? { backgroundSize: `${th.cell[2] * 100}% ${th.cell[3] * 100}%`, backgroundPosition: `${th.cell[0] / (th.cell[2] - 1) * 100}% ${th.cell[1] / (th.cell[3] - 1) * 100}%` } : {}) } : null }), h('b', null, v.name, h('i', null, String(i + 1)))); })));
  b.append(h('p', { class: 'note' }, 'Слева от черты рендер дизайнера, справа живая модель с той же точки. Камеры в проекте стоят за стенами комнат; потяни картинку, и окажешься внутри.'));
} };
