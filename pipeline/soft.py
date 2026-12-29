"""Мягкая мебель, кровати, ковры, шторы и жалюзи. Размеры в данных в миллиметрах, место — "at": [x, y], поворот — "rot" (0: лицом к +y)."""
import math, random
import kit
from mathutils import Matrix, Vector, noise as mnoise
from kit import Obj, wall_frame, fillet, rrect
from parts import led, pillow_mesh, Rx, Ry, Rz, T

m = .001
pi = math.pi


def place(o): a = o['at']; return T((a[0] * m, a[1] * m, (a[2] if len(a) > 2 else 0) * m)) @ Rz(o.get('rot', 0))


def pebble(ob, x0, y0, x1, y1, z0, z1, mat, R=.10, rt=.06, rb=.05, M=None, tap=(0, 0, 0, 0), dome=.012, seam=None, n=6, k=4, bottom=True, prof=None):
    """мягкий блок: скруглён в плане (R) и по верхней и нижней кромке; tap — насколько каждая сторона (x0, y0, x1, y1) заваливается к верху; seam — высота шва; prof — готовый профиль [(отступ внутрь, высота), …] вместо скруглений rb и rt"""
    P = [(rb * (1 - math.sin(pi / 2 * i / k)), z0 + rb * (1 - math.cos(pi / 2 * i / k))) for i in range(k + 1)]
    P += [(rt * (1 - math.cos(pi / 2 * i / k)), z1 - rt + rt * math.sin(pi / 2 * i / k)) for i in range(k + 1)]
    if seam:                                                   # канавка врезается в готовый профиль, на какой бы высоте ни шла: иначе полоска между швом и скруглением выворачивается
        at = lambda z: next(d0 + (d1 - d0) * (z - q0) / (q1 - q0) for (d0, q0), (d1, q1) in zip(P, P[1:]) if q0 <= z <= q1 and q1 > q0); e = .0045
        P = [q for q in P if q[1] < seam - e - 1e-4] + [(at(seam - e), seam - e), (at(seam) + .0032, seam), (at(seam + e), seam + e)] + [q for q in P if q[1] > seam + e + 1e-4]
    if prof: P = list(prof); rt = P[-1][0]
    half = min(x1 - x0 - tap[0] - tap[2], y1 - y0 - tap[1] - tap[3]) / 2 - .012
    if rt > half - .004: q = (half - .004) / rt; P = [(d * q, z) for d, z in P]; rt *= q          # скругление шире самой подушки: верх завернулся бы внутрь, а развёртка рассыпалась на полоски
    top = len(P) - 1; P += [(rt + (half - rt) * q, z1 + dome * (1 - (1 - q) ** 2)) for q in (.3, .65, .97)]; V = []; c = 4 * (n + 1); B = []
    for d, z in P:
        f = min(1, max(0, (z - z0) / (z1 - z0))); a, b, e, g = x0 + d + tap[0] * f, y0 + d + tap[1] * f, x1 - d - tap[2] * f, y1 - d - tap[3] * f; r = max(min(R - d * .8, (e - a) / 2 - .001, (g - b) / 2 - .001), .004); V += [(x, y, z) for x, y in rrect(a, b, e, g, r, n)]; B.append((a, b, e, g, r))
    F = [[j * c + i, j * c + (i + 1) % c, (j + 1) * c + (i + 1) % c, (j + 1) * c + i] for j in range(len(P) - 1) for i in range(c)] + [[(len(P) - 1) * c + i for i in range(c)]]
    if bottom: F.append([c - 1 - i for i in range(c)])
    # развёртка как выкройка: бока одной лентой по периметру, верх вместе со скруглением — отдельно, шов по канту. Иначе углы рассыпаются на карте света на клочки, и по ним видны зубцы
    cut = next((j for j in range(1, top) if P[j][0] > P[j - 1][0] + 1e-6 and P[j][0] > P[j + 1][0] + 1e-6), next(j for j, q in enumerate(P) if q[1] >= z1 - rt - 1e-6)); rows = len(P); cut = min(max(cut, 1), top)
    s = [0.]; [s.append(s[-1] + sum(math.dist(V[j * c + i], V[j * c + c + i]) for i in range(0, c, n + 1)) / 4) for j in range(rows - 1)]; w = max(range(cut + 1), key=lambda j: -P[j][0]); u = [0.]; [u.append(u[-1] + math.dist(V[w * c + i], V[w * c + (i + 1) % c])) for i in range(c)]
    a, b, e, g, r = B[top]; cap = lambda j: rrect(a - (s[top] - s[j]), b - (s[top] - s[j]), e + s[top] - s[j], g + s[top] - s[j], r + s[top] - s[j], n) if j < top else [q[:2] for q in V[j * c:j * c + c]]; K = {j: cap(j) for j in range(cut, rows)}; UV = []
    for j in range(rows - 1):
        for i in range(c): k = (i + 1) % c; UV.append([(u[i], s[j]), (u[i + 1], s[j]), (u[i + 1], s[j + 1]), (u[i], s[j + 1])] if j < cut else [K[j][i], K[j][k], K[j + 1][k], K[j + 1][i]])
    UV.append(K[rows - 1]); UV += [[V[c - 1 - i][:2] for i in range(c)]] if bottom else []
    ob.mesh(V, F, mat, M, fuv=UV)


