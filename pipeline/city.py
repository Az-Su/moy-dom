"""Город за окном: процедурный квартал, вид с 12-го этажа на юг. Рендерит панораму 180°×75° двумя слоями:
   build/city/day.exr (освещённый днём, с дымкой) и build/city/night.exr (окна, фонари, фары).
   python pipeline/city.py WIDTH SPP day|night"""
import bpy, bmesh, math, random, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, noise
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = ROOT + '/build/city'; os.makedirs(OUT, exist_ok=True)
W, SPP, MODE = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; LAT0, LAT1 = -50, 25; EYE = 37.6
R = random.Random(11); N = np.random.default_rng(5); T0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene

# ------------------------------------------------------------------ фасады: 16×16 модулей 3×3 м
P = 96; G = 16


def facade(kind):
    n = P * G; col = np.zeros((n, n, 3), np.float32); glass = np.zeros((n, n), np.float32); em = np.zeros((n, n, 3), np.float32)
    base = {'panel': (.62, .60, .56), 'brick': (.36, .19, .13), 'cream': (.70, .62, .48), 'white': (.78, .78, .76), 'grey': (.36, .37, .39), 'glass': (.20, .23, .26), 'sand': (.56, .46, .34)}[kind]; col[:] = base
    col *= 1 + N.normal(0, .035, (n, n, 1)).astype(np.float32)
    if kind in ('panel', 'cream'): col[::P] *= .72; col[1::P] *= .85; col[:, ::P] *= .75
    if kind == 'brick': col[::6] *= .86
    if kind in ('white', 'sand'): col[(np.arange(n) // P) % 2 == 0] *= .94
    for j in range(G):
        for i in range(G):
            y0, x0 = j * P, i * P; bal = kind in ('panel', 'cream', 'white', 'sand') and i % 4 == 1; full = kind in ('glass',); loggia = kind == 'brick' and i % 5 == 2
            if full: a, b, c, d = .02, .98, .10, .97
            elif bal or loggia: a, b, c, d = .06, .94, .36, .93
            elif i % 4 == 3 and kind != 'grey': a, b, c, d = .34, .66, .30, .86
            else: a, b, c, d = .16, .84, .28, .86
            xa, xb, ya, yb = x0 + int(a * P), x0 + int(b * P), y0 + int((1 - d) * P), y0 + int((1 - c) * P)       # y вниз
            if bal: col[y0 + int(.62 * P):y0 + int(.98 * P), x0 + 3:x0 + P - 3] = np.array(base) * .82; col[yb:yb + 4, x0 + 3:x0 + P - 3] = .55
            g = .055 + N.random() * .05; col[ya:yb, xa:xb] = (g, g * 1.12, g * 1.25); glass[ya:yb, xa:xb] = 1
            if not full and N.random() < .75:                                              # шторы
                w = (xb - xa) * (.18 + .3 * N.random()); t = np.array([.42, .39, .34]) * (.6 + .6 * N.random()); q = int(xa + w)
                col[ya:yb, xa:q] = t; col[ya:yb, int(xb - w):xb] = t; glass[ya:yb, xa:q] = .5; glass[ya:yb, int(xb - w):xb] = .5
            fr = .72 if kind not in ('grey', 'glass', 'sand') else .07
            for x in ((xa + xb) // 2, xa, xb - 3) if (xb - xa) > .4 * P else (xa, xb - 3): col[ya:yb, x:x + 3] = fr; glass[ya:yb, x:x + 3] = 0
            col[ya:ya + 3, xa:xb] = fr; col[yb - 3:yb, xa:xb] = fr; glass[ya:ya + 3, xa:xb] = 0; glass[yb - 3:yb, xa:xb] = 0
            if N.random() < .34:
                k = N.random(); c3 = np.array([1, .60, .26]) if k < .62 else np.array([1, .78, .52]) if k < .88 else np.array([.75, .88, 1.]); L = (.5 + N.random() ** 2 * 2.6); yy, xx = np.mgrid[ya:yb, xa:xb]; fall = 1 - .45 * (yy - ya) / (yb - ya)
                em[ya:yb, xa:xb] = c3 * L * fall[..., None]; em[ya:yb, xa:xb] *= (glass[ya:yb, xa:xb, None] > .9) * .85 + .15 * (glass[ya:yb, xa:xb, None] > 0)
    return col, glass, em


def image(name, a):
    h, w = a.shape[:2]; im = bpy.data.images.new(name, w, h, float_buffer=True, is_data=True); px = np.ones((h, w, 4), np.float32); px[..., :3] = a if a.ndim == 3 else a[..., None]; im.pixels.foreach_set(px[::-1].ravel()); im.update(); im.pack(); return im


def mat(name, rgb=(.5, .5, .5), rough=.9, emit=None, vary=0, tex=None, scale=1):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']; p.inputs['Base Color'].default_value = (*rgb, 1); p.inputs['Roughness'].default_value = rough; L = nt.links.new; Nn = nt.nodes.new
    if emit: p.inputs['Emission Color'].default_value = (*emit[:3], 1); p.inputs['Emission Strength'].default_value = emit[3] if MODE == 'night' else 0
    if vary:
        o = Nn('ShaderNodeObjectInfo'); hs = Nn('ShaderNodeHueSaturation'); mr = Nn('ShaderNodeMapRange'); mr.inputs[3].default_value = 1 - vary; mr.inputs[4].default_value = 1 + vary; L(o.outputs['Random'], mr.inputs[0]); L(mr.outputs[0], hs.inputs['Value']); m2 = Nn('ShaderNodeMath'); m2.operation = 'MULTIPLY_ADD'; m2.inputs[1].default_value = .05; m2.inputs[2].default_value = .475; L(o.outputs['Random'], m2.inputs[0]); L(m2.outputs[0], hs.inputs['Hue'])
        n1 = Nn('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = 1.6; n1.inputs['Detail'].default_value = 6; g = Nn('ShaderNodeTexCoord'); L(g.outputs['Object'], n1.inputs['Vector']); mx = Nn('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs[6].default_value = (*[c * .35 for c in rgb], 1); mx.inputs[7].default_value = (*[c * 1.5 for c in rgb], 1); L(n1.outputs[0], mx.inputs[0]); L(mx.outputs[2], hs.inputs['Color']); L(hs.outputs[0], p.inputs['Base Color']); b = Nn('ShaderNodeBump'); b.inputs['Strength'].default_value = 1; b.inputs['Distance'].default_value = .6; L(n1.outputs[0], b.inputs['Height']); L(b.outputs[0], p.inputs['Normal'])
    if tex:
        c, g, e = tex; uv = Nn('ShaderNodeUVMap'); uv.uv_map = 'UV'
        def T(im): t = Nn('ShaderNodeTexImage'); t.image = im; L(uv.outputs[0], t.inputs[0]); return t.outputs[0]
        L(T(c), p.inputs['Base Color']); gg = T(g); mr = Nn('ShaderNodeMapRange'); mr.inputs[3].default_value = .88; mr.inputs[4].default_value = .06; L(gg, mr.inputs[0]); L(mr.outputs[0], p.inputs['Roughness'])
        if MODE == 'night': L(T(e), p.inputs['Emission Color']); p.inputs['Emission Strength'].default_value = 1
    return m


KINDS = ['panel', 'brick', 'cream', 'white', 'grey', 'glass', 'sand']; FM = {}
for k in KINDS: c, g, e = facade(k); FM[k] = mat('f.' + k, tex=(image(k + 'c', c), image(k + 'g', g), image(k + 'e', e)))
roof = mat('roof', (.22, .22, .22)); stone = mat('stone', (.52, .50, .47)); lawn = mat('lawn', (.085, .13, .035), .95); asphalt = mat('asphalt', (.09, .09, .095)); walk = mat('walk', (.36, .34, .31)); mark = mat('mark', (.8, .8, .78)); leaf = mat('leaf', (.055, .095, .022), .9, vary=.35); trunk = mat('trunk', (.12, .09, .07)); lamp = mat('lamp', (.8, .8, .8), emit=(1, .72, .40, 60)); headl = mat('headl', (.9, .9, .9), emit=(1, .93, .82, 45)); tail = mat('tail', (.4, .02, .02), emit=(1, .05, .02, 14)); shop = mat('shop', (.1, .1, .1), .2, emit=(1, .80, .55, 1.6))


def add(name, bm, mats):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    for m in mats: me.materials.append(m)
    return o


def box(bm, uv, x0, y0, x1, y1, z0, z1, mi, top, ou=0, ov=0, M=None):
    c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]; V = [bm.verts.new((*p, z)) for z in (z0, z1) for p in c]; u = ou
    for i in range(4):
        j = (i + 1) % 4; w = math.dist(c[i], c[j]); f = bm.faces.new((V[i], V[j], V[4 + j], V[4 + i])); f.material_index = mi
        for l, q in zip(f.loops, ((u, z0), (u + w, z0), (u + w, z1), (u, z1))): l[uv].uv = (q[0] / (3 * G), (q[1] + ov) / (3 * G))
        u += w
    f = bm.faces.new(V[4:]); f.material_index = top; return V


def building(cx, cy, w, d, h, kind, rot=0, podium=False):
    w, d, h = [max(3, round(v / 3) * 3) for v in (w, d, h)]; bm = bmesh.new(); uv = bm.loops.layers.uv.new('UV'); box(bm, uv, -w / 2, -d / 2, w / 2, d / 2, .0, h, 0, 1, R.randrange(16) * 3, R.randrange(16) * 3)
    t = .35
    for a in ((-w / 2 - .1, -d / 2 - .1, w / 2 + .1, -d / 2 + t), (-w / 2 - .1, d / 2 - t, w / 2 + .1, d / 2 + .1), (-w / 2 - .1, -d / 2, -w / 2 + t, d / 2), (w / 2 - t, -d / 2, w / 2 + .1, d / 2)): box(bm, uv, *a, h - .1, h + 1.1, 2, 2)
    for _ in range(max(1, int(w * d / 260))): x, y = R.uniform(-w / 2 + 3, w / 2 - 3), R.uniform(-d / 2 + 2.5, d / 2 - 2.5) if d > 6 else 0; box(bm, uv, x - R.uniform(1, 2.6), y - 1.4, x + R.uniform(1, 2.6), y + 1.4, h, h + R.uniform(1.6, 3.4), 2, 1)
    if podium: box(bm, uv, -w / 2 - .25, -d / 2 - .25, w / 2 + .25, d / 2 + .25, .5, 3.6, 3, 2)
    o = add('b', bm, [FM[kind], roof, stone, shop]); o.location = (cx, cy, 0); o.rotation_euler.z = math.radians(rot); return o


occ = []


def free(x, y, r):
    if any((x - a) ** 2 + (y - b) ** 2 < (r + c) ** 2 for a, b, c in occ): return False
    occ.append((x, y, r)); return True


# улица перед домом, парк, кварталы за ним
bm = bmesh.new(); uv = bm.loops.layers.uv.new('UV')
def slab(x0, y0, x1, y1, z, mi): f = bm.faces.new([bm.verts.new(p) for p in ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))]); f.material_index = mi
slab(-3500, -4500, 3500, 60, 0, 0); ROADS = [(-42, 13), (-268, 15), (-470, 12), (-760, 14)]; CROSS = [(-150, 13), (205, 13), (-420, 12), (520, 12)]
for y, w in ROADS:
    slab(-900, y - w / 2, 900, y + w / 2, .05, 1); slab(-900, y - w / 2 - 4, 900, y - w / 2, .08, 2); slab(-900, y + w / 2, 900, y + w / 2 + 4, .08, 2)
    for i in range(-150, 150): slab(i * 6, y - .1, i * 6 + 3, y + .1, .07, 3)
for x, w in CROSS: slab(x - w / 2, -900, x + w / 2, 40, .055, 1); slab(x - w / 2 - 4, -900, x - w / 2, 40, .04, 2); slab(x + w / 2, -900, x + w / 2 + 4, 40, .04, 2)
for a in range(-3, 5): x = a * 40 - 40; slab(x - 1.6, -255, x + 1.6, -55, .045, 2) if a % 2 else None
for k in range(3): slab(-140, -110 - k * 52, 195, -106.8 - k * 52, .046, 2)
add('ground', bm, [lawn, asphalt, walk, mark])
near = [(-215, -120, 66, 15, 48, 'cream', 90), (-215, -205, 60, 15, 27, 'brick', 90), (268, -95, 72, 15, 51, 'white', 90), (268, -200, 60, 15, 27, 'sand', 90), (-250, -20, 48, 15, 27, 'panel', 0), (300, -14, 48, 15, 36, 'brick', 0)]
for x, y, w, d, h, k, r in near: building(x, y, w, d, h, k, r, podium=True); occ.append((x, y, max(w, d) * .5))
for row, (y0, y1) in enumerate(((-285, -455), (-485, -740), (-780, -1150))):
    for _ in range((60, 90, 110)[row]):
        x = R.uniform(-900, 900) * (1 + row * .25); y = R.uniform(y1, y0 - 12)
        if any(abs(x - c) < w / 2 + 14 for c, w in CROSS) and row < 2: continue
        long = R.random() < .62; w = R.choice((36, 48, 60, 72)) if long else R.choice((21, 24, 27)); d = 15 if long else w; rot = R.choice((0, 0, 90)); r = max(w, d) * .52
        if not free(x, y, r): continue
        h = R.choice((15, 15, 18, 27, 27, 36)) if long else R.choice((36, 48, 51, 60, 66)); building(x, y, w, d, h, R.choice(('panel', 'brick', 'cream', 'white', 'sand', 'cream', 'brick') if long else ('white', 'grey', 'glass', 'sand', 'grey')), rot, podium=row == 0)
for _ in range(150):                                              # силуэт вдали
    a = R.uniform(-1.5, 1.5); q = R.uniform(1250, 3000); x, y = math.sin(a) * q, -math.cos(a) * q; h = R.choice((30, 36, 51, 51, 66, 75, 90)) if R.random() < .93 else R.choice((130, 160, 210)); w = R.choice((24, 30, 60, 72)); building(x, y, w, R.choice((15, 24, 27)), h, R.choice(KINDS), R.uniform(0, 180))

# деревья
trees = []
for t in range(6):
    bm = bmesh.new()
    for q in range(5 + t % 3):
        a, rr = R.uniform(0, 6.28), R.uniform(0, 1.6) if q else 0; b2 = bmesh.new(); bmesh.ops.create_icosphere(b2, subdivisions=4, radius=R.uniform(1.4, 2.2)); off = Vector((math.cos(a) * rr, math.sin(a) * rr, R.uniform(4.0, 6.6)))
        for v in b2.verts: n = v.co.normalized(); v.co = v.co * (1 + .34 * (noise.fractal(n * 2.3 + off * 3, 1, 2, 5) + .45 * noise.noise(n * 9 + off))) + off
        me = bpy.data.meshes.new('t'); b2.to_mesh(me); b2.free(); bm.from_mesh(me)
    for f in bm.faces: f.smooth = True
    n0 = len(bm.faces); bmesh.ops.create_cone(bm, segments=8, radius1=.2, radius2=.12, depth=5, matrix=Matrix.Translation((0, 0, 2.5)))
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n0:]: f.material_index = 1
    me = bpy.data.meshes.new(f'tree{t}'); bm.to_mesh(me); bm.free(); me.materials.append(leaf); me.materials.append(trunk); trees.append(me)


