"""Спальни: кровати, письменный стол, рабочее кресло, техника, пуф, зеркало-лампа, подвес. Миллиметры, место — "at": [x, y, z], поворот — "rot" (0: лицом к +y)."""
import math, random
import kit
from mathutils import Matrix, Vector, noise as mnoise
from kit import Obj, fillet, rrect, light
from parts import Rx, Ry, Rz, T
from soft import place, pebble, pad, rod, slabrot

m = .001
pi = math.pi
K, G, CR = 'metal.black', 'metal.graphite', 'fabric.cream'


def ribbon(ob, pts, w, t, mat, M=None):
    """гнутая полоса шириной w вдоль x: pts — линия (y, z) по лицевой стороне, t — толщина внутрь"""
    n = len(pts); P = [Vector((0, *p)) for p in pts]; N = []
    for i in range(n): d = (P[min(i + 1, n - 1)] - P[max(i - 1, 0)]).normalized(); N.append(Vector((0, -d.z, d.y)))
    A, B = P, [p + q * t for p, q in zip(P, N)]; C = A + B[::-1]; k = len(C); V = [(s * w / 2, c.y, c.z) for s in (-1, 1) for c in C]
    ob.mesh(V, [[i, (i + 1) % k, k + (i + 1) % k, k + i] for i in range(k)] + [[i + 1, i, k - 1 - i, k - 2 - i] for i in range(n - 1)] + [[k + i, k + i + 1, 2 * k - 2 - i, 2 * k - 1 - i] for i in range(n - 1)], mat, M)


# ------------------------------------------------------------------ кровати

def quilt(ob, x0, x1, z0, z1, y, t, mat, r=.045, seed=1, nu=84, nv=22):
    """мягкая панель изголовья лицом к +y: скруглена к краям, от верхнего края идут заломы стянутой ткани"""
    R = random.Random(seed * 31); off = Vector((seed * 3.7, seed * 1.3, 0)); q = (0, .05, .2, .5, 1); w = x1 - x0; N = round(w / .062)
    cr = [(x0 + r + (w - 2 * r) * (i + R.uniform(.05, .95)) / N, R.uniform(-.35, .35), R.uniform(.045, .15), R.uniform(.005, .010), R.uniform(.004, .0098)) for i in range(N)]      # x, уклон, длина, ширина, глубина
    def knots(a, b, n, top=1): e = [a + r * k for k in q]; f = [b - r * k for k in q[::-1]]; k = n - 2 * len(q) + 1; return e + [e[-1] + (f[0] - e[-1]) * (((i + 1) / (k + 1)) ** top) for i in range(k)] + f
    X, Z = knots(x0, x1, nu), knots(z0, z1, nv, .55); c = lambda d: math.sqrt(max(0, 1 - (1 - min(d / r, 1)) ** 2))
    def f(u, v):
        x, z = X[round(u * nu)], Z[round(v * nv)]; h = z1 - z; e = c(min(x - x0, x1 - x)) * c(min(z - z0, h)); d = 0
        for a, sl, L, wd, dp in cr:
            if h < L * 1.6: k = (x - a - sl * h) / wd; d -= dp * math.exp(-k * k) * math.exp(-(h / L) ** 2 * 1.4); d += dp * .45 * math.exp(-(abs(k) - 1.9) ** 2) * math.exp(-(h / L) ** 2 * 1.4)
        return x, y + e * (t + .0035 * mnoise.noise(Vector((x * 3, z * 3, 4)) + off) + d), z, x, z
    ob.grid(f, nu, nv, mat, flip=True)