RINGS = [0, .20, .40, .58, .73, .84, .905, .925, .938, .951, .975, 1]                              # кольца таблетки со швом: у шва (.938) гуще


def pad(ob, w, h, t, mat, M, p=3, bend=0, nu=14, nv=10, edge=5, dome=0, pipe=0, seam=0):
    """подушка-таблетка в плоскости XZ: контур — суперэллипс степени p, bend — радиус изгиба вокруг вертикали (лицо к +y); seam — глубина шва вдоль края с обеих сторон"""
    if seam: nu = nv = 2 * (len(RINGS) - 1)

    def f(sg):
        def g(u, v):
            a, b = 2 * u - 1, 2 * v - 1; r = max(abs(a), abs(b))
            if r < 1e-6: x = z = 0
            else: th = math.atan2(b, a); ro = (abs(math.cos(th)) ** p / (w / 2) ** p + abs(math.sin(th)) ** p / (h / 2) ** p) ** (-1 / p); s = RINGS[round(r * (len(RINGS) - 1))] if seam else 1 - (1 - r) ** 1.25; x, z = ro * math.cos(th) * s, ro * math.sin(th) * s; r = s
            y = sg * (t / 2 * (max(0, 1 - r ** edge)) ** .5 + dome * (1 - r * r) * (sg > 0) - (seam if abs(r - .938) < 1e-6 else 0)); U, W_ = x, z
            if bend: an = x / bend; x, y = (bend - y) * math.sin(an), bend - (bend - y) * math.cos(an)
            return x, y, z, U + (0 if sg > 0 else w * 1.2), W_
        return g
    ob.grid(f(1), nu, nv, mat, M, flip=True); ob.grid(f(-1), nu, nv, mat, M)
    if pipe:                                                   # кант по обоим краям, pipe — радиус шнура
        for sg in (1, -1):
            C = []
            for k in range(41):
                th = 2 * pi * k / 40; ro = (abs(math.cos(th)) ** p / (w / 2) ** p + abs(math.sin(th)) ** p / (h / 2) ** p) ** (-1 / p); s = .965; x, z = ro * math.cos(th) * s, ro * math.sin(th) * s; y = sg * t / 2 * max(0, 1 - s ** edge) ** .5
                if bend: an = x / bend; x, y = (bend - y) * math.sin(an), bend - (bend - y) * math.cos(an)
                C.append(M @ Vector((x, y, z)))
            ob.tube(C, pipe, mat, 5, False)


def rod(ob, a, b, r0, r1, mat, seg=14, sx=1, sy=1, cap=.004):
    """конус-ножка от a (r0) к b (r1) со скруглёнными торцами"""
    A, B = Vector(a), Vector(b); L = (B - A).length; M = T(A) @ (B - A).to_track_quat('Z', 'Y').to_matrix().to_4x4()
    ob.lathe([(0, 0), (r0 - cap, 0), (r0, cap), (r1, L - cap), (r1 - cap, L), (0, L)], mat, seg=seg, sx=sx, sy=sy, M=M, turn=(A.x * 3.1 + A.y * 1.7) % 2)


