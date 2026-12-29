"""Столы, светильники, картины, посуда, книги, техника. Предметы и декор описываются одинаково: "at": [x, y, z], "rot"."""
import math, random
import kit
from mathutils import Matrix, Vector, noise as mnoise
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from kit import Obj, wall_frame, fillet, rrect, light, REG
from parts import led, Rx, Ry, Rz, T
from soft import place, pebble, pad, rod

m = .001
pi = math.pi
disc = lambda x, y, r, n=48: [(x + r * math.cos(2 * pi * i / n), y + r * math.sin(2 * pi * i / n)) for i in range(n)]


def clover(r, d, n=3, rot=90, cx=0, cy=0, q=18):
    """контур ножки-клевера: n кругов радиуса r на расстоянии d от центра"""
    g = unary_union([Point(cx + d * math.cos(math.radians(rot + 360 * i / n)), cy + d * math.sin(math.radians(rot + 360 * i / n))).buffer(r, q) for i in range(n)]); c = list(g.exterior.coords)[:-1]; return c if g.exterior.is_ccw else c[::-1]


# ------------------------------------------------------------------ столы и тумбы

def coffee_table(S, o):
    """журнальный стол: деревянная плита-брус с графитовой вставкой на чёрной консольной опоре"""
    x0, y0, x1, y1 = [v * m for v in o['rect']]; z0, z1 = [v * m for v in o['z']]; a, b, c, d = [v * m for v in o['inset']]; ob = Obj(o['id'], o['room'], o['name']); K, G = 'lacquer.black', 'metal.graphite'
    ob.box((x0, y0, z0), (x1, y1, z1), o.get('mat', 'wood'), .0025, 2, grain='x'); r = .035
    P = [(a, b), (c, b), *[(c - r + r * math.cos(t), d - r + r * math.sin(t)) for t in [pi / 2 * i / 6 for i in range(7)]], *[(a + r - r * math.sin(t), d - r + r * math.cos(t)) for t in [pi / 2 * i / 6 for i in range(7)]]]; ob.prism(P, z1 - .001, z1 + .0008, G, 0, bottom=False)
    ob.box((a, b - .0008, z0), (c, b + .001, z1), G, 0); ob.box((x0 + .012, y0 + .012, z0 - .010), (x1 - .012, y1 - .012, z0), K, 0, skip='+z')
    ob.box((a, y0 + .10, .016), (c, y0 + .16, z0 - .01), G, .001); e, f, g, h = [v * m for v in o['base']]; ob.prism(rrect(e, f, g, h, .03, 5), .009, .018, K, .001); e, f, g, h = [v * m for v in o['drawer']]; ob.box((e, f, z0 - .055), (g, h, z0 - .01), G, .0015, skip='+z')


def console(S, o):
    """низкая тумба под телевизором: скруглённый передний торец, фасады по линиям fronts"""
    M = wall_frame(o['wall'], o['at'] * m); a, b = [v * m for v in o['x']]; D, H = o['depth'] * m, o['h'] * m; r = .045; ob = Obj(o['id'], o['room'], o['name'], M=M); t = .022; W = o.get('mat', 'bamboo')
    def plan(g, y0=0): return [(a + g, y0), *[(p.x, p.y) for p in ()]] + [(b - g, y0)] + [(b - r + (r - g) * math.cos(q), D - r + (r - g) * math.sin(q)) for q in [pi / 2 * i / 7 for i in range(8)]] + [(a + r - (r - g) * math.sin(q), D - r + (r - g) * math.cos(q)) for q in [pi / 2 * i / 7 for i in range(8)]]
    ob.prism(plan(0), H - t, H, W, .0025, 2, grain='x', bottom=False, uvo=(.3, .62)); ob.prism(plan(.006), .012, H - t, 'dark', 0, caps=False); F = [v * m for v in o['fronts']]
    for s in (0, 1):                                           # торцы: гнутая боковина от стены до первого фасада
        Q = [q for q in plan(0) if (q[0] > b - r - .001 if s else q[0] < a + r + .001)]; Q = sorted(Q, key=lambda q: (q[1], abs(q[0] - (a + b) / 2) * -1)); n = len(Q); L = [0]
        for i in range(1, n): L.append(L[-1] + math.dist(Q[i], Q[i - 1]))
        ob.mesh([(x, y, .014) for x, y in Q] + [(x, y, H - t - .003) for x, y in Q], [[i, i + 1, n + i + 1, n + i] if s else [i + 1, i, n + i, n + i + 1] for i in range(n - 1)], W, uvs=[(.014, l + .05) for l in L] + [(H - t, l + .05) for l in L])
    ob.box((F[0], D - .02, .014), (F[-1], D - .0195, H - t), 'dark', 0, skip='-y')
    for p, q in zip(F, F[1:]): ob.box((p + .0025, D - .019, .014), (q - .0025, D - .0005, H - t - .004), W, .0012, grain='x', skip='-y', key=(o['id'], 'f'))
    S.behind(o['room'], o['wall'], a, b, 0, H)
    if 'recess' in o: c, d, e = [v * m for v in o['recess']]; ob.box((c, -e, H - t), (d, 0, H), W, 0, grain='x', skip='-y+y-z')


def side_table(S, o):
    """приставной столик: круглая столешница с тонкой кромкой и скошенным низом на ножке-клевере"""
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); r, H = o['d'] * m / 2, o['h'] * m; t = .046; W = o.get('mat', 'wood'); ob.prism(disc(0, 0, r, 64), H - .016, H, W, .004, 3, grain='x', uvo=(.4, .15)); n = 64; q = r - .030
    ob.grid(lambda u, v: (lambda a, k: (k * math.cos(a), k * math.sin(a), H - t + (t - .0165) * v, a * r + .2, v * .045))(2 * pi * u, q + (r - .001 - q) * v ** .8), n, 4, W); ob.lathe([(0, H - t), (q, H - t)][::-1], W, seg=n); ob.prism(clover(r * .40, r * .355, o.get('n', 3), 90 if o.get('n', 3) == 3 else 0), 0, H - t + .002, W, .001, grain='z', caps=False, uvo=(.1, .1))


