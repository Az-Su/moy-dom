// Вход: загрузка-чертёж, сборка интерфейса, связка инструментов.
import { boot, app, step, draw } from './main.js';
import { $, h, s, num, clock, clamp, store, calm, coarse, phone, X } from './dom.js';
import { drawPlan } from './plan2d.js';
import { stamp, tables, openTable, closeTable, redraw, ui, set } from './stamp.js';
import { ruler, cutter, lampsInit, setHour, toggle, lamps, groupsOf } from './hours.js';
import { input } from './input.js';
import { pick } from './pick.js';
import { ink } from './ink.js';
import * as notes from './notes.js';
import * as tape from './tape.js';
import { finishInit } from './finish.js';
import { sheetConnect } from './sheet.js';
import { viewsInit, goView, stop as stopCompare, cmp } from './views.js';
import { shot } from './shot.js';
import * as callout from './call.js';
import { planInit } from './planmode.js';
import { sheetBox } from './rig.js';

const D2R = Math.PI / 180, last = store.get('place', null);

// ---------------------------------------------------------------- рисунки инструментов
const g = (...k) => s('svg', { viewBox: '0 0 104 54', 'aria-hidden': 'true' }, ...k), p = (d, fill, o) => s('path', { d, fill, ...o }), r = (x, y, w, H, fill, o) => s('rect', { x, y, width: w, height: H, fill, ...o });
const ART = {
  note: () => g(r(-12, 19, 36, 16, '#274b9d'), r(-12, 19, 36, 5, '#4a72c6'), r(-12, 30, 36, 5, '#1b3777'), r(24, 19, 51, 16, '#cf3426'), r(24, 19, 51, 5, '#ea6455'), r(24, 30, 51, 5, '#a02318'), p('M75 19q3 2.7 0 5.3q3 2.7 0 5.4q3 2.6 0 5.3L98 28.6V25.4Z', '#e9c495'), p('M75 29.7q3 2.6 0 5.3L98 28.6V27Z', '#cfa26d'), p('M90 23.4L101 27L90 30.6Z', '#cf3426')),
  tape: () => g(r(44, 34, 50, 9, '#f6cf3f'), p('M50 34v5M56 34v3.4M62 34v5M68 34v3.4M74 34v5M80 34v3.4M86 34v5', 'none', { stroke: '#1b1d20', 'stroke-width': 1.3 }), p('M93 32h3.4v15H93Z', '#b9bec2'), r(-14, 6, 62, 42, '#23272b', { rx: 10 }), r(-14, 6, 62, 6, '#3f454b', { rx: 3 }), s('circle', { cx: 18, cy: 27, r: 14, fill: '#f6cf3f' }), s('circle', { cx: 18, cy: 27, r: 14, fill: 'none', stroke: '#c39a10', 'stroke-width': 1.4 }), p('M11 31l5-9 4 6 2-3 4 6Z', '#23272b')),
  finish: () => g(...[[17, '#d9c6a5', '#cdb58c'], [6, '#8f9a84', '#7d8873'], [-5, '#7a4b2e', '#643a21'], [-16, '#c9a77c', '#b8925f']].map(([a, c, d]) => s('g', { transform: `rotate(${a} 6 27)` }, r(0, 18.5, 86, 17, c, { rx: 2 }), r(66, 18.5, 20, 17, '#f4f3ee', { rx: 1 }), p('M69 24h12M69 28h8', 'none', { stroke: '#7b8084', 'stroke-width': 1.2 }), p('M0 35h66', 'none', { stroke: d, 'stroke-width': 1.2 }))), s('circle', { cx: 6, cy: 27, r: 3.4, fill: '#b9bec2' })),
  sheet: () => g(r(-14, 4, 92, 46, '#7d5638', { rx: 3 }), r(-14, 4, 92, 3, '#9c7150', { rx: 1.5 }), r(-10, 8, 80, 38, '#f7f7f2'), p('M8 8V46M20 8V46M32 8V46M44 8V46M56 8V46M-10 20H70M-10 34H70', 'none', { stroke: '#8c9296', 'stroke-width': 1 }), p('M36 24v6M48 23v8M24 25v5M36 11v6M48 11v5M24 11v6', 'none', { stroke: '#1f49b8', 'stroke-width': 1.8 }), r(68, 15, 12, 24, '#aeb4b8', { rx: 2 }), r(76, 20, 9, 14, '#8b9195', { rx: 2 })),
  shot: () => g(s('g', { transform: 'rotate(-4 40 27)' }, r(-16, 4, 94, 46, '#f8f8f4'), r(-8, 9, 64, 36, '#2c4a72'), r(-8, 9, 64, 18, '#e8a35f'), r(-8, 9, 64, 9, '#6f8fb4'), p('M-8 45V33h9v-6h8v9h7V23h9v13h8v-7h9v8h14v8Z', '#1c2738'), p('M12 30h2M12 34h2M26 27h2M26 31h2M43 33h2', 'none', { stroke: '#ffd98a', 'stroke-width': 2 }), s('circle', { cx: 40, cy: 21, r: 4, fill: '#fff0c8' }))),
};
const TOOLS = [['note', 'Правка', 'P'], ['tape', 'Рулетка', 'M'], ['finish', 'Отделка', 'F'], ['sheet', 'Ведомость', 'B'], ['shot', 'Снимок', 'C']];
const ICO = { walk: 'M8 3.5c1.9 0 2.8 2 2.6 4.4-.1 1.7-.8 3.3-2.3 3.3S5.8 9.7 5.6 8C5.400 5.500 6.200 3.500 8 3.500ZM6.600 13h3.200l-.2 1.600a1.500 1.500 0 01-2.900 0ZM14.500 7c1.800 0 2.600 2 2.400 4.400-.2 1.700-1 3.300-2.500 3.300s-2.300-1.600-2.400-3.300C11.800 9 12.600 7 14.500 7ZM13 16.500h3.200l-.2 1.500a1.500 1.500 0 01-2.900 0Z', model: 'M3 8l8-4 8 4v7l-8 4-8-4ZM3 8l8 4 8-4M11 12v7M7 6l8 4', plan: 'M3.500 3.500h15v15h-5M3.500 3.500v15h5M3.500 11H9M12.500 11h6M8.500 18.500a5 5 0 015-5v5', views: 'M3 7V3.500h3.500M15.500 3.500H19V7M19 15v3.500h-3.500M6.500 18.500H3V15M6 14l3-4 2.500 3 2-2.500L16 14Z' };
const MODES = [['walk', 'Прогулка'], ['model', 'Макет'], ['plan', 'План'], ['views', 'Ракурсы']];
const under = () => s('svg', { class: 'u', viewBox: '0 0 100 7', preserveAspectRatio: 'none', 'aria-hidden': 'true' }, s('path', { d: 'M1 4.500C18 2.500 34 5.500 52 3.500S84 4.500 99 2.500', pathLength: 1, 'vector-effect': 'non-scaling-stroke' }));

