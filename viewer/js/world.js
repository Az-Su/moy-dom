// Сцена: материалы, сетки, комнаты.
import * as T from '../vendor/three.js';
import * as SH from './shaders.js';
import { decodeGeo } from './load.js';

const v3 = (a = 0, b = 0, c = 0) => new T.Vector3(a, b, c);
export const lin = h => { const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return v3(...c); };
export function kelvin(k) { const t = k / 100, r = t <= 66 ? 255 : 329.7 * (t - 60) ** -.1332, g = t <= 66 ? 99.47 * Math.log(t) - 161.12 : 288.12 * (t - 60) ** -.0755, b = t >= 66 ? 255 : t <= 19 ? 0 : 138.52 * Math.log(t - 10) - 305.04, c = [r, g, b].map(x => Math.min(255, Math.max(0, x)) / 255).map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4), m = Math.max(...c); return v3(...c.map(x => x / m)); }

const u = v => ({ value: v });
export const G = {   // общие для всех материалов
  uExp: u(1), uRaw: u(0), uCut: u(99), uFade: u(1), uFrame: u(0), uSplitX: u(1e9), uSunDir: u(v3(0, -1, .5)), uSunCol: u(v3()), tSh: u(null), tTr: u(null), uShM: u(new T.Matrix4()), uShR: u(.0011), uInk: u(v3(.004, .005, .007)), uInk2: u(v3(.02, .022, .026)), uLid: u(v3(.4, .4, .4)), uLid2: u(v3(.2, .2, .2)),
  uLampWB: u(v3(1, 1, 1)), uShell: u(v3(1, 1, 1)), uShellA: u(0), uDay: u(1), uZen: u(v3(1, 1, 1)), uHor: u(v3(1, 1, 1)), uGlow: u(v3()), uSkySun: u(v3(0, -1, .5)), uCityTint: u(v3(1, 1, 1)), uCityNight: u(v3()), uHaze: u(v3()), tCityD: u(null), tCityN: u(null), uOut: u(1), uShift: u(v3()), uSee: u(1),
};
export const LM = { S: u(null), F: u(null), size: u(2048) };

// фигуры с дырами в плоскости z = 0
function flat(polys) {
  const P = [], I = [];
  for (const poly of polys) { const v = poly.map(r => r.map(p => new T.Vector2(p[0], p[1]))), h = v.slice(1), f = T.ShapeUtils.triangulateShape(v[0], h), b = P.length / 3; for (const r of [v[0], ...h]) for (const p of r) P.push(p.x, p.y, 0); for (const t of f) I.push(b + t[0], b + t[1], b + t[2]); }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(P), 3)); g.setIndex(I); return g;
}

