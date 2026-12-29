"""Мойки, варочная, раковины, унитазы, ванна, душ, стёкла и смесители. Миллиметры в системе стены: x вдоль стены (координата плана), y от стены в комнату, z вверх."""
import math, random
import kit, bpy, bmesh
from mathutils import Matrix, Vector
from kit import Obj, REG, wall_frame, fillet, rrect
from parts import led, glow, Rx, Ry, Rz, T

m = .001
pi = math.pi
N = 'metal.nickel'


def fr(o): return wall_frame(o['wall'], o['at'] * m)


def _bowl(ob, x0, y0, x1, y1, z, d, mat, r=.03, rb=.03, slope=.012, outer=None, z0=None, n=7, edge=.004):
    """чаша раковины со скруглённым дном; outer — прямоугольник плиты вокруг неё (верх плиты с проёмом под чашу)"""
    P = [(0, 0)] if not outer else [(-edge, 0), (-edge * .3, -edge * .3), (0, -edge)]; k = 5
    P += [(slope * q, -d * q) for q in (.35, .7)] + [(slope + rb * (1 - math.cos(pi / 2 * i / k)), -d + rb * (1 - math.sin(pi / 2 * i / k))) for i in range(k + 1)]
    V = []; c = 4 * (n + 1)
    for g, h in P: V += [(x, y, z + h) for x, y in rrect(x0 + g, y0 + g, x1 - g, y1 - g, max(r - g, .003), n)]
    F = [[j * c + i, j * c + (i + 1) % c, (j + 1) * c + (i + 1) % c, (j + 1) * c + i] for j in range(len(P) - 1) for i in range(c)] + [[(len(P) - 1) * c + i for i in range(c)]]
    ob.mesh(V, F, mat)
    if outer:
        a, b, e, f = outer; bm = bmesh.new(); A = [bm.verts.new((x, y, z)) for x, y in ((a, b), (e, b), (e, f), (a, f))]; B = [bm.verts.new((x, y, z)) for x, y in rrect(x0 - edge, y0 - edge, x1 + edge, y1 + edge, r + edge, n)]
        ed = [bm.edges.new((q[i], q[(i + 1) % len(q)])) for q in (A, B) for i in range(len(q))]; bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=ed, normal=(0, 0, 1)); bm.normal_update()
        if sum(f_.normal.z for f_ in bm.faces) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces)
        ob.absorb(bm, mat, uvf=ob.boxuv(None, (.1, .1)))


def _drain(ob, x, y, z, mat=N, r=.032):
    ob.lathe([(0, .0022), (r * .62, .0022), (r * .62, .0005), (r * .7, .0005), (r * .7, .0026), (r, .0016), (r, 0)][::-1], mat, (x, y, z), 28)


# ------------------------------------------------------------------ кухня

def sink(S, o):
    """врезная мойка под столешницу и смеситель квадратного сечения"""
    M = fr(o); x0, x1 = [v * m for v in o['x']]; y0, y1 = [v * m for v in o['y']]; z = o['z'] * m; ob = Obj(o['id'], o['room'], o['name'], M=M); mt = o['mat']; e = .003; t = .025
    _bowl(ob, x0 - e, y0 - e, x1 + e, y1 + e, z - t, o['depth'] * m, mt, r=.012, rb=.012, slope=.006); _drain(ob, (x0 + x1) / 2, y0 + .10, z - t - o['depth'] * m + .0005, 'metal.graphite', .045)
    x, y = [v * m for v in o['tap']]; a, h = .013, .39; K = o.get('tapmat', 'lacquer.beige')
    ob.lathe([(0, 0), (.025, 0), (.025, .004), (.0225, .006), (.0225, .095), (.021, .097), (0, .097)], K, (x, y, z), 28)
    P = fillet([(x, y, z + .09), (x, y, z + h), (x, y + .205, z + h), (x, y + .205, z + h - .035)], .022, 6); ob.tube(P, a, K, 16)
    ob.lathe([(0, 0), (.017, 0), (.017, .046), (.016, .048), (0, .048)], K, seg=22, M=T((x + .018, y, z + .062)) @ Ry(90)); ob.box((x + .055, y - .004, z + .062), (x + .063, y + .004, z + .165), K, .002)


