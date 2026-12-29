"""Параметрическая мебель и оборудование. Каждая функция читает запись из apartment.json."""
import math, random
import kit
import bpy
from mathutils import Matrix, Vector, noise as mnoise
from kit import Obj, wall_frame, fillet, rrect, light, rnd, REG

m = .001
T = Matrix.Translation


def Rz(d): return Matrix.Rotation(math.radians(d), 4, 'Z')
def Rx(d): return Matrix.Rotation(math.radians(d), 4, 'X')
def Ry(d): return Matrix.Rotation(math.radians(d), 4, 'Y')


def front(ob, x0, x1, z0, z1, y, mat, gap=.0015, t=.019, grain=None, uvo=None, M=None, key=None):
    """фасад: плита с фаской и зазором 3 мм между соседями; волокна общие для ряда"""
    ob.box((x0 + gap, y - t, z0 + gap), (x1 - gap, y, z1 - gap), mat, .0012, grain=grain, uvo=uvo, skip='-y', M=M, key=key or (ob.id, round(x0, 2) if grain == 'z' else round(z0, 2)))


# ------------------------------------------------------------------ кухня

def hole(ob, a, b, c, d, z, mat):
    """горизонтальная плоскость a–b с прямоугольным вырезом c–d"""
    V = [(x, y, z) for p, q in ((a, b), (c, d)) for x, y in ((p[0], p[1]), (q[0], p[1]), (q[0], q[1]), (p[0], q[1]))]; ob.mesh(V, [[i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i] for i in range(4)], mat)


