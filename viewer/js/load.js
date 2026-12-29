// Загрузка: прогресс по реально полученным байтам, чтение геометрии.
export const base = new URL('../data/', import.meta.url).href;
const b64 = Uint8Array.fromBase64 ? s => Uint8Array.fromBase64(s) : s => { const b = atob(s), n = b.length, a = new Uint8Array(n); for (let i = 0; i < n; i++) a[i] = b.charCodeAt(i); return a; };
export function bytes(...parts) { const L = parts.map(b64), a = new Uint8Array(L.reduce((n, q) => n + q.length, 0)); let o = 0; for (const q of L) { a.set(q, o); o += q.length; } return a; }

export class Loader {
  constructor(sizes) { this.sizes = sizes; this.got = {}; this.total = Object.values(sizes).reduce((a, b) => a + b, 0) || 1; this.on = () => {}; }
  tick(k, v) { this.got[k] = Math.min(v, this.sizes[k] || v); let s = 0; for (const q in this.got) s += this.got[q]; this.on(Math.min(1, s / this.total)); }
  async bytes(k) {
    for (let n = 0; ; n++) try {
      const r = await fetch(base + k); if (!r.ok) throw new Error(k + ' ' + r.status);
      if (!r.body) { const a = new Uint8Array(await r.arrayBuffer()); this.tick(k, this.sizes[k]); return a; }
      const rd = r.body.getReader(), c = []; let len = 0;
      for (;;) { const { done, value } = await rd.read(); if (done) break; c.push(value); len += value.length; this.tick(k, len); }
      this.tick(k, this.sizes[k] || len); const a = new Uint8Array(len); let o = 0; for (const q of c) { a.set(q, o); o += q.length; } return a;
    } catch (e) { if (n >= 2) throw e; await new Promise(r => setTimeout(r, 400 * (n + 1))); }
  }
  async text(k) { return new TextDecoder().decode(await this.bytes(k)); }
  async json(k) { return JSON.parse(await this.text(k)); }
  async image(k, max = 0) {
    const b = new Blob([await this.bytes(k)], { type: 'image/webp' }), o = { premultiplyAlpha: 'none', colorSpaceConversion: 'none', imageOrientation: 'flipY' };
    try {
      let im = await createImageBitmap(b, o); const m = Math.max(im.width, im.height);
      if (max && m > max) { const w = Math.round(im.width * max / m), h = Math.round(im.height * max / m); im.close(); im = await createImageBitmap(b, { ...o, resizeWidth: w, resizeHeight: h, resizeQuality: 'medium' }); }
      return im;
    } catch (e) { const u = URL.createObjectURL(b), i = new Image(); i.src = u; await i.decode(); const c = document.createElement('canvas'), s = max ? Math.min(1, max / Math.max(i.width, i.height)) : 1; c.width = Math.round(i.width * s); c.height = Math.round(i.height * s); const x = c.getContext('2d'); x.translate(0, c.height); x.scale(1, -1); x.drawImage(i, 0, 0, c.width, c.height); URL.revokeObjectURL(u); return c; }
  }
}

// geo.json — десять потоков в base64: x, y, z, нормаль (два), текстура (два), карта света (два), индексы.
// Вершины записаны дельтами, старшие и младшие байты отдельно; индекс — отступ от последней новой вершины
export function decodeGeo(raw, geo) {
  const C = geo.chunks; let nv = 0, ni = 0; for (const c of C) { nv += c[2]; ni += c[3]; }
  let p = 0; const S = [];
  for (let k = 0; k < 9; k++) { const o = new Uint16Array(nv); let a = 0; for (let i = 0; i < nv; i++) { const z = raw[p + i] << 8 | raw[p + nv + i]; a = a + (z & 1 ? -((z + 1) >> 1) : z >> 1) & 65535; o[i] = a; } S.push(o); p += nv * 2; }
  const out = []; let v = 0, q = p;
  for (const [obj, mat, n, m, u0, v0, us, vs] of C) {
    const P = new Float32Array(n * 3), N = new Int16Array(n * 4), U = new Float32Array(n * 2), L = new Uint16Array(n * 2), I = new Uint16Array(m);
    for (let i = 0; i < n; i++) {
      const j = v + i; P[i * 3] = geo.org[0] + S[0][j] * geo.step; P[i * 3 + 1] = geo.org[1] + S[1][j] * geo.step; P[i * 3 + 2] = geo.org[2] + S[2][j] * geo.step;
      let x = S[3][j] / 4095 * 2 - 1, y = S[4][j] / 4095 * 2 - 1; const z = 1 - Math.abs(x) - Math.abs(y); if (z < 0) { const t = x; x = (1 - Math.abs(y)) * (t >= 0 ? 1 : -1); y = (1 - Math.abs(t)) * (y >= 0 ? 1 : -1); }
      const l = 32767 / Math.hypot(x, y, z); N[i * 4] = x * l; N[i * 4 + 1] = y * l; N[i * 4 + 2] = z * l;
      U[i * 2] = u0 + S[5][j] / 65535 * us; U[i * 2 + 1] = v0 + S[6][j] / 65535 * vs; L[i * 2] = S[7][j]; L[i * 2 + 1] = S[8][j];
    }
    let hw = 0; for (let i = 0; i < m; i++) { const d = raw[q + i] << 8 | raw[q + ni + i], x = hw - d; I[i] = x; if (!d) hw++; }
    v += n; q += m; out.push({ obj, mat, P, N, U, L, I });
  }
  return out;
}