def tree(x, y, s): o = bpy.data.objects.new('tr', trees[R.randrange(6)]); o.location = (x, y, -.1); o.rotation_euler.z = R.uniform(0, 6.28); o.scale = (s * R.uniform(.9, 1.1), s * R.uniform(.9, 1.1), s); sc.collection.objects.link(o)


nt_ = 0
for _ in range(5200):
    x, y = R.uniform(-135, 190), R.uniform(-256, -53); den = noise.noise(Vector((x * .018, y * .018, 3))) * .5 + .5
    if abs(((x + 40) / 40) % 2 - 1) < .07 or min(abs(y + 108.4 + k * 52) for k in range(3)) < 3.4 or R.random() > den ** 2.2 * 1.7: continue
    if any((x - a) ** 2 + (y - b) ** 2 < 17 for a, b in trees_pos[-400:]) if (trees_pos := globals().setdefault('trees_pos', [])) else False: continue
    trees_pos.append((x, y)); tree(x, y, R.uniform(.9, 1.75)); nt_ += 1
for y, w in ROADS[:3]:
    for i in range(-95, 95):
        for s in (-1, 1):
            if R.random() < .72 and all(abs(i * 8 - c) > 14 for c, _ in CROSS): tree(i * 8 + R.uniform(-1, 1), y + s * (w / 2 + 6), R.uniform(.7, 1.25))