export class World {
  constructor(D, Q) {
    this.D = D; this.Q = Q; this.scene = new T.Scene(); this.meshes = []; this.mats = new Map(); this.byObj = D.objects.map(() => []); this.tex = {}; this.rooms = {}; this.env = {};
    const H = D.project.ceiling / 1000;
    D.rooms.forEach((r, i) => {
      const x = r.poly.map(p => p[0] / 1000), y = r.poly.map(p => p[1] / 1000), z = (r.ceilingHeight || D.project.ceiling) / 1000;
      this.rooms[r.id] = { ...r, i, H: z, x0: Math.min(...x), x1: Math.max(...x), y0: Math.min(...y), y1: Math.max(...y), P: r.poly.map(p => [p[0] / 1000, p[1] / 1000]), area: r.area || this.area(r.poly) / 1e6 };
      this.env[r.id] = { tEnv: u(null), uB0: u(v3(Math.min(...x), Math.min(...y), 0)), uB1: u(v3(Math.max(...x), Math.max(...y), z)), uProbe: u(v3(r.probe[0] / 1000, r.probe[1] / 1000, (r.probe[2] ?? 1450) / 1000)), uGain: u(v3(1, 1, 1)) };
    });
    this.H = H; this.top = Math.floor(H * 10 - 1.5) / 10;      // макет открыт сверху на этой высоте
  }
  area(p) { let s = 0; p.forEach((a, i) => { const b = p[(i + 1) % p.length]; s += a[0] * b[1] - a[1] * b[0]; }); return Math.abs(s / 2); }
  // комната под точкой; в проёме — та, что ближе
  roomAt(x, y, near = .2) {
    let best = null, m = near; for (const k in this.rooms) {
      const r = this.rooms[k], P = r.P; if (x < r.x0 - near || x > r.x1 + near || y < r.y0 - near || y > r.y1 + near) continue; let c = false;
      for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const [a, b] = P[i], [u, v] = P[j]; if (b > y !== v > y && x < (u - a) * (y - b) / (v - b) + a) c = !c; const l = (u - a) ** 2 + (v - b) ** 2, t = Math.min(1, Math.max(0, ((x - a) * (u - a) + (y - b) * (v - b)) / l)), d = Math.hypot(a + (u - a) * t - x, b + (v - b) * t - y); if (d < m) { m = d; best = r; } }
      if (c) return r;
    } return best;
  }

  // двери испечены закрытыми и открываются поворотом вокруг петель
  hinge() {
    const D = {}; this.doors = []; for (const m of this.meshes) { const o = m.obj; if (!o.door) continue; const w = this.D.openings.find(q => q.id === o.door), r = w.rect, d = D[o.door] ||= { id: o.door, c: [(r[0] + r[2]) / 2000, (r[1] + r[3]) / 2000], pivot: o.pivot, swing: o.swing, a: 0, to: 0, parts: [] }; d.parts.push(m); if (!this.doors.includes(d)) this.doors.push(d); }
  }
  turn(d, a, shadows) {
    d.a = a; const c = Math.cos(a * d.swing), s = Math.sin(a * d.swing), [x, y] = d.pivot, M = new T.Matrix4().set(c, -s, 0, x - c * x + s * y, s, c, 0, y - s * x - c * y, 0, 0, 1, 0, 0, 0, 0, 1);
    for (const m of d.parts) for (const q of [m, shadows?.get(m)]) if (q) { q.matrix.copy(M); q.matrixWorldNeedsUpdate = true; q.moved = a > 0; }
  }

  // ---- текстуры: сначала однотонная заглушка, картинка подменяется по мере загрузки
  texture(key, kind) {
    const id = key + kind; if (this.tex[id]) return this.tex[id];
    const px = kind === 'c' ? [200, 192, 182, 255] : kind === 'n' ? [128, 128, 150, 255] : [0, 0, 0, 255];
    const t = new T.DataTexture(new Uint8Array(px), 1, 1, T.RGBAFormat); t.colorSpace = kind === 'c' ? T.SRGBColorSpace : T.NoColorSpace; t.needsUpdate = true; return this.tex[id] = { value: t, key, kind };
  }
  setTexture(ref, im, aniso) {
    const t = new T.Texture(im); t.colorSpace = ref.kind === 'c' ? T.SRGBColorSpace : T.NoColorSpace; t.wrapS = t.wrapT = T.RepeatWrapping; t.anisotropy = aniso; t.minFilter = T.LinearMipmapLinearFilter; t.magFilter = T.LinearFilter; t.generateMipmaps = true; t.flipY = false; t.needsUpdate = true; ref.value.dispose(); ref.value = t; return t;
  }

  material(key, atlas, room, kind, side) {
    const id = [key, atlas, room, kind, side].join('|'); if (this.mats.has(id)) return this.mats.get(id);
    const r = this.D.materials[key] || {}, E = this.env[room], g = {}; for (const k in G) g[k] = G[k];
    const common = { ...g, ...E, uTint: u((r.color ? lin(r.color) : v3(1, 1, 1)).multiplyScalar(r.gain || 1)) }; let m;
    if (kind === 'emit' || 'emit' in r) {
      m = new T.ShaderMaterial({ uniforms: { ...common, uTint: u(v3(.8, .78, .74)), uEmit: u((r.hue ? lin(r.hue) : kelvin(r.kelvin || 2700)).multiplyScalar(r.emit || 20)), uOn: u(0), uLimb: u(r.limb || 0), uTile: u(1) }, defines: r.recess ? { RECESS: (r.recess / 1000).toFixed(4) } : r.glow ? { GLOW: r.glow.toFixed(4), EVEN: (r.even || 0).toFixed(4), ...(r.grain ? { GRAIN: r.grain.toFixed(3) } : {}) } : {}, vertexShader: SH.MAT_VERT, fragmentShader: SH.EMIT_FRAG, ...(r.glow ? { transparent: true, depthWrite: false, blending: T.CustomBlending, blendSrc: T.OneFactor, blendDst: T.OneMinusSrcAlphaFactor } : {}) }); m.lamp = { room, group: r.group };
    } else if (r.glass) m = new T.ShaderMaterial({ uniforms: { ...common, tPlane: u(null), uPlaneM: u(new T.Matrix4()), uPlaneOn: u(0), uTintA: u(key === 'glass' ? 0 : .015) }, vertexShader: SH.MAT_VERT, fragmentShader: SH.GLASS_FRAG, side: T.DoubleSide, transparent: true, depthWrite: false, blending: T.CustomBlending, blendSrc: T.OneFactor, blendDst: T.OneMinusSrcAlphaFactor });
    else if (r.mirror) m = new T.ShaderMaterial({ uniforms: { ...common, tPlane: u(null), uPlaneM: u(new T.Matrix4()), uPlaneOn: u(0) }, vertexShader: SH.MAT_VERT, fragmentShader: SH.MIRROR_FRAG });
    else {
      const d = { N_SH: this.Q.shadowTaps }, un = { ...common, uTint2: u(v3(1, 1, 1)), uTile: u(1 / (r.tile || 1)), uFlat: u(r.flat || 0), uRough: u(r.rough ?? .6), uMetal: u(r.metal || 0), uOcc: u(r.occ ?? 1), uThru: u(r.thru || 0), uBump: u(r.tex ? 1 : 0), uSide: u(0), tLM: LM[atlas || 'F'], uLmSize: LM.size };
      un.uTint2.value.copy(un.uTint.value);
      if (r.tex) { d.TEX = 1; un.tC = this.texture(r.tex, 'c'); d.NRM = 1; un.tN = this.texture(r.tex, 'n'); if (r.rough == null) un.uRough.value = -1; if (r.metalTex) { d.METALTEX = 1; un.tM = this.texture(r.tex, 'm'); } }
      if (r.alpha) d.ALPHA = 1; if (r.slat) d.SLAT = r.slat.toFixed(4); if (r.sheer) { d.SHEER = 1; delete d.NRM; un.uSheer = u(+(r.see || r.sheer)); } if (r.plane) { d.PLANE = 1; un.tPlane = u(null); un.uPlaneM = u(new T.Matrix4()); un.uPlaneOn = u(0); } if (r.sheer || r.alpha || r.two || side) d.TWOSIDE = 1; if (this.Q.bicubic && atlas === 'S') d.BICUBIC = 1;
      m = new T.ShaderMaterial({ uniforms: un, defines: d, vertexShader: SH.MAT_VERT, fragmentShader: SH.MAT_FRAG, side: d.TWOSIDE ? T.DoubleSide : T.FrontSide });
      if (r.sheer) Object.assign(m, { transparent: true, depthWrite: false, blending: T.CustomBlending, blendSrc: T.OneFactor, blendDst: T.OneMinusSrcAlphaFactor });
      if (r.alpha) m.alphaToCoverage = true;
    }
    m.key = key; m.room = room; m.kind = kind; this.mats.set(id, m); return m;
  }

  build(raw) {
    const D = this.D; 
    for (const c of decodeGeo(raw, D.geo)) {
      const o = D.objects[c.obj], key = D.matKeys[c.mat], r = D.materials[key] || {}, g = new T.BufferGeometry();
      g.setAttribute('position', new T.BufferAttribute(c.P, 3)); g.setAttribute('normal', new T.BufferAttribute(c.N, 4, true)); g.setAttribute('uv', new T.BufferAttribute(c.U, 2)); g.setAttribute('aLm', new T.BufferAttribute(c.L, 2, true)); g.setIndex(new T.BufferAttribute(c.I, 1)); g.computeBoundingBox(); g.computeBoundingSphere();
      const me = new T.Mesh(g, this.material(key, o.atlas, o.room, o.kind)); me.matrixAutoUpdate = false; me.obj = o; me.oi = c.obj; me.key = key; me.renderOrder = r.glow ? 2 : r.sheer ? 5 : r.glass ? (key === 'glass' ? 4 : 8) : o.kind === 'mirror' ? 1 : 0; me.visible = !o.variant;
      this.scene.add(me); this.meshes.push(me); this.byObj[c.obj].push(me);
    }
    const uP = [], uI = []; for (const r of D.rooms) { const n = uP.length / 3; for (const p of r.poly) uP.push(p[0] / 1000, p[1] / 1000, -.004); for (const f of T.ShapeUtils.triangulateShape(r.poly.map(p => new T.Vector2(...p)), [])) uI.push(...f.map(i => i + n)); }
    const uG = new T.BufferGeometry(); uG.setAttribute('position', new T.BufferAttribute(new Float32Array(uP), 3)); uG.setIndex(uI); this.scene.add(new T.Mesh(uG, new T.ShaderMaterial({ vertexShader: 'void main(){ gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }', fragmentShader: 'void main(){ gl_FragColor = vec4(.004, .003, .002, 1.); }', side: T.DoubleSide })));      // тёмная основа под полом: в щели между досками иначе светит двор
    for (const o of D.objects) { o.meshes = this.byObj[D.objects.indexOf(o)]; o.c = o.box[0].map((v, i) => (v + o.box[1][i]) / 2); }
    const sh = this.shellGeo(), [solid, edge] = [new T.BufferGeometry(), new T.BufferGeometry()]; solid.setAttribute('position', new T.BufferAttribute(new Float32Array(sh.P), 3)); solid.setAttribute('normal', new T.BufferAttribute(new Float32Array(sh.N), 3)); edge.setAttribute('position', new T.BufferAttribute(new Float32Array(sh.E), 3)); this.shell = solid;
    const mk = (C, g, frag, o) => { const m = new C(g, new T.ShaderMaterial({ uniforms: { uCut: G.uCut, uShell: G.uShell, uShellA: G.uShellA, uInk: G.uInk }, vertexShader: SH.SHELL_VERT, fragmentShader: frag, transparent: true, depthWrite: false, blending: T.CustomBlending, blendSrc: T.OneFactor, blendDst: T.OneMinusSrcAlphaFactor, ...o })); m.frustumCulled = false; m.matrixAutoUpdate = false; m.renderOrder = 12; m.visible = false; this.scene.add(m); return m; };
    this.outer = [mk(T.Mesh, solid, SH.SHELL_FRAG, {}), mk(T.LineSegments, edge, SH.SHELL_LINE, {})];
    this.obj = Object.fromEntries(D.objects.map(o => [o.id, o])); this.hinge();
    this.ceiling = this.meshes.filter(m => m.obj.kind === 'ceiling' || /^(spots|track)/.test(m.obj.id));
    this.sheers = this.meshes.filter(m => (D.materials[m.key] || {}).sheer);
    for (const m of this.sheers) { const [p, g] = this.panes(m.obj.room); if (p.length) { m.material.defines.NPANE = p.length / 3; m.material.uniforms.uPane = u(p); m.material.uniforms.uGate = u(g); } }
    this.caps = new T.Mesh(new T.BufferGeometry(), new T.ShaderMaterial({ uniforms: { uInk: G.uInk, uInk2: G.uInk2, uFade: G.uFade }, vertexShader: SH.MAT_VERT.replace('attribute vec2 aLm;', 'const vec2 aLm = vec2(0.);').replace('uniform float uTile;', 'const float uTile = 1.;'), fragmentShader: SH.CAP_FRAG, side: T.DoubleSide })); this.caps.visible = false; this.caps.frustumCulled = false; this.scene.add(this.caps); this.capZ = -1;
    const lid = (C, frag) => { const m = new C(new T.BufferGeometry(), new T.ShaderMaterial({ uniforms: { uLid: G.uLid, uLid2: G.uLid2, uInk2: G.uInk2, uFade: G.uFade }, vertexShader: SH.LID_VERT, fragmentShader: frag, side: T.DoubleSide })); m.frustumCulled = false; this.caps.add(m); return m; };
    this.lids = lid(T.Mesh, SH.LID_FRAG); this.lids.position.z = -.0015; this.rims = lid(T.LineSegments, SH.RIM_FRAG); this.rims.position.z = .003; this.lidKey = ''; this.lidsAt = [];
  }

  // стёкла окон комнаты: угол и две стороны каждого, края проёма в тех же долях и глубины четырёх рамок (створка спереди и сзади, проём внутри и снаружи). По ним ткань узнаёт, что за ней улица
  panes(room) {
    const P = [], G4 = [], seen = new Set();
    for (const m of this.meshes) if (m.obj.room === room && m.key === 'glass') {
      const at = i => v3().fromBufferAttribute(m.geometry.attributes.position, i), I = m.geometry.index.array, w = this.D.openings.find(w => m.obj.id === w.id + '.glass'); if (!w) continue; const [x0, y0, x1, y1] = w.rect.map(q => q / 1000), [z0, z1] = w.z.map(q => q / 1000);
      for (let i = 0; i < I.length; i += 3) for (let k = 0; k < 3; k++) {
        const o = at(I[i + k]), a = at(I[i + (k + 1) % 3]).sub(o), b = at(I[i + (k + 2) % 3]).sub(o); if (Math.abs(a.dot(b)) > 1e-3 * a.length() * b.length()) continue;
        const c = o.clone().addScaledVector(a, .5).addScaledVector(b, .5), n = a.clone().cross(b).normalize(), id = c.toArray().map(x => x.toFixed(2)).join(); if (seen.has(id) || (this.roomAt(c.x + n.x * .6, c.y + n.y * .6) && this.roomAt(c.x - n.x * .6, c.y - n.y * .6))) continue; seen.add(id);
        const box = [v3(x0, y0, z0), v3(x1, y1, z1)].map(p => p.sub(o)), e = [a, b].map(q => box.map(p => p.dot(q) / q.dot(q)).sort((p, q) => p - q)), s = box.map(p => p.dot(n)).sort((p, q) => p - q);
        P.push(o, a, b); G4.push(new T.Vector4(e[0][0], e[1][0], e[0][1], e[1][1]), new T.Vector4(-.045, .045, s[0], s[1]));
      }
    }
    return [P, G4];
  }

  // наружные стены: для тени (иначе солнце пробивает тонкие плоскости) и для прозрачной оболочки макета
  shellGeo() {
    const S = this.D.shell.map(p => [p[0] / 1000, p[1] / 1000]), P = [], N = [], E = [], top = this.H + .25, bot = -.06; let area = 0; S.forEach((a, i) => { const b = S[(i + 1) % S.length]; area += a[0] * b[1] - a[1] * b[0]; }); if (area < 0) S.reverse();
    S.forEach((a, i) => {
      const b = S[(i + 1) % S.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]), u = [(b[0] - a[0]) / L, (b[1] - a[1]) / L], n = [u[1], -u[0]], at = (s, z) => [a[0] + u[0] * s, a[1] + u[1] * s, z], holes = [];
      for (const o of this.D.openings) { const [x0, y0, x1, y1] = o.rect.map(v => v / 1000), c = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], d = c.map(p => (p[0] - a[0]) * n[0] + (p[1] - a[1]) * n[1]), s = c.map(p => (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]); if (Math.max(...d) > -.008 && Math.max(...d) < .008 && Math.max(...s) > .01 && Math.min(...s) < L - .01) holes.push([Math.min(...s), Math.max(...s), o.z[0] / 1000, o.z[1] / 1000]); }
      const quad = (s0, s1, z0, z1) => { if (s1 - s0 < 1e-4 || z1 - z0 < 1e-4) return; const q = [at(s0, z0), at(s1, z0), at(s1, z1), at(s0, z1)]; for (const k of [0, 1, 2, 0, 2, 3]) { P.push(...q[k]); N.push(n[0], n[1], 0); } }, line = (s0, z0, s1, z1) => E.push(...at(s0, z0), ...at(s1, z1));
      holes.sort((p, q) => p[0] - q[0]); let s = 0; for (const [h0, h1, z0, z1] of holes) { quad(s, h0, bot, top); quad(h0, h1, bot, z0); quad(h0, h1, z1, top); line(h0, z0, h1, z0); line(h0, z1, h1, z1); line(h0, z0, h0, z1); line(h1, z0, h1, z1); s = h1; } quad(s, L, bot, top); line(0, 0, L, 0); line(0, 0, 0, this.H);
    });
    return { P, N, E };
  }

  // разрез стен и мебели на высоте z
  cut(z) {
    G.uCut.value = z; const on = z < 90; this.caps.visible = on; if (!on) return; const c = this.D.cuts.find(c => z > c.z[0] && z <= c.z[1]) || this.D.cuts[this.D.cuts.length - 1], id = this.D.cuts.indexOf(c);
    if (id !== this.capZ) {
      this.capZ = id; const g = flat(c.polys);
      g.setAttribute('normal', new T.BufferAttribute(new Float32Array(g.attributes.position.array.map((_, i) => i % 3 === 2 ? 1 : 0)), 3)); g.setAttribute('uv', new T.BufferAttribute(new Float32Array(g.attributes.position.count * 2), 2)); this.caps.geometry.dispose(); this.caps.geometry = g;
    }
    const L = this.lidsAt = (this.D.lids || []).filter(l => z > l[1] && z <= l[2]), key = L.map(l => l[0] + l[1]).join();
    if (key !== this.lidKey) {
      this.lidKey = key; this.lids.geometry.dispose(); this.lids.geometry = flat(L.flatMap(l => l[3])); const E = []; for (const l of L) for (const poly of l[3]) for (const r of poly) r.forEach((p, i) => { const q = r[(i + 1) % r.length]; E.push(p[0], p[1], 0, q[0], q[1], 0); });
      const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(E), 3)); this.rims.geometry.dispose(); this.rims.geometry = g;
    }
    this.caps.position.z = z - .0015; this.caps.updateMatrixWorld();
  }
}
