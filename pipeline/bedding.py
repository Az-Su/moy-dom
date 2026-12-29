"""Постель симуляцией ткани: подушки, одеяла и плед падают на матрас по очереди.
    python pipeline/bedding.py ID_КРОВАТИ [--quick]      →  build/bedding.ID.npz
Рецепт — поле "bedding" у кровати в data/apartment.json: items по порядку падения, размеры в миллиметрах.
  pillows  at: [[x, y, наклон, ширина, высота, толщина, поворот, выше], …] — падают и ложатся сами
  lean     те же поля: подушка надувается без веса, встаёт под своим наклоном и едет к изголовью, пока не упрётся в то, что уже лежит; y — с какого места едет
  quilt    y: [от, до], w — ширина, t — толщина, rot, x — двуслойное одеяло
  cloth    то же, один слой: плед
shrink — на сколько ткани больше, чем места: чем больше, тем больше складок; corner — насколько стянуты углы одеяла
Система координат: x поперёк кровати, y от изголовья к ногам, z=0 на верху каркаса."""
import bpy, bmesh, math, json, os, sys, time, random
import numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); m = .001; sys.path.insert(0, ROOT + '/pipeline')
from kit import recipe
BID = [a for a in sys.argv[1:] if not a.startswith('-')][0]; quick = '--quick' in sys.argv; STOP = os.environ.get('STOP')      # STOP=имя: дальше этой вещи не считать, для подбора
BED = next(o for o in json.load(open(ROOT + '/data/apartment.json'))['objects'] if o['id'] == BID); REC = BED['bedding']
W, Y0, Y1, TOP = [v * m for v in BED['mattress']]; FW, F0, F1, Z0, Z1, FR = [v * m for v in BED['body']]; L, MH = Y1 - Y0, TOP - Z1
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.frame_start = 1; sc.frame_end = 200; sc.render.fps = 24
OUT, NAMES = {}, []


def obj(name, V, F, UV=None):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in V], [], [list(f) for f in F]); me.update(); o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    if UV is not None:
        u = me.uv_layers.new(name='UVMap'); idx = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', idx); q = np.asarray(UV, np.float32)[idx].copy()
        for p in me.polygons:                      # нижний слой сдвинут на 3 м: у шва сдвигаем и общие с верхом вершины
            a, b = p.loop_start, p.loop_start + p.loop_total
            if q[a:b, 0].max() > 1.5: q[a:b, 0][q[a:b, 0] < 1.5] += 3
        u.data.foreach_set('uv', q.ravel())
    return o


def collider(o, thick=.004, fr=14):
    c = o.modifiers.new('col', 'COLLISION'); o.collision.thickness_outer = thick; o.collision.thickness_inner = .02; o.collision.cloth_friction = fr; o.collision.damping = .6
    return o


def rbox(x0, y0, z0, x1, y1, z1, r, seg, sub):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts: v.co = Vector((x1 if v.co.x > 0 else x0, y1 if v.co.y > 0 else y0, z1 if v.co.z > 0 else z0))
    if sub: bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if e.calc_length() > .5], cuts=sub, use_grid_fill=True)
    bm.normal_update(); bmesh.ops.bevel(bm, geom=[e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0].normal.angle(e.link_faces[1].normal) > 1], offset=r, segments=seg, profile=.5, affect='EDGES'); bm.normal_update(); return bm


def solid(name, *a):
    bm = rbox(*a); me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o


def closed(w, h, t, step, M, corner=0.):
    """двухслойная заготовка: верх и низ со сшитым краем; corner — насколько углы стянуты внутрь, иначе у стёганого одеяла они торчат крылом"""
    nx, ny = round(w / step), round(h / step); V, UV, F = [], [], []; top, bot = {}, {}
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = (i / nx - .5) * w, (j / ny - .5) * h; p, q = abs(x / w * 2), abs(y / h * 2); g = .5 * (p * q) ** 6; x, y = x - math.copysign(g * min(corner, .1 * w), x), y - math.copysign(g * min(corner, .1 * h), y); edge = i in (0, nx) or j in (0, ny); d = min(1, min(i, nx - i, j, ny - j) * step / .06); zz = 0 if edge else t / 2 * d ** .5
            top[i, j] = len(V); V.append(M @ Vector((x, y, zz))); UV.append((x, y))
            if edge: bot[i, j] = top[i, j]
            else: bot[i, j] = len(V); V.append(M @ Vector((x, y, -zz))); UV.append((x + 3, y))
    for j in range(ny):
        for i in range(nx):
            F.append((top[i, j], top[i + 1, j], top[i + 1, j + 1], top[i, j + 1])); F.append((bot[i, j + 1], bot[i + 1, j + 1], bot[i + 1, j], bot[i, j]))
    return V, F, UV