def hob(S, o):
    """индукционная панель: чёрное стекло и тонкие метки зон"""
    x0, x1 = [v * m for v in o['x']]; y0, y1 = [v * m for v in o['y']]; z = o['z'] * m; ob = Obj(o['id'], o['room'], o['name'], M=fr(o)); ob.box((x0, y0, z), (x1, y1, z + .005), 'glass.black', .0015, skip='-z'); c, w = (x0 + x1) / 2, x1 - x0; d = (y0 + y1) / 2 - .02
    for ex, ey, r in ((-.145, -.115, .075), (.145, -.115, .095), (-.145, .115, .095), (.145, .115, .075)):
        for k in range(40):
            a, b = 2 * pi * k / 40, 2 * pi * (k + 1) / 40; ob.quad([(c + ex + q * math.cos(t), d + ey + q * math.sin(t), z + .0054) for q, t in ((r - .0008, a), (r + .0008, a), (r + .0008, b), (r - .0008, b))], 'metal.graphite')
    for k in range(9): ob.box((c - .10 + k * .025 - .004, y1 - .03, z + .0049), (c - .10 + k * .025 + .004, y1 - .029, z + .0054), 'metal.graphite', 0, skip='-z')


# ------------------------------------------------------------------ ванные: раковины

def basin(S, o):
    """столешница-раковина из литого камня: x — вдоль стены, depth, z — верх, t — толщина, bowl [x0, y0, x1, y1, глубина, радиус], tap — смеситель {"kind": "post" | "wall", …}"""
    M = fr(o); a, b = [v * m for v in o['x']]; D, z, t = o['depth'] * m, o['z'] * m, o['t'] * m; ob = Obj(o['id'], o['room'], o['name'], M=M); A = o.get('mat', 'acrylic'); x0, y0, x1, y1, d, r = [v * m for v in o['bowl']]; e = .004
    _bowl(ob, x0, y0, x1, y1, z, d, A, r=r, rb=min(.045, r + .01), slope=o.get('slope', 26) * m, outer=(a, 0, b, D - e), edge=.006); ob.box((a, 0, z - t), (b, D, z), A, e, 2, skip='-y+Z-x+x'); _drain(ob, (x0 + x1) / 2, y0 + (y1 - y0) * o.get('drain', .42), z - d + .0004)
    q = o['tap']; x = q['x'] * m; tp = Obj(o['id'] + '-tap', o['room'], 'Смеситель', M=M)
    if q['kind'] == 'post':
        y = q['y'] * m; tp.lathe([(0, 0), (.026, 0), (.026, .004), (.0215, .006), (.0215, .146), (.020, .148), (.020, .151), (.0215, .153), (.0215, .186), (.0195, .188), (0, .188)], N, (x, y, z), 30)
        P = fillet([(x, y, z + .112), (x, y + .105, z + .120), (x, y + .128, z + .104)], .015, 4); tp.tube(P, .0105, N, 14); tp.box((x - .006, y + .012, z + .180), (x + .006, y + .062, z + .187), N, .002)
    else:
        zc = q['z'] * m; s = .0425
        for dx in (-.123, 0, .123): tp.box((x + dx - s, 0, zc - s), (x + dx + s, .008, zc + s), N, .0015, skip='-y')
        for dx in (-.123, .123): tp.box((x + dx - .024, .008, zc - .024), (x + dx + .024, .040, zc + .024), N, .003, 2, skip='-y')
        tp.box((x - .030, .008, zc - .009), (x + .030, .195, zc + .009), N, .003, 2, skip='-y')


# ------------------------------------------------------------------ унитаз и всё, что рядом

