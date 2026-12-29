// Свет: солнце по часам, группы ламп по комнатам, сведение карт света, адаптация глаза, отражения комнат.
import * as T from '../vendor/three.js';
import * as SH from './shaders.js';
import { G, LM } from './world.js';
import { sunAt, lum, adapt, skyState, weightsOf, meanE, OUT } from './sky.js';

const u = v => ({ value: v }), clamp = (x, a, b) => Math.min(b, Math.max(a, x));
export { sunAt, lum, adapt };

export class Light {
  constructor(world, R, data) {
    this.w = world; this.R = R; this.data = data; this.gl = R.gl; this.hour = 13.5; this.H = world.D.site.sunHours; this.ids = Object.keys(world.rooms); this.maps = {}; this.dirty = true;
    this.on = {}; this.cur = {}; for (const r of this.ids) { this.on[r] = { general: 0, led: 0, decor: 0 }; this.cur[r] = { general: 0, led: 0, decor: 0 }; }
    this.sunA = this.sunB = null; this.stale = new Set(this.ids); this.wb = [1, 1, 1]; this.exp = 1; this.envRT = {};
    const n = R.Q.lm; LM.size.value = n; this.comp = {};
    for (const A of ['S', 'F']) { const t = new T.WebGLRenderTarget(n, n, { type: T.HalfFloatType, depthBuffer: false, minFilter: T.LinearFilter, magFilter: T.LinearFilter, generateMipmaps: false }); this.comp[A] = t; LM[A].value = t.texture; }
    // прямоугольники объектов
    const un = { uSky: u(new T.Vector3()), uW: u(this.ids.map(() => new T.Vector3())), uHall: u(0) }; for (const k of ['Sky', 'Gen', 'Hall', 'Led', 'Dec', 'SunA', 'SunB']) { un['t' + k] = u(null); un['s' + k] = u(new T.Vector3()); }
    this.cm = new T.ShaderMaterial({ uniforms: un, defines: { NR: this.ids.length }, vertexShader: SH.COMP_VERT, fragmentShader: SH.COMP_FRAG, depthTest: false, depthWrite: false, blending: T.NoBlending }); this.cs = {};
    for (const A of ['S', 'F']) {
      const o = world.D.objects.filter(o => o.atlas === A && !o.variant), g = new T.InstancedBufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]), 3)); g.setIndex([0, 1, 2, 0, 2, 3]); g.instanceCount = o.length;
      g.setAttribute('aRect', new T.InstancedBufferAttribute(new Float32Array(o.flatMap(o => [(o.lm[0] - 2) / 2048, (o.lm[1] - 2) / 2048, (o.lm[2] + 4) / 2048, (o.lm[3] + 4) / 2048])), 4)); g.setAttribute('aRoom', new T.InstancedBufferAttribute(new Float32Array(o.map(o => this.ids.indexOf(o.room))), 1));
      const s = new T.Scene(), m = new T.Mesh(g, this.cm); m.frustumCulled = false; s.add(m); this.cs[A] = s;
    }
    this.initShadow();
    this.cube = new T.WebGLCubeRenderTarget(256, { type: T.HalfFloatType, generateMipmaps: false }); this.cc = new T.CubeCamera(.04, 80, this.cube); world.scene.add(this.cc); this.pm = new T.PMREMGenerator(this.gl);
    this.lamps = [...new Set(world.meshes.map(m => m.material))].filter(m => m.lamp);
  }
  setMap(A, g, im) { const t = new T.Texture(im); t.format = T.RedFormat; t.colorSpace = T.NoColorSpace; t.minFilter = t.magFilter = T.LinearFilter; t.generateMipmaps = false; t.flipY = false; t.needsUpdate = true; (this.maps[A] ||= {})[g] = t; }

  initShadow() {
    const n = this.R.Q.shadow, rt = this.sh = new T.WebGLRenderTarget(n, n, { type: T.UnsignedByteType, minFilter: T.LinearFilter, magFilter: T.LinearFilter, generateMipmaps: false }); rt.depthTexture = new T.DepthTexture(n, n, T.UnsignedIntType); rt.depthTexture.format = T.DepthFormat; rt.depthTexture.compareFunction = T.LessEqualCompare; rt.depthTexture.minFilter = rt.depthTexture.magFilter = T.LinearFilter;
    G.tSh.value = rt.depthTexture; G.tTr.value = rt.texture; this.sc = new T.OrthographicCamera(-1, 1, 1, -1, 0, 30); this.sc.matrixAutoUpdate = false; const s = this.ss = new T.Scene(), mk = (o, un) => new T.ShaderMaterial({ uniforms: { tC: u(null), uA: u(0), uT: u(1), ...un }, vertexShader: SH.SHADOW_VERT, fragmentShader: SH.SHADOW_FRAG, side: T.DoubleSide, ...o });
    const solid = mk({ blending: T.NoBlending }), sheer = mk({ depthWrite: false, transparent: true, blending: T.CustomBlending, blendSrc: T.ZeroFactor, blendDst: T.SrcColorFactor }, { uT: u(.4) }), leafs = {}; this.shOf = new Map();
    for (const m of this.w.meshes) {
      const o = m.obj, r = this.w.D.materials[m.key] || {}; if (['floor', 'emit', 'glass'].includes(o.kind) || r.glass) continue;
      const mat = r.sheer ? sheer : r.alpha ? leafs[m.key] ||= mk({ blending: T.NoBlending }, { tC: this.w.texture(r.tex, 'c'), uA: u(1) }) : solid, q = new T.Mesh(m.geometry, mat); q.matrixAutoUpdate = false; q.frustumCulled = false; q.renderOrder = r.sheer ? 2 : 0; s.add(q); this.shOf.set(m, q);
      if (m.key === 'fabric.drape') {        // ткань тоньше запаса карты теней, и солнце из окна проступало на складках белыми полосами: за портьерой со стороны стены стоит глухой щит
        const [[x0, y0, z0], [x1, y1, z1]] = o.box, k = x1 - x0 < y1 - y0 ? 0 : 1, lo = k ? y0 : x0, hi = k ? y1 : x1, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, out = v => k ? this.w.roomAt(cx, v, 0)?.id !== o.room : this.w.roomAt(v, cy, 0)?.id !== o.room, d = out(hi + .12) ? hi + .04 : out(lo - .12) ? lo - .04 : null; if (d === null) continue;
        const P = k ? [x0, d, z0, x1, d, z0, x1, d, z1, x0, d, z1] : [d, y0, z0, d, y1, z0, d, y1, z1, d, y0, z1], bg = new T.BufferGeometry(); bg.setAttribute('position', new T.BufferAttribute(new Float32Array(P), 3)); bg.setAttribute('uv', new T.BufferAttribute(new Float32Array(8), 2)); bg.setIndex([0, 1, 2, 0, 2, 3]); const b = new T.Mesh(bg, solid); b.matrixAutoUpdate = false; b.frustumCulled = false; q.add(b);
      }
    }
    const wall = new T.Mesh(this.w.shell, solid); wall.matrixAutoUpdate = false; wall.frustumCulled = false; s.add(wall);
    const b = this.w.D.shell, x0 = Math.min(...b.map(p => p[0])) / 1000, x1 = Math.max(...b.map(p => p[0])) / 1000, y0 = Math.min(...b.map(p => p[1])) / 1000, y1 = Math.max(...b.map(p => p[1])) / 1000, h = this.w.H + .25, g = new T.BufferGeometry(), S = b.map(p => new T.Vector2(p[0] / 1000, p[1] / 1000)); g.setAttribute('position', new T.BufferAttribute(new Float32Array(S.flatMap(p => [p.x, p.y, h])), 3)); g.setAttribute('uv', new T.BufferAttribute(new Float32Array(S.length * 2), 2)); g.setIndex(T.ShapeUtils.triangulateShape(S, []).flat()); const rf = new T.Mesh(g, solid); rf.frustumCulled = false; s.add(rf); this.box = [x0, y0, 0, x1, y1, h];
  }

  setHour(h) {
    this.hour = h; const s = this.st = skyState(h, this.H, this.w.D.site); this.sun = s; this.sky = s.sky; this.kf = s.kf;
    G.uSunDir.value.set(...s.dir); G.uSkySun.value.set(...s.dir); G.uSunCol.value.set(...s.col); G.uZen.value.set(...s.zen); G.uHor.value.set(...s.hor); G.uGlow.value.set(...s.glow); G.uCityTint.value.set(...s.tint); G.uCityNight.value.set(...s.night); G.uHaze.value.set(...s.haze); G.uOut.value = OUT; G.uDay.value = Math.min(1, s.sky[1] * 4); this.dirty = this.shadowDirty = true;
  }
  dark() { return this.sun.alt < 1.5; }

  // плавное включение; возвращает true, пока меняется
  tick(dt) {
    let ch = false; for (const r of this.ids) for (const g in this.on[r]) { const a = this.cur[r][g], b = this.on[r][g]; if (a !== b) { const d = dt * 5; this.cur[r][g] = Math.abs(b - a) <= d ? b : a + Math.sign(b - a) * d; ch = true; } }
    if (ch) this.dirty = true; return ch;
  }
  weights() { return Object.fromEntries(this.ids.map(r => [r, weightsOf(this.cur, r)])); }

  composite() {
    const n = this.cm.uniforms, W = this.weights(), S = this.data.scale; n.uSky.value.set(...this.sky); this.ids.forEach((r, i) => n.uW.value[i].set(...W[r])); n.uHall.value = this.cur.hall.general;
    for (const A of ['S', 'F']) {
      const M = this.maps[A] || {}, set = (k, g, w = 1) => { const t = M[g]; n['t' + k].value = t || null; t && w ? n['s' + k].value.set(...S[g][A]).multiplyScalar(w) : n['s' + k].value.set(0, 0, 0); }; set('Sky', 'sky'); set('Gen', 'general'); set('Hall', 'hall'); set('Led', 'led'); set('Dec', 'decor'); const q = this.kf; set('SunA', 'sun-' + (q[0] ? q[0][0] : 0), q[0] ? q[0][1] : 0); set('SunB', 'sun-' + (q[1] ? q[1][0] : 0), q[1] ? q[1][1] : 0);
      this.gl.setRenderTarget(this.comp[A]); this.gl.render(this.cs[A], this.R.fc);
    }
    for (const m of this.lamps) { const r = m.lamp.room, g = m.lamp.group; m.uniforms.uOn.value = this.cur[r] ? this.cur[r][g] : 0; }
    this.gl.setRenderTarget(null);
  }

  shadow() {
    if (G.uSunCol.value.x <= 0) return; const d = new T.Vector3(...this.sun.dir), up = new T.Vector3(0, 0, 1), c = this.sc, m = new T.Matrix4().lookAt(d, new T.Vector3(), up), [x0, y0, z0, x1, y1, z1] = this.box, inv = m.clone().transpose(), lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9], p = new T.Vector3();
    for (const x of [x0, x1]) for (const y of [y0, y1]) for (const z of [z0, z1]) { p.set(x, y, z).applyMatrix4(inv); [p.x, p.y, p.z].forEach((v, i) => { lo[i] = Math.min(lo[i], v); hi[i] = Math.max(hi[i], v); }); }
    c.matrixWorld.copy(m); c.matrixWorldInverse.copy(inv); c.projectionMatrix.makeOrthographic(lo[0], hi[0], hi[1], lo[1], -hi[2] - .05, -lo[2] + .05, this.gl.coordinateSystem); c.projectionMatrixInverse.copy(c.projectionMatrix).invert(); c.matrixWorldAutoUpdate = false;
    G.uShM.value.set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, .5, .5, 0, 0, 0, 1).multiply(c.projectionMatrix).multiply(inv); G.uShR.value = .011 / (hi[0] - lo[0]);
    const g = this.gl; g.setRenderTarget(this.sh); g.setClearColor(0xffffff, 1); g.clear(true, true, false); g.render(this.ss, c); g.setClearColor(0, 0); g.setRenderTarget(null);
  }

  // снять отражение комнаты из её середины
  capture(id) {
    const w = this.w, r = w.rooms[id], cut = G.uCut.value, fade = G.uFade.value, caps = w.caps.visible, sx = G.uSplitX.value; G.uCut.value = 99; G.uRaw.value = 1; G.uFade.value = 1; G.uSplitX.value = 1e9; w.caps.visible = false; w.outer.forEach(m => { m.visible = false; }); this.R.hideFor(true); this.cc.position.copy(w.env[id].uProbe.value); this.cc.updateMatrixWorld();
    // без очистки в кубе остаются соседние комнаты
    const ac = this.gl.autoClear; this.gl.autoClear = true; this.cc.update(this.gl, w.scene); this.gl.autoClear = ac; this.R.hideFor(false); G.uCut.value = cut; G.uRaw.value = 0; G.uFade.value = fade; G.uSplitX.value = sx; w.caps.visible = caps;
    this.envRT[id] = this.pm.fromCubemap(this.cube.texture, this.envRT[id] || null); w.env[id].tEnv.value = this.envRT[id].texture; this.gl.setRenderTarget(null);
  }

  // всё, что нужно пересчитать перед кадром; room — где стоит камера
  update(room, budget = 1) {
    if (this.shadowDirty) { this.shadow(); this.shadowDirty = false; }
    if (this.dirty) { this.composite(); this.dirty = false; this.ids.forEach(r => this.stale.add(r)); }
    if (!this.stale.size) return false; const L = [...this.stale].sort((a, b) => (b === room) - (a === room)); for (const id of L.slice(0, budget)) { this.capture(id); this.stale.delete(id); } return true;
  }

  // средняя освещённость комнаты -> экспозиция и баланс белого, как у привыкшего глаза
  meanE(room) { return meanE(this.data.mean, this.st, this.cur, room); }
  adapt(room) { return adapt(this.meanE(room), this.w.rooms[room].look); }
  // в макете и плане каждую комнату видно так, будто глаз привык именно к ней
  gain(ad, k) { for (const id of this.ids) { const g = this.w.env[id].uGain.value; if (k <= 0) { g.set(1, 1, 1); continue; } const t = this.adapt(id), e = clamp(t.exp / ad.exp, .4, 14) ** (.86 * k); g.set(...t.wb.map((v, i) => e * (v / ad.wb[i]) ** (.8 * k))); } }
}
