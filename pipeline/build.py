"""Собирает сцену квартиры из data/apartment.json и сохраняет build/scene.blend + build/scene.json.
    python pipeline/build.py [--no-lm]"""
import sys, os, json, math, random, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector
os.environ.setdefault('KV_TEX', os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/build/tex')
import kit, shell, parts, case, soft, wet, things, bedroom
from kit import Obj, REG, ROOT, light, lin
m = .001
t0 = time.time()
D = json.load(open(ROOT + '/data/apartment.json')); kit.DIM.update(D['lights'].get('dim', {}))
for r in REG.values():
    if 'emit' in r: r['emit'] = round(r['emit'] * kit.DIM.get(r.get('group'), 1), 3)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
S = shell.Shell(D)

# ------------------------------------------------------------------ покупные модели

def model_key(o):
    """материал модели = текстуры + подкраска, регистрируем как обычный материал"""
    k = o['model'].replace(':', '.'); info = json.load(open(f'{ROOT}/build/models/{k}.json')); out = []
    for i, mt in enumerate(info['mats']):
        key = f'{k}.{i}' + (o['tint'] if 'tint' in o else '')
        if key not in REG:
            r = {'name': o.get('name', ''), 'tex': f'{k}.{i}', 'tile': 1, 'model': True}
            if 'tint' in o: r['color'] = o['tint']
            if mt.get('alpha'): r['alpha'] = True
            if not mt.get('rough'): r['rough'] = mt.get('roughness', .6)
            if mt.get('metalness'): r['metal'] = round(mt['metalness'], 3)
            if mt.get('metal'): r['metalTex'] = True
            if not mt.get('color'): r.pop('tex'); r['color'] = '#%02x%02x%02x' % tuple(int(255 * (c * 12.92 if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055)) for c in mt['rgb'])
            REG[key] = r
        out.append(key)
    return out, info


def patch_material(key):
    """то, чего нет у процедурных материалов: карта металличности, вырезка по альфе"""
    r = REG[key]; mt = kit.material(key); nt = mt.node_tree
    if mt.get('patched'): return mt
    mt['patched'] = 1; p = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]; base = f"{kit.TEX}/{r.get('tex')}"
    ci = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.filepath.endswith('.color.png')]
    if r.get('metalTex'):
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = kit.img(base + '.metal.png', True); nt.links.new(ci[0].inputs[0].links[0].from_socket, t.inputs[0]); nt.links.new(t.outputs[0], p.inputs['Metallic'])
    if r.get('alpha'): nt.links.new(ci[0].outputs[1], p.inputs['Alpha'])
    return mt


def model(S, o, drop=()):
    keys, info = model_key(o); d = np.load(f"{ROOT}/build/models/{o['model'].replace(':', '.')}.npz"); v, f, uv, mi = d['v'], d['f'], d['uv'], d['mi']
    if drop:
        keep = ~np.isin(mi, list(drop)); f, uv, mi = f[keep], uv[keep], mi[keep]; used = np.unique(f); re = np.zeros(len(v), int); re[used] = np.arange(len(used)); v = v[used]; f = re[f]
    s = o.get('scale', 1); c = (v.max(0) + v.min(0)) / 2; z0 = v[:, 2].min(); at = o['at']; z = (at[2] if len(at) > 2 else 0) * m
    v = (v - np.array([c[0], c[1], z0])) * s; a = math.radians(o.get('rot', 0)); R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]]); w = v @ R.T + np.array([at[0] * m, at[1] * m, z])
    me = bpy.data.meshes.new(o['id']); me.from_pydata(w.tolist(), [], f.tolist()); me.uv_layers.new(name='UVMap').data.foreach_set('uv', uv.reshape(-1, 2).astype(np.float32).ravel())
    for k in keys: me.materials.append(patch_material(k))
    me.polygons.foreach_set('material_index', mi.astype(np.int32)); me.polygons.foreach_set('use_smooth', np.ones(len(f), bool)); me.update()
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    for e in bm.edges: e.smooth = len(e.link_faces) == 2 and e.link_faces[0].normal.angle(e.link_faces[1].normal, 0) < math.radians(62)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(o['id'], me); pr = {k: o[k] for k in ('group',) if k in o}
    if 'group' in o: pr['lamp'] = 1
    sz = (v.max(0) - v.min(0)); pr['dims'] = [round(float(x) * 1000) for x in (sz[0], sz[1], sz[2])]
    kit.finish(ob, o['id'], o['room'], o.get('name', ''), 'item', pr)
    if 'bulb' in o:
        x, y, zz, r = [q * m for q in o['bulb']]; c = (at[0] * m + x, at[1] * m + y, zz); e = Obj(o['id'] + '.bulb', o['room'], o['name'], 'emit', group=o['group'])
        e.lathe([(r * math.sin(t), -r * math.cos(t)) for t in [math.pi * i / 16 for i in range(17)]], 'emit.decor', c, 28); light('POINT', o['group'], c, 11, 2700, size=r * 1.04, room=o['room'])
    return ob