let tool = null, ring = null, hp = null, hq = false, nq = 0, mini = null, hintT = 0, firstMove = false, inp;

// ---------------------------------------------------------------- загрузка: план чертится по мере прихода байтов
let sheet2d = null, prog = 0, shown = 0, booted = null, dead = false, t0 = performance.now();
const scale2d = () => { const w = innerWidth, H = innerHeight, [l, t, rr, b] = insets(w, H), [W, L] = sheetBox(sheet2d.shell, w / H), k = Math.max(L / (1 - t - b), W * H / w / (1 - l - rr)); return { px: H / k, cx: w / 2 + (l - rr) * w / 2, cy: H / 2 + (t - b) * H / 2 }; };
function insets(w, H) { if (w <= 700) return [6 / w, 60 / H, 6 / w, 112 / H]; if (H > w * 1.15) return [84 / w, 62 / H, 20 / w, 190 / H]; const st = w > 940 ? 356 + 30 : 300; return H <= 520 ? [70 / w, 56 / H, (316 + 26) / w, 8 / H] : [100 / w, 62 / H, st / w, 84 / H]; }
function layout2d() { if (!sheet2d) return; const { px, cx, cy } = scale2d(), m = sheet2d.margin / 100, [x0, y0, x1, y1] = sheet2d.box.map(v => v / 100), W = (x1 - x0 + 2 * m) * px, H = (y1 - y0 + 2 * m) * px; Object.assign(sheet2d.root.style, { width: W + 'px', height: H + 'px', left: cx - W / 2 + 'px', top: cy - H / 2 + 'px' }); }
addEventListener('resize', layout2d);
const face = {
  hour: last?.hour,
  plan(D, contours) { contours.then(c => { sheet2d = drawPlan(D, c); $('#draw').append(sheet2d.root); layout2d(); const L = sheet2d.strokes; L.sort((a, b) => (b.classList.contains('p-wall') - a.classList.contains('p-wall'))); L.forEach(e => { e.style.strokeDasharray = 1; e.style.strokeDashoffset = 1; e.style.fillOpacity = 0; }); requestAnimationFrame(tick2d); }); },
  progress(v) { prog = v || 0; },
};
function tick2d(now) {
  if (!sheet2d || app.started) return; const lim = (now - t0) / 1900, goal = Math.min(prog, lim); shown += (goal - shown) * .16; if (prog >= 1 && lim >= 1 && goal - shown < .004) shown = 1; const L = sheet2d.strokes, n = L.length, w = .16;
  L.forEach((e, i) => { const a = i / n * (1 - w), k = clamp((shown - a) / w, 0, 1); if (e._k !== k) { e._k = k; e.style.strokeDashoffset = 1 - k; e.style.fillOpacity = k > .9 ? (k - .9) * 10 : 0; } });
  if (!dead) { const pc = Math.round(shown * 100); $('#loadn').textContent = pc + ' %'; $('#loadb').style.transform = `scaleX(${shown})`; $('#loadt').textContent = shown < .3 ? 'Черчу стены' : shown < .7 ? 'Расставляю мебель' : shown < 1 ? 'Провожу свет' : 'Собираю комнаты'; }
  if (shown >= 1 && (booted || dead)) return dead || begin(); requestAnimationFrame(tick2d);
}