def dining_table(S, o):
    """обеденный стол: светлая столешница с деревянной подкладкой на двух ножках-клеверах"""
    M = place(o); L, W, H = [v * m for v in o['size']]; ob = Obj(o['id'], o['room'], o['name'], M=M); r = .075; t = .026
    ob.prism(rrect(-L / 2, -W / 2, L / 2, W / 2, r, 9), H - t, H, 'top.beige', .005, 3); a = rrect(-L / 2 + .004, -W / 2 + .004, L / 2 - .004, W / 2 - .004, r, 9); b = rrect(-L / 2 + .045, -W / 2 + .045, L / 2 - .045, W / 2 - .045, r * .6, 9); n = len(a); h = .026
    ob.mesh([(x, y, H - t) for x, y in a] + [(x, y, H - t - h) for x, y in b], [[(i + 1) % n, i, n + i, n + (i + 1) % n] for i in range(n)] + [[2 * n - 1 - i for i in range(n)]], 'wood')
    for x, s in ((-o['legs'] * m, 90), (o['legs'] * m, -90)): ob.prism(clover(.105, .098, 3, s - 90, x), 0, H - t - h, 'wood', .002, grain='z', caps=False, uvo=(.2 + s * .001, .6))


# ------------------------------------------------------------------ картины и панно

def art_fold(S, o):
    """панно «ткань в складку»: split — высота тёмного шва, folds — [зона складок вверху [a, b], внизу [a, b]] в долях ширины слева направо, если смотреть из комнаты"""
    fr = wall_frame(o['wall'], o['at'] * m); x0, x1 = [v * m for v in o['x']]; z0, z1 = [v * m for v in o['z']]; ob = Obj(o['id'], o['room'], o['name'], M=fr, aniso=4.5, lmw=1.3); f, D = .009, .056; K, C = o.get('frame', 'wood'), o.get('mat', 'plaster.fold'); sw = o['wall'] in 'se'
    for p, q in (((x0, z0), (x1, z0 + f)), ((x0, z1 - f), (x1, z1)), ((x0, z0 + f), (x0 + f, z1 - f)), ((x1 - f, z0 + f), (x1, z1 - f))): ob.box((p[0], .002, p[1]), (q[0], D, q[1]), K, .001, grain='x' if q[0] - p[0] > .1 else 'z')
    i = f + .004; a, b = x0 + i, x1 - i; ob.box((x0 + f, .004, z0 + f), (x1 - f, .012, z1 - f), 'dark', 0, skip='-y'); sp = o['split'] * m; y = .032; w = b - a
    for k, (c, d) in enumerate(((sp + .002, z1 - i), (z0 + i, sp - .002))):
        p, q = o['folds'][k]; p, q = (1 - q, 1 - p) if sw else (p, q); u0, u1 = a + p * w, a + q * w; R = random.Random(kit.seed(o, 999) * 7 + k); N = max(6, round((u1 - u0) / .052)); L = u1 - u0
        # складка: гребень с крутой и пологой стороной; ширина, высота, наклон, где по высоте она тает
        rd = sorted((u0 + L * (j + R.uniform(.15, .85)) / N, R.uniform(.016, .044), R.uniform(.014, .034), R.uniform(-.021, .021), R.random() * 9, R.choice((-1, 1)), R.uniform(-.2, 1.2), R.uniform(.35, .9)) for j in range(N))
        ob.box((a, y - .012, c), (b, y, d), C, .002, 2, skip='-y')
        slide = lambda r, v: r[3] * (math.sin(v * 2.2 + r[4]) - math.sin(1.1 + r[4])) + .0022 * math.sin(v * 6 + r[4] * 2)
        def shift(x, v):                                       # столбцы сетки идут вдоль гребней, иначе кромка складки выходит лесенкой
            P = [(u0, 0)] + [(r[0], slide(r, v)) for r in rd] + [(u1, 0)]
            for (p0, d0), (p1, d1) in zip(P, P[1:]):
                if x <= p1: t = (x - p0) / max(p1 - p0, 1e-6); t = t * t * (3 - 2 * t); return x + d0 + (d1 - d0) * t
            return x
        X = {round(u0 + L * j / 60, 4) for j in range(61)} | {round(x, 4) for r in rd for t in (-.0022, .0012, .0045, .009, .016) for x in [r[0] + t * r[5]] if u0 + .004 < x < u1 - .004} | {round(v, 4) for v in (u0 + .0015, u0 + .004, u1 - .004, u1 - .0015)}; X = sorted(X); X = [x for n, x in enumerate(X) if n in (0, len(X) - 1) or x - X[n - 1] > .0008]

        def g(u, v):
            x = X[round(u * (len(X) - 1))]; e = shift(x, v); z = c + .001 + v * (d - c - .002); h = .0022 * math.sin(e * 58 + k) * math.sin(v * 2 + 1)
            for xi, wi, hi, _, _, sg, top, ln in rd:
                t = (x - xi) * sg; A = math.exp(-((v - top) / ln) ** 2 * .8); h += hi * (.25 + .75 * A) * (math.exp(-(t / wi) ** 1.5) if t > 0 else math.exp(-(t / .0032) ** 2) if t > -.012 else 0)
            ed = min(1, (min(x - u0, u1 - x) / .004) ** .5) if 0 < min(x - u0, u1 - x) < .004 else float(min(x - u0, u1 - x) > 0); return e, y - .001 + (min(h, .038) + .006) * ed * min(1, .45 + min(v, 1 - v) * 14), z, x, z
        ob.grid(g, len(X) - 1, 16, C, flip=True)


