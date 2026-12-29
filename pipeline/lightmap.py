"""Развёртки под карты света: каждому объекту свой прямоугольник, прямоугольники — в два атласа (S — коробка, F — мебель)."""
import bpy, math, time
import numpy as np
from PIL import Image, ImageDraw
import scipy.sparse as sp, scipy.sparse.csgraph
from mathutils.bvhtree import BVHTree

SIZE = 2048
PAD = 3            # зазор между прямоугольниками, текселей
DENS = {'floor': 1.0, 'ceiling': .62, 'wall': .92, 'sheer': .55}


def tri_areas(ob, layer):
    me = ob.data; me.calc_loop_triangles(); n = len(me.loop_triangles); t = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get('vertices', t); l = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get('loops', l); mi = np.empty(n, np.int32); me.loop_triangles.foreach_get('material_index', mi)
    v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3)[t].reshape(-1, 3, 3); uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[layer].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)[l].reshape(-1, 3, 2)
    a3 = np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1) / 2; d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]; a2 = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / 2
    return a3, a2, mi, l.reshape(-1, 3), uv


class Skyline:
    """упаковка прямоугольников «по линии горизонта»"""
    def __init__(s, w): s.w = w; s.sky = [(0, 0, w)]; s.h = 0

    def add(s, w, h):
        best = None
        for i in range(len(s.sky)):
            x = s.sky[i][0]
            if x + w > s.w + 1e-9: break
            y = 0; j = i; r = w
            while r > 1e-9: y = max(y, s.sky[j][1]); r -= s.sky[j][2]; j += 1
            if best is None or (y + h, x) < (best[1] + h, best[0]): best = (x, y)
        if best is None: return None
        x, y = best; new = []; done = False
        for a, b, c in s.sky:
            if a + c <= x + 1e-9 or a >= x + w - 1e-9: new.append((a, b, c)); continue
            if a < x - 1e-9: new.append((a, b, x - a))
            if not done: new.append((x, y + h, w)); done = True
            if a + c > x + w + 1e-9: new.append((x + w, b, a + c - x - w))
        s.sky = new; s.h = max(s.h, y + h); return x, y


SPARE = .05        # доля атласа, оставленная под будущие предметы


def pack(rects, size):
    """rects: [(id, w, h)] в метрах -> плотность и позиции"""
    lo, hi = 10, 1200; best = None
    order = sorted(rects, key=lambda r: -max(r[1], r[2]))
    for _ in range(22):
        d = (lo + hi) / 2; sk = Skyline(size); pos = {}; ok = True
        for i, w, h in sorted(order, key=lambda r: (-r[2], -r[1])):
            W, H = max(2, math.ceil(w * d)) + PAD * 2, max(2, math.ceil(h * d)) + PAD * 2; p = sk.add(W, H) if W <= size else None
            if p is None or p[1] + H > size * (1 - SPARE): ok = False; break
            pos[i] = (p[0] + PAD, p[1] + PAD, W - 2 * PAD, H - 2 * PAD)
        if ok: lo = d; best = (d, pos)
        else: hi = d
    return best


def settle(R, was, size):
    """раскладка прошлой сборки: предметы остаются на своих местах, изменившийся ложится в свой прямоугольник или на свободное место. None, если поменялось так много, что выгоднее разложить заново"""
    R = {i: (w, h) for i, w, h in R}; same = [i for i in R if i in was]
    if not same: return None
    d = float(np.median([math.sqrt(max(was[i][2] - 1, 1) * max(was[i][3] - 1, 1) / (R[i][0] * R[i][1])) for i in same])); need = lambda i, k=1.: (max(2, math.ceil(R[i][0] * d * k)), max(2, math.ceil(R[i][1] * d * k))); area = lambda q: sum(need(i)[0] * need(i)[1] for i in q)
    pos = {i: tuple(was[i]) for i in same if min(was[i][2] / need(i)[0], was[i][3] / need(i)[1]) > .6}; todo = sorted((i for i in R if i not in pos), key=lambda i: -R[i][0] * R[i][1]); occ = np.zeros((size, size), bool); g = 2 * PAD
    if area(todo) > .35 * area(R): return None
    for x, y, w, h in pos.values(): occ[y:y + h, x:x + w] = True
    for i in todo:
        for k in (1, .85, .7, .55):
            w, h = need(i, k); W, H = w + 2 * g, h + 2 * g; I = np.pad(occ.cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32), ((1, 0), (1, 0)))
            free = np.argwhere(I[H:, W:] - I[:-H, W:] - I[H:, :-W] + I[:-H, :-W] == 0) if max(W, H) < size else ()
            if len(free): y, x = (int(v) + g for v in free[0]); pos[i] = (x, y, w, h); occ[y:y + h, x:x + w] = True; break
        else: return None
    return d, pos