for _ in range(1500):
    x, y = R.uniform(-800, 800), R.uniform(-1100, -285)
    if all((x - a) ** 2 + (y - b) ** 2 > (c * .8) ** 2 for a, b, c in occ) and all(abs(y - a) > w / 2 + 3 for a, w in ROADS) and all(abs(x - a) > w / 2 + 3 for a, w in CROSS): tree(x, y, R.uniform(.8, 1.6))

for _ in range(900):                                              # двор и бока участка
    x, y = R.uniform(-420, 460), R.uniform(-30, 45); den = noise.noise(Vector((x * .02, y * .03, 8))) * .5 + .5
    if (abs(x - 2) < 34 and y > -22) or R.random() > den ** 1.6 * 1.3 or any(abs(x - c) < w / 2 + 5 for c, w in CROSS) or any(abs(x - a) < 27 and abs(y - b) < 12 for a, b, *_ in near[4:]): continue
    tree(x, y, R.uniform(.7, 1.5))
for _ in range(1300):
    x, y = R.choice((R.uniform(-900, -160), R.uniform(215, 900))), R.uniform(-262, -52)
    if noise.noise(Vector((x * .012, y * .012, 5))) < -.08 or any(abs(x - c) < w / 2 + 5 for c, w in CROSS) or any(abs(x - a) < 14 and abs(y - b) < 42 for a, b, *_ in near[:4]): continue
    tree(x, y, R.uniform(.8, 1.6))

