"""Глухая чёрная оболочка вокруг квартиры на время расчёта света: крыша, подстилка под полом, наружные стены с дырами под окна и рукава в толще стен.
Стены и потолки в сцене — плоскости без тыла. Без оболочки небо сверху и снаружи попадает в пустоты между ними и светит на всё, что хоть немного заходит за плоскость: розетки, кольца спотов, край ковра.
В файл сцены и на страницу оболочка не попадает."""
import bpy, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def seal(sc, D=None):
    if 'seal' in bpy.data.objects: return bpy.data.objects['seal']
    D = D or json.load(open(ROOT + '/data/apartment.json')); m = .001; P = [(x * m, y * m) for x, y in D['shell']]; e = .002; zb = -.03
    zt = max([n['z'] for n in D.get('niches', [])] + [D['project']['ceiling'] + 15]) * m + .02; V, F = [], []

    def quad(*p): i = len(V); V.extend(p); F.append(tuple(range(i, i + len(p))))
    quad(*[(x, y, zt) for x, y in P]); quad(*[(x, y, zb) for x, y in P])
    for (x0, y0), (x1, y1) in zip(P, P[1:] + P[:1]):
        k = 0 if abs(x1 - x0) > abs(y1 - y0) else 1; at = (y0, x0)[k]; a, b = sorted(((x0, x1), (y0, y1))[k]); H = []; pt = lambda u, z, w=None: (u, at if w is None else w, z) if k == 0 else (at if w is None else w, u, z)
        for o in D['openings']:
            r = [v * m for v in o['rect']]; lo, hi = (r[0], r[2]) if k == 0 else (r[1], r[3]); near, far = (r[1], r[3]) if k == 0 else (r[0], r[2])
            if o['kind'] == 'window' and min(abs(near - at), abs(far - at)) < 1e-4 and lo >= a - 1e-6 and hi <= b + 1e-6: H.append((lo - e, hi + e, o['z'][0] * m - e, o['z'][1] * m + e, far if abs(near - at) < 1e-4 else near))
        u = a
        for lo, hi, z0, z1, inn in sorted(H):
            quad(pt(u, zb), pt(lo, zb), pt(lo, zt), pt(u, zt)); quad(pt(lo, zb), pt(hi, zb), pt(hi, z0), pt(lo, z0)); quad(pt(lo, z1), pt(hi, z1), pt(hi, zt), pt(lo, zt)); u = hi
            c = [(lo, z0), (hi, z0), (hi, z1), (lo, z1)]          # рукав: от наружной плоскости до внутренней
            for (p, q), (s, t) in zip(c, c[1:] + c[:1]): quad(pt(p, q), pt(s, t), pt(s, t, inn), pt(p, q, inn))
        quad(pt(u, zb), pt(b, zb), pt(b, zt), pt(u, zt))
    me = bpy.data.meshes.new('seal'); me.from_pydata(V, [], F); me.update(); ob = bpy.data.objects.new('seal', me); ob['kind'] = 'seal'; ob['room'] = ''; ob['oid'] = 'seal'
    mt = bpy.data.materials.new('seal'); mt.use_nodes = True; p = mt.node_tree.nodes['Principled BSDF']; p.inputs['Base Color'].default_value = (0, 0, 0, 1); p.inputs['Roughness'].default_value = 1; p.inputs['Specular IOR Level'].default_value = 0; me.materials.append(mt); sc.collection.objects.link(ob); return ob


if __name__ == '__main__':                          # проверка: лучи из пустот и из-за потолка наружу не выходят, а через окна выходят
    import sys, random, math
    bpy.ops.wm.open_mainfile(filepath=sys.argv[1] if len(sys.argv) > 1 else ROOT + '/build/scene.blend'); sc = bpy.context.scene; ob = seal(sc)
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    B = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get()); R = random.Random(1); D = json.load(open(ROOT + '/data/apartment.json')); out = n = 0; W = [[v * .001 for v in o['rect'] + o['z']] for o in D['openings'] if o['kind'] == 'window']; bad = 0
    from shapely.geometry import Polygon, Point
    S = Polygon([(x * .001, y * .001) for x, y in D['shell']])
    while n < 40000:
        p = Vector((R.uniform(-8.98, 5.66), R.uniform(-.27, 10.68), R.uniform(-.02, 3.06)))
        if not S.buffer(-.01).contains(Point(p.x, p.y)): continue
        n += 1; a = R.uniform(0, 6.2832); z = R.uniform(-1, 1); d = Vector((math.cos(a) * (1 - z * z) ** .5, math.sin(a) * (1 - z * z) ** .5, z))
        if B.ray_cast(p, d)[0] is None:
            out += 1; ok = False
            for x0, y0, x1, y1, z0, z1 in W:          # вышел ли луч через проём
                q = Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]).buffer(.004); t = [((x0, x1)[i] - p.x) / d.x for i in (0, 1) if abs(d.x) > 1e-9] + [((y0, y1)[i] - p.y) / d.y for i in (0, 1) if abs(d.y) > 1e-9]
                if any(u > 0 and q.contains(Point(p.x + d.x * u, p.y + d.y * u)) and z0 - .004 < p.z + d.z * u < z1 + .004 for u in t): ok = True
            bad += not ok
    print(f'лучей {n}, вышло через окна {out - bad}, мимо окон {bad}, граней {len(ob.data.polygons)}')