def bed(S, o):
    """мягкая кровать. Ноль — у стены посередине, y к ногам. body [ширина, y0, y1, z0, z1, скругление], mattress [ширина, y0, y1, верх], heads — панели изголовья; постель приходит из bedding.py"""
    M = place(o); F = o['mat']; ob = Obj(o['id'], o['room'], o['name'], M=M); w, y0, y1, z0, z1, R = [v * m for v in o['body']]; a = w / 2
    pebble(ob, -a, y0, a, y1, z0, z1, F, R=R, rt=.026, rb=.020, dome=0, n=7)
    for s in (-1, 1): ob.tube([(s * (a + .0002), y1 - .13, z0 + .018), (s * (a + .0002), y1 - .13, z1 - .022)], .0016, F, 6, False)     # шов у переднего угла
    for x in (-a * .72, a * .72):
        for y in (y0 + .12, y1 - .30): ob.box((x - .10, y, 0), (x + .10, y + .20, z0 + .004), 'plastic.black', .003, skip='-z+z')
    hb = Obj(o['id'] + '-head', o['room'], 'Мягкое изголовье', M=M)
    for i, h in enumerate(o['heads']):
        b = h['w'] * m / 2; p, q = [v * m for v in h['y']]; c, d = [v * m for v in h['z']]; n = h.get('pads', 0)
        e = min(.016, (q - p) * .4); pebble(hb, -b, -d, b, -c, p, q, F, R=h.get('r', 26) * m, rt=e, rb=e, dome=0, n=7, M=Rx(-90))
        if n:
            t = h['padt'] * m; u = 2 * b / n; e = .004
            for k in range(n): x0, x1 = -b + k * u + e, -b + (k + 1) * u - e; quilt(hb, x0, x1, c + .02, d - .004, q - .002, t, F, seed=k + 2)
    X, my0, my1, top = [v * m for v in o['mattress']]; o['frame'] = dict(M=M, x=0, y=my0, z=z1)


def bolster(S, o):
    """валик вдоль x: at — точка опоры, d — диаметр, L — длина; торцы стянуты сборкой"""
    r, L = o['d'] * m / 2, o['L'] * m; M = place(o) @ T((0, 0, r - .004)); ob = Obj(o['id'], o['room'], o['name'], M=M); mt = o['mat']; P = [(.0006, .004), (.012, .0036), (r * .25, .0026), (r * .45, .0018), (r * .80, .0030), (r * .95, .010), (r, .024)]; n = 72; R = random.Random(kit.seed(o, 99)); off = Vector((R.random() * 9, R.random() * 9, 0))
    def side(u, v):
        a = 2 * pi * u; x = -L / 2 + .024 + v * (L - .048); q = r + (0 < v < 1) * (.0035 * mnoise.noise(Vector((math.cos(a) * 1.3, math.sin(a) * 1.3, x * 5)) + off) + .0018 * math.sin(a * 23 + x * 4) * math.exp(-min(v, 1 - v) * L / .05)); return x, q * math.cos(a), q * math.sin(a), a * r, x
    ob.grid(side, n, 18, mt)
    for s in (-1, 1):
        def cap(u, v): q, d = P[round(v * (len(P) - 1))]; a = 2 * pi * u; g = .0016 * math.sin(a * 12 + s) * math.exp(-((q - r * .45) / (r * .28)) ** 2); return s * (L / 2 - d + g), q * math.cos(a), q * math.sin(a), q * math.cos(a), q * math.sin(a)
        ob.grid(cap, n, len(P) - 1, mt, flip=s > 0)


