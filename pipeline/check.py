"""Ищет грани, которые жилец видит с изнанки: свет для них печётся с другой стороны, и в модели они чёрные.
    python pipeline/check.py [сцена.blend]
Лучи летят во все стороны из случайных точек каждой комнаты. Стекло, шторы и листья двусторонние, их не считаем. Лампы считаем: вывернутый плафон светится насквозь."""
import sys, os, random, json, collections
import bpy
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); D = json.load(open(ROOT + '/data/apartment.json')); random.seed(5)
bpy.ops.wm.open_mainfile(filepath=sys.argv[1] if len(sys.argv) > 1 else ROOT + '/build/scene.blend'); sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get(); TWO = ('glass', 'curtain', 'plant'); BOTH = {k for k, r in json.load(open(ROOT + '/data/materials.json')).items() if r.get('two') or r.get('sheer') or r.get('alpha') or r.get('glass')}


def shot(c):
    d = Vector([random.gauss(0, 1) for _ in range(3)]).normalized(); ok, at, _, i, o, _ = sc.ray_cast(dg, c, d)
    if not ok or any(t in o.name for t in TWO): return None
    p = o.data.polygons[i]
    if o.material_slots and o.material_slots[p.material_index].material.name in BOTH: return None
    return o, p, at, d.dot(o.matrix_world.to_3x3() @ p.normal) > 0


def free(c): q = [s[3] for s in (shot(c) for _ in range(250)) if s]; return len(q) > 50 and sum(q) / len(q) < .08      # точка внутри шкафа или стены видит одни изнанки


def inside(P, x, y):
    c = False
    for (a, b), (u, w) in zip(P, P[-1:] + P[:-1]):
        if (b > y) != (w > y) and x < (u - a) * (y - b) / (w - b) + a: c = not c
    return c


pts = []
for r in D['rooms']:                                # поровну на комнату: ракурсы дизайнера стоят за стенами и видят не всё
    P = r.get('poly') or [[r['rect'][0], r['rect'][1]], [r['rect'][2], r['rect'][1]], [r['rect'][2], r['rect'][3]], [r['rect'][0], r['rect'][3]]]; X, Y = [p[0] for p in P], [p[1] for p in P]; k = 0
    for _ in range(900):
        x, y = random.uniform(min(X), max(X)), random.uniform(min(Y), max(Y)); c = Vector((x / 1000, y / 1000, random.uniform(.15, 2.75)))
        if inside(P, x, y) and free(c): pts.append(c); k += 1
        if k == 30: break
N, bad, seen, where = 0, collections.Counter(), collections.Counter(), {}                  # считаем по граням: у шкафа из ста граней одна пропавшая в общей доле не видна
for c in pts:
    for _ in range(6000):
        s = shot(c)
        if not s: continue
        o, p, at, back = s; k = (o.name, o.material_slots[p.material_index].material.name if o.material_slots else '—', p.index); N += 1; seen[k] += 1
        if back: bad[k] += 1; where.setdefault(k, [round(x, 2) for x in at] + [round(x, 2) for x in c])
rows = collections.defaultdict(list)
for k, n in bad.items():
    if n / seen[k] > .3: rows[k[:2]].append((n, k))
print(f'точек {len(pts)}, лучей {N}')
for k, L in sorted(rows.items(), key=lambda r: -sum(n for n, _ in r[1])):
    n = sum(n for n, _ in L)
    if n > 2: w = where[max(L)[1]]; print(f'  {k[0]} ({k[1]}): изнанка видна {n} раз на {len(L)} гранях, например точка {w[:3]} из {w[3:]}')
if not rows: print('  вывернутых граней не видно')