def art_print(S, o):
    """печать в тонкой раме с паспарту: img — материал-картинка"""
    fr = wall_frame(o['wall'], o['at'] * m); x0, x1 = [v * m for v in o['x']]; z0, z1 = [v * m for v in o['z']]; ob = Obj(o['id'], o['room'], o['name'], M=fr); f, D = .010, .024; K = o.get('frame', 'lacquer.white')
    for p, q in (((x0, z0), (x1, z0 + f)), ((x0, z1 - f), (x1, z1)), ((x0, z0 + f), (x0 + f, z1 - f)), ((x1 - f, z0 + f), (x1, z1 - f))): ob.box((p[0], .001, p[1]), (q[0], D, q[1]), K, .0008, skip='-y')
    ob.box((x0 + f, .002, z0 + f), (x1 - f, D - .008, z1 - f), 'paper', 0, skip='-y'); a, b, c, d = [v * m for v in o['pic']]; x0, x1 = x0 + a, x1 - b; z0, z1 = z0 + c, z1 - d; y = D - .0076
    P = [(x1, y, z0), (x0, y, z0), (x0, y, z1), (x1, y, z1)]; u0, v0, u1, v1 = o['uv']; u0, u1 = (u0, u1) if o['wall'] in 'nw' else (u1, u0); ob.quad(P, o.get('img', 'print'), [(u1, v0), (u0, v0), (u0, v1), (u1, v1)])


def frame_relief(S, o):
    """чёрная рама со скошенными полями и светлым рельефом внутри, стоит на полке"""
    fr = wall_frame(o['wall'], o['at'] * m); x0, x1 = [v * m for v in o['x']]; z0, z1 = [v * m for v in o['z']]; ob = Obj(o['id'], o['room'], o['name'], M=fr @ T((0, .012, z0)) @ Rx(3) @ T((0, 0, -z0))); w = .092; D, y = .040, .018; O = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]; I = [(x0 + w, z0 + w), (x1 - w, z0 + w), (x1 - w, z1 - w), (x0 + w, z1 - w)]; K = 'metal.graphite'
    for i in range(4): j = (i + 1) % 4; ob.quad([(*O[j][:1], D, O[j][1]), (O[i][0], D, O[i][1]), (I[i][0], y, I[i][1]), (I[j][0], y, I[j][1])], K)
    ob.box((x0, 0, z0), (x1, D, z1), K, .001, skip='-y+y'); ob.quad([(I[1][0], y, I[1][1]), (I[0][0], y, I[0][1]), (I[3][0], y, I[3][1]), (I[2][0], y, I[2][1])], 'paper'); R = random.Random(11); a, b, c, d = I[0][0], I[1][0], I[0][1], I[2][1]
    for _ in range(26): p, q = R.randrange(14), R.randrange(14); h, v = R.choice([(1, 1), (2, 1), (1, 2), (1, 3), (2, 2)]); g = (b - a) / 16; X, Z = a + (p + 1) * g, c + (q + 1) * g; ob.box((X, y, Z), (min(X + h * g, b - g) - .001, y + R.uniform(.002, .006), min(Z + v * g, d - g) - .001), 'paper', 0, skip='-y')


# ------------------------------------------------------------------ книги, посуда, вазы

def book(ob, M, w, d, h, cover, open_=False):
    t = .002; ob.box((-w / 2, -d / 2, 0), (w / 2, d / 2, t), cover, .0005, M=M); ob.box((-w / 2, -d / 2, h - t), (w / 2, d / 2, h), cover, .0005, M=M); ob.box((-w / 2, -d / 2, t), (-w / 2 + t, d / 2, h - t), cover, 0, M=M); ob.box((-w / 2 + t, -d / 2 + .004, t), (w / 2 - .004, d / 2 - .004, h - t), 'paper', 0, M=M)


def books(S, o, i=0):
    """стопка: items [[ширина, глубина, толщина, поворот, обложка], …], open — сверху раскрытая книга"""
    ob = Obj(o['id'], o['room'], o.get('name', 'Книги')); B = place(o); z = 0
    for w, d, h, r, c in o['items']: book(ob, B @ T((0, 0, z)) @ Rz(r), w * m, d * m, h * m, c); z += h * m
    if 'open' in o:
        w, d, h, r = o['open'][0] * m, o['open'][1] * m, o['open'][2] * m, o['open'][3]; Q = B @ T((*[v * m for v in o['open'][4:6]], z)) @ Rz(r)
        for s in (-1, 1):
            def pg(u, v): x = u * w; return s * x, (v - .5) * d, .003 + h * (1 - (1 - min(1, u * 5)) ** 3) * (1 - .35 * u) + .002 * math.sin(u * 3), x, v * d
            ob.grid(pg, 14, 1, 'paper', Q, flip=s < 0); ob.box((min(0, s * (w + .004)), -d / 2 - .004, 0), (max(0, s * (w + .004)), d / 2 + .004, .003), 'cover.b', .0005, M=Q)
            for v, fl in ((0, s > 0), (1, s < 0)): P = [pg(k / 14, v) for k in range(15)]; ob.mesh([p[:3] for p in P] + [(p[0], p[1], .003) for p in P], [[k, k + 1, 16 + k, 15 + k] if not fl else [k + 1, k, 15 + k, 16 + k] for k in range(14)], 'paper', Q)
            a, b = pg(1, 0), pg(1, 1); q = [a[:3], b[:3], (b[0], b[1], .003), (a[0], a[1], .003)]; ob.quad(q if s < 0 else q[::-1], 'paper', M=Q)


