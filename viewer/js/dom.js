// Мелочи для разметки. Текст всегда попадает в узлы как текст, не как HTML.
export const $ = (s, r = document) => r.querySelector(s);
const NS = 'http://www.w3.org/2000/svg';
function fill(e, props, kids) {
  for (const k in props || {}) {
    const v = props[k]; if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k === 'style' && typeof v === 'object') Object.assign(e.style, v); else e.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat(9)) if (c != null && c !== false) e.append(c.nodeType ? c : String(c));
  return e;
}
export const h = (tag, props, ...kids) => fill(document.createElement(tag), props, kids);
export const s = (tag, props, ...kids) => fill(document.createElementNS(NS, tag), props, kids);
export const num = (v, d = 1) => Number(v).toLocaleString('ru-RU', { minimumFractionDigits: d, maximumFractionDigits: d });
export const metres = v => num(v, 2) + ' м';
export const mm = v => Math.round(v).toLocaleString('ru-RU');
export const clock = t => { const m = Math.round(t * 60) % 1440; return Math.floor(m / 60) + ':' + String(m % 60).padStart(2, '0'); };
export const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
export const plural = (n, a, b, c) => { const q = n % 100, w = n % 10; return q > 10 && q < 20 ? c : w === 1 ? a : w > 1 && w < 5 ? b : c; };
export const store = {             // цифра в ключе меняется вместе с квартирой: места и цвета прежней сюда не годятся
  get(k, d) { try { const v = localStorage.getItem('kv2.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('kv2.' + k, JSON.stringify(v)); } catch { /* без хранилища работаем до закрытия вкладки */ } },
};
export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
export const coarse = () => matchMedia('(pointer: coarse)').matches;
export const phone = () => matchMedia('(max-width: 700px)').matches;
export const X = () => s('svg', { viewBox: '0 0 18 18', 'aria-hidden': 'true' }, s('path', { d: 'M3 3l12 12M15 3L3 15' }));
