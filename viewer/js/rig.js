// Камера: прогулка, макет и план описаны одинаково — точка, направление, охват кадра, угол зрения.
// Поэтому переход между ними — просто плавное движение чисел.
import * as T from '../vendor/three.js';
const gap = (a, b, p) => { const l = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2, t = l ? Math.min(1, Math.max(0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / l)) : 0; return Math.hypot(a[0] + (b[0] - a[0]) * t - p[0], a[1] + (b[1] - a[1]) * t - p[1]); };
const clamp = (x, a, b) => Math.min(b, Math.max(a, x)), lerp = (a, b, t) => a + (b - a) * t, D2R = Math.PI / 180;
const ang = (a, b, t) => { let d = (b - a) % (2 * Math.PI); if (d > Math.PI) d -= 2 * Math.PI; if (d < -Math.PI) d += 2 * Math.PI; return a + d * t; };
// лист плана вместе с размерными линиями, м: по нему же чертится загрузка
export function sheetBox(shell, aspect) { const X = shell.map(p => p[0] / 1000), Y = shell.map(p => p[1] / 1000), e = aspect < .8 ? 2.7 : 2.5; return [Math.max(...X) - Math.min(...X) + e, Math.max(...Y) - Math.min(...Y) + e]; }
export const ease = t => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;

export class Nav {     // проходимость: поле расстояний до ближайшего предмета, шаг 5 см
  constructor(n, d) { Object.assign(this, n); this.d = d; this.r = .19; }
  at(x, y) { const u = (x - this.x) / this.res - .5, v = (y - this.y) / this.res - .5, i = Math.floor(u), j = Math.floor(v), f = u - i, g = v - j, q = (a, b) => a < 0 || b < 0 || a >= this.w || b >= this.h ? 0 : this.d[b * this.w + a] / 100; return lerp(lerp(q(i, j), q(i + 1, j), f), lerp(q(i, j + 1), q(i + 1, j + 1), f), g); }
  push(x, y, r = this.r) { for (let k = 0; k < 6; k++) { const d = this.at(x, y); if (d >= r) break; const e = .03, gx = this.at(x + e, y) - this.at(x - e, y), gy = this.at(x, y + e) - this.at(x, y - e), l = Math.hypot(gx, gy); if (l < 1e-5) break; const s = Math.min(r - d + .002, .06); x += gx / l * s; y += gy / l * s; } return [x, y]; }
  nearest(x, y, r = this.r + .02) { let b = null, m = 1e9; for (let j = 0; j < this.h; j++) for (let i = 0; i < this.w; i++) if (this.d[j * this.w + i] / 100 >= r) { const X = this.x + (i + .5) * this.res, Y = this.y + (j + .5) * this.res, q = (X - x) ** 2 + (Y - y) ** 2; if (q < m) { m = q; b = [X, Y]; } } return b; }
  path(a, b) {          // A* по клеткам, потом спрямление
    const W = this.w, H = this.h, R = this.r * 100, ix = p => clamp(Math.floor((p[0] - this.x) / this.res), 0, W - 1) + clamp(Math.floor((p[1] - this.y) / this.res), 0, H - 1) * W; const s = ix(this.nearest(...a)), e = ix(this.nearest(...b)), g = new Float32Array(W * H).fill(1e9), from = new Int32Array(W * H).fill(-1), done = new Uint8Array(W * H), ex = e % W, ey = (e / W) | 0, h = i => Math.hypot(i % W - ex, ((i / W) | 0) - ey), Q = [[h(s), s]]; g[s] = 0;
    const up = () => { let i = Q.length - 1; while (i) { const p = (i - 1) >> 1; if (Q[p][0] <= Q[i][0]) break;[Q[p], Q[i]] = [Q[i], Q[p]]; i = p; } }, pop = () => { const t = Q[0], l = Q.pop(); if (Q.length) { Q[0] = l; let i = 0; for (;;) { let c = 2 * i + 1; if (c >= Q.length) break; if (c + 1 < Q.length && Q[c + 1][0] < Q[c][0]) c++; if (Q[i][0] <= Q[c][0]) break;[Q[c], Q[i]] = [Q[i], Q[c]]; i = c; } } return t; };
    while (Q.length) { const [, i] = pop(); if (done[i]) continue; done[i] = 1; if (i === e) break; const x = i % W, y = (i / W) | 0; for (let dy = -1; dy < 2; dy++) for (let dx = -1; dx < 2; dx++) { if (!dx && !dy) continue; const X = x + dx, Y = y + dy, j = Y * W + X; if (X < 0 || Y < 0 || X >= W || Y >= H || done[j] || this.d[j] < R) continue; const c = g[i] + Math.hypot(dx, dy) * (1 + Math.max(0, 45 - this.d[j]) * .035); if (c < g[j]) { g[j] = c; from[j] = i; Q.push([c + h(j), j]); up(); } } }
    if (from[e] < 0 && e !== s) return null; const P = []; for (let i = e; i >= 0; i = from[i]) P.push([this.x + (i % W + .5) * this.res, this.y + (((i / W) | 0) + .5) * this.res]); P.reverse(); P[0] = a.slice(0, 2);
    const clear = (p, q) => { const n = Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / .04); for (let k = 0; k <= n; k++) if (this.at(lerp(p[0], q[0], k / n), lerp(p[1], q[1], k / n)) < this.r - .005) return false; return true; }, O = [P[0]]; let i = 0; while (i < P.length - 1) { let j = P.length - 1; while (j > i + 1 && !clear(P[i], P[j])) j--; O.push(P[j]); i = j; } return O;
  }
}