def book_row(S, o, i=0):
    """книги корешками наружу: at — левый нижний угол ряда (если смотреть из комнаты), items [[толщина, высота, глубина, обложка, наклон], …]"""
    M = wall_frame(o['wall'], o['at'][1] * m if o['wall'] in 'ns' else o['at'][0] * m); s = -1 if o['wall'] in 'se' else 1; x = (o['at'][0] if o['wall'] in 'ns' else o['at'][1]) * m; z = o['at'][2] * m; ob = Obj(o['id'], o['room'], o.get('name', 'Книги'), M=M)
    for t, h, d, c, a in o['items']:
        t, h, d = t * m, h * m, d * m; Q = T((x, .0, z)) @ Ry(a * s) if a else T((x, 0, z)); e = .0015; X = lambda p, q: (min(s * p, s * q), max(s * p, s * q))
        if a: Q = T((x + s * h * math.sin(math.radians(a)) * 0, 0, z)) @ Ry(-a * s) if a < 0 else T((x + s * (h * math.sin(math.radians(a)) + .001), 0, z)) @ Ry(-a * s)
        for p, q in ((0, e), (t - e, t)): u, v = X(p, q); ob.box((u, -d, 0), (v, 0, h), c, .0004, M=Q, skip='-z')
        u, v = X(e, t - e); ob.box((u, -.003, 0), (v, 0, h), c, .0008, M=Q, skip='-y-z'); ob.box((u, -d + .004, .003), (v, -.003, h - .003), 'paper', 0, M=Q, skip='+y-z')
        if c in SPINE:                                          # название читается сверху вниз
            i, wd = SPINE[c]; w = (v - u) * wd; k = (u + v) / 2; v0, v1 = .5 - (i + 1) / 8 + .012, .5 - i / 8 - .012; v0, v1 = (v0, v1) if s > 0 else (v1, v0); ob.quad([(k + w / 2, .0004, h * .14), (k - w / 2, .0004, h * .14), (k - w / 2, .0004, h * .84), (k + w / 2, .0004, h * .84)], 'print', [(.98, v1), (.98, v0), (.02, v0), (.02, v1)], M=Q)
        x += s * (t + .0012)


SPINE = {'cover.w': (0, .42), 'cover.g': (1, .72), 'cover.s': (2, .5)}
VASE = {'bottle': [(0, 0), (.030, 0), (.046, .008), (.060, .030), (.0665, .062), (.063, .098), (.050, .130), (.032, .155), (.019, .172), (.0145, .190), (.0150, .208), (.0175, .213), (.0150, .215), (.0115, .207), (.0110, .185), (0, .18)],
        'carafe': [(0, 0), (.040, 0), (.058, .010), (.075, .040), (.078, .066), (.068, .098), (.044, .124), (.026, .145), (.0215, .175), (.022, .232), (.0245, .238), (.0215, .240), (.0185, .232), (.018, .16), (0, .15)],
        'turnip': [(0, 0), (.020, 0), (.022, .003), (.020, .010), (.026, .018), (.060, .048), (.061, .052), (.040, .078), (.022, .084), (.020, .083), (0, .070)],
        'neck': [(0, 0), (.028, 0), (.032, .003), (.044, .022), (.044, .026), (.020, .058), (.0125, .080), (.0125, .112), (.0135, .114), (.0105, .114), (.010, .080), (0, .075)],
        'pot': [(0, 0), (.118, 0), (.124, .006), (.135, .300), (.133, .304), (.124, .304), (.121, .270), (0, .268)]}


def vase(S, o, i=0):
    """ваза по профилю kind; leaves — оливковая ветка, dry — сухоцветы"""
    k = o.get('scale', 1); ob = Obj(o['id'], o['room'], o.get('name', 'Ваза'), M=place(o)); P = [(r * k, z * k) for r, z in VASE[o['kind']]]; ob.lathe(P, o['mat'], seg=40)
    if o['kind'] == 'pot': ob.lathe([(0, .272 * k), (.1215 * k, .272 * k)][::-1], 'soil', seg=32)
    if o.get('leaves'): olive(ob, P[-1][1], kit.seed(o, 100), o['leaves'])


def olive(ob, z0, seed, H=.42, n=6):
    """ветки оливы: тонкие стебли и узкие листья парами"""
    R = random.Random(seed)
    for k in range(n):
        a = 2 * pi * k / n + R.uniform(-.5, .5); sp = R.uniform(.10, .30); h = H * R.uniform(.7, 1.1); P = []
        for j in range(8): t = j / 7; P.append(Vector((math.cos(a) * sp * t ** 1.6 + R.uniform(-.004, .004) * (j > 2), math.sin(a) * sp * t ** 1.6 + R.uniform(-.004, .004) * (j > 2), z0 + .05 * t + h * t * (1 - .12 * t))))
        ob.tube(P, .0013, 'wood.branch', 5)
        for j in range(3, 8):
            for q in range(3 if j < 7 else 4):
                c = P[j].lerp(P[j - 1], R.random() * .9); an = R.uniform(0, 2 * pi); el = R.uniform(.1, 1.1); d = Vector((math.cos(an) * math.cos(el), math.sin(an) * math.cos(el), math.sin(el))); L = R.uniform(.036, .058); w = L * .13; sd = d.cross(Vector((0, 0, 1))).normalized(); up = sd.cross(d)
                V = [c, c + d * L * .35 + sd * w + up * .002, c + d * L * .7 + sd * w * .8 + up * .003, c + d * L, c + d * L * .7 - sd * w * .8 + up * .003, c + d * L * .35 - sd * w + up * .002]; ob.mesh(V, [[0, 1, 2, 3, 4, 5]], 'leaf.olive'); ob.mesh([v - up * .0004 for v in V], [[5, 4, 3, 2, 1, 0]], 'leaf.olive')


