// Отделка: примерка полов, краски и фасадов. Слева от черты проект, справа вариант.
import { app } from './main.js';
import { h, store, clamp, $ } from './dom.js';
import { G, lin } from './world.js';
import { tables, redraw, ui } from './stamp.js';
import { goView } from './views.js';

// первой строкой всегда цвет проекта, он берётся из материалов
const WALL = 'paint.beige', LACQ = 'lacquer.beige', PAINT = [null, ['#ebe7df', 'Тёплый белый'], ['#f2f3f1', 'Холодный белый'], ['#e4d8c4', 'Топлёное молоко'], ['#c9c4bb', 'Серый шёлк'], ['#b9bfae', 'Шалфей'], ['#8f9a84', 'Олива'], ['#d8b9a8', 'Пудра'], ['#b9785c', 'Терракота'], ['#a9b8c1', 'Туман'], ['#5f7386', 'Грозовой синий'], ['#cfae72', 'Охра'], ['#4b4d50', 'Графит']];
const FRONT = [null, ['#efece6', 'Белый'], ['#b9ae9f', 'Грейж'], ['#a3aa98', 'Шалфей'], ['#4a5a4c', 'Бутылочный'], ['#3c4a5e', 'Чернильный'], ['#3a3b3f', 'Графит']];
const st = { floor: null, wall: {}, front: null, split: false, x: .5, ...store.get('decor', {}) }; let mats, room;
const F = () => app.D.variants.floor, W = () => app.D.rooms.filter(r => r.wall === WALL).map(r => r.id);
const sample = (key, k = 1) => { const m = app.D.materials[key]; return m?.tex ? { backgroundImage: `url(data/tex/${m.tex}.c.webp)`, backgroundSize: 300 * k + '%', backgroundPosition: '30% 30%' } : { background: m?.color }; };