def star_cushion(S, o):
    """подушка, стянутая к середине: четыре глубокие складки к углам"""
    w, h, t = [v * m for v in o['size']]; M = place(o) @ T((0, 0, h * .47 * math.sin(math.radians(o['lean'])))) @ Rx(180 - o['lean']) @ Ry(180) @ Rz(o.get('roll', 0)); ob = Obj(o['id'], o['room'], o['name'], M=M, weld=True, lmflat=1.35); N = 64; off = Vector((3.1, 7.7, 0)); e = lambda v: math.copysign(1 - (1 - abs(v)) ** 1.35, v)
    def f(sg):
        def g(u, v):
            a, b = e(2 * u - 1), e(2 * v - 1); r = max(abs(a), abs(b)); pin = lambda q: 1 - .10 * (1 - q * q); x, y = a * w / 2 * pin(b), b * h / 2 * pin(a); z = t / 2 * (max(0, 1 - a ** 4) * max(0, 1 - b ** 4)) ** .5
            if sg > 0:
                c, d = a - .06, b + .22; d2 = abs(abs(c) - abs(d) * .94) * .7; q = math.hypot(c, d); z += t * (.10 * (1 - r) - .16 * math.exp(-(d2 / .046) ** 1.3) * math.exp(-(q / .85) ** 2) * (1 - r) ** .3 - .13 * math.exp(-(q / .11) ** 2)) + .004 * mnoise.noise(Vector((a * 4, b * 4, 0)) + off) * (1 - r)
            return x, y, sg * max(z, .0), x + (0 if sg > 0 else 2), y
        return g
    ob.grid(f(1), N, N, o['mat']); ob.grid(f(-1), N // 2, N // 2, o['mat'], flip=True)
    ob.tube([(*f(1)(*q)[:2], 0) for q in [(k / 24, 0) for k in range(24)] + [(1, k / 24) for k in range(24)] + [(1 - k / 24, 1) for k in range(24)] + [(0, 1 - k / 24) for k in range(25)]], .0030, o['mat'], 6, False)


# ------------------------------------------------------------------ рабочее место

def desk(S, o):
    """стол с подъёмными опорами: чёрная столешница, две стойки на лапах"""
    M = place(o); L, W, H = [v * m for v in o['size']]; ob = Obj(o['id'], o['room'], o['name'], M=M); B = o.get('mat', 'lacquer.black'); t = .012; a = rrect(-L / 2, -W / 2, L / 2, W / 2, .035, 6); b = rrect(-L / 2 + .035, -W / 2 + .035, L / 2 - .035, W / 2 - .035, .015, 6); n = len(a)
    ob.prism(a, H - t, H, B, .002, 2, bottom=False); ob.mesh([(x, y, H - t) for x, y in a] + [(x, y, H - .030) for x, y in b], [[(i + 1) % n, i, n + i, n + (i + 1) % n] for i in range(n)] + [[2 * n - 1 - i for i in range(n)]], B)
    for s in (-1, 1):
        x = s * (L / 2 - .125); ob.box((x - .035, -.03, .02), (x + .035, .03, H - .055), K, .003, 2, skip='-z'); ob.box((x - .035, -W / 2 + .02, .004), (x + .035, W / 2 - .02, .030), K, .006, 2); ob.box((x - .025, -W / 2 + .05, H - .058), (x + .025, W / 2 - .05, H - .030), K, .002, skip='+z')
        for y in (-W / 2 + .05, W / 2 - .05): ob.cyl((x, y), .018, 0, .005, 'plastic.black', 14)
    ob.box((-L / 2 + .15, -.022, H - .085), (L / 2 - .15, .022, H - .040), K, .002); ob.box((-L / 2 + .05, W / 2 - .075, H - .048), (-L / 2 + .16, W / 2 - .006, H - .030), 'plastic.black', .003, skip='+z')


def monoblock(S, o, i=0):
    """моноблок: экран с узкой нижней полосой на гнутой алюминиевой ноге"""
    M = place(o); w = o.get('w', 600) * m; h = w * .80; ob = Obj(o['id'], o['room'], o['name'], M=M); A = 'metal.alu'; z0 = .095; Q = T((0, 0, z0)) @ Rx(-5); e = .006; ch = w * .115
    ob.prism(rrect(-w / 2, 0, w / 2, h, .010, 4), -.0, .013, A, .002, 2, M=Q @ Rx(90)); pad(ob, w * .80, h * .74, .034, A, Q @ T((0, -.031, h * .52)), p=3.2, nu=14, nv=10)
    ob.quad([(w / 2 - .001, .0006, ch), (-w / 2 + .001, .0006, ch), (-w / 2 + .001, .0006, h - .001), (w / 2 - .001, .0006, h - .001)], 'glass.black', M=Q)
    P = [(p.y, p.z) for p in fillet([(0, -.030, z0 + .20), (0, -.075, .0075), (0, .115, .0075)], .035, 7)]; ribbon(ob, P, .19, .0065, A)


def keyboard(S, o, i=0):
    """клавиатура, мышь и коврик"""
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); w, d = .279, .114; ob.box((-w / 2, -d / 2, 0), (w / 2, d / 2, .006), 'metal.alu', .002, 2, skip='-z')
    for r, n in enumerate((14, 14, 13, 12, 8)):
        y = -d / 2 + .010 + r * .0205; W = (w - .012) / n
        for k in range(n): x = -w / 2 + .006 + k * W; ob.box((x + .001, y, .006), (x + W - .001, y + .0175, .0085), 'plastic.white', 0, skip='-z')
    x, y = [v * m for v in o['mouse']]; ob.box((x - .13, y - .11, 0), (x + .13, y + .11, .0025), 'plastic.black', .001, skip='-z'); pebble(ob, x - .029, y - .056, x + .029, y + .056, .0025, .021, 'plastic.white', R=.028, rt=.014, rb=.004, dome=.004, bottom=False)