def tree(S, o):
    """растение из библиотеки без родного горшка, в простом кашпо"""
    x, y = [v * m for v in o['at']]; h, r = .36, .19; ob = Obj(o['id'] + '-pot', o['room'], 'Кашпо')
    ob.lathe([(0, 0), (r * .86, 0), (r * .89, .006), (r, h - .01), (r - .003, h), (r - .016, h), (r - .02, h - .05), (0, h - .05)], 'plaster', (x, y, 0), 56); ob.lathe([(0, 0), (r - .02, 0)][::-1], 'soil', (x, y, h - .049), 40)
    model(S, {'id': o['id'], 'model': o.get('model', 'ph:plant.floor-tall'), 'room': o['room'], 'name': o['name'], 'at': [o['at'][0], o['at'][1], (h - .07) * 1000], 'rot': o.get('rot', 0), 'scale': o.get('scale', 1.5)}, drop=(0,))


# ------------------------------------------------------------------ сборка
MODS = (case, bedroom, soft, wet, things, parts); make = lambda k: next(getattr(q, k) for q in MODS if hasattr(q, k))      # вид предмета = имя функции в одном из модулей
for o in D['objects']:
    if o['type'] == 'model': model(S, o)
    elif o['type'] == 'tree': tree(S, o)
    else: make(o['type'])(S, o)
for i, o in enumerate(D['decor']):
    o.setdefault('id', f"decor-{i}")
    if 'model' in o: model(S, o)
    else: make(o['type'])(S, o, i)
for sp in D['lights']['spots']: parts.spots(S, sp)
for t in D['lights'].get('tracks', []): parts.track(S, t)
for s in D['lights'].get('strips', []): parts.strip(S, s)
parts.switches(S, D['electrics'])
BEDS = [o for o in D['objects'] if 'bedding' in o]
for o in BEDS:                                                 # матрас, одеяло и подушки приходят из bedding.py (симуляция ткани, около минуты на кровать)
    f = f"{ROOT}/build/bedding.{o['id']}.npz"
    if not os.path.exists(f) or str(np.load(f).get('recipe')) != kit.recipe(o): subprocess.run([sys.executable, ROOT + '/pipeline/bedding.py', o['id']], check=True, stdout=subprocess.DEVNULL)
    B = np.load(f, allow_pickle=True); fr = o['frame']; M = fr['M'] @ Matrix.Translation((fr['x'], fr['y'], fr['z']))
    for name in B['names'].tolist(): ob = Obj(f"{o['id']}-{name}", o['room'], str(B[name + '_title']), M=M, **({'hem': 1} if B[name + '_hem'] else {})); ob.mesh(B[name + '_v'].tolist(), B[name + '_f'].tolist(), str(B[name + '_mat']), uvs=B[name + '_uv'].tolist())