def lamps(sc):
    """отпечаток каждого источника: группа, комната и всё, от чего зависит его свет. Окна (portal) здесь же: их сдвиг меняет свет неба"""
    L = []
    for o in sc.objects:
        if o.type != 'LIGHT' or o.get('group') in (None, 'sun'): continue
        d = o.data; v = [d.energy, *d.color, getattr(d, 'size', 0), getattr(d, 'size_y', 0), getattr(d, 'spot_size', 0) or (d.spread if d.type == 'AREA' and d.spread < 3.14 else 0), getattr(d, 'spot_blend', 0), getattr(d, 'shadow_soft_size', 0), *[x for r in o.matrix_world for x in r][:12]]; L.append([o['group'], o.get('room') or '', d.type, *[round(float(x), 3) + 0. for x in v]])
    return sorted(L)


def project(a): return round(float(np.random.default_rng(1).uniform(-1, 1, a.size) @ a.ravel().astype(np.float64)) / max(a.size, 1) ** .5, 7)


def sign(ob):
    """подпись предмета: число вершин и петель, проекции координат и развёртки на случайное направление. Сдвиг на миллиметр её меняет, разница в последнем знаке на другой машине — нет"""
    me = ob.data; v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); M = np.array(ob.matrix_world); v = v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]; u = np.empty(len(me.loops) * 2, np.float32); me.uv_layers['LM'].data.foreach_get('uv', u)
    return [len(me.vertices), len(me.loops), project(v), project(u)]


def islands(me, layer):
    """острова развёртки: грани, соединённые общей вершиной с одинаковыми координатами (штатная функция Blender клеит и чужие, если координаты совпали)"""
    nl, n = len(me.loops), len(me.polygons); vi = np.empty(nl, np.int32); me.loops.foreach_get('vertex_index', vi); ct = np.empty(n, np.int32); me.polygons.foreach_get('loop_total', ct); co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); uv = np.empty(nl * 2, np.float32); me.uv_layers[layer].data.foreach_get('uv', uv)
    k = np.hstack([np.round(co.reshape(-1, 3)[vi] * 2e4), np.round(uv.reshape(-1, 2) * 2e4)]).astype(np.int64); _, k = np.unique(k, axis=0, return_inverse=True); k = k.ravel(); m = n + int(k.max()) + 1
    lab = sp.csgraph.connected_components(sp.coo_matrix((np.ones(nl, np.int8), (np.repeat(np.arange(n), ct), k + n)), shape=(m, m)), directed=False)[1][:n]; o = np.argsort(lab, kind='stable'); return np.split(o, np.flatnonzero(np.diff(lab[o])) + 1)


