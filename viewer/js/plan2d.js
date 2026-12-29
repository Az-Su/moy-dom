// План чернилами: стены, проёмы, мебель. Один и тот же чертёж рисует загрузку и мини-план.
import { s } from './dom.js';
const P = p => p.map((r, i) => (i ? 'L' : 'M') + r.map(v => (v * 100).toFixed(1)).join(' ')).join('') + 'Z';

// створка двери: петля, конец закрытой, конец распахнутой и дуга между ними, м
export function leaf(o, D) {
  const [x0, y0, x1, y1] = o.rect.map(v => v / 1000), q = D.objects.find(q => q.door === o.id && q.pivot), h = { w: [1, 0], e: [-1, 0], s: [0, 1], n: [0, -1] }[o.hinge], t = { w: [-1, 0], e: [1, 0], s: [0, -1], n: [0, 1] }[o.into], along = h[0] ? x1 - x0 : y1 - y0;
  const w = q ? Math.max(q.dims[0], q.dims[1]) / 1000 : o.size ? o.size[0] / 1000 : along, g = (along - w) / 2, p = q ? q.pivot : [h[0] > 0 ? x0 + g : h[0] < 0 ? x1 - g : t[0] < 0 ? x0 : x1, h[1] > 0 ? y0 + g : h[1] < 0 ? y1 - g : t[1] < 0 ? y0 : y1];
  const at = k => { const a = k * Math.PI / 2; return [p[0] + (h[0] * Math.cos(a) + t[0] * Math.sin(a)) * w, p[1] + (h[1] * Math.cos(a) + t[1] * Math.sin(a)) * w]; }; return { p, open: at(1), arc: Array.from({ length: 17 }, (_, i) => at(i / 16)) };
}
export const swings = o => o.kind !== 'entry' && !!(o.hinge && o.into);      // входную показывает стрелка
function opening(o, D) {
  const [x0, y0, x1, y1] = o.rect.map(v => v / 10), up = y1 - y0 > x1 - x0, out = [], L = P => P.map((p, i) => (i ? 'L' : 'M') + p.map(v => (v * 100).toFixed(1)).join(' ')).join('');
  const run = k => up ? `M${x0 + (x1 - x0) * k} ${y0}V${y1}` : `M${x0} ${y0 + (y1 - y0) * k}H${x1}`; if (o.kind === 'window' || o.kind === 'balcony') out.push(['p-line', run(0) + run(1)], ['p-thin', run(.42) + run(.55)]);
  if (swings(o)) { const f = leaf(o, D); out.push(['p-line', L([f.p, f.open])], ['p-thin', L(f.arc)]); } return out;
}

export function drawPlan(D, contours, { small = false, margin = 12 } = {}) {
  const X = D.shell.map(p => p[0] / 10), Y = D.shell.map(p => p[1] / 10), x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y), g = s('g', { transform: 'scale(1,-1)' }), strokes = [];
  const root = s('svg', { viewBox: `${x0 - margin} ${-y1 - margin} ${x1 - x0 + 2 * margin} ${y1 - y0 + 2 * margin}` }, g), rooms = {};
  for (const r of D.rooms) g.append(rooms[r.id] = s('path', { class: 'p-room', d: P(r.poly.map(p => [p[0] / 1000, p[1] / 1000])) }));
  const add = (cls, d) => { const e = s('path', { class: cls, d, pathLength: 1 }); g.append(e); strokes.push(e); return e; }, cut = D.cuts.find(c => 1.1 > c.z[0] && 1.1 <= c.z[1]) || D.cuts[0];
  const L = [...(contours || [])].map(c => ({ c, o: D.objects[c[0]] })).filter(q => q.o && !q.o.variant && !['ceiling', 'wall', 'floor', 'emit'].includes(q.o.kind) && !/^(spots|track|door|win|sw-|socket|block-|led-)/.test(q.o.id)).sort((a, b) => a.c[1] - b.c[1]);
  for (const { c, o } of L) if (!small || Math.max(o.dims[0], o.dims[1]) > 420) add('p-item', c[2]);
  for (const p of cut.polys) add('p-wall', p.map(P).join('')).setAttribute('fill-rule', 'evenodd');
  for (const o of D.openings) for (const [c, d] of opening(o, D)) add(c, d);
  return { root, g, rooms, strokes, box: [x0, y0, x1, y1], margin, shell: D.shell };
}