def slabrot(ob, a, b, w, t, mat, r=.01, M=None, up=(0, 0, 1)):
    """брусок со скруглёнными рёбрами между точками a и b"""
    A, B = Vector(a), Vector(b); d = (B - A); L = d.length; X = d.normalized(); Z = Vector(up); Y = Z.cross(X).normalized(); Z = X.cross(Y); Q = Matrix(((X.x, Y.x, Z.x, A.x), (X.y, Y.y, Z.y, A.y), (X.z, Y.z, Z.z, A.z), (0, 0, 0, 1)))
    ob.box((0, -w / 2, -t / 2), (L, w / 2, t / 2), mat, r, 3, grain='x', M=(M or Matrix.Identity(4)) @ Q)


# ------------------------------------------------------------------ гостиная

def sofa(S, o):
    """модульный диван: сиденья seats [[x0, y0, x1, y1], …], спинки backs [[x0, y0, x1, y1, куда смотрит], …], z [низ, сиденье, верх спинки]"""
    ob = Obj(o['id'], o['room'], o['name']); mt = o.get('mat', 'fabric.melange'); z0, zs, zb = [v * m for v in o.get('z', [26, 418, 748])]; A = [pi / 2 * i / 6 for i in range(7)]

    def edge(zc, z1, rx): return [(.0015, zc - .005), (.0045, zc), (.0015, zc + .005)] + [(.0015 + rx * (1 - math.cos(a)), zc + .006 + (z1 - zc - .006) * math.sin(a)) for a in A[1:]]      # шов по кромке, над ним мягкое скругление
    B = [(.125, z0), (.098, z0 + .003), (.074, z0 + .014), (.057, z0 + .032), (.046, z0 + .058), (.036, z0 + .095)]                                                                       # бока сиденья сужаются книзу, и модуль будто парит
    for x0, y0, x1, y1 in o['seats']: pebble(ob, x0 * m + .002, y0 * m + .002, x1 * m - .002, y1 * m - .002, z0, zs, mt, R=.13, dome=.014, n=8, prof=B + edge(zs - .108, zs, .112))
    for x0, y0, x1, y1, d in o['backs']:                      # к верху спинка сужается с боков и с лица, тыл почти отвесный
        a, f, b = .066, .115, .02; tap = {'n': (a, b, a, f), 's': (a, f, a, b), 'e': (b, a, f, a), 'w': (f, a, b, a)}[d]; pebble(ob, x0 * m, y0 * m, x1 * m, y1 * m, zs - .05, zb, mt, R=.085, tap=tap, dome=.006, n=8, bottom=False, prof=[(0, zs - .05)] + edge(zb - .052, zb, .068))
    for x0, y0, x1, y1 in o['seats']: ob.box((x0 * m + .16, y0 * m + .16, 0), (x1 * m - .16, y1 * m - .16, z0 + .004), 'plastic.black', 0, skip='-z+z')                                       # цоколь в тени


def cushion(S, o):
    """декоративная подушка: size [ширина, высота, толщина], lean — наклон (90 — стоит отвесно)"""
    ob = Obj(o['id'], o['room'], o['name'], weld=True); w, h, t = [v * m for v in o['size']]; M = place(o) @ T((0, 0, h * .46 * math.sin(math.radians(o['lean'])))) @ Rx(o['lean']); pillow_mesh(ob, w, h, t, o['mat'], M, seed=kit.seed(o, 1000), puff=o.get('puff', .5))