def kitchen(S, o):
    M = wall_frame(o['wall'], o['y'] * m); a, b = o['from'] * m, o['to'] * m; H = S.H; rid = o['room']
    S.hide_plinth(rid, o['wall'], a - .02, b + .02)
    W, G, ST = 'walnut', 'lacquer.greige', 'quartz'
    D = .60; n0, n1 = a + 1.2, b - 1.2                        # ниша между колоннами
    ob = Obj(o['id'], rid, o['name'], M=M)
    # --- колонны
    for x0, x1, kind in ((a, n0, 'app'), (n1, b, 'store')):
        ob.box((x0, 0, .1), (x1, D - .021, H - .002), W, .001, grain='z', skip='-y-z+z')
        ob.box((x0 + .004, D - .03, .1), (x1 - .004, D - .0195, H - .004), 'dark', 0, skip='-y')
        ob.box((x0 + .002, 0, 0), (x1 - .002, D - .06, .1), 'metal.black', 0, skip='-y-z+z')
        c = (x0 + x1) / 2
        if kind == 'app':
            front(ob, x0, c, .1, .852, D, W, grain='z'); front(ob, x0, c, .852, 2.202, D, W, grain='z'); front(ob, x0, c, 2.202, H - .003, D, W, grain='z')
            front(ob, c, x1, .1, .72, D, W, grain='z'); front(ob, c, x1, 1.702, H - .003, D, W, grain='z')
            for z0, z1, hz in ((.72, 1.315, 1.255), (1.32, 1.70, 1.655)):       # духовка и СВЧ
                ob.box((c + .003, D - .021, z0 + .002), (x1 - .003, D + .002, z1 - .002), 'glass.black', .002, skip='-y')
                ob.tube(fillet([(c + .07, D, hz), (c + .07, D + .035, hz), (x1 - .07, D + .035, hz), (x1 - .07, D, hz)], .01), .006, 'metal.black', 8)
            ob.quad([(c + .265, D + .0026, 1.292), (c + .335, D + .0026, 1.292), (c + .335, D + .0026, 1.302), (c + .265, D + .0026, 1.302)][::-1], 'emit.led')
        else:
            for p, q in ((x0, c), (c, x1)): front(ob, p, q, .1, 2.202, D, W, grain='z'); front(ob, p, q, 2.202, H - .003, D, W, grain='z')
        # профиль-ручка по центру пары
        for zz0, zz1 in (((.9, 2.1),) if kind == 'store' else ((.95, 2.1),)):
            xx = c if kind == 'store' else c - .012
            ob.box((xx - .006, D - .012, zz0), (xx + .006, D + .0015, zz1), 'metal.black', .001, skip='-y')
    # --- нижний ряд
    mods = [('dr', .60), ('sink', .80), ('dw', .60), ('hob', n1 - n0 - 2.0)]
    ob.box((n0, .03, .1), (n1, D - .0205, .845), 'dark', 0, skip='-y-z+z'); s0 = n0 + mods[0][1] + mods[1][1] / 2; hole(ob, (n0, .03), (n1, D - .0205), (s0 - .286, .114), (s0 + .286, .546), .845, 'dark')      # крышка корпуса с проёмом под чашу мойки
    ob.box((n0, 0, 0), (n1, D - .06, .1), 'metal.black', 0, skip='-y-z+z')
    ob.box((n0, D - .05, .845), (n1, D - .024, .88), 'metal.black', .001, skip='-y')      # гола-профиль
    x = n0; pos = {}
    for k, w in mods:
        pos[k] = (x, x + w)
        if k in ('dr', 'hob'):
            for z0, z1 in ((.1, .36), (.36, .62), (.62, .848)): front(ob, x, x + w, z0, z1, D, G)
        elif k == 'sink': front(ob, x, x + w / 2, .1, .848, D, G); front(ob, x + w / 2, x + w, .1, .848, D, G)
        else: front(ob, x, x + w, .1, .848, D, G)
        x += w
    # --- столешница с вырезом под мойку, фартук
    sx = sum(pos['sink']) / 2; hx0, hx1, hy0, hy1 = sx - .27, sx + .27, .13, .53; y1 = D + .02; z0, z1 = .88, .90
    top = Obj('kitchen-top', rid, 'Столешница и фартук', M=M); uv = (0, 0)
    for p, q in (((n0, 0), (hx0, y1)), ((hx1, 0), (n1, y1)), ((hx0, 0), (hx1, hy0)), ((hx0, hy1), (hx1, y1))):
        s = '-y' if p[1] == 0 else ''
        top.box((p[0], p[1], z0), (q[0], q[1], z1), ST, 0, grain='x', uvo=uv, skip=s)
    top.box((n0, 0, z1), (n1, .012, 1.452), ST, 0, grain='x', uvo=(0, .62), skip='-y-z+z')
    # мойка
    sk = Obj('sink', rid, 'Мойка и смеситель', M=M); r = rrect(hx0 - .004, hy0 - .004, hx1 + .004, hy1 + .004, .02, 3); d = .2
    n = len(r); V = [(x, y, z0) for x, y in r] + [(sx + (x - sx) * .97, .33 + (y - .33) * .96, z0 - d) for x, y in r]
    sk.mesh(V, [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)] + [[n + i for i in range(n)]], 'metal.steel')
    sk.lathe([(0, 0), (.04, 0), (.043, .003), (.0, .004)], 'metal.steel', (sx, .33, z0 - d + .001), 20)
    fx = sx; p = fillet([(fx, .075, z1), (fx, .075, z1 + .33), (fx, .27, z1 + .33), (fx, .27, z1 + .235)], .09, 10)
    sk.tube(p, .0125, 'metal.black', 14); sk.lathe([(0, 0), (.026, 0), (.026, .006), (.018, .010), (.018, .05), (.0, .052)], 'metal.black', (fx, .075, z1), 20)
    sk.tube([(fx + .015, .075, z1 + .04), (fx + .085, .075, z1 + .062)], .005, 'metal.black', 8)
    # варочная панель
    h0, h1 = pos['hob']; c = (h0 + h1) / 2; hb = Obj('hob', rid, 'Индукционная панель', M=M)
    hb.box((c - .29, .06, z1), (c + .29, .56, z1 + .005), 'glass.black', .0015, skip='-z')
    for ex, ey, er in ((-.14, .2, .075), (.14, .2, .095), (-.14, .42, .095), (.14, .42, .075)):
        for k in range(40):
            t0, t1 = 2 * math.pi * k / 40, 2 * math.pi * (k + 1) / 40
            q = [(c + ex + r_ * math.cos(t), ey + r_ * math.sin(t), z1 + .0054) for r_, t in ((er - .0009, t0), (er + .0009, t0), (er + .0009, t1), (er - .0009, t1))]
            hb.quad(q, 'metal.graphite')
    # --- верхний ряд
    up = Obj('kitchen-up', rid, 'Верхние шкафы', M=M); D2 = .37; u0 = 1.452
    up.box((n0, 0, u0 + .012), (n1, D2 - .021, H - .003), G, .001, skip='-y+z-x+x'); up.box((n0 + .003, D2 - .03, u0 + .014), (n1 - .003, D2 - .0195, H - .004), 'dark', 0, skip='-y')
    nd = 4; w = (n1 - n0) / nd
    for i in range(nd): front(up, n0 + i * w, n0 + (i + 1) * w, u0, H - .003, D2, G)
    up.box((c - .30, .06, u0 + .004), (c + .30, D2 - .03, u0 + .0125), 'metal.black', .001)
    # подсветка фартука
    led(S, rid, M, (n0 + .03, .045, u0 + .0115), (n1 - .03, .045, u0 + .0115), .010, (0, .12, -1), 13, vis=up)
    # мелочи
    k = Obj('kitchen-decor', rid, 'Кухонные мелочи', M=M)
    bd = T((n0 + .22, .035, z1)) @ Rx(9)
    k.prism([(x, y) for x, y in rrect(-.13, 0, .13, .40, .03, 5)], 0, .018, 'oak_veneer', .002, grain='y', uvo=(.4, .3), M=bd @ Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
    k.prism([(x, y) for x, y in rrect(-.10, 0, .10, .28, .02, 5)], 0, .016, 'walnut', .002, grain='y', uvo=(.1, .8), M=T((n0 + .33, .062, z1)) @ Rx(11) @ Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
    x = h1 - .02 if h1 - c > .5 else n1 - .06
    for dx, r_, h_ in ((-.02, .05, .16), (.09 - .22, .042, .12)):
        k.lathe([(0, 0), (r_ - .004, 0), (r_, .004), (r_, h_ - .004), (r_ - .004, h_), (0, h_)], 'ceramic', (n1 - .09 + dx, .11, z1), 28)
        k.lathe([(0, 0), (r_ - .002, 0), (r_, .002), (r_, .014), (r_ - .003, .017), (0, .017)], 'oak_veneer', (n1 - .09 + dx, .11, z1 + h_), 28)


def glow(S, rid, M, p, q, d, n, group='led', w=None, mat=None):
    """ореол вплотную к ленте: p-q — его яркий край, d — куда гаснет, n — откуда видно. Тексель карты света крупнее этой черты и размывает её, поэтому рисует её страница; в Cycles ореол даёт сама лента"""
    r = REG[mat or 'glow.' + group]; w = w or r.get('even', 0) + 4.2 * r['glow']; P, Q, D = Vector(p), Vector(q), Vector(d).normalized() * w; L = (Q - P).length; e = [(P, (0, 0)), (Q, (L, 0)), (Q + D, (L, w)), (P + D, (0, w))]
    if (Q - P).cross(D).dot(Vector(n)) < 0: e = e[::-1]
    Obj(f'glow.{len(Obj.all)}', rid, 'Светодиодная лента', 'emit', M=M, group=group, page=1).quad([tuple(v) for v, _ in e], mat or 'glow.' + group, [t for _, t in e])


def led(S, rid, M, p, q, w, dirv, watt_m, group='led', bare=False, mat='emit.led', name='led', see=None):
    """линейная лента между p и q в системе M: видимая полоска и источник-прямоугольник; bare — сама лента утоплена, виден только её свет; see — куда повёрнута видимая полоска, если не туда же, куда светит"""
    P, Q = M @ Vector(p), M @ Vector(q); d, v = [(M.to_3x3() @ Vector(t)).normalized() for t in (dirv, see or dirv)]; L = (Q - P).length; ax = (Q - P).normalized(); sd = v.cross(ax).normalized() * (w / 2)
    e = [P - sd, P + sd, Q + sd, Q - sd]; n = (e[1] - e[0]).cross(e[2] - e[1])
    if n.dot(v) < 0: e = e[::-1]
    if not bare: Obj(f'{name}.{len(Obj.all)}', rid, 'Светодиодная лента', 'emit').quad([tuple(v) for v in e], mat)
    lo = light('AREA', group, (P + Q) / 2 + d * .004, watt_m * L, REG[mat]['kelvin'], size=L, size_y=max(w, .02), name=f'{name}', room=rid)
    X = ax; Z = -d; Y = Z.cross(X); lo.matrix_world = Matrix((( X.x, Y.x, Z.x, lo.location.x), (X.y, Y.y, Z.y, lo.location.y), (X.z, Y.z, Z.z, lo.location.z), (0, 0, 0, 1)))
    return lo


# ------------------------------------------------------------------ столовая и гостиная

def dining_table(S, o):
    M = T((o['at'][0] * m, o['at'][1] * m, 0)) @ Rz(o.get('rot', 0)); L, W, H = [v * m for v in o['size']]
    ob = Obj(o['id'], o['room'], o['name'], M=M); t = .03
    ob.prism(rrect(-L / 2, -W / 2, L / 2, W / 2, .16, 10), H - t, H, 'oak_veneer', .005, 2, grain='x', uvo=(1.0, 1.5))
    for sx in (-1, 1):
        x = sx * (L / 2 - .43)
        ob.cyl((x, 0), .135, .012, H - t - .012, 'metal.black', 40, .002); ob.cyl((x, 0), .20, 0, .012, 'metal.black', 40, .002); ob.cyl((x, 0), .19, H - t - .012, H - t, 'metal.black', 32, .001)


def coffee_table(S, o):
    x, y = o['at'][0] * m, o['at'][1] * m
    ob = Obj(o['id'], o['room'], o['name'])
    for cx, cy, r, h in ((x, y, .40, .32), (x - .30, y - .56, .24, .42)):
        P = [(cx + r * math.cos(2 * math.pi * i / 72), cy + r * math.sin(2 * math.pi * i / 72)) for i in range(72)]
        ob.prism(P, .012, h, 'travertine', .006, 2, uvo=(cx, cy)); ob.cyl((cx, cy), r - .02, 0, .012, 'dark', 40, 0)


def tv_wall(S, o):
    rid = o['room']; M = wall_frame('w', 0); a, b = [v * m for v in o['y']]; H = S.H; S.hide_plinth(rid, 'w', a, b)
    ob = Obj(o['id'], rid, 'Стеновая панель, травертин', M=M); off, t = .045, .02; n = 3; w = (b - a) / n
    for i in range(n): ob.box((a + i * w + .0008, off, 0), (a + (i + 1) * w - .0008, off + t, H - .001), 'travertine', .0012, grain='x', uvo=(i * .9, i * .37), skip='-z+z')
    for x0, x1 in ((a + .05, a + .06), (b - .06, b - .05)): ob.box((x0, 0, 0), (x1, off, H), 'dark', 0, skip='-y+y-z+z')
    ob.quad([(a, off, 0), (b, off, 0), (b, off, H), (a, off, H)], 'lacquer.white')
    led(S, rid, M, (a + .045, .012, .05), (a + .045, .012, H - .05), .012, (-1, .35, 0), 5, name='led-tv'); led(S, rid, M, (b - .045, .012, .05), (b - .045, .012, H - .05), .012, (1, .35, 0), 5, name='led-tv')
    cs = Obj('tv-console', rid, 'Подвесная консоль', M=M); y0, D, z0, z1 = off + t, .42, .22, .47
    cs.box((a, y0, z1 - .022), (b, D, z1), 'walnut', .0015, grain='x', skip='-y'); cs.box((a, y0, z0), (b, D, z0 + .018), 'walnut', .0015, grain='x', skip='-y')
    for x in (a, b - .018): cs.box((x, y0, z0 + .018), (x + .018, D, z1 - .022), 'walnut', .001, grain='z', skip='-y-z+z')
    cs.box((a + .018, y0, z0 + .018), (b - .018, D - .045, z1 - .022), 'dark', 0, skip='-y-x+x-z+z')
    k = 4; w = (b - a - .036) / k
    for i in range(k): front(cs, a + .018 + i * w, a + .018 + (i + 1) * w, z0 + .018, z1 - .05, D - .004, 'walnut', grain='x')
    led(S, rid, M, (a + .1, y0 + .06, z0 - .001), (b - .1, y0 + .06, z0 - .001), .010, (0, .15, -1), 5, name='led-console')
    c = (a + b) / 2; zc = 1.17; W_, H_ = 1.45, .83
    tv = Obj('tv', rid, 'Телевизор 65″', M=M); y = off + t
    tv.box((c - .3, y, zc - .2), (c + .3, y + .022, zc + .2), 'metal.black', 0, skip='-y+y'); tv.box((c - W_ / 2, y + .022, zc - H_ / 2), (c + W_ / 2, y + .05, zc + H_ / 2), 'metal.black', .003)
    e = .004; tv.quad([(c + W_ / 2 - e, y + .0505, zc - H_ / 2 + .012), (c - W_ / 2 + e, y + .0505, zc - H_ / 2 + .012), (c - W_ / 2 + e, y + .0505, zc + H_ / 2 - e), (c + W_ / 2 - e, y + .0505, zc + H_ / 2 - e)], 'glass.black')


def pillow_mesh(ob, w, h, t, mat, M, n=18, seed=0, puff=.62, uvs=1):
    """подушка: два купола с приподнятыми уголками и мелкими заломами"""
    R = random.Random(seed); off = Vector((R.random() * 50, R.random() * 50, R.random() * 50))
    def surf(sg):
        def f(u, v):
            x, y = 2 * u - 1, 2 * v - 1
            e = (max(0, 1 - abs(x) ** 2.6) * max(0, 1 - abs(y) ** 2.6)) ** puff
            pinch = 1 - .075 * (1 - abs(y) ** 2) * abs(x) ** 3, 1 - .075 * (1 - abs(x) ** 2) * abs(y) ** 3
            X, Y = x * w / 2 * pinch[0], y * h / 2 * pinch[1]
            q = mnoise.noise(Vector((X * 7, Y * 7, 0)) + off) * .012 + mnoise.noise(Vector((X * 17, Y * 17, 3)) + off) * .004
            r = max(abs(x), abs(y)); fold = math.sin(12 * math.atan2(y, x) + 3 * R0) * .006 * max(0, r - .55)
            return (X, Y, sg * (t / 2 * e + (q + fold) * min(1, e * 2)), X, Y)
        return f
    R0 = R.random() * 6
    ob.grid(surf(1), n, n, mat, M, uvs); ob.grid(surf(-1), n, n, mat, M, uvs, flip=True)


def pillow(S, o):
    ob = Obj(o['id'], o['room'], o['name'], weld=True); x, y, z = [v * m for v in o['at']]; w, h, t = [v * m for v in o['size']]
    M = T((x, y, z + h * .46 * math.sin(math.radians(o['lean'])))) @ Rz(o['rot']) @ Rx(o['lean'])
    pillow_mesh(ob, w, h, t, o['mat'], M, seed=kit.seed(o, 1000))


def pendant(S, o):
    x, y = [v * m for v in o['at']]; z = o['drop'] * m; rid = o['room']; ob = Obj(o['id'], rid, o['name'], group=o['group'], lamp=1)
    pr = [(.012, .165), (.030, .160), (.058, .140), (.082, .100), (.097, .050), (.104, 0), (.100, 0), (.093, .050), (.078, .098), (.054, .136), (.026, .152), (0, .154)]
    ob.lathe(pr[::-1], 'plaster', (x, y, z), 40); ob.lathe([(0, .160), (.016, .160), (.016, .195), (.010, .20), (0, .20)], 'metal.black', (x, y, z), 16)
    ob.tube([(x, y, z + .19), (x, y, S.H)], .0022, 'metal.black', 6, False); ob.cyl((x, y), .045, S.H - .022, S.H, 'metal.black', 24)
    e = Obj(o['id'] + '.bulb', rid, o['name'], 'emit', group=o['group']); e.lathe([(0, .055), (.018, .058), (.031, .072), (.036, .090), (.031, .108), (.018, .122), (0, .125)], 'emit.decor', (x, y, z), 20)
    light('SPOT', o['group'], (x, y, z + .045), 15, 2700, (x, y, 0), size=.04, spot=128, blend=.55, room=rid); light('POINT', o['group'], (x, y, z + .02), .5, 2700, size=.03, room=rid)


def globe_pendant(S, o):
    x, y = [v * m for v in o['at']]; z = o['drop'] * m; r = o['r'] * m; rid = o['room']; ob = Obj(o['id'], rid, o['name'], group=o['group'], lamp=1)
    ob.tube([(x, y, z + r), (x, y, S.H)], .002, 'metal.black', 6, False); ob.cyl((x, y), .04, S.H - .02, S.H, 'metal.black', 24)
    ob.lathe([(0, r - .004), (.022, r - .004), (.022, r + .03), (.018, r + .034), (0, r + .034)], 'metal.brass', (x, y, z), 20)
    e = Obj(o['id'] + '.bulb', rid, o['name'], 'emit', group=o['group']); e.lathe([(r * math.sin(t), -r * math.cos(t)) for t in [math.pi * i / 16 for i in range(17)]], 'emit.decor', (x, y, z), 28)
    light('POINT', o['group'], (x, y, z), 5.5, 2700, size=r * 1.02, room=rid)


def art(S, o):
    M = wall_frame(o['wall'], o['at'][0] * m if o['wall'] in 'ew' else o['at'][1] * m); c = (o['at'][1] if o['wall'] in 'ew' else o['at'][0]) * m; z = o['at'][2] * m; w, h = [v * m for v in o['size']]
    ob = Obj(o['id'], o['room'], o['name'], M=M); f, d = .012, .042; a, b, z0, z1 = c - w / 2, c + w / 2, z - h / 2, z + h / 2
    for p, q in (((a, z0), (b, z0 + f)), ((a, z1 - f), (b, z1)), ((a, z0 + f), (a + f, z1 - f)), ((b - f, z0 + f), (b, z1 - f))): ob.box((p[0], .004, p[1]), (q[0], d, q[1]), 'oak_veneer', .001, grain='x' if q[0] - p[0] > .1 else 'z')
    i = f + .005; y = d - .008; a += i; b -= i; z0 += i; z1 -= i; mat = o['img']
    sw = o['wall'] in 'ns'          # чтобы картинка не зеркалилась
    P = [(b, y, z0), (a, y, z0), (a, y, z1), (b, y, z1)]; U = [(1, 0), (0, 0), (0, 1), (1, 1)] if o['wall'] in 's' or o['wall'] == 'e' else [(0, 0), (1, 0), (1, 1), (0, 1)]
    ob.quad(P, mat, U)
    ob.box((a, .004, z0), (b, y - .0005, z1), 'paper', 0, skip='-y+y')


# ------------------------------------------------------------------ шторы

def curtains(S, o):
    rid = o['room']; H = S.H; y = o['y'] * m; a, b = o['from'] * m, o['to'] * m
    tr = Obj(o['id'] + '.rail', rid, 'Карниз'); tr.box((a, y - .035, H - .012), (b, y + .055, H - .0005), 'lacquer.white', .001, skip='+z')
    dm = o.get('mat', 'fabric.drape')

    def cloth(ob, x0, x1, y, amp, pitch, mat, seed, rows, full):
        R = random.Random(seed); L = x1 - x0; n = max(3, round(L / pitch)); ph = [R.uniform(-.25, .25) for _ in range(n + 2)]; am = [R.uniform(.72, 1.15) for _ in range(n + 2)]
        off = Vector((R.random() * 90, R.random() * 90, 0)); nu = n * 12
        ln = [0.]; pr = None
        def raw(u, v):
            s = u * n; k = int(min(s, n - 1e-6)); f = s - k; A = am[k] * (1 - f) + am[k + 1] * f; P = ph[k] * (1 - f) + ph[k + 1] * f
            g = 1 + .22 * v                                   # книзу складки раскрываются
            w = math.sin(2 * math.pi * (s + P)); w2 = math.sin(4 * math.pi * (s + P) + 1.1) * .16
            lx = x0 + u * L + math.cos(2 * math.pi * (s + P)) * pitch * .13 * g + mnoise.noise(Vector((u * 5, v * 1.7, 0)) + off) * .012 * v
            return lx, y + (w + w2) * amp * A * g + mnoise.noise(Vector((u * 9, v * 2.1, 5)) + off) * .010 * v
        for i in range(1, nu + 1):
            p, q = raw((i - 1) / nu, .5), raw(i / nu, .5); ln.append(ln[-1] + math.dist(p, q))
        def f(u, v):
            x_, y_ = raw(u, v); z = H - .012 - v * (H - .012 - .008); return x_, y_, z, ln[round(u * nu)], z
        ob.grid(f, nu, rows, mat)                               # лицом в комнату
        # у крайних складок видна изнанка, а свет испечён только для лица: по краям кладём подгиб со своим местом на карте света
        for i0, i1, end in ((0, 15, 0), (nu - 15, nu, nu)) if full else ():
            def hem(u, v):
                i = i0 + round(u * (i1 - i0)); x_, y_, z, l, w = f(i / nu, v); p, q = raw(max(i - 1, 0) / nu, v), raw(min(i + 1, nu) / nu, v); tx, ty = q[0] - p[0], q[1] - p[1]; d = .002 * min(1, abs(i - end) / 2) / max(math.hypot(tx, ty), 1e-9); return x_ + ty * d, y_ - tx * d, z, l, w
            ob.grid(hem, i1 - i0, rows, mat, flip=True)
    k = 0
    for x0, x1 in o['drapes']:
        ob = Obj(f"{o['id']}.{k}", rid, 'Портьера', dynamic='curtain'); cloth(ob, x0 * m, x1 * m, y + .045, .034, .088, dm, kit.seed(o, 100) + k, 7, True); k += 1
    for x0, x1 in o['sheers']:
        ob = Obj(f"{o['id']}.{k}", rid, 'Тюль', 'sheer', dynamic='curtain'); cloth(ob, x0 * m, x1 * m, y - .035, .022, .098, 'fabric.sheer', kit.seed(o, 100) + k, 5, False); k += 1


# ------------------------------------------------------------------ спальня

def bed(S, o):
    """каркас и изголовье; матрас, одеяло и подушки приходят из bedding.py (симуляция ткани)"""
    X, y = o['at'][0] * m, o['at'][1] * m; W, L = [v * m for v in o['size']]; hw, hh = [v * m for v in o['headboard']]; rid = o['room']; F = 'fabric.head'
    M = wall_frame('e', X); ob = Obj(o['id'], rid, 'Кровать', M=M); hb = Obj('headboard', rid, 'Мягкое изголовье', M=M); S.hide_plinth(rid, 'e', y - hw / 2, y + hw / 2)
    n = round(hw / .265); w = hw / n
    for i in range(n): hb.box((y - hw / 2 + i * w + .0005, .02, .02), (y - hw / 2 + (i + 1) * w - .0005, .085, hh), F, .022, 4, skip='-y' + '-X' * (i > 0) + '+X' * (i < n - 1), grain='z')          # соседние боковины закрыты: на карте света они чёрные и пачкают скругление
    hb.box((y - hw / 2, 0, 0), (y + hw / 2, .022, hh - .015), 'dark', 0, skip='-y')
    led(S, rid, M, (y - hw / 2 + .03, .03, hh - .012), (y + hw / 2 - .03, .03, hh - .012), .012, (0, -.25, 1), 4, name='led-bed')
    a, b = y - W / 2 - .03, y + W / 2 + .03; d0, d1 = .085, .085 + L + .04
    ob.box((a, d0, .07), (b, d1, .30), F, .028, 4, grain='x'); ob.box((a + .06, d0, 0), (b - .06, d1 - .08, .07), 'dark', 0, skip='-z+z')
    o['frame'] = dict(M=M, y=y, W=W, L=L, d0=d0 + .01, z=.29)


def nightstand(S, o):
    M = wall_frame('e', o['at'][0] * m); y = o['at'][1] * m; d, w, h = [v * m for v in o['size']]; z = o['z'] * m; ob = Obj(o['id'], o['room'], o['name'], M=M); y0 = .085
    D = y0 + d; a, b = y - w / 2, y + w / 2
    ob.box((a, y0, z), (b, D - .021, z + h), 'walnut', .0015, grain='x', skip='-y'); front(ob, a, b, z + .018, z + h * .5, D, 'walnut', grain='x'); front(ob, a, b, z + h * .5, z + h - .018, D, 'walnut', grain='x')
    ob.box((a, D - .021, z + h - .017), (b, D, z + h), 'walnut', .001, grain='x'); ob.box((a, D - .021, z), (b, D, z + .017), 'walnut', .001, grain='x')
    ob.box((a + .004, D - .022, z + .018), (b - .004, D - .0195, z + h - .018), 'dark', 0, skip='-y')


def wardrobe(S, o):
    w_ = o['wall']; at = (o['y'] if w_ in 'ns' else o['x']) * m; M = wall_frame(w_, at); a, b = o['from'] * m, o['to'] * m; D = o['depth'] * m; H = S.H; rid = o['room']; n = o['doors']; w = (b - a) / n; F = o['front']
    S.hide_plinth(rid, w_, a, b)
    for sw in 'nesw':
        for e in S.edges(rid):
            if e[0] == sw and sw != w_: S.cover.setdefault((rid, sw), [])
    ob = Obj(o['id'], rid, o['name'], M=M); niche = o['id'] == 'closet'
    ob.box((a, .0, 0), (b, D - .06, .07), 'metal.black', 0, skip='-y-z+z')
    for i in range(n):
        x0, x1 = a + i * w, a + (i + 1) * w
        if niche and i == 1:                                       # открытая ниша с сиденьем
            t = .018; z0, z1 = .44, 2.12
            for p, q, g, s in (((x0, 0, z0), (x0 + t, D, z1), 'z', '-y-x'), ((x1 - t, 0, z0), (x1, D, z1), 'z', '-y+x'), ((x0 + t, 0, z0), (x1 - t, .012, z1), 'z', '-y'), ((x0, 0, z1), (x1, D, z1 + t), 'x', '-y'), ((x0, 0, z0 - .03), (x1, D, z0), 'x', '-y')): ob.box(p, q, 'walnut', .0008, grain=g, skip=s)
            front(ob, x0, x1, .07, z0 - .03, D, F); ob.box((x0 + .004, D - .03, .07), (x1 - .004, D - .0195, z0 - .034), 'dark', 0, skip='-y')
            front(ob, x0, x1, z1 + t, H - .003, D, F); ob.box((x0 + .004, D - .03, z1 + t), (x1 - .004, D - .0195, H - .004), 'dark', 0, skip='-y')
            cu = Obj('closet-seat', rid, 'Подушка сиденья', M=M); cu.box((x0 + t + .004, .03, z0), (x1 - t - .004, D - .02, z0 + .05), 'fabric.head', .018, 4)
            for hx in (.3, .7): hk = x0 + w * hx; ob.cyl((0, 0), .011, 0, .055, 'metal.black', 16, .003, M=T((hk, .012, 1.72)) @ Rx(-90))
            led(S, rid, M, (x0 + t + .03, .10, z1 - .001), (x1 - t - .03, .10, z1 - .001), .010, (0, .1, -1), 7, name='led-niche')
            continue
        ob.box((x0, D - .03, .07), (x1, D - .0195, H - .004), 'dark', 0, skip='-y'); front(ob, x0, x1, .07, H - .003, D, F)
        if (i % 2 == 0 and i < n - 1) and not niche or (niche and i == 0):  # врезной профиль на стыке пары
            x = x1 if not niche else x1 - .03
            ob.box((x - .007, D - .015, .95), (x + .007, D + .0012, 1.45), 'metal.black', .001, skip='-y')
        elif niche: ob.box((x0 + .023, D - .015, .95), (x0 + .037, D + .0012, 1.45), 'metal.black', .001, skip='-y')
        elif i == n - 1 and n % 2: ob.box((x0 + .023, D - .015, .95), (x0 + .037, D + .0012, 1.45), 'metal.black', .001, skip='-y')
    for x, s in ((a, '+x'), (b - .018, '-x')): ob.box((x, 0, .07), (x + .018, D - .021, H - .003), F, .0008, skip='-y+z-z' + s)


def dresser(S, o):
    M = wall_frame(o['wall'], o['x'] * m); a, b = o['from'] * m, o['to'] * m; D, H = o['depth'] * m, o['h'] * m; ob = Obj(o['id'], o['room'], o['name'], M=M); z0 = .15; y0 = .012
    ob.box((a, y0, H - .02), (b, D, H), 'walnut', .0015, grain='x'); ob.box((a, y0, z0), (b, D, z0 + .018), 'walnut', .0015, grain='x')
    for x in (a, b - .018): ob.box((x, y0, z0 + .018), (x + .018, D, H - .02), 'walnut', .001, grain='z', skip='-z+z')
    ob.box((a + .018, y0, z0 + .018), (b - .018, D - .025, H - .02), 'dark', 0, skip='-x+x-z+z')
    c = (a + b) / 2; zm = (z0 + H) / 2
    for x0, x1 in ((a + .018, c), (c, b - .018)):
        front(ob, x0, x1, z0 + .018, zm - .012, D - .004, 'walnut', grain='x'); front(ob, x0, x1, zm + .012, H - .045, D - .004, 'walnut', grain='x')
    for x in (a + .12, b - .12):
        for y in (.06, D - .05): ob.cyl((x, y), .011, 0, z0, 'metal.black', 14, .001)


def mirror_round(S, o):
    M = wall_frame(o['wall'], o['at'][0] * m); y, z, r = o['at'][1] * m, o['at'][2] * m, o['r'] * m; ob = Obj(o['id'], o['room'], o['name'], M=M); Q = T((y, 0, z)) @ Rx(-90)
    ob.lathe([(r, .002), (r + .004, .002), (r + .005, .003), (r + .005, .025), (r + .004, .026), (r - .001, .026), (r - .001, .018)], 'metal.black', seg=72, M=Q)
    g = Obj(o['id'] + '.glass', o['room'], o['name'], 'mirror', M=M @ Q); n = 72
    g.mesh([(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), .0195) for i in range(n)], [list(range(n))], 'mirror')


def mirror(S, o):
    M = wall_frame(o['wall'], o['at'][0] * m); y, z = o['at'][1] * m, o['at'][2] * m; w, h = [v * m for v in o['size']]; ob = Obj(o['id'], o['room'], o['name'], M=M); a, b, z0, z1 = y - w / 2, y + w / 2, z - h / 2, z + h / 2; f = .008
    for p, q in (((a, z0), (b, z0 + f)), ((a, z1 - f), (b, z1)), ((a, z0), (a + f, z1)), ((b - f, z0), (b, z1))): ob.box((p[0], 0, p[1]), (q[0], .024, q[1]), 'metal.black', .001, skip='-y')
    g = Obj(o['id'] + '.glass', o['room'], o['name'], 'mirror', M=M); g.quad([(b - f, .018, z0 + f), (a + f, .018, z0 + f), (a + f, .018, z1 - f), (b - f, .018, z1 - f)], 'mirror')


def mirror_lit(S, o):
    M = wall_frame(o['wall'], o['at'][0] * m); y, z = o['at'][1] * m, o['at'][2] * m; w, h = [v * m for v in o['size']]; rid = o['room']; r = .09; Q = T((y, 0, z)) @ Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    P = rrect(-w / 2, -h / 2, w / 2, h / 2, r, 8); ob = Obj(o['id'], rid, o['name'], M=M @ Q, group=o['group'], lamp=1)
    n = len(P); In = rrect(-w / 2 + .05, -h / 2 + .05, w / 2 - .05, h / 2 - .05, r - .04, 8)
    ob.mesh([(x, y_, .035) for x, y_ in P] + [(x, y_, .039) for x, y_ in P], [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)], 'metal.steel')
    ob.mesh([(x, y_, .002) for x, y_ in In] + [(x, y_, .035) for x, y_ in In], [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)], 'lacquer.white')
    g = Obj(o['id'] + '.glass', rid, o['name'], 'mirror', M=M @ Q); g.mesh([(x, y_, .039) for x, y_ in P], [list(range(n))], 'mirror')
    e = Obj(o['id'] + '.led', rid, o['name'], 'emit', M=M @ Q, group=o['group']); e.mesh([(x * .999, y_ * .999, .022) for x, y_ in In] + [(x * .999, y_ * .999, .033) for x, y_ in In], [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)], 'emit.led')
    # свет: четыре полосы за зеркалом светят в стену и четыре слабых лицевых
    F = M @ Q
    for x0, y0, x1, y1, dx, dy in ((-w / 2, h / 2 - .02, w / 2, h / 2 - .02, 0, 1), (-w / 2, -h / 2 + .02, w / 2, -h / 2 + .02, 0, -1), (w / 2 - .02, -h / 2, w / 2 - .02, h / 2, 1, 0), (-w / 2 + .02, -h / 2, -w / 2 + .02, h / 2, -1, 0)):
        L = math.hypot(x1 - x0, y1 - y0); c = F @ Vector(((x0 + x1) / 2, (y0 + y1) / 2, .02)); d = (F.to_3x3() @ Vector((dx, dy, -.05))).normalized(); ax = (F.to_3x3() @ Vector((x1 - x0, y1 - y0, 0))).normalized()
        lo = light('AREA', o['group'], c, 7 * L, 3500, size=L, size_y=.02, room=rid); Z = -d; Y = Z.cross(ax); lo.matrix_world = Matrix(((ax.x, Y.x, Z.x, c.x), (ax.y, Y.y, Z.y, c.y), (ax.z, Y.z, Z.z, c.z), (0, 0, 0, 1)))
    c = F @ Vector((0, 0, .045)); light('AREA', o['group'], c, 3.0, 3500, target=c + F.to_3x3() @ Vector((0, 0, 1)), size=w * .9, size_y=h * .9, room=rid)