def wc(S, o):
    """подвесной унитаз: x — ось, w — ширина, d — вынос от стены"""
    M = fr(o) @ T((o['x'] * m, 0, 0)); w, D = o.get('w', 372) * m / 2, o.get('d', 505) * m; ob = Obj(o['id'], o['room'], o['name'], M=M); C = 'ceramic'; n = 28

    def ring(k, dy=1., y0=0., g=0.):                            # D-образный контур: у стены прямые бока, спереди овал
        a = w * k + g; R = w * 1.18; y1 = (D - R) * dy; q = [(a, y0)]
        for i in range(n + 1): t = pi * i / n; c, s = math.cos(t), math.sin(t); q.append((a * math.copysign(abs(c) ** .88, c), y1 + (R * k ** .6 * dy + g) * s ** .94))
        return q + [(-a, y0)]
    L = [(.398, 1, 1), (.372, 1, 1), (.330, .992, .992), (.270, .962, .965), (.205, .892, .915), (.155, .790, .850), (.118, .660, .775), (.100, .540, .710), (.094, .40, .64)]; V, c = [], n + 3
    for z, k, dy in L: V += [(x, y, z) for x, y in ring(k, dy)]
    ob.mesh(V, [[j * c + i + 1, j * c + i, (j + 1) * c + i, (j + 1) * c + i + 1] for j in range(len(L) - 1) for i in range(c - 1)] + [[(len(L) - 1) * c + i for i in range(c)][::-1]], C); ob.mesh([(x, y, .398) for x, y in ring(1)], [list(range(c))], C)
    P = ring(1, 1, .055, .002); ob.prism(P, .4005, .4125, C, .002, 2); ob.prism(P, .4145, .4360, C, .006, 3)
    for s in (-1, 1): ob.cyl((s * w * .52, .036), .013, .398, .420, N, 16)


def flush_plate(S, o):
    """клавиша смыва"""
    x, z = o['x'] * m, o['z'] * m; ob = Obj(o['id'], o['room'], o['name'], M=fr(o)); ob.box((x - .1265, 0, z - .080), (x + .1265, .008, z + .080), N, .0025, 2, skip='-y')
    for a, b in ((-.098, .035), (.041, .098)): ob.box((x + a, .0078, z - .018), (x + b, .0105, z - .009), 'metal.graphite', .0006, skip='-y')


def bidet_spray(S, o):
    """гигиенический душ: вывод с вентилем, держатель с лейкой, шланг"""
    x, z = o['x'] * m, o['z'] * m; g = .100; ob = Obj(o['id'], o['room'], o['name'], M=fr(o)); s = .031
    for dx in (0, g): ob.box((x + dx - s, 0, z - s), (x + dx + s, .009, z + s), N, .002, 2, skip='-y')
    ob.cyl((0, 0), .013, 0, .030, N, 18, M=T((x, .009, z)) @ Rx(-90)); ob.box((x - .005, .030, z - .012), (x + .005, .040, z + .042), N, .002); ob.box((x + g - .013, .009, z - .016), (x + g + .013, .046, z + .014), N, .003, 2)
    rodz = [(0, 0), (.0105, 0), (.0115, .01), (.0125, .11), (.0145, .165), (.0145, .185), (.012, .188), (0, .188)]; ob.lathe(rodz, N, (x + g, .032, z - .015), 18)
    P = [(x + g, .032, z - .012)] + [(x + g - g * (.5 - .5 * math.cos(pi * k / 14)) + .012 * math.sin(pi * k / 14), .030, z - .02 - .47 * math.sin(pi * k / 14) ** .72) for k in range(1, 14)] + [(x, .032, z - .028)]; ob.tube(P, .0056, N, 9)


def paper_holder(S, o):
    """держатель и рулон"""
    x, z = o['x'] * m, o['z'] * m; ob = Obj(o['id'], o['room'], o['name'], M=fr(o)); ob.box((x + .058, 0, z + .018), (x + .096, .009, z + .056), N, .002, 2, skip='-y'); ob.tube(fillet([(x + .077, .005, z + .037), (x + .077, .066, z + .037), (x - .062, .066, z + .037)], .012, 4), .0052, N, 10)
    ob.lathe([(.020, -.05), (.050, -.05), (.0525, -.047), (.0525, .047), (.050, .05), (.020, .05), (.020, -.05)], 'paper.white', seg=36, M=T((x, .066, z + .022)) @ Ry(90)); ob.box((x - .05, .1175, z - .062), (x + .05, .1186, z + .022), 'paper.white', 0)