// ---------------------------------------------------------------- после загрузки
// адрес с решёткой открывает нужное место: #kitchen, #plan, #model, #note-3
function byHash() {
  const k = decodeURIComponent(location.hash.slice(1)), v = app.D.views.find(q => q.id === k), n = +(/^note-(\d+)$/.exec(k) || [])[1]; want = 0;
  if (v) goView(v, false); else if (k === 'plan' || k === 'model') app.setMode(k, 0); else if (n) { want = n; wanted(); }
}
let want = 0; const wanted = () => { const q = want && notes.notes.list.find(e => e.n === want); if (q) { want = 0; openTable('notes'); notes.visit(q); } };
app.listen('notes', wanted); addEventListener('hashchange', () => { if (app.started) byHash(); });

function begin() {
  if (app.started) return; app.started = true; build(); const link = location.hash.length > 1, quick = calm() || last || link || new URLSearchParams(location.search).has('fast'); app.last = performance.now(); app.hold = false; document.body.dataset.mode = 'plan';
  const end = () => { app.grow = null; app.intro = null; app.setMode('walk', quick ? 0 : 1.9); if (link) byHash(); $('#draw').remove(); setTimeout(() => app.hint(coarse() ? 'Веди пальцем, чтобы осмотреться. Коснись пола, чтобы подойти.' : 'Потяни картинку, чтобы осмотреться. Нажми на пол, чтобы подойти.', 9000), quick ? 700 : 2100); $('#tools').classList.add('names'); setTimeout(() => $('#tools').classList.remove('names'), 9000); };
  $('#draw').style.opacity = 0; if (quick) { app.rig.mode = 'walk'; app.cut = 99; return end(); }
  const rig = app.rig; rig.mode = 'plan'; rig.tr = null; app.grow = .03; app.cut = .03; app.alpha = 1; app.snap = true; let t = -.35;
  app.intro = dt => { t += dt; if (t > 0 && rig.mode === 'plan') { rig.setMode('model', 1.9); document.body.dataset.mode = 'model'; } app.grow = .03 + (app.world.top - .03) * (1 - (1 - clamp(t / 1.7, 0, 1)) ** 3); if (t > 2.15) end(); };
  const skip = () => { if (app.intro) end(); }; $('#stage').addEventListener('pointerdown', skip, { once: true }); addEventListener('keydown', skip, { once: true });
}

