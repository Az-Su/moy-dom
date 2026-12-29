// Небо, солнце и привыкание глаза: чистые формулы без движка. Ими же пользуется pipeline/stills.py, чтобы рендер и модель совпадали.
const lerp = (a, b, t) => a + (b - a) * t, clamp = (x, a, b) => Math.min(b, Math.max(a, x)), ss = (a, b, x) => { x = clamp((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); };
export const SUN = 620, OUT = 3.6, lum = c => c[0] * .2126 + c[1] * .7152 + c[2] * .0722;

// site: широта, склонение солнца (день года), north — азимут оси y плана. dir — в осях плана
export function sunAt(hour, { lat = 55.75, decl = 0, north = 0 } = {}) {
  const h = (hour - 12) * Math.PI / 12, d = decl * Math.PI / 180, l = lat * Math.PI / 180, alt = Math.asin(Math.sin(l) * Math.sin(d) + Math.cos(l) * Math.cos(d) * Math.cos(h)), az = Math.atan2(Math.sin(h), Math.cos(h) * Math.sin(l) - Math.tan(d) * Math.cos(l)) + Math.PI, a = az - north * Math.PI / 180;
  return { alt: alt * 180 / Math.PI, az, dir: [Math.sin(a) * Math.cos(alt), Math.cos(a) * Math.cos(alt), Math.sin(alt)] };
}
// восход и закат, часы по солнцу
export function dayOf({ lat = 55.75, decl = 0 } = {}) { const w = Math.acos(clamp(-Math.tan(lat * Math.PI / 180) * Math.tan(decl * Math.PI / 180), -1, 1)) * 12 / Math.PI; return [12 - w, 12 + w]; }
// ключи по высоте солнца: [высота, зенит, горизонт, ореол, оттенок города, огни города, сила неба в комнате, оттенок неба в комнате]
const K = [
  [40, [.34, .55, .88], [1.02, 1.09, 1.15], [.5, .46, .40], [1.14, 1.04, .90], 0, 1, [1, 1, 1]],
  [22, [.29, .47, .77], [1.03, 1.03, 1.01], [.8, .66, .48], [1.10, .99, .85], 0, .86, [1, .99, .97]],
  [9, [.17, .29, .56], [1.02, .86, .68], [1.5, .90, .45], [.86, .70, .54], .05, .50, [1.05, .98, .90]],
  [3, [.12, .18, .36], [.86, .56, .36], [1.5, .66, .24], [.46, .33, .27], .4, .24, [1.10, .94, .84]],
  [0, [.066, .108, .235], [.52, .31, .22], [.9, .34, .13], [.16, .135, .145], .8, .105, [1.0, .92, .94]],
  [-4, [.018, .038, .105], [.125, .098, .125], [.16, .06, .035], [.030, .036, .056], 1, .030, [.74, .86, 1.26]],
  [-8, [.0045, .0105, .034], [.021, .024, .042], [.012, .006, .005], [.0062, .0082, .0150], 1, .0062, [.62, .80, 1.42]],
  [-14, [.0010, .0012, .0022], [.0068, .0050, .0040], [0, 0, 0], [.0024, .0021, .0022], 1, .0009, [.8, .86, 1.1]],
  [-60, [.0007, .0008, .0014], [.0060, .0043, .0032], [0, 0, 0], [.0022, .0019, .0019], .8, .0006, [.8, .86, 1.1]],
];
export function key(alt) { let i = 0; while (i < K.length - 2 && alt < K[i + 1][0]) i++; const a = K[i], b = K[i + 1], t = clamp((a[0] - alt) / (a[0] - b[0]), 0, 1), m = (x, y) => Array.isArray(x) ? x.map((v, j) => Math.exp(lerp(Math.log(v + 1e-5), Math.log(y[j] + 1e-5), t))) : lerp(x, y, t); const o = a.map((v, j) => m(v, b[j])); o[6] = Math.exp(lerp(Math.log(a[6]), Math.log(b[6]), t)); return o; }


// всё о небе на этот час: солнце, цвета купола и города, вес запечённого неба и двух соседних солнц
export function skyState(h, H, site) {
  const s = sunAt(h, site), [rise, set] = dayOf(site), k = key(s.alt), f = ss(-.3, 2.5, s.alt), air = 1 / Math.max(Math.sin(s.alt * Math.PI / 180), .05), e = SUN * .72 ** (air ** .678) * f * .92, n = H.length; let i = 0, kf; while (i < n - 2 && h > H[i + 1]) i++;
  if (h <= H[0]) kf = [[H[0], clamp((h - rise) / (H[0] - rise), 0, 1)]]; else if (h >= H[n - 1]) kf = [[H[n - 1], clamp((set - h) / (set - H[n - 1]), 0, 1)]]; else { const t = (h - H[i]) / (H[i + 1] - H[i]); kf = [[H[i], 1 - t], [H[i + 1], t]]; }
  return { ...s, col: f > 0 ? [e, e * .72 ** (air * .28), e * .5 ** (air * .28)] : [0, 0, 0], zen: k[1], hor: k[2], glow: k[3], tint: k[4], night: [.175, .122, .080].map(v => v * k[5]), haze: k[2].map(v => v * .6), sky: k[7].map(v => v * k[6]), kf: kf.filter(q => q[1] > .001) };
}
// какие группы светят в комнату: лампы гостиной видны из прихожей через проём, лампы прихожей — отдельная карта
export const weightsOf = (c, r) => r === 'hall' && c.living ? [c.living.general, c.hall.led, c.living.decor] : [c[r].general, c[r].led, c[r].decor];
export function meanE(M, st, lamps, room) {
  const W = weightsOf(lamps, room), e = [0, 0, 0], add = (g, k) => { const m = (M[g] || {})[room]; if (m) for (let i = 0; i < 3; i++) e[i] += m[i] * (Array.isArray(k) ? k[i] : k); };
  add('sky', st.sky); for (const [h, w] of st.kf) add('sun-' + h, w); add('general', W[0]); add('led', W[1]); add('decor', W[2]); add('hall', lamps.hall?.general || 0); return e;
}
// глаз снимает холодный оттенок почти целиком, тёплый — меньше чем наполовину; TONE — общий сдвиг. Числа подобраны по стенам на всех рендерах дизайнера
export const TONE = [-.12, .10], KEEP = [.6, .03];
export function balance(e) { const g = Math.max(e[1], 1e-6), f = x => x * (x > 0 ? KEEP[0] : KEEP[1]), r = Math.log(clamp(e[0] / g, .2, 5)), b = -Math.log(clamp(e[2] / g, .05, 5)); return [Math.exp(f(r) + TONE[0] - r), 1, Math.exp(b - f(b) + TONE[1])]; }
// look комнаты: поправка экспозиции (ступени) и тёплого-холодного (ln), с которыми дизайнер снял эту комнату
export function adapt(e, { ev = 0, r = 0, b = 0 } = {}) { const w = balance(e); return { exp: 2 ** clamp(Math.log2(.36 / Math.max(lum(e), 1e-4)) * .88 + .6 + ev, -4, 6.2), wb: [w[0] * Math.exp(r), 1, w[2] * Math.exp(b)] }; }