def twist(S, o, i=0):
    """белая витая ваза с сухоцветами"""
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); r, h = o['d'] * m / 2, o['h'] * m; N = 9
    def f(u, v): a = 2 * pi * u; q = r * (.86 + .14 * abs(math.sin((a * N + v * 5.2) / 2)) ** .7) * (1 - .10 * (2 * v - 1) ** 2); return q * math.cos(a), q * math.sin(a), v * h, a * r, v * h
    ob.grid(f, 90, 14, 'ceramic'); ob.lathe([(r * .84, h - .001), (r * .70, h), (r * .66, h - .05), (0, h - .06)], 'ceramic', seg=36); R = random.Random(kit.seed(o, 100)); H = o.get('dry', 420) * m
    for k in range(9):
        a = 2 * pi * k / 9 + R.uniform(-.3, .3); sp = R.uniform(.03, .13); hh = H * R.uniform(.55, 1.05); P = [Vector((math.cos(a) * sp * t ** 1.5 + R.uniform(-.003, .003), math.sin(a) * sp * t ** 1.5 + R.uniform(-.003, .003), h - .05 + hh * t)) for t in [j / 6 for j in range(7)]]; ob.tube(P, .0016, 'dry', 5)
        for j in (4, 5, 6):
            c = P[j]
            for q in range(13): an, el = R.uniform(0, 2 * pi), R.uniform(-.2, 1.4); L = R.uniform(.022, .042) * (1.2 if j == 6 else .8); d = Vector((math.cos(an) * math.cos(el), math.sin(an) * math.cos(el), math.sin(el))); ob.tube([c, c + d * L * .6 + Vector((0, 0, .002)), c + d * L], .0011, 'dry', 3, False)


def bowl(S, o, i=0):
    """тёмная чаша на ножке с яблоками"""
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); r = o['d'] * m / 2; k = r / .13; ob.lathe([(x * k, z * k) for x, z in ((0, 0), (.060, 0), (.062, .003), (.058, .030), (.075, .040), (.110, .064), (.130, .100), (.1305, .104), (.127, .105), (.106, .072), (.070, .050), (0, .046))], 'ceramic.dark', seg=48)
    pr = [(0, .006), (.012, .002), (.026, .006), (.036, .022), (.037, .038), (.030, .054), (.016, .061), (.006, .057), (0, .054)]; R = random.Random(3)
    for a, q, z in ((20, .068, .060), (95, .066, .062), (165, .070, .060), (240, .066, .061), (305, .070, .062), (60, .020, .102), (200, .030, .106), (o.get('off', 330), .175, .0)): t = R.uniform(-28, 28) if z else 14; M = T((q * k * math.cos(math.radians(a)), q * k * math.sin(math.radians(a)), z * k)) @ Rz(R.uniform(0, 360)) @ Rx(t) @ Matrix.Scale(k * R.uniform(.92, 1.06), 4); ob.lathe(pr, 'fruit', seg=20, M=M); ob.tube([M @ Vector((0, 0, .052)), M @ Vector((.003, .001, .071))], .0011, 'wood.branch', 5)


def cup(S, o, i=0):
    """чашка с блюдцем"""
    ob = Obj(o['id'], o['room'], o.get('name', 'Чашка'), M=place(o)); K = o.get('mat', 'ceramic.dark'); ob.lathe([(0, 0), (.034, 0), (.050, .006), (.072, .013), (.0735, .0155), (.071, .0155), (.048, .0095), (0, .008)], K, seg=40); ob.lathe([(.0725, .0158), (.0735, .0158), (.0735, .0148)], 'metal.brass', seg=40)
    ob.lathe([(0, .009), (.022, .009), (.027, .012), (.038, .034), (.042, .062), (.0405, .063), (.036, .035), (.034, .052)], K, seg=36); ob.lathe([(0, .053), (.0385, .053)][::-1], 'coffee', seg=28); ob.tube(fillet([(.040, 0, .052), (.060, 0, .050), (.058, 0, .028), (.036, 0, .026)], .012), .0032, K, 8)


def jar(S, o, i=0):
    """банка с плетёной крышкой рядом и маленькая деревянная чаша"""
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); ob.lathe([(0, 0), (.040, 0), (.046, .010), (.047, .014), (.047, .098), (.045, .100), (.042, .098), (.042, .070), (0, .068)], 'ceramic', seg=36); ob.lathe([(0, 0), (.046, 0), (.047, .002), (.047, .010), (.045, .012), (0, .012)], 'wicker', seg=36, M=T((.078, .035, .046)) @ Rz(18) @ Ry(-76)); d = o.get('second', 170) * m
    ob.lathe([(0, 0), (.018, 0), (.019, .016), (.014, .022), (.030, .034), (.036, .044), (.033, .052), (.024, .056), (.026, .062), (.022, .062), (.018, .052), (0, .040)], 'wood', (d, 0, 0), 30)


# ------------------------------------------------------------------ светильники