S.openings(); S.boxes()
for rid, r in S.rooms.items():
    S.floor(rid, r['floor']['mat'], r['floor']['dir']); S.walls(rid); S.ceiling(rid)
    for i, z in enumerate(r['floor'].get('zones', [])): S.floor(rid, z['mat'], z.get('dir', 0), f'{rid}.floor-{i + 2}', name=z.get('name', 'Пол'), zone=i)
    for v in D.get('variants', {}).get('floor', []):              # другие полы: своя геометрия, те же карты света
        if rid in v['rooms'] and v['mat'] != r['floor']['mat']: S.floor(rid, v['mat'], v.get('dir', 90), f"{rid}.floor@{v['id']}", 'floor', 'Пол', variant=v['id'], base=f'{rid}.floor')
for o in Obj.all:
    if o.kind in ('wall', 'ceiling'): o.props['weld'] = True
    if o.kind == 'floor': o.props['lmbox'] = list(o.floor.bounds)
    ob = o.done()
    if ob.get('variant') or ob.get('page'): ob.hide_render = True          # page — то, что рисует только страница


def cull(under, over, gap=.09, r=.045):
    """убрать грани нижней ткани, полностью укрытые верхней: проткнуть её они уже не смогут"""
    from mathutils.bvhtree import BVHTree
    a, b = bpy.data.objects.get(under), bpy.data.objects.get(over)
    if not a or not b: return
    t = BVHTree.FromPolygons([v.co for v in b.data.vertices], [p.vertices for p in b.data.polygons]); bm = bmesh.new(); bm.from_mesh(a.data); bm.normal_update(); kill = []
    for f in bm.faces:
        c, n = f.calc_center_median(), f.normal; u = n.orthogonal().normalized(); w = n.cross(u)
        if all(t.ray_cast(c + d - n * .02, n, gap)[0] for d in (Vector(), u * r, -u * r, w * r, -w * r)): kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context='FACES'); bm.to_mesh(a.data); bm.free(); print(f'{under}: убрано {len(kill)} граней под «{over}»')


for o in BEDS:
    for a, b in o['bedding'].get('cull', []): cull(f"{o['id']}-{a}", f"{o['id']}-{b}")

