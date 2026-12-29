"""Двор за окном: белые дома буквой «П», газон, дорожки, площадка. Вид с 4-го этажа, как в окнах на рендерах дизайнера. Настоящего вида нет, это заглушка до фотографий.
Рендерит панораму 180°×75° двумя слоями, как city.py: build/city/day.exr и night.exr, дальше city_post.py.
   python pipeline/yard.py WIDTH SPP day|night
Панорама смотрит на +x, левый край — +y. За спиной она отражается (shaders.js), поэтому дома у обоих краёв стоят поперёк шва и продолжают сами себя."""
import bpy, bmesh, math, random, sys, os, time
import numpy as np
from mathutils import Vector, Matrix, noise
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = ROOT + '/build/city'; os.makedirs(OUT, exist_ok=True)
W, SPP, MODE = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; LAT0, LAT1 = -50, 25; EYE = 11.8; NIGHT = MODE == 'night'
R = random.Random(23); N = np.random.default_rng(5); T0 = time.time(); pi = math.pi
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene


# ------------------------------------------------------------------ материалы
def mat(name, rgb, rough=.9, vary=0, scale=.4, emit=None, own=0, leafy=False, spec=.5):
    """vary — пятна шума, own — свечение цветом предмета (окна ночью)"""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']; L, Nn = nt.links.new, nt.nodes.new; p.inputs['Base Color'].default_value = (*rgb, 1); p.inputs['Roughness'].default_value = rough; p.inputs['Specular IOR Level'].default_value = spec
    if vary:
        g = Nn('ShaderNodeNewGeometry'); n1 = Nn('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = scale; n1.inputs['Detail'].default_value = 7; L(g.outputs['Position'], n1.inputs['Vector']); mx = Nn('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs[6].default_value = (*[c * (1 - vary) for c in rgb], 1); mx.inputs[7].default_value = (*[min(1, c * (1 + vary)) for c in rgb], 1); r = Nn('ShaderNodeMapRange'); r.inputs[1].default_value = .3; r.inputs[2].default_value = .7; L(n1.outputs[0], r.inputs[0]); L(r.outputs[0], mx.inputs[0]); L(mx.outputs[2], p.inputs['Base Color'])
    if leafy:                                       # лист: у каждого свой оттенок, на просвет светится
        g = Nn('ShaderNodeNewGeometry'); r = Nn('ShaderNodeValToRGB'); e = r.color_ramp.elements; e[0].color = (*[c * .55 for c in rgb], 1); e[1].color = (rgb[0] * 1.7, rgb[1] * 1.45, rgb[2] * 1.1, 1); L(g.outputs['Random Per Island'], r.inputs[0]); L(r.outputs[0], p.inputs['Base Color']); t = Nn('ShaderNodeBsdfTranslucent'); L(r.outputs[0], t.inputs[0]); a = Nn('ShaderNodeMixShader'); a.inputs[0].default_value = .35; L(p.outputs[0], a.inputs[1]); L(t.outputs[0], a.inputs[2]); L(a.outputs[0], nt.nodes['Material Output'].inputs[0])
    if emit and NIGHT: p.inputs['Emission Color'].default_value = (*emit[:3], 1); p.inputs['Emission Strength'].default_value = emit[3]
    if own and NIGHT: o = Nn('ShaderNodeObjectInfo'); L(o.outputs['Color'], p.inputs['Emission Color']); p.inputs['Emission Strength'].default_value = own
    return m


M = {k: mat(k, *a[:1], **a[1]) for k, a in {
    'white': ((.74, .725, .69), dict(vary=.05, scale=.25)), 'warm': ((.60, .55, .47), dict(vary=.05, scale=.25)), 'dark': ((.17, .165, .16), dict(vary=.06, scale=.3)), 'base': ((.36, .33, .30), dict(vary=.12, scale=.8)),
    'wood': ((.33, .20, .11), dict(rough=.7, vary=.25, scale=2.)), 'frame': ((.045, .047, .05), dict(rough=.45)), 'slab': ((.58, .57, .54), {}), 'glass': ((.035, .043, .05), dict(rough=.06, own=1.)), 'drape': ((.42, .39, .34), dict(rough=.25, own=2.)), 'roof': ((.22, .22, .215), {}),
    'lawn': ((.118, .148, .062), dict(rough=1, vary=.17, scale=.7, spec=.05)), 'walk': ((.43, .40, .36), dict(vary=.10, scale=1.4)), 'rubber': ((.36, .20, .14), dict(vary=.06)), 'sand': ((.50, .42, .30), dict(vary=.10, scale=2)), 'blue': ((.10, .17, .22), {}), 'soil': ((.10, .075, .05), dict(vary=.3, scale=3)),
    'leaf': ((.085, .140, .040), dict(rough=.6, leafy=True, spec=.3)), 'leaf2': ((.125, .150, .048), dict(rough=.6, leafy=True, spec=.3)), 'bark': ((.13, .10, .075), {}), 'steel': ((.35, .36, .37), dict(rough=.35)), 'lamp': ((.8, .8, .78), dict(emit=(1, .74, .44, 60)))}.items()}


class Mesh:
    def __init__(s): s.V, s.F, s.I, s.K = [], [], [], []

    def slot(s, k):
        if k not in s.K: s.K.append(k)
        return s.K.index(k)

    def quad(s, P, k): i = len(s.V); s.V += [tuple(p) for p in P]; s.F.append(tuple(range(i, i + len(P)))); s.I.append(s.slot(k))

    def box(s, a, b, k, skip=''):
        (x0, y0, z0), (x1, y1, z1) = a, b; Q = {'-z': [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], '+z': [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], '-y': [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], '+y': [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], '-x': [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], '+x': [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]}
        for q, P in Q.items():
            if q not in skip: s.quad(P, k)

    def rod(s, a, b, r0, r1, k, n=6):
        a, b = Vector(a), Vector(b); d = (b - a).normalized(); u = d.cross(Vector((0, 0, 1)) if abs(d.z) < .9 else Vector((1, 0, 0))).normalized(); v = d.cross(u); i = len(s.V)
        for p, r in ((a, r0), (b, r1)): s.V += [tuple(p + (u * math.cos(2 * pi * j / n) + v * math.sin(2 * pi * j / n)) * r) for j in range(n)]
        for j in range(n): s.F.append((i + j, i + (j + 1) % n, i + n + (j + 1) % n, i + n + j)); s.I.append(s.slot(k))

    def data(s, name):
        me = bpy.data.meshes.new(name); me.from_pydata(s.V, [], s.F); [me.materials.append(M[k]) for k in s.K]; me.polygons.foreach_set('material_index', s.I); me.update(); return me


def put(me, x, y, z=0, rot=0, s=1, name='o'): o = bpy.data.objects.new(name, me); o.location = (x, y, z); o.rotation_euler.z = rot; o.scale = (s, s, s) if not isinstance(s, tuple) else s; sc.collection.objects.link(o); return o


# ------------------------------------------------------------------ фасад из секций: x вдоль стены, наружу -y
CW, CH = 3.3, 3.1


def section(kind, wall, seed, h=CH):
    """одна секция стены с окном, рамой, шторами и балконом"""
    q = random.Random(seed); s = Mesh(); a, b, c, d = {'one': (.85, 2.45, .80, 2.55), 'two': (.45, 2.85, .80, 2.55), 'door': (.80, 2.50, .10, 2.55), 'slit': (1.25, 2.05, .80, 2.55), 'balcony': (.40, 2.90, .10, 2.55), 'loggia': (.0, 3.3, .0, 2.75), 'shop': (.25, 3.05, .35, 2.95), 'pent': (.20, 3.10, .10, 2.60)}[kind]; e = 1.25 if kind == 'loggia' else .20
    if h > CH: d = min(d + .3, h - .4)
    if a > 0: s.quad([(0, 0, 0), (a, 0, 0), (a, 0, h), (0, 0, h)], wall); s.quad([(b, 0, 0), (CW, 0, 0), (CW, 0, h), (b, 0, h)], wall)
    if c > 0: s.quad([(a, 0, 0), (b, 0, 0), (b, 0, c), (a, 0, c)], wall)
    s.quad([(a, 0, d), (b, 0, d), (b, 0, h), (a, 0, h)], wall); inn = 'wood' if kind == 'loggia' else wall
    s.quad([(a, 0, c), (a, e, c), (a, e, d), (a, 0, d)], inn); s.quad([(b, e, c), (b, 0, c), (b, 0, d), (b, e, d)], inn); s.quad([(a, 0, d), (a, e, d), (b, e, d), (b, 0, d)], inn); s.quad([(a, e, c), (a, 0, c), (b, 0, c), (b, e, c)], 'slab')
    if kind == 'loggia': s.quad([(a, e, c), (b, e, c), (b, e, d), (a, e, d)], 'wood'); a, b, c, d = .5, 2.8, .05, 2.5; e -= .03
    g = e - .02; s.quad([(a, g, c), (b, g, c), (b, g, d), (a, g, d)], 'glass'); f = .06          # стекло и рама
    for x0, x1, z0, z1 in ((a, b, c, c + f), (a, b, d - f, d), (a, a + f, c, d), (b - f, b, c, d)): s.box((x0, g - .05, z0), (x1, g, z1), 'frame', '+y')
    n = 1 if b - a < 1 else 2 if b - a < 2 else 3
    for j in range(1, n): x = a + (b - a) * j / n; s.box((x - .035, g - .05, c), (x + .035, g, d), 'frame', '+y-z+z')
    if kind in ('one', 'two', 'shop'): s.box((a, g - .045, d - .55), (b, g, d - .50), 'frame', '+y-x+x')
    if q.random() < .72:                                   # штора закрывает часть стекла
        w = (b - a) * q.uniform(.14, .42)
        for x0, x1 in ((a + f, a + f + w), (b - f - w * q.uniform(.4, 1.1), b - f)): s.quad([(x0, g - .004, c + f), (x1, g - .004, c + f), (x1, g - .004, d - f), (x0, g - .004, d - f)], 'drape')
    if q.random() < .22: s.quad([(a + f, g - .006, d - f - (d - c) * q.uniform(.25, .7)), (b - f, g - .006, d - f - (d - c) * .5), (b - f, g - .006, d - f), (a + f, g - .006, d - f)], 'drape')
    if c > .3: s.box((a - .05, -.05, c - .04), (b + .05, .05, c), 'slab', '+y')
    y0, y1, u, v = (-1.15, 0, .12, CW - .12) if kind == 'balcony' else (0, 0, .0, CW) if kind == 'loggia' else (-.10, 0, a - .05, b + .05)
    if kind in ('balcony', 'loggia', 'door', 'pent'):      # ограждение прутьями
        if kind == 'balcony': s.box((u, y0, -.09), (v, 0, .06), 'slab', '+y')
        z = 1.08; s.box((u, y0, z), (v, y0 + .05, z + .04), 'frame'); s.box((u, y0 + .01, .12), (v, y0 + .04, .15), 'frame')
        for j in range(round((v - u) / .125) + 1): x = u + j * .125; s.box((x, y0 + .018, .12), (x + .016, y0 + .034, z), 'frame', '-z+z')
        if kind == 'balcony':
            for x in (u, v - .04): s.box((x, y0, z), (x + .04, 0, z + .04), 'frame'); [s.box((x + .01, y0 + j * .125, .06), (x + .026, y0 + j * .125 + .016, z), 'frame', '-z+z') for j in range(9)]
            if q.random() < .4: s.box((q.uniform(.4, 1.6), -.85, .06), (q.uniform(1.8, 2.7), -.35, q.uniform(.5, .95)), q.choice(('wood', 'drape', 'frame')))
    if kind == 'slit' and q.random() < .5: s.box((.2, -.32, 1.3), (.95, 0, 1.85), 'slab', '+y')        # кондиционер
    return s.data(f'{kind}.{wall}.{seed}')


LIB = {}


def lit():
    k = R.random()
    if k > .40: return (0, 0, 0, 1)
    c = (1, .60, .27) if k < .27 else (1, .79, .54) if k < .36 else (.75, .88, 1.); e = .4 + R.random() ** 2 * 2.2; return (*[v * e for v in c], 1)


def facade(x, y, rot, cols, floors, seed):
    """стена из секций от точки (x, y) вдоль rot; наружу — вправо от направления"""
    q = random.Random(seed); pat = []; c, s = math.cos(rot), math.sin(rot)
    while len(pat) < cols: pat += q.choice((['one', 'balcony', 'two', 'balcony', 'one'], ['two', 'door', 'slit', 'door', 'two'], ['one', 'loggia', 'loggia', 'one'], ['two', 'balcony', 'balcony', 'two'], ['door', 'one', 'one', 'door']))
    skin = [q.choice(('white', 'white', 'white', 'warm')) for _ in range(cols // 9 + 1)]; H0 = 3.7

    def one(kind, wall, i, z, back=0, h=CH): v = q.randrange(5); k = (kind, wall, v, h); LIB.setdefault(k, None); LIB[k] = LIB[k] or section(kind, wall, v * 7 + len(kind), h); o = put(LIB[k], x + c * i * CW - s * back, y + s * i * CW + c * back, z, rot); o.color = lit()
    for i in range(cols):
        one('shop' if q.random() < .7 else 'door', 'base', i, .3, h=H0)
        for f in range(floors): one(pat[i], skin[i // 9], i, .3 + H0 + f * CH)
        one('pent' if i % 5 else 'two', 'dark', i, .3 + H0 + floors * CH + .25, 1.7)
    top = .3 + H0 + floors * CH; L = cols * CW; m = Mesh(); D = 14
    m.box((0, .28, 0), (L, D, top - .02), 'white', '-y-z'); m.box((-.12, -.14, top - .02), (L + .12, 2.2, top + .22), 'slab'); m.box((0, 1.98, top), (L, D - 1.7, top + .25 + CH), 'dark', '-y-z'); m.box((-.1, 1.5, top + .25 + CH), (L + .1, D - 1.5, top + .55 + CH), 'slab'); m.box((0, -.10, .3 + H0 - .12), (L, .0, .3 + H0 + .10), 'slab', '+y'); m.box((0, -.6, 0), (L, .3, .3), 'base', '+y-z')
    for k in range(cols // 9 + 1): u = min(L - 6, 3 + k * 9 * CW + q.uniform(0, 9)); m.box((u, 5, top + CH), (u + 4.2, 8.4, top + CH + 2.9), 'white', '-z')
    for k in range(cols // 9): u = (k * 9 + 4) * CW; m.box((u - .3, -1.9, 3.1), (u + CW + .3, 0, 3.32), 'frame', '+y')       # козырьки подъездов
    put(m.data('body'), x, y, 0, rot)


F = 5
facade(118, 79.2, -pi / 2, 48, F, 3)                          # напротив: фасад к нам
facade(-49.5, 66, 0, 46, F, 8)                                # крыло слева, наружу -y
facade(102.3, -66, pi, 46, F, 14)                             # крыло справа, наружу +y

# ------------------------------------------------------------------ дома за двором: простые коробки с сеткой окон
P, G = 48, 16


def grid(base, wide):
    n = P * G; col = np.ones((n, n, 4), np.float32); col[..., :3] = base; em = np.zeros((n, n, 4), np.float32); em[..., 3] = 1
    for j in range(G):
        for i in range(G):
            a, b = (.12, .88) if wide else (.24, .76) if i % 3 else (.10, .90); xa, xb, ya, yb = int((i + a) * P), int((i + b) * P), int((j + .20) * P), int((j + .74) * P); g = .05 + N.random() * .05; col[ya:yb, xa:xb, :3] = (g, g * 1.1, g * 1.2); col[ya:yb, (xa + xb) // 2, :3] = .5
            if N.random() < .6: t = np.array([.36, .34, .30]) * (.6 + .6 * N.random()); w = int((xb - xa) * (.15 + .25 * N.random())); col[ya:yb, xa:xa + w, :3] = t; col[ya:yb, xb - w:xb, :3] = t
            if N.random() < .33: em[ya:yb, xa:xb, :3] = np.array([1, .62, .30] if N.random() < .7 else [1, .80, .56]) * (.4 + 2.2 * N.random() ** 2)
    return col, em


def image(name, a): h, w = a.shape[:2]; im = bpy.data.images.new(name, w, h, float_buffer=True, is_data=True); im.pixels.foreach_set(a[::-1].ravel()); im.update(); im.pack(); return im


TW = []
for i, (b, w) in enumerate((((.66, .63, .57), 0), ((.70, .69, .66), 1), ((.44, .34, .27), 0), ((.50, .50, .49), 1))):
    c, e = grid(b, w); q = mat(f'tower{i}', b); nt = q.node_tree; p = nt.nodes['Principled BSDF']; uv = nt.nodes.new('ShaderNodeUVMap')
    for im, sock in ((image(f'c{i}', c), 'Base Color'), (image(f'e{i}', e), 'Emission Color')): t = nt.nodes.new('ShaderNodeTexImage'); t.image = im; nt.links.new(uv.outputs[0], t.inputs[0]); nt.links.new(t.outputs[0], p.inputs[sock])
    p.inputs['Emission Strength'].default_value = 1 if NIGHT else 0; TW.append(q)


def tower(x, y, w, d, h, k, rot):
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UV'); c = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]; V = [bm.verts.new((*p, z)) for z in (0, h) for p in c]; u = R.randrange(16) * 3
    for i in range(4):
        j = (i + 1) % 4; L = math.dist(c[i], c[j]); f = bm.faces.new((V[i], V[j], V[4 + j], V[4 + i]))
        for l, q in zip(f.loops, ((u, 0), (u + L, 0), (u + L, h), (u, h))): l[uv].uv = (q[0] / (3 * G), q[1] / (3 * G))
        u += L
    bm.faces.new(V[4:]).material_index = 1; me = bpy.data.meshes.new('tower'); bm.to_mesh(me); bm.free(); me.materials.append(TW[k]); me.materials.append(M['roof']); put(me, x, y, 0, rot)


occ = []
for _ in range(420):
    a = R.uniform(-1.62, 1.62); r = 230 + 1500 * R.random() ** 1.3; x, y = math.cos(a) * r, math.sin(a) * r; w, d, h = R.choice(((48, 15, 27), (60, 15, 27), (36, 15, 30), (24, 21, 36), (24, 24, 48), (72, 15, 27), (27, 21, 33), (54, 15, 24))); q = max(w, d) * .62
    if (x < 160 and abs(y) < 105) or any((x - u) ** 2 + (y - v) ** 2 < (q + e) ** 2 for u, v, e in occ): continue
    occ.append((x, y, q)); tower(x, y, w, d, h, R.randrange(4), R.choice((0, pi / 2)) + .12)

# ------------------------------------------------------------------ двор
g = Mesh(); g.quad([(-900, -1500, -.02), (1700, -1500, -.02), (1700, 1500, -.02), (-900, 1500, -.02)], 'lawn')


def ring(cx, cy, rx, ry, w, z, k, a0=0, a1=2 * pi, n=96):
    for i in range(n): t0, t1 = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n; g.quad([(cx + (rx + u) * math.cos(t), cy + (ry + u) * math.sin(t), z) for t, u in ((t0, -w / 2), (t0, w / 2), (t1, w / 2), (t1, -w / 2))], k)


def disc(cx, cy, rx, ry, z, k, p=3.2, n=72): g.quad([(cx + rx * math.copysign(abs(math.cos(t)) ** (2 / p), math.cos(t)), cy + ry * math.copysign(abs(math.sin(t)) ** (2 / p), math.sin(t)), z) for t in (2 * pi * i / n for i in range(n))], k)


def strip(x0, y0, x1, y1, w, z, k): d = Vector((x1 - x0, y1 - y0)).normalized(); u = Vector((-d.y, d.x)) * w / 2; g.quad([(x0 - u.x, y0 - u.y, z), (x1 - u.x, y1 - u.y, z), (x1 + u.x, y1 + u.y, z), (x0 + u.x, y0 + u.y, z)], k)


C = (62, 0); RX, RY = 36, 41; ring(*C, RX, RY, 3.2, .02, 'walk'); ring(*C, RX, RY, 3.7, .012, 'slab')
for y in (-1, 1): strip(-60, y * 61.5, 112, y * 61.5, 4.4, .016, 'walk'); strip(40, y * 34, 34, y * 60, 2.4, .017, 'walk'); strip(86, y * 31, 92, y * 60, 2.4, .017, 'walk')
strip(112, -64, 112, 64, 4.8, .015, 'walk'); strip(97, 0, 112, 0, 3, .017, 'walk'); strip(6.5, -64, 6.5, 64, 5, .015, 'walk'); strip(8, 0, 27, 0, 2.6, .017, 'walk')
disc(60, -13, 13.5, 10.5, .03, 'rubber'); disc(56.5, -15, 5, 4.2, .036, 'sand', 2.6); disc(66, -9, 3.4, 3, .037, 'blue', 2.2); disc(66, 17, 9.5, 8.5, .03, 'walk', 2.6); ring(66, 17, 9.9, 8.9, .5, .025, 'slab'); disc(66, 17, 4.2, 3.8, .035, 'soil', 2.2); disc(38, 12, 5.4, 5, .03, 'walk', 2.8)
put(g.data('ground'), 0, 0)


def obj(x, y, rot, f): s = Mesh(); f(s); put(s.data('p'), x, y, 0, rot)


def hut(s):                                        # беседка
    for x in (-1.9, 1.9):
        for y in (-1.9, 1.9): s.box((x - .08, y - .08, 0), (x + .08, y + .08, 2.6), 'wood')
    for y in (-2.3, 2.3): s.quad([(-2.6, y, 2.45), (2.6, y, 2.45), (0, 0, 3.7)], 'wood')
    s.quad([(-2.6, 2.3, 2.45), (-2.6, -2.3, 2.45), (0, 0, 3.7)], 'wood'); s.quad([(2.6, -2.3, 2.45), (2.6, 2.3, 2.45), (0, 0, 3.7)], 'wood')
    for i in range(16): s.box((-1.9, -1.9 + .24 * i, .42), (-1.5, -1.9 + .24 * i + .2, .47), 'wood'); s.box((-1.86, -1.9 + .24 * i, .5), (-1.82, -1.9 + .24 * i + .16, 1.0), 'wood')
    s.box((-.6, -.6, .7), (.6, .6, .76), 'wood'); s.box((-.06, -.06, 0), (.06, .06, .7), 'frame')


def bench(s): [s.box((-.9, -.24 + i * .12, .42), (.9, -.14 + i * .12, .46), 'wood') for i in range(4)]; [s.box((-.9, .26, .56 + i * .13), (.9, .30, .66 + i * .13), 'wood') for i in range(3)]; [s.box((x - .03, -.22, 0), (x + .03, .30, .42), 'frame') for x in (-.7, .7)]


def slide(s):
    for x in (-.8, .8):
        for y in (-.8, .8): s.box((x - .07, y - .07, 0), (x + .07, y + .07, 3.0), 'wood')
    s.box((-.9, -.9, 1.45), (.9, .9, 1.53), 'wood'); s.quad([(-1.1, -1.1, 2.9), (1.1, -1.1, 2.9), (1.1, 0, 3.7), (-1.1, 0, 3.7)], 'blue'); s.quad([(-1.1, 0, 3.7), (1.1, 0, 3.7), (1.1, 1.1, 2.9), (-1.1, 1.1, 2.9)], 'blue'); s.quad([(-.35, -.9, 1.5), (-.35, -3.6, .25), (.35, -3.6, .25), (.35, -.9, 1.5)], 'steel'); [s.box((x, -.9, 1.5), (x + .04, .9, 2.3), 'wood') for x in (-.9, .86)]; [s.rod((-.8, .9 + i * .16, 1.35 - i * .27), (.8, .9 + i * .16, 1.35 - i * .27), .03, .03, 'wood') for i in range(5)]


def swing(s):
    for x in (-2, 2): s.rod((x, -1.1, 0), (x, 0, 2.5), .05, .05, 'wood'); s.rod((x, 1.1, 0), (x, 0, 2.5), .05, .05, 'wood')
    s.rod((-2.1, 0, 2.5), (2.1, 0, 2.5), .06, .06, 'wood')
    for x in (-.95, .95): s.box((x - .24, -.11, .5), (x + .24, .11, .54), 'frame'); [s.rod((x + u, 0, .52), (x + u, 0, 2.5), .008, .008, 'steel', 4) for u in (-.22, .22)]


def frame(s): P_ = [(1.7 * math.cos(k * pi / 3), 1.7 * math.sin(k * pi / 3), 0) for k in range(6)]; Q = [(p[0] * .72, p[1] * .72, 1.35) for p in P_]; [(s.rod(P_[k], Q[k], .03, .03, 'steel'), s.rod(Q[k], Q[(k + 1) % 6], .03, .03, 'steel'), s.rod(Q[k], (0, 0, 2.1), .03, .03, 'steel'), s.rod(P_[k], Q[(k + 1) % 6], .025, .025, 'steel')) for k in range(6)]


obj(38, 12, .2, hut); obj(63, -17, 2.2, slide); obj(53.5, -7.5, .3, swing); obj(66, -9, 0, frame)
for k in range(14): t = 2 * pi * (k + .5) / 14; obj(C[0] + (RX - 2.6) * math.cos(t), C[1] + (RY - 2.6) * math.sin(t), t + pi / 2, bench) if k % 2 else None
for k in range(6): t = 2 * pi * k / 6 + .3; obj(66 + 7.4 * math.cos(t), 17 + 6.6 * math.sin(t), t - pi / 2, bench)


def post(s, h=4.0): s.rod((0, 0, 0), (0, 0, h), .05, .04, 'frame', 8); s.box((-.22, -.22, h), (.22, .22, h + .05), 'frame'); s.box((-.17, -.17, h - .10), (.17, .17, h - .005), 'lamp')


PO = [(C[0] + (RX + 2.4) * math.cos(2 * pi * k / 14), C[1] + (RY + 2.4) * math.sin(2 * pi * k / 14)) for k in range(14)] + [(x, y * 58.6) for y in (-1, 1) for x in range(-40, 112, 19)] + [(109, y) for y in range(-54, 60, 18)] + [(10, y) for y in range(-52, 60, 21)]
for x, y in PO:
    obj(x, y, 0, post)
    if NIGHT: l = bpy.data.lights.new('p', 'POINT'); l.energy = 420; l.color = (1, .72, .42); l.shadow_soft_size = .15; put(l, x, y, 3.7)


# ------------------------------------------------------------------ зелень: ветки и отдельные листья
def tree(seed, h, leaf, dens=1.):
    q = random.Random(seed); s = Mesh(); tips = []

    def grow(p, d, r, L, k):
        e = p + d * L; s.rod(p, e, r, r * .68, 'bark', 6 if k < 2 else 4)
        if k >= 2: tips.append((e, k)); tips.append((p + d * L * .55, k))
        if k == 4: return
        for _ in range(3 if k else 4): a = Vector((q.gauss(0, 1), q.gauss(0, 1), q.gauss(.25, .5))).normalized(); grow(p + d * L * q.uniform(.62, 1), (d * (.75 if k else .95) + a * .72).normalized(), r * .60, L * q.uniform(.60, .80), k + 1)
    grow(Vector((0, 0, 0)), Vector((q.uniform(-.05, .05), q.uniform(-.05, .05), 1)).normalized(), .035 * h ** .6 * .9, h * .34, 0); top = max(t.z for t, _ in tips); z = h / top
    for i, v in enumerate(s.V): s.V[i] = tuple(c * z for c in v)
    for t, k in tips:
        t = t * z
        for _ in range(int(dens * 38)):
            c = t + Vector((q.gauss(0, 1), q.gauss(0, 1), q.gauss(0, .8))) * .27 * z; n = Vector((q.gauss(0, 1), q.gauss(0, 1), q.gauss(.7, 1))).normalized(); u = n.cross(Vector((q.random(), q.random(), .1))).normalized(); w = n.cross(u); a, b = q.uniform(.055, .085), q.uniform(.032, .048); s.quad([c - u * a, c - w * b, c + u * a, c + w * b], leaf)
    return s.data(f'tree{seed}')


def hedge(seed, L=2.0, w=.8, h=.95):
    q = random.Random(seed); s = Mesh(); s.box((-L / 2, -w / 2 + .08, 0), (L / 2, w / 2 - .08, h - .10), 'soil', '-z')
    for _ in range(2600):
        x, y, z = q.uniform(-L / 2, L / 2), q.uniform(-w / 2, w / 2), q.uniform(.05, h); k = q.randrange(5); y = (math.copysign(w / 2 - abs(q.gauss(0, .05)), y)) if k < 3 else y; z = h - abs(q.gauss(0, .05)) if k >= 3 else z
        n = Vector((q.gauss(0, 1), q.gauss(0, 1), q.gauss(.4, 1))).normalized(); u = n.cross(Vector((q.random(), .3, q.random()))).normalized(); v = n.cross(u); a, b = q.uniform(.035, .055), q.uniform(.022, .032); c = Vector((x, y, z)); s.quad([c - u * a, c - v * b, c + u * a, c + v * b], 'leaf')
    return s.data(f'hedge{seed}')


def bush(seed, r=.8, h=1.0):
    q = random.Random(seed); s = Mesh()
    for _ in range(1500):
        n = Vector((q.gauss(0, 1), q.gauss(0, 1), abs(q.gauss(0, 1)))).normalized(); k = (.72 + .28 * noise.noise(n * 2.6 + Vector((seed * 5, 0, 0)))) * q.uniform(.86, 1.04); c = Vector((n.x * r * k, n.y * r * k, n.z * h * k + .04)); n = (n + Vector((q.gauss(0, .5), q.gauss(0, .5), q.gauss(0, .5)))).normalized(); u = n.cross(Vector((q.random(), .3, q.random()))).normalized(); v = n.cross(u); a, b = q.uniform(.045, .07), q.uniform(.026, .04); s.quad([c - u * a, c - v * b, c + u * a, c + v * b], 'leaf2' if seed % 2 else 'leaf')
    return s.data(f'bush{seed}')


TR = [tree(40 + k, 5.0, 'leaf2' if k % 3 == 2 else 'leaf') for k in range(6)]; HG = [hedge(k) for k in range(3)]; BU = [bush(k) for k in range(4)]; pos = []


def clear(x, y):                                    # не на дорожке и не на площадке
    e = math.hypot((x - C[0]) / RX, (y - C[1]) / RY)
    return abs(e - 1) * min(RX, RY) > 3.2 and not (abs(x - 60) < 15.5 and abs(y + 13) < 12.5) and not (abs(x - 66) < 11.5 and abs(y - 17) < 10.5) and not (abs(x - 38) < 6.5 and abs(y - 12) < 6.2) and abs(abs(y) - 61.5) > 3.6 and x > 11.5 and x < 108 and abs(y) < 63 and not (abs(y) < 2.8 and (x < 28 or x > 96)) and not (30 < x < 44 and 33 < abs(y) < 60 and abs(x - 37) < 3) and not (abs(x - 89) < 4 and abs(y) > 30)


for _ in range(5000):
    x, y = R.uniform(11, 108), R.uniform(-59, 59); den = noise.noise(Vector((x * .045, y * .045, 7))) * .5 + .5
    if len(pos) >= 105 or not clear(x, y) or R.random() > den ** 1.6 * 1.5 or any((x - a) ** 2 + (y - b) ** 2 < 14 for a, b in pos): continue
    if x < 22 and abs(y) < 14: continue                                    # прямо под окнами только газон
    pos.append((x, y)); put(TR[R.randrange(6)], x, y, 0, R.uniform(0, 6.28), R.uniform(.72, 1.32))
for _ in range(420):                                                       # деревья за домами
    a = R.uniform(-1.6, 1.6); r = R.uniform(150, 420); x, y = math.cos(a) * r, math.sin(a) * r
    if not (x < 140 and abs(y) < 88): put(TR[R.randrange(6)], x, y, 0, R.uniform(0, 6.28), R.uniform(1.2, 2.6))
for y in (-1, 1):
    for x in range(-44, 104, 2): put(HG[R.randrange(3)], x, y * 64.3, 0, R.choice((0, pi))) if R.random() < .8 else None
for y in range(-60, 62, 2): put(HG[R.randrange(3)], 115.2, y, 0, pi / 2) if R.random() < .8 else None
for k in range(110): t = 2 * pi * k / 110; x, y = C[0] + (RX - 2.45) * math.cos(t), C[1] + (RY - 2.45) * math.sin(t); put(HG[k % 3], x, y, 0, t + pi / 2, (1.12, .8, .55)) if noise.noise(Vector((k * .13, 0, 2))) > .05 else None
for _ in range(70):                                                        # кусты группами по три-пять
    x, y = R.uniform(14, 106), R.uniform(-57, 57)
    for _ in range(R.randrange(3, 6)):
        u, v = x + R.gauss(0, 1.1), y + R.gauss(0, 1.1)
        if clear(u, v): put(BU[R.randrange(4)], u, v, 0, R.uniform(0, 6.2), R.uniform(.6, 1.25))

# ------------------------------------------------------------------ небо, камера
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes['Background']
if not NIGHT:                                       # солнце сбоку: рельеф фасада напротив читается, и правое крыло в свету
    sun = Vector((-.55, .62, .60)).normalized(); sky = w.node_tree.nodes.new('ShaderNodeTexSky'); sky.sky_type = 'MULTIPLE_SCATTERING'; sky.sun_disc = False; sky.sun_elevation = math.asin(sun.z); sky.sun_rotation = math.atan2(sun.x, sun.y); w.node_tree.links.new(sky.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = 1.7      # дымка: тени мягче, чем под чистым небом
    s = bpy.data.lights.new('s', 'SUN'); s.energy = 700 * .75; s.color = (1, .93, .82); s.angle = math.radians(1); so = put(s, 0, 0); so.rotation_euler = sun.to_track_quat('Z', 'Y').to_euler()
else: bg.inputs[0].default_value = (.02, .03, .06, 1); bg.inputs[1].default_value = .04
c = bpy.data.cameras.new('c'); co = put(c, 0, 0, EYE); sc.camera = co; co.rotation_euler = (pi / 2, 0, -pi / 2); c.type = 'PANO'
tgt = c if hasattr(c, 'panorama_type') else c.cycles; tgt.panorama_type = 'EQUIRECTANGULAR'; tgt.latitude_min = math.radians(LAT0); tgt.latitude_max = math.radians(LAT1); tgt.longitude_min = -pi / 2; tgt.longitude_max = pi / 2; c.clip_end = 9000
sc.render.engine = 'CYCLES'; q = sc.cycles; q.device = 'CPU'; q.samples = SPP; q.use_adaptive_sampling = True; q.adaptive_threshold = .03; q.use_denoising = False; q.max_bounces = 4; q.sample_clamp_indirect = 4; q.sample_clamp_direct = 0; q.caustics_reflective = False; q.use_light_tree = True; q.pixel_filter_type = 'BLACKMAN_HARRIS'
if os.environ.get('THREADS'): sc.render.threads_mode = 'FIXED'; sc.render.threads = int(os.environ['THREADS'])
sc.render.film_transparent = True; sc.render.resolution_x = W; sc.render.resolution_y = round(W * (LAT1 - LAT0) / 180); vl = sc.view_layers[0]; vl.use_pass_z = True; vl.cycles.denoising_store_passes = True
im = sc.render.image_settings; im.media_type = 'MULTI_LAYER_IMAGE' if hasattr(im, 'media_type') else None; im.file_format = 'OPEN_EXR_MULTILAYER'; im.color_depth = '32'; sc.render.filepath = os.environ.get('YARD_OUT', OUT) + f'/{MODE}.exr'
print('ДВОР', len(sc.objects), 'предметов, деревьев', len(pos), f'{time.time() - T0:.0f} с', flush=True); bpy.ops.render.render(write_still=True); print('ДВОР', MODE, f'{time.time() - T0:.0f} с', flush=True)