def chandelier(S, o):
    """люстра над столом: шесть рифлёных плафонов на горизонтальной штанге"""
    M = place(o); z = o['at'][2] * m; H = S.hroom(o['room']); n, w, h = o['n'], o['w'] * m, o['h'] * m; L = n * w; rid = o['room']; K = 'metal.black'; ob = Obj(o['id'], rid, o['name'], M=M, group=o['group'], lamp=1); a = L / 2 + .055
    ob.tube([(-a, 0, 0), (a, 0, 0)], .006, K, 10)
    for s in (-1, 1): x = s * (a - .025); ob.tube([(x, 0, .0), (x, 0, H - z)], .0016, K, 6, False); ob.lathe([(0, H - z - .030), (.044, H - z - .030), (.046, H - z - .028), (.046, H - z)], K, (x, 0, 0), 28); ob.lathe([(0, -.012), (.011, -.012), (.011, .016), (0, .016)], K, (x, 0, 0), 14)
    e = Obj(o['id'] + '.bulb', rid, o['name'], 'emit', M=M, group=o['group'])
    R, c0, q0 = h / 2, h * .30, w / 2 - .0045; pr = [(.026, -q0), (R - c0, -q0)] + [(R - c0 + c0 * math.sin(t), -q0 + c0 * (1 - math.cos(t))) for t in (pi / 2 * i / 6 for i in range(1, 7))]; pr += [(r, -x) for r, x in pr[::-1]]; F = 44
    for k in range(n):
        c = -L / 2 + (k + .5) * w
        for q in range(2):                         # рифлёное стекло: светлые гребни и чуть более тёмные канавки между ними
            V, G = [], []; a0, a1 = (0, .74) if q == 0 else (.74, 1)
            for i in range(F):
                for r, x in pr:
                    for w_ in (a0, a1): a = 2 * pi * (i + w_) / F; V.append((c + x, r * math.cos(a), r * math.sin(a)))
                g = i * 2 * len(pr); G += [(g + 2 * j, g + 2 * j + 1, g + 2 * j + 3, g + 2 * j + 2) for j in range(len(pr) - 1)]
            e.mesh(V, G, 'emit.glass' if q == 0 else 'emit.rib')
        light('POINT', o['group'], M @ Vector((c, 0, 0)), o['watt'] / n, 2700, size=h * .5, room=rid)
        if k: ob.lathe([(0, -.0065), (.030, -.0065), (.030, .0065), (0, .0065)], 'metal.copper', seg=28, M=T((c - w / 2, 0, 0)) @ Ry(90))
    for s in (-1, 1): ob.lathe([(0, -.007), (.026, -.007), (.026, .007), (0, .007)], K, seg=28, M=T((s * (L / 2 + .003), 0, 0)) @ Ry(90))


def pendant_disc(S, o):
    """подвес у кровати: травертиновый диск на чёрной штанге"""
    x, y, z = [v * m for v in o['at']]; r, t = o['d'] * m / 2, o['t'] * m; rid = o['room']; H = S.hroom(rid); ob = Obj(o['id'], rid, o['name'], group=o['group'], lamp=1); ob.lathe([(r - .012, .004), (r - .003, 0), (r, .003), (r, t - .003), (r - .003, t), (0, t)], 'travertine', (x, y, z), 56); ob.cyl((x, y), .0055, z + t, H, 'metal.black', 12); ob.cyl((x, y), .05, H - .022, H - .0005, 'metal.black', 28); ob.cyl((x, y), .013, z + t, z + t + .05, 'metal.black', 16)
    e = Obj(o['id'] + '.bulb', rid, o['name'], 'emit', group=o['group']); e.lathe([(0, .004), (r - .012, .004)], 'emit.decor', (x, y, z), 48); light('SPOT', o['group'], (x, y, z - .004), o['watt'], 2700, (x, y, 0), size=r * .7, spot=150, blend=.6, room=rid)


def table_lamp(S, o):
    """настольная лампа: каменное основание-цилиндр и тканевый абажур"""
    M = place(o); rid = o['room']; r0, h0, r1, h1, z1 = [v * m for v in (o['base'][0] / 2, o['base'][1], o['shade'][0] / 2, o['shade'][1], o['shade'][2])]; ob = Obj(o['id'], rid, o['name'], M=M, group=o['group'], lamp=1); ob.cyl((0, 0), r0, 0, h0, o.get('mat', 'travertine'), 40, .003); ob.cyl((0, 0), .006, h0, z1 + h1 * .6, 'metal.black', 10)
    e = Obj(o['id'] + '.bulb', rid, o['name'], 'emit', M=M, group=o['group']); e.lathe([(r1, z1), (r1 * o.get('taper', 1), z1 + h1)], 'emit.shade', seg=48); e.lathe([(r1 * o.get('taper', 1) - .002, z1 + h1), (r1 - .002, z1)], 'emit.shade', seg=48)
    for s in (1, -1): light('SPOT', o['group'], M @ Vector((0, 0, z1 + h1 / 2)), o['watt'] * .32, 2700, M @ Vector((0, 0, z1 + h1 / 2 - s)), size=.03, spot=2 * math.degrees(math.atan(r1 / (h1 / 2))), blend=.25, room=rid)
    light('POINT', o['group'], M @ Vector((0, 0, z1 + h1 / 2)), o['watt'] * .36, 2700, size=r1 * 1.03, room=rid)


# ------------------------------------------------------------------ кухонная мелочь и техника

def paper_bag(S, o, i=0):
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); w, d, h = .062, .036, .20; V = [(-w, -d, 0), (w, -d, 0), (w, d, 0), (-w, d, 0), (-w, -d, h * .72), (w, -d, h * .72), (w, d, h * .72), (-w, d, h * .72), (-w * .98, -.004, h), (w * .98, -.004, h), (w * .98, .004, h), (-w * .98, .004, h)]
    ob.mesh(V, [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 9, 8], [5, 6, 10, 9], [6, 7, 11, 10], [7, 4, 8, 11], [8, 9, 10, 11]], 'kraft'); ob.quad([(-w * .7, -d - .0006, h * .16), (w * .7, -d - .0006, h * .16), (w * .7, -d - .0006, h * .58), (-w * .7, -d - .0006, h * .58)], 'cover.b')
    ob.lathe([(0, 0), (.020, 0), (.030, .012), (.034, .030), (.031, .044), (.028, .044), (.030, .030), (0, .010)], 'wood', (.115, .01, 0), 28)