export class Rig {
  constructor(world, nav) {
    this.w = world; this.nav = nav; this.cam = new T.PerspectiveCamera(50, 1, .03, 200); this.cam.matrixAutoUpdate = false; this.cam.up.set(0, 0, 1); this.mode = 'walk'; this.aspect = 1.6; this.eye = 1.6;
    this.walk = { x: 0, y: 0, z: 1.55, yaw: 0, pitch: 0, fov: 50, shift: 0, gate: null }; const s = world.D.shell, X = s.map(p => p[0] / 1000), Y = s.map(p => p[1] / 1000); this.bx = [Math.min(...X), Math.min(...Y), Math.max(...X), Math.max(...Y)]; const c = this.mid = [(this.bx[0] + this.bx[2]) / 2, (this.bx[1] + this.bx[3]) / 2]; this.rad = Math.hypot(this.bx[2] - this.bx[0], this.bx[3] - this.bx[1]) / 2 + 1.6;
    this.model = { t: [c[0], c[1], .9], az: -28 * D2R, el: 47 * D2R, size: 9.6, fov: 24 }; this.plan = { t: [c[0], c[1], 1.1], az: 0, el: 90 * D2R, size: 9.4, fov: 3 }; this.home = JSON.parse(JSON.stringify({ model: this.model, plan: this.plan })); this.v = [0, 0]; this.keys = {}; this.stick = [0, 0]; this.route = null; this.fly = null; this.tr = null; this.inset = [0, 0, 0, 0];   // доли экрана, занятые штампом и инструментами: слева, сверху, справа, снизу
  }
  // вертикальный угол под форму экрана; asp — пропорции кадра, для которого задан угол
  fit(f, asp = 1.6) { const v = 2 * Math.atan(Math.tan(f * D2R / 2) / asp) / D2R; return clamp(Math.max(v, 2 * Math.atan(Math.tan(Math.min(f, 54) / 2 * D2R) / this.aspect) / D2R), 30, 84); }
  generic(m) {
    if (m === 'walk') { const w = this.walk, D = 2.6, cp = Math.cos(w.pitch), d = [Math.sin(w.yaw) * cp, Math.cos(w.yaw) * cp, Math.sin(w.pitch)]; return { t: [w.x + d[0] * D, w.y + d[1] * D, w.z + d[2] * D], az: w.yaw, el: -w.pitch, size: 2 * D * Math.tan(w.fov * D2R / 2), fov: w.fov, shift: w.shift, near: this.near() }; }
    const o = this[m], k = this.frame(m), I = this.inset[m] || this.inset; return { t: o.t, az: o.az, el: o.el, size: o.size * k, fov: o.fov, shift: 0, px: I[2] - I[0], py: I[1] - I[3] };
  }
  // во сколько раз раздвинуть кадр, чтобы лист целиком лёг между штампом и инструментами
  frame(m) {
    const [l, t, r, b] = this.inset[m] || this.inset, s = this.home[m].size; if (m === 'plan') { const [a, c] = sheetBox(this.w.D.shell, this.aspect), [W, H] = this.turned() ? [c, a] : [a, c]; return Math.max(H / s / (1 - t - b), W / s / this.aspect / (1 - l - r)); }
    const key = [l, t, r, b, this.aspect].map(v => v.toFixed(4)).join(); if (this._f?.key === key) return this._f.k; const o = this.home.model, ce = Math.cos(o.el), se = Math.sin(o.el), f = [Math.sin(o.az) * ce, Math.cos(o.az) * ce, -se], up = [Math.sin(o.az) * se, Math.cos(o.az) * se, ce], q = [Math.cos(o.az), -Math.sin(o.az), 0], T0 = Math.tan(o.fov * D2R / 2), dot = (a, c) => a[0] * c[0] + a[1] * c[1] + a[2] * c[2], P = this.w.D.shell.flatMap(p => [0, 2.6].map(z => [p[0] / 1000, p[1] / 1000, z]));
    let S = 10, c = [...o.t0 || o.t]; for (let i = 0; i < 12; i++) { const D = S / 2 / T0; let x0 = 9, x1 = -9, y0 = 9, y1 = -9; for (const p of P) { const v = p.map((e, j) => e - c[j]), z = D + dot(f, v), X = dot(q, v) / z / T0 / this.aspect, Y = dot(up, v) / z / T0; x0 = Math.min(x0, X); x1 = Math.max(x1, X); y0 = Math.min(y0, Y); y1 = Math.max(y1, Y); } const mx = (x0 + x1) / 2 * S / 2 * this.aspect, my = (y0 + y1) / 2 * S / 2; c = c.map((e, j) => e + q[j] * mx + up[j] * my); S *= Math.max((x1 - x0) / 2 / (1 - l - r), (y1 - y0) / 2 / (1 - t - b)); }
    const same = this.model.t.every((e, i) => Math.abs(e - o.t[i]) < 1e-6); o.t0 ||= o.t; o.t = c; if (same) this.model.t = [...c]; this._f = { key, k: S / s }; return S / s;
  }
  // на узком экране вытянутый план лежит боком: так он вдвое крупнее
  turn() { const b = this.bx, on = this.aspect < .8 && b[2] - b[0] > b[3] - b[1]; if (on !== this.turned()) { this.plan.az = on ? -Math.PI / 2 : 0; this.plan.t = [...this.home.plan.t]; this.plan.size = this.home.plan.size; return true; } }
  turned() { return Math.abs(this.plan.az) > .1; }
  setMode(m, dur = 1.5) { if (m === this.mode && !this.tr) return; if (m === 'plan') this.turn(); this.tr = dur > 0 ? { a: this.last || this.generic(this.mode), t: 0, dur } : null; this.mode = m; this.route = this.fly = null; this.v = [0, 0]; }