# ------------------------------------------------------------------ ванная и прихожая

def doormat(S, o):
    x, y = [v * m for v in o['at']]; w, d = [v * m for v in o['size']]; ob = Obj(o['id'], o['room'], o['name']); ob.prism(rrect(x - w / 2, y - d / 2, x + w / 2, y + d / 2, .015, 3), 0, .012, 'coir', .002, bottom=False)


def vanity(S, o):
    M = wall_frame('e', o['x'] * m); a, b = o['from'] * m, o['to'] * m; D = o['depth'] * m; rid = o['room']; ob = Obj(o['id'], rid, o['name'], M=M); z0, z1 = .46, .80
    ob.box((a, 0, z0), (b, D - .021, z1), 'walnut', .001, grain='x', skip='-y'); ob.box((a + .004, D - .03, z0 + .004), (b - .004, D - .0195, z1 - .004), 'dark', 0, skip='-y')
    front(ob, a, b, z0, z0 + .165, D, 'walnut', grain='x'); front(ob, a, b, z0 + .185, z1, D, 'walnut', grain='x'); ob.box((a + .003, D - .021, z0 + .166), (b - .003, D - .018, z0 + .184), 'metal.black', 0, skip='-y')
    ob.box((a, 0, z1), (b, D + .004, z1 + .02), 'quartz', .0015, grain='x', skip='-y'); y = (a + b) / 2; zt = z1 + .02
    bs = Obj('basin', rid, 'Накладная раковина', M=M)
    bs.lathe([(0, .0), (.16, 0), (.185, .012), (.232, .075), (.25, .125), (.2505, .130), (.247, .132), (.243, .128), (.222, .075), (.175, .026), (.05, .016), (0, .015)], 'ceramic', (y, D * .5 + .01, zt), 56, sy=.72)
    bs.lathe([(0, 0), (.022, 0), (.022, .003), (0, .005)], 'metal.black', (y, D * .5 + .01, zt + .016), 20)
    # настенный смеситель
    z = zt + .235; Q = Rx(-90)
    bs.lathe([(0, 0), (.026, 0), (.026, .008), (0, .008)], 'metal.black', seg=24, M=T((y, 0, z)) @ Q); bs.tube(fillet([(y, .004, z), (y, .185, z), (y, .195, z - .03)], .012), .011, 'metal.black', 14)
    bs.lathe([(0, 0), (.026, 0), (.026, .008), (.016, .009), (.016, .045), (.014, .047), (0, .047)], 'metal.black', seg=24, M=T((y + .1, 0, z)) @ Q); bs.tube([(y + .1, .035, z), (y + .1, .036, z + .07)], .004, 'metal.black', 8)
    # дозатор и стакан
    bs.lathe([(0, 0), (.032, 0), (.034, .002), (.034, .12), (.030, .128), (.010, .132), (.010, .15), (0, .15)], 'plaster', (y + .33, .12, zt), 24); bs.tube(fillet([(y + .33, .12, zt + .145), (y + .33, .12, zt + .172), (y + .33, .165, zt + .170)], .008), .004, 'metal.black', 8)