def coffee_machine(S, o, i=0):
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); w, d, h = [v * m / 2 for v in o['size']]; h *= 2; K, G, C = 'plastic.black', 'metal.graphite', 'metal.steel'; ob.box((-w, -d, 0), (w, d * .95, .045), K, .004, 2, skip='-z'); ob.box((-w, -d, .045), (w, -d * .1, h), K, .006, 2, skip='-z'); ob.box((-w, -d * .1, h * .62), (w, d * .9, h), G, .006, 2); ob.box((-w * .85, d * .9, h * .72), (w * .85, d * .9 + .002, h * .94), 'glass.black', 0, skip='-y')
    ob.box((-.03, d * .3, h * .46), (.03, d * .7, h * .62), C, .004, 2); ob.box((-w * .8, -d * .05, .045), (w * .8, d * .9, .050), C, .001); ob.lathe([(0, 0), (.026, 0), (.036, .02), (.038, .055), (.035, .055), (.032, .02), (0, .008)], 'wood', (0, d * .5, .051), 24); ob.box((-w, -d * .9, h), (w, d * .2, h + .035), 'glass.black', .003, skip='-z')


def bottles(S, o, i=0):
    """баночки и бутылки на полке: items [[dx, dy, r, h, материал, крышка], …]"""
    ob = Obj(o['id'], o['room'], o['name'], M=place(o))
    for x, y, r, h, mt, cp in o['items']: x, y, r, h = x * m, y * m, r * m, h * m; ob.lathe([(0, 0), (r * .92, 0), (r, r * .08), (r, h * .74), (r * .6, h * .84), (r * .6, h * .88), (0, h * .88)] if cp else [(0, 0), (r * .9, 0), (r, r * .1), (r, h), (r * .9, h), (r * .88, h * .3), (0, h * .28)], mt, (x, y, 0), 24); ob.cyl((x, y), r * .66, h * .86, h, cp, 20) if cp else 0


# ------------------------------------------------------------------ растение
def ficus(S, o):
    """фикус с рендеров: стебли веером из одного кашпо, на концах розетки крупных листьев. stems — [[dx, dy, высота розетки, листьев]] от центра кашпо; pot — [d, h, материал, d низа]"""
    x, y = [v * m for v in o['at']]; R = random.Random(kit.seed(o, 9973)); d, h, pm, d1 = (*o.get('pot', [330, 330, 'ceramic.dark', 300]), None)[:4]; r, r1, h = d * m / 2, (d1 or d) * m / 2, h * m; pot = Obj(o['id'] + '-pot', o['room'], 'Кашпо'); L0 = o.get('leaf', 235) * m
    pot.lathe([(0, 0), (r1 - .006, 0), (r1, .006), (r, h - .006), (r - .004, h), (r - .012, h), (r - .014, h - .035), (0, h - .035)], pm, (x, y, 0), 48); pot.lathe([(0, 0), (r - .014, 0)][::-1], 'soil', (x, y, h - .034), 32)
    ob = Obj(o['id'], o['room'], o['name'], M=T((x, y, 0)) @ Rz(o.get('rot', 0)), lmw=.55); lo = Vector(o.get('keep', [-9e3, -9e3])) * m; hi = Vector(o.get('keep2', [9e3, 9e3])) * m; back = (T((x, y, 0)) @ Rz(o.get('rot', 0))); inv = back.inverted()
    for i, (dx, dy, hz, n) in enumerate(o['stems']):
        a = 2 * pi * i / len(o['stems']) + .6; p0 = Vector((math.cos(a) * r * .35, math.sin(a) * r * .35, h - .05)); p3 = Vector((dx * m, dy * m, hz * m)); p1 = p0 + Vector((0, 0, (p3.z - p0.z) * .45)); p2 = p3 - Vector((dx * m * .25, dy * m * .25, (p3.z - p0.z) * .35)); C = []
        for k in range(13): t = k / 12; C.append(p0 * (1 - t) ** 3 + p1 * 3 * t * (1 - t) ** 2 + p2 * 3 * t * t * (1 - t) + p3 * t ** 3)
        ob.tube(C, .0085 if hz > 600 else .0065, 'stem', 8); D = (C[-1] - C[-3]).normalized()
        for k in range(n):
            t = (k + .5) / n; yaw = k * 2.39996 + R.uniform(-.2, .2); up = 80 - 96 * t ** 1.05 + R.uniform(-7, 7); L = L0 * (.72 + .34 * math.sin(pi * min(1, t * 1.15) ** .8)) * R.uniform(.9, 1.08); w = L * R.uniform(.40, .47); base = C[-1] - D * (.012 + .14 * t * (hz / 1500)); st = L * .20; bend = R.uniform(.5, 1.0) * (.35 + .9 * t); tw = R.uniform(-.35, .35)
            d2 = Vector((math.cos(yaw), math.sin(yaw), 0)); e = math.radians(up); q, z, g = 0, 0, e; P = [(0, 0)]; N = 7
            for j in range(N): g -= bend / N; q += math.cos(g) * (L + st) / N; z += math.sin(g) * (L + st) / N; P.append((q, z))
            s2 = Vector((-d2.y, d2.x, 0)); G = [base + d2 * a_ + Vector((0, 0, b_)) for a_, b_ in P]
            wq = [back @ g_ for g_ in G]                         # не проткнуть стены угла: кончик прижимается к границе
            for g_, w_ in zip(G, wq): c = inv @ Vector((min(max(w_.x, lo.x), hi.x), min(max(w_.y, lo.y), hi.y), w_.z)); g_.x, g_.y = c.x, c.y
            def at(v): f = v * N; j = min(int(f), N - 1); return G[j].lerp(G[j + 1], f - j)
            ob.tube([at(0), at(st / (L + st) * .55), at(st / (L + st) * 1.1)], .0022, 'stem', 5, False)
            def f(u, v):
                a = st / (L + st) + v * (1 - st / (L + st)); c = at(a); c1 = at(min(1, a + .04)); c0 = at(max(0, a - .04)); tg = (c1 - c0).normalized(); nn = s2.cross(tg).normalized() * -1; b = (s2 * math.cos(tw * v) + nn * math.sin(tw * v)); wd = w / 2 * max(0, math.sin(pi * min(1, v * .95 + .03) ** 1.45)) ** .62; k = 2 * u - 1; p = c + b * (k * wd) + nn * (abs(k) ** 1.3 * wd * .28 + .004 * math.sin(v * 19 + yaw) * abs(k)); return p.x, p.y, p.z, u, v
            ob.grid(f, 4, 7, 'leaf', uvm=1)


