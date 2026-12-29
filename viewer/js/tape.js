// Рулетка: наводишь — лазер показывает расстояние до противоположной поверхности; два нажатия — размер между точками.
import * as T from '../vendor/three.js';
import { app } from './main.js';
import { h, num } from './dom.js';
import { cast, projector, pick } from './pick.js';
import { ink, tag, drop, dropAll } from './ink.js';

export const tape = { on: false, a: null, hover: null, dims: [] }; let id = 0;
const cm = v => v < 1 ? Math.round(v * 1000).toLocaleString('ru-RU') + ' мм' : num(v, 3) + ' м', V = p => new T.Vector3(...p);

function corners(o) { const [a, b] = o.box, L = []; for (const x of [a[0], b[0]]) for (const y of [a[1], b[1]]) for (const z of [a[2], b[2]]) L.push([x, y, z]); return L; }
function snap(hit, sx, sy) {                  // прилипаем к углам предмета, комнаты и проёмов
  const P = projector(app), r = app.world.roomAt(hit.p[0], hit.p[1]), C = hit.obj.kind === 'wall' || hit.obj.kind === 'floor' || hit.obj.kind === 'ceiling' ? [] : corners(hit.obj);
  if (r) for (const [x, y] of r.P) for (const z of [0, r.H]) C.push([x, y, z]);
  for (const o of app.D.openings) if (Math.hypot((o.rect[0] + o.rect[2]) / 2000 - hit.p[0], (o.rect[1] + o.rect[3]) / 2000 - hit.p[1]) < 3) for (const x of [o.rect[0], o.rect[2]]) for (const y of [o.rect[1], o.rect[3]]) for (const z of o.z) C.push([x / 1000, y / 1000, z / 1000]);
  let best = null, m = 13; for (const c of C) { if (V(c).distanceTo(V(hit.p)) > .5) continue; const q = P(c); if (!q) continue; const d = Math.hypot(q[0] - sx, q[1] - sy); if (d < m) { m = d; best = c; } } return best;
}
function laser(hit) { const n = V(hit.n), o = V(hit.p).addScaledVector(n, .004), q = cast(app, new T.Ray(o, n), 20, m => m.obj.kind === 'glass' || m.obj.kind === 'sheer'); return q ? { a: hit.p, b: q.p, d: q.dist + .004 } : null; }
function straight(a, b) { const d = b.map((v, i) => v - a[i]), L = Math.hypot(...d), k = d.map(Math.abs).indexOf(Math.max(...d.map(Math.abs))); if (L > .1 && Math.abs(d[k]) / L > .9985) { const q = [...a]; q[k] = b[k]; return q; } return b; }

export function aim(p) {
  if (!tape.on) return; const hit = p && pick(app, ...p); if (!hit) { tape.hover = null; drop('tape:live'); ink.refresh(); app.nudge(); return; } const s = snap(hit, ...p), q = s || hit.p;
  tape.hover = { p: q, snap: !!s, laser: tape.a ? null : laser({ ...hit, p: q }), b: tape.a ? straight(tape.a, q) : null }; const L = tape.hover.b ? { a: tape.a, b: tape.hover.b } : tape.hover.laser; if (L) label('tape:live', L.a, L.b, true); else drop('tape:live'); ink.refresh(); app.nudge();
}
function label(k, a, b, live) {
  const d = Math.hypot(...b.map((v, i) => v - a[i])), el = live ? h('div', { class: 'dim live' }, cm(d)) : h('button', { class: 'dim', type: 'button', title: 'Стереть размер', 'aria-label': `Размер ${cm(d)}, нажми, чтобы стереть`, onclick: () => { tape.dims = tape.dims.filter(q => q.k !== k); drop(k); app.nudge(); } }, cm(d)); tag(k, { el, mid: true, p: a.map((v, i) => (v + b[i]) / 2) });
}
export function click(p) { const hit = pick(app, ...p); if (!hit) return; const q = snap(hit, ...p) || hit.p; if (!tape.a) { tape.a = q; tape.la = laser({ ...hit, p: q }); if (tape.la) label('tape:live', tape.la.a, tape.la.b, true); tape.hover = { p: q }; app.hint(tape.la ? 'По лучу до противоположной поверхности — ' + cm(tape.la.d) + '. Нажми вторую точку или ту же ещё раз, чтобы оставить этот размер.' : 'Нажми вторую точку.'); }
  else { let b = straight(tape.a, q); if (V(b).distanceTo(V(tape.a)) < .03 && tape.la) b = tape.la.b; if (V(b).distanceTo(V(tape.a)) > .005) { const k = 'tape:' + ++id; tape.dims.push({ k, a: tape.a, b }); label(k, tape.a, b); } tape.a = tape.la = tape.hover = null; drop('tape:live'); app.hint('Размер остаётся на месте. Нажми на него, чтобы стереть.'); } ink.refresh(); app.nudge(); }
export function esc() { if (tape.a) { tape.a = tape.la = null; drop('tape:live'); ink.refresh(); app.nudge(); return true; } return false; }
export function stop() { tape.on = false; tape.a = tape.hover = tape.la = null; drop('tape:live'); ink.refresh(); app.nudge(); }
export function clear() { tape.dims = []; dropAll('tape:'); app.nudge(); }
ink.draw.push(b => {
  for (const q of tape.dims) b.dim('ink', q.a, q.b, true); const o = tape.hover; if (tape.a && tape.la && !(o && o.b)) b.dim('red', tape.la.a, tape.la.b, true); if (!o) return; if (o.b) b.dim('red', tape.a, o.b, true); else if (o.laser) b.dim('red', o.laser.a, o.laser.b, true);
  const c = b.P(o.p); if (c) { const k = o.snap ? 7 : 5; b.raw('red', o.snap ? `M${c[0] - k} ${c[1] - k}h${2 * k}v${2 * k}h${-2 * k}z` : `M${c[0] - k} ${c[1]}h${2 * k}M${c[0]} ${c[1] - k}v${2 * k}`); }
});
