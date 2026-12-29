// Что под указателем: луч через BVH, с учётом высоты разреза и скрытых слоёв.
import * as T from '../vendor/three.js';
import { G } from './world.js';
const R = new T.Raycaster(), V = new T.Vector2(), box = new T.Vector3();

function tree(g) { if (!g.boundsTree) g.boundsTree = new T.MeshBVH(g, { indirect: true }); }
export function rayFrom(app, x, y) { V.set(x / app.vw * 2 - 1, 1 - y / app.vh * 2); const c = app.rig.cam; R.ray.origin.setFromMatrixPosition(c.matrixWorld); R.ray.direction.set(V.x, V.y, .5).unproject(c).sub(R.ray.origin).normalize(); lift(c, R.ray); return R.ray; }
// камера ракурса стоит за стеной: луч начинается у секущей плоскости
function lift(c, ray) { if (c.near > .05) { const e = c.matrixWorld.elements, d = ray.direction; ray.origin.addScaledVector(d, c.near / Math.max(.2, -(d.x * e[8] + d.y * e[9] + d.z * e[10]))); } }

export function cast(app, ray, far = 1e3, skip) {
  let best = null; const cut = G.uCut.value; R.ray.copy(ray); R.near = 0; R.far = far; R.firstHitOnly = false;
  for (const m of app.world.meshes) {
    if (!m.visible || m.obj.kind === 'emit' || (skip && skip(m))) continue; const g = m.geometry; if (!m.moved) { if (!ray.intersectBox(g.boundingBox, box)) continue; const at = box.distanceTo(ray.origin); if (best && at > best.dist) continue; } tree(g); const L = []; T.acceleratedRaycast.call(m, R, L);
    for (const q of L) {
      if (q.point.z > cut || q.distance < 1e-4) continue; if (m.moved) q.face.normal.transformDirection(m.matrixWorld); const back = q.face.normal.dot(ray.direction) > 0, two = m.obj.kind === 'sheer' || m.obj.kind === 'glass'; if (back && !two && ['wall', 'ceiling', 'floor'].includes(m.obj.kind)) continue;
      if (!best || q.distance < best.dist) { const n = q.face.normal.clone(); if (back) n.negate(); best = { mesh: m, obj: m.obj, dist: q.distance, p: q.point.toArray(), n: n.toArray() }; }
    }
  }
  const t = cut < 90 ? (cut - ray.origin.z) / (ray.direction.z || 1e-9) : -1;      // крышка разрезанного шкафа: выбран сам шкаф, а не пол под ним
  if (t > 1e-4 && t < far && (!best || t < best.dist)) {
    const x = ray.origin.x + ray.direction.x * t, y = ray.origin.y + ray.direction.y * t, odd = r => r.reduce((k, a, i) => { const b = r[(i + 1) % r.length]; return a[1] > y !== b[1] > y && x < a[0] + (y - a[1]) / (b[1] - a[1]) * (b[0] - a[0]) ? !k : k; }, false);
    const l = app.world.lidsAt.find(l => l[3].some(p => p.reduce((k, r) => k !== odd(r), false))), o = l && app.world.obj[l[0]], m = o?.meshes[0]; if (m && m.visible && !(skip && skip(m))) best = { mesh: m, obj: o, dist: t, p: [x, y, cut], n: [0, 0, 1] };
  }
  return best;
}
// стекло окна не мешает, но если за ним пусто, выбрано само окно
export function pick(app, x, y) { const r = rayFrom(app, x, y).clone(); return cast(app, r, 1e3, m => m.obj.kind === 'glass' && /^win/.test(m.obj.id)) || cast(app, r, 1e3); }
export function ground(app, x, y, z = 0) { const r = rayFrom(app, x, y), t = (z - r.origin.z) / r.direction.z; return t > 0 ? [r.origin.x + r.direction.x * t, r.origin.y + r.direction.y * t, z] : null; }

const M = new T.Matrix4(), W = new T.Vector4();
export function projector(app) { const c = app.rig.cam; M.multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse); const w = app.vw / 2, k = app.vh / 2; return p => { W.set(p[0], p[1], p[2], 1).applyMatrix4(M); return W.w > .02 ? [w + W.x / W.w * w, k - W.y / W.w * k, W.w] : null; }; }
export function hidden(app, p, obj) {      // закрыта ли точка чем-нибудь от камеры
  const c = app.rig.cam.position, d = box.clone().set(...p).sub(c), l = d.length(); if (l < .05) return false; const y = new T.Ray(c.clone(), d.divideScalar(l)); lift(app.rig.cam, y); const h = cast(app, y, l - .05 - y.origin.distanceTo(c), m => m.obj.kind === 'glass' || m.obj.kind === 'sheer' || (obj && m.obj.id === obj)); return !!h;
}
