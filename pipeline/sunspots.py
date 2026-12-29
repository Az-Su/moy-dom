"""Солнечные пятна как источники света.
Солнце ложится в комнату маленьким ярким пятном. Случайные отражённые лучи находят его редко, поэтому карты света шумят, и сэмплами это не лечится.
Здесь лучи идут от солнца через окна, и там, куда луч попал, встаёт площадка в несколько сантиметров: она отдаёт ровно столько света, сколько отразила бы сама поверхность. Дальше Cycles целится прямо в неё."""
import bpy, json, math, os, random
import numpy as np
from mathutils import Vector
from kit import TEX, lin

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_avg = {}


def albedo(key, r):
    """средний линейный цвет материала и доля непрозрачного (для листьев)"""
    if key in _avg: return _avg[key]
    c, a = np.ones(3), 1.
    if r.get('tex'):
        from PIL import Image
        im = np.asarray(Image.open(f"{TEX}/{r['tex']}.color.png").convert('RGBA').resize((64, 64), Image.BOX)).astype(np.float32) / 255; q = im[..., :3]; q = np.where(q <= .04045, q / 12.92, ((q + .055) / 1.055) ** 2.4); w = im[..., 3:] + 1e-6; c = (q * w).sum((0, 1)) / w.sum((0, 1)); a = float(im[..., 3].mean()) if r.get('alpha') else 1.
        f = r.get('flat') or 0; c = c * (1 - f) + f
    if r.get('color'): c = c * np.array(lin(r['color'])[:3]) * r.get('gain', 1)
    c = c * (1 - r.get('metal', 0)) * .96 + .04; _avg[key] = (c, a); return c, a


def first_hit(L):
    """лампа светит, пока луч не отразился от матовой поверхности: дальше за солнце отвечают площадки, а в зеркалах и стекле пятна остаются"""
    L.use_nodes = True; nt = L.node_tree; em = next(n for n in nt.nodes if n.type == 'EMISSION'); lp = nt.nodes.new('ShaderNodeLightPath'); m = nt.nodes.new('ShaderNodeMath'); m.operation = 'LESS_THAN'; m.inputs[1].default_value = .5
    nt.links.new(lp.outputs['Diffuse Depth'], m.inputs[0]); nt.links.new(m.outputs[0], em.inputs['Strength'])


def place(step=.075, keep=False):
    """расставляет площадки и гасит лампу солнца (keep: оставляет её для прямого света); возвращает число площадок"""
    sc = bpy.context.scene; reg = json.load(open(ROOT + '/build/scene.json'))['materials']; sun = bpy.data.objects['sun']; rnd = random.Random(7)
    for o in sc.objects:
        if o.type == 'MESH': o.hide_viewport = o.hide_render
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); d = (sun.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized(); E = sun.data.energy * np.array(sun.data.color[:]); sun.hide_render = not keep
    if keep: first_hit(sun.data)
    a = d.orthogonal().normalized(); b = d.cross(a); D = json.load(open(ROOT + '/data/apartment.json')); lights = []; col = bpy.data.collections.new('SPOTS'); sc.collection.children.link(col)
    R = [[min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)] for q in (r.get('poly') or [r['rect'][:2], r['rect'][2:]] for r in D['rooms'])] + [q['rect'] for q in D['openings']]

    def put(q, n, rad):            # rad — отражённый поток с квадратного метра поперёк луча; фасад снаружи не нужен
        if any(x0 - 15 <= q.x * 1000 <= x1 + 15 and y0 - 15 <= q.y * 1000 <= y1 + 15 for x0, y0, x1, y1 in R): lights.append((q + n * .004, n, rad * step * step))
    for w in [q for q in D['openings'] if q['kind'] == 'window']:
        x0, y0, x1, y1 = [v / 1000 for v in w['rect']]; ns = x1 - x0 > y1 - y0; ex, ey = (.2, 0) if ns else (0, .2); r = next(r for r in D['rooms'] if r['id'] == w['room'])['poly']; cx, cy = [sum(p[i] for p in r) / len(r) / 1000 for i in (0, 1)]; out = Vector((0, math.copysign(1, (y0 + y1) / 2 - cy), 0)) if ns else Vector((math.copysign(1, (x0 + x1) / 2 - cx), 0, 0))
        if d.dot(out) < .02: continue                              # солнце с другой стороны дома
        P = [Vector((x, y, z)) for x in (x0 - ex, x1 + ex) for y in (y0 - ey, y1 + ey) for z in (w['z'][0] / 1000 - .2, w['z'][1] / 1000 + .2)]; u = [p.dot(a) for p in P]; v = [p.dot(b) for p in P]; mid = sum((p.dot(d) for p in P)) / len(P)
        for i in range(int((max(u) - min(u)) / step) + 1):
            for j in range(int((max(v) - min(v)) / step) + 1):
                p = a * (min(u) + (i + rnd.random()) * step) + b * (min(v) + (j + rnd.random()) * step) + d * (mid + 6); T = np.ones(3)
                for _ in range(24):
                    ok, q, n, idx, ob, _m = sc.ray_cast(dg, p, -d)
                    if not ok or T.max() < .01 or ob.name == 'seal': break
                    key = ob.material_slots[ob.data.polygons[idx].material_index].material.name; r = reg.get(key, {}); p = q - d * .0004; c = abs(n.dot(d)); n = n if n.dot(d) > 0 else -n
                    if r.get('glass'):
                        s = 1.45; g = math.sqrt(max(s * s - 1 + c * c, 0)); F = .5 * ((g - c) / (g + c)) ** 2 * (1 + ((c * (g + c) - 1) / (c * (g - c) + 1)) ** 2); T = T * (1 - F) * np.array(lin(r.get('color', '#ffffff'))[:3]) ** .35; continue
                    rho, cover = albedo(key, r)
                    if r.get('sheer'): put(q, n, .6 * .45 * rho * E * T); put(q, -n, .6 * .55 * rho * E * T); T = T * .4; continue
                    if cover < 1 and rnd.random() > cover: continue
                    put(q, n, rho * E * T); break
    top = max((float(P.max()) for *_, P in lights), default=0); lights = [q for q in lights if q[2].max() > top * .002]
    for p, n, P in lights:
        k = float(P.max()); L = bpy.data.lights.new('spot', 'AREA'); L.shape = 'SQUARE'; L.size = step * .9; L.energy = k; L.color = [float(x / k) for x in P]; L.cycles.use_multiple_importance_sampling = False
        o = bpy.data.objects.new('spot', L); o.location = p; o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = n.to_track_quat('-Z', 'Y'); col.objects.link(o)
    return len(lights)


def clear():
    col = bpy.data.collections.get('SPOTS')
    if not col: return
    L = [o.data for o in col.objects]; bpy.data.batch_remove(list(col.objects)); bpy.data.batch_remove(L); bpy.data.collections.remove(col)
