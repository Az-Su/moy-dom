// План и макет: размеры, названия помещений, стрелка севера.
import { app } from './main.js';
import { h, s, num, $, mm } from './dom.js';
import { ink, tag, dropAll } from './ink.js';
import { leaf, swings } from './plan2d.js';
let dims = [], arcs = [], names = [], north, entry;
const flip = () => app.rig.turned(), across = d => (d.n === 'x') !== flip();          // лежит ли размер на экране поперёк
const Z = () => app.planCut ?? 1.1, small = () => app.vw < 700 || app.vh <= 520, px = () => app.vh / (app.rig.plan.size * app.rig.frame('plan')), rows = () => small() ? dims.filter(d => d.row) : dims;

// вдоль каждой наружной стены: ближе к ней ширина окон, дальше комнаты в чистоте
function around() {
  const S = app.D.shell.map(p => [p[0] / 1000, p[1] / 1000]), next = i => S[(i + 1) % S.length], area = S.reduce((v, a, i) => v + a[0] * next(i)[1] - a[1] * next(i)[0], 0);
  S.forEach((a, i) => {
    const b = next(i), k = Math.abs(a[1] - b[1]) < .01 ? 0 : 1, n = k ? 'y' : 'x', at = a[1 - k], lo = Math.min(a[k], b[k]), hi = Math.max(a[k], b[k]), s = Math.sign((k ? b[1] - a[1] : a[0] - b[0]) * area); let win = false;
    for (const o of app.D.openings) {
      const q = o.rect.map(v => v / 1000), u = [q[k], q[k + 2]]; if (Math.abs((s > 0 ? q[3 - k] : q[1 - k]) - at) > .05 || u[0] < lo - .01 || u[1] > hi + .01) continue;
      if (o.kind === 'window') { dims.push({ u, n, s, at, from: at, row: 0 }); win = true; }
      if (o.kind === 'entry') { const m = (u[0] + u[1]) / 2, t = (e, v) => k ? [v, e] : [e, v]; entry = [t(m, at - s * .28), t(m - .15, at - s * .02), t(m + .15, at - s * .02)]; }      // стрелка входа в толще стены
    }
    for (const r of Object.values(app.world.rooms)) {
      let u0 = 1e9, u1 = -1e9, from = at; r.P.forEach((p, j) => { const q = r.P[(j + 1) % r.P.length], d = (at - p[1 - k]) * s; if (Math.abs(p[1 - k] - q[1 - k]) > .01 || d < -.01 || d > .45) return; const l = Math.min(p[k], q[k]), m = Math.max(p[k], q[k]); if (Math.min(m, hi) - Math.max(l, lo) < .05) return; u0 = Math.min(u0, l); u1 = Math.max(u1, m); from = p[1 - k]; });
      if (u1 - u0 > .4 && u0 > lo - .2 && u1 < hi + .2) dims.push({ u: [u0, u1], n, s, at, from, row: 1, win });      // комната за углом дома этой стене не принадлежит
    }
  });
}
export function planInit() {
  around(); for (const o of app.D.openings) if (swings(o)) arcs.push(leaf(o, app.D).arc);
  $('#tags').before(north = h('div', { id: 'north', 'aria-hidden': 'true' }, s('svg', { viewBox: '-30 -34 60 68' }, s('circle', { r: 19, class: 'p-line' }), s('path', { d: 'M0 -27L7 14L0 9L-7 14Z', fill: 'var(--ink)' }), s('text', { y: -29, 'text-anchor': 'middle', style: 'font:17px var(--osi);fill:var(--ink)' }, ''))));
  app.listen('mode', place); place();
}
// концы размерной линии: отступ от стены не меньше высоты цифр, если они стоят между линией и стеной
function ends(d) { const k = px(), g = d.at + d.s * (Math.max(.36, ((flip() ? d.s > 0 : (d.n === 'x') === (d.s < 0)) ? 27 : 13) / k) + (d.row && d.win && !small() ? 26 / k : 0)); return d.u.map(v => d.n === 'x' ? [v, g] : [g, v]); }
// место для подписи: целиком в комнате, не поверх чужой подписи и там, где под ней меньше всего мебели
function free(r, w, t, busy) {
  const L = app.D.objects.filter(o => o.room === r.id && o.kind === 'item' && o.box[0][2] < 1.05 && o.box[1][2] > .12 && !/rug|led|spots|sw-|socket/.test(o.id)).map(o => [o.box[0][0], o.box[0][1], o.box[1][0], o.box[1][1], 1]).concat(busy.map(b => [...b, 4])), cx = (r.x0 + r.x1) / 2, cy = (r.y0 + r.y1) / 2; let b = [cx, cy, 1e9];
  for (let y = r.y0 + .3; y < r.y1 - .25; y += .1) for (let x = r.x0 + .3; x < r.x1 - .25; x += .1) {
    let q = Math.hypot(x - cx, y - cy) * .1; for (let i = -2; i < 3; i++) for (const j of [-.5, 0, .5]) { const g = app.world.roomAt(x + i / 4 * w, y + j * t, .001); if (g !== r) q += g ? .7 : 1.2; }          // выйти к соседям лучше, чем на размерную линию
    for (const o of L) q += o[4] * Math.max(0, Math.min(o[2], x + w / 2) - Math.max(o[0], x - w / 2)) * Math.max(0, Math.min(o[3], y + t / 2) - Math.max(o[1], y - t / 2)); if (q < b[2]) b = [x, y, q];
  } return b;
}
function place() {
  dropAll('plan:'); names = []; const m = app.rig.mode; if (m === 'walk') return; const plan = m === 'plan', sm = small() || !plan, k = px(), F = sm ? 14 : 19, busy = [], len = (q, f = F) => q.length * f * .5 + (sm ? 8 : 18);
  for (const r of Object.values(app.world.rooms).sort((a, b) => a.area - b.area)) {
    const area = plan && !(small() && r.area < 12) ? num(r.area) + ' м²' : '', W = r.name.split(' '), two = W.length > 1 ? [W.slice(0, W.length - (W.length > 2 ? 2 : 1)).join(' '), W.slice(W.length > 2 ? -2 : -1).join(' ')] : null; let best = null;
    for (const lines of two ? [[r.name], two] : [[r.name]]) { const w = Math.max(...lines.map(q => len(q)), len(area, F * .84)) / k, t = (lines.length * F * 1.15 + (area ? F : 0) + (sm ? 5 : 11)) / k, p = plan ? free(r, ...(flip() ? [t, w] : [w, t]), busy) : [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, lines.length > 1 ? 0 : 1]; if (!best || p[2] < best.p[2] - .05) best = { lines, p, w, t }; }
    const at = best.p, [bw, bt] = flip() ? [best.t, best.w] : [best.w, best.t]; busy.push([at[0] - bw / 2, at[1] - bt / 2, at[0] + bw / 2, at[1] + bt / 2]);
    names.unshift(tag('plan:r' + r.id, { el: h('button', { type: 'button', class: 'rname' + (sm ? ' small' : ''), 'aria-label': 'Зайти: ' + r.name, onclick: () => app.go.room(r.id) }, h('span', { style: { whiteSpace: 'nowrap' } }, best.lines.map((q, i) => i ? [h('br'), q] : q), area ? h('i', null, area) : null)), mid: true, get p() { return [at[0], at[1], plan ? Z() : Math.min(app.modelCut ?? app.world.top, app.world.top)]; }, hide: () => !!app.rig.tr || m !== app.rig.mode }));
  }
  if (plan) rows().forEach((d, i) => { const L = d.u[1] - d.u[0]; tag('plan:d' + i, { el: h('div', { class: 'dim still', style: { fontSize: small() ? '15px' : '18px', transformOrigin: '50% 50%' } }, h('span', { style: { display: 'block', transform: across(d) ? null : 'rotate(-90deg)' } }, mm(L * 1000))), mid: true, get p() { const [a, b] = ends(d); return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Z()]; }, dx: across(d) ? 0 : -11, dy: across(d) ? -11 : 0, hide: () => !!app.rig.tr }); });
}
ink.draw.push(b => {
  const m = app.rig?.mode; if (north) { north.style.opacity = m && m !== 'walk' ? 1 : 0; north.firstChild.style.transform = `rotate(${(-(m === 'walk' ? 0 : app.rig[m].az) * 180 / Math.PI - app.D.site.north).toFixed(1)}deg)`; }
  if (m !== 'walk' && !app.rig.tr) { const K = []; for (const o of names) { const e = o.el.firstChild, w = (o.w ||= e.offsetWidth) / 2 - 2, t = (o.t ||= e.offsetHeight) / 2 - 2, on = !K.some(q => Math.abs(q.x - o.x) < q.w + w && Math.abs(q.y - o.y) < q.t + t); if (on) K.push({ x: o.x, y: o.y, w, t }); if (o.on !== on) { o.on = on; o.el.classList.toggle('off', !on); } } }          // подписи не налезают: маленькая комната уступает большой, ближе — появится
  if (m !== 'plan' || app.rig.tr) return; const z = Z(); if (entry) b.poly('fill', entry.map(p => [...p, z]), true); for (const P of arcs) b.poly('ink', P.map(p => [...p, z]));
  for (const d of rows()) { const E = ends(d); b.dim('ink', [...E[0], z], [...E[1], z]); for (const p of E) { const o = d.n === 'x' ? Math.sign(p[1] - d.from) : Math.sign(p[0] - d.from), q = d.n === 'x' ? [p[0], p[1] + o * .09, z] : [p[0] + o * .09, p[1], z], f = d.n === 'x' ? [p[0], d.from + o * .06, z] : [d.from + o * .06, p[1], z]; b.line('ink', f, q); } }
});
