"""Корпусная мебель по описанию из данных: фасады, ниши, тумбы, полки, стекло, лента. Миллиметры в системе стены: x вдоль стены (координата плана), y от стены в комнату, z вверх.
Запись: {"type": "case", "wall", "at": плоскость стены, "parts": [{"k": вид, "x": [..], "z": [..], "y": …, …}], "hide": [{"wall", "x", "z"}] — какие стены рядом закрыты}"""
import math, random
import kit
from mathutils import Matrix, Vector
from kit import Obj, wall_frame, fillet, rrect, light, rnd
from parts import led, glow, front, T, Rx, Ry, Rz

m = .001
WOOD = ('bamboo', 'wood', 'wood.light', 'oak.console', 'oak.table', 'walnut', 'veneer.bath1', 'veneer.bath2', 'veneer.dark')


SOLID = []          # что в мебели сплошное: (id, контур на плане, низ, верх). Разрез макета и плана закрывает это крышкой, иначе в шкаф видно насквозь


def span(p, k): v = p[k]; return v[0] * m, v[-1] * m


class Case:
    def __init__(s, S, o):
        s.S, s.o, s.rid = S, o, o['room']; s.M = wall_frame(o['wall'], o['at'] * m); s.H = S.hroom(s.rid); s.ob = Obj(o['id'], s.rid, o['name'], M=s.M); s.d = o.get('depth', 0); s.n = 0
        for p in o['parts']: getattr(s, 'p_' + p['k'])(p)
        for h in o.get('hide', []): S.behind(s.rid, h['wall'], h['x'][0] * m, h['x'][1] * m, h['z'][0] * m, h['z'][1] * m)

    def into(s, p):                       # предмет с другим именем: "obj": ["id", "Имя"]
        if 'obj' in p:
            i, n = p['obj']; q = next((o for o in Obj.all if o.id == i), None); return q or Obj(i, s.rid, n, M=s.M)
        return s.ob

    def solid(s, ob, P, c, d): SOLID.append((ob.id, [tuple((s.M @ Vector((x, y, 0)))[:2]) for x, y in P], c, min(d, s.H)))

    def slab(s, ob, a, b, y0, y1, c, d): s.solid(ob, [(a, y0), (b, y0), (b, y1), (a, y1)], c, d)

    def hide(s, p, y0):
        if y0 < .06 and not p.get('free'): a, b = span(p, 'x'); c, d = span(p, 'z'); s.S.behind(s.rid, s.o['wall'], a, b, c, d + (.05 if d > s.H - .02 else 0))

    def p_front(s, p):
        """сетка фасадов: x и z — линии деления; ends: какие торцы видны (l — к меньшей координате, r, t, b); back: до какой глубины идут торцы"""
        ob = s.into(p); X, Z = [v * m for v in p['x']], [v * m for v in p['z']]; y = p.get('y', s.d) * m; mt = p['mat']; g = p.get('grain'); e = p.get('ends', ''); y0 = p.get('back', 0) * m; t = p.get('t', 19) * m; top = Z[-1] > s.H - .001; Z[-1] -= .003 if top else 0
        for i, (a, b) in enumerate(zip(X, X[1:])):
            for j, (c, d) in enumerate(zip(Z, Z[1:])): front(ob, a, b, c, d, y, mt, p.get('gap', 1.5) * m, t, g, key=(s.o['id'], j if g == 'x' else i, p.get('key', 0)))
        ob.box((X[0] + .003, y - t - .010, Z[0] + .003), (X[-1] - .003, y - t - .0005, Z[-1] - (.003 if not top else 0)), 'dark', 0, skip='-y')
        w = .018; a, b, c, d = X[0], X[-1], Z[0], Z[-1]; yy = y - t - .001; s.slab(ob, a, b, y0, y, c, s.H if top else d)
        if 'l' in e: ob.box((a, y0, c), (a + w, yy, d), mt, .0008, skip='-y+x', grain='z' if g else None)
        if 'r' in e: ob.box((b - w, y0, c), (b, yy, d), mt, .0008, skip='-y-x', grain='z' if g else None)
        if 'b' in e: ob.box((a + ('l' in e) * w, y0, c), (b - ('r' in e) * w, yy, c + w), mt, .0008, skip='-y+z', grain='x' if g else None)
        if 't' in e: ob.box((a + ('l' in e) * w, y0, d - w), (b - ('r' in e) * w, yy, d), mt, .0008, skip='-y-z', grain='x' if g else None)
        s.hide(p, y0)

    def p_block(s, p):
        """сплошной объём: столешница, тумба, полка, цоколь"""
        ob = s.into(p); a, b = span(p, 'x'); c, d = span(p, 'z'); y0, y1 = p.get('y', [0, s.d]); y0, y1 = y0 * m, y1 * m; sk = p.get('skip', ('-y' if y0 < .002 else '') + ('-z' if c < .001 else '') + ('+z' if d > s.H - .001 else ''))
        ob.box((a, y0, c), (b, y1, min(d, s.H - .0005)), p['mat'], p.get('bev', 1.2) * m, 2 if p.get('bev', 1.2) > 2 else 1, grain=p.get('grain', 'x' if p['mat'] in WOOD else None), skip=sk, key=p.get('key')); s.slab(ob, a, b, y0, y1, c, d); s.hide(p, y0)

    def p_niche(s, p):
        """открытая ниша: стенки толщиной t, спинка back, полки shelves [z …], open — каких стенок нет (l r t b k), out — у каких боковых видна наружная сторона"""
        ob = s.into(p); a, b = span(p, 'x'); c, d = span(p, 'z'); y0, y1 = [v * m for v in p.get('y', [0, s.d])]; t = p.get('t', 16) * m; mt = p['mat']; op = p.get('open', ''); bk = p.get('back', mt); w = mt in WOOD; gv, gh = ('z', 'x') if w else (None, None)
        lo = a + (0 if 'l' in op else t); hi = b - (0 if 'r' in op else t); zl = c + (0 if 'b' in op else t); zh = d - (0 if 't' in op else t)
        if 'l' not in op: ob.box((a, y0, c), (a + t, y1, d), mt, .0008, skip='-y-z+z' + '-x' * ('l' not in p.get('out', '')), grain=gv)
        if 'r' not in op: ob.box((b - t, y0, c), (b, y1, d), mt, .0008, skip='-y-z+z' + '+x' * ('r' not in p.get('out', '')), grain=gv)
        if 'b' not in op: ob.box((lo, y0, c), (hi, y1, c + t), mt, .0008, skip='-y-z-x+x', grain=gh)
        if 't' not in op: ob.box((lo, y0, d - t), (hi, y1, d), mt, .0008, skip='-y+z-x+x', grain=gh)
        for q, u, v, e, f in (('l', a, a + t, c, d), ('r', b - t, b, c, d), ('b', lo, hi, c, c + t), ('t', lo, hi, d - t, d)):
            if q not in op: s.slab(ob, u, v, y0, y1, e, f)
        if 'k' not in op: ob.box((lo, y0 - .004, zl), (hi, y0 + .002, zh), bk, 0, skip='-y-x+x-z+z', grain='z' if bk in WOOD else None)
        for q in p.get('shelves', []): q = q if isinstance(q, dict) else {'z': q}; z = q['z'] * m; h = q.get('t', 18) * m; ob.box((lo, y0 + .002, z), (hi, y1 - q.get('in', 12) * m, z + h), q.get('mat', mt), .0008, skip='-y-x+x', grain=gh)
        s.hide(p, y0)

    def p_round(s, p):
        """скруглённый торец навесного шкафа: side — l или r, радиус равен ширине детали"""
        ob = s.into(p); a, b = span(p, 'x'); c, d = span(p, 'z'); y0, y1 = [v * m for v in p['y']]; r = b - a; q = [math.pi / 2 * i / 10 for i in range(11)]; g = .0015
        P = [(b - g, y0), (b - g, y1)] + [(b - r * math.sin(t), y1 - r + r * math.cos(t)) for t in q] + [(a, y0)] if p['side'] == 'l' else [(b, y0)] + [(a + r * math.cos(t), y1 - r + r * math.sin(t)) for t in q] + [(a + g, y1), (a + g, y0)]
        ob.prism(P, c, min(d, s.H - .001), p['mat'], .0012); s.solid(ob, P, c, d)

    def p_glass(s, p):
        """распашные дверцы: чёрная рама и тонированное стекло; x — линии деления"""
        ob = s.into(p); X = [v * m for v in p['x']]; c, d = span(p, 'z'); y = p.get('y', s.d) * m; f = p.get('frame', 24) * m; t = .020; K = p.get('mat', 'metal.black'); s.n += 1; gl = Obj(f"{s.o['id']}.glass{s.n if s.n > 1 else ''}", s.rid, s.o['name'], 'glass', M=s.M); d = min(d, s.H - .003)
        for a, b in zip(X, X[1:]):
            a += .0015; b -= .0015; u, v = c + .0015, d - .0015
            for q, r in (((a, u), (a + f, v)), ((b - f, u), (b, v)), ((a + f, u), (b - f, u + f)), ((a + f, v - f), (b - f, v))): ob.box((q[0], y - t, q[1]), (r[0], y, r[1]), K, .001)
            z = y - t / 2; gl.quad([(b - f, z, u + f), (a + f, z, u + f), (a + f, z, v - f), (b - f, z, v - f)], p.get('glass', 'glass.smoke'))

    def p_handle(s, p):
        """вертикальная чёрная ручка-планка у края фасада"""
        ob = s.into(p); c, d = span(p, 'z'); y = p.get('y', s.d) * m; w = p.get('w', 16) * m / 2
        for x in p['x']: x *= m; ob.box((x - w, y + .012, c), (x + w, y + .026, d), 'metal.black', .0015); [ob.box((x - .005, y - .001, z - .008), (x + .005, y + .013, z + .008), 'metal.black', 0, skip='-y+y') for z in (c + .04, d - .04)]

    def p_lamp(s, p):
        """маленький спот внутри мебели: at [x, y, z], W, kelvin, spot — угол конуса; самого светильника не видно"""
        q = s.M @ kit.Vector([v * m for v in p['at']]); light('SPOT', p.get('group', 'led'), q, p['W'], 0, (q.x, q.y, 0), size=.012, spot=p.get('spot', 90), blend=p.get('blend', .7), name='lamp-' + s.o['id'], room=s.rid).data.color = kit.kelvin(p.get('kelvin', 2700))      # свой оттенок, не общий для группы

    def p_led(s, p):
        """лента: линия от p к q (мм в системе стены), куда светит, ватт на метр; glow — с какого отступа от ленты начинается ореол на стене, gy — на какой глубине он лежит, gm — его материал"""
        if 'glow' in p:
            d = kit.Vector((p['dir'][0], 0, p['dir'][2])).normalized(); a, b = [kit.Vector((v[0], p.get('gy', 2.8), v[2])) + d * p['glow'] for v in (p['p'], p['q'])]; glow(s.S, s.rid, s.M, a * m, b * m, d, (0, 1, 0), p.get('group', 'led'), mat=p.get('gm'))
        led(s.S, s.rid, s.M, [v * m for v in p['p']], [v * m for v in p['q']], p.get('w', 10) * m, p['dir'], p['W'], p.get('group', 'led'), name=p.get('name', 'led-' + s.o['id']), see=p.get('see'))

    def p_oven(s, p):
        """встроенная духовка: чёрное стекло, верхняя панель с экраном и ручкой, окно, ручка-скоба"""
        ob = s.into(p); a, b = span(p, 'x'); c, d = span(p, 'z'); y = p.get('y', s.d) * m; G = 'glass.black'; h = .105; s.slab(ob, a, b, 0, y, c, d); ob.box((a + .001, y - .02, c + .001), (b - .001, y, d - .001), 'metal.black', .001, skip='-y'); ob.box((a + .004, y, d - h), (b - .004, y + .004, d - .004), G, .001, skip='-y'); ob.box((a + .004, y, c + .004), (b - .004, y + .004, d - h - .005), G, .001, skip='-y')
        x = (a + b) / 2; W = b - a; ob.lathe([(0, 0), (.019, 0), (.019, .014), (.017, .016), (0, .016)], 'metal.black', seg=24, M=T((x + W * .27, y + .004, d - h / 2)) @ Rx(-90)); ob.box((x - .06, y + .0036, d - h / 2 - .014), (x + .06, y + .0046, d - h / 2 + .014), 'screen', 0, skip='-y')
        zf = d - h - .028; ob.box((a + .035, y + .030, zf - .006), (b - .035, y + .042, zf + .006), 'metal.black', .003, 2); [ob.box((u - .006, y + .003, zf - .005), (u + .006, y + .032, zf + .005), 'metal.black', .001) for u in (a + .06, b - .06)]
        ob.box((a + W * .14, y + .0036, c + (d - c) * .20), (b - W * .14, y + .0046, d - h - .075), 'glass.oven', 0, skip='-y')