function build() {
  const D = app.D; app.hour = app.light.hour; stamp(); lampsInit(); setHour(app.hour); inp = app.input = input({ tap, twice, hover, key, moved }); app.inset = () => { const I = insets(app.vw, app.vh), H = app.vh; if (app.vw <= 700) I.model = [0, 60 / H, 0, Math.min(400, H * .47) / H]; else if (H > app.vw * 1.15) I.model = [I[0], I[1], 84 / app.vw, I[3]]; else if (H <= 520) I.plan = [I[0], 80 / H, I[2], I[3]]; app.rig.inset = I; }; app.inset(); app.rig.home = JSON.parse(JSON.stringify(app.rig.home));
  const lv = last?.view && D.views.find(v => v.id === last.view); if (lv) { app.view = lv; app.rig.view(lv, false); app.room = app.world.rooms[lv.room]; app.emit('room', app.room); }
  else if (last?.walk) { Object.assign(app.rig.walk, last.walk, { gate: null }); [app.rig.walk.x, app.rig.walk.y] = app.nav.push(last.walk.x, last.walk.y); app.view = null; app.room = app.world.roomAt(app.rig.walk.x, app.rig.walk.y) || app.room; app.emit('room', app.room); }
  const nav = $('#modes'); for (const [id, n] of MODES) nav.append(h('button', { type: 'button', 'aria-pressed': 'false', 'data-m': id, onclick: () => { if (id === 'views') return openTable('views'); if (phone()) closeTable(); app.setMode(id); } }, s('svg', { class: 'i', viewBox: '0 0 22 22', 'aria-hidden': 'true' }, s('path', { d: ICO[id] })), n, under()));
  nav.append(h('button', { type: 'button', class: 'help', 'aria-label': 'Как пользоваться', 'aria-pressed': 'false', 'data-m': 'help', onclick: () => openTable('help') }, s('svg', { class: 'i', viewBox: '0 0 22 22', 'aria-hidden': 'true' }, s('path', { d: 'M7.500 8a3.500 3.500 0 117 0c0 2.500-3.500 2.700-3.500 5.500M11 17v.6' })), under()));
  const bar = $('#tools'); for (const [id, n, k] of TOOLS) bar.append(h('button', { type: 'button', 'data-tool': id, 'aria-label': `${n}, клавиша ${k}`, 'aria-pressed': id === 'shot' ? null : 'false', onclick: () => useTool(id) }, ART[id](), h('em', null, n)));
  ruler($('#hours'), 470, 62); cutter(); planInit(); finishInit(); miniPlan(); viewsInit(); notes.connect(); sheetConnect(); app.listen('marks', marks); marks();
  ink.draw.push(b => { if (ring) { const P = []; for (let i = 0; i < 28; i++) { const a = i / 28 * 2 * Math.PI; P.push([ring[0] + Math.cos(a) * .15, ring[1] + Math.sin(a) * .15, ring[2] + .006]); } b.poly('step', P, true); } });
  let sv = 0; app.keep = () => { sv = 0; const w = app.rig.walk; if (!cmp.on && !w.gate === !app.view?.clip) store.set('place', { view: app.view?.id, walk: { x: w.x, y: w.y, z: w.z, yaw: w.yaw, pitch: w.pitch, fov: w.fov, shift: w.shift }, hour: app.hour }); }; app.listen('tick', dt => { app.intro?.(dt); if ((sv += dt) > 1.2) app.keep(); }); document.addEventListener('visibilitychange', () => { if (document.hidden) app.keep(); });
}
function marks() { for (const b of $('#modes').children) if (b.dataset.m) b.setAttribute('aria-pressed', b.dataset.m === app.rig.mode && document.body.dataset.mode !== 'load' || ui.open === b.dataset.m ? 'true' : 'false'); for (const b of $('#tools').children) if (b.dataset.tool !== 'shot') b.setAttribute('aria-pressed', tool === b.dataset.tool || ui.open === { finish: 'finish', sheet: 'sheet', note: 'notes' }[b.dataset.tool] ? 'true' : 'false'); }