def armchair(S, o):
    """низкое кресло с деревянным каркасом и широкими плоскими подлокотниками"""
    M = place(o); ob = Obj(o['id'], o['room'], o['name'], M=M); W = o.get('wood', 'wood'); F = o.get('mat', 'fabric.melange'); w, d = [v * m / 2 for v in o.get('size', [750, 710])]; ax = w - .043
    for s in (-1, 1):
        x = s * ax; rod(ob, (x, d - .075, 0), (x, d - .070, .578), .0185, .0235, W, 16, 1, 1.15); rod(ob, (x * .985, -d + .055, 0), (x, -d + .125, .562), .0185, .0225, W, 16)
        # подлокотник: лопатка, к заду сужается и опускается
        A = [(x - .043, d - .0), (x + .043, d - .0), (x + .040, -d + .10), (x - .034, -d + .10)] if s > 0 else [(x - .043, d - .0), (x + .043, d - .0), (x + .034, -d + .10), (x - .040, -d + .10)]
        pts = []
        for i in range(4):                                     # скруглённые в плане углы
            a, b, c = Vector((*A[i - 1], 0)), Vector((*A[i], 0)), Vector((*A[(i + 1) % 4], 0)); r = .022; u, v = (a - b).normalized(), (c - b).normalized()
            for k in range(5): t = k / 4; pts.append((b + u * r * (1 - t) ** 2 + v * r * t ** 2))
        pts = [(p.x, p.y) for p in pts][::-1]
        ob.prism(pts, -.0135, .0135, W, .0075, 3, grain='y', M=T((0, 0, .588)) @ T((0, d, 0)) @ Rx(1.6) @ T((0, -d, 0)), uvo=(s * .7, .2))
        slabrot(ob, (x * .97, d - .08, .262), (x * .97, -d + .075, .232), .026, .052, W, .009)
    slabrot(ob, (-ax, d - .078, .262), (ax, d - .078, .262), .026, .056, W, .010); slabrot(ob, (-ax, -d + .08, .235), (ax, -d + .08, .235), .026, .05, W, .009); slabrot(ob, (-ax, -d + .112, .50), (ax, -d + .112, .50), .024, .045, W, .009)
    sw = ax - .022                                             # гнутое основание сиденья и две подушки
    ob.box((-sw, -d + .13, .286), (sw, d - .055, .302), W, .006, 2, grain='x', M=T((0, 0, .29)) @ Rx(3) @ T((0, 0, -.29)))
    pebble(ob, -sw + .012, -d + .16, sw - .012, d - .018, .306, .432, F, R=.06, rt=.05, rb=.045, seam=.392, dome=.018, M=T((0, 0, .29)) @ Rx(3) @ T((0, 0, -.29)))
    B = T((0, -d + .235, .405)) @ Rx(104); pebble(ob, -sw + .02, 0, sw - .02, .43, -.055, .055, F, R=.05, rt=.045, rb=.045, dome=.014, seam=0, M=B @ Matrix.Scale(-1, 4, (0, 0, 1)) @ Matrix.Scale(-1, 4, (1, 0, 0)))
    ob.box((-sw + .04, .03, .056), (sw - .04, .40, .066), W, .004, 2, grain='x', M=B @ Matrix.Scale(-1, 4, (0, 0, 1)) @ Matrix.Scale(-1, 4, (1, 0, 0)) @ T((0, 0, -.122)))


def chair(S, o):
    """обеденный стул: мягкое сиденье со швом по кромке, гнутая спинка сидит на задних ножках"""
    M = place(o); ob = Obj(o['id'], o['room'], o['name'], M=M); W, F = 'wood', o.get('mat', 'fabric.melange')
    pebble(ob, -.245, -.215, .245, .252, .372, .462, F, R=.135, rt=.034, rb=.024, seam=.430, dome=.017, n=9)
    ob.prism(rrect(-.15, -.13, .15, .17, .04, 4), .350, .376, W, .003, grain='x')
    for s in (-1, 1):
        rod(ob, (s * .208, .210, 0), (s * .188, .182, .378), .0125, .0170, W); rod(ob, (s * .202, -.258, 0), (s * .189, -.166, .652), .0125, .0175, W)
        for y0, y1 in ((.182, .150), (-.205, -.118)): slabrot(ob, (s * .188, y0, .361), (s * .135, y1, .361), .022, .020, W, .005)
    pad(ob, .490, .286, .086, F, T((0, -.200, .702)) @ Rx(9), p=2.8, bend=.42, edge=8, dome=.010, seam=.0035)