def simulate(o, frames, mass=.3, tension=15, bend=.5, pressure=None, vol=None, shrink=0, selfd=.006, q=6, damp=5, selfc=True, air=1.):
    c = o.modifiers.new('cloth', 'CLOTH'); s = c.settings; s.quality = q; s.mass = mass; s.tension_stiffness = tension; s.compression_stiffness = tension; s.shear_stiffness = 5; s.bending_stiffness = bend; s.tension_damping = damp; s.compression_damping = damp; s.shear_damping = damp; s.bending_damping = .5; s.air_damping = air; s.shrink_min = shrink
    if pressure is not None:
        s.use_pressure = True; s.uniform_pressure_force = pressure
        if vol: s.use_pressure_volume = True; s.target_volume = vol; s.pressure_factor = 1
    k = c.collision_settings; k.use_collision = True; k.distance_min = .006; k.collision_quality = 3; k.use_self_collision = selfc; k.self_distance_min = selfd; k.self_friction = 5
    c.point_cache.frame_start = 1; c.point_cache.frame_end = frames; t = time.time()
    for f in range(1, frames + 1): sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); o.modifiers.clear(); o.data = me; sc.frame_set(1)
    P = np.array([v.co for v in me.vertices]); print('SIM', o.name, len(P), f'{time.time() - t:.0f} с', P.min(0).round(2), P.max(0).round(2), flush=True)
    return o


def take(name, title, mat, obs, tris, sub=0, thick=0, smooth=0):
    V, F, U = [], [], []; tot = 0
    for o in obs: o.data.calc_loop_triangles(); tot += len(o.data.loop_triangles) * (4 ** sub)
    for o in obs:
        if smooth: d = o.modifiers.new('s', 'SMOOTH'); d.iterations = smooth; d.factor = .5
        if sub: d = o.modifiers.new('ss', 'SUBSURF'); d.levels = sub; d.render_levels = sub
        if thick: d = o.modifiers.new('so', 'SOLIDIFY'); d.thickness = thick; d.offset = 1
        k = 2 if thick else 1
        if tot * k > tris: d = o.modifiers.new('d', 'DECIMATE'); d.ratio = tris / tot / k
        bpy.context.view_layer.update(); me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); me.calc_loop_triangles(); uv = me.uv_layers['UVMap'].data; idx = {}      # развёртка по вершинам: шов у краёв расклеиваем
        for t in me.loop_triangles:
            f = []
            for li, vi in zip(t.loops, t.vertices):
                q = (vi, round(uv[li].uv[0], 4), round(uv[li].uv[1], 4))
                if q not in idx: idx[q] = len(V); V.append(me.vertices[vi].co[:]); U.append(uv[li].uv[:])
                f.append(idx[q])
            F.append(f)
        for d in list(o.modifiers):
            if d.type != 'COLLISION': o.modifiers.remove(d)
    NAMES.append(name); OUT.update({name + '_v': np.array(V, np.float32), name + '_f': np.array(F, np.int32), name + '_uv': np.array(U, np.float32), name + '_mat': np.array(mat), name + '_title': np.array(title), name + '_hem': np.array(bool(thick))}); print('TAKE', name, len(F), flush=True)


def tree(o): return BVHTree.FromPolygons([v.co[:] for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons])