function miniPlan() {
  mini = drawPlan(app.D, app.plan, { small: true, margin: 6 }); const cone = s('path', { class: 'cone' }), dot = s('circle', { class: 'dot', r: 11 }); mini.g.append(cone, dot); const el = $('#mini'); el.append(mini.root); let sig = '';
  app.listen('frame', () => { const w = app.rig.walk, a = w.fov * D2R / 2, hf = Math.atan(Math.tan(a) * app.rig.aspect), q = [w.x, w.y, w.yaw, hf, app.room.id].map(v => v.toFixed ? v.toFixed(2) : v).join(); if (q === sig) return; sig = q; const X = w.x * 100, Y = w.y * 100, L = 190, e = t => `${(X + Math.sin(w.yaw + t) * L).toFixed(1)} ${(Y + Math.cos(w.yaw + t) * L).toFixed(1)}`; cone.setAttribute('d', `M${X} ${Y}L${e(-hf)}A${L} ${L} 0 0 0 ${e(hf)}Z`); dot.setAttribute('cx', X); dot.setAttribute('cy', Y); for (const k in mini.rooms) mini.rooms[k].classList.toggle('here', k === app.room.id); });
  el.addEventListener('click', e => { if (!e.detail) return app.setMode('plan'); const m = mini.g.getScreenCTM().inverse(), q = new DOMPoint(e.clientX, e.clientY).matrixTransform(m); walkTo([q.x / 100, q.y / 100]); });
}