def toilet_brush(S, o):
    """ёршик в настенном стакане"""
    x, z = o['x'] * m, o['z'] * m; ob = Obj(o['id'], o['room'], o['name'], M=fr(o)); ob.box((x - .016, 0, z + .12), (x + .016, .028, z + .152), N, .003, skip='-y'); ob.lathe([(0, 0), (.036, 0), (.038, .003), (.038, .222), (.036, .225), (.012, .225), (.012, .232), (.0055, .234), (.0055, .372), (.0035, .375), (0, .375)], N, (x, .066, z), 28)


def towel_bar(S, o):
    """короткий плоский полотенцедержатель; towel — на нём висит полотенце [ширина, спереди, сзади]"""
    a, b = [v * m for v in o['x']]; z = o['z'] * m; ob = Obj(o['id'], o['room'], o['name'], M=fr(o)); y = .072
    for s, x in ((1, a), (-1, b)): ob.box((min(x, x + s * .014), 0, z - .006), (max(x, x + s * .014), y - .012, z + .006), N, .0015, skip='-Y+Y')
    ob.box((a, y - .012, z - .006), (b, y + .006, z + .006), N, .0015)
    if 'towel' in o:
        w, f, g = [v * m for v in o['towel']]; c = (a + b) / 2; tw = Obj(o['id'] + '-towel', o['room'], 'Полотенце', M=fr(o)); t = .011; P = [(y - .003 - t, z - g), (y - .003 - t, z + .004)] + [(y - .003 - t * math.cos(pi * k / 6), z + .006 + t * math.sin(pi * k / 6)) for k in range(7)] + [(y - .003 + t, z + .004), (y - .003 + t, z - f)]
        for sg in (0, 1):
            def cl(u, v):
                j = v * (len(P) - 1); i = min(int(j), len(P) - 2); q = j - i; yy = P[i][0] * (1 - q) + P[i + 1][0] * q; zz = P[i][1] * (1 - q) + P[i + 1][1] * q; k = min(1, max(0, (z - zz) / .12)); x = c + (u - .5) * w * (1 - .16 * (1 - k)); fo = .007 * math.sin(u * 13 + 1) * (.5 + .5 * k); a = pi * min(1, max(0, (j - 1) / 6)); r = (.002 if sg else -.002) * (0 < u < 1 and 0 < v < 1); return x, yy + fo * (.3 - .7 * math.cos(a)) - r * math.cos(a), zz + r * math.sin(a), u * w, zz      # лицо и изнанка сходятся по краям
            tw.grid(cl, 26, 24, 'fabric.duvet', flip=not sg)


# ------------------------------------------------------------------ ванна и душ