# машины и фонари
CP = [mat(f'car{i}', c, .25) for i, c in enumerate(((.7, .7, .7), (.05, .05, .06), (.25, .26, .28), (.4, .03, .03), (.05, .1, .25), (.6, .58, .52)))]; cg = mat('cg', (.02, .025, .03), .08)


def car(x, y, rot, lights):
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UV'); box(bm, uv, -2.1, -.88, 2.1, .88, .25, .92, 0, 0); box(bm, uv, -1.35, -.78, .95, .78, .92, 1.42, 1, 0)
    if lights:
        for s in (-1, 1): box(bm, uv, 2.08, s * .62 - .16, 2.14, s * .62 + .16, .58, .72, 2, 2); box(bm, uv, -2.14, s * .66 - .16, -2.08, s * .66 + .16, .62, .74, 3, 3)
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges if e.calc_length() > .4], offset=.09, segments=2, affect='EDGES'); o = add('car', bm, [R.choice(CP), cg, headl, tail]); o.location = (x, y, .05); o.rotation_euler.z = math.radians(rot)


for y, w in ROADS[:3]:
    x = -500
    while x < 500: x += R.uniform(9, 34); car(x, y - w / 4, 0, True); car(x + R.uniform(3, 9), y + w / 4, 180, True)
for x in range(-140, 200, 6):
    if R.random() < .8 and all(abs(x - c) > 12 for c, _ in CROSS): car(x, ROADS[0][0] - ROADS[0][1] / 2 - 1.1, 0 if R.random() < .6 else 180, False)