// ---------------------------------------------------------------- действия
app.nudge = () => { if (!nq) nq = requestAnimationFrame(() => { nq = 0; app.emit('frame'); }); };
app.hint = (t, ms = 6000) => { const e = $('#hint'); clearTimeout(hintT); e.hidden = !t; e.textContent = t || ''; if (t) hintT = setTimeout(() => { e.hidden = true; }, ms); };
app.setMode = (m, dur) => { if (m !== 'walk') { stopCompare(); inp?.stop(); } ring = null; callout.close(); const was = app.rig.mode; if (m === was && !app.intro && document.body.dataset.mode === m) return; app.rig.setMode(m, dur ?? (calm() ? 0 : m === 'walk' || was === 'walk' ? 1.6 : 1.1)); document.body.dataset.mode = m; $('#cutter').hidden = m !== 'model'; if (!app.intro) app.hint(''); app.emit('mode', m); marks(); app.dirty(); };
app.setEye = v => { app.rig.eye = v; app.rig.unshift(); app.rig.route = null; app.rig.goZ = v; app.emit('eye'); app.dirty(); };
app.setCut = v => { if (app.rig.mode === 'plan') app.planCut = v; else app.modelCut = v; app.emit('eye'); app.dirty(); ink.refresh(); };
app.go = {
  room(id) { const q = app.world.rooms[id], v = q.area < 6 && app.D.views.find(v => v.room === id && v.clip); if (v) return goView(v, app.rig.mode === 'walk'); const { p, yaw } = overlook(q); stopCompare(); if (app.rig.mode !== 'walk') { stand(p, yaw); app.setMode('walk'); } else walkTo(p, { yaw, pitch: 0, fov: app.rig.fit(74), shift: 0 }); },
  pose(v) { stopCompare(); app.rig.pose(v, app.rig.mode === 'walk'); app.view = v.id && app.D.views.find(q => q.id === v.id) || null; if (app.rig.mode !== 'walk') app.setMode('walk'); app.dirty(); },
  object(id) {
    const o = app.world.obj[id]; if (!o) return; stopCompare(); const c = o.c, big = Math.max(...o.dims) / 1000, ideal = clamp(big * .95, 1, 2.7), n = app.nav, w = app.rig.walk; let best = null, m = 1e9;
    for (let j = 0; j < n.h; j += 2) for (let i = 0; i < n.w; i += 2) { if (n.d[j * n.w + i] < 24) continue; const x = n.x + (i + .5) * n.res, y = n.y + (j + .5) * n.res, d = Math.hypot(x - c[0], y - c[1]); if (d < .5 || d > 3.4 || app.world.roomAt(x, y)?.id !== o.room) continue; const front = o.dims[0] < o.dims[1] * .6 ? Math.abs(y - c[1]) : o.dims[1] < o.dims[0] * .6 ? Math.abs(x - c[0]) : 0, q = Math.abs(d - ideal) + front * .7 + Math.hypot(x - w.x, y - w.y) * .06; if (q < m) { m = q; best = [x, y]; } }
    if (!best) return app.go.room(o.room); const dx = c[0] - best[0], dy = c[1] - best[1], d = Math.hypot(dx, dy), to = { yaw: Math.atan2(dx, dy), pitch: Math.atan2(c[2] - app.rig.eye, d), fov: app.rig.fit(66), shift: 0 }; if (app.rig.mode !== 'walk') { Object.assign(w, { x: best[0], y: best[1], z: app.rig.eye, ...to }); app.setMode('walk'); } else if (!app.rig.goTo(best, to)) Object.assign(w, { x: best[0], y: best[1], ...to }); app.dirty();
  },
};
// лицом к окну, а без окна вдоль комнаты
const roomYaw = (q, c) => { const o = app.D.openings.find(o => ['window', 'balcony'].includes(o.kind) && o.room === q.id), t = o ? [(o.rect[0] + o.rect[2]) / 2000, (o.rect[1] + o.rect[3]) / 2000] : q.y1 - q.y0 > q.x1 - q.x0 ? [c[0], q.y1] : [q.x1, c[1]]; return Math.atan2(t[0] - c[0], t[1] - c[1]); };
// откуда комнату видно лучше всего: место на проходе и взгляд, при которых в кадр попадает больше пола, даль приходится на середину, а стен перед носом меньше.
// Шкафы закрывают обзор, окно в кадре приятнее стены. В тесной комнате встать негде, там берём камеру дизайнера за стеной
const looks = {};
function overlook(q) {
  const hf = Math.atan(Math.tan(app.rig.fit(74) * D2R / 2) * app.rig.aspect), id = q.id + hf.toFixed(1); if (looks[id]) return looks[id]; const n = app.nav, N = 48, S = 2 * Math.PI / N, half = Math.max(1, Math.round(hf / S)), W = app.D.openings.filter(o => ['window', 'balcony'].includes(o.kind) && o.room === q.id).map(o => [(o.rect[0] + o.rect[2]) / 2000, (o.rect[1] + o.rect[3]) / 2000]);
  const E = q.P.map((a, i) => [...a, ...q.P[(i + 1) % q.P.length]]); for (const o of app.D.objects) if (o.kind === 'item' && o.room === q.id && !o.variant && o.box[1][2] > 1.5 && o.box[0][2] < 1 && !/curtain|blinds|plant/.test(o.id)) { const [[x0, y0], [x1, y1]] = o.box; E.push([x0, y0, x1, y0], [x1, y0, x1, y1], [x1, y1, x0, y1], [x0, y1, x0, y0]); }
  let b = { p: [(q.x0 + q.x1) / 2, (q.y0 + q.y1) / 2], yaw: 0, s: 0 };
  for (let j = 0; j < n.h; j += 5) for (let i = 0; i < n.w; i += 5) {
    if (n.d[j * n.w + i] < 24) continue; const x = n.x + (i + .5) * n.res, y = n.y + (j + .5) * n.res; if (app.world.roomAt(x, y, .001) !== q) continue; const D = [];
    for (let k = 0; k < N; k++) { const u = Math.sin(k * S), v = Math.cos(k * S); let t = 8; for (const [ax, ay, bx, by] of E) { const ex = bx - ax, ey = by - ay, c = u * ey - v * ex; if (Math.abs(c) < 1e-9) continue; const h = ((ax - x) * ey - (ay - y) * ex) / c, g = ((ax - x) * v - (ay - y) * u) / c; if (h > 0 && h < t && g >= 0 && g <= 1) t = h; } D.push(t * t); }
    for (let k = 0; k < N; k++) { let s = 0, near = 0; for (let e = -half; e <= half; e++) { const d = D[(k + e + N) % N]; s += Math.min(d, 30) * (.2 + .8 * Math.cos(e / (half + 1) * Math.PI / 2) ** 2); if (d < .9) near++; } s *= .9 ** near; for (const w of W) { const a = Math.atan2(w[0] - x, w[1] - y) - k * S; if (Math.cos(a) > Math.cos(hf * .8)) { s *= 1.25; break; } } if (s > b.s) b = { p: [x, y], yaw: k * S, s }; }
  } return looks[id] = b;
}
function stand(p, yaw) { const w = app.rig.walk, q = app.nav.nearest(p[0], p[1]); if (!q) return; const rm = app.world.roomAt(...q) || app.room; Object.assign(w, { x: q[0], y: q[1], z: app.rig.eye, pitch: 0, shift: 0, fov: app.rig.fit(74), yaw: yaw ?? (app.rig.mode === 'model' ? app.rig.model.az : roomYaw(rm, q)) }); app.view = null; }
function walkTo(p, o = {}) { app.view = null; stopCompare(); if (app.rig.mode !== 'walk') { stand(p); return app.setMode('walk'); } if (!app.rig.goTo(p, o)) { if (o.yaw != null) app.rig.goTo(p, o); } app.dirty(); }
function moved() { ring = null; if (app.rig.mode === 'walk') { app.view = app.view && !app.rig.walk.shift ? null : app.view; if (cmp.on) stopCompare(); } if (!firstMove) { firstMove = true; setTimeout(() => app.hint(''), 1800); } }