def pens(S, o, i=0):
    """стакан с карандашами"""
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); r, h = .038, .098; ob.lathe([(0, 0), (r - .002, 0), (r, .002), (r, h), (r - .003, h), (r - .003, .01), (0, .01)], K, seg=28); R = random.Random(5)
    for k in range(9): a = 2 * pi * k / 9 + R.uniform(-.2, .2); q = r - .010; L = R.uniform(.150, .182); p0 = Vector((-math.cos(a) * q * .3, -math.sin(a) * q * .3, .012)); p1 = Vector((math.cos(a) * q, math.sin(a) * q, L)); c = 'plastic.black' if k % 3 else 'wood'; ob.tube([p0, p1], .0034, c, 6); d = (p1 - p0).normalized(); ob.lathe([(.0034, 0), (.0008, .014), (0, .0145)], 'wood', seg=6, M=T(p1) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4())


def desk_lamp(S, o):
    """настольная лампа: стойка на круглом основании, поворотный плафон"""
    M = place(o); rid = o['room']; h = o.get('h', 400) * m; ob = Obj(o['id'], rid, o['name'], M=M, group=o['group'], lamp=1); ob.lathe([(0, 0), (.084, 0), (.086, .003), (.086, .013), (.083, .016), (.012, .018), (.009, .030), (0, .030)], K, seg=44); ob.tube([(0, 0, .02), (0, 0, h)], .0052, K, 12); ob.lathe([(0, -.014), (.011, -.014), (.011, .014), (0, .014)], K, (0, 0, h), 16)
    Q = T((0, .012, h)) @ Rx(o.get('tilt', 34)); ob.lathe([(.083, -.125), (.082, -.100), (.074, -.074), (.056, -.050), (.034, -.036), (.028, -.028), (.026, .014), (.018, .030), (.007, .036), (0, .036)], K, seg=40, M=Q); ob.lathe([(.083, -.125), (.080, -.124), (.078, -.100), (.070, -.076), (.053, -.053), (0, -.046)][::-1], 'plastic.white', seg=40, M=Q)
    e = Obj(o['id'] + '.bulb', rid, o['name'], 'emit', M=M, group=o['group']); e.lathe([(.027 * math.sin(t), -.027 * math.cos(t)) for t in [pi * k / 10 for k in range(11)]], 'emit.decor', (0, 0, 0), 18, M=Q @ T((0, 0, -.082))); p = M @ Q @ Vector((0, 0, -.115)); q = M @ Q @ Vector((0, 0, -1)); light('SPOT', o['group'], p, o['watt'], 2700, q, size=.03, spot=128, blend=.5, room=rid)