for x, w in CROSS[:2]:
    y = -470
    while y < 30: y += R.uniform(14, 44); car(x + w / 4, y, 90, True); car(x - w / 4, y + 8, -90, True)


def post(x, y, h=8.5):
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UV'); box(bm, uv, -.07, -.07, .07, .07, 0, h, 0, 0); box(bm, uv, -.28, -.16, .28, .16, h, h + .12, 1, 1); o = add('post', bm, [roof, lamp]); o.location = (x, y, 0)
    if MODE == 'night' and y > -480: l = bpy.data.lights.new('p', 'POINT'); l.energy = 2600; l.color = (1, .70, .38); l.shadow_soft_size = .2; q = bpy.data.objects.new('p', l); q.location = (x, y, h - .35); sc.collection.objects.link(q)


for y, w in ROADS[:3]:
    for x in range(-440, 460, 32): post(x + (16 if y == ROADS[1][0] else 0), y - w / 2 - 1.4)
for k in range(3):
    for x in range(-120, 190, 30): post(x, -106 - k * 52, 4.2)
for x in range(-110, 130, 22): post(x, -30, 4.2)

# ------------------------------------------------------------------ небо, камера
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes['Background']
if MODE == 'day':
    sky = w.node_tree.nodes.new('ShaderNodeTexSky'); sky.sky_type = 'MULTIPLE_SCATTERING'; sky.sun_disc = False; sky.sun_elevation = math.radians(36); sky.sun_rotation = math.radians(212); w.node_tree.links.new(sky.outputs[0], bg.inputs[0])
    s = bpy.data.lights.new('s', 'SUN'); s.energy = 700 * .75; s.color = (1, .93, .82); s.angle = math.radians(1); so = bpy.data.objects.new('s', s); a, e = math.radians(212 + 38), math.radians(38); so.rotation_euler = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))).to_track_quat('Z', 'Y').to_euler(); sc.collection.objects.link(so)