function setTool(t) { if (tool === 'tape') tape.stop(); tool = t; tape.tape.on = t === 'tape'; $('#gl').classList.toggle('aim', !!t); ring = null; callout.close(); marks(); }
function useTool(id) {
  if (id === 'shot') return shot(); if (id === 'finish' || id === 'sheet') { setTool(null); return openTable(id); } if (tool === id) { setTool(null); return app.hint(''); } setTool(id); if (phone()) closeTable();
  app.hint(id === 'note' ? 'Нажми на то, что нужно поменять. Esc — убрать карандаш.' : coarse() ? 'Коснись стены: луч покажет расстояние напротив. Второе касание — размер между точками.' : 'Наведи на стену: луч покажет расстояние напротив. Два нажатия — размер между точками. Esc — убрать.', 9000);
}
const floorHit = q => q && q.n[2] > .85 && q.p[2] < .09;
function tap(pt) {
  if (tool === 'tape') return tape.click(pt); const q = pick(app, ...pt); if (tool === 'note') { if (q) { setTool(null); app.hint(''); notes.add(q); } return; }
  const had = callout.close(); if (!q) return; if (floorHit(q)) { if (had) return; if (app.rig.mode === 'walk') { app.view = null; stopCompare(); app.rig.goTo(q.p.slice(0, 2)); moved(); } else { stand(q.p); app.setMode('walk'); } return app.dirty(); }
  const o = q.obj; if (o.switch) { const G = o.switch.split(','), v = o.dims[0] > o.dims[1], a = v ? (q.p[0] - o.box[0][0]) / (o.box[1][0] - o.box[0][0]) : (q.p[1] - o.box[0][1]) / (o.box[1][1] - o.box[0][1]), c = app.world.rooms[o.room], flip = v ? q.n[1] > 0 : q.n[0] < 0, k = clamp(Math.floor((flip ? 1 - a : a) * G.length), 0, G.length - 1), g = app.D.groups.find(z => z.id === G[k]), rm = o.ctl || o.room; if (!g || !groupsOf(rm).includes(g.id)) return app.hint(G[k] === 'vent' ? 'Вытяжка' : g?.name || '', 2200); toggle(rm, g.id); void c; return app.hint(`${o.ctl ? app.world.rooms[rm].name + ', ' + g.name.toLowerCase() : g.name}: ${app.light.on[rm][g.id] ? 'включено' : 'выключено'}`, 2200); }
  callout.call(q);
}
function twice(pt) { if (tool) return false; const q = pick(app, ...pt); if (!q || floorHit(q) || q.obj.switch) return false; callout.close(); if (q.obj.kind === 'item') app.go.object(q.obj.id); else if (app.rig.mode === 'walk') app.rig.goTo(app.nav.nearest(q.p[0] + q.n[0] * 1.3, q.p[1] + q.n[1] * 1.3) || q.p, { yaw: Math.atan2(-q.n[0], -q.n[1]), pitch: 0, fov: app.rig.fit(70), shift: 0 }); app.dirty(); return true; }
function hover(pt) { hp = pt; if (hq) return; hq = true; requestAnimationFrame(() => { hq = false; if (tool === 'tape') return tape.aim(hp); const q = hp && !app.rig.tr && !app.rig.route && pick(app, ...hp), f = floorHit(q) && !tool; const was = ring; ring = f ? [q.p[0], q.p[1], q.p[2]] : null; $('#gl').classList.toggle('go', !!q && !tool); if (ring || was) { ink.refresh(); app.nudge(); } }); }
function key(e) {
  if (e.code === 'Escape') { if (tape.esc()) return true; if (tool) { setTool(null); app.hint(''); return true; } if (callout.close()) return true; if (cmp.on) { stopCompare(); return true; } if (ui.open) { closeTable(); return true; } return false; }
  const m = { Digit1: 'walk', Digit2: 'model', Digit3: 'plan' }[e.code]; if (m) { app.setMode(m); return true; } const t = TOOLS.find(q => 'Key' + q[2] === e.code); if (t) { useTool(t[0]); return true; }
  if (e.code === 'KeyV') { openTable('views'); return true; } if (e.code === 'KeyL') { const rm = app.room.id, G = groupsOf(rm), v = G.some(k => app.light.on[rm][k]) ? 0 : 1; G.forEach(k => toggle(rm, k, v)); return true; } if (e.code === 'BracketLeft' || e.code === 'BracketRight') { setHour(app.hour + (e.code === 'BracketLeft' ? -.5 : .5)); return true; } if (e.key === '?') { openTable('help'); return true; } return false;
}
tables.help = { title: 'Как пользоваться', render(b) {
  const L = coarse() ? [['Осмотреться', 'веди пальцем'], ['Подойти', 'коснись пола'], ['Идти', 'круг справа'], ['Приблизить', 'два пальца'], ['Узнать размеры', 'коснись предмета'], ['Включить лампы', 'коснись выключателя']] : [['Осмотреться', 'потяни картинку, Q и E'], ['Подойти', 'нажми на пол'], ['Идти', 'W A S D или стрелки, Shift быстрее'], ['Приблизить', 'колесо'], ['Узнать размеры', 'нажми на предмет'], ['Подойти к предмету', 'двойное нажатие'], ['Включить лампы', 'нажми на выключатель, клавиша L'], ['Время', 'линейка внизу, клавиши [ и ]'], ['Прогулка, макет, план', '1, 2, 3'], ['Правка, рулетка, снимок', 'P, M, C'], ['Ракурсы, отделка, ведомость', 'V, F, B']];
  for (const [a, k] of L) b.append(h('div', { class: 'row' }, h('span', { class: 'g' }, a), h('small', { style: { textAlign: 'right' } }, k)));
  b.append(h('claude-share', { hidden: true }, h('div', { class: 'btns' }, h('button', { class: 'btn', type: 'button' }, 'Поделиться страницей'))), h('p', { class: 'note' }, 'Чтобы что-то поменять в квартире, поставь правку красным карандашом или просто напиши Клоду в чат.'), h('div', { class: 'cap' }, 'Источники'), h('p', { class: 'note', style: { paddingTop: 0, userSelect: 'text', WebkitUserSelect: 'text' } }, 'Размеры и расстановка — из дизайн-проекта, мебель построена по его чертежам и рендерам. Двор за окнами придуман, стороны света предположительные. Шрифты: osifont (GPL с исключением для шрифтов), Golos Text (OFL). Движок: three.js и three-mesh-bvh (MIT). Рендер и расчёт света: Blender Cycles.'));
} };
app.listen('table', marks);

