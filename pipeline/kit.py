"""Мини-набор для сборки мебели и отделки в Blender. Всё в метрах, сразу в мировых координатах."""
import bpy, bmesh, math, json, os, random, zlib
from mathutils import Vector, Matrix

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEX = os.environ.get('KV_TEX', ROOT + '/build/tex')
REG = json.load(open(ROOT + '/data/materials.json'))
rnd = random.Random(1)


def lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]


def kelvin(k):
    """цвет чёрного тела, нормированный по максимуму (linear)"""
    t = k / 100
    r = 255 if t <= 66 else 329.7 * (t - 60) ** -.1332
    g = 99.47 * math.log(t) - 161.12 if t <= 66 else 288.12 * (t - 60) ** -.0755
    b = 255 if t >= 66 else (0 if t <= 19 else 138.52 * math.log(t - 10) - 305.04)
    c = [min(max(x, 0), 255) / 255 for x in (r, g, b)]
    c = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
    m = max(c)
    return [x / m for x in c]


# ------------------------------------------------------------------ материалы

def img(path, data=False):
    im = bpy.data.images.load(path, check_existing=True)
    im.colorspace_settings.name = 'Non-Color' if data else 'sRGB'
    return im


def material(key):
    m = bpy.data.materials.get(key)
    if m: return m
    r = REG[key]
    m = bpy.data.materials.new(key); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    out = N('ShaderNodeOutputMaterial')
    col = [c * r.get('gain', 1) for c in lin(r.get('color', '#ffffff'))] + [1]          # gain — осветлить текстуру сильнее белого
    if 'emit' in r:
        e = N('ShaderNodeEmission'); e.inputs[0].default_value = kelvin(r['kelvin']) + [1]; e.inputs[1].default_value = r['emit']
        e.name = 'emit'; L(e.outputs[0], out.inputs[0]); return m
    if r.get('glass'):
        t = N('ShaderNodeBsdfTransparent'); g = N('ShaderNodeBsdfGlossy'); g.inputs['Roughness'].default_value = r['rough']
        f = N('ShaderNodeFresnel'); mx = N('ShaderNodeMixShader')
        ge = N('ShaderNodeNewGeometry'); io = N('ShaderNodeMapRange'); io.inputs[3].default_value = 1.45; io.inputs[4].default_value = 1 / 1.45; L(ge.outputs['Backfacing'], io.inputs[0]); L(io.outputs[0], f.inputs[0])   # изнанка узла Френеля инвертирует IOR
        t.inputs[0].default_value = [c ** .35 for c in col[:3]] + [1]
        L(f.outputs[0], mx.inputs[0]); L(t.outputs[0], mx.inputs[1]); L(g.outputs[0], mx.inputs[2]); L(mx.outputs[0], out.inputs[0]); return m
    if r.get('sheer'):
        t = N('ShaderNodeBsdfTransparent'); d = N('ShaderNodeBsdfDiffuse'); tr = N('ShaderNodeBsdfTranslucent')
        d.inputs[0].default_value = col; tr.inputs[0].default_value = col
        a = N('ShaderNodeMixShader'); a.inputs[0].default_value = .55; L(d.outputs[0], a.inputs[1]); L(tr.outputs[0], a.inputs[2])
        b = N('ShaderNodeMixShader'); L(t.outputs[0], b.inputs[1]); L(a.outputs[0], b.inputs[2])
        def mt(op, x, y): n = N('ShaderNodeMath'); n.operation = op; [L(v, n.inputs[i]) if hasattr(v, 'node') else setattr(n.inputs[i], 'default_value', v) for i, v in enumerate((x, y))]; return n.outputs[0]
        lw = N('ShaderNodeLayerWeight'); lw.inputs[0].default_value = .5; nv = mt('MAXIMUM', mt('SUBTRACT', 1, lw.outputs['Facing']), .12); L(mt('SUBTRACT', 1, mt('POWER', 1 - float(r['sheer']), mt('DIVIDE', 1, nv))), b.inputs[0])          # наискось ткань плотнее, та же формула в шейдере
        L(b.outputs[0], out.inputs[0]); return m
    p = N('ShaderNodeBsdfPrincipled'); L(p.outputs[0], out.inputs[0])
    p.inputs['Base Color'].default_value = col
    p.inputs['Metallic'].default_value = r.get('metal', 0); p.inputs['Roughness'].default_value = r.get('rough', .6)
    if r.get('tex'):
        uv = N('ShaderNodeUVMap'); uv.uv_map = 'UVMap'; mp = N('ShaderNodeMapping'); s = 1 / r['tile']; mp.inputs['Scale'].default_value = (s, s, s)
        L(uv.outputs[0], mp.inputs[0]); base = f"{TEX}/{r['tex']}"
        c = N('ShaderNodeTexImage'); c.image = img(base + '.color.png'); L(mp.outputs[0], c.inputs[0]); src = c.outputs[0]
        if r.get('flat'):
            mx = N('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs[0].default_value = r['flat']; L(src, mx.inputs[6]); mx.inputs[7].default_value = (1, 1, 1, 1); src = mx.outputs[2]
        if r.get('color'):
            mx = N('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1; L(src, mx.inputs[6]); mx.inputs[7].default_value = col; src = mx.outputs[2]
        L(src, p.inputs['Base Color'])
        if os.path.exists(base + '.rough.png') and 'rough' not in r:
            g = N('ShaderNodeTexImage'); g.image = img(base + '.rough.png', True); L(mp.outputs[0], g.inputs[0]); L(g.outputs[0], p.inputs['Roughness'])
        if os.path.exists(base + '.normal.png'):
            n = N('ShaderNodeTexImage'); n.image = img(base + '.normal.png', True); n.name = 'normal'; L(mp.outputs[0], n.inputs[0])
            nm = N('ShaderNodeNormalMap'); nm.name = 'nmap'; nm.uv_map = 'UVMap'; L(n.outputs[0], nm.inputs[1]); L(nm.outputs[0], p.inputs['Normal'])
    return m


def hem(me):
    """кромка утолщённой ткани: Solidify даёт ей развёртку нулевой ширины, и рисунок тянется полосами. Раскладываем каждый такой треугольник в натуральную величину"""
    import numpy as np
    L = me.uv_layers['UVMap'].data; uv = np.empty(len(me.loops) * 2, np.float32); L.foreach_get('uv', uv); uv = uv.reshape(-1, 2); new = uv.copy(); mid = uv.mean(0); n = 0
    for p in me.polygons:
        if len(p.loop_indices) != 3: continue
        l = list(p.loop_indices); u = uv[l]; P = [np.array(me.vertices[v].co) for v in p.vertices]; a2 = abs((u[1][0] - u[0][0]) * (u[2][1] - u[0][1]) - (u[1][1] - u[0][1]) * (u[2][0] - u[0][0]))
        if a2 > .6 * p.area: continue      # a2 вдвое больше площади треугольника в развёртке
        a = max(range(3), key=lambda i: np.linalg.norm(P[i] - P[(i + 1) % 3])); b, c = (a + 1) % 3, (a + 2) % 3; d = u[b] - u[a]; m = np.linalg.norm(d); ax = P[b] - P[a]; w = np.linalg.norm(ax)
        if m < 1e-6 or w < 1e-6: continue
        d, ax = d / m, ax / w; t = np.array([-d[1], d[0]]); t = t if t @ (u[a] - mid) >= 0 else -t; q = P[c] - P[a]; s = float(q @ ax); h = float(np.linalg.norm(q - ax * s)); new[l[b]] = u[a] + d * w; new[l[c]] = u[a] + d * s + t * h; n += 1
    L.foreach_set('uv', new.astype(np.float32).ravel()); return n


# ------------------------------------------------------------------ объект-накопитель

def seed(o, n):
    """постоянное зерно: из данных, а без него из имени (hash() строки в Python меняется от запуска к запуску)"""
    return o.get('seed', zlib.crc32(o['id'].encode()) % n)


class Obj:
    """копит детали в один bmesh; M — матрица локальных координат детали в мир"""
    all = []

    def __init__(s, oid, room, name='', kind='item', M=None, **props):
        s.id, s.room, s.name, s.kind, s.props = oid, room, name, kind, props
        s.bm = bmesh.new(); s.uv = s.bm.loops.layers.uv.new('UVMap'); s.mats = []; s.M = M or Matrix.Identity(4)
        Obj.all.append(s)

    def slot(s, mat):
        if mat not in s.mats: s.mats.append(mat)
        return s.mats.index(mat)

    def absorb(s, bm, mat, M=None, smooth=True, uvf=None):
        """влить временный bmesh; uvf(face, loop) -> (u, v) в метрах"""
        M = s.M @ M if M else s.M
        flip = M.to_3x3().determinant() < 0
        uv = bm.loops.layers.uv.verify()
        if uvf:
            for f in bm.faces:
                for l in f.loops: l[uv].uv = uvf(f, l)
        for f in bm.faces: f.smooth = smooth
        bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
        if flip: bmesh.ops.reverse_faces(bm, faces=bm.faces)
        i = s.slot(mat)
        vm = {}
        for v in bm.verts: vm[v] = s.bm.verts.new(v.co)
        for f in bm.faces:
            try: nf = s.bm.faces.new([vm[v] for v in f.verts])
            except ValueError: continue
            nf.material_index = i; nf.smooth = f.smooth
            for a, b in zip(nf.loops, f.loops): a[s.uv].uv = b[uv].uv
        bm.free()

    # --- проекция «коробкой»: u вдоль волокна
    @staticmethod
    def boxuv(grain=None, off=(0, 0)):
        ax = {'x': 0, 'y': 1, 'z': 2}
        g = ax.get(grain)

        def f(face, loop):
            n = face.normal; k = max(range(3), key=lambda i: abs(n[i])); t = [i for i in range(3) if i != k]
            if g is not None and g in t: a, b = g, [i for i in t if i != g][0]
            else: a, b = (t[0], t[1])
            c = loop.vert.co
            return c[a] + off[0], c[b] + off[1]
        return f

    def veneer(s, lo, hi, grain, key):
        """сдвиг развёртки: деталь целиком внутри одного листа шпона (0.6 м), ряд с общим key — один распил"""
        g = 'xyz'.index(grain); c = [i for i in range(3) if i != g]; c = max(c, key=lambda i: hi[i] - lo[i]); w = hi[c] - lo[c]
        r = random.Random(repr(key)) if key is not None else rnd
        return r.random() * 2.4, (r.randrange(4) * .6 + r.random() * (.6 - w) - lo[c]) if w < .6 else r.randrange(4) * .6 - lo[c]

    def box(s, a, b, mat, bev=.0012, seg=1, grain=None, uvo=None, skip='', M=None, key=None):
        """a, b — углы; skip='-y+z' убирает невидимые стороны вместе со скруглением, большая буква ('-X') — только плоскую часть"""
        lo = Vector([min(a[i], b[i]) for i in range(3)]); hi = Vector([max(a[i], b[i]) for i in range(3)])
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
        for v in bm.verts: v.co = Vector([lo[i] if v.co[i] < 0 else hi[i] for i in range(3)])
        bev = min(bev, min(hi - lo) * .45)
        if bev > 0: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev, segments=seg, profile=.5, affect='EDGES', clamp_overlap=True)
        bm.normal_update()
        for i in range(0, len(skip), 2):
            sg = -1 if skip[i] == '-' else 1; k = 'xyz'.index(skip[i + 1].lower()); lim = lo[k] if sg < 0 else hi[k]; flat = .999 if skip[i + 1].isupper() else .4
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal[k] * sg > flat and all(abs(v.co[k] - lim) < bev * 1.01 + 1e-6 for v in f.verts)], context='FACES')
        if grain and mat in ('walnut', 'oak_veneer', 'wood', 'bamboo') and uvo is None: uvo = s.veneer(lo, hi, grain, key)
        if uvo is None: uvo = (rnd.random() * 2.4, rnd.random() * 2.4)
        bm.normal_update()
        s.absorb(bm, mat, M, uvf=s.boxuv(grain, uvo))

    def prism(s, poly, z0, z1, mat, bev=0, seg=1, grain=None, uvo=(0, 0), caps=True, M=None, bottom=True):
        """выдавливание плоского контура (против часовой)"""
        bm = bmesh.new(); lo = [bm.verts.new((x, y, z0)) for x, y in poly]; hi = [bm.verts.new((x, y, z1)) for x, y in poly]
        n = len(poly)
        for i in range(n): bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]))
        if caps:
            bm.faces.new(hi)
            if bottom: bm.faces.new(lo[::-1])
        if bev:
            e = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6 and (abs(e.verts[0].co.z - z1) < 1e-6 or bottom)]
            bmesh.ops.bevel(bm, geom=e, offset=bev, segments=seg, profile=.5, affect='EDGES', clamp_overlap=True)
        bm.normal_update()
        per = [0]
        for i in range(n): per.append(per[-1] + math.dist(poly[i], poly[(i + 1) % n]))
        cx, cy = sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n
        bx = s.boxuv(grain, uvo)

        def uvf(f, l):
            if abs(f.normal.z) > .7 or n < 9: return bx(f, l)
            # боковина: длина по периметру
            def par(v):
                return min(range(n), key=lambda i: (poly[i][0] - v.co.x) ** 2 + (poly[i][1] - v.co.y) ** 2)
            i = par(l.vert); j = min(par(v) for v in f.verts); k = max(par(v) for v in f.verts)
            u = per[i] if k - j < n / 2 or i != 0 else per[n]
            return (u + uvo[0], l.vert.co.z + uvo[1]) if grain != 'z' else (l.vert.co.z + uvo[1], u + uvo[0])
        s.absorb(bm, mat, M, uvf=uvf)

    def lathe(s, prof, mat, at=(0, 0, 0), seg=32, sx=1, sy=1, M=None, uvs=1, turn=None):
        """тело вращения, prof = [(r, z), ...] снизу вверх по внешней стороне; turn — рисунок дерева вдоль оси, число сдвигает его, чтобы ножки не повторялись"""
        bm = bmesh.new(); uv = bm.loops.layers.uv.verify(); rings = []
        for r, z in prof:
            if r < 1e-6: rings.append([bm.verts.new((at[0], at[1], at[2] + z))] * (seg + 1)); continue
            vs = [bm.verts.new((at[0] + r * sx * math.cos(2 * math.pi * i / seg), at[1] + r * sy * math.sin(2 * math.pi * i / seg), at[2] + z)) for i in range(seg)]
            rings.append(vs + [vs[0]])
        rm = max(r for r, _ in prof); L = [0]
        for i in range(1, len(prof)): L.append(L[-1] + math.dist(prof[i], prof[i - 1]))
        for j in range(len(rings) - 1):
            for i in range(seg):
                q = [(rings[j][i], i, j), (rings[j][i + 1], i + 1, j), (rings[j + 1][i + 1], i + 1, j + 1), (rings[j + 1][i], i, j + 1)]
                vs = []; keep = []
                for v, a, b in q:
                    if v not in vs: vs.append(v); keep.append((a, b))
                if len(vs) < 3: continue
                f = bm.faces.new(vs)
                for l, (a, b) in zip(f.loops, keep): p = (a / seg * 2 * math.pi * rm * uvs, L[b] * uvs); l[uv].uv = p if turn is None else (p[1] + turn, p[0] + turn * .37)
        s.absorb(bm, mat, M)

    def cyl(s, c, r, z0, z1, mat, seg=24, bev=.001, M=None, r1=None):
        r1 = r if r1 is None else r1; b = min(bev, r * .4, (z1 - z0) * .4)
        s.lathe([(0, z0), (r - b, z0), (r, z0 + b), (r1, z1 - b), (r1 - b, z1), (0, z1)], mat, (c[0], c[1], 0), seg, M=M)

    def tube(s, path, r, mat, seg=10, caps=True, M=None):
        """труба по ломаной (скругления добавляет fillet)"""
        P = [Vector(p) for p in path]; bm = bmesh.new(); uv = bm.loops.layers.uv.verify(); rings = []
        T = [(P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized() for i in range(len(P))]
        up = Vector((0, 0, 1)) if abs(T[0].z) < .9 else Vector((1, 0, 0)); a = T[0].cross(up).normalized()
        L = 0; Ls = []
        for i, p in enumerate(P):
            a = (a - T[i] * a.dot(T[i])).normalized(); b = T[i].cross(a)
            if i: L += (p - P[i - 1]).length
            Ls.append(L); vs = [bm.verts.new(p + (a * math.cos(2 * math.pi * k / seg) + b * math.sin(2 * math.pi * k / seg)) * r) for k in range(seg)]
            rings.append(vs)
        for i in range(len(P) - 1):
            for k in range(seg):
                f = bm.faces.new((rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]))
                for l, (kk, ii) in zip(f.loops, ((k, i), (k + 1, i), (k + 1, i + 1), (k, i + 1))): l[uv].uv = (kk / seg * 6.28 * r, Ls[ii])
        if caps: bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
        s.absorb(bm, mat, M)

    def grid(s, fn, nu, nv, mat, M=None, uvm=1, flip=False, smooth=True):
        """поверхность fn(u, v) -> (x, y, z[, U, V]) при u, v в 0..1"""
        bm = bmesh.new(); uv = bm.loops.layers.uv.verify(); V = []; U = []
        for j in range(nv + 1):
            for i in range(nu + 1):
                p = fn(i / nu, j / nv); V.append(bm.verts.new(p[:3])); U.append(p[3:5] if len(p) > 3 else (i / nu, j / nv))
        w = nu + 1
        for j in range(nv):
            for i in range(nu):
                q = [j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i]
                if flip: q = q[::-1]
                f = bm.faces.new([V[k] for k in q])
                for l, k in zip(f.loops, q): l[uv].uv = (U[k][0] * uvm, U[k][1] * uvm)
        s.absorb(bm, mat, M, smooth=smooth)

    def mesh(s, verts, faces, mat, M=None, uvs=None, box=True, fuv=None):
        """uvs — развёртка по вершинам, fuv — по граням: у вершины на шве в каждом острове своё место"""
        bm = bmesh.new(); uv = bm.loops.layers.uv.verify(); V = [bm.verts.new(v) for v in verts]
        for n, f in enumerate(faces):
            try: nf = bm.faces.new([V[i] for i in f])
            except ValueError: continue
            if fuv is not None:
                for l, q in zip(nf.loops, fuv[n]): l[uv].uv = q
            elif uvs is not None:
                for l, i in zip(nf.loops, f): l[uv].uv = uvs[i]
        bm.normal_update()
        s.absorb(bm, mat, M, uvf=s.boxuv() if uvs is None and fuv is None and box else None)

    def quad(s, p, mat, uvs=None, M=None):
        """один четырёхугольник, порядок против часовой со стороны взгляда"""
        bm = bmesh.new(); f = bm.faces.new([bm.verts.new(v) for v in p]); bm.normal_update()
        if uvs is None: s.absorb(bm, mat, M, smooth=False, uvf=s.boxuv())
        else:
            uv = bm.loops.layers.uv.verify()
            for l, q in zip(f.loops, uvs): l[uv].uv = q
            s.absorb(bm, mat, M, smooth=False)

    def done(s, sharp=50):
        me = bpy.data.meshes.new(s.id); bm = s.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6) if s.props.pop('weld', False) else None
        bm.normal_update(); cs = math.radians(sharp)
        for e in bm.edges:
            e.smooth = len(e.link_faces) == 2 and e.link_faces[0].normal.angle(e.link_faces[1].normal, 0) < cs
        bm.to_mesh(me); bm.free()
        for k in s.mats:
            if not isinstance(k, str) or k not in REG: raise SystemExit(f"{s.id}: нет материала {k!r}")
            me.materials.append(material(k))
        ob = bpy.data.objects.new(s.id, me)
        return finish(ob, s.id, s.room, s.name, s.kind, s.props)