def toilet(S, o):
    M = wall_frame('e', o['x'] * m); y = o['y'] * m; rid = o['room']
    lg = Obj('toilet-ledge', rid, 'Инсталляция', M=M); lg.box((y - .29, 0, 0), (y + .29, .15, 1.14), 'tile_wall', 0, skip='-y-z+z', grain='x', uvo=(.0, .0)); lg.box((y - .295, 0, 1.14), (y + .295, .156, 1.16), 'quartz', .0015, skip='-y')
    lg.box((y - .123, .15, .93), (y + .123, .159, 1.095), 'metal.black', .003, skip='-y'); lg.box((y - .1, .159, .975), (y - .004, .1615, 1.05), 'metal.black', .002, skip='-y'); lg.box((y + .004, .159, .975), (y + .1, .1615, 1.05), 'metal.black', .002, skip='-y')
    ob = Obj(o['id'], rid, o['name'], M=M); w0 = .15; n = 40

    def ring(z, wd, y0, y1, back):
        """сечение чаши: прямая спинка у стены и эллиптический нос"""
        P = []; yc = y1 - wd * 1.25
        for i in range(n + 1): t = math.pi * i / n; P.append((y + wd * math.cos(t), max(yc, y0) + (y1 - max(yc, y0)) * math.sin(t) ** .82, z))
        P.append((y - wd * back, y0, z)); P.append((y + wd * back, y0, z)); return P
    R = [ring(.085, .07, w0, .30, 1), ring(.10, .10, w0, .36, 1), ring(.18, .135, w0, .47, 1), ring(.27, .163, w0, .575, 1), ring(.345, .178, w0, .645, 1), ring(.385, .18, w0, .655, 1), ring(.392, .178, w0, .653, 1)]
    V = [p for r in R for p in r]; k = n + 3; F = []
    for j in range(len(R) - 1): F += [[j * k + i, j * k + (i + 1) % k, (j + 1) * k + (i + 1) % k, (j + 1) * k + i] for i in range(k)]
    F.append([k - 1 - i for i in range(k)]); F.append([(len(R) - 1) * k + i for i in range(k)]); ob.mesh(V, F, 'ceramic')
    for z0, z1, s in ((.394, .408, 1.0), (.410, .428, .995)):       # сиденье и крышка
        P = [(y + (px - y) * s, w0 + .035 + (py - w0) * .945 * s) for px, py, _ in ring(0, .181, w0, .657, 1)][:n + 1]; ob.prism(P, z0, z1, 'ceramic', .005, 3)
    # бумагодержатель на стене сбоку или, если там мебель, на её торце: "paper": [вдоль стены, отступ от стены, высота]
    a0, b0, c0 = [v * m for v in o['paper']] if 'paper' in o else (y - .42, 0, .72); sg = (.06 if y > a0 else -.06) if 'paper' in o else 0; roll = [(.02, 0), (.055, 0), (.055, .1), (.02, .1)]; ph = Obj('paper-holder', rid, 'Держатель бумаги', M=M)
    if sg: ph.tube(fillet([(a0, b0, c0), (a0 + sg, b0, c0), (a0 + sg, b0 + .14, c0)], .01), .006, 'metal.black', 8); ph.lathe(roll, 'paper', seg=28, M=T((a0 + sg, b0 + .02, c0)) @ Rx(-90))
    else: ph.tube(fillet([(a0, 0, c0), (a0, .06, c0), (a0 - .14, .06, c0)], .01), .006, 'metal.black', 8); ph.lathe(roll, 'paper', seg=28, M=T((a0 - .02, .06, c0)) @ Ry(-90))