# ------------------------------------------------------------------ ковры

def rug(S, o):
    """ковёр: rect [x0, y0, x1, y1] или at + size; grain — вдоль какой оси идут рубчики"""
    if 'rect' in o: x0, y0, x1, y1 = [v * m for v in o['rect']]; M = Matrix.Identity(4)
    else: w, d = [v * m / 2 for v in o['size']]; x0, y0, x1, y1 = -w, -d, w, d; M = place(o)
    ob = Obj(o['id'], o['room'], o['name'], M=M); t = o.get('t', 9) * m; g = None if o.get('grain', 'y') == 'y' else 'y'; b = o.get('band', 14) * m; ob.prism(rrect(x0, y0, x1, y1, o.get('r', 12) * m, 3), 0, t * .8, o.get('edge', o['mat']), .002, bottom=False); ob.box((x0 + b, y0 + b, t * .5), (x1 - b, y1 - b, t), o['mat'], .003, 2, grain=g, uvo=(0, 0), skip='-z')


# ------------------------------------------------------------------ шторы и жалюзи: y — отступ от плоскости at в комнату

def cloth(ob, x0, x1, y, z0, z1, amp, pitch, mat, seed, rows, full, per=12, near=.021):
    """полотно в складку от карниза z1 до низа z0; ближе near к стене ткань не подходит: там наличник окна"""
    R = random.Random(seed); L = x1 - x0; n = max(3, round(L / pitch)); per = round(per * max(1, pitch / .064) ** .8); ph = [R.uniform(-.26, .26) for _ in range(n + 2)]; am = [R.uniform(.72, 1.15) for _ in range(n + 2)]; off = Vector((R.random() * 90, R.random() * 90, 0)); nu = n * per; ln = [0.]

    def wave(u, v):
        s = u * n; k = int(min(s, n - 1e-6)); f = s - k; A = am[k] * (1 - f) + am[k + 1] * f; P = ph[k] * (1 - f) + ph[k + 1] * f; g = .85 + .30 * v; w = math.sin(2 * pi * (s + P)); w2 = math.sin(4 * pi * (s + P) + 1.1) * .16
        d = y + (w + w2) * amp * A * g + mnoise.noise(Vector((u * 7 * L, v * 2.1, 5)) + off) * .010 * v - near
        return x0 + u * L - math.cos(2 * pi * (s + P)) * pitch * .145 * g + mnoise.noise(Vector((u * 5 * L, v * 1.7, 0)) + off) * .010 * v, near + (d + math.sqrt(d * d + 6e-5)) / 2
    line = {}

    def raw(u, v):
        if v not in line:
            P = [wave(i / nu, v) for i in range(nu + 1)]; X = [P[0][0]]
            for a, b in zip(P, P[1:]): X.append(X[-1] + (max(b[0] - a[0], .0006) if full else b[0] - a[0]))      # складка не заходит за соседнюю: иначе лицо ткани оказывается сзади и ловит свет из окна
            k = (P[-1][0] - X[0]) / (X[-1] - X[0]); line[v] = [(X[0] + (x - X[0]) * k, p[1]) for x, p in zip(X, P)]
        return line[v][round(u * nu)]
    for i in range(1, nu + 1): p, q = raw((i - 1) / nu, .5), raw(i / nu, .5); ln.append(ln[-1] + math.dist(p, q))

    def f(u, v): x, yy = raw(u, v); z = z1 - v * (z1 - z0); return x, yy, z, ln[round(u * nu)], z
    hv = 1 - .092 / (z1 - z0); VS = [j / (rows - 1) * hv for j in range(rows)] + [hv + .001, 1.] if full else [j / rows for j in range(rows + 1)]; rows = len(VS) - 1      # у портьеры подшитый низ 90 мм: ступенька на толщину ткани

    def face(u, v):
        v = VS[round(v * rows)]; x, yy, z, l, w = f(u, v)
        if not full or v <= hv: return x, yy, z, l, w
        i = round(u * nu); p, q = raw(max(i - 1, 0) / nu, v), raw(min(i + 1, nu) / nu, v); tx, ty = q[0] - p[0], q[1] - p[1]; d = .0026 / max(math.hypot(tx, ty), 1e-9); return x - ty * d, yy + tx * d, z, l, w
    ob.grid(face, nu, rows, mat); e = per + 3
    for i0, i1, end in ((0, e, 0), (nu - e, nu, nu)) if full else ():      # у крайних складок видна изнанка: подгиб со своим местом на карте света
        def hem(u, v): v = VS[round(v * rows)]; i = i0 + round(u * (i1 - i0)); x, yy, z, l, w = f(i / nu, v); p, q = raw(max(i - 1, 0) / nu, v), raw(min(i + 1, nu) / nu, v); tx, ty = q[0] - p[0], q[1] - p[1]; d = .002 * min(1, abs(i - end) / 2) / max(math.hypot(tx, ty), 1e-9); return x + ty * d, yy - tx * d, z, l, w
        ob.grid(hem, i1 - i0, rows, mat, flip=True)


