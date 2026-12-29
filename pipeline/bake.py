"""Запекает карты света по группам.
    python pipeline/bake.py ATLASES SIZE SPP group[,group]     группы: sky sun-9 … sun-17 general led decor
    ONLY=id,id …  ROOM=hall …                                  допечь отдельные предметы или комнаты в готовые карты того же размера, развёртка та же
Результат: build/lm/<атлас>.<группа>.npy — облучённость / π (линейный RGB, float16)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, time, json, math
import numpy as np
from render import setup, ROOT
import oidn
import sunspots
import seal
from PIL import Image

atl, SIZE, spp, groups = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4].split(',')
raw = '--raw' in sys.argv
OUT = ROOT + '/build/' + os.environ.get('LM', 'lm'); os.makedirs(OUT, exist_ok=True)
ONLY, ROOM = [set(filter(None, os.environ.get(k, '').split(','))) for k in ('ONLY', 'ROOM')]
bpy.ops.wm.open_mainfile(filepath=os.environ.get('SCENE', ROOT + '/build/scene.blend')); sc = bpy.context.scene
sc.render.engine = 'CYCLES'; c = sc.cycles; c.device = 'CPU'; c.use_adaptive_sampling = False; c.max_bounces = 10; c.diffuse_bounces = 10; c.glossy_bounces = 2; c.transmission_bounces = 4; c.transparent_max_bounces = 16; c.caustics_reflective = False; c.caustics_refractive = False; c.use_light_tree = True; c.sample_clamp_indirect = 8; c.blur_glossy = 1.5
if os.environ.get('GUIDE'): c.use_guiding = True; c.use_surface_guiding = True; c.guiding_training_samples = int(os.environ['GUIDE'])
if os.environ.get('THREADS'): sc.render.threads_mode = 'FIXED'; sc.render.threads = int(os.environ['THREADS'])
# рельеф материалов в карты не печём: его добавит шейдер
for m in bpy.data.materials:
    if m.use_nodes:
        for l in [l for l in m.node_tree.links if l.to_socket.name == 'Normal' and l.to_node.type == 'BSDF_PRINCIPLED']: m.node_tree.links.remove(l)
        # у чистого металла нет рассеянного отражения, и карта света для него выходит нулевой: на время запекания он матовый того же цвета
        for n in [n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED']:
            for l in list(n.inputs['Metallic'].links): m.node_tree.links.remove(l)
            n.inputs['Metallic'].default_value = 0
seal.seal(sc)


def zones():
    """какие окна видны из комнаты: свои и соседние через проём без двери. Неба через чужие окна почти нет, а лучи на них уходят, и стены выходят пятнами"""
    from shapely.geometry import Polygon, Point, box
    D = json.load(open(ROOT + '/data/apartment.json')); P = {r['id']: Polygon(r['poly']) for r in D['rooms']}; near = {k: {k} for k in P}
    for o in D['openings']:
        if o['kind'] in ('portal', 'balcony'): t = [k for k, p in P.items() if p.distance(box(*o['rect'])) < 60]; [near[k].update(t) for k in t]
    L = sorted((o for o in sc.objects if o.type == 'LIGHT' and o.get('group') == 'portal'), key=lambda o: o.name); own = [min(P, key=lambda k: P[k].distance(Point(o.matrix_world.translation.x * 1000, o.matrix_world.translation.y * 1000))) for o in L]
    return L, {k: tuple(i for i, r in enumerate(own) if r in near[k]) or tuple(range(len(L))) for k in P}


PORT, ZONE = zones(); print('ОКНА', {k: [PORT[i].name for i in v] for k, v in ZONE.items()}, flush=True)
JO = {}; MINE = {}; CLAMP = float(os.environ.get('CLAMP', c.sample_clamp_indirect)); LAMPS = ('led', 'general', 'decor', 'hall'); DIRECT = os.environ.get('PASS') == 'direct'
for A in 'SF':
    obs = [o for o in sc.objects if o.type == 'MESH' and o.get('atlas') == A and not o.get('variant') and (not (ONLY or ROOM) or o['oid'] in ONLY or o['room'] in ROOM)]; bpy.ops.object.select_all(action='DESELECT')
    if not obs: continue
    MINE[A] = [tuple(o['lmrect']) for o in obs]; JO[A] = {}; part = {}
    for o in obs: part.setdefault(ZONE[o['room']], []).append(o)
    for z, q in sorted(part.items()):
        bpy.ops.object.select_all(action='DESELECT')
        for o in q: o.select_set(True)
        bpy.context.view_layer.objects.active = q[0]; bpy.ops.object.join() if len(q) > 1 else None; JO[A][z] = bpy.context.view_layer.objects.active; JO[A][z].name = f'ATLAS_{A}_' + '_'.join(map(str, z))


def pick(A, z=None):
    """что печём: весь атлас или одну группу комнат"""
    bpy.ops.object.select_all(action='DESELECT')
    for k, o in JO[A].items():
        if z in (None, k): o.select_set(True); bpy.context.view_layer.objects.active = o


dn = oidn.Denoiser(int(os.environ.get('THREADS', 0))); print('OIDN', dn.kind, flush=True)


FLAT = [()]
LOW = [np.zeros(1, bool)] * 2          # спрятанные грани: крошечные на карте; крошечные или закрытые целиком
RECT = {A: [] for A in 'SF'}
SJ = json.load(open(next(p for p in (os.environ.get('SCENE', '').replace('.blend', '.json'), ROOT + '/build/scene.json') if p and os.path.exists(p)))); DEN = SJ.get('dens') or {}; TPM = [105]          # текселей карты 2048 на метр
for o in SJ['objects']:
    if 'lm' in o and 'variant' not in o: RECT[o['atlas']].append((o['room'], o['kind'], *o['lm']))


def fill(a, mask, rim=4):
    """поле вокруг острова повторяет его край: шейдер при сглаживании берёт и соседние тексели, чужое значение там видно швом. Дальше пустоты заливаются по пирамиде: гладко, без полос, хорошо жмётся"""
    a = a * mask[..., None]; w = mask.astype(np.float32)
    for _ in range(rim):
        q, n = [sum(np.roll(v, st, (0, 1)) for st in ((0, 1), (1, 0), (0, -1), (-1, 0))) for v in (a, w)]; new = (w == 0) & (n > 0); a[new] = q[new] / n[new][:, None]; w[new] = 1
    L = [(a, w)]
    while L[-1][0].shape[0] > 4: c, w = L[-1]; h = c.shape[0] // 2; q = lambda x: x.reshape(h, 2, h, 2, -1).sum((1, 3)); L.append((q(c), q(w)[..., 0]))
    c, w = L[-1]; r = c / np.maximum(w, 1e-6)[..., None]
    for c, w in L[-2::-1]: up = r.repeat(2, 0).repeat(2, 1); r = np.where((w > 0)[..., None], c / np.maximum(w, 1e-6)[..., None], up)
    return r.astype(np.float32)


def guides(A, ao):
    """номер острова развёртки на каждый тексель, цвет острова и гладкие нормали — подсказки шумоподавителю"""
    from lightmap import islands
    FLAT[0] = set(); top = 0; lab = []; ar = [np.zeros(1)]
    for o in JO[A].values():
        me = o.data; isl = np.zeros(len(me.polygons), np.int32); f_ = np.empty(len(isl), np.float32); me.polygons.foreach_get('area', f_)
        for k, f in enumerate(islands(me, 'LM')): isl[np.array(f)] = k + 1
        ar.append(np.bincount(isl, f_, int(isl.max()) + 1)[1:]); FLAT[0] |= {i + top for i in flats(me, isl) if i}; lab.append(isl + top); top += int(isl.max())
    ix, cov = exact(A, lab); ix *= cov; n = np.maximum(np.bincount(ix.ravel(), minlength=top + 1), 1); ar = np.concatenate(ar); core = cov.copy()
    for t in ((0, 1), (1, 0), (0, -1), (-1, 0)): core &= np.roll(ix, t, (0, 1)) == ix
    LOW[0] = np.sqrt(n / np.maximum(ar, 1e-9)) < .2 * TPM[0] * SIZE / 2048; LOW[0][0] = False; LOW[1] = LOW[0] | ((np.bincount(ix.ravel(), (cov & (ao < .03)).ravel(), top + 1) / n >= .9) & (np.bincount(ix.ravel(), core.ravel(), top + 1) > 12)); LOW[1][0] = False
    ix = np.where(cov, ix, border(A, lab, cov))
    C = np.random.default_rng(1).random((top + 1, 3)).astype(np.float32) * .8 + .15; C[0] = .5; pick(A)
    c.samples = 1; bpy.ops.object.bake(type='NORMAL', normal_space='OBJECT', margin=0, use_clear=True, uv_layer='LM'); nor = read()[0] * 2 - 1; SEW[0] = pairs(A, lab, ix, cov, nor) if SIZE == 2048 else None; return ix, C[ix], nor, cov


def border(A, lab, cov):
    """чьё поле вокруг островов: хозяин пустого текселя — остров, чей край к нему ближе, а спрятанная грань уступает видимой. Если поле между скруглением подушки и её спинкой достаётся обоим сразу, на шве горит полоска"""
    T = [[], [], []]; g = lambda s, k, w, t: (lambda a: (s.foreach_get(k, a), a.reshape(-1, w) if w > 1 else a)[1])(np.empty(len(s) * w, t))
    for o, isl in zip(JO[A].values(), lab):
        me = o.data; st, ct = [g(me.polygons, k, 1, np.int32) for k in ('loop_start', 'loop_total')]; a = g(me.uv_layers['LM'].data, 'uv', 2, np.float32).astype(np.float64); a = np.stack([a[:, 0], 1 - a[:, 1]], 1) * SIZE
        n = len(a); fi = np.repeat(np.arange(len(st)), ct); nx = np.arange(n) + 1; e = nx >= (st + ct)[fi]; nx[e] = st[fi][e]; b = a[nx]; I = isl[fi]
        q = lambda p: (np.round(p[:, 0] * 256).astype(np.int64) << 24) + np.round(p[:, 1] * 256).astype(np.int64); u, v = q(a), q(b); K = np.unique(np.concatenate([u, v]), return_inverse=True)[1].ravel(); u, v = K[:n].astype(np.int64), K[n:].astype(np.int64); m = int(K.max()) + 1
        out = ~np.isin((I * m + u) * m + v, (I * m + v) * m + u) & (u != v); a, b, I = a[out], b[out], I[out]; k = np.ceil(np.hypot(*(b - a).T) * 3).astype(int) + 1; r = np.repeat(np.arange(len(a)), k); t = (np.arange(len(r)) - np.repeat(np.cumsum(k) - k, k)) / np.maximum(k[r] - 1, 1); p = a[r] + (b - a)[r] * t[:, None]; f = np.floor(p).astype(int)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                x, y = f[:, 0] + dx, f[:, 1] + dy; ok = (x >= 0) & (y >= 0) & (x < SIZE) & (y < SIZE); ok[ok] = ~cov[y[ok], x[ok]]; d = np.hypot(x + .5 - p[:, 0], y + .5 - p[:, 1]) + 2 * LOW[1][I[r]]; ok &= d < 3.6; T[0].append((y * SIZE + x)[ok]); T[1].append(I[r][ok]); T[2].append(d[ok].astype(np.float32))
    t, i, d = [np.concatenate(x) for x in T]; od = np.argsort(-d, kind='stable'); own = np.zeros(SIZE * SIZE, np.int64); own[t[od]] = i[od]; return own.reshape(SIZE, SIZE)


SEW = [None]


def pairs(A, lab, ix, cov, nor):
    """швы развёртки на гладком месте: одна и та же точка поверхности лежит на карте дважды. По обе стороны шва берём по четыре текселя вглубь острова -> (тексели [2, 4, n], годятся ли)"""
    g = lambda s, k, w, t: (lambda a: (s.foreach_get(k, a), a.reshape(-1, w) if w > 1 else a)[1])(np.empty(len(s) * w, t)); P, N, U, C, I, X, M = [], [], [], [], [], [], []; m = 0
    for o, isl in zip(JO[A].values(), lab):
        me = o.data; W = np.array(o.matrix_world); st, ct = [g(me.polygons, k, 1, np.int32) for k in ('loop_start', 'loop_total')]; p = g(me.vertices, 'co', 3, np.float32)[g(me.loops, 'vertex_index', 1, np.int32)] @ W[:3, :3].T + W[:3, 3]; q = g(me.corner_normals, 'vector', 3, np.float32); M.append(q); n = q @ np.linalg.inv(W[:3, :3])
        u = g(me.uv_layers['LM'].data, 'uv', 2, np.float32).astype(np.float64); u = np.stack([u[:, 0], 1 - u[:, 1]], 1) * SIZE; fi = np.repeat(np.arange(len(st)), ct); nx = np.arange(len(p)) + 1; e = nx >= (st + ct)[fi]; nx[e] = st[fi][e]; c_ = np.stack([np.bincount(fi, u[:, k], len(st)) / ct for k in (0, 1)], 1)[fi]
        P.append(p); N.append(n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)); U.append(u); C.append(c_); I.append(isl[fi]); X.append(nx + m); m += len(p)
    P, N, U, C, I, X, M = [np.concatenate(v) for v in (P, N, U, C, I, X, M)]; k = np.unique(np.round(P * 2e4).astype(np.int64), axis=0, return_inverse=True)[1].ravel().astype(np.int64); a, b = k, k[X]; key = np.minimum(a, b) * (int(k.max()) + 1) + np.maximum(a, b); od = np.argsort(key, kind='stable'); od = od[a[od] != b[od]]; H = []
    for s in (1, 2, 3): i, j = od[:-s], od[s:]; q = key[i] == key[j]; H.append((i[q], j[q]))
    i, j = [np.concatenate([h[s] for h in H]) for s in (0, 1)]; i1 = X[i]; sw = a[i] != a[j]; j0, j1 = np.where(sw, X[j], j), np.where(sw, j, X[j])          # j0 — та же точка, что i
    q = (np.abs(U[i] - U[j0]).max(1) + np.abs(U[i1] - U[j1]).max(1) > .02) & ((N[i] * N[j0]).sum(1) > .87) & ((N[i1] * N[j1]).sum(1) > .87) & (I[i] > 0) & (I[j] > 0); i, i1, j, j0, j1 = [v[q] for v in (i, i1, j, j0, j1)]
    ln = np.maximum(np.hypot(*(U[i1] - U[i]).T), np.hypot(*(U[j1] - U[j0]).T)); ok = ln > .05; i, i1, j, j0, j1, ln = [v[ok] for v in (i, i1, j, j0, j1, ln)]; k = np.ceil(ln * 2).astype(int) + 1; r = np.repeat(np.arange(len(i)), k); t = ((np.arange(len(r)) - np.repeat(np.cumsum(k) - k, k) + .5) / k[r])[:, None]; T = np.zeros((2, 4, len(r)), np.int64); G = np.zeros(T.shape, bool)
    for s, (p0, p1, f) in enumerate(((i, i1, i), (j0, j1, j))):
        e = U[p1] - U[p0]; n = np.stack([-e[:, 1], e[:, 0]], 1) / np.maximum(np.hypot(*e.T), 1e-6)[:, None]; n *= np.where(((C[f] - U[p0]) * n).sum(1) < 0, -1, 1)[:, None]
        for h in range(4): p = np.floor(U[p0][r] + e[r] * t + n[r] * (h + .5)).astype(int); x, y = np.clip(p, 0, SIZE - 1).T; T[s, h] = y * SIZE + x; G[s, h] = cov[y, x] & (ix[y, x] == I[f][r]) & ((nor[y, x] * M[p0][r]).sum(1) > (.8, .7, .5, .3)[h])          # узкая фаска не должна тянуть за собой фасад, который смотрит в другую сторону
    G[:, 1:] &= G[:, :1]; return T, G


def sew(d, ix, mask):
    """свет по обе стороны гладкого шва сходится к общему значению. Крайнему ряду не верим: шумодав подмешивает туда соседа по карте, поэтому продолжаем второй и третий"""
    if SEW[0] is None: return d
    T, G = SEW[0]; G = G & mask.ravel()[T]; v = np.log(np.maximum(d.reshape(-1, 3), 1e-5)); E = []
    for s in (0, 1): a, b, c_ = [v[T[s, h]] for h in (0, 1, 2)]; E.append(np.where(G[s, 1][:, None], b + np.where(G[s, 2][:, None], np.clip(b - c_, -.5, .2), 0), a))
    r = E[1] - E[0]; ok = G[0, 0] & G[1, 0] & G[0, 1] & G[1, 1] & (np.abs(r).max(1) < 1.8); acc = np.zeros_like(v); w = np.zeros(len(v), np.float32)
    for s in (0, 1):
        for h, f in enumerate((1, .62, .3, .1)):
            q = ok & G[s, h]; m = r[q] * (.5 if s == 0 else -.5) * f + (E[s][q] - v[T[s, 0][q]] if h == 0 else 0); t = T[s, h][q]; w += np.bincount(t, minlength=len(w)).astype(np.float32); acc += np.stack([np.bincount(t, m[:, k], len(w)) for k in range(3)], 1).astype(np.float32)
    acc, w = acc.reshape(d.shape), w.reshape(ix.shape); p, n = acc.copy(), w.copy()
    for t in ((0, 1), (1, 0), (0, -1), (-1, 0)): q = np.roll(ix, t, (0, 1)) == ix; p += np.roll(acc, t, (0, 1)) * q[..., None] * .5; n += np.roll(w, t, (0, 1)) * q * .5
    return np.where((w > 0)[..., None], d * np.exp(p / np.maximum(n, 1e-6)[..., None]), d).astype(np.float32)


def burr(d, ix, mask, nor, k=3):
    """угол острова, задетый самым краешком: яркость там делится на крошечную долю накрытия и выстреливает в десятки раз или проваливается в черноту -> тексели, которым можно верить. Длинные светлые полосы по краю — настоящие фаски, их не трогаем"""
    from scipy.ndimage import label
    y = d @ np.array([.2126, .7152, .0722], np.float32); own = np.where(mask, ix, 0); core = own > 0; s = np.zeros_like(y); w = np.zeros_like(y); n = np.zeros_like(d)
    for t in ((0, 1), (1, 0), (0, -1), (-1, 0)): core &= np.roll(own, t, (0, 1)) == own
    for i in range(-2, 3):
        for j in range(-2, 3): q = np.roll(own * core, (i, j), (0, 1)) == own; q &= own > 0; s += np.roll(y, (i, j), (0, 1)) * q; w += q; n += np.roll(nor, (i, j), (0, 1)) * q[..., None]
    m = s / np.maximum(w, 1); bad = (own > 0) & ~core & (w > 1) & ((y > k * m + 1e-3) | (y * 2.5 < m)) & (((n * nor).sum(-1) > .9 * np.linalg.norm(n, axis=-1) * np.linalg.norm(nor, axis=-1)) | (y > 8 * m)); lb = label(bad, np.ones((3, 3)))[0]; return mask & ~(bad & (np.bincount(lb.ravel())[lb] <= 4))


def exact(A, lab):
    """чей это тексель по счёту самого Blender -> (номер острова, накрыт ли)"""
    mt = bpy.data.materials.new('kv_isl'); mt.use_nodes = True; mt.cycles.emission_sampling = 'NONE'; nt = mt.node_tree; nt.nodes.clear(); at, em, out, n = [nt.nodes.new(k) for k in ('ShaderNodeAttribute', 'ShaderNodeEmission', 'ShaderNodeOutputMaterial', 'ShaderNodeTexImage')]
    at.attribute_name = 'kv_isl'; nt.links.new(at.outputs['Fac'], em.inputs['Strength']); nt.links.new(em.outputs[0], out.inputs[0]); n.image = img; nt.nodes.active = n; was = []
    for o, v in zip(JO[A].values(), lab):
        o.data.attributes.new('kv_isl', 'FLOAT', 'FACE').data.foreach_set('value', v.astype(np.float32))
        for s in o.material_slots: was.append((s, s.material)); s.material = mt
    pick(A); c.samples = 1; bpy.ops.object.bake(type='EMIT', margin=0, use_clear=True, uv_layer='LM'); a, m = read()
    for s, q in was: s.material = q
    return np.rint(a[..., 0]).astype(np.int64), m


def occl():
    """открытость текселя в радиусе 25 см: 0 — закрыт вплотную"""
    L = sc.world.light_settings; was = L.distance, c.samples; L.distance = .25; c.samples = 24; bpy.ops.object.bake(type='AO', margin=0, use_clear=True, uv_layer='LM'); L.distance, c.samples = was; return read()[0][..., 1]


def shut(ix, ao, wall):
    """тексели, закрытые вплотную: за мебелью, выше линии потолка. Там темно, и шумодав вытаскивал эту темноту на видимый край. Остров, закрытый целиком, не трогаем"""
    from scipy.ndimage import binary_dilation
    q = (ao < .03) & (ix > 0); n = np.bincount(ix.ravel()); share = np.bincount(ix.ravel(), q.ravel()) / np.maximum(n, 1); q &= share[ix] < .9
    return binary_dilation(q) & (ix > 0) if wall else q


def level(rgb, ix, mask):
    """средняя яркость каждого острова, без верхних выбросов"""
    n = int(ix.max()) + 1; i = np.where(mask, ix, 0).ravel(); v = (rgb @ np.array([.2126, .7152, .0722], np.float32)).ravel(); c = np.maximum(np.bincount(i, minlength=n), 1); a = np.bincount(i, v, n) / c; a = np.bincount(i, np.minimum(v, 6 * a[i]), n) / c; a[0] = 1; return np.maximum(a, 1e-4).astype(np.float32)


def rim(d, ix, mask, n=2):
    """кайма острова за последним накрытым текселем повторяет его собственный край, а не соседний остров -> (карта, где есть свои значения)"""
    d = d.copy(); ok = mask & (ix > 0)
    for _ in range(n):
        a = np.zeros_like(d); w = np.zeros(ix.shape, np.float32)
        for t in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)): q = (np.roll(ix, t, (0, 1)) == ix) & np.roll(ok, t, (0, 1)); a += np.roll(d, t, (0, 1)) * q[..., None]; w += q
        new = ~ok & (ix > 0) & (w > 0); d[new] = a[new] / w[new][:, None]; ok |= new
    return d, ok


def read(): a = np.empty(SIZE * SIZE * 4, np.float32); img.pixels.foreach_get(a); a = a.reshape(SIZE, SIZE, 4)[::-1]; return np.nan_to_num(a[..., :3]).copy(), a[..., 3] > .02          # альфа — непрозрачность материала: у тюля она меньше половины, и с порогом .5 его свет выбрасывался


def calm(rgb):
    """одиночные битые тексели (складка ткани, вырожденный треугольник) заменяем соседями"""
    from scipy.ndimage import median_filter
    y = rgb @ np.array([.2126, .7152, .0722], np.float32); m = median_filter(y, 5); bad = (y > 2.6 * m + 1e-4) | (y < .22 * m); med = np.stack([median_filter(rgb[..., i], 5) for i in range(3)], -1); return np.where(bad[..., None], med, rgb)


def tint(d, ix, steps=(1, 2, 4, 8)):
    """цвет отражённого света меняется плавно: выравниваем оттенок в пределах острова, яркость не трогаем"""
    y = d @ np.array([.2126, .7152, .0722], np.float32) + 1e-6; ch = d / y[..., None]; w0 = y ** .5
    for s in steps:
        k = max(1, round(s * SIZE / 2048)); acc = ch * w0[..., None]; wt = w0.copy()
        for dy, dx in ((0, k), (k, 0), (0, -k), (-k, 0), (k, k), (k, -k), (-k, k), (-k, -k)):
            w = np.where(np.roll(ix, (dy, dx), (0, 1)) == ix, np.roll(w0, (dy, dx), (0, 1)), 0) * (.7 if dy and dx else 1); acc += np.roll(ch, (dy, dx), (0, 1)) * w[..., None]; wt += w
        ch = acc / wt[..., None]
    return (ch / np.maximum(ch @ np.array([.2126, .7152, .0722], np.float32), 1e-6)[..., None] * y[..., None]).astype(np.float32)


def flats(me, isl):
    """номера плоских островов: клавиши, розетки, торцы, фасады. Фаска по краю не мешает"""
    n = len(me.polygons); N = np.empty(n * 3, np.float32); me.polygons.foreach_get('normal', N); N = N.reshape(-1, 3); a = np.empty(n, np.float32); me.polygons.foreach_get('area', a); M = np.zeros((isl.max() + 1, 3)); np.add.at(M, isl, N * a[:, None]); M /= np.maximum(np.linalg.norm(M, axis=1), 1e-12)[:, None]
    t = (N * M[isl]).sum(1) > .98; return set(np.flatnonzero(np.bincount(isl, a * t, len(M)) > .75 * np.maximum(np.bincount(isl, a, len(M)), 1e-12)))


def thin(d, ix, wide=10, flat=()):
    """рамы, ручки, кромки: полосы в несколько текселей. Шумодаву там не за что зацепиться, поэтому усредняем вдоль полосы внутри острова. Мелкие плоские детали (клавиши, розетки) усредняем во все стороны"""
    from scipy.ndimage import find_objects, gaussian_filter, gaussian_filter1d
    k = SIZE / 2048; out = d.copy()
    for i, bb in enumerate(find_objects(ix.astype(np.int32)), 1):
        if bb is None: continue
        h, w = bb[0].stop - bb[0].start, bb[1].stop - bb[1].start; a, b = min(h, w), max(h, w)
        if i in flat and 4 * k <= a and b <= 30 * k:
            # закрытое соседней деталью темнее вдвое и больше, его не трогаем
            r = ix[bb] == i; y = d[bb].sum(-1); r &= y > .45 * np.percentile(y[r], 75); m = r.astype(np.float32); s = min(3 * k, a / 4); q = np.maximum(gaussian_filter(m, s, mode='constant'), 1e-6); t = out[bb]
            for c_ in range(3): t[..., c_][r] = (gaussian_filter(d[bb][..., c_] * m, s, mode='constant') / q)[r]
            continue
        if a > max(3, wide * k) or b < 3 * a or b < 6: continue
        m = (ix[bb] == i).astype(np.float32); ax = 1 if w >= h else 0; s = min(7 * k, b / 8); q = gaussian_filter1d(m, s, axis=ax, mode='constant'); v = gaussian_filter1d(d[bb] * m[..., None], s, axis=ax, mode='constant'); r = m > 0
        t = out[bb]; t[r] = (v / np.maximum(q, 1e-6)[..., None])[r]
    return out


def nooks(ix, ao):
    """делит острова на открытые места и закрытые мебелью, чтобы размытие не тянуло темноту из-за шкафа на видимую стену"""
    from scipy.ndimage import median_filter
    return ix * 2 + (median_filter(ao, 5) > .1)


def edge(c, r, lim, k):
    """где размытие спорит с картой: 1 — настоящий перепад света, 0 — зерно. Крошечные пятна тоже считаем зерном"""
    from scipy.ndimage import grey_opening
    t = np.zeros(r.shape, np.float32); t[r] = np.clip((np.abs(c) - np.log(lim)) / .4, 0, 1); return grey_opening(t, max(7, round(9 * k)))[r]


def sides(ix, first, d):
    """плафон снаружи и изнутри лежит одним островом, а света внутри в десятки раз больше. Такие острова делим: куда лампа светит прямо и куда нет"""
    from scipy.ndimage import find_objects, uniform_filter
    Y = np.array([.2126, .7152, .0722], np.float32); y = np.maximum((d - first) @ Y, 0); lit = first @ Y > .1 * y + 1e-4; out = ix * 2
    for i, bb in enumerate(find_objects(ix.astype(np.int32)), 1):
        if bb is None: continue
        r = ix[bb] == i; n = uniform_filter(r.astype(np.float32), 3, mode='constant'); a = r & (uniform_filter((r & lit[bb]).astype(np.float32), 3, mode='constant') > .5 * n); b = r & ~a          # одиночный тексель идёт за соседями, иначе на кромке горит точка
        if min(a.sum(), b.sum()) > 20 and not .25 < y[bb][a].mean() / max(y[bb][b].mean(), 1e-6) < 4: out[bb][a] += 1
    return out


def soft(d, ix, size=.11, lim=2., part=8):
    """отражённый свет ламп меняется плавно, а шумодав оставляет в нём зерно: размываем внутри острова, радиус в метрах, но не шире 1/part его стороны.
    Где размытие меняет яркость больше чем в lim раз, это уже не зерно, а настоящий перепад: там оставляем как было"""
    from scipy.ndimage import find_objects, gaussian_filter
    k = SIZE / 2048; s = size * TPM[0] * k; out = d.copy(); Y = np.array([.2126, .7152, .0722], np.float32)
    for i, bb in enumerate(find_objects(ix.astype(np.int32)), 1):
        if bb is None: continue
        r = ix[bb] == i; h, w = r.shape
        if h * w < 9: continue
        m = r.astype(np.float32)

        def blur(s): sg = (min(s, h / part), min(s, w / part)); q = np.maximum(gaussian_filter(m, sg, mode='constant', truncate=2.5), 1e-6)[r]; return np.stack([gaussian_filter(d[bb][..., c] * m, sg, mode='constant', truncate=2.5)[r] / q for c in range(3)], -1)
        b = blur(s)
        if lim: c = np.log(np.maximum(b @ Y, 1e-6) / np.maximum(blur(3 * k) @ Y, 1e-6)); b *= np.exp(-c * edge(c, r, lim, k))[:, None]
        out[bb][r] = b
    return out


def even(d, ix, flat, lo=.006, hi=.014):
    """карты солнца вдвое реже остальных, и на узких фасадах шумодав оставляет зерно. Лежит там только отражённый свет, он плавный: небольшие плоские острова, где соседние тексели заметно спорят, размываем, чистые не трогаем. Место, закрытое соседней деталью, в размытие не берём, иначе его темнота поползёт на видимое"""
    from scipy.ndimage import find_objects, uniform_filter
    k = SIZE / 2048; y = d @ np.array([.2126, .7152, .0722], np.float32); w = np.zeros(int(ix.max()) + 1, np.float32); part = np.zeros_like(ix)
    for i, bb in enumerate(find_objects(ix.astype(np.int32)), 1):
        if bb is None or i not in flat or not 5 <= min(bb[0].stop - bb[0].start, bb[1].stop - bb[1].start) <= 44 * k: continue
        r = ix[bb] == i; v = y[bb]; r &= v > .4 * np.percentile(v[r], 95); e = uniform_filter(r.astype(np.float32), 3, mode='constant') > .999
        if e.sum() < 30: continue
        m = np.maximum(uniform_filter(v, 3), 1e-4); w[i] = np.clip((np.median((np.abs(v - m) / m)[e]) - lo) / (hi - lo), 0, 1); part[bb][r] = i if w[i] else 0
    return d + (soft(d, part, .11, 1.6) - d) * w[part][..., None]


def refund(d, rgb, ix, mask, spp, size=.5):
    """чистка снимает яркие выбросы вместе с их светом, у скрытых лент это до половины отражённого: возвращаем разницу ровным слоем внутри острова, за два захода.
    Из прибавки и умножения берём меньшее: тёмному месту не достаётся чужой свет, яркое не пересвечивается. Маленьким островам осторожнее, там шумит и сама сырая карта.
    Возвращаем только яркость, оттенок остаётся от чистой карты: в сырой на узких торцах он случайный, и торец столешницы уходил в сиреневый"""
    i = np.where(mask, ix, 0); m = mask[..., None]; n = np.bincount(i.ravel())[i] * float(spp); w = n / (n + 2e4) * mask; was = d; Y = np.array([.2126, .7152, .0722], np.float32); r = soft(np.where(m, rgb, 0), i, size, 0, 3) @ Y
    for _ in range(2):
        a = soft(np.where(m, d, 0), i, size, 0, 3); y = np.maximum(a @ Y, 1e-6); k = ((r - y) / y * w)[..., None]; d = np.clip(d + fill((k * np.where((d @ Y < y)[..., None], d, a)).astype(np.float32), mask), .7 * was, 8 * was)
    return d


def dim(d, ix, on, big=70, k=1.22):
    """солнце на откосах окна протекает через фаску на стену яркими точками: мелкие пятна заметно ярче своей округи гасим до её уровня. on — где можно (стены и потолок, на полу такие пятна настоящие)"""
    from scipy.ndimage import median_filter, find_objects, label, distance_transform_edt, binary_dilation
    n = SIZE / 1024; w = round(15 * n) | 1; out = d.copy(); K = np.ones((3, 3))
    for i, bb in enumerate(find_objects(ix.astype(np.int32)), 1):
        if bb is None: continue
        r = ix[bb] == i
        if r.sum() < 200 * n * n or not on[bb][r].any(): continue
        y = d[bb] @ np.array([.2126, .7152, .0722], np.float32); near = distance_transform_edt(~r, return_distances=False, return_indices=True); med = median_filter(y[tuple(near)], w, mode='nearest')
        L, c = label(r & (y > k * med + 1e-3), K); small = np.bincount(L.ravel()) <= big * n * n; small[0] = False
        z = binary_dilation(small[L], K, iterations=max(1, round(n))) & r & on[bb]; out[bb] = np.where(z[..., None], d[bb] * np.minimum(1, 1.06 * med / np.maximum(y, 1e-6))[..., None], out[bb])
    return out


def wide(d, ix, size=.2, lo=.10, hi=.22):
    """стены, пол и потолок: отражённый свет там плавный, а шумодав оставляет разводы в 10–20 см, будто стена грязная. В каждой точке острова подбираем плоскость по округе радиусом size (метры) и берём её:
    края и спады света не сдвигаются. Где карта отличается от плоскости сильнее, чем на lo…hi, это настоящая тень, там остаётся как было"""
    from scipy.ndimage import find_objects, gaussian_filter, grey_opening
    t_ = TPM[0] * SIZE / 2048; fine = max(1., .035 * t_); out = d.copy(); Y = np.array([.2126, .7152, .0722], np.float32)
    for i, bb in enumerate(find_objects(ix.astype(np.int32)), 1):
        if bb is None: continue
        r = ix[bb] == i; h, w = r.shape
        if r.sum() < 60 or min(h, w) < 6: continue
        sg = (min(size * t_, h / 3), min(size * t_, w / 3)); m = r.astype(np.float32); y, x = np.indices(r.shape, np.float32); y -= h / 2; x -= w / 2

        def G(a, s=sg): return gaussian_filter(a, s, mode='constant', truncate=2.6)
        W = np.maximum(G(m), 1e-6); mx, my = G(m * x) / W, G(m * y) / W; xx, yy, xy = G(m * x * x) / W - mx * mx + .05 * sg[1] ** 2, G(m * y * y) / W - my * my + .05 * sg[0] ** 2, G(m * x * y) / W - mx * my; D = np.maximum(xx * yy - xy * xy, 1e-6); P = []
        for c_ in range(3): v = d[bb][..., c_] * m; a = G(v) / W; vx, vy = G(v * x) / W - a * mx, G(v * y) / W - a * my; P.append(a + ((vx * yy - vy * xy) * (x - mx) + (vy * xx - vx * xy) * (y - my)) / D)
        P = np.maximum(np.stack(P, -1), 0); f = np.maximum(G(m, fine), 1e-6); e = np.abs(np.log(np.maximum(G((d[bb] @ Y) * m, fine) / f, 1e-6) / np.maximum(P @ Y, 1e-6))); t = grey_opening((np.clip((e - lo) / (hi - lo), 0, 1) * r).astype(np.float32), max(3, round(.05 * t_)))
        t = np.minimum(G(t, fine) / f * 1.6, 1)[..., None]; out[bb] = np.where(r[..., None], P * (1 - t) + d[bb] * t, out[bb])
    return out


def hush(d, ix, N, steps=(1, 2, 4, 8), sl=.35, sn=24):
    """то же для мебели и ткани, где поверхность гнётся: усредняем только тексели своего острова, у которых почти та же нормаль и похожая яркость. Складки, скругления и тени остаются, разводы на ровных местах уходят.
    sl — перепад яркости (в долях), который ещё считаем шумом, sn — строгость к повороту нормали"""
    Y = np.array([.2126, .7152, .0722], np.float32); H = {0: .375, 1: .25, 2: .0625}; N = N / np.maximum(np.linalg.norm(N, axis=-1, keepdims=True), 1e-6)
    for s in sorted({max(1, round(q * SIZE / 2048)) for q in steps}, reverse=True):          # от крупного шага к мелкому: иначе остаются полоски
        y = np.log(np.maximum(d @ Y, 1e-5)); acc = d * H[0] ** 2; wt = np.full(ix.shape, H[0] ** 2, np.float32)
        for i in range(-2, 3):
            for j in range(-2, 3):
                if i == j == 0: continue
                t = (i * s, j * s); w = np.where(np.roll(ix, t, (0, 1)) == ix, H[abs(i)] * H[abs(j)], 0) * np.exp(-.5 * ((np.roll(y, t, (0, 1)) - y) / sl) ** 2) * np.maximum((np.roll(N, t, (0, 1)) * N).sum(-1), 0) ** sn; acc += np.roll(d, t, (0, 1)) * w[..., None]; wt += w
        d = (acc / wt[..., None]).astype(np.float32)
    return d


def give(d, ix):
    """спрятанные грани лежат на карте крошечными и почти чёрными, а при сглаживании их цвет попадает на край видимого соседа. Пусть повторяют его цвет"""
    from scipy.ndimage import distance_transform_edt
    low = LOW[0][ix]; r, (i, j) = distance_transform_edt((ix == 0) | low, return_indices=True); q = low & (r < 3.5 * SIZE / 2048); d[q] = d[i[q], j[q]]; return d


def grow(d, ix, cov, nor):
    """карта вдвое мельче -> полный размер: тексель собирается только из текселей своего острова. Простое растяжение подмешивает соседа, и солнце перетекает через шов"""
    n = SIZE // 2; q = [(ix * cov)[a::2, b::2] for a in (0, 1) for b in (0, 1)]; own = np.where((q[0] == q[1]) & (q[0] == q[2]) & (q[0] == q[3]), q[0], 0); own = own * burr(d, own, own > 0, nor[::2, ::2]); r, c_ = np.indices((SIZE, SIZE), np.int32); sr, sc_ = [np.where(v % 2, 1, -1) for v in (r, c_)]; a = np.zeros((SIZE, SIZE, 3), np.float32); w = np.zeros((SIZE, SIZE), np.float32)
    for i, j, k in ((0, 0, 9), (1, 0, 3), (0, 1, 3), (1, 1, 1)): y, x = np.clip(r // 2 + i * sr, 0, n - 1), np.clip(c_ // 2 + j * sc_, 0, n - 1); g = k * ((own[y, x] == ix) & (ix > 0)); a += d[y, x] * g[..., None]; w += g
    a, ok = rim(a / np.maximum(w, 1)[..., None], ix, w > 0, 6); return np.where(ok[..., None], a, d[r // 2, c_ // 2])          # узкой полоске крупный тексель целиком не достаётся: берём тот, в котором она лежит


def lip(d, ix, mask, deep=3, k=1.15):
    """крайние тексели стен, пола и потолка, куда просочился свет из-за стены: ярче места в трёх текселях от края они быть не могут"""
    from scipy.ndimage import distance_transform_edt, find_objects
    n = max(1.5, deep * SIZE / 2048); out = d.copy()
    for i, bb in enumerate(find_objects(ix.astype(np.int32)), 1):
        if bb is None: continue
        r = np.pad((ix[bb] == i) & mask[bb], 1); core = distance_transform_edt(r) > n + .5
        if core.sum() < 20: continue
        y = np.pad(d[bb] @ np.array([.2126, .7152, .0722], np.float32), 1); near = distance_transform_edt(~core, return_distances=False, return_indices=True); f = np.where(r & ~core, np.minimum(1, (k * y[tuple(near)] + 1e-4) / np.maximum(y, 1e-6)), 1)
        out[bb] *= f[1:-1, 1:-1, None]
    return out


def means(g, d, mask):
    """средняя освещённость комнат: от неё зависит экспозиция"""
    k = SIZE / 2048; st = {}
    for room, kind, x, y, w, h in RECT['S']:
        y0, y1, x0, x1 = SIZE - int((y + h) * k), SIZE - int(y * k), int(x * k), int((x + w) * k); q = mask[y0:y1, x0:x1]; v = np.minimum(d[y0:y1, x0:x1][q], 12); u = st.setdefault(room, [0, 0, 0, 0]); st[room] = [u[i] + float(v[:, i].sum()) for i in range(3)] + [u[3] + int(q.sum())]
    json.dump({r: [round(u[i] / u[3], 5) for i in range(3)] for r, u in st.items()}, open(f'{OUT}/stats.{g}.json', 'w'))


def patch(A, g, d, mask):
    """новые тексели и поле вокруг них ложатся в готовую карту, чужие острова не задеты"""
    from scipy.ndimage import binary_dilation
    old = np.load(f'{OUT}/{A}.{g}.npy').astype(np.float32); assert old.shape == d.shape, f'карта {A}.{g} размером {old.shape[0]}, а печём {SIZE}'
    f = np.load(f'{OUT}/{A}.mask.npy'); n = f.shape[0]
    for x, y, w, h in MINE[A]: f[n - (y + h) * n // 2048:n - y * n // 2048, x * n // 2048:(x + w) * n // 2048] = False          # старая развёртка этих предметов больше не действует
    full = f if f.shape == mask.shape else np.asarray(Image.fromarray(f).resize((SIZE, SIZE), Image.NEAREST)); put = binary_dilation(mask, iterations=max(2, round(4 * SIZE / 2048))) & ~(full & ~binary_dilation(mask, iterations=1)); old[put] = d[put]; np.save(f'{OUT}/{A}.{g}.npy', old.astype(np.float16)); full = full | mask
    if n == SIZE: np.save(f'{OUT}/{A}.mask.npy', full)
    if A == 'S': means(g, old, full)
    return int(put.sum())


for A in atl:
    if A not in JO: continue
    TPM[0] = DEN.get(A, 105); pick(A)
    for ob in JO[A].values(): ob.data.uv_layers.active = ob.data.uv_layers['LM']
    im = img = bpy.data.images.new('bake' + A, SIZE, SIZE, alpha=True, float_buffer=True, is_data=True)
    for mt in {s.material for ob in JO[A].values() for s in ob.material_slots}:
        nt = mt.node_tree; n = nt.nodes.get('BAKE') or nt.nodes.new('ShaderNodeTexImage'); n.name = 'BAKE'; n.image = im; nt.nodes.active = n
        for q in nt.nodes: q.select = q == n
    ao = occl(); ix, *aux, cov = guides(A, ao); hid = shut(ix * cov, ao, A == 'S'); nk = nooks(ix, ao) if not DIRECT else ix
    if os.environ.get('PASS') == 'nooks': np.save(f'{OUT}/{A}.nooks.npy', nk); print('NOOKS', A, flush=True); continue
    if os.environ.get('PASS') == 'mend':                       # готовые карты: края и закрытые места заново, без запекания
        for g in groups:
            d = np.load(f'{OUT}/{A}.{g}.npy').astype(np.float32); d = grow(d, ix, cov, aux[1]) if d.shape[0] * 2 == SIZE else d; assert d.shape[0] == SIZE; mask = cov & ~hid; d = (wide(d, nk) if A == 'S' else hush(d, ix, aux[1])) if (g == 'sky' or g.startswith('sun')) and os.environ.get('SMOOTH') else wide(wide(d, nk, .3, .25, .5), nk, .55, .16, .4) if A == 'S' and g in ('led', 'decor') and os.environ.get('SMOOTH') else d; good = burr(d, ix, mask, aux[1], 6 if g in ('led', 'decor') else 3); print('  ', A, g, 'выстрелов на краях', int((mask & ~good).sum()), flush=True); d = rim(d, ix, good)[0]; d = give(fill(*rim(sew(d, ix, mask), ix, mask, 4)), ix); np.save(f'{OUT}/{A}.{g}.npy', d.astype(np.float16)); np.save(f'{OUT}/{A}.mask.npy', mask); means(g, d, mask) if A == 'S' else None
        print('MEND', A, SIZE, f'закрытых {hid.mean():.1%}, спрятанных граней {int(LOW[0].sum())}', flush=True); continue
    for g in groups:
        t = time.time(); hour = float(g.split('-')[1]) if g.startswith('sun') else 13; setup(('sun',) if g.startswith('sun') else (g,), hour, 1); spots = sunspots.place() if g.startswith('sun') else 0
        c.samples = spp; c.sample_clamp_indirect = 0 if spots else CLAMP; b = sc.render.bake; b.margin = 0; b.use_clear = True; b.use_selected_to_active = False
        im.generated_color = (0, 0, 0, 0)

        def shoot(passes):
            c.max_bounces = 10 if 'INDIRECT' in passes else 0                                                                    # прямому свету отскоки не нужны, без них быстрее
            for n, z in enumerate(JO[A] if g == 'sky' else [None]):                                                             # небо печём по группам комнат, каждую со своими окнами
                for i, o in enumerate(PORT): o.hide_render = g != 'sky' or i not in z
                pick(A, z); bpy.ops.object.bake(type='DIFFUSE', pass_filter=passes, margin=0, use_clear=not n, uv_layer='LM')
            pick(A); a, m = read(); return a, m & ~hid
        rgb, mask = shoot({'DIRECT'} if DIRECT else {'DIRECT', 'INDIRECT'}); first = shoot({'DIRECT'})[0] if g in LAMPS and not DIRECT else None; sunspots.clear(); t1 = time.time() - t
        if raw: np.save(f'{OUT}/raw_{A}.{g}.npy', rgb)

        def clean(rgb):                            # перед шумодавом все острова приводим к одной яркости, иначе он подмешивает в тёмный свет яркого соседа по карте
            k = level(rgb, ix, mask)[ix][..., None]; q = calm(fill(*rim(rgb / k, ix, mask))); return np.maximum(dn(q, *aux) if A == 'F' else dn(q), 0) * k
        d = clean(rgb)
        part = nk
        if first is not None: first = clean(first); part = sides(nk, first, d) if A == 'F' else nk; d = first + np.maximum(soft(d - first, part), 0)      # прямой свет чёткий, отражённый плавный
        if not spots: d = refund(d, rgb, part, mask, spp)
        if spots and A == 'S': d = dim(d, ix, aux[1][..., 2] < .5)
        if spots and A == 'F': d = even(d, ix, FLAT[0])
        if spots or g == 'sky': d = wide(d, nk) if A == 'S' else hush(d, ix, aux[1])
        elif A == 'S' and g in ('led', 'decor'): d = wide(wide(d, nk, .3, .25, .5), nk, .55, .16, .4)          # от лент до середины потолка доходит только отражённый свет, и пятна шума в нём крупнее
        if A == 'S' and g not in ('led', 'decor'): d = lip(d, ix, mask)
        d = rim(d, ix, burr(d, ix, mask, aux[1], 6 if g in ('led', 'decor') else 3))[0]; d = give(fill(thin(sew(tint(d, ix), ix, mask), ix, flat=FLAT[0]), rim(d, ix, mask)[1]), ix)
        if ONLY or ROOM: print('PATCH', A, g, f'{t1:.0f} с, текселей', patch(A, g, d, mask), f'среднее {d[mask].mean():.4f}', flush=True); continue
        np.save(f'{OUT}/{A}.{g}.npy', d.astype(np.float16)); np.save(f'{OUT}/{A}.mask.npy', mask)
        if A == 'S': means(g, d, mask)
        print('BAKE', A, g, f'{t1:.0f} с,' + (f' площадок {spots},' if spots else ''), f' покрытие {mask.mean():.0%}, среднее {rgb[mask].mean():.4f}, p99.9 {np.percentile(rgb[mask], 99.9):.2f}', flush=True)
