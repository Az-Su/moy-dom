// Управление: мышь, пальцы, клавиши, стик. Наружу отдаёт только «нажали сюда» и «навели сюда».
import { app } from './main.js';
import { ground } from './pick.js';
import { $, clamp, calm } from './dom.js';
const D2R = Math.PI / 180;

export function input({ tap, twice, hover, key, moved }) {
  const el = $('#gl'), P = new Map(); let start = null, far = false, pinch = null, spin = [0, 0], last = 0, lastTap = 0, tapTimer = 0, zoomTo = null;
  const rig = () => app.rig, at = e => { const b = el.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
  const perPx = () => rig().walk.fov * D2R / app.vh * 1.12;

  const pan = (a, b) => {           // тянем точку под пальцем за собой
    const r = rig(), o = r[r.mode], z = o.t[2], p = ground(app, ...a, z), q = ground(app, ...b, z); if (!p || !q) return;
    o.t = [clamp(o.t[0] + clamp(p[0] - q[0], -1, 1), r.bx[0] - 1, r.bx[2] + 1), clamp(o.t[1] + clamp(p[1] - q[1], -1, 1), r.bx[1] - 1, r.bx[3] + 1), z]; r.apply();
  };
  const zoom = (k, at) => {
    const r = rig(); if (r.mode === 'walk') { const w = r.walk; r.route = null; zoomTo = clamp((zoomTo ?? w.fov) * k, 24, 92); }
    else { const o = r[r.mode], z = o.t[2], p = ground(app, ...at, z); o.size = clamp(o.size * k, 1.2, 16); r.apply(); const q = ground(app, ...at, z); if (p && q) { o.t = [clamp(o.t[0] + p[0] - q[0], r.bx[0] - 1, r.bx[2] + 1), clamp(o.t[1] + p[1] - q[1], r.bx[1] - 1, r.bx[3] + 1), z]; r.apply(); } }
    app.dirty();
  };

  el.addEventListener('pointerdown', e => {
    if (!app.ready || rig().tr) return; el.focus({ preventScroll: true }); try { el.setPointerCapture(e.pointerId); } catch { /* указатель уже отпущен */ }
    P.set(e.pointerId, at(e)); spin = [0, 0]; if (P.size === 1) { start = { p: at(e), t: performance.now(), b: e.button || (e.shiftKey ? 2 : 0) }; far = false; } else { far = true; const [a, b] = [...P.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), c: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] }; }
  });
  el.addEventListener('pointermove', e => {
    if (!app.ready) return; const p = at(e); if (!P.has(e.pointerId)) { if (e.pointerType === 'mouse') hover(p); return; }
    const o = P.get(e.pointerId), dx = p[0] - o[0], dy = p[1] - o[1]; P.set(e.pointerId, p); if (!start) return;
    if (P.size >= 2 && pinch) { const [a, b] = [...P.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]), c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; if (d > 8) zoom(pinch.d / d, c); if (rig().mode !== 'walk') pan(pinch.c, c); pinch = { d, c }; app.dirty(); moved(); return; }
    if (!far && Math.hypot(p[0] - start.p[0], p[1] - start.p[1]) < (e.pointerType === 'mouse' ? 4 : 9)) return; if (!far) { far = true; el.classList.add('turn'); hover(null); }
    const r = rig(); if (r.mode === 'walk') { const k = perPx(); r.look(-dx * k, dy * k); const n = performance.now(), dt = Math.max(8, n - last) / 1000; last = n; spin = [clamp(-dx * k / dt, -3, 3), clamp(dy * k / dt, -3, 3)]; }
    else if (r.mode === 'plan' || start.b) pan(o, p); else { r.model.az += dx * .0052; r.model.el = clamp(r.model.el + dy * .0045, 12 * D2R, 88 * D2R); } app.dirty(); moved();
  });
  const up = e => {
    if (!P.has(e.pointerId)) return; P.delete(e.pointerId); if (P.size) { pinch = null; const q = [...P.values()][0]; start = { p: q, t: 0, b: 0 }; return; } el.classList.remove('turn'); if (performance.now() - last > 60 || calm()) spin = [0, 0];
    if (!far && start && e.type === 'pointerup' && performance.now() - start.t < 600) { const p = start.p, n = performance.now(); if (n - lastTap < 320 && twice(p)) lastTap = 0; else { lastTap = n; tap(p, e); } } start = null; pinch = null;
  };
  el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up); el.addEventListener('pointerleave', () => hover(null)); el.addEventListener('contextmenu', e => e.preventDefault());
  el.addEventListener('wheel', e => { e.preventDefault(); if (!app.ready || rig().tr) return; zoom(Math.exp(clamp(e.deltaY * (e.deltaMode ? 18 : 1), -120, 120) * (e.ctrlKey ? .008 : .0016)), at(e)); moved(); }, { passive: false });
  for (const g of ['gesturestart', 'gesturechange']) el.addEventListener(g, e => e.preventDefault());

  const K = { KeyW: 'w', ArrowUp: 'w', KeyS: 's', ArrowDown: 's', KeyA: 'a', KeyD: 'd', ArrowLeft: 'l', ArrowRight: 'r', KeyQ: 'l', KeyE: 'r', ShiftLeft: 'shift', ShiftRight: 'shift' };
  addEventListener('keydown', e => {
    if (!app.ready || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.getAttribute?.('role') === 'slider') return; const k = K[e.code], r = rig();
    if (k && (r.mode === 'walk' || k === 'shift')) { if (e.code.startsWith('Arrow') && e.target !== el && e.target !== document.body) return; r.keys[k] = 1; app.dirty(); if (k !== 'shift') { e.preventDefault(); hover(null); moved(); } }
    else if (k && r.mode === 'model' && (k === 'l' || k === 'r')) { r.model.az += k === 'l' ? .16 : -.16; app.dirty(); e.preventDefault(); } else if (!e.repeat && key(e)) e.preventDefault();
  });
  addEventListener('keydown', e => { if (e.key === 'Tab') document.body.dataset.tab = 1; }, true); addEventListener('pointerdown', () => { delete document.body.dataset.tab; }, true);      // рамка вокруг вида нужна только тем, кто ходит табом
  addEventListener('keyup', e => { const k = K[e.code]; if (k && app.rig) delete rig().keys[k]; }); addEventListener('blur', () => { if (app.rig) { rig().keys = {}; rig().stick = [0, 0]; } });

  const st = $('#stick'), nob = st.firstElementChild; let sid = null; const sm = e => { const b = st.getBoundingClientRect(); let x = (e.clientX - b.left) / b.width * 2 - 1, y = (e.clientY - b.top) / b.height * 2 - 1; const l = Math.hypot(x, y); if (l > 1) { x /= l; y /= l; } nob.style.transform = `translate(${x * 30}px,${y * 30}px)`; const q = v => Math.abs(v) < .16 ? 0 : v; rig().stick = [q(x) * .8, q(y) * .85]; app.dirty(); moved(); };
  st.addEventListener('pointerdown', e => { if (!app.ready) return; sid = e.pointerId; st.setPointerCapture(sid); sm(e); e.preventDefault(); }); st.addEventListener('pointermove', e => { if (e.pointerId === sid) sm(e); }); for (const n of ['pointerup', 'pointercancel']) st.addEventListener(n, () => { sid = null; nob.style.transform = ''; if (app.rig) rig().stick = [0, 0]; });

  // плавность: инерция взгляда и зум
  app.anim = dt => {
    let mv = false; const r = rig(), w = r.walk;
    if (r.mode === 'walk' && !P.size && (Math.abs(spin[0]) > .02 || Math.abs(spin[1]) > .02)) { r.look(spin[0] * dt, spin[1] * dt); const k = Math.exp(-dt * 5.5); spin = [spin[0] * k, spin[1] * k]; mv = true; }
    if (zoomTo != null) { if (r.route || r.mode !== 'walk') zoomTo = null; else { const s = w.shift * Math.tan(w.fov * D2R / 2); w.fov += (zoomTo - w.fov) * (1 - Math.exp(-dt * 12)); w.shift = s / Math.tan(w.fov * D2R / 2); mv = true; if (Math.abs(zoomTo - w.fov) < .02) zoomTo = null; } }
    return mv;
  };
  return { stop() { spin = [0, 0]; zoomTo = null; } };
}