def finish(ob, oid, room, name, kind, props):
    bpy.context.scene.collection.objects.link(ob)
    ob['oid'] = oid; ob['room'] = room; ob['name_ru'] = name; ob['kind'] = kind
    for k, v in props.items(): ob[k] = v
    if kind != 'raw':
        w = ob.modifiers.new('wn', 'WEIGHTED_NORMAL'); w.keep_sharp = True; w.weight = 100
    return ob


def fillet(path, r, n=6):
    """скруглить углы ломаной"""
    P = [Vector(p) for p in path]; out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b, c = P[i - 1], P[i], P[i + 1]; d1 = (a - b).normalized(); d2 = (c - b).normalized()
        ang = d1.angle(d2)
        if abs(ang - math.pi) < .02: out.append(b); continue
        t = min(r / math.tan(ang / 2), (a - b).length * .49, (c - b).length * .49); R = t * math.tan(ang / 2)
        ctr = b + (d1 + d2).normalized() * (R / math.sin(ang / 2)); s1 = b + d1 * t - ctr; s2 = b + d2 * t - ctr
        full = s1.angle(s2); ax = s1.cross(s2).normalized()
        for k in range(n + 1): out.append(ctr + Matrix.Rotation(full * k / n, 3, ax) @ s1)
    out.append(P[-1])
    return out