class Space:
    """объём, куда может заглянуть камера: заливка комнат по вокселям. Грани вне его (тыл шкафов, нутро корпусов) карту почти не занимают"""
    def __init__(s, objs, D, res=.025):
        from scipy import ndimage
        R = [r['rect'] if 'rect' in r else r['poly'] for r in D['rooms']]; B = [(min(p[0] for p in r) / 1000, min(p[1] for p in r) / 1000, max(p[0] for p in r) / 1000, max(p[1] for p in r) / 1000) for r in R]
        B2 = [(o['rect'][0] / 1000, o['rect'][1] / 1000, o['rect'][2] / 1000, o['rect'][3] / 1000) for o in D['openings']]; P = []
        for o in objs:
            if o.get('variant') or o['kind'] in ('sheer', 'glass', 'emit'): continue
            me = o.data; me.calc_loop_triangles(); n = len(me.loop_triangles); t = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get('vertices', t); v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); M = np.array(o.matrix_world); v = v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]; q = v[t].reshape(-1, 3, 3)
            e = np.maximum(np.linalg.norm(q[:, 1] - q[:, 0], axis=1), np.linalg.norm(q[:, 2] - q[:, 0], axis=1)); k = np.clip(np.ceil(e / (res * .6)).astype(int), 1, 900)
            for m in np.unique(k):
                w = q[k == m]; i, j = np.meshgrid(np.arange(m + 1), np.arange(m + 1)); g = i + j <= m; a, b = i[g] / m, j[g] / m
                for c in range(0, len(w), max(1, 400000 // len(a))): z = w[c:c + max(1, 400000 // len(a))]; P.append((z[:, None, 0] + (z[:, 1] - z[:, 0])[:, None] * a[None, :, None] + (z[:, 2] - z[:, 0])[:, None] * b[None, :, None]).reshape(-1, 3).astype(np.float32))
        P = np.concatenate(P); s.res = res; s.lo = np.array([min(b[0] for b in B + B2), min(b[1] for b in B + B2), -.05]) - .1; hi = np.array([max(b[2] for b in B + B2), max(b[3] for b in B + B2), P[:, 2].max()]) + .1; s.n = np.ceil((hi - s.lo) / res).astype(int)
        occ = np.zeros(s.n, bool); i = np.floor((P - s.lo) / res).astype(int); i = i[((i >= 0) & (i < s.n)).all(1)]; occ[tuple(i.T)] = True; ok = np.zeros(s.n, bool)
        for x0, y0, x1, y1 in B2: a, b = np.floor((np.array([x0, y0]) - s.lo[:2]) / res).astype(int), np.ceil((np.array([x1, y1]) - s.lo[:2]) / res).astype(int); ok[a[0]:b[0], a[1]:b[1]] = True
        rm = []
        for r in R:                                                # комната сложной формы: многоугольник, а не габарит, иначе заливка уходит в стены и соседей
            im = Image.new('L', (int(s.n[0]), int(s.n[1])), 0); ImageDraw.Draw(im).polygon([((p[0] / 1000 - s.lo[0]) / res, (p[1] / 1000 - s.lo[1]) / res) for p in r], fill=1, outline=1); rm.append(np.asarray(im).T > 0); ok[rm[-1]] = True
        lab, _ = ndimage.label(ok & ~occ); s.free = np.zeros(s.n, bool)
        for q in rm: c = np.bincount(lab[q].ravel()); c[0] = 0; s.free |= lab == c.argmax()
        V, F = [], []                                              # и точки в комнатах, откуда грань можно проверить лучом: ниши в стенах заливка не видит
        for o in objs:
            if o.get('variant') or o['kind'] in ('sheer', 'glass', 'emit'): continue
            b = len(V); V += [o.matrix_world @ v.co for v in o.data.vertices]; F += [[b + i for i in p.vertices] for p in o.data.polygons]
        s.tree = BVHTree.FromPolygons(V, F); g = int(.45 / res); E = np.array([(i, j) for q in rm for i, j in np.argwhere(q) if i % g == g // 2 and j % g == g // 2]); E = np.concatenate([np.concatenate([(E + .5) * res + s.lo[:2], np.full((len(E), 1), z)], 1) for z in (.35, 1.6, 2.5)]); s.eyes = E[s.seen(E)]
        s.free = ndimage.binary_dilation(s.free, iterations=1)

    def seen(s, P): i = np.floor((P - s.lo) / s.res).astype(int); i = np.clip(i, 0, s.n - 1); return s.free[tuple(i.T)]

    def peek(s, ob, f):
        """видна ли из какой-нибудь комнаты хоть одна точка граней f"""
        me = ob.data; M = ob.matrix_world; N = M.to_3x3(); rg = np.random.default_rng(5); a = np.array([me.polygons[q].area for q in f]); n = min(160, max(12 * len(f), int(a.sum() / .02)))
        for q in rg.choice(f, n, p=a / a.sum()) if a.sum() > 0 else ():
            p = me.polygons[int(q)]; v = np.array([(M @ me.vertices[i].co)[:] for i in p.vertices]); w = rg.random(len(v)) ** .7; nn = np.array((N @ p.normal).normalized()[:]); c = (v * w[:, None]).sum(0) / w.sum() + nn * .002; d = s.eyes - c; r = np.linalg.norm(d, axis=1); ok = np.flatnonzero((d @ nn > .02) & (r < 6))
            for k in np.r_[ok[np.argsort(r[ok])[:24]], rg.permutation(ok)[:60]]:                     # ближние и случайные дальние: щель за телевизором видна только издалека
                if s.tree.ray_cast(c, d[k] / r[k], r[k] - .004)[0] is None: return True
        return False

    def faces(s, ob):
        """доля видимых точек у каждой грани"""
        me = ob.data; M = np.array(ob.matrix_world); v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]; me.calc_loop_triangles(); n = len(me.loop_triangles); t = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get('vertices', t); pi = np.empty(n, np.int32); me.loop_triangles.foreach_get('polygon_index', pi)
        q = v[t].reshape(-1, 3, 3); c = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]); a = np.linalg.norm(c, axis=1); nn = c / np.maximum(a, 1e-12)[:, None]; k = np.clip((np.sqrt(a) / .05).astype(int), 1, 40) ** 2; rg = np.random.default_rng(3); ix = np.repeat(np.arange(n), k); r = np.sqrt(rg.random(len(ix))); w = rg.random(len(ix)); two = ob['kind'] == 'sheer'
        P = q[ix, 0] * (1 - r)[:, None] + q[ix, 1] * (r * (1 - w))[:, None] + q[ix, 2] * (r * w)[:, None]; hit = s.seen(P + nn[ix] * s.res * 1.6) | (s.seen(P - nn[ix] * s.res * 1.6) if two else False); np_ = len(me.polygons); W = a[ix] / k[ix]
        return np.bincount(pi[ix], W * hit, np_), np.bincount(pi[ix], W, np_)


SIDE = {}          # предмет -> сторона каждой грани, если ткань разделили на лицо и изнанку


def heal(ob, side):
    """у смятой ткани отдельные треугольники вывернуты в развёртке и попадают на карту другой стороны: на лице видна тёмная царапина. Ставим их к соседям, раскладка от этого не меняется"""
    me = ob.data; nb = {}; N = np.array([p.normal[:] for p in me.polygons]); lm = me.uv_layers['LM'].data; was = side.copy()
    for p in me.polygons:
        if side[p.index]: [nb.setdefault(e, []).append(p.index) for e in p.edge_keys]
    near = [[] for _ in me.polygons]
    for q in nb.values():
        for a in q: near[a] += [b for b in q if b != a and N[a] @ N[b] > .3]
    for _ in range(6):
        bad = [i for i, q in enumerate(near) if len(q) > 1 and side[i] * side[q].sum() < 0]
        if not bad: break
        side[bad] *= -1
    lab = np.empty(len(me.polygons), np.int32); at = {}; n = 0
    for k, f in enumerate(islands(me, 'LM')): lab[np.array(f)] = k
    for p in me.polygons:
        if side[p.index] == was[p.index]: [at.setdefault((v, lab[p.index]), lm[l].uv[:]) for v, l in zip(p.vertices, p.loop_indices)]
    for i in np.flatnonzero(side != was):
        p = me.polygons[i]; c = [lab[b] for b in near[i] if side[b] == was[b] == side[i]]
        for k in sorted(set(c), key=c.count, reverse=True):
            q = [at.get((v, k)) for v in p.vertices]
            if None not in q: n += 1; [setattr(lm[l], 'uv', x) for l, x in zip(p.loop_indices, q)]; break
    return n


def twins(me, R, U, n):
    """ламели жалюзи тоньше текселя, и порознь их верх и низ сливаются на карте в одно пятно. Поэтому одинаковые острова одной стороны и одной ступени высоты (их n) делят общую полосу -> {остров: остров, чьё место он занимает}"""
    np_ = len(me.polygons); C, N = np.empty(np_ * 3, np.float32), np.empty(np_ * 3, np.float32); me.polygons.foreach_get('center', C); me.polygons.foreach_get('normal', N); C, N = C.reshape(-1, 3)[:, 2], N.reshape(-1, 3)[:, 2]
    ext = [tuple(np.round(np.sort(np.ptp(U[L] * k, axis=0)), 2)) for _, L, k in R]; top = max(set(ext), key=ext.count); G = {}
    for s in (1, -1):
        I = [i for i, e in enumerate(ext) if e == top and N[R[i][0]].mean() * s > 0]; z = np.array([C[R[i][0]].mean() for i in I]); o = np.argsort(z); d = np.diff(z[o]); gap = np.empty(len(I)); gap[o] = np.minimum(np.r_[9, d], np.r_[d, 9]); far = z[gap > .01]
        for i, q, e in zip(I, z, gap): G.setdefault((s, 'стопка' if e <= .01 else min(n - 1, int((q - far.min()) / max(np.ptp(far), 1e-6) * n))), []).append(i)
    return {i: max(q) for q in G.values() for i in q}                 # на карте остаётся последний нарисованный


HID = {}          # предмет -> [сколько островов, номера спрятанных]. Уходит в lay.json вместе со светом


def settled(objs, lay, near=.6):
    """предметы, которых правка не касается: сами прежние, и ближе near ничего не сдвинулось. Для них спрятанные грани берутся из прошлой раскладки. Иначе кресло, отодвинутое в гостиной, меняет
    обзор на цоколь кухни через два проёма, развёртка кухни сдвигается, и её приходится печь заново"""
    B = {}; now = {}
    for o in objs:
        if o['kind'] in ('floor', 'wall', 'ceiling', 'item', 'sheer') and not o.get('variant'): v = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get('co', v); M = np.array(o.matrix_world); v = v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]; B[o['oid']] = (v.min(0), v.max(0)); now[o['oid']] = [len(o.data.vertices), len(o.data.loops), project(v)]
    same = lambda i: i in lay and now[i][:2] == lay[i]['sig'][:2] and abs(now[i][2] - lay[i]['sig'][2]) < 3e-6
    hot = [b for i, b in B.items() if not same(i)] + [tuple(np.array(q) for q in o['box']) for i, o in lay.items() if i not in now or not same(i)]
    return {i: lay[i]['hid'] for i, (a, b) in B.items() if same(i) and 'hid' in lay[i] and all(np.maximum(a - q, p - b).max() >= near for p, q in hot)}


