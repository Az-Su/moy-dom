// Тушь поверх вида: размерные линии, выноски, следы. Всё задано точками квартиры и пересчитывается вслед за камерой.
import { app } from './main.js';
import { projector, hidden } from './pick.js';
import { $, h, s } from './dom.js';

const root = $('#ink'), tags = $('#tags'), layers = {}, tagSet = new Map(); let sig = '', force = true;
for (const k of ['halo', 'ink', 'red', 'step', 'fill']) root.append(layers[k] = s('path', { class: 'l-' + k }));
export const ink = { draw: [], refresh() { force = true; } };      // draw: функции (кисть) => void

class Brush {
  constructor(P) { this.P = P; this.d = { ink: [], red: [], halo: [], step: [], fill: [] }; }
  raw(l, d) { this.d[l].push(d); }
  line(l, a, b, halo) { const p = this.P(a), q = this.P(b); if (!p || !q) return null; const d = `M${p[0].toFixed(1)} ${p[1].toFixed(1)}L${q[0].toFixed(1)} ${q[1].toFixed(1)}`; this.d[l].push(d); if (halo) this.d.halo.push(d); return [p, q]; }
  poly(l, pts, close) { const q = pts.map(p => this.P(p)); if (q.some(p => !p)) return null; this.d[l].push(q.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('') + (close ? 'Z' : '')); return q; }
  // размерная линия с засечками под 45°
  dim(l, a, b, halo) { const q = this.line(l, a, b, halo); if (!q) return null; const [p, r] = q, L = Math.hypot(r[0] - p[0], r[1] - p[1]); if (L > 3) { const ux = (r[0] - p[0]) / L, uy = (r[1] - p[1]) / L, k = 6, tx = (ux - uy) * k * .72, ty = (uy + ux) * k * .72; for (const e of q) { const d = `M${(e[0] - tx).toFixed(1)} ${(e[1] - ty).toFixed(1)}l${(2 * tx).toFixed(1)} ${(2 * ty).toFixed(1)}`; this.d[l].push(d); if (halo) this.d.halo.push(d); } } return q; }
}

// метка, привязанная к точке: {el, p:[x,y,z] | at: P => [x,y], dx, dy, hide}
export function tag(id, o) { drop(id); tagSet.set(id, o); o.el.style.visibility = 'hidden'; tags.append(o.el); force = true; return o; }
export function drop(id) { const o = tagSet.get(id); if (o) { o.el.remove(); tagSet.delete(id); force = true; } }
export const dropAll = pre => { for (const k of [...tagSet.keys()]) if (k.startsWith(pre)) drop(k); };

app.listen('frame', () => {
  const m = app.rig.cam.matrixWorld.elements, e = app.rig.cam.projectionMatrix.elements, k = [m[0], m[1], m[2], m[12], m[13], m[14], e[0], e[5], e[8], e[9], app.vw, app.vh].map(v => v.toFixed(4)).join() + app.rig.mode + !!app.rig.tr; if (k === sig && !force) return; const cam = k !== sig; sig = k; force = false;
  const P = projector(app), b = new Brush(P);
  for (const o of tagSet.values()) { const q = o.at ? o.at(P) : P(o.p), on = q && !(o.hide && o.hide()) && q[0] > -200 && q[0] < app.vw + 200 && q[1] > -200 && q[1] < app.vh + 200; o.el.style.visibility = on ? '' : 'hidden'; if (on) { let x = q[0] + (o.dx || 0), y = q[1] + (o.dy || 0); if (o.keep) { const w = o.el.offsetWidth, H = o.el.offsetHeight, [l, t, r, bt] = o.keep(); x = Math.max(l, Math.min(r - w, x)); y = Math.max(t, Math.min(bt - H, y)); } o.x = x; o.y = y; o.s = q; o.el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)` + (o.mid ? ' translate(-50%,-50%)' : ''); } }
  for (const f of ink.draw) f(b, cam); for (const l in layers) layers[l].setAttribute('d', b.d[l].join(''));
});
export function veil(list) { for (const o of list) o.el.classList.toggle('far', hidden(app, o.p, o.obj)); }     // метки за стеной бледнеют
export { h };