def office_chair(S, o):
    """рабочее кресло: сегментные раковины с подлокотниками-крыльями на пятилучевой опоре"""
    M = place(o); ob = Obj(o['id'], o['room'], o['name'], M=M); C = o.get('mat', CR); B = 'metal.black'
    for k in range(5):
        a = 2 * pi * k / 5 + .32; c, s = math.cos(a), math.sin(a); slabrot(ob, (c * .035, s * .035, .118), (c * .285, s * .285, .076), .044, .024, B, .007)
        x, y = c * .292, s * .292; ob.cyl((x, y), .011, .045, .082, B, 12); t = a + .9 + k
        for u in (-1, 1): ob.lathe([(0, -.009), (.026, -.009), (.028, -.007), (.028, .007), (.026, .009), (0, .009)], 'plastic.black', seg=22, M=T((x, y, .028)) @ Rz(math.degrees(t)) @ T((0, u * .015, 0)) @ Rx(90))
    ob.cyl((0, 0), .036, .085, .135, B, 24, .004); ob.cyl((0, 0), .027, .13, .245, B, 22); ob.cyl((0, 0), .016, .24, .345, 'metal.steel', 18); ob.box((-.095, -.13, .335), (.095, .10, .368), B, .008, 2); ob.tube([(.09, .02, .350), (.20, .035, .345)], .005, B, 8)
    pad(ob, .53, .50, .085, C, T((0, .025, .400)) @ Rx(93), p=3.6, edge=8, nu=16, nv=16, dome=.0); pad(ob, .470, .455, .075, C, T((0, .045, .452)) @ Rx(93), p=3.8, edge=9, nu=16, nv=16, dome=.012)
    pad(ob, .545, .385, .062, C, T((0, -.225, .545)) @ Rx(13), p=3.6, bend=.46, edge=8, nu=22, nv=12, dome=.004); pad(ob, .505, .270, .058, C, T((0, -.305, .872)) @ Rx(15), p=3.4, bend=.50, edge=8, nu=22, nv=10, dome=.004)
    for s in (-1, 1):
        pad(ob, .40, .215, .058, C, T((s * .287, .055, .482)) @ Rz(-90 * s) @ Rx(10) @ Ry(s * 6), p=2.7, bend=-1.1, edge=7, nu=16, nv=10); ob.lathe([(0, 0), (.017, 0), (.018, .002), (.018, .008), (.015, .010), (0, .010)], B, seg=20, M=T((s * .318, -.105, .470)) @ Ry(90 * s)); ob.tube([(s * .285, -.105, .470), (s * .262, -.185, .480)], .007, B, 10)
        slabrot(ob, (s * .07, -.285, .67), (s * .07, -.325, .78), .034, .012, B, .003, up=(0, 1, 0))
    slabrot(ob, (0, -.05, .352), (0, -.235, .42), .07, .016, B, .004)


# ------------------------------------------------------------------ спальня мамы

def pouf(S, o):
    """круглый пуф: вертикальные каналы с тёмной стёжкой, кант и мягкая крышка"""
    r, h = o['d'] * m / 2, o['h'] * m; ob = Obj(o['id'], o['room'], o['name'], M=place(o)); N = o.get('ribs', 27); mt = o.get('mat', 'fabric.head'); P = [(r - .020, .004), (r - .004, .014), (r, .040), (r, h * .35), (r, h * .70), (r - .001, h - .060), (r - .004, h - .034), (r - .010, h - .024)]; L = [0]
    for a, b in zip(P, P[1:]): L.append(L[-1] + math.dist(a, b))
    def f(u, v): j = round(v * (len(P) - 1)); q, z = P[j]; a = 2 * pi * u; s = abs(math.sin(a * N / 2)); q += .0018 * min(1, 1.6 * s) - .0052 * math.exp(-(s / .16) ** 2); return q * math.cos(a), q * math.sin(a), z, a * r, L[j]
    ob.grid(f, N * 10, len(P) - 1, mt); ob.lathe([(r - .011, h - .025), (r - .0072, h - .0225), (r - .0072, h - .0195), (r - .010, h - .0175), (r - .017, h - .0105), (r - .034, h - .002), (r - .075, h + .006), (r * .4, h + .012), (0, h + .013)], mt, seg=72)
    for k in range(N): a = 2 * pi * k / N; c, s = math.cos(a), math.sin(a); V = [((q - .0045) * c - e * s, (q - .0045) * s + e * c, z) for q, z in P[1:] for e in (-.0011, .0011)]; ob.mesh(V, [(i, i + 1, i + 3, i + 2) for i in range(0, len(V) - 2, 2)], 'fabric.seam')
    ob.lathe([(0, .004), (r - .022, .004)][::-1], 'dark', seg=32)


