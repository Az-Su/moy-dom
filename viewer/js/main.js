import * as T from '../vendor/three.js';
import { Loader, bytes } from './load.js';
import { World, G } from './world.js';
import { Light } from './light.js';
import { Render, quality } from './render.js';
import { Rig, Nav } from './rig.js';

const INK = [.0045, .005, .0062], INK2 = [.02, .022, .026], LID = [.37, .335, .27], LID2 = [.205, .185, .145];          // тушь на разрезе не должна желтеть и синеть вместе с балансом белого
const $ = s => document.querySelector(s), clamp = (x, a, b) => Math.min(b, Math.max(a, x));
export const app = window.KV = { T, G, ready: false, on: {}, emit(k, v) { (this.on[k] || []).forEach(f => f(v)); }, listen(k, f) { (this.on[k] ||= []).push(f); }, dirty() { this.still = 0; }, still: 0 };

export async function boot(ui) {
  const Q = app.Q = quality(), man = await (await fetch(new URL('../data/manifest.json', import.meta.url))).json(), L = app.L = new Loader({}); app.ui = ui;
  L.sizes = {}; const need = (...k) => k.forEach(f => { L.sizes[f] = man[f] || 0; }); need('scene.json', 'light.json', 'geo.json', 'plan.json');
  const plan = L.json('plan.json').then(p => { app.plan = p; return p; }), D = app.D = await L.json('scene.json'); ui.plan?.(D, plan);
  const later = new Set((D.variants?.floor || []).slice(1).flatMap(v => D.materials[v.mat] ? [D.materials[v.mat].tex] : [])); for (const o of D.objects) if (!o.variant) for (const m of o.mats) later.delete(D.materials[m]?.tex);
  const used = [...new Set(Object.values(D.materials).map(r => r.tex).filter(Boolean))], files = t => ['c', 'n', 'm'].map(k => `tex/${t}.${k}.webp`).filter(f => man[f]); used.filter(t => !later.has(t)).forEach(t => need(...files(t)));
  const suns = D.site.sunHours, hour0 = ui.hour ?? D.site.day ?? 13.5, near = [...suns].sort((a, b) => Math.abs(a - hour0) - Math.abs(b - hour0)).slice(0, 2), first = ['sky', 'general', 'hall', 'led', 'decor', ...near.map(h => 'sun-' + h)]; for (const g of first) need(`lm/S.${g}.webp`, `lm/F.${g}.webp`); need('city.day.webp', 'city.night.webp');
  L.total = Object.values(L.sizes).reduce((a, b) => a + b, 0); L.on = p => ui.progress?.(p);
  const [light, raw] = await Promise.all([L.json('light.json'), L.json('geo.json').then(a => bytes(...a))]);
  const world = app.world = new World(D, Q); world.build(raw); app.tris = world.meshes.reduce((a, m) => a + m.geometry.index.count / 3, 0);
  const R = app.R = new Render($('#gl'), Q); R.addDome(world.scene, D); const Li = app.light = new Light(world, R, light);
  const texs = t => Promise.all(files(t).map(async f => { const k = f.match(/\.(\w)\.webp$/)[1], ref = world.texture(t, k); R.gl.initTexture(world.setTexture(ref, await L.image(f, Q.tex), Q.aniso)); })), maps = g => Promise.all(['S', 'F'].map(async A => Li.setMap(A, g, await L.image(`lm/${A}.${g}.webp`, Q.lm * 1.5))));
  const city = async (f, k, srgb) => { const t = new T.Texture(await L.image(f, Q.mobile ? 2048 : 4096)); t.colorSpace = srgb ? T.SRGBColorSpace : T.NoColorSpace; t.generateMipmaps = false; t.minFilter = t.magFilter = T.LinearFilter; t.flipY = false; t.needsUpdate = true; G[k].value = t; };
  await Promise.all([...used.filter(t => !later.has(t)).map(texs), ...first.map(maps), city('city.day.webp', 'tCityD', true), city('city.night.webp', 'tCityN', false)]);
  app.loadTex = t => files(t).length && later.has(t) ? (later.delete(t), texs(t).then(() => app.dirty())) : Promise.resolve();
  const nav = app.nav = new Nav(D.nav, bytes(D.nav.d)), rig = app.rig = new Rig(world, nav); await plan;
  // зеркала, экраны телевизоров и ночные окна
  for (const m of world.meshes) { const tv = D.materials[m.key]?.plane, k = tv ? 'mirror' : m.obj.kind; if (k !== 'mirror' && !/^win-.*glass/.test(m.obj.id)) continue; const a = m.geometry.attributes, n = new T.Vector3(a.normal.getX(0), a.normal.getY(0), a.normal.getZ(0)), p = new T.Vector3(a.position.getX(0), a.position.getY(0), a.position.getZ(0)); if (k !== 'mirror') { const w = D.openings.find(w => m.obj.id.startsWith(w.id + '.')), q = world.rooms[m.obj.room], [x0, y0, x1, y1] = w.rect.map(v => v / 1000); if (x1 - x0 > y1 - y0) n.set(0, Math.sign((q.y0 + q.y1 - y0 - y1)), 0); else n.set(Math.sign(q.x0 + q.x1 - x0 - x1), 0, 0); } R.plane.list.push({ mesh: m, n, p, M: new T.Matrix4(), k: tv ? .6 : k === 'mirror' ? 1 : .25, want: () => tv ? rig.mode === 'walk' : k === 'mirror' ? true : Li.dark() && rig.mode === 'walk' }); }
  Li.setHour(hour0); app.view = D.views[0]; size(); rig.view(app.view, false); Li.update('living', 9); Li.ids.forEach(r => Li.stale.add(r)); Li.update('living', 9);
  app.room = world.rooms.living; const ad = Li.adapt('living'); app.ad = { ...ad, wb: [...ad.wb] }; app.cut = 99; app.alpha = 0; app.ready = true; addEventListener('resize', size); new ResizeObserver(size).observe($('#gl').parentElement); app.last = performance.now();
  (async () => { for (const h of suns) if (!near.includes(h)) { await maps('sun-' + h); Li.dirty = true; app.dirty(); } app.full = true; })(); ui.start?.(app); requestAnimationFrame(loop); return app;
}