def shower(S, o):
    rid = o['room']; y0, y1 = [v * m for v in o['y']]; g0, g1 = [v * m for v in o['glass']]; H = 2.1
    gl = Obj('shower.glass', rid, 'Стеклянная перегородка', 'glass'); t = .008
    for yy, fl in ((y0 - t / 2, 0), (y0 + t / 2, 1)): q = [(g0, yy, .012), (g1, yy, .012), (g1, yy, H), (g0, yy, H)]; gl.quad(q[::-1] if fl else q, 'glass.shower')
    ob = Obj(o['id'], rid, o['name'])
    ob.box((g0, y0 - .010, 0), (g1, y0 + .010, .014), 'metal.black', .001, skip='-z'); ob.box((g1 - .014, y0 - .010, .014), (g1, y0 + .010, H), 'metal.black', .001, skip='+x')
    ob.box((g0 - .001, y0 - .006, .014), (g0 + .004, y0 + .006, H), 'metal.black', .001); ob.tube([(g0 + .06, y0, H - .02), (g0 + .06, y0 - 1.0 * .0, S.hroom(rid))], .006, 'metal.black', 8, False)
    x0, x1 = 7.25, 8.87; ob.box((x0, y1 - .085, 0), (x1, y1 - .025, .0025), 'metal.black', .0005, skip='-z')
    # душевая стойка на северной стене
    x = 8.45; M = wall_frame('n', y1); r = Obj('shower-set', rid, 'Душевая система', M=M)
    r.box((x - .15, 0, 1.08), (x + .15, .035, 1.13), 'metal.black', .004, skip='-y'); r.tube(fillet([(x, .045, 1.10), (x, .045, 2.12), (x, .40, 2.12), (x, .40, 2.09)], .03), .0095, 'metal.black', 12)
    r.lathe([(0, 0), (.125, 0), (.127, .002), (.127, .008), (.125, .010), (.02, .012), (.016, .03), (0, .03)], 'metal.black', (x, .40, 2.07), 48); r.cyl((x, .045), .016, 1.95, 1.99, 'metal.black', 16)
    r.tube([(x - .13, .035, 1.105), (x - .13, .06, 1.105)], .018, 'metal.black', 16); r.tube([(x + .13, .035, 1.105), (x + .13, .06, 1.105)], .018, 'metal.black', 16)
    r.tube(fillet([(x - .05, .02, 1.08), (x - .05, .05, .72), (x - .16, .07, .74), (x - .10, .07, 1.45), (x - .02, .075, 1.62)], .06, 8), .0065, 'metal.steel', 8)
    r.lathe([(0, 0), (.012, 0), (.012, .12), (.045, .15), (.047, .165), (.044, .17), (0, .17)], 'metal.black', seg=24, M=T((x - .02, .06, 1.60)) @ Rx(-28))
    r.box((x + .25, 0, 1.10), (x + .46, .11, 1.112), 'metal.black', .001, skip='-y')
    for dx, h_, mt in ((.30, .17, 'plaster'), (.37, .15, 'fabric.head'), (.425, .10, 'metal.black')): r.lathe([(0, 0), (.026, 0), (.028, .002), (.028, h_ - .02), (.014, h_ - .008), (.014, h_), (0, h_)], 'plaster' if mt == 'plaster' else 'lacquer.greige' if mt == 'fabric.head' else mt, (x + dx, .055, 1.112), 20)