def ring_mirror(S, o):
    """зеркало-лампа на туалетном столике: светящееся кольцо вокруг зеркала"""
    M = place(o); rid = o['room']; r = o['d'] * m / 2; zc = .036 + r; Q = T((0, 0, zc)) @ Rx(-90); ob = Obj(o['id'], rid, o['name'], M=M, group=o['group'], lamp=1); w = .024
    ob.lathe([(0, -.012), (r - .003, -.012), (r, -.009), (r, .009), (r - .002, .011), (r - .0035, .011), (r - .0035, .0085)], K, seg=64, M=Q); ob.lathe([(r - .0035 - w, .0092), (0, .0092)], 'metal.mirror', seg=56, M=Q); ob.lathe([(0, 0), (.108, 0), (.110, .002), (.110, .007), (.107, .009), (0, .009)], K, seg=44, sy=.46); ob.box((-.016, -.008, .008), (.016, .005, .042), K, .002)
    e = Obj(o['id'] + '.bulb', rid, o['name'], 'emit', M=M, group=o['group']); e.lathe([(r - .0035, .0088), (r - .0035 - w, .0094)], 'emit.decor', seg=64, M=Q)
    for k in range(4): a = pi / 2 * k + pi / 4; p = Vector((math.cos(a) * (r - .016), .018, zc + math.sin(a) * (r - .016))); light('AREA', o['group'], M @ p, o['watt'] / 4, 2700, M @ (p + Vector((0, 1, 0))), size=.05, room=rid)


def pendant_stone(S, o):
    """подвес: пухлый каменный диск на чёрной стойке и тканевом проводе"""
    x, y, z = [v * m for v in o['at']]; r, t, st = o['d'] * m / 2, o['t'] * m, o['stem'] * m; rid = o['room']; H = S.hroom(rid); ob = Obj(o['id'], rid, o['name'], group=o['group'], lamp=1); P = [(r * .66, .010), (r * .66, .002)]
    for k in range(13): a = -pi / 2 + pi * k / 12; c, s = math.cos(a), math.sin(a); P.append((r * .70 + r * .30 * c ** .75, t / 2 + (t / 2) * abs(s) ** .8 * (1 if s > 0 else -1)))
    ob.lathe(P + [(r * .35, t * .985), (.019, t * .97), (0, t * .97)], o.get('mat', 'stone.grey'), (x, y, z), 64); ob.lathe([(0, 0), (.017, 0), (.0185, .004), (.0185, st - .012), (.012, st - .002), (0, st)], K, (x, y, z + t * .96), 24); ob.tube([(x, y, z + t + st - .01), (x + .003, y, z + t + st + (H - z - t - st) * .35), (x - .002, y, z + t + st + (H - z - t - st) * .7), (x, y, H - .03)], .0048, 'plastic.black', 10, False); ob.lathe([(0, H - .042), (.066, H - .042), (.070, H - .038), (.070, H - .0005)], K, (x, y, 0), 40)
    e = Obj(o['id'] + '.bulb', rid, o['name'], 'emit', group=o['group']); e.lathe([(0, -.011), (r * .30, -.0095), (r * .50, -.0055), (r * .62, .001), (r * .655, .0075)], 'emit.decor', (x, y, z), 48); light('SPOT', o['group'], (x, y, z - .014), o['watt'], 2700, (x, y, 0), size=r * .55, spot=140, blend=.6, room=rid)


# ------------------------------------------------------------------ полки

def face(S, o, i=0):
    """белая керамическая голова на ножке"""
    ob = Obj(o['id'], o['room'], o['name'], M=place(o)); H = o.get('h', 245) * m; P = [(.034, 0), (.036, .004), (.034, .02), (.027, .16), (.026, .27), (.034, .33), (.050, .40), (.063, .52), (.0685, .66), (.0680, .80), (.062, .92), (.056, .99), (.053, 1.), (.046, .995), (.040, .94), (.0006, .93)]; n = len(P) - 1; U = 56
    def f(u, v):
        r, z = P[round(v * n)]; a = 2 * pi * u; d = math.atan2(math.sin(a - pi / 2), math.cos(a - pi / 2)); q = r * H / .245; out = 1 if round(v * n) < 12 else 0
        q += out * (.013 * math.exp(-(d / .13) ** 2) * math.exp(-((z - .66) / .105) ** 4) + .0045 * math.exp(-((abs(d) - .42) / .36) ** 4) * math.exp(-((z - .795) / .035) ** 2) - .003 * math.exp(-((abs(d) - .42) / .22) ** 2) * math.exp(-((z - .72) / .05) ** 2)); return q * math.cos(a) * .92, q * math.sin(a), z * H, a * r, z * H
    ob.grid(f, U, n, 'ceramic', flip=False)