def bathtub(S, o):
    """акриловая ванна у стены: rect [x0, y0, x1, y1], h; front — куда смотрит экран из плитки (w), под ним лента"""
    x0, y0, x1, y1 = [v * m for v in o['rect']]; H = o['h'] * m; ob = Obj(o['id'], o['room'], o['name']); A = 'acrylic'; n = 8; L = [(0, 0, 0)] + [(q, d, 0) for q, d in ((.004, .004), (.02, .035))]; V = []; c = 4 * (n + 1); k = 7
    def ring(q, z): a = [(.06, .12), (.075, .33), (.098, .155), (.075, .17)]; e = [u + (v - u) * q for u, v in a]; return [(x, y, z) for x, y in rrect(x0 + e[0], y0 + e[1], x1 - e[2], y1 - e[3], .15 - .03 * q, n)]
    lv = [(-.03, H), (-.008, H - .003), (.01, H - .014)] + [(.02 + .62 * s, H - .02 - .30 * s) for s in (.15, .35, .6, .85, 1)] + [(.64 + .36 * math.sin(pi / 2 * i / k), H - .32 - .095 * (1 - math.cos(pi / 2 * i / k))) for i in range(1, k + 1)][:0]; lv += [(.64 + .36 * math.sin(pi / 2 * i / k) ** 1., H - .32 - .10 * (1 - math.cos(pi / 2 * i / k)) ** .8) for i in range(1, k + 1)]
    for q, z in lv: V += ring(q, z)
    ob.mesh(V, [[j * c + i, j * c + (i + 1) % c, (j + 1) * c + (i + 1) % c, (j + 1) * c + i] for j in range(len(lv) - 1) for i in range(c)] + [[(len(lv) - 1) * c + i for i in range(c)]], A)
    bm = bmesh.new(); e = .008; O = [bm.verts.new((x, y, H)) for x, y in ((x0 + e, y0), (x1, y0), (x1, y1), (x0 + e, y1))]; I = [bm.verts.new(p) for p in ring(-.03, H)]; ed = [bm.edges.new((q[i], q[(i + 1) % len(q)])) for q in (O, I) for i in range(len(q))]; bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=ed, normal=(0, 0, 1)); bm.normal_update()
    if sum(f.normal.z for f in bm.faces) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces)
    ob.absorb(bm, A, uvf=ob.boxuv(None, (.1, .1))); Q = [(x0 + e - e * math.sin(t), H - e + e * math.cos(t)) for t in [pi / 2 * i / 4 for i in range(5)]] + [(x0, H - .046), (x0 + .004, H - .050), (x0 + .03, H - .050)]
    ob.mesh([(x, y, z) for y in (y0, y1) for x, z in Q], [[i, i + 1, len(Q) + i + 1, len(Q) + i][::-1] for i in range(len(Q) - 1)], A)
    p = x0 + .016; pn = Obj(o['id'] + '-panel', o['room'], 'Экран ванны, керамогранит', 'wall'); J = [y0] + [v * m for v in o.get('joints', [])] + [y1]
    for a, b in zip(J, J[1:]): pn.quad([(p, b, .062), (p, a, .062), (p, a, H - .05), (p, b, H - .05)], 'tile_beige', [(b - a, .062), (0, .062), (0, H - .05), (b - a, H - .05)])
    pn.quad([(p, y0, .062), (p, y1, .062), (p + .06, y1, .062), (p + .06, y0, .062)][::-1], 'tile_beige'); pn.quad([(p + .045, y1, 0), (p + .045, y0, 0), (p + .045, y0, .062), (p + .045, y1, .062)], 'tile_beige'); S.behind(o['room'], 'e', y0, y1, 0, H - .03)
    led(S, o['room'], Matrix.Identity(4), (p + .022, y0 + .03, .058), (p + .022, y1 - .03, .058), .012, (-.3, 0, -1), o.get('W', 4), name='led-' + o['id']); glow(S, o['room'], Matrix.Identity(4), (p - .001, y0 + .02, .0015), (p - .001, y1 - .02, .0015), (-1, 0, 0), (0, 0, 1))      # яркая кромка на полу у экрана
    ob.lathe([(0, .004), (.030, .004), (.034, .0015), (.034, 0)][::-1], N, ((x0 + x1) / 2, y1 - .42, H - .4195), 26); ob.lathe([(0, .012), (.028, .012), (.030, .008), (.030, 0)][::-1], N, seg=26, M=T(((x0 + x1) / 2, y1 - .108, H - .12)) @ Rx(97))