def unwrap(ob, dens, space=None, keep=None):
    """ -> (uv по петлям в прямоугольнике 0..1, ширина м, высота м)"""
    me = ob.data
    for l in [l for l in me.uv_layers if l.name == 'LM']: me.uv_layers.remove(l)
    if ob['kind'] == 'floor':
        v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3); x0, y0, x1, y1 = ob['lmbox'] if 'lmbox' in ob else (*v.min(0)[:2], *v.max(0)[:2]); vi = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', vi)
        me.uv_layers.new(name='LM'); return (v[vi][:, :2] - [x0, y0]) / [x1 - x0, y1 - y0], x1 - x0, y1 - y0
    nl, np_ = len(me.loops), len(me.polygons); g_ = lambda k, n, t: (lambda a: (me.polygons.foreach_get(k, a), a)[1])(np.empty(n, t)); st, ct, ar, mi = g_('loop_start', np_, np.int32), g_('loop_total', np_, np.int32), g_('area', np_, np.float32), g_('material_index', np_, np.int32)
    dark = np.array([s.material.name == 'dark' for s in ob.material_slots] or [False])[mi]; loops = lambda f: np.concatenate([np.arange(st[q], st[q] + ct[q]) for q in f])

    def layer(name): u = np.empty(nl * 2, np.float32); me.uv_layers[name].data.foreach_get('uv', u); return u.reshape(-1, 2).astype(np.float64)
    U = layer('UVMap'); me.uv_layers.active = me.uv_layers['UVMap']; R = []; bad = []

    def area2(U, f):
        a = 0
        for q in f: u = U[st[q]:st[q] + ct[q]]; a += abs(np.dot(u[:, 0], np.roll(u[:, 1], -1)) - np.dot(u[:, 1], np.roll(u[:, 0], -1))) / 2
        return a
    sg = np.array([np.dot(U[a:a + c, 0], np.roll(U[a:a + c, 1], -1)) - np.dot(U[a:a + c, 1], np.roll(U[a:a + c, 0], -1)) for a, c in zip(st, ct)])

    def fit(f):                                    # масштаб острова или None, если он накладывается сам на себя либо слишком растянут
        A2, A3 = area2(U, f), float(ar[f].sum()); L = loops(f); lo, hi = U[L].min(0), U[L].max(0); sz = hi - lo
        if not (A2 > 1e-12 and min(sz) > 1e-9): return None
        if len(f) > 1:
            n = 160 if len(f) < 3000 else 320; k = (n - 4) / max(sz); im = Image.new('L', (n, n), 0); dr = ImageDraw.Draw(im)
            for q in f: dr.polygon([tuple(x) for x in ((U[st[q]:st[q] + ct[q]] - lo) * k + 2)], fill=1)
            if np.asarray(im).sum() / k / k < A2 * .93: return None
        r = np.array([area2(U, [q]) for q in f]) / np.maximum(ar[f], 1e-12); w = ar[f] / A3; o = np.argsort(r); lo10 = r[o][np.searchsorted(np.cumsum(w[o]), .12)]; k = 1 / math.sqrt(max(lo10, 1e-12)) * .92
        return k if A2 * k * k < A3 * 2.6 else None
    flat = ob.get('lmflat')                    # рельеф, снятый сверху (стянутая подушка): крутые стенки на карте сжаты, зато она не рассыпается на сотню кусочков
    for f in islands(me, 'UVMap'):           # родная развёртка острова годится почти всегда; лицо и изнанка ткани делятся по направлению обхода. У длинной шторы подгиб слишком мал, чтобы fit() заметил наложение, поэтому у складок (aniso) стороны делятся всегда
        f = np.array(f); fold = ob.get('aniso') and min((sg[f] > 0).sum(), (sg[f] < 0).sum()) > 20; k = flat if flat and len(f) > 200 else None if fold else fit(f); side = None if k else SIDE.setdefault(ob.name, np.zeros(np_, np.int8)); parts = [(f, k)] if k else [(g, fit(g)) for g in (f[sg[f] > 0], f[sg[f] < 0], f[sg[f] == 0]) if len(g)]
        if side is not None: side[f] = np.sign(sg[f])
        for g, k in parts:
            if k: R.append([list(g), loops(g), k])
            else: bad += list(g)
    lm = me.uv_layers.new(name='LM', do_init=True)
    if bad:
        me.uv_layers.active = lm; sel = np.zeros(np_, bool); sel[bad] = True; bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active = ob; bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='DESELECT'); bpy.ops.object.mode_set(mode='OBJECT'); me.polygons.foreach_set('select', sel); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.uv.smart_project(angle_limit=math.radians(58), island_margin=0, area_weight=.3, correct_aspect=False, scale_to_bounds=False); bpy.ops.object.mode_set(mode='OBJECT')
        V = layer('LM'); lb = loops(bad); U[lb] = V[lb]; q = np.arange(nl, dtype=np.float32).repeat(2) + 1000; q = q.reshape(-1, 2); q[lb] = V[lb]; me.uv_layers['LM'].data.foreach_set('uv', q.ravel())   # годные грани уводим в сторону, чтобы не склеились с новыми
        for f in islands(me, 'LM'):
            if sel[f[0]]: R.append([f, loops(f), math.sqrt(ar[f].sum() / max(area2(U, f), 1e-14))])
    g = 3 / dens; Q = []; n0 = len(R); T = twins(me, R, U, ob['twins']) if ob.get('twins') else {}              # зазор между островами в метрах
    old = set(keep[1]) if keep and keep[0] == n0 else None; vis = space.faces(ob) if space and old is None else None; H = []
    for n, (f, L, k) in enumerate(R):
        hid = dark[f].all() or (n in old if old is not None else vis is not None and vis[0][f].sum() < .01 * vis[1][f].sum() and not space.peek(ob, f)); H += [n] if hid else []; u = U[L] * k * (.05 if hid else 1); lo, hi = u.min(0), u.max(0); ob['hidden'] = ob.get('hidden', 0) + (float(ar[f].sum()) if hid else 0)
        if ob.get('aniso') and not hid and len(f) > 60: u = u * [ob['aniso'], 1 / ob['aniso']]; lo, hi = u.min(0), u.max(0)      # складки штор: поперёк карта гуще, по высоте реже
        if hi[1] - lo[1] > hi[0] - lo[0]: u = np.stack([u[:, 1], -u[:, 0]], 1); lo, hi = u.min(0), u.max(0)
        if not hid: z = np.maximum(1, 1.7 / dens / np.maximum(hi - lo, 1e-6)); u = u * z; lo, hi = u.min(0), u.max(0)      # узкий торец должен накрыть хотя бы один центр текселя
        if n in T: u = u * [1, .06 / (hi[1] - lo[1])]; lo, hi = u.min(0), u.max(0)
        U[L] = u - lo
        if T.get(n, n) == n: Q.append((n, *(hi - lo), L))
    if space and 'oid' in ob: HID[ob['oid']] = [n0, H]
    SAVE = {n: R[n][1] for n in T}; R = Q; tot = sum((w + g) * (h + g) for _, w, h, _ in R); wm = max(w for _, w, _, _ in R) + g; best = None
    for f in (.85, 1., 1.2, 1.5, 2.):
        W = max(wm, math.sqrt(tot) * f); sk = Skyline(W); pos = [(n, sk.add(w + g, h + g)) for n, w, h, _ in sorted(R, key=lambda r: (-r[2], -r[1]))]
        if best is None or W * sk.h < best[0]: best = (W * sk.h, dict(pos))
        if wm >= math.sqrt(tot) * 1.5: break
    P = best[1]; W = max(P[n][0] + w for n, w, _, _ in R); Z = max(P[n][1] + h for n, _, h, _ in R)
    for n, w, h, L in R: U[L] += P[n]
    for n, q in T.items():
        if n != q: U[SAVE[n]] += P[q]
    ob['islands'] = n0; return U / [W, Z], W, Z