def towel_rail(S, o):
    M = wall_frame(o['wall'], o['at'][0] * m); y, z = o['at'][1] * m, o['at'][2] * m; w, h = [v * m for v in o['size']]; ob = Obj(o['id'], o['room'], o['name'], M=M); d = .06; a, b, z0, z1 = y - w / 2, y + w / 2, z - h / 2, z + h / 2
    for x in (a, b): ob.tube([(x, d, z0), (x, d, z1)], .012, 'metal.black', 12)
    for x in (a, b):
        for zz in (z0 + .08, z1 - .08): ob.tube([(x, 0, zz), (x, d, zz)], .008, 'metal.black', 8)
    bars = [z0 + .06 + i * (h - .12) / 7 for i in range(8)]
    for zz in bars: ob.tube([(a, d, zz), (b, d, zz)], .008, 'metal.black', 10)
    tw = Obj('towel', o['room'], 'Полотенце', M=M); zt = bars[-2]; ww = .34; x0 = y - ww / 2 + .02

    def f(u, v):
        L0, L1 = .52, .40; s = v * (L0 + L1 + .05); wv = math.sin(u * 7 + .6) * .004 * min(1, abs(s - L0) * 5) + math.sin(u * 13) * .0015
        if s < L0: return x0 + u * ww, d + .013 + wv + .006 * (1 - s / L0), zt + .012 - (L0 - s), u * ww, s
        if s < L0 + .05: t = (s - L0) / .05 * math.pi; return x0 + u * ww, d + .013 * math.cos(t), zt + .012 + .010 * math.sin(t), u * ww, s
        return x0 + u * ww, d - .013 - wv * .5, zt + .012 - (s - L0 - .05), u * ww, s
    tw.grid(f, 26, 46, 'fabric.towel', flip=True)