def shower_set(S, o):
    """душевая стойка: x — ось, z — [смеситель, верхний душ], arm — вынос, spout — есть излив в ванну"""
    M = fr(o); x = o['x'] * m; z0, z1 = [v * m for v in o['z']]; A = o.get('arm', 353) * m; ob = Obj(o['id'], o['room'], o['name'], M=M); y = .058; r = .0105
    ob.tube(fillet([(x, y, z0), (x, y, z1 + .085), (x, A, z1 + .085), (x, A, z1 + .025)], .055, 8), r, N, 16); ob.lathe([(0, .018), (.018, .018), (.022, .012), (.12, .009), (.140, .005), (.140, -.002), (.134, -.004), (0, -.004)][::-1], N, (x, A, z1), 52)
    for i in range(6):
        for k in range(6 * i or 1): a = 2 * pi * k / (6 * i or 1); ob.quad([(x + i * .021 * math.cos(a) + q * .0028, A + i * .021 * math.sin(a) + s * .0028, z1 - .0044) for q, s in ((-1, -1), (-1, 1), (1, 1), (1, -1))], 'dark')
    for z in (z1 - .10, z0 + .30): ob.cyl((0, 0), .013, 0, y, N, 16, M=T((x, 0, z)) @ Rx(-90)); ob.cyl((0, 0), .024, 0, .006, N, 22, M=T((x, 0, z)) @ Rx(-90))
    ob.cyl((0, 0), .021, -.115, .115, N, 26, .002, M=T((x, y, z0)) @ Ry(90))                                   # термостат
    for s in (-1, 1): ob.cyl((0, 0), .0245, 0, .048, N, 26, .003, M=T((x + s * .118, y, z0)) @ Ry(90 * s)); ob.cyl((0, 0), .030, 0, .010, N, 24, M=T((x + s * .075, 0, z0)) @ Rx(-90)); ob.cyl((0, 0), .013, 0, y, N, 16, M=T((x + s * .075, 0, z0)) @ Rx(-90))
    if o.get('spout'): ob.box((x - .02, y, z0 - .040), (x + .02, y + .175, z0 - .018), N, .005, 2)
    zh = z0 + .62; ob.box((x - .018, y - .018, zh - .020), (x + .018, y + .040, zh + .020), N, .004, 2); H = T((x, y + .048, zh)) @ Rx(-24); ob.lathe([(0, -.075), (.010, -.075), (.0115, -.02), (.0125, .09), (.012, .115), (0, .115)], N, seg=16, M=H); ob.lathe([(0, -.016), (.030, -.014), (.050, -.004), (.052, .002), (.050, .008), (0, .010)], N, seg=34, M=H @ T((0, .016, .145)) @ Rx(-78)); ob.lathe([(0, .0105), (.044, .0085)][::-1], 'plastic.black', seg=30, M=H @ T((0, .016, .145)) @ Rx(-78))
    a, b = Vector((x + .012, y + .012, z0 - .022)), H @ Vector((0, 0, -.078)); P = [a]
    for k in range(1, 18): t = k / 18; P.append(Vector((x + .012 + .075 * math.sin(pi * t), y + .02 + .02 * math.sin(pi * t), (z0 - .022) * (1 - t) + b.z * t - (.33 * (1 - t) ** .6 * math.sin(pi * min(t * 1.55, 1)) ** .8))))
    ob.tube(P + [b], .0062, N, 9)


def glass_screen(S, o):
    """стекло в чёрной раме: panels [[x0, y0, x1, y1, «door»?], …], z — [низ, верх]; у двери ручка у конца q и петли у начала"""
    z0, z1 = [v * m for v in o['z']]; ob = Obj(o['id'], o['room'], o['name']); g = Obj(o['id'] + '.glass', o['room'], o['name'], 'glass'); K = 'metal.black'; f, t = o.get('frame', 28) * m, .018; G = o.get('glass', 'glass.tint')
    for p in o['panels']:
        a, b = Vector((p[0] * m, p[1] * m, 0)), Vector((p[2] * m, p[3] * m, 0)); L = (b - a).length; X = (b - a) / L; Y = Vector((0, 0, 1)).cross(X); Q = Matrix(((X.x, Y.x, 0, a.x), (X.y, Y.y, 0, a.y), (0, 0, 1, 0), (0, 0, 0, 1)))
        for u, v in (((0, z0), (f, z1)), ((L - f, z0), (L, z1)), ((f, z0), (L - f, z0 + f)), ((f, z1 - f), (L - f, z1))): ob.box((u[0], -t / 2, u[1]), (v[0], t / 2, v[1]), K, .001, M=Q)
        g.quad([(f, 0, z0 + f), (L - f, 0, z0 + f), (L - f, 0, z1 - f), (f, 0, z1 - f)], G, M=Q)
        if len(p) > 4:
            for s in (-1, 1):
                for z in (.945, 1.075): ob.cyl((0, 0), .017, 0, .034, K, 20, M=Q @ T((L - .075, s * .004, z)) @ Rx(-90 * s))
                ob.box((L - .083, min(s * .030, s * .044), .935), (L - .067, max(s * .030, s * .044), 1.085), K, .004, 2, M=Q)
            for z in (z0 + .22, z1 - .22): ob.box((-.012, -.016, z - .04), (.036, .016, z + .04), K, .002, M=Q)


