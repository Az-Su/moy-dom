// Кадр: сцена -> зеркала -> накопление -> свечение и проявка.
import * as T from '../vendor/three.js';
import * as SH from './shaders.js';
import { G } from './world.js';
const u = v => ({ value: v }), v3 = () => new T.Vector3();

export function quality() {
  const s = { ...(window.__KV_Q || {}) }, touch = matchMedia('(pointer: coarse)').matches, small = Math.min(screen.width, screen.height) < 820;
  const hi = { shadow: 4096, shadowTaps: 16, bicubic: true, msaa: 4, dpr: 2, maxPx: 5.2e6, lm: 2048, tex: 0, planes: 2, planeK: .75, acc: 32, bloom: 5, aniso: 8, mobile: false }, lo = { shadow: 2048, shadowTaps: 8, bicubic: false, msaa: 4, dpr: 2, maxPx: 2.1e6, lm: 1024, tex: 1024, planes: 1, planeK: .5, acc: 16, bloom: 4, aniso: 4, mobile: true };
  return { ...(touch && small ? lo : hi), ...s };
}

export class Render {
  constructor(canvas, Q) {
    this.Q = Q; const g = this.gl = new T.WebGLRenderer({ canvas, antialias: false, alpha: true, depth: false, stencil: false, premultipliedAlpha: true, powerPreference: 'high-performance' });
    g.autoClear = false; g.outputColorSpace = T.LinearSRGBColorSpace; g.toneMapping = T.NoToneMapping; g.setClearColor(0, 0); g.info.autoReset = false; g.sortObjects = true;
    Q.aniso = Math.min(Q.aniso, g.capabilities.getMaxAnisotropy()); this.fc = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    const tri = this.tri = new T.BufferGeometry(); tri.setAttribute('position', new T.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3)); this.fs = new T.Scene(); this.fq = new T.Mesh(tri, null); this.fq.frustumCulled = false; this.fs.add(this.fq);
    const pass = (frag, un, o = {}) => new T.ShaderMaterial({ uniforms: un, vertexShader: SH.FULL_VERT, fragmentShader: frag, depthTest: false, depthWrite: false, blending: T.NoBlending, ...o });
    this.pAcc = pass(SH.ACC_FRAG, { tA: u(null), tB: u(null), uK: u(1) }); this.pDown = pass(SH.DOWN_FRAG, { tA: u(null), uPx: u(new T.Vector2()), uFirst: u(0) }); this.pUp = pass(SH.UP_FRAG, { tA: u(null), tB: u(null), uPx: u(new T.Vector2()), uK: u(.6) });
    this.pGrade = pass(SH.GRADE_FRAG, { tA: u(null), tBloom: u(null), tMask: u(null), uWB: u(new T.Vector3(1, 1, 1)), uMark: u(new T.Vector3(.85, .21, .16)), uLine: u(new T.Vector3(1, 1, 1)), uPx: u(new T.Vector2()), uBloom: u(.045), uSat: u(1.16), uCon: u(1.14), uFrame: u(0), uSplit: u(0), uMaskOn: u(0), uAlphaOn: u(0), uEv: u(1) });
    this.maskMat = new T.ShaderMaterial({ uniforms: { uCut: G.uCut }, vertexShader: 'varying vec3 vW; void main(){ vW = (modelMatrix * vec4(position, 1.)).xyz; gl_Position = projectionMatrix * viewMatrix * modelMatrix * vec4(position, 1.); }', fragmentShader: SH.MASK_FRAG, side: T.DoubleSide, depthTest: false, depthWrite: false }); this.ms = new T.Scene();
    this.n = 0; this.frame = 0; this.w = this.h = 0; this.plane = { cam: new T.PerspectiveCamera(), list: [] }; this.sel = null; this.dome = null;
  }
  addDome(scene, D) {
    const un = { uExp: G.uExp, uRaw: G.uRaw, uOut: G.uOut, uShift: G.uShift, uA: u(1), uGate: u(1), uPj: u(new T.Vector4()), uRot: u(new T.Matrix3()), uWinR: u([]), uWinZ: u([]) }; for (const o of D.openings) if (o.kind === 'window') { un.uWinR.value.push(new T.Vector4(...o.rect.map(v => v / 1000))); un.uWinZ.value.push(new T.Vector2(...o.z.map(v => v / 1000))); } for (const k of ['uZen', 'uHor', 'uGlow', 'uSkySun', 'uCityTint', 'uCityNight', 'uHaze', 'tCityD', 'tCityN']) un[k] = G[k];
    const m = this.dome = new T.Mesh(this.tri, new T.ShaderMaterial({ uniforms: un, defines: { NWIN: un.uWinR.value.length }, vertexShader: SH.DOME_VERT, fragmentShader: SH.DOME_FRAG, depthWrite: false, depthTest: true })); m.frustumCulled = false; m.renderOrder = 2; m.material.depthFunc = 3;
    m.onBeforeRender = (r, s, c) => { const e = c.projectionMatrix.elements; un.uPj.value.set(1 / e[0], 1 / e[5], e[8], e[9]); un.uRot.value.setFromMatrix4(c.matrixWorld); m.material.uniformsNeedUpdate = true; }; scene.add(m);
  }
  hideFor(cap) { if (cap) { this._d = this.dome.visible; this.dome.visible = true; this._a = this.dome.material.uniforms.uA.value; this.dome.material.uniforms.uA.value = 1; this._g = this.dome.material.uniforms.uGate.value; this.dome.material.uniforms.uGate.value = 0; } else { this.dome.visible = this._d; this.dome.material.uniforms.uA.value = this._a; this.dome.material.uniforms.uGate.value = this._g; } }

  size(w, h, dpr) {
    let k = Math.min(dpr, this.Q.dpr); if (w * h * k * k > this.Q.maxPx) k = Math.sqrt(this.Q.maxPx / (w * h)); this.k = k; const W = Math.max(8, Math.round(w * k)), H = Math.max(8, Math.round(h * k)); if (W === this.w && H === this.h) return; this.w = W; this.h = H; this.gl.setPixelRatio(1); this.gl.setSize(W, H, false);
    for (const t of [this.rt, this.a0, this.a1, this.mask, ...(this.bl || [])]) t && t.dispose(); const o = { type: T.HalfFloatType, minFilter: T.LinearFilter, magFilter: T.LinearFilter, generateMipmaps: false, depthBuffer: false };
    this.rt = new T.WebGLRenderTarget(W, H, { ...o, depthBuffer: true, samples: this.Q.msaa }); this.a0 = new T.WebGLRenderTarget(W, H, o); this.a1 = new T.WebGLRenderTarget(W, H, o); this.mask = new T.WebGLRenderTarget(W, H, { ...o, type: T.UnsignedByteType }); this.bl = []; let bw = W, bh = H; for (let i = 0; i < this.Q.bloom; i++) { bw = Math.max(2, bw >> 1); bh = Math.max(2, bh >> 1); this.bl.push(new T.WebGLRenderTarget(bw, bh, o)); } this.bu = this.bl.map(t => new T.WebGLRenderTarget(t.width, t.height, o));
    this.pGrade.uniforms.uPx.value.set(k / W, k / H); this.n = 0;
  }
  pass(mat, target) { this.fq.material = mat; this.gl.setRenderTarget(target); this.gl.render(this.fs, this.fc); }

  // зеркала и ночные окна: рисуем комнату из зазеркалья
  planes(scene, cam) {
    const Q = this.Q, fr = this._fr ||= new T.Frustum(), M = this._m ||= new T.Matrix4(), c = v3().setFromMatrixPosition(cam.matrixWorld); fr.setFromProjectionMatrix(M.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse)); const L = [];
    for (const p of this.plane.list) {
      const un = p.mesh.material.uniforms; un.uPlaneOn.value = 0; if (!p.mesh.visible || !p.want() || !fr.intersectsObject(p.mesh)) continue; const d = v3().subVectors(c, p.p).dot(p.n); if (d < .02) continue; const b = p.mesh.geometry.boundingSphere, dist = c.distanceTo(b.center); if (dist > 11) continue; L.push([b.radius / Math.max(dist, .3) * p.k * d / dist, p]);
    }
    L.sort((a, b) => b[0] - a[0]); const on = [];
    for (const [, p] of L.slice(0, Q.planes)) {
      const n = p.n, V = this.plane.cam, W = Math.round(this.w * Q.planeK), H = Math.round(this.h * Q.planeK); if (!p.rt || p.rt.width !== W || p.rt.height !== H) { p.rt?.dispose(); p.rt = new T.WebGLRenderTarget(W, H, { type: T.HalfFloatType, minFilter: T.LinearFilter, magFilter: T.LinearFilter, generateMipmaps: false, samples: Math.min(2, Q.msaa) }); }
      const rot = new T.Matrix4().extractRotation(cam.matrixWorld), view = v3().subVectors(p.p, c); view.reflect(n).negate().add(p.p); const la = v3().set(0, 0, -1).applyMatrix4(rot).add(c), tg = v3().subVectors(p.p, la).reflect(n).negate().add(p.p);
      V.matrixAutoUpdate = true; V.position.copy(view); V.up.set(0, 1, 0).applyMatrix4(rot).reflect(n); V.lookAt(tg); V.updateMatrixWorld(); V.matrixWorldInverse.copy(V.matrixWorld).invert(); V.projectionMatrix.copy(cam.projectionMatrix);
      p.M.set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, .5, .5, 0, 0, 0, 1).multiply(V.projectionMatrix).multiply(V.matrixWorldInverse);
      const pl = new T.Plane().setFromNormalAndCoplanarPoint(n, p.p).applyMatrix4(V.matrixWorldInverse), cp = new T.Vector4(pl.normal.x, pl.normal.y, pl.normal.z, pl.constant), e = V.projectionMatrix.elements, q = new T.Vector4((Math.sign(cp.x) + e[8]) / e[0], (Math.sign(cp.y) + e[9]) / e[5], -1, (1 + e[10]) / e[14]); cp.multiplyScalar(2 / cp.dot(q)); e[2] = cp.x; e[6] = cp.y; e[10] = cp.z + 1 - .003; e[14] = cp.w; V.projectionMatrixInverse.copy(V.projectionMatrix).invert();
      p.mesh.visible = false; this.gl.setRenderTarget(p.rt); this.gl.clear(true, true, false); this.gl.render(scene, V); p.mesh.visible = true; on.push(p);
    }
    for (const p of on) { const un = p.mesh.material.uniforms; un.tPlane.value = p.rt.texture; un.uPlaneM.value.copy(p.M); un.uPlaneOn.value = 1; }
  }

  // still: сколько кадров камера уже неподвижна; o: {alpha, wb, split, before, after}
  draw(scene, cam, o) {
    const g = this.gl, P = cam.projectionMatrix.elements, e8 = P[8], e9 = P[9]; this.frame = (this.frame + 1) % 1024; this.n = o.still ? this.n + 1 : 1; const n = this.n;
    G.uFrame.value = this.frame % 64; if (n > 1) { const h = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; }; P[8] += (h(n, 2) - .5) * 2 / this.w; P[9] += (h(n, 3) - .5) * 2 / this.h; }
    this.planes(scene, cam); g.setRenderTarget(this.rt); g.clear(true, true, false); g.render(scene, cam); P[8] = e8; P[9] = e9;
    let src = this.rt.texture; if (n > 1) { const a = this.pAcc.uniforms; a.tA.value = src; a.tB.value = this.a0.texture; a.uK.value = 1 / n; this.pass(this.pAcc, this.a1); [this.a0, this.a1] = [this.a1, this.a0]; src = this.a0.texture; } else { const a = this.pAcc.uniforms; a.tA.value = src; a.tB.value = null; a.uK.value = 1; this.pass(this.pAcc, this.a0); src = this.a0.texture; }
    const d = this.pDown.uniforms, U = this.pUp.uniforms; let s = src, sw = this.w, sh = this.h; this.bl.forEach((t, i) => { d.tA.value = s; d.uPx.value.set(1 / sw, 1 / sh); d.uFirst.value = i ? 0 : 1; this.pass(this.pDown, t); s = t.texture; sw = t.width; sh = t.height; });
    for (let i = this.bl.length - 2; i >= 0; i--) { U.tA.value = s; U.tB.value = this.bl[i].texture; U.uPx.value.set(1 / sw, 1 / sh); U.uK.value = .62; this.pass(this.pUp, this.bu[i]); s = this.bu[i].texture; sw = this.bu[i].width; sh = this.bu[i].height; }
    const q = this.pGrade.uniforms; q.uMaskOn.value = 0; if (this.sel) { this.ms.children.length = 0; for (const m of this.sel) { const k = m._mask ||= new T.Mesh(m.geometry, this.maskMat); k.matrixAutoUpdate = false; k.matrixWorld.copy(m.matrixWorld); this.ms.children.push(k); } g.setRenderTarget(this.mask); g.clear(true, false, false); g.render(this.ms, cam); q.tMask.value = this.mask.texture; q.uMaskOn.value = 1; }
    q.tA.value = src; q.tBloom.value = s; q.uWB.value.set(...o.wb); q.uFrame.value = this.frame % 64; q.uAlphaOn.value = o.alpha ? 1 : 0; q.uSplit.value = o.split || 0; g.setRenderTarget(null); g.clear(true, false, false); this.pass(this.pGrade, null);
  }
}
