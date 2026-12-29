"""Готовит файлы для вьювера в viewer/data.
   python pipeline/export.py geo|tex|light|city|manifest [...]      unlight — обратно: карты страницы -> build/$LM
   Двоичные данные лежат в JSON обычным base64: хостинг страницы не отдаёт .glb и .bin, а архивы отклоняет."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, base64, math, time, re
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = ROOT + '/viewer/data'; TEX = ROOT + '/build/tex'
for d in ('', '/tex', '/lm'): os.makedirs(OUT + d, exist_ok=True)
Image.MAX_IMAGE_PIXELS = None
m = .001
safe = lambda s: re.sub(r'[^a-zA-Z0-9_-]+', '-', s)


def dump(path, o): s = json.dumps(o, ensure_ascii=False, separators=(',', ':')); open(path, 'w').write(s); print(f'  {os.path.basename(path)} {len(s.encode()) / 1024:.0f} КБ')


def b64(a): return base64.b64encode(a).decode()


# ------------------------------------------------------------------ геометрия

ORG, STEP = np.array([*[min(p[i] for p in json.load(open(ROOT + '/data/apartment.json'))['shell']) * m - .5 for i in (0, 1)], -.5]), 1 / 4000      # 16 бит: до 16,4 м по стороне, шаг 0,25 мм


def zz(a): d = np.diff(a.astype(np.int64), prepend=0); d = (d + 32768) % 65536 - 32768; z = np.where(d >= 0, d * 2, -d * 2 - 1).astype(np.uint16); return (z >> 8).astype(np.uint8).tobytes() + (z & 255).astype(np.uint8).tobytes()


def octa(n): n = n / np.maximum(np.abs(n).sum(1, keepdims=True), 1e-9); xy = n[:, :2].copy(); neg = n[:, 2] < 0; f = (1 - np.abs(xy[:, ::-1])) * np.where(xy >= 0, 1, -1); xy[neg] = f[neg]; return np.round((xy * .5 + .5) * 4095).astype(np.int64)


def meshes():
    import bpy
    bpy.ops.wm.open_mainfile(filepath=os.environ.get('SCENE', ROOT + '/build/scene.blend'))
    for o in bpy.context.scene.objects:
        if o.type != 'MESH': continue
        me = o.data; me.calc_loop_triangles(); n = len(me.loop_triangles); g = lambda c, k, w, t: (lambda a: (c.foreach_get(k, a), a.reshape(-1, w) if w > 1 else a)[1])(np.empty(len(c) * w, t))
        L = g(me.loop_triangles, 'loops', 3, np.int32); V = g(me.loop_triangles, 'vertices', 3, np.int32); mi = g(me.loop_triangles, 'material_index', 1, np.int32); P = g(me.vertices, 'co', 3, np.float32); N = g(me.corner_normals, 'vector', 3, np.float32); uv = g(me.uv_layers['UVMap'].data, 'uv', 2, np.float32); lm = g(me.uv_layers['LM'].data, 'uv', 2, np.float32) if 'LM' in me.uv_layers else None
        yield o, P, V, L, mi, N, uv, lm


def skirt(P, V, L, lm):
    """плинтус лежит на карте света полоской в три текселя, и при сглаживании в неё попадает соседняя. Свет для него берём со стены прямо над ним"""
    Q = P[V]; n = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]); ar = np.linalg.norm(n, axis=1); big = int(np.argmax(ar)); ax = int(np.argmax(np.abs(n[big, :2]))); s = 1 - ax; off = np.abs(Q[..., ax] - Q[big, :, ax].mean()); z = Q[..., 2]
    wall = np.nonzero((off.max(1) < .0015) & (ar > 1e-6) & (z.min(1) < .09) & (z.max(1) > .11))[0]; low = np.nonzero((z.max(1) < .0525) & (off.max(1) < .0135) & (off.max(1) > .004))[0]
    if not len(wall) or not len(low): return lm
    A = [np.linalg.solve(np.c_[Q[t][:, s], z[t], np.ones(3)].astype(np.float64), lm[L[t]].astype(np.float64)) for t in wall]; key = [tuple(np.round(a.ravel(), 3)) for a in A]; size = {k: sum(ar[t] for t, q in zip(wall, key) if q == k) for k in key}; best = max(size, key=size.get)
    if size[best] < .9 * sum(size.values()): print('  плинтус: у стены несколько развёрток, свет остаётся свой', flush=True); return lm
    a = A[max((i for i, k in enumerate(key) if k == best), key=lambda i: ar[wall[i]])]; lm = lm.copy()
    for t in low: lm[L[t]] = np.c_[Q[t][:, s], .065 + np.clip(z[t], 0, .05) * .7, np.ones(3)] @ a
    return lm


def geo():
    from scipy import ndimage as ndi
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from shapely.geometry import Polygon, MultiPolygon
    from shapely.ops import unary_union
    from PIL import ImageDraw
    sj = json.load(open(ROOT + '/build/scene.json')); D = json.load(open(ROOT + '/data/apartment.json')); order = {o['id']: i for i, o in enumerate(sj['objects'])}; mats = list(sj['materials']); chunks, S = [], [[] for _ in range(9)]; I = []; tri = 0
    res = .025; X0, Y0, X1, Y1 = [(f(p[i] for p in D['shell']) * m + e) for f, i, e in ((min, 0, -.3), (min, 1, -.3), (max, 0, .3), (max, 1, .3))]; W, H = [math.ceil(v / res / 2) * 2 for v in (X1 - X0, Y1 - Y0)]; occ = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(occ); plan = []; T0 = time.time()

    def clip(p, z, keep):          # отсечь полигон плоскостью z
        out = []
        for a, b in zip(p, p[1:] + p[:1]):
            ia, ib = (a[2] - z) * keep >= 0, (b[2] - z) * keep >= 0
            if ia: out.append(a)
            if ia != ib: t = (z - a[2]) / (b[2] - a[2]); out.append([a[i] + (b[i] - a[i]) * t for i in range(3)])
        return out
    for o, P, V, L, mi, N, uv, lm in meshes():
        oi = order[o['oid']]; kind = o['kind']; info = sj['objects'][oi]
        if kind == 'wall' and lm is not None: lm = skirt(P, V, L, lm)
        for k in np.unique(mi):
            l = L[mi == k].ravel(); v = V[mi == k].ravel(); u = uv[l]; lo = u.min(0); sz = np.maximum(u.max(0) - lo, 1e-6)
            rows = np.concatenate([np.round((P[v] - ORG) / STEP).astype(np.int64), octa(N[l]), np.round((u - lo) / sz * 65535).astype(np.int64), np.round(np.clip(lm[l], 0, 1) * 65535).astype(np.int64) if lm is not None else np.zeros((len(l), 2), np.int64)], 1)
            _, first, inv = np.unique(rows, axis=0, return_index=True, return_inverse=True); inv = inv.ravel(); od = np.argsort(first, kind='stable'); rank = np.empty(len(od), np.int64); rank[od] = np.arange(len(od)); idx = rank[inv]; R = rows[first[od]]
            t3 = idx.reshape(-1, 3); t3 = t3[(t3[:, 0] != t3[:, 1]) & (t3[:, 1] != t3[:, 2]) & (t3[:, 0] != t3[:, 2])]; idx = t3.ravel(); assert len(R) < 65536, o.name
            _, f2, inv = np.unique(idx, return_index=True, return_inverse=True); od = np.argsort(f2, kind='stable'); rank = np.empty(len(od), np.int64); rank[od] = np.arange(len(od)); R = R[np.unique(idx)[od]]; idx = rank[inv.ravel()]   # вырожденные выкинуты, нумеруем заново по первому появлению
            hw = np.maximum.accumulate(np.concatenate([[-1], idx[:-1]])) + 1; I.append(hw - idx); assert (hw >= idx).all()
            for j in range(9): S[j].append(R[:, j])
            chunks.append([oi, mats.index(o.material_slots[k].material.name), len(R), len(idx), *[round(float(x), 5) for x in (*lo, *sz)]]); tri += len(idx) // 3
        # проходимость: всё, что стоит между щиколоткой и макушкой
        if kind not in ('floor', 'ceiling', 'emit') and 'swing' not in o:          # двери открываются сами, ходить не мешают
            z = P[V][:, :, 2]; s = np.nonzero((z.max(1) > .08) & (z.min(1) < 1.8))[0]
            for p in P[V[s]].tolist():
                p = clip(clip(p, .08, 1), 1.8, -1)
                if len(p) > 1: q = [((a[0] - X0) / res, (a[1] - Y0) / res) for a in p]; dr.polygon(q, fill=255, outline=255) if len(q) > 2 else dr.line(q, fill=255)
        # план: силуэты деталей сверху, снизу вверх
        if kind in ('item', 'glass') and not o['oid'].startswith(('sw-', 'socket', 'door-', 'win-', 'spots', 'track')) and P[:, 2].min() < 1.2:
            _, w = np.unique(np.round(P, 4), axis=0, return_inverse=True); w = w.ravel(); T = w[V]; n = w.max() + 1; _, lab = connected_components(coo_matrix((np.ones(len(T) * 2), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), (n, n)), directed=False); tl = lab[T[:, 0]]; parts = []
            for c in np.unique(tl):
                q = P[V[tl == c]]
                if q[..., 2].min() > 1.25: continue
                bb = np.ptp(q.reshape(-1, 3), 0)
                if bb[0] * bb[1] < .0012: continue
                a = q[..., :2]; e1, e2 = a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]; ar = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]; a = np.round(a[np.abs(ar) > 1e-7], 4); g = unary_union([Polygon(x) for x in a[:20000]]).buffer(.0012, join_style=2).buffer(-.0012, join_style=2).simplify(.0035)
                for h in (g.geoms if isinstance(g, MultiPolygon) else [g]):
                    if h.area > .0012: parts.append((round(float(q[..., 2].max()), 3), h))
            parts.sort(key=lambda x: x[0]); vis = []; cover = None
            for zt, h in reversed(parts):
                if cover is not None and cover.buffer(.002).contains(h): continue
                vis.append((zt, h)); cover = h if cover is None else cover.union(h)
            for zt, h in reversed(vis[:60]): plan.append([oi, zt, ' '.join('M' + 'L'.join(f'{x * 100:.1f},{y * 100:.1f}' for x, y in r.coords[:-1]) + 'Z' for r in [h.exterior, *[i for i in h.interiors if Polygon(i).area > .002]])])
    dump(OUT + '/geo.json', [b64(zz(np.concatenate(s))) for s in S] + [b64((lambda i: (i >> 8).astype(np.uint8).tobytes() + (i & 255).astype(np.uint8).tobytes())(np.concatenate(I)))])
    a = np.array(occ) > 0; out = np.ones((H, W), bool); yy, xx = np.mgrid[0:H, 0:W]
    ii = Image.new('L', (W, H), 0); di = ImageDraw.Draw(ii)          # снаружи квартиры ходить нельзя
    for r in D['rooms']: di.polygon([((x * m - X0) / res, (y * m - Y0) / res) for x, y in r['poly']], fill=255)
    for o in sj['openings']:
        if o['kind'] in ('portal', 'door', 'pocket', 'balcony'): x0, y0, x1, y1 = [v * m for v in o['rect']]; di.rectangle([(x0 - X0) / res - 1, (y0 - Y0) / res - 1, (x1 - X0) / res + 1, (y1 - Y0) / res + 1], fill=255)
    free = (np.array(ii) > 0) & ~a; d = ndi.distance_transform_edt(free) * res; d2 = d.reshape(H // 2, 2, W // 2, 2).max((1, 3)); nav = np.clip(np.round(d2 * 100), 0, 255).astype(np.uint8)
    print(f'  {tri} треугольников, {len(chunks)} кусков, план {len(plan)} контуров, проходимо {(d2 > .2).sum() * .0025:.1f} м², {time.time() - T0:.1f} с'); Image.fromarray(nav[::-1]).save(ROOT + '/build/nav.png')
    mat = {k: {q: w for q, w in r.items()} for k, r in sj['materials'].items()}
    for k, r in mat.items():
        if 'tex' in r: r['tex'] = safe(r['tex'])
    dump(OUT + '/scene.json', {**{k: D.get(k, {}) for k in ('project', 'site', 'shell', 'rooms', 'electrics', 'variants', 'views')}, 'openings': sj['openings'], 'src': D['objects'], 'skins': [{'room': s['room'], 'mat': s['mat'], 'area': round((s['x'][1] - s['x'][0]) * (min(s['z'][1], D['project']['ceiling']) - s['z'][0]) / 1e6, 3)} for s in D.get('skins', []) if not s['mat'].startswith('paint')], 'groups': D['lights']['groups'], 'lamps': {'spots': D['lights']['spots'], 'tracks': D['lights'].get('tracks', [])}, 'objects': [{k: v for k, v in o.items() if k != 'hid'} for o in sj['objects']], 'materials': mat, 'matKeys': mats, 'cuts': sj['cuts'], 'lids': sj.get('lids', []), 'geo': {'org': ORG.tolist(), 'step': STEP, 'chunks': chunks}, 'nav': {'x': X0, 'y': Y0, 'res': res * 2, 'w': W // 2, 'h': H // 2, 'd': b64(nav.tobytes())}})
    dump(OUT + '/plan.json', plan)


# ------------------------------------------------------------------ материалы

BIG = {'laminate': 2048, 'oak_plank': 2048, 'oak_herring': 2048, 'oak_smoked': 2048, 'travertine': 2048, 'walnut': 2048, 'tile_floor': 1536, 'tile_wall': 1536, 'oak_veneer': 1536, 'quartz': 1024, 'paint': 512, 'linen': 512, 'boucle': 512}


def tex():
    from concurrent.futures import ProcessPoolExecutor
    sj = json.load(open(ROOT + '/build/scene.json')); names = sorted({r['tex'] for r in sj['materials'].values() if 'tex' in r})
    with ProcessPoolExecutor(4) as ex: tot = list(ex.map(one_tex, names))
    print(f'  текстуры: {len(names)} материалов, {sum(tot) / 1e6:.1f} МБ')


def one_tex(n):
    b = f'{TEX}/{n}'; f = f'{OUT}/tex/{safe(n)}'; c = Image.open(b + '.color.png'); s = BIG.get(n, 1024); tot = 0
    fit = lambda im: im if max(im.size) <= s else im.resize([round(v * s / max(im.size)) for v in im.size], Image.LANCZOS)
    c = fit(c); c = c if c.mode == 'RGBA' and c.getchannel('A').getextrema()[0] < 250 else c.convert('RGB'); c.save(f + '.c.webp', quality=86 if n in BIG else 84, method=6, exact=True); tot += os.path.getsize(f + '.c.webp')
    if os.path.exists(b + '.normal.png'):
        nm = np.array(fit(Image.open(b + '.normal.png').convert('RGB'))); r = np.array(fit(Image.open(b + '.rough.png').convert('L')).resize(nm.shape[1::-1])) if os.path.exists(b + '.rough.png') else np.full(nm.shape[:2], 153, np.uint8); nm[..., 2] = r
        Image.fromarray(nm).save(f + '.n.webp', quality=88, method=6); tot += os.path.getsize(f + '.n.webp')
    if os.path.exists(b + '.metal.png'):
        mt = Image.open(b + '.metal.png').convert('L')
        if mt.getextrema()[1] > 60: mt.resize((256, 256), Image.LANCZOS).save(f + '.m.webp', quality=80); tot += os.path.getsize(f + '.m.webp')
    return tot


# ------------------------------------------------------------------ свет

LUMA = np.array([.2126, .7152, .0722], np.float32)


def leaf(a, y, w, top):
    """карта света -> серый лист: сверху яркость (x / (1 + x)) ^ .4, снизу вдвое мельче оттенок, log2 R/G и B/G относительно среднего цвета w.
    Цвет WebP хранит вчетверо грубее яркости и пачкал узкие торцы, серому это не грозит, и видеопамяти нужно вчетверо меньше. Обратно — dec() в shaders.js и unleaf()"""
    n = len(a); x = y / top; r = np.log2(np.maximum(a / w, 1e-9)); c = np.clip(np.stack([r[..., 0] - r[..., 1], r[..., 2] - r[..., 1]], -1) / 6 + .5, 0, 1); q = np.minimum(x, 1)[..., None] + 1e-4; half = lambda v: v.reshape(n // 2, 2, n // 2, 2, -1).mean((1, 3)); c = half(c * q) / half(q)
    return (np.concatenate([(x / (1 + x)) ** .4, np.concatenate([c[..., 0], c[..., 1]], 1)]) * 255 + .5).astype('uint8')


def unleaf(e, s):
    e = e.astype(np.float32) / 255; n = e.shape[1]; l = np.minimum(e[:n], .995) ** 2.5; c = (e[n:] - .5) * 6; up = lambda v: np.asarray(Image.fromarray(v).resize((n, n), Image.BILINEAR)); r = np.stack([2 ** up(c[:, :n // 2]), np.ones((n, n), np.float32), 2 ** up(c[:, n // 2:])], -1) * s
    return r * (l / (1 - l) * float(s @ LUMA) / (r @ LUMA))[..., None]


def light():
    """карты -> листы страницы. Если карты восстановлены с самих листов (unlight), нетронутые тексели переносятся на лист как были и шкала остаётся прежней.
    Иначе каждая правка на новой машине заново округляла бы весь свет квартиры и ещё раз глушила яркие места у лент"""
    old = json.load(open(OUT + '/light.json'))['scale'] if os.path.exists(OUT + '/light.json') else {}; L = ROOT + '/build/' + os.environ.get('LM', 'lm') + '/'; idx = {}; st = {}; tot = 0
    for f in sorted(os.listdir(L)):
        if not re.match(r'[SF]\..+\.npy$', f) or 'mask' in f: continue
        A, g = f[0], f[2:-4]; a = np.load(L + f).astype(np.float32); y = a @ LUMA + 1e-9; on = y > 1e-6; p = f'{OUT}/lm/{A}.{g}.webp'; P = f'{L}page.{f}'; new = np.ones(y.shape, bool)
        if os.path.exists(P): e0 = np.load(P); s = np.array(old[g][A], np.float32); new = (a != unleaf(e0, s).astype(np.float16)).any(-1)
        if not new.any(): idx.setdefault(g, {})[A] = old[g][A]; tot += os.path.getsize(p); continue
        part = new[on].mean() < .5 if on.any() else False; q = y[on] if on.any() else np.ones(1, np.float32); k = float(np.percentile(q, 98.5)) * 1.5; a *= (np.where(new & (y > k), k * (1 + np.log(np.maximum(y, k) / k)), y) / y)[..., None]; y = a @ LUMA + 1e-9      # пики у самых лент сжаты: на экране там всё равно белое
        if part: top = float(s @ LUMA); w = s / top
        else: w = np.maximum(a[on].mean(0), 1e-6) if on.any() else np.ones(3, np.float32); w = w / (w @ LUMA); top = float(np.percentile(q, 97))
        e = leaf(a, y, w, top); idx.setdefault(g, {})[A] = old[g][A] if part else [round(float(v), 6) for v in w * top]
        if part: n = len(a) // 2; c = new.reshape(n, 2, n, 2).any((1, 3)); e = np.where(np.concatenate([new, np.concatenate([c, c], 1)]), e, e0); np.save(P, e); np.save(L + f, unleaf(e, s).astype(np.float16))
        elif os.path.exists(P): os.remove(P)          # испечено заново целиком: теперь исходник — сама карта
        Image.fromarray(e).convert('RGB').save(p, quality=98, method=6); tot += os.path.getsize(p)
    for g in idx: st[g] = json.load(open(f'{L}stats.{g}.json')) if os.path.exists(f'{L}stats.{g}.json') else {}
    dump(OUT + '/light.json', {'scale': idx, 'mean': st}); print(f'  карты света: {len(idx)} групп, {tot / 1e6:.1f} МБ')
    lay()


def lay():
    """под какую геометрию испечён свет: по этому списку build.py держит раскладку, а relight.py находит, что допечь"""
    S = json.load(open(ROOT + '/build/scene.json')); dump(OUT + '/lay.json', {'from': os.environ.get('LM', 'lm'), 'lights': S['lights'], 'objects': {o['id']: {'at': o['atlas'], 'lm': o['lm'], 'sig': o['sig'], 'hid': o['hid'], 'box': o['box'], 'room': o['room'], 'kind': o['kind']} for o in S['objects'] if 'lm' in o and 'variant' not in o}})


def unlight():
    """карты страницы обратно в .npy: на новой машине исходных нет, а допекать нужно поверх готовых"""
    J = json.load(open(OUT + '/light.json')); L = ROOT + '/build/' + os.environ.get('LM', 'lm') + '/'; os.makedirs(L, exist_ok=True)
    for g, q in J['scale'].items():
        json.dump(J['mean'][g], open(f'{L}stats.{g}.json', 'w'))
        for A, s in q.items(): e = np.asarray(Image.open(f'{OUT}/lm/{A}.{g}.webp').convert('L')); np.save(f'{L}page.{A}.{g}.npy', e); np.save(f'{L}{A}.{g}.npy', unleaf(e, np.array(s, np.float32)).astype(np.float16))
    for A in 'SF':                                                     # точной маски островов на странице нет: берём прямоугольники предметов
        m = np.zeros((2048, 2048), bool)
        for o in json.load(open(OUT + '/lay.json'))['objects'].values():
            if o['at'] == A: x, y, w, h = o['lm']; m[2048 - y - h:2048 - y, x:x + w] = True
        np.save(f'{L}{A}.mask.npy', m)
    print('  карты страницы разложены в', L)


def city():
    C = ROOT + '/build/city/'; a = Image.open(C + 'city_day.png'); w = min(a.width, 4096); a.resize((w, round(a.height * w / a.width)), Image.LANCZOS).save(OUT + '/city.day.webp', quality=80, method=6, alpha_quality=70)
    b = Image.open(C + 'city_night.png'); w = min(b.width, 4096); b.resize((w, round(b.height * w / b.width)), Image.LANCZOS).save(OUT + '/city.night.webp', quality=80, method=6); print('  город:', *[f"{os.path.getsize(OUT + f'/city.{k}.webp') / 1024:.0f} КБ" for k in ('day', 'night')])


def manifest():
    dump(OUT + '/manifest.json', {os.path.relpath(os.path.join(d, f), OUT): os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in sorted(fs) if f != 'manifest.json'})


if __name__ == '__main__':
    for p in sys.argv[1:]: t = time.time(); print(p); globals()[p](); print(f'  {p}: {time.time() - t:.1f} с')