# ------------------------------------------------------------------ солнце, небо, улица
w = bpy.data.worlds.new('sky'); sc.world = w; w.use_nodes = True; nt = w.node_tree; bg = nt.nodes['Background']
sky = nt.nodes.new('ShaderNodeTexSky'); sky.sky_type = 'MULTIPLE_SCATTERING'; sky.sun_disc = False; sky.sun_elevation = math.radians(34); sky.sun_rotation = math.radians(180); sky.altitude = 180; sky.air_density = 1.1; sky.aerosol_density = 1.6
geo = nt.nodes.new('ShaderNodeNewGeometry'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Incoming'], sep.inputs[0])
lt = nt.nodes.new('ShaderNodeMath'); lt.operation = 'GREATER_THAN'; lt.inputs[1].default_value = 0; nt.links.new(sep.outputs[2], lt.inputs[0])   # Incoming смотрит на камеру: z>0 — луч вниз
mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; nt.links.new(lt.outputs[0], mx.inputs[0]); nt.links.new(sky.outputs[0], mx.inputs[6]); mx.inputs[7].default_value = (5.6, 5.7, 5.2, 1)   # освещённые солнцем парк и дома: свет снизу на потолок
nt.links.new(mx.outputs[2], bg.inputs[0])
bg.inputs[1].default_value = 1
sun = bpy.data.lights.new('sun', 'SUN'); sun.angle = math.radians(.6); so = bpy.data.objects.new('sun', sun); so['group'] = 'sun'; sc.collection.objects.link(so)
for i, v in enumerate(D['views']):
    c = bpy.data.cameras.new('view.' + v['id']); co = bpy.data.objects.new('view.' + v['id'], c); sc.collection.objects.link(co); c.sensor_fit = 'HORIZONTAL'; c.angle = math.radians(v['fov']); c.clip_start = v.get('clip', 30) * m; c.shift_y = v.get('shift', 0) / v.get('aspect', 1.4706)
    co.location = [x * m for x in v['pos']]; co.rotation_euler = (Vector([x * m for x in v['look']]) - co.location).to_track_quat('-Z', 'Y').to_euler()

# ------------------------------------------------------------------ сводка для вьювера
bpy.context.view_layer.update(); objs = []
for ob in sc.objects:
    if ob.type != 'MESH': continue
    P = np.empty(len(ob.data.vertices) * 3, np.float32); ob.data.vertices.foreach_get('co', P); P = P.reshape(-1, 3)
    if not len(P): continue
    lo, hi = P.min(0), P.max(0); objs.append({'id': ob['oid'], 'room': ob['room'], 'name': ob['name_ru'], 'kind': ob['kind'], 'box': [[round(float(x), 3) for x in lo], [round(float(x), 3) for x in hi]], 'dims': list(ob['dims']) if 'dims' in ob else [round(float(x) * 1000) for x in hi - lo], 'mats': [s.material.name for s in ob.material_slots], **({'group': ob['group']} if 'group' in ob else {}), **({k: ob[k] for k in ('switch', 'ctl') if k in ob}), **({'door': ob['door'], 'pivot': list(ob['pivot']), 'swing': ob['swing']} if 'swing' in ob else {})})
reg = {k: v for k, v in REG.items() if k in bpy.data.materials}
json.dump({'objects': objs, 'materials': reg, 'cuts': S.cuts(), 'lids': case.lids(), 'openings': [{k: v for k, v in o.items() if k != 'M'} for o in D['openings']]}, open(ROOT + '/build/scene.json', 'w'), ensure_ascii=False)
for ob in [o for o in sc.objects if o.type == 'MESH' and not len(o.data.polygons)]: bpy.data.objects.remove(ob)      # пустые: стена целиком под проёмом, держатель ленты
for ob in sc.objects:                                              # модификаторы нормалей — в сетку
    if ob.type == 'MESH':
        ob.select_set(True); bpy.context.view_layer.objects.active = ob
        if ob['kind'] == 'emit': ob.visible_diffuse = False; ob.visible_shadow = False
bpy.ops.object.convert(target='MESH')
import lightmap
LAY = ROOT + '/viewer/data/lay.json'; was = json.load(open(LAY))['objects'] if os.path.exists(LAY) and os.environ.get('LAYOUT') != 'new' else None          # раскладка, под которую испечён свет на странице. LAYOUT=new — разложить заново
rects = lightmap.run([o for o in sc.objects if o.type == 'MESH'], D, was) if '--no-lm' not in sys.argv else {}
for ob in sc.objects:                                              # рисунок кромки правим после карт света, чтобы раскладка от него не зависела
    if ob.type == 'MESH' and ob.get('hem'): kit.hem(ob.data)
sj = json.load(open(ROOT + '/build/scene.json')); BY = {o['oid']: o for o in sc.objects if o.type == 'MESH' and 'oid' in o}      # не по имени: Blender переименует предмет, если так уже зовут лампу
for o in sj['objects']:
    ob = BY.get(o['id'])
    if ob is not None and 'atlas' in ob: o['atlas'] = ob['atlas']; o['lm'] = list(ob['lmrect']); o['sig'] = lightmap.sign(ob); o['hid'] = lightmap.HID.get(o['id'], [0, []])
    if ob is not None and ob.get('variant'): o['variant'] = ob['variant']; o['base'] = ob['base']
sj['lights'] = lightmap.lamps(sc); sj['dens'] = lightmap.DEN
json.dump(sj, open(ROOT + '/build/scene.json', 'w'), ensure_ascii=False)
tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in sc.objects if o.type == 'MESH')
bpy.ops.wm.save_as_mainfile(filepath=ROOT + '/build/scene.blend', compress=False)
print('BUILD', len(objs), 'объектов', tris, 'треугольников', len(kit.LIGHTS), 'источников', f'{time.time() - t0:.1f} с')