def case(S, o): Case(S, o)


def lids():
    """сечения мебели по высоте: [id, низ, верх, [[контур, дыры…], …]]. У каждого предмета свои слои, внутри слоя его детали слиты в одну фигуру"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    res = []; ids = list(dict.fromkeys(q[0] for q in SOLID))
    for i in ids:
        Q = [q for q in SOLID if q[0] == i]; Z = sorted({round(z, 4) for q in Q for z in q[2:]}); last = None
        for z0, z1 in zip(Z, Z[1:]):
            c = (z0 + z1) / 2; g = unary_union([Polygon(q[1]).buffer(.0012, join_style=2) for q in Q if q[2] < c < q[3]] or [Polygon()]).buffer(-.0012, join_style=2)
            P = [[[[round(x, 3), round(y, 3)] for x, y in r.coords[:-1]] for r in [p.exterior, *p.interiors]] for p in getattr(g, 'geoms', [g]) if p.area > .002]
            if last and last[3] == P and abs(last[2] - z0) < 1e-6: last[2] = round(z1, 3)
            elif P: last = [i, round(z0, 3), round(z1, 3), P]; res.append(last)
            else: last = None
    return res


def tv(S, o):
    """телевизор на кронштейне: y — вынос экрана от плоскости at"""
    M = wall_frame(o['wall'], o['at'] * m); c, z = o['x'] * m, o['z'] * m; W, H = [v * m for v in o['size']]; y = o.get('y', 60) * m; ob = Obj(o['id'], o['room'], o['name'], M=M); ob.box((c - .25, 0, z - .18), (c + .25, y - .035, z + .18), 'metal.black', 0, skip='-y'); ob.box((c - W / 2, y - .035, z - H / 2), (c + W / 2, y, z + H / 2), 'metal.black', .003); e = .005; ch = o.get('chin', 13) * m
    ob.quad([(c + W / 2 - e, y + .0006, z - H / 2 + ch), (c - W / 2 + e, y + .0006, z - H / 2 + ch), (c - W / 2 + e, y + .0006, z + H / 2 - e), (c + W / 2 - e, y + .0006, z + H / 2 - e)], o.get('mat', 'glass.black'))


def mirror_wall(S, o):
    """зеркало: листы с тонкими стыками; x и z — линии стыков, t — отступ от стены (место под ленту)"""
    M = wall_frame(o['wall'], o['at'] * m); X, Z = [v * m for v in o['x']], [v * m for v in o['z']]; t = o.get('t', 6) * m; ob = Obj(o['id'], o['room'], o['name'], M=M); g = Obj(o['id'] + '.glass', o['room'], o['name'], 'mirror', M=M); H = S.hroom(o['room']); Z[-1] = min(Z[-1], H - .001); a, b, c, d = X[0], X[-1], Z[0], Z[-1]; q = .0008
    ob.box((a, 0, c), (b, t - .0005, d), 'dark', 0, skip='-y'); S.behind(o['room'], o['wall'], a, b, c, d + (.05 if d > H - .02 else 0))
    for x0, x1 in zip(X, X[1:]):
        for z0, z1 in zip(Z, Z[1:]): g.quad([(x1 - q, t, z0 + q), (x0 + q, t, z0 + q), (x0 + q, t, z1 - q), (x1 - q, t, z1 - q)], 'mirror')


def recess(S, o):
    """ниша в стене: проём в стене режет shell.walls по списку recesses"""


def radiator(S, o):
    """секционный радиатор с гладкими плоскими секциями; стоит на пороге или висит: z — [низ, верх]"""
    M = wall_frame(o['wall'], o['at'] * m); a, b = [v * m for v in o['x']]; c, d = [v * m for v in o['z']]; y = o.get('y', 0) * m; ob = Obj(o['id'], o['room'], o['name'], M=M); n = round((b - a) / .08); w = (b - a) / n; D = .085; K = 'lacquer.white'
    for i in range(n):
        x = a + i * w; e = '' if i in (0, n - 1) else ''; ob.box((x + .0008, y + D - .014, c), (x + w - .0008, y + D, d), K, .003, 2, skip='-y'); ob.box((x + .0008, y + .002, c), (x + w - .0008, y + .016, d), K, .003)
        ob.box((x + w * .22, y + .016, c + .004), (x + w * .78, y + D - .014, d - .004), K, .001, skip='-y+y')
        for z in (c + .035, d - .035): ob.box((x, y + .02, z - .02), (x + w, y + D - .018, z + .02), K, .004, skip='-x+x')
    for x0, x1, g in ((a - .0005, a + .010, 1), (b - .010, b + .0005, -1)):                       # торцы с прорезями
        ob.box((x0, y + .012, c + .002), (x1, y + D - .010, d - .002), K, .002); xs = x0 if g > 0 else x1
        for k in range(4):
            for q in range(4): z0 = c + .055 + k * (d - c - .11) / 4 + .012; ob.box((xs - .0006, y + .028 + q * .009, z0), (xs + .0006, y + .0325 + q * .009, z0 + (d - c - .11) / 4 - .024), 'dark', 0, skip='+x' if g > 0 else '-x')