def boots(S, o, i=0):
    """пара зашнурованных ботинок, носком к +y; h — высота голенища, gap — расстояние между осями"""
    A = place(o); ob = Obj(o['id'], o['room'], o['name'], M=A); k = o.get('len', 290) / 290; h = round(o.get('h', 160) / k); g = o.get('gap', 170) * m / 2; U, B, W, L = o.get('mat', 'leather.brown'), 'plastic.black', 'leather.tan', 'lace.red'
    def cr(P, n, closed=False):                                # гладкая кривая через точки
        q = len(P); out = []
        for i in range(q if closed else q - 1):
            a, b, c, d = [P[j % q] if closed else P[max(0, min(q - 1, j))] for j in (i - 1, i, i + 1, i + 2)]
            for t in [t / n for t in range(n)]: out.append(tuple(.5 * (2 * y + (z - x) * t + (2 * x - 5 * y + 4 * z - w) * t * t + (3 * y - x - 3 * z + w) * t ** 3) for x, y, z, w in zip(a, b, c, d)))
        return out if closed else out + [tuple(P[-1])]
    foot = cr([(0, 0), (26, 8), (34, 35), (35, 90), (41, 130), (47, 190), (45, 230), (33, 268), (10, 290), (-15, 288), (-38, 262), (-47, 225), (-45, 190), (-33, 130), (-31, 90), (-34, 35), (-26, 8)], 4, True)
    # сечения от носка к голенищу: сдвиг вбок, нижняя точка (вдоль, вверх), верхняя точка, полуширина. Плоскость сечения поворачивается от носка к щиколотке
    sec = cr([(-3, 284, 28, 284, 42, 8), (-3, 276, 23, 276, 53, 28), (-2, 252, 23, 252, 65, 42), (0, 212, 23, 216, 76, 48), (1, 165, 23, 181, 90, 46), (1, 110, 23, 154, 107, 43), (1, 55, 23, 136, 122, 40), (0, 14, 27, 126, 132, 37), (0, 8, 60, 121, 140, 37), (0, 12, 95, 118, 147, 38), (0, 16, 130, 116, 153, 40), *[(0, 17, z, 115, z + 4, 41) for z in range(165, h - 20, 30)], (0, 18, h, 116, h, 42)], 3); N = 28          # шов развёртки снизу и сзади
    for s in (-1, 1):
        M = T((s * g, 0, 0)) @ Rz(s * -o.get('turn', 3)) @ Matrix.Scale(k, 4); outl = lambda d: [(s * x * m * (.95 + d / 40), y * m * (.985 + d / 150) - d * m) for x, y in foot][::s]
        ob.prism(outl(0), 0, .013, B, .002, 2, M=M); ob.prism(outl(1.5), .013, .025, W, .003, 2, M=M); V, F, R = [], [], []
        for cx, y0, z0, y1, z1, a in sec:
            y, z, b, t = (y0 + y1) / 2, (z0 + z1) / 2, math.hypot(y1 - y0, z1 - z0) / 2, math.atan2(y1 - y0, z1 - z0); q = []
            for i in range(N + 1): f = 2 * pi * i / N - pi / 2; c, h = math.cos(f), math.sin(f); c = math.copysign(abs(c) ** .82, c); h = math.copysign(abs(h) ** .9, h); q.append((s * (cx + a * c) * m, (y + b * h * math.sin(t)) * m, max(.023, (z + b * h * math.cos(t)) * m)))
            V += q; R.append(q[N // 2])
        n = len(sec); w = N + 1; top = V[-w:]; c = [sum(p[i] for p in top[1:]) / N for i in range(3)]; V += [(c[0] + (p[0] - c[0]) * .88, c[1] + (p[1] - c[1]) * .88, p[2] + .001) for p in top] + [(c[0] + (p[0] - c[0]) * .8, c[1] + (p[1] - c[1]) * .8, p[2] - .05) for p in top]
        for j in range(n + 1):
            for i in range(N): q = [j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i]; F.append(q if s > 0 else q[::-1])
        F += [list(range(N))[::-1 if s > 0 else 1]]; l = [0]
        for i in range(1, n + 2): l.append(l[-1] + .012)
        ob.mesh(V, F, U, M=M, uvs=[(i / N * .26, l[j]) for j in range(n + 2) for i in range(w)]); ob.mesh(V[-N:], [list(range(N))[:: 1 if s > 0 else -1]], 'dark', M=M)
        up = [Vector(p) for p in R[12:25:2]]                   # подъём: шнурки крест-накрест и бант
        for i in range(len(up) - 1):
            a, b = up[i], up[i + 1]; d = (b - a).normalized(); nn = Vector((0, -d.z, d.y)); nn = nn if nn.y > 0 else -nn
            for e in (-1, 1): ob.tube([a + Vector((e * .017, 0, 0)) - nn * .002, (a + b) / 2 + nn * (.0035 + .001 * e), b + Vector((-e * .017, 0, 0)) - nn * .002], .0019, L, 6, M=M)
        a = up[-1]
        for e in (-1, 1):
            ob.tube(cr([(a.x, a.y + .003, a.z), (a.x + e * .018, a.y + .010, a.z + .006), (a.x + e * .030, a.y + .012, a.z - .004), (a.x + e * .018, a.y + .013, a.z - .012), (a.x, a.y + .006, a.z - .001)], 4), .0017, L, 6, M=M)
            ob.tube(cr([(a.x, a.y + .004, a.z), (a.x + e * .012, a.y + .014, a.z - .014), (a.x + e * .020, a.y + .022, a.z - .034)], 4), .0017, L, 6, M=M)