DEN = {}          # сколько текселей пришлось на метр в каждом листе


def run(objs, D, lay=None, log=print):
    """lay = {id: {at, lm, sig, box, hid}} — раскладка, под которую уже испечён свет"""
    was = {}; keep = settled(objs, lay) if lay else {}
    for i, q in (lay or {}).items(): was.setdefault(q['at'], {})[i] = q['lm']
    t = time.time(); out = {}; sp3 = Space(objs, D); log(f'LM объём {sp3.free.mean():.0%} сетки, {time.time() - t:.1f} с')
    for at, kinds in (('S', ('floor', 'wall', 'ceiling')), ('F', ('item', 'sheer'))):
        obs = [o for o in objs if o['kind'] in kinds and not o.get('variant')]; U = {}; R = []; guess = 100 if at == 'S' else 150
        for o in obs:
            uv, w, h = unwrap(o, guess, sp3, keep.get(o['oid'])); f = o.get('lmw') or DENS.get(o['kind']) or (1.7 if max(o.dimensions) < .5 and o.get('islands', 1) < 120 else 1.25 if max(o.dimensions) < 1.05 and o.get('islands', 1) < 80 else 1); U[o.name] = uv
            if w > h * 1.02 and at == 'F' and False: pass
            R.append((o.name, w * f, h * f))
        old = settle(R, {o.name: was[at][o['oid']] for o in obs if o['oid'] in was[at]}, SIZE) if was and was.get(at) else None; d, pos = old or pack(R, SIZE)      # Blender мог переименовать предмет, поэтому ищем по oid
        if was and was.get(at) and not old: log(f'LM {at}: изменилось слишком много, раскладка новая, свет печь целиком')
        tot = sum(p[2] * p[3] for p in pos.values()) / SIZE ** 2; DEN[at] = round(float(d), 1)
        for o in obs:
            x, y, w, h = pos[o.name]; me = o.data; lm = me.uv_layers['LM']; uv = U[o.name] * [w - 1, h - 1] + [x + .5, y + .5]; lm.data.foreach_set('uv', (uv / SIZE).astype(np.float32).ravel()); o['atlas'] = at; o['lmrect'] = [x, y, w, h]; out[o.name] = [at, x, y, w, h]
            if o.name in SIDE and SIDE[o.name].any(): o['healed'] = heal(o, SIDE[o.name])
            me.uv_layers.active = me.uv_layers['UVMap']
        log(f'LM {at}: {len(obs)} объектов, {sum(o.get("islands", 1) for o in obs)} островов, {d:.0f} текселей/м, заполнение {tot:.0%}, скрыто {sum(o.get("hidden", 0) for o in obs):.0f} м², {time.time() - t:.1f} с')
    # варианты полов живут в прямоугольнике основного пола
    for o in objs:
        if not o.get('variant'): continue
        base = bpy.data.objects[o['base']]; uv, _, _ = unwrap(o, 1); x, y, w, h = base['lmrect']; o.data.uv_layers['LM'].data.foreach_set('uv', ((uv * [w - 1, h - 1] + [x + .5, y + .5]) / SIZE).astype(np.float32).ravel()); o['atlas'] = 'S'; o['lmrect'] = base['lmrect']; o.data.uv_layers.active = o.data.uv_layers['UVMap']
    return out