def light_panel(S, o):
    """световой потолок: светящаяся панель вровень с потолком в тонкой рамке"""
    x0, y0, x1, y1 = [v * m for v in o['rect']]; H = S.hroom(o['room']); z = H - .004; f = .012; ob = Obj(o['id'], o['room'], o['name'], group=o['group'], lamp=1)
    for a, b in (((x0 - f, y0 - f), (x1 + f, y0)), ((x0 - f, y1), (x1 + f, y1 + f)), ((x0 - f, y0), (x0, y1)), ((x1, y0), (x1 + f, y1))): ob.box((*a, z - .002), (*b, H), 'lacquer.white', .0008, skip='+z')
    e = Obj(o['id'] + '.bulb', o['room'], o['name'], 'emit', group=o['group']); e.quad([(x0, y1, z), (x1, y1, z), (x1, y0, z), (x0, y0, z)], o.get('mat', 'emit.panel')); kit.light('AREA', o['group'], ((x0 + x1) / 2, (y0 + y1) / 2, z - .004), o['watt'], REG['emit.' + o['group']]['kelvin'], ((x0 + x1) / 2, (y0 + y1) / 2, 0), size=x1 - x0, size_y=y1 - y0, room=o['room'])


# ------------------------------------------------------------------ мелочь

def branch_vase(S, o, i=0):
    """стеклянная бутыль с сухими ветками: big — во сколько раз пышнее, back — сколько мм до стен в сторону -x и -y"""
    M = kit.Matrix.Translation([v * m for v in o['at']]); g = Obj(o['id'] + '.glass', o['room'], o['name'], 'glass', M=M); g.lathe([(0, .002), (.040, .002), (.044, .006), (.044, .090), (.038, .112), (.024, .128), (.021, .134), (.021, .158), (.025, .166)], 'glass.in', seg=36); g.lathe([(0, .006), (.041, .006), (.041, .07), (0, .07)], 'glass.in', seg=30); ob = Obj(o['id'], o['room'], o['name'], M=M); R = random.Random(kit.seed(o, 100)); K = 'wood.branch'; B = o.get('big', 1); lx, ly = [-v * m for v in o.get('back', [9999, 9999])]; off = lambda v, l: v if v > l else l + .02 * (1 - math.exp((v - l) * 9)); keep = lambda p: Vector((off(p[0], lx), off(p[1], ly), p[2]))
    for k in range(5):
        a = 2 * pi * k / 5 + R.uniform(-.4, .4); sp = R.uniform(.06, .17) * B; h = R.uniform(.34, .52) * (.5 + .5 * B); P = [keep((math.cos(a) * sp * t ** 1.5 + R.uniform(-.006, .006), math.sin(a) * sp * t ** 1.5 + R.uniform(-.006, .006), .01 + h * t)) for t in [j / 7 for j in range(8)]]; ob.tube(P, .0011, K, 5)
        for j in range(3, 8):
            for q in range(3):
                d = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(.1, 1))).normalized(); c = keep(P[j] + d * R.uniform(.025, .07) * (.4 + .6 * B)); ob.tube([P[j], P[j] + (c - P[j]) * .5 + Vector((0, 0, .004)), c], .0006, K, 4)
                for u in range(3): e = P[j].lerp(c, R.uniform(.5, 1)); s = R.uniform(.004, .0075) * (.6 + .4 * B); n = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-.4, 1))).normalized(); p, w = n.orthogonal().normalized() * s, n.cross(n.orthogonal()).normalized() * s * .7; ob.mesh([e - p, e - w, e + p, e + w], [[0, 1, 2, 3]], K); ob.mesh([e - p - n * .0003, e - w - n * .0003, e + p - n * .0003, e + w - n * .0003], [[3, 2, 1, 0]], K)


def diffuser(S, o, i=0):
    """ароматический диффузор на белой подставке"""
    M = kit.Matrix.Translation([v * m for v in o['at']]); ob = Obj(o['id'], o['room'], o['name'], M=M); ob.lathe([(0, 0), (.052, 0), (.054, .003), (.054, .012), (.051, .014), (0, .014)], 'plastic.white', seg=36); ob.lathe([(0, .014), (.030, .014), (.034, .018), (.034, .058), (.026, .068), (.012, .072), (.012, .084), (0, .084)], 'glass.black', seg=30); R = random.Random(3)
    for k in range(8): a = 2 * pi * k / 8; q = R.uniform(.02, .05); ob.tube([(0, 0, .07), (math.cos(a) * q, math.sin(a) * q, .07 + R.uniform(.14, .18))], .0016, 'plastic.black', 5)