# ------------------------------------------------------------------ свет и электрика

def spots(S, sp):
    H = S.hroom(sp['room']); ob = Obj(f"spots-{sp['room']}", sp['room'], 'Встроенные светильники', group='general', lamp=1); e = Obj(f"spots-{sp['room']}.lens", sp['room'], 'Встроенные светильники', 'emit', group='general')
    for x, y in sp['at']:
        x, y = x * m, y * m
        ob.lathe([(.0396, -.0012), (.0406, -.0026), (.0424, -.0031), (.0435, -.0022), (.0435, -.0003)], 'lacquer.white', (x, y, H), 32)      # всё под плоскостью потолка: отверстия в нём нет
        e.grid(lambda u, v: (x + .0402 * v * math.cos(2 * math.pi * u), y + .0402 * v * math.sin(2 * math.pi * u), H - .0014, .0402 * v * math.cos(2 * math.pi * u), .0402 * v * math.sin(2 * math.pi * u)), 24, 2, 'emit.general')      # развёртка — метры от центра: глубину светильника рисует шейдер
        light('SPOT', 'general', (x, y, H - .006), sp['lm'] / 17, 3000, (x, y, 0), size=.03, spot=96, blend=.85, room=sp['room'])


def track(S, t):
    """магнитный трек: axis — вдоль какой оси, at — вторая координата, span — [начало, конец], heads — ['line', центр] линейный модуль на 10 ячеек или ['pair', центр] два цилиндра, spread — раствор света линейного модуля"""
    rid = t['room']; H = S.hroom(rid); ax = t['axis']; c = t['at'] * m; a, b = [v * m for v in t['span']]; Q = Matrix.Translation((0, c, H)) if ax == 'x' else Matrix(((0, -1, 0, c), (1, 0, 0, 0), (0, 0, 1, H), (0, 0, 0, 1))); K = 'metal.black'
    ob = Obj(t['id'], rid, t['name'], M=Q, group='general', lamp=1); e = Obj(t['id'] + '.lens', rid, t['name'], 'emit', M=Q, group='general'); w, d = .0135, t.get('drop', 6) * m
    ob.box((a, -w, -.004), (b, w, -.0004), K, 0, skip='+z'); [ob.box((a, y0, -d), (b, y1, -.0004), K, .0006, skip='+z') for y0, y1 in ((-w, -w + .0025), (w - .0025, w))]
    for k, p in t['heads']:
        p *= m
        if k == 'line':
            L = t.get('module', 290) * m; ob.box((p - L / 2, -.0108, -d - .0005), (p + L / 2, .0108, -.006), K, .0008, skip='+z')
            for i in range(10): x = p + (i - 4.5) * L / 10.6; e.lathe([(0, -d - .0012), (.0100, -d - .0012)], 'emit.track', (x, 0, 0), 14)
            lo = light('AREA', 'general', Q @ Vector((p, 0, -d - .003)), t['lm'] * .9 / 40, 3000, size=L * .92, size_y=.02, name='track', room=rid); lo.matrix_world = Q @ T((p, 0, -d - .003)); lo.data.spread = math.radians(t.get('spread', 180))
        else:
            for x in (p - .042, p + .042):
                ob.tube([(x, 0, -.01), (x, 0, -d - .012)], .0045, K, 8, False); ob.lathe([(0, -d - .006), (.0165, -d - .006), (.018, -d - .008), (.018, -d - .082), (.0170, -d - .083), (.0142, -d - .072), (0, -d - .072)][::-1], K, (x, 0, 0), 24); e.lathe([(0, -d - .073), (.0142, -d - .073)], 'emit.track', (x, 0, 0), 20)
                q = Q @ Vector((x, 0, -d - .084)); light('SPOT', 'general', q, t['lm'] / 17 * .55, 3000, (q.x, q.y, 0), size=.016, spot=62, blend=.8, name='track', room=rid)