function paint(list, base, hex) { const a = lin(base), b = lin(hex || base); for (const m of list) { m.uniforms.uTint.value.copy(st.split ? a : b); m.uniforms.uTint2.value.copy(b); } }
export function apply(first) {
  const w = app.world; mats ||= { wall: Object.fromEntries(W().map(r => [r, [...new Set(w.meshes.filter(m => m.key === WALL && m.obj.room === r && m.obj.kind !== 'ceiling').map(m => m.material))]])), front: [...new Set(w.meshes.filter(m => m.key === LACQ).map(m => m.material))] };
  for (const r in mats.wall) paint(mats.wall[r], app.D.materials[WALL].color, st.wall[r]); paint(mats.front, app.D.materials[LACQ].color, st.front);
  for (const o of app.D.objects) if (o.kind === 'floor' && (o.variant || app.D.objects.some(q => q.base === o.id))) { const v = o.variant || F()[0].id, sel = st.floor || F()[0].id, prj = !o.variant, on = v === sel || (st.split && prj); for (const m of o.meshes) { m.visible = on; m.material.uniforms.uSide.value = st.split && sel !== F()[0].id ? (prj ? -1 : 1) : 0; } }
  split(); app.light?.ids.forEach(r => app.light.stale.add(r)); app.dirty(); if (!first) store.set('decor', { floor: st.floor, wall: st.wall, front: st.front }); app.emit('finish');
}
// поменял то, чего не видно, — подводим к ракурсу, где это видно лучше всего
function reveal(meshes) {
  if (app.rig.mode !== 'walk' || st.split) return; const pts = []; for (const m of meshes) { const b = m.geometry.boundingBox || (m.geometry.computeBoundingBox(), m.geometry.boundingBox); for (const [i, j, k] of [[.5, .5, .5], [.2, .2, .5], [.8, .8, .5], [.2, .8, .7], [.8, .2, .7]]) pts.push([b.min.x + (b.max.x - b.min.x) * i, b.min.y + (b.max.y - b.min.y) * j, b.min.z + (b.max.z - b.min.z) * k]); }
  const score = (x, y, z, yaw, fov, sh, room) => { const s = Math.sin(yaw), c = Math.cos(yaw), T = Math.tan(fov * Math.PI / 360), A = app.vw / app.vh; let n = 0; for (const p of pts) { const dx = p[0] - x, dy = p[1] - y, d = dx * s + dy * c; if (d < .5) continue; const u = (dx * c - dy * s) / d / T / A, v = (p[2] - z) / d / T - sh; if (Math.abs(u) < .8 && Math.abs(v) < .9 && app.world.roomAt(p[0], p[1])?.id === room) n++; } return n; };
  const w = app.rig.walk; if (score(w.x, w.y, w.z, w.yaw, w.fov, w.shift + Math.tan(w.pitch) / Math.tan(w.fov * Math.PI / 360), app.room.id) >= Math.max(1, pts.length * .1)) return; let best = null, m = 0;
  for (const v of app.D.views) { const [x, y, z] = v.pos.map(q => q / 1000), [lx, ly, lz] = v.look.map(q => q / 1000), f = app.rig.fit(v.fov, v.aspect), n = score(x, y, z, Math.atan2(lx - x, ly - y), f, (lz - z) / Math.hypot(lx - x, ly - y) / Math.tan(f * Math.PI / 360), v.room); if (n > m) { m = n; best = v; } } if (best) goView(best);
}
const touched = () => !!(st.floor || st.front || Object.keys(st.wall).length);
function split() { const on = st.split && touched() && app.rig?.mode === 'walk', x = on ? Math.round(st.x * app.R.w) + .5 : 1e9; G.uSplitX.value = x; app.split = on ? x : 0; const b = $('#still .bar.fin') || null; if (on && !b) bar(); else if (!on && b) { b.remove(); if (!$('#still').children.length) $('#still').hidden = true; } if (on) $('#still .bar.fin').style.left = st.x * 100 + '%'; }
function bar() { const e = h('div', { class: 'bar fin', role: 'slider', tabindex: 0, 'aria-label': 'Граница: слева проект, справа вариант', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': 50 }, h('span', { class: 'side sheet', style: { right: '30px', whiteSpace: 'nowrap', top: '76px', bottom: 'auto' } }, 'Проект'), h('span', { class: 'side sheet', style: { left: '30px', whiteSpace: 'nowrap', top: '76px', bottom: 'auto' } }, 'Вариант')); let on = false; const mv = x => { st.x = clamp(x / app.vw, .04, .96); e.setAttribute('aria-valuenow', Math.round(st.x * 100)); split(); app.dirty(); }; e.addEventListener('pointerdown', q => { on = true; e.setPointerCapture(q.pointerId); }); e.addEventListener('pointermove', q => on && mv(q.clientX)); for (const n of ['pointerup', 'pointercancel']) e.addEventListener(n, () => { on = false; }); e.addEventListener('keydown', q => { const d = { ArrowLeft: -.03, ArrowRight: .03 }[q.key]; if (d) { mv((st.x + d) * app.vw); q.preventDefault(); } }); const box = $('#still'); box.hidden = false; box.append(e); }
app.listen('size', () => { if (app.ready) split(); }); app.listen('mode', () => app.ready && split());

export function finishInit() {
  PAINT[0] = [app.D.materials[WALL].color, 'Бежевый']; FRONT[0] = [app.D.materials[LACQ].color, 'Бежевый']; if (st.floor && !F().some(v => v.id === st.floor)) st.floor = null; app.finish = { state: () => touched() ? { floor: st.floor, wall: { ...st.wall }, front: st.front } : null, floor: () => F().find(v => v.id === (st.floor || F()[0].id)), wall: r => st.wall[r] ? { hex: st.wall[r], name: PAINT.find(p => p[0] === st.wall[r])?.[1] } : null };
  const go = () => apply(true); if (st.floor) { const v = F().find(v => v.id === st.floor); app.loadTex(app.D.materials[v.mat].tex).then(go); } go();
}
async function floor(id, b) { st.floor = id === F()[0].id ? null : id; const v = F().find(v => v.id === id); b.setAttribute('aria-busy', 'true'); await app.loadTex(app.D.materials[v.mat].tex); apply(); redraw('finish'); }
const words = () => [st.floor && 'пол в комнатах — ' + F().find(v => v.id === st.floor).name.toLowerCase(), ...Object.entries(st.wall).map(([r, c]) => `стены, ${app.world.rooms[r].name.toLowerCase()} — ${(PAINT.find(p => p[0] === c)?.[1] || c).toLowerCase()} (${c})`), st.front && `матовые фасады — ${(FRONT.find(p => p[0] === st.front)?.[1] || st.front).toLowerCase()} (${st.front})`].filter(Boolean).join('; ');

tables.finish = { title: 'Отделка', render(b) {
  room = app.rig.mode === 'walk' && W().includes(app.room.id) ? app.room.id : room || 'living'; const chip = (c, n, on, f) => h('button', { class: 'chip', type: 'button', title: n, 'aria-label': n, 'aria-pressed': on ? 'true' : 'false', style: { background: c }, onclick: f });
  b.append(h('div', { class: 'cap' }, 'Пол во всех комнатах'), h('div', { class: 'shots' }, F().map((v, i) => { const e = h('button', { type: 'button', 'aria-pressed': (st.floor || F()[0].id) === v.id ? 'true' : 'false', onclick: () => floor(v.id, e) }, h('span', { class: 'pic', style: { ...sample(v.mat, .9), aspectRatio: '16/7' } }), h('b', null, v.name + (i ? '' : ', проект'))); return e; })));
  b.append(h('div', { class: 'cap' }, 'Стены, ' + app.world.rooms[room].name.toLowerCase()), h('div', { class: 'chips' }, PAINT.map(([c, n], i) => chip(c, n + (i ? '' : ', проект'), (st.wall[room] || PAINT[0][0]) === c, () => { if (i) st.wall[room] = c; else delete st.wall[room]; apply(); reveal(app.world.meshes.filter(m => m.key === WALL && m.obj.room === room && m.obj.kind === 'wall')); redraw('finish'); }))), h('p', { class: 'note', style: { paddingTop: 0 } }, PAINT.find(p => p[0] === (st.wall[room] || PAINT[0][0]))[1] + (st.wall[room] ? '' : ', как в проекте')));
  b.append(h('div', { class: 'cap' }, 'Матовые фасады: кухня, шкафы, ванные'), h('div', { class: 'chips' }, FRONT.map(([c, n], i) => chip(c, n + (i ? '' : ', проект'), (st.front || FRONT[0][0]) === c, () => { st.front = i ? c : null; apply(); reveal(app.world.meshes.filter(m => m.key === LACQ)); redraw('finish'); }))));
  b.append(h('div', { class: 'btns' }, h('button', { class: 'btn', type: 'button', disabled: !touched(), 'aria-pressed': st.split ? 'true' : 'false', onclick: () => { st.split = !st.split; apply(); redraw('finish'); } }, 'Сравнить с проектом'), h('button', { class: 'btn', type: 'button', disabled: !touched(), onclick: () => { st.floor = st.front = null; st.wall = {}; st.split = false; apply(); redraw('finish'); } }, 'Вернуть проект')), h('p', { class: 'note', style: { paddingTop: 0 } }, 'Примерка видна только тебе. Чтобы вариант попал в проект, попроси Клода в чате' + (touched() ? ': «Прими отделку: ' + words() + '».' : '.')));
} };
app.listen('room', () => { if (ui.open === 'finish' && app.rig.mode === 'walk' && W().includes(app.room.id) && app.room.id !== room) redraw('finish'); });