def curtain(S, o):
    """портьеры drapes и тюль sheers на одной стене: wall, at, y, z [низ, верх]"""
    M = wall_frame(o['wall'], o['at'] * m); z0, z1 = [v * m for v in o['z']]; y = o.get('y', 55) * m; k = 0; s = kit.seed(o, 100)
    for a, b in o.get('drapes', []): ob = Obj(f"{o['id']}.{k}", o['room'], 'Портьера', M=M, dynamic='curtain', aniso=2.4); cloth(ob, a * m, b * m, y, z0, z1, o.get('amp', 30) * m, o.get('pitch', 64) * m, o.get('mat', 'fabric.drape'), s + k, o.get('rows', 7), True); k += 1
    for a, b in o.get('sheers', []): ob = Obj(f"{o['id']}.{k}", o['room'], 'Тюль', 'sheer', M=M, dynamic='curtain', aniso=2.4); cloth(ob, a * m, b * m, o.get('ys', 46) * m, z0, z1, .024, .080, 'fabric.sheer', s + k, 5, False); k += 1


def blinds(S, o):
    """горизонтальные жалюзи: wall, at, x, z [низ, верх], stack — сколько ламелей собрано внизу"""
    M = wall_frame(o['wall'], o['at'] * m); a, b = [v * m for v in o['x']]; z0, z1 = [v * m for v in o['z']]; y = o['y'] * m; K = o.get('mat', 'blind'); w = o.get('w', 32) * m / 2; p = o.get('pitch', 28.5) * m; tl = math.radians(o.get('tilt', 8)); st = o.get('stack', 5)
    ob = Obj(o['id'], o['room'], o.get('name', 'Жалюзи'), M=M, lmw=.75, twins=5); ob.box((a, y - .024, z1 - .040), (b, y + .024, z1), K, .0015); ob.box((a + .002, y - w, z0), (b - .002, y + w, z0 + .012), K, .003); n = int((z1 - .055 - z0 - .012 - st * .0032) / p)

    def slat(z, t, c):                                         # выгнутая ламель: верх и низ отдельными гранями, по кромке сходятся
        for sg in (1, -1):
            def f(u, v): q = 2 * v - 1; yy, zz = q * w, .0028 * (1 - q * q) + sg * .0004 * (1 - q * q if c else 1); return a + .003 + u * (b - a - .006), y + yy * math.cos(t) - zz * math.sin(t), z + yy * math.sin(t) + zz, u * (b - a), yy
            ob.grid(f, 1, 3 if c else 1, K, flip=sg < 0)
    for i in range(st): slat(z0 + .0145 + i * .0032, 0, False)
    top = z1 - .052
    for i in range(n): slat(top - i * p, tl, True)
    C = [a + .12, b - .12] + ([(a + b) / 2] if b - a > 1.5 else [])
    for x in C:
        for yy in (y - w * .93, y + w * .93): ob.box((x - .0008, yy - .0006, z0 + .01), (x + .0008, yy + .0006, z1 - .04), K, 0, skip='-z+z')
    ob.box((a + .055, y + w + .004, z0 - .14), (a + .057, y + w + .006, z1 - .03), K, 0)