def strip(S, s):
    """лента вне мебели: from, to — концы, dir — куда светит, W — ватт на метр, bare — видно только свет, glow — ореол на стене: {from, to, dir, face} или координата стены, если лента прячется в нише потолка; glowmat — оттенок ореола, на дереве glow.wood"""
    g = s.get('glow')
    if g is not None:
        if not isinstance(g, dict):          # ниша в потолке: ореол начинается у самого потолка и гаснет вниз
            i = 0 if abs(s['dir'][0]) > abs(s['dir'][1]) else 1; k = math.copysign(1, s['dir'][i]); a, b = [list(v) for v in (s['from'], s['to'])]; a[i] = b[i] = g - k * 2; a[2] = b[2] = S.hroom(s['room']) / m - 1; g = {'from': a, 'to': b, 'dir': [0, 0, -1], 'face': [-k if j == i else 0 for j in range(3)]}
        glow(S, s['room'], Matrix.Identity(4), [v * m for v in g['from']], [v * m for v in g['to']], g['dir'], g['face'], s.get('group', 'led'), mat=s.get('glowmat'))
    p, q = [v * m for v in s['from']], [v * m for v in s['to']]; led(S, s['room'], Matrix.Identity(4), p, q, s.get('w', 8) * m, s['dir'], s['W'], s.get('group', 'led'), s.get('bare', False), name=s['id'], see=s.get('see'))


def switches(S, El):
    """выключатели: keys — посты слева направо, в посте одна или две клавиши (general, led, decor, vent), for — комната, которой управляет.
    Розетки: set — механизмы подряд (s розетка, u USB, i интернет, h HDMI, p силовая, v видеодомофон), hide — за мебелью: только в списке"""
    PL, Q = 'plastic.white', .071

    def frame(o): w = o['wall']; return wall_frame(w, (o['at'][0] if w in 'ew' else o['at'][1]) * m), (o['at'][1] if w in 'ew' else o['at'][0]) * m, o['at'][2] * m
    for o in El['switches']:
        if o.get('hide'): continue
        M, s, z = frame(o); G = o['keys']; n = len(G); L = Q * n + .011; ob = Obj(o['id'], o['room'], 'Выключатель', M=M, switch=','.join(k for g in G for k in (g if len(g) == 2 else g * 2)), **({'ctl': o['for']} if 'for' in o else {}))
        left = 1 if o['wall'] in 'nw' else -1            # куда растёт координата вдоль стены, если смотреть на неё из комнаты
        ob.box((s - L / 2, 0, z - .041), (s + L / 2, .008, z + .041), PL, .0025, 2, skip='-y')
        for i, g in enumerate(G):
            c = s + left * (-L / 2 + .0055 + Q / 2 + i * Q)
            for k in range(len(g)): a, b = (-.0335, .0335) if len(g) == 1 else ((-.0335, -.0006), (.0006, .0335))[k]; ob.box((c + a, .008, z - .0335), (c + b, .0115, z + .0335), PL, .0012, skip='-y')
    for i, o in enumerate(El['sockets']):
        if o.get('hide'): continue
        M, s, z = frame(o); K = o['set']; n = len(K); pl = o.get('mat', PL)
        if K == 'v':
            ob = Obj(f'socket-{i + 1}', o['room'], 'Видеодомофон', M=M); ob.box((s - .095, 0, z - .062), (s + .095, .018, z + .062), PL, .004, 2, skip='-y'); ob.box((s - .087, .018, z - .050), (s + .060, .0184, z + .050), 'screen', 0, skip='-y'); continue
        ob = Obj(f'socket-{i + 1}', o['room'], 'Розетка' if K == 's' else 'Розеточный блок', M=M); L = Q * n + .011; ob.box((s - L / 2, 0, z - .041), (s + L / 2, .008, z + .041), pl, .0025, 2, skip='-y')
        for k, q in enumerate(K):
            c = s - L / 2 + .0055 + Q / 2 + k * Q
            if q in 'sp':
                ob.lathe([(.0205, .0085), (.0205, -.003), (0, -.003)][::-1], pl, seg=24, M=T((c, 0, z)) @ Rx(-90))
                for dx in (-.0095, .0095): ob.lathe([(0, .0002), (.0026, .0002)][::-1], 'dark', seg=10, M=T((c + dx, -.0028, z)) @ Rx(-90))
            else:
                ob.box((c - .0225, .008, z - .0225), (c + .0225, .0095, z + .0225), pl, .001, skip='-y')
                for x0, x1, h in {'u': ((-.0115, -.0055, .013), (.0055, .0115, .013)), 'i': ((-.0075, .0075, .012),), 'h': ((-.0085, .0085, .006),)}[q]: ob.box((c + x0, .0095, z - h / 2), (c + x1, .0098, z + h / 2), 'dark', 0, skip='-y')

def books(S, o, i):
    x, y, z = [v * m for v in o['at']]; ob = Obj(f'books-{i}', o['room'], 'Книги'); R = random.Random(i * 7 + 3); z0 = z; C = ['cover.a', 'cover.c', 'cover.b', 'cover.d']; R.shuffle(C)
    for k in range(o['n']):
        w, d, h = R.uniform(.19, .25), R.uniform(.25, .31), R.uniform(.014, .032); M = T((x + R.uniform(-.008, .008), y + R.uniform(-.008, .008), z0)) @ Rz(o.get('rot', 0) + R.uniform(-9, 9)); c = C[k % 4]; t = .0022
        ob.box((-w / 2, -d / 2, 0), (w / 2, d / 2, t), c, .0006, M=M); ob.box((-w / 2, -d / 2, h - t), (w / 2, d / 2, h), c, .0006, M=M); ob.box((-w / 2, -d / 2, t), (-w / 2 + t, d / 2, h - t), c, 0, M=M)
        ob.box((-w / 2 + t, -d / 2 + .004, t), (w / 2 - .004, d / 2 - .004, h - t), 'paper', 0, M=M); z0 += h


def bowl(S, o, i):
    x, y, z = [v * m for v in o['at']]; ob = Obj(f'bowl-{i}', o['room'], 'Ваза с грушами'); ob.lathe([(0, 0), (.06, 0), (.065, .004), (.115, .035), (.15, .07), (.153, .074), (.149, .075), (.112, .042), (.06, .014), (0, .012)], 'plaster', (x, y, z), 48)
    pr = [(0, .0), (.014, .001), (.028, .010), (.034, .026), (.031, .044), (.021, .062), (.013, .076), (.009, .084), (0, .087)]
    for a, r, t, s in ((10, .055, 62, 1), (130, .058, 70, .95), (250, .052, 58, 1.05), (70, .012, 12, .98)):
        M = T((x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)), z + (.040 if t > 20 else .070))) @ Rz(a + 40) @ Rx(t) @ Matrix.Scale(s, 4); ob.lathe(pr, 'fruit', seg=18, M=M); ob.tube([M @ Vector((0, 0, .084)), M @ Vector((.004, .002, .103))], .0013, 'wood.branch', 5)


def branches(ob, x, y, z, seed, H=.55, n=7):
    """сухие ветки с хлопковыми коробочками"""
    R = random.Random(seed)
    for i in range(n):
        a = 2 * math.pi * i / n + R.uniform(-.3, .3); sp = R.uniform(.10, .26); h = H * R.uniform(.7, 1.05); P = []
        for k in range(9):
            t = k / 8; P.append((x + math.cos(a) * sp * t ** 1.5 + R.uniform(-.006, .006) * t, y + math.sin(a) * sp * t ** 1.5 + R.uniform(-.006, .006) * t, z + h * t))
        ob.tube(P, .0021, 'wood.branch', 5, False)
        for k in range(4, 9):
            if R.random() < .82:
                p = Vector(P[k]) + Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-.2, .8))).normalized() * .014; r = R.uniform(.011, .019)
                ob.lathe([(r * math.sin(t) * (1 + .1 * math.sin(3 * t)), -r * math.cos(t)) for t in [math.pi * q / 6 for q in range(7)]], 'cotton', tuple(p), 9)