def rrect(x0, y0, x1, y1, r, n=6):
    """прямоугольник со скруглёнными углами, против часовой"""
    out = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n); out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def wall_frame(wall, at):
    """локальная система стены: x вдоль стены (мировая координата), y от стены в комнату, z вверх"""
    if wall == 'n': return Matrix(((1, 0, 0, 0), (0, -1, 0, at), (0, 0, 1, 0), (0, 0, 0, 1)))
    if wall == 's': return Matrix(((1, 0, 0, 0), (0, 1, 0, at), (0, 0, 1, 0), (0, 0, 0, 1)))
    if wall == 'e': return Matrix(((0, -1, 0, at), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
    if wall == 'w': return Matrix(((0, 1, 0, at), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))


# ------------------------------------------------------------------ свет

LIGHTS = []
DIM = {}          # lights.dim в данных: общая яркость каждой группы ламп относительно дня


def light(kind, group, loc, watts, k=3000, target=None, size=.05, size_y=None, spot=70, blend=.7, name=None, room=None):
    k = REG.get('emit.' + group, {}).get('kelvin', k)            # оттенок лампы и её стекла задаёт материал группы
    d = bpy.data.lights.new(name or f'{group}', kind); d.energy = watts * DIM.get(group, 1); d.color = kelvin(k)
    if kind == 'SPOT': d.spot_size = math.radians(spot); d.spot_blend = blend; d.shadow_soft_size = size
    elif kind == 'POINT': d.shadow_soft_size = size
    elif kind == 'AREA':
        d.shape = 'RECTANGLE' if size_y else 'DISK'; d.size = size
        if size_y: d.size_y = size_y
    o = bpy.data.objects.new(d.name, d); o.location = loc; bpy.context.scene.collection.objects.link(o)
    if target is not None: o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    o['group'] = group; o['room'] = room or ''; LIGHTS.append(o)
    return o


def recipe(o):
    """по чему видно, что постель пора считать заново: размеры кровати и список вещей; cull на саму ткань не влияет"""
    return json.dumps([o['mattress'], o['body'], {k: v for k, v in o['bedding'].items() if k != 'cull'}], sort_keys=True, ensure_ascii=False)