def deep(T, p):
    """насколько точка утонула в замкнутом теле, 0 — снаружи"""
    d = Vector((.0137, .0071, 1)).normalized(); q, c = Vector(p), 0
    while c < 40:
        h = T.ray_cast(q, d)
        if h[0] is None: break
        c += 1; q = h[0] + d * 1e-5
    return T.find_nearest(Vector(p))[3] if c % 2 else 0.


def nestle(o, others, soft=.040, step=.012):
    """подушка едет к изголовью, пока не вдавится в соседей на soft, потом обе стороны расходятся по линии касания"""
    if not others: return
    B = [(q, tree(q)) for q in others]; s = 0

    def press(s):
        P = [v.co + Vector((0, -s, 0)) for v in o.data.vertices]; T = BVHTree.FromPolygons([p[:] for p in P], [p.vertices[:] for p in o.data.polygons])
        return max(deep(b, p) for _, b in B for p in P[::3]), max(deep(T, v.co) for q, _ in B for v in list(q.data.vertices)[::3])
    while s < .9 and max(press(s)) < soft: s += step
    o.data.transform(Matrix.Translation((0, -s, 0))); o.data.update()
    for part in (o, *others):                      # своя половина вмятины у каждой; изголовье твёрдое и стоит на месте
        if part.name.startswith('head'): continue
        for q in ((o,) if part is not o else others):
            T = tree(q); k = 1. if q.name.startswith('head') or part is o else .5
            for v in part.data.vertices:
                if deep(T, v.co) > 0: c, n, *_ = T.find_nearest(v.co); v.co += (c + n * .0015 - v.co) * k
        part.data.update()
    print('NESTLE', o.name, f'сдвиг {s * 1000:.0f} мм', flush=True)


# ------------------------------------------------------------------ кровать: на что всё падает
mat = solid('mattress', -W / 2, 0, -.02, W / 2, L, MH, .042, 4, 22); me = mat.data; uv = me.uv_layers.new(name='UVMap')
for p in me.polygons:
    k = max(range(3), key=lambda i: abs(p.normal[i])); a, b = [i for i in range(3) if i != k]
    for li in p.loop_indices: c = me.vertices[me.loops[li].vertex_index].co; uv.data[li].uv = (c[a], c[b])
collider(mat); collider(solid('frame', -FW / 2, F0 - Y0, Z0 - Z1, FW / 2, F1 - Y0, 0, .028, 3, 10)); hy = max(h['y'][1] for h in BED['heads']) * m - Y0; hw = max(h['w'] for h in BED['heads']) * m / 2; ht = max(h['z'][1] for h in BED['heads']) * m - Z1
head = collider(solid('head', -hw, hy - .12, Z0 - Z1, hw, hy + .004, ht, .02, 2, 10)); laid = [head]; fl = obj('floor', [(-3, -1, -Z1 + .012), (3, -1, -Z1 + .012), (3, 4, -Z1 + .012), (-3, 4, -Z1 + .012)], [(0, 1, 2, 3)]); collider(fl)
LATER = []                                                     # подушки сминаются и после того, как легли, поэтому забираем их в конце