  goTo(p, o = {}) {      // пройти к точке по полу
    const w = this.walk, s = w.gate && this.inside(w.gate), P = this.nav.path(s || [w.x, w.y], p); if (!P) return false; if (P.length < 2) P.push(p.slice(0, 2)); if (s) P.unshift([w.x, w.y]); let L = 0; const S = [0]; for (let i = 1; i < P.length; i++) { L += Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]); S.push(L); }
    if (L < .05 && !o.yaw) return false; this.route = { P, S, L, t: 0, dur: o.dur || clamp(.55 + L * .42, .7, 4.2), a: { ...w }, yaw: o.yaw, pitch: o.pitch, fov: o.fov, shift: o.shift, z: o.z, look: o.look !== false, end: o.end, gate: o.gate, doors: this.w.doors.filter(d => P.some((q, i) => i && gap(P[i - 1], q, d.c) < .4)) }; return true;
  }
  // ракурс из проекта: вертикали прямые, наклон и сдвиг кадра заменены сдвигом объектива.
  // Дизайнер ставит камеру за стеной комнаты и отрезает всё, что ближе секущей плоскости. gate — эта плоскость
  shot(v) {
    const [px, py, pz] = v.pos.map(q => q / 1000), [lx, ly, lz] = v.look.map(q => q / 1000), dx = lx - px, dy = ly - py, h = Math.hypot(dx, dy), n = [dx / h, dy / h], c = (v.clip || 0) / 1000;
    return { x: px, y: py, z: pz, yaw: Math.atan2(dx, dy), up: (lz - pz) / h + 2 * (v.shift || 0) * Math.tan(v.fov * D2R / 2) / (v.aspect || 1.6), gate: c > .05 ? { q: [px + n[0] * c, py + n[1] * c], n, room: v.room } : null };
  }
  view(v, fly = true) { const p = this.shot(v), fov = this.fit(v.fov, v.aspect); this.pose({ ...p, fov, shift: p.up / Math.tan(fov * D2R / 2) }, fly); }
  // встать в точку: пешком по комнатам или сразу
  pose(o, fly = true) {
    const to = { yaw: o.yaw, pitch: o.pitch || 0, fov: o.fov, shift: o.shift || 0, z: o.z }, end = [o.x, o.y], gate = o.gate || null;
    if (!fly || !this.goTo(gate ? this.inside(gate) : end, { ...to, look: false, end, gate })) { Object.assign(this.walk, { x: o.x, y: o.y, gate, ...to }); this.route = null; }
  }
  // место в комнате сразу за секущей плоскостью, где можно стоять
  inside(g) {
    if (g.at) return g.at; const N = this.nav, t = [g.q[0] + g.n[0] * .4, g.q[1] + g.n[1] * .4]; let b = null, m = 1e9;
    for (let j = 0; j < N.h; j++) for (let i = 0; i < N.w; i++) { if (N.d[j * N.w + i] / 100 < N.r + .03) continue; const x = N.x + (i + .5) * N.res, y = N.y + (j + .5) * N.res, q = (x - t[0]) ** 2 + (y - t[1]) ** 2; if (q < m && (x - g.q[0]) * g.n[0] + (y - g.q[1]) * g.n[1] > .1 && this.w.roomAt(x, y, .01)?.id === g.room) { m = q; b = [x, y]; } }
    return g.at = b || N.nearest(...t);
  }
  // начал осматриваться с ракурса — входим в комнату
  enter() { const w = this.walk; if (!w.gate || this.route?.enter) return; const t = this.inside(w.gate), L = Math.hypot(t[0] - w.x, t[1] - w.y); this.route = { P: [[w.x, w.y], t], S: [0, L], L, t: 0, dur: clamp(.32 + L * .16, .45, .85), a: { ...w }, look: false, enter: true, doors: [] }; }
  near() { const w = this.walk, g = w.gate; if (!g) return .04; const d = (g.q[0] - w.x) * g.n[0] + (g.q[1] - w.y) * g.n[1]; return Math.max(.04, d / Math.max(.4, Math.sin(w.yaw) * g.n[0] + Math.cos(w.yaw) * g.n[1])); }
  unshift() { const w = this.walk; if (w.shift) { w.pitch = clamp(w.pitch + Math.atan(w.shift * Math.tan(w.fov * D2R / 2)), -1.45, 1.45); w.shift = 0; } }
  look(dx, dy) { this.unshift(); this.enter(); const w = this.walk; w.yaw += dx; w.pitch = clamp(w.pitch + dy, -1.45, 1.45); if (this.route) { this.route.yaw = this.route.pitch = undefined; this.route.look = false; } }

  tick(dt) {
    let mv = false; const w = this.walk;
    if (this.mode === 'walk') {
      const k = this.keys, f = (k.w ? 1 : 0) - (k.s ? 1 : 0) - this.stick[1], s = (k.d ? 1 : 0) - (k.a ? 1 : 0) + this.stick[0], tn = (k.r ? 1 : 0) - (k.l ? 1 : 0);
      if (tn) { this.look(tn * dt * 1.7, 0); mv = true; } const sp = (k.shift ? 2.7 : 1.45), l = Math.max(1, Math.hypot(f, s)); let tx = (Math.sin(w.yaw) * f + Math.cos(w.yaw) * s) / l * sp, ty = (Math.cos(w.yaw) * f - Math.sin(w.yaw) * s) / l * sp; const a = 1 - Math.exp(-dt * 11);
      if (f || s) { this.enter(); if (!this.route?.enter) this.route = null; } if (this.route?.enter) tx = ty = 0; this.v[0] += (tx - this.v[0]) * a; this.v[1] += (ty - this.v[1]) * a; const V = Math.hypot(...this.v);
      if (V > .004) { const n = Math.ceil(V * dt / .03); for (let i = 0; i < n; i++) [w.x, w.y] = this.nav.push(w.x + this.v[0] * dt / n, w.y + this.v[1] * dt / n); w.z += (this.eye - w.z) * Math.min(1, dt * 5); if (f || s) this.unshift(); mv = true; } else this.v = [0, 0];
      const r = this.route; if (r) {
        r.t = Math.min(1, r.t + dt / r.dur); const e = ease(r.t), at = q => { q = clamp(q, 0, r.L); let i = 1; while (i < r.S.length - 1 && r.S[i] < q) i++; const t = (q - r.S[i - 1]) / Math.max(1e-6, r.S[i] - r.S[i - 1]); return [lerp(r.P[i - 1][0], r.P[i][0], t), lerp(r.P[i - 1][1], r.P[i][1], t)]; }, S = e * r.L, p = [0, 0]; for (let j = -3; j <= 3; j++) { const q = at(S + j * .07 * Math.min(1, r.L)); p[0] += q[0] / 7; p[1] += q[1] / 7; } const m = Math.min(1, e * 8, (1 - e) * 8), q = at(S); w.x = lerp(q[0], p[0], m); w.y = lerp(q[1], p[1], m);
        if (r.end) { const m = clamp((e - .8) / .2, 0, 1); if (m > 0) w.gate = r.gate; w.x = lerp(w.x, r.end[0], m); w.y = lerp(w.y, r.end[1], m); }
        if (r.yaw !== undefined) { const mid = r.L > 1.6 && r.t < .62, n = at(S + .8), yt = mid ? Math.atan2(n[0] - w.x, n[1] - w.y) : r.yaw, kk = 1 - Math.exp(-dt * (mid ? 3.2 : 4 + 26 * Math.max(0, r.t - .55))); w.yaw = ang(w.yaw, yt, r.t >= 1 ? 1 : kk); w.pitch = lerp(r.a.pitch, r.pitch || 0, e); w.shift = lerp(r.a.shift, r.shift || 0, e); w.fov = lerp(r.a.fov, r.fov, e); w.z = lerp(r.a.z, r.z ?? this.eye, e); }
        else { if (r.look && r.L > .9 && r.t < .8) { const n = at(S + 1); if (Math.hypot(n[0] - w.x, n[1] - w.y) > .3) w.yaw = ang(w.yaw, Math.atan2(n[0] - w.x, n[1] - w.y), 1 - Math.exp(-dt * 2.4)); } w.z = lerp(w.z, this.eye, Math.min(1, dt * 5)); }
        if (r.t >= 1) this.route = null; mv = true;
      }
      if (w.gate && w.gate !== this.route?.gate && (w.gate.q[0] - w.x) * w.gate.n[0] + (w.gate.q[1] - w.y) * w.gate.n[1] < .02) w.gate = null;
    }
    if (this.tr) { this.tr.t = Math.min(1, this.tr.t + dt / this.tr.dur); if (this.tr.t >= 1) this.tr = null; mv = true; }
    return mv;
  }
  state() {
    const b = this.generic(this.mode); if (!this.tr) return this.last = b; const a = this.tr.a, e = ease(this.tr.t); return this.last = { t: a.t.map((v, i) => lerp(v, b.t[i], e)), az: ang(a.az, b.az, e), el: lerp(a.el, b.el, e), size: Math.exp(lerp(Math.log(a.size), Math.log(b.size), e)), fov: Math.exp(lerp(Math.log(a.fov), Math.log(b.fov), e)), shift: lerp(a.shift || 0, b.shift || 0, e), near: lerp(a.near || .04, b.near || .04, e), px: lerp(a.px || 0, b.px || 0, e), py: lerp(a.py || 0, b.py || 0, e) };
  }
  apply() {
    const s = this.state(), c = this.cam, D = s.size / 2 / Math.tan(s.fov * D2R / 2), ce = Math.cos(s.el), se = Math.sin(s.el), f = [Math.sin(s.az) * ce, Math.cos(s.az) * ce, -se], up = [Math.sin(s.az) * se, Math.cos(s.az) * se, ce], r = [Math.cos(s.az), -Math.sin(s.az), 0], p = s.t.map((v, i) => v - f[i] * D);
    c.matrixWorld.set(r[0], up[0], -f[0], p[0], r[1], up[1], -f[1], p[1], r[2], up[2], -f[2], p[2], 0, 0, 0, 1); c.matrix.copy(c.matrixWorld); c.position.set(...p); c.matrixWorldInverse.copy(c.matrixWorld).invert(); c.matrixWorldAutoUpdate = false;
    const R = this.rad, near = D > R + 2 ? D - R : Math.max(.04, s.near || 0), far = D > R + 2 ? D + R + 3 : 160, h = near * Math.tan(s.fov * D2R / 2), sh = h * (s.shift || 0), W = h * this.aspect, ox = (s.px || 0) * W, oy = (s.py || 0) * h; c.projectionMatrix.makePerspective(-W + ox, W + ox, h + sh + oy, -h + sh + oy, near, far); c.projectionMatrixInverse.copy(c.projectionMatrix).invert(); c.fov = s.fov; c.near = near; c.far = far; this.dist = D; return c;
  }
  pos() { return this.cam.position; }
}