// ---------------------------------------------------------------- старт
app.hold = true; boot(face).then(() => { booted = true; prog = 1; if (!sheet2d) begin(); }).catch(e => { dead = true; prog = 1; console.error(e); $('#load').replaceChildren(h('span', null, 'Не получилось открыть модель'), h('button', { class: 'btn', type: 'button', onclick: () => location.reload() }, 'Ещё раз')); const why = !document.createElement('canvas').getContext('webgl2') ? 'Браузер не даёт WebGL 2: включи аппаратное ускорение или открой страницу в другом браузере.' : 'Проверь сеть и обнови страницу.'; app.hint(why, 1e7); });
// телефон в фоне может отобрать видеопамять: место и время уже сохранены, открываем заново, когда страница снова на экране
$('#gl').addEventListener('webglcontextlost', e => {
  e.preventDefault(); app.keep?.(); app.hold = true; const go = () => location.reload(); app.hint('Браузер забрал видеопамять. ', 1e8); $('#hint').append(h('button', { class: 'btn', type: 'button', style: { display: 'block', marginTop: '8px' }, onclick: go }, 'Вернуть квартиру'));
  if (document.hidden) document.addEventListener('visibilitychange', () => { if (!document.hidden) go(); }, { once: true });
});
window.claude?.hot?.snapshot?.(() => ({ hour: app.hour }));