for n, it in enumerate(REC['items']):
    nm, ti, mt = it['name'], it['title'], it['mat']; kd = it['kind']; tr = it.get('tris', 8000)
    if kd == 'pillows':
        done = []
        for i, (x, y, lean, w, h, t, rz, *up) in enumerate(it['at']):
            x, y, w, h, t = [v * m for v in (x, y, w, h, t)]; a = math.radians(lean); M = Matrix.Translation((x, y, MH + .02 + (up[0] * m if up else 0) + h / 2 * math.sin(a))) @ Matrix.Rotation(math.radians(rz), 4, 'Z') @ Matrix.Rotation(math.radians(180 - lean), 4, 'X') @ Matrix.Rotation(math.pi, 4, 'Z')
            V, F, UV = closed(w, h, t * .75, .024, M); o = obj(f'{nm}{i}', V, F, UV); simulate(o, 26 if quick else 38, mass=.045, tension=9, bend=.08, pressure=2.2, vol=w * h * t * it.get('fill', .62), shrink=-.03, selfc=False); collider(o, .003); done.append(o); laid.append(o)
        LATER.append((nm, ti, mt, done, tr)); continue
    if kd == 'lean':
        done = []
        for i, (x, y, lean, w, h, t, rz, *up) in enumerate(it['at']):
            x, y, w, h, t = [v * m for v in (x, y, w, h, t)]; a = math.radians(lean); V, F, UV = closed(w, h, t * .8, .022, Matrix.Translation((0, 0, 4))); R = random.Random(n * 7 + i); off = Vector((R.random() * 40, R.random() * 40, 0)); V = [Vector(v) + Vector((0, 0, .010 * noise.noise(Vector((v[0] * 9, v[1] * 9, 0)) + off))) for v in V]
            o = obj(f'{nm}{i}', V, F, UV); sc.use_gravity = False; simulate(o, 18 if quick else 30, mass=.05, tension=9, bend=.06, pressure=2.0, vol=w * h * t * it.get('fill', .60), shrink=-.045, selfc=False); sc.use_gravity = True
            M = Matrix.Translation((x, y, MH + (up[0] * m if up else 0) - .012)) @ Matrix.Rotation(math.radians(rz), 4, 'Z') @ Matrix.Rotation(math.radians(180 - lean), 4, 'X') @ Matrix.Rotation(math.pi, 4, 'Y') @ Matrix.Translation((0, h / 2, -4)); o.data.transform(M); o.data.update(); nestle(o, laid); collider(o, .003); done.append(o); laid.append(o)
        LATER.append((nm, ti, mt, done, tr))
        if STOP == nm: break
        continue
    a, b = [v * m for v in it['y']]; w, h = it['w'] * m, b - a; t = it.get('t', 50) * m; R = random.Random(it.get('seed', n + 4)); off = Vector((R.random() * 50, R.random() * 50, 0)); rise = it.get('rise', .05 + .05 * n)
    M = Matrix.Translation((it.get('x', 0) * m, (a + b) / 2, MH + rise + t / 2)) @ Matrix.Rotation(math.radians(it.get('rot', 0)), 4, 'Z'); wv = it.get('wave', 35) * m
    if kd == 'quilt':
        V, F, UV = closed(w, h, t, .042 if quick else it.get('step', .026), M, it.get('corner', 160) * m); V = [Vector(v) + Vector((0, 0, noise.noise(Vector((v[0] * 3, v[1] * 3, 1)) + off) * wv)) for v in V]
        o = obj(nm, V, F, UV); simulate(o, 34 if quick else it.get('frames', 60), mass=.05 if quick else .021, tension=9, bend=it.get('bend', .22), pressure=it.get('press', .9), vol=w * h * t * it.get('fill', 1), shrink=-it.get('shrink', .045), selfd=.008, q=6); take(nm, ti, mt, [o], tr, smooth=1); collider(o, .004)
    else:
        st = .036 if quick else it.get('step', .022); nx, ny = round(w / st), round(h / st); V, UV, F = [], [], []
        for j in range(ny + 1):
            for i in range(nx + 1): x, y = (i / nx - .5) * w, (j / ny - .5) * h; V.append(M @ Vector((x, y, .6 * wv * noise.noise(Vector((x * 4, y * 4, 9)) + off) + it.get('pleat', 0) * m * math.sin(y / h * 2 * math.pi * it.get('pleats', 3))))); UV.append((x, y))
        for j in range(ny):
            for i in range(nx): q = j * (nx + 1) + i; F.append((q, q + 1, q + nx + 2, q + nx + 1))
        o = obj(nm, V, F, UV); simulate(o, 30 if quick else it.get('frames', 56), mass=.4, tension=12, bend=it.get('bend', .8), shrink=-.05, selfd=.006); take(nm, ti, mt, [o], tr, thick=it.get('thick', 7) * m); collider(o, .006)
for a in LATER: take(*a, smooth=1)
take('mattress', 'Матрас', REC.get('sheet', 'fabric.duvet'), [mat], 2400)
np.savez_compressed(f'{ROOT}/build/bedding.{BID}{".проба" if STOP else ""}.npz', names=np.array(NAMES), recipe=np.array(recipe(BED)), **OUT); print('BEDDING OK', BID)