else: bg.inputs[0].default_value = (.02, .03, .06, 1); bg.inputs[1].default_value = .04
c = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', c); sc.collection.objects.link(co); sc.camera = co; co.location = (2.6, -1, EYE); co.rotation_euler = (math.pi / 2, 0, math.pi); c.type = 'PANO'
tgt = c if hasattr(c, 'panorama_type') else c.cycles; tgt.panorama_type = 'EQUIRECTANGULAR'; tgt.latitude_min = math.radians(LAT0); tgt.latitude_max = math.radians(LAT1); tgt.longitude_min = -math.pi / 2; tgt.longitude_max = math.pi / 2; c.clip_end = 9000
sc.render.engine = 'CYCLES'; q = sc.cycles; q.device = 'CPU'; q.samples = SPP; q.use_adaptive_sampling = True; q.adaptive_threshold = .03; q.use_denoising = False; q.max_bounces = 4; q.sample_clamp_indirect = 4; q.sample_clamp_direct = 0; q.caustics_reflective = False; q.use_light_tree = True; q.pixel_filter_type = 'BLACKMAN_HARRIS'
if os.environ.get('THREADS'): sc.render.threads_mode = 'FIXED'; sc.render.threads = int(os.environ['THREADS'])
sc.render.film_transparent = True; sc.render.resolution_x = W; sc.render.resolution_y = round(W * (LAT1 - LAT0) / 180); vl = sc.view_layers[0]; vl.use_pass_z = True; vl.cycles.denoising_store_passes = True
im = sc.render.image_settings; im.media_type = 'MULTI_LAYER_IMAGE' if hasattr(im, 'media_type') else None; im.file_format = 'OPEN_EXR_MULTILAYER'; im.color_depth = '32'; sc.render.filepath = f'{OUT}/{MODE}.exr'
print('CITY', len(sc.objects), 'объектов, деревьев', nt_, f'{time.time() - T0:.0f} с', flush=True); bpy.ops.render.render(write_still=True); print('CITY', MODE, f'{time.time() - T0:.0f} с', flush=True)
