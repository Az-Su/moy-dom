"""Коробка квартиры из данных: полы, стены, потолки, проёмы, окна, двери, плинтус, разрезы."""
import math, random
import kit
from shapely.geometry import Polygon, box as sbox, LineString
from shapely.ops import unary_union
from mathutils import Matrix, Vector
from kit import Obj, wall_frame, fillet, rrect, light, rnd

m = .001


def rect(o):
    a = o['rect']; return sbox(a[0] * m, a[1] * m, a[2] * m, a[3] * m)


def polys(g):
    if g.is_empty: return []
    return [g] if g.geom_type == 'Polygon' else [p for p in g.geoms if p.geom_type == 'Polygon']


class Shell:
    def __init__(s, D):
        P = D['project']; s.D = D; s.H = P['ceiling'] * m; s.gap = P.get('gap', 11) * m; s.up = .015 if s.gap else 0; s.extra = {}; s.cover = {}   # (room, wall) -> [(from, to)] где плинтус не нужен
        s.hid = {}                                                         # (room, wall) -> [(from, to, z0, z1)] закрытое мебелью: стена за ней есть, но места на карте света почти не занимает
        s.rooms = {r['id']: r for r in D['rooms']}
        s.open = {o['id']: o for o in D['openings']}
        for o in D['openings']:                                            # скрытая дверь: штукатурка доходит до коробки, поэтому проём в стене равен полотну с зазором
            if 'size' not in o or 'rough' in o: continue
            w, h = o['size']; g = 7; o['rough'] = {'rect': o['rect'], 'z': o['z']}; x0, y0, x1, y1 = o['rect']; c = (y0 + y1) / 2 if x1 - x0 < y1 - y0 else (x0 + x1) / 2
            o['rect'] = [x0, c - w / 2 - g, x1, c + w / 2 + g] if x1 - x0 < y1 - y0 else [c - w / 2 - g, y0, c + w / 2 + g, y1]; o['z'] = [0, h + g]
        s.poly = {k: Polygon([(x * m, y * m) for x, y in r['poly']]) for k, r in s.rooms.items()}

    def hroom(s, rid): return s.rooms[rid].get('ceilingHeight', s.D['project']['ceiling']) * m

    def hide_plinth(s, room, wall, a, b): s.cover.setdefault((room, wall), []).append((a, b))

    def behind(s, room, wall, a, b, z0, z1):
        """мебель вплотную к стене: a, b — мировые координаты вдоль стены, метры"""
        s.hid.setdefault((room, wall), []).append((a, b, z0, z1))
        if z0 < .06: s.hide_plinth(room, wall, a, b)

    def inside(s, rid, x, y):
        from shapely.geometry import Point
        return s.poly[rid].contains(Point(x, y))

    def edges(s, rid):
        """рёбра комнаты: имя стены, начало, конец (против часовой, комната слева)"""
        P = list(s.poly[rid].exterior.coords)[:-1]
        if Polygon(P).exterior.is_ccw is False: P = P[::-1]
        out = []
        for i in range(len(P)):
            a, b = P[i], P[(i + 1) % len(P)]; dx, dy = b[0] - a[0], b[1] - a[1]
            w = 's' if dx > abs(dy) else 'n' if -dx > abs(dy) else 'e' if dy > 0 else 'w'
            out.append((w, a, b))
        return out

    def side(s, o, rid):
        """к какой стене комнаты прилегает проём: (стена, координата)"""
        x0, y0, x1, y1 = [v * m for v in o['rect']]
        for w, a, b in s.edges(rid):
            if w in 'ns' and (abs(a[1] - y0) < 1e-6 or abs(a[1] - y1) < 1e-6) and min(a[0], b[0]) <= x0 + 1e-6 and max(a[0], b[0]) >= x1 - 1e-6: return w, a[1]
            if w in 'ew' and (abs(a[0] - x0) < 1e-6 or abs(a[0] - x1) < 1e-6) and min(a[1], b[1]) <= y0 + 1e-6 and max(a[1], b[1]) >= y1 - 1e-6: return w, a[0]
        return None

    # -------------------------------------------------------------- полы
    def floor_poly(s, rid):
        g = [s.poly[rid]]
        for o in s.D['openings']:
            if o['kind'] == 'window' or s.floor_owner(o) != rid: continue
            g.append(rect(o).buffer(1e-7))
        return unary_union(g).buffer(0)

    def floor_owner(s, o):
        if 'floor' in o: return o['floor']
        r = [rid for rid in s.rooms if s.side(o, rid)]
        return r[0] if r else None

    def floor(s, rid, mat, d, oid=None, kind='floor', name=None, zone=None, **props):
        F = s.floor_poly(rid); fl = s.rooms[rid]['floor']; Z = [sbox(*[v * m for v in z['rect']]) for z in fl.get('zones', [])]
        F = F.intersection(Z[zone]) if zone is not None else F.difference(unary_union(Z)) if Z else F
        ob = Obj(oid or f'{rid}.floor', rid, name or 'Пол', kind, **props); R = random.Random(kit.seed({'id': rid, **fl}, 97) + 5); ob.floor = F
        if mat.startswith('oak_herring'): s.herring(ob, F, mat, R)
        elif mat.startswith('laminate'): s.boards(ob, F, mat)
        elif mat.startswith('oak'): s.planks(ob, F, mat, d, R)
        else:
            x0, y0, _, _ = F.bounds; u0, v0 = [v * m for v in (fl if zone is None else fl['zones'][zone]).get('tile', [x0 / m, y0 / m])]
            if d == 90:                                        # плитка длинной стороной вдоль y
                for p in polys(F): s.flat(ob, p, 0, mat, (-u0, -v0), swap=True)
            else:
                for p in polys(F): s.flat(ob, p, 0, mat, (-u0, -v0))
        return ob

    def boards(s, ob, F, mat, W=.21, T=2.1, y0=-.097):
        """доски вдоль x по одной сетке на всю квартиру: рисунок не рвётся в проёмах, длина от 1,4 до 2,1 м. Ширина и положение швов сняты с рендера коридора"""
        x0, b0, x1, b1 = F.bounds
        for i in range(math.floor((b0 - y0) / W), math.ceil((b1 - y0) / W)):
            Q = random.Random(9000 + i); a = -9.6 - Q.uniform(0, 2); k = 0
            while a < x1:
                L = Q.choice([1.4, 1.7, 1.9, 2.1]); b = y0 + i * W; k += 1

                class M_:
                    def __init__(q, a, b): q.a, q.b = a, b
                    def __call__(q, l, w): return q.a + l, q.b + w
                    def inv(q, x, y): return x - q.a, y - q.b
                if a + L > x0: s.plank(ob, F, L, W, M_(a, b), mat, random.Random(i * 7919 + k), round(T / W), T)
                a += L

    def flat(s, ob, p, z, mat, uvo=(0, 0), down=False, swap=False):
        """горизонтальная плоскость из многоугольника (с отверстиями режется на вертикальные полосы)"""
        xs = sorted({round(c[0], 6) for r in [p.exterior, *p.interiors] for c in r.coords})
        for a, b in zip(xs, xs[1:]):
            for q in polys(p.intersection(sbox(a, -99, b, 99))):
                c = list(q.exterior.coords)[:-1]
                if not q.exterior.is_ccw: c = c[::-1]
                c = [(x, y, z) for x, y in c]
                if down: c = c[::-1]
                ob.mesh(c, [list(range(len(c)))], mat, uvs=[(y + uvo[1], x + uvo[0]) if swap else (x + uvo[0], y + uvo[1]) for x, y, _ in c])

    def plank(s, ob, F, L, W, M, mat, R, rows, T=2.4, end=.003):
        """одна планка L×W: прямоугольник в локальных координатах, матрица M (2D) ставит её на пол"""
        k = R.randrange(rows); u0 = R.uniform(end, T - end - L) if L < T - 2 * end else 0; fl = R.random() < .5; fv = R.random() < .5
        v0 = k * W
        for a, b, off in ((0, end, 'a'), (end, L - end, 'm'), (L - end, L, 'b')):
            q = Polygon([M(a, 0), M(b, 0), M(b, W), M(a, W)]).intersection(F)
            for g in polys(q):
                if g.area < 1e-7: continue
                c = list(g.exterior.coords)[:-1]
                if not g.exterior.is_ccw: c = c[::-1]
                uv = []
                for x, y in c:
                    lx, ly = M.inv(x, y); lx = min(max(lx, a), b)
                    u = lx if off == 'a' else T - (L - lx) if off == 'b' else u0 + ((L - lx) if fl else lx)
                    uv.append((u, v0 + (W - ly if fv else ly)))
                ob.mesh([(x, y, 0) for x, y in c], [list(range(len(c)))], mat, uvs=uv)

    def planks(s, ob, F, mat, d, R, W=.2):
        x0, y0, x1, y1 = F.bounds; ang = math.radians(d)
        along = abs(math.sin(ang)) > .7
        a0, a1, b0, b1 = (y0, y1, x0, x1) if along else (x0, x1, y0, y1)
        n = math.ceil((b1 - b0) / W); off = -((n * W - (b1 - b0)) / 2)
        last = None
        for i in range(n):
            b = b0 + off + i * W; a = a0 - R.uniform(.1, 1.9)
            while a < a1:
                L = R.choice([1.2, 1.5, 1.8, 2.1, 2.2]); e = a + L

                class M_:
                    def __init__(q, a, b): q.a, q.b = a, b
                    def __call__(q, l, w): return (q.b + W - w, q.a + l) if along else (q.a + l, q.b + w)
                    def inv(q, x, y): return (y - q.a, q.b + W - x) if along else (x - q.a, y - q.b)
                if e > a0: s.plank(ob, F, L, W, M_(a, b), mat, R, 12)
                a = e

    def herring(s, ob, F, mat, R, W=.1, L=.6):
        x0, y0, x1, y1 = F.bounds; c45 = math.sqrt(.5); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; n = round(L / W)
        rad = int(math.hypot(x1 - x0, y1 - y0) / 2 / W) + n + 2

        class M_:
            def __init__(q, ox, oy, vert): q.o, q.v = (ox, oy), vert
            def loc(q, l, w): return (q.o[0] + W - w, q.o[1] + l) if q.v else (q.o[0] + l, q.o[1] + w)
            def __call__(q, l, w):
                X, Y = q.loc(l, w); return (cx + (X - Y) * c45, cy + (X + Y) * c45)
            def inv(q, x, y):
                dx, dy = x - cx, y - cy; X, Y = (dx + dy) * c45, (dy - dx) * c45
                return (Y - q.o[1], q.o[0] + W - X) if q.v else (X - q.o[0], Y - q.o[1])
        for j in range(-rad, rad):
            for i in range(-rad, rad):
                k = (i - j) % (2 * n)
                if k == 0: M = M_(i * W, j * W, False)
                elif k == 2 * n - 1: M = M_(i * W, j * W, True)
                else: continue
                c = M(L / 2, W / 2)
                if x0 - L < c[0] < x1 + L and y0 - L < c[1] < y1 + L: s.plank(ob, F, L, W, M, mat, R, 24)

    # -------------------------------------------------------------- стены и потолок
    def walls(s, rid):
        r = s.rooms[rid]; H = s.hroom(rid); top = H + s.up; num = {}; ob = None; mat = r['wall']
        for w, a, b in s.edges(rid):
            L = math.dist(a, b); d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L); ns = w in 'ns'; sg = d[0] if ns else d[1]; org = a[0] if ns else a[1]; at = a[1] if ns else a[0]; t = lambda v: (v - org) * sg; holes = []; hide = []
            for o in s.D['openings']:
                sd = s.side(o, rid)
                if not sd or sd[0] != w or abs(sd[1] - at) > 1e-6: continue
                x0, y0, x1, y1 = [v * m for v in o['rect']]; q = sorted((t(x0), t(x1)) if ns else (t(y0), t(y1))); z = [o['z'][0] * m, o['z'][1] * m]
                if z[1] >= s.H - 1e-6: z[1] = top
                holes.append((q[0], q[1], z[0], z[1]))
            doors = [h for h in holes if h[2] < .05]
            for k in s.D.get('boxes', []):                             # ниша короба, которая уходит вглубь стены
                if 'deep' in k and k['room'] == rid and {'n': 's', 's': 'n', 'e': 'w', 'w': 'e'}[k['front']] == w: q = sorted((t(k['hole'][0] * m), t(k['hole'][1] * m))); holes.append((*q, k['hole'][2] * m, k['hole'][3] * m)) if q[0] > 0 and q[1] < L else 0
            for k in s.D.get('recesses', []):
                if k['room'] == rid and k['wall'] == w and abs(k['at'] * m - at) < 1e-6: q = sorted((t(k['x'][0] * m), t(k['x'][1] * m))); holes.append((*q, k['z'][0] * m, k['z'][1] * m)); s.recess(k, w, at); (s.hide_plinth(rid, w, k['x'][0] * m, k['x'][1] * m) if k['z'][0] < 50 else 0)
            for k in s.D.get('skins', []):
                if k['room'] != rid or k['wall'] != w: continue
                q = sorted((t(k['x'][0] * m), t(k['x'][1] * m))); z = k.get('z', [0, 0]); z = (z[0] * m, z[1] * m if 0 < z[1] < H / m - 1 else top)
                if q[0] < -1e-6 or q[1] > L + 1e-6 or ('at' in k and abs(k['at'] * m - at) > 1e-6): continue
                s.skin(k, rid, w, at, z, H); (hide if k.get('t') else holes).append((q[0], q[1], *z))
                if z[0] < .05: s.hide_plinth(rid, w, k['x'][0] * m, k['x'][1] * m)
            for p, q, z0, z1 in s.hid.get((rid, w), []):
                e = sorted((t(p), t(q))); e = (max(e[0], 0), min(e[1], L))
                if e[1] - e[0] > .02: hide.append((*e, max(z0, 0), min(z1, top)))
            J = sorted(v for v in [t(q * m) for q in r.get('joints', {}).get(w, [])] if .001 < v < L - .001); j1 = lambda v: next((q for q in J if q > v), L) if J else L      # стыки плитки с развёртки: каждый столбец начинает рисунок заново
            S = sorted({0, L, *J, *[min(max(v, 0), L) for h in holes + hide for v in h[:2]]}); Z = sorted({0, top, *[min(v, top) for h in holes + hide for v in h[2:4]]})
            if ob is None or L > .06: num[w] = num.get(w, 0) + 1; ob = Obj(f'{rid}.wall.{w}' + (str(num[w]) if num[w] > 1 else ''), rid, 'Стена', 'wall', wall=w)
            P = lambda t, z: (a[0] + d[0] * t, a[1] + d[1] * t, z)
            for s0, s1 in zip(S, S[1:]):
                for z0, z1 in zip(Z, Z[1:]):
                    c = ((s0 + s1) / 2, (z0 + z1) / 2); at_ = lambda A: any(h[0] < c[0] < h[1] and h[2] < c[1] < h[3] for h in A)
                    if s1 - s0 < 1e-5 or z1 - z0 < 1e-5 or at_(holes): continue
                    f = 77 if at_(hide) else 0; q1 = j1(c[0]); ob.quad([P(s1, z0), P(s0, z0), P(s0, z1), P(s1, z1)], mat, [(q1 - s1 + f, z0), (q1 - s0 + f, z0), (q1 - s0 + f, z1), (q1 - s1 + f, z1)])
            if r.get('plinth'): s.plinth(ob, rid, w, a, d, L, doors)

    def recess(s, k, w, at):
        """ниша в толще стены цветом стены (или mat)"""
        ob = Obj(k['id'], k['room'], k.get('name', 'Ниша'), 'wall', M=wall_frame(w, at)); a, b, z0, z1, d = k['x'][0] * m, k['x'][1] * m, k['z'][0] * m, k['z'][1] * m, -k['depth'] * m; mt = k.get('mat', s.rooms[k['room']]['wall'])
        ob.quad([(b, d, z0), (a, d, z0), (a, d, z1), (b, d, z1)], mt, [(b, z0), (a, z0), (a, z1), (b, z1)]); ob.quad([(a, 0, z0), (a, 0, z1), (a, d, z1), (a, d, z0)], mt); ob.quad([(b, 0, z1), (b, 0, z0), (b, d, z0), (b, d, z1)], mt); ob.quad([(a, 0, z1), (b, 0, z1), (b, d, z1), (a, d, z1)], mt)
        if z0 > .01: ob.quad([(b, 0, z0), (a, 0, z0), (a, d, z0), (b, d, z0)], mt)
        else: s.extra.setdefault(k['room'], []).append((w, a, b, at, d))

    def skin(s, k, rid, w, at, z, H):
        """отделка участка стены: бамбук, панели, плитка. t — выступ, grooves — [координата, ширина] вертикальных пазов, joints — отметки горизонтальных"""
        ob = Obj(k['id'], rid, k.get('name', 'Стеновая панель'), 'wall', M=wall_frame(w, at), wall=w); t = k.get('t', 0) * m; x0, x1 = sorted(v * m for v in k['x']); mat = k['mat']; g = sorted((q[0] * m, q[1] * m, (q[2] if len(q) > 2 else 12) * m, q[3] if len(q) > 3 else 'dark') for q in k.get('grooves', [])); j = [(c * m, q * m) for c, q in k.get('joints', [])]; dp = .012; R = random.Random(kit.seed(k, 991))
        X = [x0, *[v for c, q, _, _ in g for v in (c - q / 2, c + q / 2)], x1]; Z = [z[0], *[v for c, q in sorted(j) for v in (c - q / 2, c + q / 2)], z[1]]; grain = k.get('grain')
        for i in range(0, len(X), 2):
            for n in range(0, len(Z), 2):
                a, b, c, e = X[i], X[i + 1], Z[n], Z[n + 1]
                if b - a < 1e-4 or e - c < 1e-4: continue
                o = (R.random() * 2.4, R.random() * 2.4) if grain else (-x0, 0); uv = (lambda x, y, z: (z + o[0], x + y + o[1])) if grain == 'z' else (lambda x, y, z: (x + y + o[0], z + o[1])); Q = lambda p: ob.quad(p, mat, [uv(*v) for v in p])
                Q([(b, t, c), (a, t, c), (a, t, e), (b, t, e)]); r = i + 2 < len(X)
                if i or t: y = t - g[i // 2 - 1][2] if i else 0; Q([(a, t, c), (a, y, c), (a, y, e), (a, t, e)])
                if r or t: y = t - g[i // 2][2] if r else 0; Q([(b, y, c), (b, t, c), (b, t, e), (b, y, e)])
                if t and n == 0 and c > .01: Q([(b, 0, c), (a, 0, c), (a, t, c), (b, t, c)])
                if t and n + 2 >= len(Z) and e < H - .01: Q([(a, 0, e), (b, 0, e), (b, t, e), (a, t, e)])
        for i in range(1, len(X) - 1, 2):                      # глубокий паз не должен светиться сверху и снизу
            y, mt = t - g[i // 2][2], g[i // 2][3]
            if g[i // 2][2] > .015:
                for h, f in ((z[1], 1), (z[0], 0)): q = [(X[i], t, h), (X[i + 1], t, h), (X[i + 1], y, h), (X[i], y, h)]; ob.quad(q if f else q[::-1], mt)
        for i in range(1, len(X) - 1, 2): y, mt = t - g[i // 2][2], g[i // 2][3]; ob.quad([(X[i + 1], y, z[0]), (X[i], y, z[0]), (X[i], y, z[1]), (X[i + 1], y, z[1])], mt, [(X[i + 1], z[0]), (X[i], z[0]), (X[i], z[1]), (X[i + 1], z[1])])
        for n in range(1, len(Z) - 1, 2): ob.quad([(x1, t - dp, Z[n]), (x0, t - dp, Z[n]), (x0, t - dp, Z[n + 1]), (x1, t - dp, Z[n + 1])], 'dark')

    def plinth(s, ob, rid, w, a, d, L, holes):
        cut = [(h[0], h[1]) for h in holes]; kind = 'hidden' if w in s.rooms[rid].get('shadow', '') else s.rooms[rid]['plinth']
        for p, q in s.cover.get((rid, w), []):
            t = sorted([(v - (a[0] if w in 'ns' else a[1])) * (d[0] if w in 'ns' else d[1]) for v in (p, q)]); cut.append((t[0], t[1]))
        free = [(0, L)]
        for c0, c1 in cut: free = [(x, y) for f0, f1 in free for x, y in ((f0, min(f1, c0)), (max(f0, c1), f1)) if y - x > .01]
        for f0, f1 in free:
            M = Matrix(((d[0], -d[1], 0, a[0]), (d[1], d[0], 0, a[1]), (0, 0, 1, 0), (0, 0, 0, 1)))
            if kind == 'hidden': ob.quad([(f1, .0006, 0), (f0, .0006, 0), (f0, .0006, .02), (f1, .0006, .02)], 'dark', M=M)      # теневой: чёрная полоса 20 мм вровень со стеной
            else: h, t = (.05, .012) if kind == 'classic' else (.06, .011); ob.box((f0, 0, 0), (f1, t, h), s.rooms[rid]['wall'], bev=.002, skip='-y-z', M=M, uvo=(0, 0))

    def boxes(s):
        """короба: видимые грани как стены комнаты; hole — ниша на лицевой стороне (её нутро строит мебель)"""
        for k in s.D.get('boxes', []):
            rid = k['room']; r = s.rooms[rid]; x0, y0, x1, y1 = [v * m for v in k['rect']]; z0, z1 = [v * m for v in k['z']]; H = s.hroom(rid); up = z1 >= H - 1e-6; z1 = H + s.up if up else z1; ob = Obj(k['id'], rid, k['name'], 'wall'); mat = k.get('mat', r['wall']); e = .004
            for w, p, q, c in (('n', (x1, y1), (x0, y1), ((x0 + x1) / 2, y1 + e)), ('s', (x0, y0), (x1, y0), ((x0 + x1) / 2, y0 - e)), ('e', (x1, y0), (x1, y1), (x1 + e, (y0 + y1) / 2)), ('w', (x0, y1), (x0, y0), (x0 - e, (y0 + y1) / 2))):      # w — куда смотрит грань
                L = math.dist(p, q); d = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
                if not s.inside(rid, *c):                      # грань в стене: стена за ней не видна
                    s.behind(rid, w, *((x0, x1) if w in 'ns' else (y0, y1)), z0, z1); continue
                h = [v * m for v in k['hole']] if 'hole' in k and k['front'] == w else None; org = p[0] if w in 'ns' else p[1]; sg = d[0] if w in 'ns' else d[1]
                S = [0, L] + ([(h[0] - org) * sg, (h[1] - org) * sg] if h else []); Z = [z0, z1] + (h[2:4] if h else []); P = lambda t, z: (p[0] + d[0] * t, p[1] + d[1] * t, z)
                for a, b in zip(sorted(S), sorted(S)[1:]):
                    for u, v in zip(sorted(Z), sorted(Z)[1:]):
                        if h and min(S[2:]) < (a + b) / 2 < max(S[2:]) and h[2] < (u + v) / 2 < h[3]: continue
                        g = k.get('joint', {}).get(w, 0) * m; ob.quad([P(a, u), P(b, u), P(b, v), P(a, v)], mat, [(a - g, u), (b - g, u), (b - g, v), (a - g, v)])
                if z0 < .01 and (r.get('plinth') == 'hidden' or r.get('shadow')): ob.quad([(*(P(a, u)[i] + (d[1], -d[0])[i] * .0006 for i in (0, 1)), u) for a, u in ((0, 0), (L, 0), (L, .02), (0, .02))], 'dark')
            if not up: ob.quad([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], k.get('top', mat))
            if z0 > .01: ob.quad([(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)], mat)

    def ceiling(s, rid):
        """плоскость и ниши (шторы, лента): своя плита повыше и борта. У стен теневой зазор project.gap, ноль — потолок встык"""
        H = s.hroom(rid); r = s.rooms[rid]; g = [s.poly[rid]]
        for o in s.D['openings']:
            if o['kind'] != 'portal' or o['z'][1] * m < s.H - 1e-6 or not s.side(o, rid): continue
            x0, y0, x1, y1 = [v * m for v in o['rect']]; w, at = s.side(o, rid); e = s.gap; own = s.floor_owner(o) == rid      # щели нет поперёк проёма: своя плита заходит за край на ширину щели
            if not e and not own: continue
            if w in 'ew': g.append(sbox(x0 - e, y0, x1 + e, y1) if own else sbox(at - e, y0, at + e, y1))
            else: g.append(sbox(x0, y0 - e, x1, y1 + e) if own else sbox(x0, at - e, x1, at + e))
        P = unary_union(g).buffer(0); B = [sbox(*[v * m for v in k['rect']]) for k in s.D.get('boxes', []) if k['room'] == rid and k['z'][1] * m >= H - 1e-6]
        if B: P = P.difference(unary_union(B).buffer(1e-6)).buffer(0)
        U = {}
        for n in s.D.get('niches', []):
            if n['room'] == rid: U.setdefault(n['z'] * m, []).append(sbox(*[v * m for v in n['rect']]))
        U = {z: unary_union([b.buffer(1e-6, join_style=2) for b in v]).intersection(P) for z, v in U.items()}; N = unary_union(list(U.values())) if U else Polygon()
        In = P.buffer(-s.gap, join_style=2).difference(N.buffer(1e-6)) if U else P.buffer(-s.gap, join_style=2); mat = r['ceiling']
        ob = Obj(f'{rid}.ceiling', rid, 'Потолок', 'ceiling'); near = N.buffer(3e-5)
        from shapely.geometry import Point
        for p in polys(In):
            s.flat(ob, p, H, mat, down=True)
            for ring, cc in [(p.exterior, 1), *[(i, 0) for i in p.interiors]] if s.gap else []:
                c = list(ring.coords)[:-1]
                if ring.is_ccw != bool(cc): c = c[::-1]
                for i in range(len(c)):
                    a, b = c[i], c[(i + 1) % len(c)]
                    if math.dist(a, b) < 1e-4 or (U and near.contains(Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))): continue
                    ob.quad([(*a, H), (*b, H), (*b, H + .015), (*a, H + .015)], mat)
        for p in polys(P.difference(In).difference(N) if U or B else P) if s.gap else []: s.flat(ob, p, H + .015, 'dark', down=True)
        if not U: return
        nb = Obj(f'{rid}.niche', rid, 'Ниша в потолке', 'ceiling'); edge = P.exterior.buffer(3e-5)
        for z, u in U.items():
            for p in polys(u):
                if p.area < 1e-5: continue
                p = p.simplify(1e-5); s.flat(nb, p, z, mat, down=True); c = list(p.exterior.coords)[:-1]; c = c if p.exterior.is_ccw else c[::-1]
                for i in range(len(c)):
                    a, b = c[i], c[(i + 1) % len(c)]
                    if math.dist(a, b) < 1e-4: continue
                    ln = LineString([a, b]); on = ln.intersection(edge); L = ln.length; q = sorted({0, L, *[ln.project(Point(v)) for gg in (on.geoms if hasattr(on, 'geoms') else [on]) if not gg.is_empty and gg.length > 1e-3 for v in gg.coords]}); at = lambda t: (a[0] + (b[0] - a[0]) * t / L, a[1] + (b[1] - a[1]) * t / L)
                    for t0, t1 in zip(q, q[1:]):
                        if t1 - t0 < 1e-3: continue
                        wall = edge.contains(Point(at((t0 + t1) / 2))); zb = H + s.up if wall else H; A, B_ = at(t0), at(t1); nb.quad([(*B_, zb), (*A, zb), (*A, z), (*B_, z)], r['wall'] if wall else mat)

    # -------------------------------------------------------------- проёмы
    def reveal(s, ob, o, y0, y1, mat, sides='lrtb', M=None, bmat=None):
        """внутренние грани проёма между глубинами y0 и y1 в системе стены"""
        a, b, z0, z1 = o['a'], o['b'], o['z'][0] * m, o['z'][1] * m
        if z1 >= s.H - 1e-6: z1 = s.H + s.up
        c = Vector(((a + b) / 2, (y0 + y1) / 2, (z0 + z1) / 2))

        def face(p, mt):                           # лицом внутрь проёма; зеркальную систему стены Obj.absorb развернёт сам
            q = [Vector(v) for v in p]; n = (q[1] - q[0]).cross(q[2] - q[0]); ob.quad(p if n.dot(c - sum(q, Vector()) / 4) > 0 else p[::-1], mt, M=M)
        if 'l' in sides: face([(a, y0, z0), (a, y1, z0), (a, y1, z1), (a, y0, z1)], mat)
        if 'r' in sides: face([(b, y1, z0), (b, y0, z0), (b, y0, z1), (b, y1, z1)], mat)
        if 't' in sides: face([(a, y0, z1), (a, y1, z1), (b, y1, z1), (b, y0, z1)], mat)
        if 'b' in sides: face([(a, y1, z0), (a, y0, z0), (b, y0, z0), (b, y1, z0)], bmat or mat)

    def frame_of(s, o, rid):
        w, at = s.side(o, rid); M = wall_frame(w, at); r = [v * m for v in o['rect']]
        o['a'], o['b'] = (r[0], r[2]) if w in 'ns' else (r[1], r[3]); o['depth'] = (r[3] - r[1]) if w in 'ns' else (r[2] - r[0])
        return w, M

    def window(s, o):
        rid = o['room']; w, M = s.frame_of(o, rid); a, b, z0, z1, D = o['a'], o['b'], o['z'][0] * m, o['z'][1] * m, o['depth']
        fy, ft = -.17, .07                                     # рама утоплена на 170 мм
        rv = Obj(o['id'] + '.reveal', rid, 'Откос', 'wall', M=M)
        s.reveal(rv, o, 0, fy - .012, o.get('trim', 'paint.white'), 'lrt'); s.reveal(rv, o, fy - ft + .012, -D, 'concrete', 'lrtb')   # заходят за раму, иначе щель светит
        ob = Obj(o['id'], rid, o['name'], 'item', M=M); fr = 'metal.graphite'
        if 'casing' in o: s.casing(o, rid, M)
        else: ob.box((a, fy, z0 - .03), (b, .025, z0), 'quartz', bev=.003, skip='-y', grain='x')
        f = .055; ob.box((a, fy - ft, z0), (a + f, fy, z1), fr, .003); ob.box((b - f, fy - ft, z0), (b, fy, z1), fr, .003)
        ob.box((a + f, fy - ft, z0), (b - f, fy, z0 + f), fr, .003); ob.box((a + f, fy - ft, z1 - f), (b - f, fy, z1), fr, .003)
        tot = sum(o['sashes']); x = a + f; W = b - a - 2 * f; xs = [x]
        for q in o['sashes']: x += W * q / tot; xs.append(x)
        gl = Obj(o['id'] + '.glass', rid, o['name'], 'glass', M=M)
        for i, (p, q) in enumerate(zip(xs, xs[1:])):
            if i: ob.box((p - .025, fy - ft, z0 + f), (p + .025, fy, z1 - f), fr, .003)
            l, r_ = p + (.025 if i else 0), q - (.025 if i < len(xs) - 2 else 0); k = .05; y0, y1 = fy - ft + .008, fy + .012
            l += .003; r_ -= .003; b0, t0 = z0 + f + .003, z1 - f - .003
            ob.box((l, y0, b0), (l + k, y1, t0), fr, .004); ob.box((r_ - k, y0, b0), (r_, y1, t0), fr, .004)
            ob.box((l + k, y0, b0), (r_ - k, y1, b0 + k), fr, .004); ob.box((l + k, y0, t0 - k), (r_ - k, y1, t0), fr, .004)
            y = (y0 + y1) / 2; gl.quad([(l + k, y, b0 + k), (r_ - k, y, b0 + k), (r_ - k, y, t0 - k), (l + k, y, t0 - k)], 'glass')
            if (len(o['sashes']) == 2 or i != 1) if 'handles' not in o else i in o['handles']:
                hx = r_ - k / 2 if i == 0 else l + k / 2; hz = (z0 + z1) / 2 - .1
                ob.box((hx - .013, y1, hz - .03), (hx + .013, y1 + .01, hz + .03), 'metal.black', .003)
                ob.tube(fillet([(hx, y1 + .008, hz), (hx, y1 + .042, hz), (hx, y1 + .042, hz - .115)], .012), .0085, 'metal.black', 8)
        p = light('AREA', 'portal', M @ Vector(((a + b) / 2, -D + .02, (z0 + z1) / 2)), 1, target=M @ Vector(((a + b) / 2, 1, (z0 + z1) / 2)), size=b - a, size_y=z1 - z0, name='portal')
        p.data.cycles.is_portal = True
        o['M'] = M
        if not o.get('convector', True): return
        # внутрипольный конвектор
        g = Obj(o['id'] + '.convector', rid, 'Внутрипольный конвектор', 'item', M=M); x0, x1 = a + .25, b - .25; y0, y1 = .10, .32
        # поднят на 2 мм над полом, чтобы не резать пол
        g.box((x0 - .012, y0 - .012, 0), (x1 + .012, y0, .004), 'metal.graphite', .001, skip='-z'); g.box((x0 - .012, y1, 0), (x1 + .012, y1 + .012, .004), 'metal.graphite', .001, skip='-z')
        g.quad([(x0, y0, .0012), (x1, y0, .0012), (x1, y1, .0012), (x0, y1, .0012)], 'dark')
        n = int((x1 - x0) / .022)
        for i in range(n + 1): xx = x0 + (x1 - x0) * i / n; g.box((xx - .004, y0, .001), (xx + .004, y1, .0036), 'metal.graphite', 0, skip='-z-y+y')

    def casing(s, o, rid, M):
        """наличник и подоконник цветом стены: [ширина, выступ, выступ подоконника]"""
        a, b, z0, z1 = o['a'], o['b'], o['z'][0] * m, o['z'][1] * m; w, t, p = [v * m for v in o['casing']]; mt = o.get('trim', s.rooms[rid]['wall']); c = Obj(o['id'] + '.casing', rid, 'Наличник и подоконник' if z0 > .1 else 'Наличник', 'item', M=M)
        c.box((a - w, 0, z1), (b + w, t, z1 + w), mt, .002, skip='-y')
        for x0, x1 in ((a - w, a), (b, b + w)): c.box((x0, 0, z0 if z0 > .1 else 0), (x1, t, z1), mt, .002, skip='-y+z-z')
        if z0 > .1: c.box((a - w - .008, 0, z0 - .034), (b + w + .008, p, z0), mt, .003, skip='-y'); c.quad([(a, -.17, z0), (b, -.17, z0), (b, .001, z0), (a, .001, z0)], mt)

    def lever(s, ob, x, z, y, sgn, M=None, along=1):
        """нажимная ручка: розетка и рычаг; sgn — сторона полотна"""
        ob.lathe([(0, 0), (.025, 0), (.026, .001), (.026, .006), (.025, .007), (0, .007)], 'metal.black', seg=20, M=(M or Matrix.Identity(4)) @ Matrix.Translation((x, y, z)) @ Matrix.Rotation(-sgn * math.pi / 2, 4, 'X'))
        ob.tube(fillet([(x, y, z), (x, y + sgn * .05, z), (x + along * .125, y + sgn * .05, z)], .012), .0085, 'metal.black', 10, M=M)

    def lever2(s, ob, x, z, y, sg, along):
        """ручка на квадратной розетке, прямой плоский рычаг"""
        f = lambda d: y + sg * d; K = 'metal.black'; ob.box((x - .026, y, z - .026), (x + .026, f(.008), z + .026), K, .001); ob.cyl((0, 0), .0105, 0, .042, K, 14, .001, M=Matrix.Translation((x, y, z)) @ Matrix.Rotation(-sg * math.pi / 2, 4, 'X')); ob.box((x - along * .011, f(.040), z - .009), (x + along * .128, f(.049), z + .009), K, .0012)

    def hidden(s, o):
        """скрытая дверь: полотно вровень со стеной комнаты flush, вокруг чёрная щель, со второй стороны чёрная коробка. Полотно из двух половин (у каждой комнаты свой свет), страница поворачивает их вокруг pivot на угол swing"""
        fl = o['flush']; ot = [r for r in s.rooms if s.side(o, r) and r != fl][0]; w, M = s.frame_of(o, fl); a, b, z1, D = o['a'], o['b'], o['z'][1] * m, o['depth']; T, g = .044, .014; K = 'metal.black'
        rv = Obj(o['id'] + '.frame', ot, 'Дверная коробка', 'wall', M=M); jb = o.get('jamb', K); s.reveal(rv, o, 0, -D, jb, 'lrt')      # jamb — чем отделан откос со второй стороны
        for p, q in ((a, a + g - .002), (b - g + .002, b)): rv.box((p, -T - .012, 0), (q, -.0008, z1), K, 0, skip='-x' if p == a else '+x')
        rv.box((a, -T - .012, z1 - g + .002), (b, -.0008, z1), K, 0, skip='+z')
        opp = {'n': 's', 's': 'n', 'e': 'w', 'w': 'e'}; front = o['into'] == opp[w]; lo = o['hinge'] in 'ws'; hx = a + g if lo else b - g; py = 0. if front else -T; piv = M @ Vector((hx, py, 0)); u = M.to_3x3() @ Vector((1 if lo else -1, 0, 0)); n = Vector({'n': (0, 1, 0), 's': (0, -1, 0), 'e': (1, 0, 0), 'w': (-1, 0, 0)}[o['into']]); swing = math.copysign(math.pi / 2, u.cross(n).z)
        pr = dict(dynamic='door', pivot=[round(v, 4) for v in piv[:2]], swing=round(swing, 4), door=o['id']); z0 = .004; zt = z1 - g; x0, x1 = a + g, b - g; hz = o.get('handle', 1000) * m; side = 1 if lo else -1; kx = (x1 - .06) if lo else (x0 + .06); glass = o['leaf'].startswith('glass')
        for oid, rid, ya, yb, sg in ((o['id'], fl, -T / 2, -.0004, 1), (o['id'] + '.back', ot, -T, -T / 2, -1)):
            ob = Obj(oid, rid, o['name'], 'item', M=M, **pr); sk = '-y' if sg > 0 else '+y'
            if glass:
                f = .042
                for p, q in (((x0, z0), (x0 + f, zt)), ((x1 - f, z0), (x1, zt)), ((x0 + f, z0), (x1 - f, z0 + f)), ((x0 + f, zt - f), (x1 - f, zt))): ob.box((p[0], ya, p[1]), (q[0], yb, q[1]), K, .001, skip=sk)
            else: ob.box((x0, ya, z0), (x1, yb, zt), s.rooms[fl]['wall'] if o['leaf'] == 'wall' else o['leaf'], .001, skip=sk, uvo=(0, 0))
            s.lever2(ob, kx, hz, yb if sg > 0 else ya, sg, -side)
        if glass:
            y = -T / 2; gl = Obj(o['id'] + '.glass', fl, o['name'], 'glass', M=M, **pr); f = .040; gl.quad([(x1 - f, y, z0 + f), (x0 + f, y, z0 + f), (x0 + f, y, zt - f), (x1 - f, y, zt - f)], o['leaf'])

    def entry(s, o):
        """входная: графитовая рама, гладкая панель с вертикальным пазом, чёрный замок с кодом"""
        rid = o['room']; w, M = s.frame_of(o, rid); a, b, z1, D = o['a'], o['b'], o['z'][1] * m, o['depth']; F = 'metal.graphite'; f = .048; y = -.055; lo = o['hinge'] in 'ws'
        rv = Obj(o['id'] + '.reveal', rid, 'Дверная коробка', 'wall', M=M); s.reveal(rv, o, 0, -D, F, 'lrtb'); rv.quad([(b, -D, 0), (a, -D, 0), (a, -D, z1), (b, -D, z1)], 'dark')
        ob = Obj(o['id'], rid, o['name'], 'item', M=M)
        for p, q in (((a, 0), (a + f, z1)), ((b - f, 0), (b, z1)), ((a + f, z1 - f), (b - f, z1))):
            ob.box((p[0], -.075, p[1]), (q[0], .012, q[1]), F, .002, skip='-y')
        x0, x1 = a + f, b - f; gx = (x1 - .2 * (x1 - x0)) if lo else (x0 + .2 * (x1 - x0)); ob.box((x0, -.08, 0), (x1, y - .010, z1 - f), 'dark', 0, skip='-y')
        for p, q in ((x0 + .004, gx - .003), (gx + .003, x1 - .004)): ob.box((p, y - .02, .012), (q, y, z1 - f - .004), o['leaf'], .0015, skip='-y')
        ob.box((x0, y - .02, 0), (x1, y + .012, .012), F, .001, skip='-z'); k = x1 - .062 if lo else x0 + .062; K = 'metal.black'
        ob.box((k - .033, y, 1.245), (k + .033, y + .020, 1.425), K, .004, 2, skip='-y'); ob.box((k - .035, y, .955), (k + .035, y + .024, 1.215), K, .005, 2, skip='-y'); ob.box((k - .013, y + .024, .985), (k + .013, y + .052, 1.185), K, .004, 2)
        for r in range(4):
            for c in range(3): ob.box((k - .0195 + c * .0165, y + .0198, 1.27 + r * .030), (k - .0135 + c * .0165, y + .0206, 1.276 + r * .030), 'plastic.white', 0, skip='-y')

    def balcony(s, o):
        """балконный блок: порог, глухая часть с импостом, дверь с фрамугой. Створка закрыта, страница открывает её сама"""
        rid = o['room']; w, M = s.frame_of(o, rid); a, b, z1, D = o['a'], o['b'], o['z'][1] * m, o['depth']; ot = [r for r in s.rooms if s.side(o, r) and r != rid][0]; F = 'metal.graphite'; wl = s.rooms[rid]['wall']
        zs, bar, top, sp = o['sill'] * m, o['bar'] * m, o['transom'] * m, o['split'] * m; fy, ft = -.060, .070; f = .055
        rv = Obj(o['id'] + '.reveal', rid, 'Откос', 'wall', M=M); s.reveal(rv, o, 0, fy - .012, wl, 'lrt'); r2 = Obj(o['id'] + '.reveal2', ot, 'Откос', 'wall', M=M); s.reveal(r2, o, fy - ft + .012, -D, s.rooms[ot]['wall'], 'lrt'); s.casing(o, rid, M)
        st = Obj(o['id'] + '.sill', rid, 'Порог балконного блока', 'item', M=M); st.box((a - .03, -.09, 0), (b + .03, .045, zs), wl, .003, skip='-y-z'); s2 = Obj(o['id'] + '.sill2', ot, 'Порог балконного блока', 'item', M=M); s2.box((a - .03, -D - .02, 0), (b + .03, -.09, zs), wl, .003, skip='+y-z')
        dr = (sp, b) if o['door'] in 'ne' else (a, sp); fx = (a, sp) if o['door'] in 'ne' else (sp, b)
        ob = Obj(o['id'], rid, o['name'], 'item', M=M); gl = Obj(o['id'] + '.glass', rid, o['name'], 'glass', M=M); bx = lambda t, x0, x1, y0, y1, u0, u1: t.box((x0, y0, u0), (x1, y1, u1), F, .003); y0, y1 = fy - ft, fy; pane = lambda t, x0, x1, u0, u1, y: t.quad([(x1, y, u0), (x0, y, u0), (x0, y, u1), (x1, y, u1)], 'glass.in')
        bx(ob, a, a + f, y0, y1, zs, z1); bx(ob, b - f, b, y0, y1, zs, z1); bx(ob, a + f, b - f, y0, y1, zs, zs + f); bx(ob, a + f, b - f, y0, y1, z1 - f, z1); bx(ob, sp - .036, sp + .036, y0, y1, zs + f, z1 - f)
        x0, x1 = (fx[0] + f, fx[1] - .036) if fx[0] == a else (fx[0] + .036, fx[1] - f); bx(ob, x0, x1, y0, y1, bar - .036, bar + .036); ym = (y0 + y1) / 2; pane(gl, x0, x1, zs + f, bar - .036, ym); pane(gl, x0, x1, bar + .036, z1 - f, ym)
        x0, x1 = (dr[0] + .036, dr[1] - f) if dr[0] == sp else (dr[0] + f, dr[1] - .036); bx(ob, x0, x1, y0, y1, top - .036, top + .036); pane(gl, x0, x1, top + .036, z1 - f, ym)
        lo = o['hinge'] in 'ws'; g = .004; T = .068; ya, yb = y0 + .006, y0 + .006 + T; hx = x0 + g if lo else x1 - g; front = o['into'] != w; piv = M @ Vector((hx, yb if front else ya, 0)); u = M.to_3x3() @ Vector((1 if lo else -1, 0, 0)); n = Vector({'n': (0, 1, 0), 's': (0, -1, 0), 'e': (1, 0, 0), 'w': (-1, 0, 0)}[o['into']]); pr = dict(dynamic='door', pivot=[round(v, 4) for v in piv[:2]], swing=round(math.copysign(math.pi / 2, u.cross(n).z), 4), door=o['id'])
        lf = Obj(o['id'] + '.door', rid, 'Балконная дверь', 'item', M=M, **pr); lg = Obj(o['id'] + '.door.glass', rid, 'Балконная дверь', 'glass', M=M, **pr); k = .062; p, q, u0, u1 = x0 + g, x1 - g, zs + f + g, top - .036 - g
        bx(lf, p, p + k, ya, yb, u0, u1); bx(lf, q - k, q, ya, yb, u0, u1); bx(lf, p + k, q - k, ya, yb, u0, u0 + k); bx(lf, p + k, q - k, ya, yb, u1 - k, u1); bx(lf, p + k, q - k, ya, yb, bar - .036, bar + .036); yy = (ya + yb) / 2; pane(lg, p + k, q - k, u0 + k, bar - .036, yy); pane(lg, p + k, q - k, bar + .036, u1 - k, yy)
        h = q - k / 2 if lo else p + k / 2; K = 'metal.black'
        for yf, sg in ((yb, 1), (ya, -1)): lf.box((h - .014, yf, .98), (h + .014, yf + sg * .010, 1.12), K, .002); lf.box((h - .009, yf + sg * .010, 1.085), (h + .009, yf + sg * .045, 1.105), K, .001); lf.box((h - .009, yf + sg * .036, .93), (h + .009, yf + sg * .047, 1.105), K, .0015)

    def door(s, o):
        if 'size' in o: return s.hidden(o)
        if o['kind'] == 'entry' and s.D['project'].get('slab'): return s.entry(o)
        rs = [r for r in s.rooms if s.side(o, r)]; rid = o['room']
        other = [r for r in rs if r != rid]
        w, M = s.frame_of(o, rid); a, b, z1, D = o['a'], o['b'], o['z'][1] * m, o['depth']
        rv = Obj(o['id'] + '.reveal', rid, 'Дверная коробка', 'wall', M=M); s.reveal(rv, o, 0, -D, 'lacquer.graphite' if o['kind'] == 'entry' else 'lacquer.white', 'lrtb' if o['kind'] == 'entry' else 'lrt')
        ob = Obj(o['id'], rid, o['name'], 'item', dynamic='door'); T = .042
        if o['kind'] == 'entry':
            y = -.09; g = .004
            ob.M = M; ob.box((a + g, y - .07, .006), (b - g, y, z1 - g), o['leaf'], .003, skip='-y')
            for i in range(1, 9): zz = z1 * i / 9; ob.box((a + .03, y - .001, zz - .0015), (b - .03, y + .0004, zz + .0015), 'dark', 0, skip='-y')
            s.lever(ob, a + .075, 1.0, y, 1); ob.lathe([(0, 0), (.022, 0), (.022, .008), (0, .009)], 'metal.black', seg=20, M=Matrix.Translation((a + .075, y, 1.12)) @ Matrix.Rotation(-math.pi / 2, 4, 'X'))
            ob.lathe([(0, 0), (.011, 0), (.011, .004), (0, .005)], 'metal.steel', seg=16, M=Matrix.Translation(((a + b) / 2, y, 1.5)) @ Matrix.Rotation(-math.pi / 2, 4, 'X'))
            ob.quad([(a, -D, 0), (b, -D, 0), (b, -D, z1), (a, -D, z1)][::1], 'dark'); return
        if o['kind'] == 'pocket':                      # полотно спрятано в стене, видна только его кромка
            c = -D / 2; at = o.get('open', .04); ob.M = M; left = o['hinge'] in 'ws'
            lo, hi = (a, a + at) if left else (b - at, b); ob.box((lo, c - .019, .008), (hi, c + .019, z1 - .012), o['leaf'], .0015)
            ob.box((a, c - .012, z1 - .006), (b, c + .012, z1), 'metal.black', 0, skip='+z'); hx = lo + .02 if left else hi - .02
            for y0, y1 in ((c + .0188, c + .0196), (c - .0196, c - .0188)): ob.box((hx - .011, y0, .93), (hx + .011, y1, 1.09), 'metal.black', .0003)
            return
        # полотно в системе стены комнаты, куда открывается дверь
        into = o['into']; rin = [r for r in rs if s.side(o, r) and {'n': 's', 's': 'n', 'e': 'w', 'w': 'e'}[s.side(o, r)[0]] == into][0]
        wi, Mi = s.side(o, rin)[0], wall_frame(*s.side(o, rin)); hs = o['hinge']; atA = hs in 'ws'
        g = .003; W = b - a - 2 * g; px = a + g if atA else b - g; sg = 1 if atA else -1; ang = math.radians(o.get('angle', 90))
        R = Mi @ Matrix.Translation((px, 0, 0)) @ Matrix.Rotation(sg * ang, 4, 'Z')
        ob.M = R; ob.props['pivot'] = [*(Mi @ Vector((px, 0, 0)))]
        lo, hi = (0, W) if sg > 0 else (-W, 0)
        ob.box((lo, -T, .006), (hi, 0, z1 - g), o['leaf'], .0015, uvo=(0, 0))
        hx = sg * (W - .06); s.lever(ob, hx, 1.0, 0, 1, along=-sg); s.lever(ob, hx, 1.0, -T, -1, along=-sg)

    def portal(s, o):
        rid = s.floor_owner(o); w, M = s.frame_of(o, rid)
        rv = Obj(o['id'], rid, o['name'], 'wall', M=M); s.reveal(rv, o, 0, -o['depth'], s.rooms[rid]['wall'], 'lr' + ('' if o['z'][1] * m >= s.H - 1e-6 else 't'))
        if o['z'][0] < 1: a, b, d = o['a'], o['b'], -o['depth']; [rv.quad(q, 'dark') for q in ([(a + .0006, d, 0), (a + .0006, 0, 0), (a + .0006, 0, .02), (a + .0006, d, .02)], [(b - .0006, 0, 0), (b - .0006, d, 0), (b - .0006, d, .02), (b - .0006, 0, .02)])]      # теневой плинтус не прерывается на откосе

    def openings(s):
        for o in s.D['openings']: getattr(s, {'window': 'window', 'door': 'door', 'pocket': 'door', 'entry': 'door', 'portal': 'portal', 'balcony': 'balcony'}[o['kind']])(o)

    # -------------------------------------------------------------- сечения стен для макета и плана
    def cuts(s):
        out = Polygon([(x * m, y * m) for x, y in s.D['shell']]); rooms = unary_union([p for p in s.poly.values()]); B = s.D.get('boxes', [])
        Z = sorted({0, s.H, *[min(z * m, s.H) for o in s.D['openings'] + B for z in o['z']], *[z * m for k in B if 'hole' in k for z in k['hole'][2:]], *[z * m for k in s.D.get('recesses', []) for z in k['z']]}); res = []
        for z0, z1 in zip(Z, Z[1:]):
            c = (z0 + z1) / 2; g = out.difference(rooms)
            for k in B:
                if not k['z'][0] * m < c < k['z'][1] * m: continue
                h = k.get('hole'); q = rect(k)
                if h and h[2] * m < c < h[3] * m: q = q.difference(sbox(h[0] * m, -99, h[1] * m, 99) if k['front'] in 'ns' else sbox(-99, h[0] * m, 99, h[1] * m))
                g = g.union(q.buffer(1e-5, join_style=2))
                if h and 'deep' in k and h[2] * m < c < h[3] * m: a, b = sorted((k['deep'] * m, k['rect'][{'s': 1, 'n': 3, 'w': 0, 'e': 2}[k['front']]] * m)); g = g.difference(sbox(h[0] * m, a, h[1] * m, b) if k['front'] in 'ns' else sbox(a, h[0] * m, b, h[1] * m))
            for o in s.D['openings']:
                if o['z'][0] * m < c < o['z'][1] * m: g = g.difference(rect(o).buffer(1e-6))
            for k in s.D.get('recesses', []):
                if k['z'][0] * m < c < k['z'][1] * m: v = [k['x'][0] * m, k['x'][1] * m]; u = sorted((k['at'] * m, (k['at'] + (k['depth'] if k['wall'] in 'ne' else -k['depth'])) * m)); g = g.difference(sbox(v[0], u[0], v[1], u[1]) if k['wall'] in 'ns' else sbox(u[0], v[0], u[1], v[1]))
            res.append({'z': [round(z0, 3), round(z1, 3)], 'polys': [[[[round(x, 4), round(y, 4)] for x, y in r.coords[:-1]] for r in [p.exterior, *p.interiors]] for p in polys(g) if p.area > 1e-4]})
        return res