export function size() { const b = $('#gl').parentElement.getBoundingClientRect(); if (!b.width) return; const a = b.width / b.height; app.R.size(b.width, b.height, (devicePixelRatio || 1) * (app.scale || 1)); if (app.rig.aspect !== a) { app.rig.aspect = a; if (app.view && !app.rig.route) app.rig.view(app.view, false); if (app.rig.mode === 'plan' && app.started && !app.intro && app.rig.turn()) app.emit('mode'); } app.vw = b.width; app.vh = b.height; app.inset?.(); app.dirty(); app.emit('size'); }

export function step(dt, now) {
  const { rig, light: Li, world, R } = app; let mv = rig.tick(dt); if (Li.tick(dt)) mv = true; if (app.anim?.(dt)) mv = true;
  const w = rig.walk, r = rig.mode === 'walk' ? world.rooms[w.gate?.room] || world.roomAt(w.x, w.y) || app.room : app.room; if (doors(dt)) mv = true; if (r !== app.room) { app.room = r; app.emit('room', r); }
  // высота разреза и прозрачность фона зависят от режима
  const cutTo = rig.mode === 'walk' ? world.H + .35 : rig.mode === 'plan' ? app.planCut ?? 1.1 : app.modelCut ?? world.top, a = 1 - Math.exp(-dt * 7); if (app.grow == null) { if (rig.mode === 'walk' && !rig.tr) app.cut = 99; else { if (app.cut > 9) app.cut = world.H + .1; const d = cutTo - app.cut; app.cut = Math.abs(d) < .002 ? cutTo : app.cut + d * a; if (Math.abs(d) > .002) mv = true; } } else { app.cut = app.grow; mv = true; }
  const aT = rig.mode === 'walk' ? 0 : 1; if (app.alpha !== aT) { app.alpha = rig.tr ? (aT ? clamp(rig.tr.t * 2.2, 0, 1) : clamp(1 - (rig.tr.t - .55) * 2.4, 0, 1)) : aT; mv = true; }
  world.cut(app.cut); R.dome.material.uniforms.uA.value = 1 - app.alpha; R.dome.material.uniforms.uGate.value = app.alpha > 0 ? 0 : 1; R.dome.visible = app.alpha < 1; G.uSee.value = 1 - app.alpha;
  const cr = rig.mode === 'walk' ? app.room.id : 'living', busy = Li.dirty || Li.shadowDirty || Li.stale.size; if (busy) { Li.update(cr, app.budget === -1 ? 0 : 1); mv = true; }
  const t = Li.adapt(cr), k = app.snap ? 1 : 1 - Math.exp(-dt * 3.4); let d = 0; const mix = (x, y) => { const q = x * (y / x) ** k; d = Math.max(d, Math.abs(Math.log(y / x))); return q; }; app.ad.exp = mix(app.ad.exp, t.exp * (rig.mode === 'walk' ? 1 : 1.26)); app.ad.wb = app.ad.wb.map((v, i) => mix(v, t.wb[i])); if (d > .004) mv = true; app.snap = false; G.uExp.value = app.ad.exp * 2 ** (app.evBias || 0);
  Li.gain(app.ad, app.alpha); G.uLampWB.value.set(...app.ad.wb.map(v => v ** -.15)); G.uShellA.value = app.alpha * clamp((app.cut - .3) / 1.2, 0, 1); G.uShell.value.set(...app.ad.wb.map(v => .62 / v)); G.uInk.value.set(...INK.map((v, i) => v / app.ad.wb[i])); G.uInk2.value.set(...INK2.map((v, i) => v / app.ad.wb[i])); G.uLid.value.set(...LID.map((v, i) => v / app.ad.wb[i])); G.uLid2.value.set(...LID2.map((v, i) => v / app.ad.wb[i])); world.outer.forEach(m => { m.visible = app.alpha > 0 && rig.mode !== 'plan'; });
  const cam = rig.apply(); G.uShift.value.set(cam.position.x - rig.mid[0], cam.position.y - rig.mid[1], cam.position.z - 1.6).multiplyScalar(1 / 110); if (rig.mode !== 'walk') G.uShift.value.set(0, 0, 0);
  app.still = mv ? 0 : app.still + 1; return mv;
}
// двери открываются перед тем, кто идёт, и закрываются за ним; на плане и в макете распахнуты, как на чертеже. pin — дверь толкнули рукой
function doors(dt) {
  const { rig, light: Li, world } = app, w = rig.walk, r = rig.route; let mv = false;
  for (const d of world.doors) {
    const q = Math.hypot(w.x - d.c[0], w.y - d.c[1]), auto = rig.mode !== 'walk' || (r?.doors?.includes(d) ? q < 2.3 : !w.gate && !app.view && q < (d.auto ? 1.7 : 1.3)); if (auto !== d.auto) { d.auto = auto; d.pin = null; }
    d.to = (d.pin ?? auto) ? 1 : 0; if (d.k === undefined) d.k = 0; if (d.k === d.to) continue;
    d.k = d.to ? Math.min(1, d.k + dt * 2.4) : Math.max(0, d.k - dt * 1.7); world.turn(d, d.k * d.k * (3 - 2 * d.k), Li.shOf); Li.shadowDirty = true; mv = true;
  } return mv;
}
export function draw() { app.R.gl.info.reset(); app.R.draw(app.world.scene, app.rig.cam, { still: app.still > 1, alpha: app.alpha > 0, wb: app.ad.wb, split: app.split || 0 }); app.calls = app.R.gl.info.render.calls; app.emit('frame'); }
function loop(now) {
  requestAnimationFrame(loop); if (app.hold) return; const dt = Math.min(.05, (now - app.last) / 1000); app.last = now; step(dt, now); if (app.still < app.Q.acc) draw(); app.emit('tick', dt);
}
