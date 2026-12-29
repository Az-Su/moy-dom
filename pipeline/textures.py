"""Процедурные материалы: дуб, орех, травертин, микроцемент, камень, плитка, ткань, краска.

Каждая функция возвращает (albedo sRGB 0..1, height м, roughness 0..1) и физический размер тайла.
Доски пола не тайлятся: атлас хранит 12 (24) длинных досок, а геометрия пола режет из них планки
со случайным сдвигом, поэтому повторов на полу нет.

    python -I pipeline/textures.py OUT_DIR [имя ...]
"""
import sys, os
import numpy as np
from scipy import ndimage as ndi
from PIL import Image
from concurrent.futures import ProcessPoolExecutor

N = 2048


def srgb(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], dtype=np.float32)


def lin(c):
    c = np.asarray(c, dtype=np.float32)
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def unlin(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)


def noise(rng, shape, sig, wrap=True):
    """гауссов шум с заданными sigma по осям, нормированный в std=1"""
    n = rng.standard_normal(shape).astype(np.float32)
    n = ndi.gaussian_filter(n, sig, mode='wrap' if wrap else 'reflect')
    return (n - n.mean()) / (n.std() + 1e-9)


def fbm(rng, shape, sig0, octaves=5, gain=.55, wrap=True):
    out = np.zeros(shape, np.float32)
    a = 1.
    s = np.array(sig0, dtype=float) if np.ndim(sig0) else np.array([sig0, sig0], float)
    for _ in range(octaves):
        big = max(s) > 24
        if big:  # считаем крупные октавы на уменьшенной сетке
            k = 8
            sh = (shape[0] // k, shape[1] // k)
            n = ndi.zoom(noise(rng, sh, s / k, wrap), k, order=1, mode='grid-wrap' if wrap else 'nearest', grid_mode=True)
        else:
            n = noise(rng, shape, s, wrap)
        out += a * n
        a *= gain
        s = np.maximum(s / 2, .35)
    return out / out.std()


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(t, stops):
    """линейная (в linear RGB) интерполяция по списку (позиция, '#hex')"""
    xs = np.array([s[0] for s in stops], np.float32)
    cs = np.stack([lin(srgb(s[1])) for s in stops])
    t = np.clip(t, xs[0], xs[-1])
    return np.stack([np.interp(t, xs, cs[:, i]) for i in range(3)], -1).astype(np.float32)


# ------------------------------------------------------------------ дерево

def board(rng, h, w, mpp, kind, knots=0.25, ring=0.0045, bold=1., wavy=0., cl=.10):
    """одна доска h×w пикселей (w вдоль волокон): распил процедурного бревна; bold — насколько резко прорисованы границы колец, wavy — насколько они гуляют (короткие «соборы» и острова), cl — облачность тона"""
    v = (np.arange(h, dtype=np.float32) - h / 2)[:, None] * mpp
    u = np.arange(w, dtype=np.float32)[None, :] * mpp
    L = w * mpp
    # ось бревна гуляет вдоль доски: отсюда «соборы» и плавная волна
    def wob(sig_m, amp):
        n = rng.standard_normal(w + 2048).astype(np.float32)
        n = ndi.gaussian_filter1d(n, sig_m / mpp)[1024:1024 + w]
        return (n / (n.std() + 1e-9) * amp)[None, :]
    cut = rng.random()
    if cut < .62:                      # тангенциальный распил: арки
        z0 = rng.uniform(.012, .055); y0 = rng.uniform(-.03, .03)
        slope = rng.choice([-1, 1]) * rng.uniform(.008, .022)
    else:                              # радиальный: прямые волокна
        z0 = rng.uniform(.01, .05); y0 = rng.choice([-1, 1]) * rng.uniform(.14, .3)
        slope = rng.uniform(-.004, .004)
    y = v + y0 + wob(.35, .006)
    z = z0 + slope * (u - L * rng.random()) + wob(.25, .004)
    r = np.sqrt(y * y + z * z)
    if wavy: r = np.abs(r + wavy * noise(rng, (h, w), (.030 / mpp, .10 / mpp), False) + .3 * wavy * noise(rng, (h, w), (.012 / mpp, .035 / mpp), False))
    r = r + .0011 * noise(rng, (h, w), (.004 / mpp, .09 / mpp), False) + .0004 * noise(rng, (h, w), (.0015 / mpp, .03 / mpp), False)
    # сучок: локальное «обтекание»
    kn = np.zeros((h, w), np.float32)
    if rng.random() < knots:
        cu, cv = rng.uniform(.1, .9) * L, rng.uniform(-.35, .35) * h * mpp
        s = rng.uniform(.004, .010)
        d = np.sqrt(((u - cu) / 1.8) ** 2 + (v - cv) ** 2)
        r = r + .9 * s * np.exp(-(d / (s * 3.2)) ** 2)
        kn = np.exp(-(d / s) ** 4)
    # ширина колец меняется от года к году
    nr = 400
    widths = ring * np.clip(1 + .38 * rng.standard_normal(nr), .4, 2)
    edges = np.concatenate([[0], np.cumsum(widths)]).astype(np.float32)
    tone = rng.standard_normal(nr + 1).astype(np.float32)
    rr = np.clip(r, 0, edges[-2])
    idx = np.searchsorted(edges, rr.ravel(), side='right').reshape(rr.shape) - 1
    ph = (rr - edges[idx]) / (edges[idx + 1] - edges[idx])
    early = np.exp(-(ph / .20) ** 2) + .55 * np.exp(-((1 - ph) / .10) ** 2)   # граница кольца
    ringt = tone[idx]
    # поры: штрихи вдоль волокна, сидят в ранней древесине
    p = noise(rng, (h, w), (.42, .0065 / mpp), False)
    pores = smooth(1.0, 2.6, p + 1.15 * early)
    fib = noise(rng, (h, w), (.55, .035 / mpp), False)
    fib2 = noise(rng, (h, w), (1.6, .14 / mpp), False)
    cloud = noise(rng, (max(h // 8, 2), max(w // 8, 2)), (2.5, .12 / mpp / 8), False)
    cloud = ndi.zoom(cloud, (h / cloud.shape[0], w / cloud.shape[1]), order=1)[:h, :w]
    k = 1 / bold ** .5; t = .30 * bold * early ** (1 if bold <= 1 else 1.35) + .10 * ringt * (1 - early) + (.085 * fib + .075 * fib2) * k + cl * cloud
    # сердцевинные лучи на радиальном распиле
    if cut >= .62 and kind == 'oak':
        fl = noise(rng, (h, w), (.006 / mpp, .0035 / mpp), False)
        t = t - .22 * smooth(1.35, 2.3, fl)
    t = t + .9 * kn
    return t.astype(np.float32), pores.astype(np.float32), kn


def figured(rng, h, w, mpp):
    """доска с короткими «соборами», как на полу у дизайнера: тёмные годовые линии собраны в стопки уголков, между ними спокойный тон. Линии — уровни поля: скат от оси доски плюс волна вдоль неё"""
    n = lambda sv, su: noise(rng, (h, w), (sv / mpp, su / mpp), False)
    wob = lambda su, amp: (lambda q: q / (q.std() + 1e-9) * amp)(ndi.gaussian_filter1d(rng.standard_normal(w + 2048).astype(np.float32), su / mpp)[1024:1024 + w])[None, :]
    v = ((np.arange(h, dtype=np.float32) - h / 2) * mpp)[:, None]; d = v - rng.uniform(-.06, .06) - wob(.30, .010)
    F = np.hypot(d, .007) / .0092 * rng.uniform(.8, 1.2) + wob(.11, 4.2) + 1.5 * n(.026, .10) + .17 * n(.0045, .017) + .09 * n(.0020, .008)
    k = np.floor(F).astype(np.int64); ph = F - k; tone = rng.uniform(.4, 1.1, 4096).astype(np.float32)[k % 4096]; early = np.exp(-(ph / .26) ** 2) + .30 * np.exp(-((1 - ph) / .12) ** 2)
    M = np.clip(.62 + .34 * n(.024, .075), .10, 1.15) * np.clip(.86 + .26 * n(.0010, .012), .3, 1.4)          # стопками: местами линии почти пропадают, вблизи распадаются на штрихи
    kn = np.zeros((h, w), np.float32); u = (np.arange(w, dtype=np.float32) * mpp)[None, :]
    for _ in range(rng.poisson(w * mpp * 1.6)): cu, cv, q = rng.uniform(0, w * mpp), rng.uniform(-.4, .4) * h * mpp, rng.uniform(.0012, .0026); kn = np.maximum(kn, np.exp(-(((u - cu) / 1.9) ** 2 + (v - cv) ** 2) / q ** 2))
    t = 1.02 * early * tone * M + .046 * n(.0010, .0016) + .085 * n(.0009, .018) + .040 * n(.005, .09) + .03 * n(.03, .16) + .5 * kn
    return t.astype(np.float32), np.clip(.5 * early * tone * M, 0, 1).astype(np.float32), kn


def boards_atlas(seed, rows, tile_m, kind, stops, vary, knots, ring=.0045, bevel=True, tint=(.012, .02), bold=1., gap=(.0016, .62, .0016, .62), pore=1., wavy=0., cl=.10, cut=None):
    rng = np.random.default_rng(seed)
    mpp = tile_m / N
    edge = [round(i * N / rows) for i in range(rows + 1)]
    col = np.zeros((N, N, 3), np.float32); hei = np.zeros((N, N), np.float32); rou = np.zeros((N, N), np.float32)
    for i in range(rows):
        hh = edge[i + 1] - edge[i]
        K = 0 if bevel else 260
        t, pores, kn = cut(rng, hh, N + K, mpp) if cut else board(rng, hh, N + K, mpp, kind, knots, ring, bold, wavy, cl); pores = pores * pore
        if K:                          # шпон периодичен вдоль волокон: хвост плавно переходит в начало
            q = smooth(0, 1, np.arange(K, dtype=np.float32) / K)[None, :]
            t, pores = [np.concatenate([a[:, N:] * (1 - q) + a[:, :K] * q, a[:, K:N]], 1) for a in (t, pores)]
        t = t + rng.normal(0, vary)
        c = ramp(t, stops)
        c *= 1 - pores[..., None] * np.array([.30, .37, .45], np.float32)
        c *= 1 + np.array([rng.normal(0, tint[0]), 0, -rng.normal(0, tint[1])], np.float32)
        e = np.minimum(np.arange(hh), np.arange(hh)[::-1]).astype(np.float32) * mpp
        if bevel:
            b = np.minimum(np.arange(N), np.arange(N)[::-1])[None, :] * mpp                                         # gap: полуширина и темнота шва вдоль доски, затем у торца
            g = np.maximum(gap[1] * np.clip(1.25 - e[:, None] / gap[0], 0, 1), gap[3] * np.clip(1.4 - b / gap[2], 0, 1))
            c = c * (1 - g[..., None])
            hh_ = -.0009 * g
        else:
            hh_ = 0
        y = edge[i]
        col[y:y + hh] = c
        hei[y:y + hh] = hh_ - .00006 * pores - .00003 * t
        rou[y:y + hh] = .40 + .16 * pores + .05 * t
    return unlin(col), hei, np.clip(rou, .05, 1)


OAK = [(-.35, '#d9c7aa'), (0, '#cbb492'), (.3, '#b59b76'), (.75, '#91754f'), (1.2, '#5c4229')]
OAK_SMOKE = [(-.35, '#8a6a4c'), (0, '#755639'), (.3, '#5e432c'), (.75, '#432d1d'), (1.2, '#281a11')]
WALNUT = [(-.4, '#9a7350'), (0, '#7d5a3d'), (.3, '#65452d'), (.7, '#452d1d'), (1.2, '#2a1a11')]


def oak_plank():
    return boards_atlas(11, 12, 2.4, 'oak', OAK, .075, .30), 2.4


def oak_herring():
    return boards_atlas(23, 24, 2.4, 'oak', OAK, .095, .10), 2.4


def oak_smoked():
    return boards_atlas(31, 12, 2.4, 'oak', OAK_SMOKE, .08, .25), 2.4


def walnut():
    """шпон: 4 листа по 0.6 м, без фасок (стыки лежат на краях фасадов)"""
    (a, h, r), t = boards_atlas(47, 4, 2.4, 'walnut', WALNUT, .02, 0, ring=.0085, bevel=False, tint=(.006, .01)), 2.4
    return (a, h * .4, np.clip(r + .06, 0, 1)), t


FLOOR_OAK = [(-.35, '#b99a7e'), (0, '#a5866a'), (.3, '#8c6e54'), (.75, '#64503f'), (1.2, '#42342a')]
ASH = [(-.4, '#c6a88c'), (0, '#b09077'), (.3, '#95775f'), (.7, '#6a5243'), (1.2, '#46362b')]


def laminate():
    """длинные доски 210 мм, тёплый коричневый дуб: спокойный тон, стопки коротких тёмных линий, тёмный шов вдоль доски, у торцов слабее. Рисунок и ширина сняты с выпрямленного пола на рендере коридора"""
    a, h, r = boards_atlas(83, 10, 2.1, 'ash', FLOOR_OAK, .03, 0, tint=(.008, .012), gap=(.0019, .86, .0017, .55), pore=.4, cut=figured)
    L = a @ np.array([.2126, .7152, .0722], np.float32); m = np.log(np.maximum(L, 1e-4)); g = lambda q: ndi.gaussian_filter(m, q, mode='wrap'); k = np.exp(np.clip(.55 * (g((1.2, 3)) - g((16, 60))), -.5, .4))      # стопки линий читаются и с трёх метров, где отдельная линия уже тоньше пикселя
    a = a * k[..., None] * (L.mean() / (L * k).mean()); return (a, h, np.clip(r - .05, .05, 1)), 2.1


def wood():
    """тонированный ясень мебели: столики, подлокотники, тумба. Тонкие тёмные линии, волны и острова"""
    (a, h, r), t = boards_atlas(91, 4, 2.4, 'ash', ASH, .02, 0, ring=.0085, bevel=False, tint=(.006, .01), bold=1.7, pore=.6, wavy=.0085, cl=.05), 2.4
    return (a, h * .4, np.clip(r + .05, 0, 1)), t


def bamboo():
    """стеновые панели: тонкие прямые волокна в 1–4 мм, ровный тёмный тон с лёгкими широкими переходами"""
    rng = np.random.default_rng(97); T = 2.4; S = (N, N); t = np.zeros(S, np.float32)
    for a, b, k in ((.5, 120, .34), (.9, 240, .40), (1.9, 420, .30), (5, 600, .12), (34, 700, .30)): t += k * noise(rng, S, (a, b))
    t /= t.std(); fleck = noise(rng, S, (.45, 5)); pores = smooth(1.7, 3.0, noise(rng, S, (.45, 26))); hue = noise(rng, S, (46, 900))
    c = ramp(.46 + .115 * t + .035 * fleck, [(-.1, '#8a7362'), (.25, '#75604f'), (.5, '#665243'), (.8, '#564336'), (1.15, '#433329')]) * (1 - .22 * pores[..., None]) * np.stack([1 + .035 * hue, 1 - .012 * hue, 1 - .010 * hue], -1)
    return (unlin(c), (-.00004 * pores - .000015 * t).astype(np.float32), np.clip(.50 + .03 * t + .12 * pores, 0, 1).astype(np.float32)), T


def oak_veneer():
    (a, h, r), t = boards_atlas(53, 4, 2.4, 'oak', OAK, .02, 0, ring=.007, bevel=False, tint=(.006, .01)), 2.4
    return (a, h * .4, np.clip(r + .06, 0, 1)), t


# ------------------------------------------------------------------ камень и минеральные

def travertine():
    rng = np.random.default_rng(5); T = 2.4; mpp = T / N; S = (N, N)
    warp = ndi.zoom(noise(rng, (N // 8, N // 8), (10, 40)), 8, order=1, mode='grid-wrap', grid_mode=True)
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    layers = fbm(rng, S, (34, 420), 5, .62)
    fine = fbm(rng, S, (3.2, 60), 3, .6)
    cy = yy + 26 * warp
    layers = ndi.map_coordinates(layers, [cy, xx], order=1, mode='grid-wrap')
    fine = ndi.map_coordinates(fine, [cy, xx], order=1, mode='grid-wrap')
    cloud = fbm(rng, S, 90, 4, .55)
    t = .5 + .17 * layers + .075 * fine + .08 * cloud
    c = ramp(t, [(0, '#b9a183'), (.3, '#cdb99b'), (.55, '#dccdb3'), (.8, '#e6dbc6'), (1.1, '#eee6d6')])
    pit = noise(rng, S, (1.5, 5.0)); pit = ndi.map_coordinates(pit, [cy, xx], order=1, mode='grid-wrap')
    zone = smooth(-.1, 1.0, ndi.map_coordinates(fbm(rng, S, (18, 260), 3, .5), [cy, xx], order=1, mode='grid-wrap'))
    pits = smooth(1.55, 2.25, pit + .75 * zone - .25)
    c = c * (1 - .42 * pits)[..., None]
    h = -.0011 * pits + .00005 * fine
    r = np.clip(.50 + .05 * fine + .25 * pits, 0, 1)
    return (unlin(c), h, r), T


def microcement(seed=7, base='#b9afa1', amp=1.):
    rng = np.random.default_rng(seed); T = 2.4; S = (N, N)
    a = fbm(rng, S, 150, 6, .58)
    # следы шпателя: пятна, сжатые в случайных направлениях
    tr = np.zeros(S, np.float32)
    for k in range(5):
        n = noise(rng, S, (3 + 2 * k, 34 + 10 * k)); n = ndi.rotate(n, rng.uniform(0, 180), reshape=False, order=1, mode='grid-wrap')
        tr += n * smooth(-.2, 1.4, fbm(rng, S, 70, 2))
    tr /= tr.std()
    fine = noise(rng, S, 1.0)
    t = 1 + amp * (.055 * a + .022 * tr + .010 * fine)
    c = lin(srgb(base))[None, None] * t[..., None]
    c *= 1 + np.stack([.004 * a, 0 * a, -.006 * a], -1) * amp
    return (unlin(c), .00010 * tr + .00002 * fine, np.clip(.56 - .05 * tr + .03 * a, .2, 1)), T


def paint():
    rng = np.random.default_rng(9); T = .8; S = (1024, 1024)
    h = .6 * noise(rng, S, 2.2) + .4 * noise(rng, S, 5.0)
    c = np.ones(S + (3,), np.float32) * (1 + .006 * h[..., None])
    return (np.clip(c * .97, 0, 1), .000045 * h, np.clip(.82 + .03 * h, 0, 1)), T


def quartz():
    """светлый камень столешницы: тёплый белый, редкие размытые прожилки"""
    rng = np.random.default_rng(15); T = 2.4; S = (N, N)
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    w1, w2 = fbm(rng, S, 170, 5, .55), fbm(rng, S, 170, 5, .55)
    n = fbm(rng, S, (150, 330), 4, .48)
    n = ndi.map_coordinates(n, [yy + 55 * w1, xx + 55 * w2], order=1, mode='grid-wrap')
    m = smooth(-.2, 1.5, fbm(rng, S, 170, 2))
    v = (.55 * np.exp(-(np.abs(n) / .16) ** 1.1) + .35 * np.exp(-(np.abs(n - .15) / .035) ** 1.2)) * m
    cloud = fbm(rng, S, 130, 5, .5)
    base = ramp(.5 + .16 * cloud, [(0, '#ddd6ca'), (.5, '#e9e4da'), (1, '#f2efe8')])
    vc = lin(srgb('#a08a6c'))[None, None]
    k = np.clip(v, 0, 1)[..., None] * .42
    c = base * (1 - k) + vc * k
    return (unlin(c), np.zeros(S, np.float32), np.clip(.26 + .03 * cloud, .1, 1)), T


def limestone(seed, base_stops, contrast=1.):
    rng = np.random.default_rng(seed); S = (N, N)
    a = fbm(rng, S, (60, 130), 6, .6); b = fbm(rng, S, 22, 4, .6)
    sp = noise(rng, S, 1.4); shells = smooth(1.9, 2.8, noise(rng, S, (2.2, 5)))
    t = .5 + contrast * (.13 * a + .06 * b + .022 * sp) - .16 * contrast * shells
    return ramp(t, base_stops), a, b


def tiles(seed, stops, nx, ny, T, grout, rough, contrast=1., joint=.002):
    """крупноформатный керамогранит: nx×ny плиток на тайл, у каждой свой кусок камня"""
    rng = np.random.default_rng(seed)
    c, a, b = limestone(seed, stops, contrast)
    out = np.zeros_like(c); hw, hh = N // nx, N // ny
    for j in range(ny):
        for i in range(nx):
            src = np.roll(c, (int(rng.integers(N)), int(rng.integers(N))), (0, 1))[:hh, :hw]
            if rng.random() < .5: src = src[::-1, ::-1]
            out[j * hh:(j + 1) * hh, i * hw:(i + 1) * hw] = src * (1 + rng.normal(0, .018))
    mpp = T / N
    ex = np.minimum(np.arange(N) % hw, hw - 1 - np.arange(N) % hw) * mpp
    ey = np.minimum(np.arange(N) % hh, hh - 1 - np.arange(N) % hh) * mpp
    e = np.minimum(ex[None, :], ey[:, None])
    g = 1 - smooth(joint * .5, joint * .5 + mpp, e + mpp * .5)
    out = out * (1 - g[..., None]) + lin(srgb(grout))[None, None] * g[..., None]
    bev = 1 - smooth(joint * .5, joint * .5 + .0015, e)
    r = np.clip(rough + .02 * b + .35 * g, 0, 1)
    return unlin(out), (-.0008 * bev).astype(np.float32), r.astype(np.float32)


def tile_wall():
    return tiles(61, [(0, '#b3a28b'), (.35, '#c8b9a3'), (.6, '#d6cab7'), (1, '#e3dacb')], 4, 2, 2.4, '#b9ac99', .34, .55), 2.4


def tile_floor():
    return tiles(67, [(0, '#8d8173'), (.35, '#a39787'), (.6, '#b2a797'), (1, '#c2b8a9')], 4, 4, 2.4, '#93887a', .46, .6), 2.4


def tile_beige():
    """600×1200, матовый тёплый бежевый, тонкий тёмный шов; длинной стороной вдоль u"""
    return tiles(71, [(0, '#c3b29b'), (.35, '#cfbfa9'), (.6, '#d6c7b2'), (1, '#dfd2bf')], 2, 4, 2.4, '#6f6251', .48, .32, .0021), 2.4


def speckle():
    """пёстрый камень и керамика ваз"""
    rng = np.random.default_rng(113); T = .5; S = (1024, 1024); a = fbm(rng, S, 60, 6, .7); b = noise(rng, S, 3.2); d = smooth(1.1, 2.2, noise(rng, S, 5)); e = smooth(1.3, 2.4, noise(rng, S, 2.2))
    c = ramp(.5 + .16 * a + .05 * b, [(0, '#4f473f'), (.35, '#7b7066'), (.6, '#978b7f'), (1, '#b9aea1')]) * (1 - .45 * d[..., None]) * (1 + .35 * e[..., None])
    return (unlin(c), (.0005 * a - .0012 * d).astype(np.float32), np.clip(.78 + .05 * a, 0, 1).astype(np.float32)), T


# ------------------------------------------------------------------ ткань

def melange(seed=79, T=.30, M=1024):
    """меланж обивки: мелкое переплетение, светлые и тёмные волокна вперемешку"""
    rng = np.random.default_rng(seed); S = (M, M); x = np.arange(M) / M * 160; f = np.abs(np.sin(np.pi * x)).astype(np.float32) ** .6; ij = (np.floor(x)[:, None] + np.floor(x)[None, :]) % 2
    h = np.where(ij == 0, f[:, None], f[None, :]) * (.75 + .25 * f[:, None] * f[None, :]); cell = np.repeat(np.repeat(rng.standard_normal((160, 160)).astype(np.float32), M // 160 + 1, 0), M // 160 + 1, 1)[:M, :M]
    n = .55 * noise(rng, S, (.8, 2.2)) + .55 * noise(rng, S, (2.2, .8)) + .35 * cell + .25 * noise(rng, S, 9)
    c = np.clip(.84 + .13 * (h - h.mean()) + .070 * n, .2, 1)
    return (np.repeat(c[..., None], 3, -1).astype(np.float32), .00035 * h.astype(np.float32) + .00008 * n.astype(np.float32), np.full(S, .94, np.float32)), T


def rib(seed=103, T=.36, M=1024):
    """рубчатый ковёр: светлый рубец и тёмная впадина поперёк u, шаг 24 мм"""
    rng = np.random.default_rng(seed); S = (M, M); n = 15; x = (np.arange(M) / M * n)[None, :] + .035 * noise(rng, S, (30, 6)); f = x % 1; w = np.clip(1 - np.abs(f - .5) / .41, 0, 1) ** .34
    yarn = np.sin((np.arange(M)[:, None] / M * 90 + .5 * noise(rng, S, (12, 5))) * 2 * np.pi) * .5 + .5; k = w * (.88 + .12 * yarn) + .05 * noise(rng, S, 1.2)
    c = np.clip(.36 + .60 * k + .03 * noise(rng, S, (14, 3)), .2, 1)
    return (np.repeat(c[..., None], 3, -1).astype(np.float32), .0036 * np.clip(k, 0, 1.2).astype(np.float32), np.full(S, .95, np.float32)), T


def linen(seed=71, T=.32, M=1024, base=1.):
    """полотняное переплетение 40 нитей на 100 мм, с утолщениями"""
    rng = np.random.default_rng(seed); S = (M, M)
    n = 128                                  # нитей на тайл
    x = np.arange(M) / M * n
    def th(axis):
        f = np.abs(np.sin(np.pi * x)).astype(np.float32) ** .7
        k = noise(rng, (n, M), (.0, 26))      # толщина каждой нити плавно меняется
        k = np.repeat(k, M // n, 0)
        p = f[:, None] * (1 + .22 * k)
        return p if axis == 0 else p.T
    wx, wy = th(0), th(1)
    ij = (np.floor(x)[:, None] + np.floor(x)[None, :]) % 2
    h = np.where(ij == 0, wx, .55 * wx + .45 * wy) * .5 + np.where(ij == 0, .45 * wy, wy) * .5
    tone = np.repeat(noise(rng, (n, M), (.0, 60)), M // n, 0) + np.repeat(noise(rng, (n, M), (.0, 60)), M // n, 0).T
    c = np.clip(.74 + .30 * (h - h.mean()) + .030 * tone + .02 * noise(rng, S, .7), 0, 1)
    return (np.repeat(c[..., None], 3, -1).astype(np.float32), .00028 * h.astype(np.float32), np.full(S, .92, np.float32)), T


def boucle(seed=73, T=.30, M=1024):
    rng = np.random.default_rng(seed); S = (M, M)
    a = noise(rng, S, 5.2); b = noise(rng, S, 2.6); c_ = noise(rng, S, 11)
    curls = 1 - np.abs(np.tanh(1.2 * a)) * .8 - .3 * np.abs(b)
    curls = (curls - curls.min()) / (curls.max() - curls.min())
    c = np.clip(.62 + .34 * curls + .02 * c_, 0, 1)
    return (np.repeat(c[..., None], 3, -1).astype(np.float32), .0022 * curls.astype(np.float32), np.full(S, .95, np.float32)), T


def art1(W=1536, H=1072):
    """картина: два пятна пигмента на грунтованном холсте и карандашные построения"""
    rng = np.random.default_rng(101); S = (H, W); yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); u, v = xx / H, yy / H
    n1 = fbm(rng, S, 90, 5, .55, False); n2 = fbm(rng, S, 26, 4, .55, False); weave = noise(rng, S, (.5, 2.2), False) + noise(rng, S, (2.2, .5), False)
    out = np.ones(S + (3,), np.float32) * lin(srgb('#e6ddcc')) * (1 + .018 * weave + .02 * n1)[..., None]
    def blob(cx, cy, rx, ry, rot, k, edge):
        c, s_ = np.cos(rot), np.sin(rot); dx, dy = u - cx + .012 * n1, v - cy + .012 * n2; a, b = (dx * c + dy * s_) / rx, (-dx * s_ + dy * c) / ry
        return 1 - smooth(1 - edge, 1 + edge * .4, (np.abs(a) ** k + np.abs(b) ** k) ** (1 / k) + .02 * n2)
    def brush(rot, sl=95, sw=1.6):
        b = noise(rng, (int(H * 1.6), int(W * 1.6)), (sw, sl), False); b = ndi.rotate(b, rot, reshape=False, order=1, mode='reflect'); y0, x0 = (b.shape[0] - H) // 2, (b.shape[1] - W) // 2; return b[y0:y0 + H, x0:x0 + W]
    def lay(mask, hexes, br, dry):
        nonlocal out
        dens = np.clip(mask * (1 + .10 * br) - dry * smooth(.3, 1.6, br + .7 * n2) * (1 - mask * .75), 0, 1); col = ramp(.5 + .16 * n1 + .15 * br, hexes); a = (dens ** .8)[..., None] * .97; out = out * (1 - a) + col * a
    lay(blob(.50, .60, .335, .295, -.18, 2.7, .035), [(0, '#1b2942'), (.5, '#2a3c5c'), (1, '#465c80')], brush(14), .5)
    lay(blob(.965, .385, .235, .235, 0, 2, .03) * (1 - smooth(.383, .391, v + .003 * n2)), [(0, '#8c2f1d'), (.5, '#b34a30'), (1, '#cc6e50')], brush(-4), .5)
    lay(blob(1.0, .77, .20, .085, .07, 3.2, .06), [(0, '#a3854c'), (.5, '#c0a166'), (1, '#d6bd8a')], brush(3), .7)
    g = lin(srgb('#4c4842')); grain = np.clip(.75 + .5 * noise(rng, S, .8, False), 0, 1)
    def line(d, w=.0011, k=.6):
        nonlocal out
        a = (np.exp(-(d / w) ** 2) * grain * k)[..., None]; out = out * (1 - a) + g * a
    line(np.abs(np.hypot(u - .965, v - .385) - .235)); line(np.abs(np.hypot(u - .965, v - .385) - .29) + .5 * (v < .1), k=.4); line(np.abs(v - .387), k=.5); line(np.abs(u - .965) + .5 * (v > .92), k=.35); line(np.abs((u - .965) * .52 + (v - .385)) / 1.127 + .5 * (u > 1.1), k=.35)
    return (unlin(out), .00012 * weave + .00006 * n2, np.full(S, .88, np.float32)), 1.5



def prints():
    """печатный лист 1×1: вверху две гравюры для кухни (u 0–0.5 и 0.5–1), внизу полосы с названиями для корешков книг"""
    from PIL import ImageDraw, ImageFont
    N = 1024; rng = np.random.default_rng(12); im = Image.new('RGB', (N, N), '#ecebe7'); d = ImageDraw.Draw(im); h = N // 2
    d.rectangle((0, 0, h, h), fill='#6e3a2a'); d.ellipse((40, 268, 246, 424), fill='#cfc8bf'); d.line((178, 110, 350, 200), fill='#2a2523', width=20); d.ellipse((168, 100, 188, 120), fill='#2a2523'); d.rounded_rectangle((334, 192, 488, 322), 34, fill='#2a2523'); d.rectangle((336, 192, 487, 230), fill='#2a2523')
    d.rectangle((h, 0, N, h), fill='#6a5d4a'); d.polygon([(h + 188, 262), (h + 398, 256), (h + 376, 300), (h + 372, 462), (h + 192, 466)], fill='#cbc4b8'); d.ellipse((h + 134, 256, h + 214, 344), outline='#cbc4b8', width=20)
    g = noise(rng, (N, N), 1.1); g = (g - g.mean()) / g.std(); f = noise(rng, (N, N), 2.2); f = (f - f.mean()) / f.std(); a = np.asarray(im, np.float32) / 255; k = np.ones((N, N, 1), np.float32); k[:h] = (1 + .07 * g[:h] + .06 * f[:h])[..., None]; im = Image.fromarray((np.clip(a * k, 0, 1) * 255).astype('uint8')); d = ImageDraw.Draw(im)
    for i, (t, c, sz) in enumerate((('THE HOUSE AT HOME', '#ecebe7', 74), ('FURNITURE DESIGN', '#a3a29c', 92), ('INTERIORS', '#c9c8b4', 80), ('ARCHITECTURE NOW', '#ecebe7', 74))):
        y0 = h + i * h // 4; d.rectangle((0, y0, N, y0 + h // 4), fill=c); fo = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf' if i == 1 else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', sz); b = d.textbbox((0, 0), t, font=fo); k = (N - 40) / (b[2] - b[0]) if b[2] - b[0] > N - 40 else 1
        fo = ImageFont.truetype(fo.path, int(sz * k)); b = d.textbbox((0, 0), t, font=fo); d.text(((N - b[2] - b[0]) / 2, y0 + h / 8 - (b[3] + b[1]) / 2), t, font=fo, fill='#2b2a28')
    a = np.asarray(im, np.float32) / 255; return (a, np.zeros((N, N), np.float32), np.full((N, N), .8, np.float32)), 1.


def leaf(M=512):
    """лист фикуса: u поперёк, v вдоль; тёмная зелень, светлая средняя жилка и дуги боковых"""
    rng = np.random.default_rng(31); y, x = np.mgrid[0:M, 0:M].astype(np.float32); u = (x + .5) / M * 2 - 1; v = 1 - (y + .5) / M; n = fbm(rng, (M, M), 18, 4); n = (n - n.mean()) / n.std(); t = v - .42 * np.abs(u) ** .8 * (1 - .25 * v); k = 11; f = (t * k) % 1; side = np.exp(-(np.minimum(f, 1 - f) / .045) ** 2) * smooth(.02, .10, np.abs(u)) * (1 - smooth(.70, .98, np.abs(u))) * .55
    mid = np.exp(-(u / (.032 * (1.25 - v))) ** 2); w = np.clip(mid + side, 0, 1)[..., None]; base = ramp(np.clip(.5 + .16 * n + .10 * (f - .5), 0, 1), [(0, '#293620'), (.5, '#3b4e2f'), (1, '#50653c')]); col = base * (1 - w) + lin(srgb('#8f8f4a')) * w
    h = -.0006 * mid - .00035 * side + .00012 * n; return (unlin(col), h.astype(np.float32), np.clip(.40 + .05 * n + .1 * w[..., 0], .25, .7).astype(np.float32)), .12

SET = dict(art1=art1, oak_plank=oak_plank, oak_herring=oak_herring, oak_smoked=oak_smoked, walnut=walnut, oak_veneer=oak_veneer,
           travertine=travertine, microcement=microcement, quartz=quartz, tile_wall=tile_wall, tile_floor=tile_floor,
           paint=paint, linen=linen, boucle=boucle, laminate=laminate, wood=wood, bamboo=bamboo, tile_beige=tile_beige, speckle=speckle, melange=melange, rib=rib, prints=prints, leaf=leaf)


def normal_map(h, mpp, wrap=True, k=1.):
    if wrap:
        dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * mpp); dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * mpp)
    else:
        dy, dx = np.gradient(h, mpp)
    n = np.stack([-dx * k, dy * k, np.ones_like(h)], -1)     # OpenGL: +Y вверх, строки идут вниз
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * .5 + .5


def make(args):
    name, out = args
    (a, h, r), T = SET[name]()
    M = a.shape[1]
    Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype('uint8')).save(f'{out}/{name}.color.png')
    Image.fromarray((np.clip(normal_map(h, T / M), 0, 1) * 255 + .5).astype('uint8')).save(f'{out}/{name}.normal.png')
    Image.fromarray((np.clip(r, 0, 1) * 255 + .5).astype('uint8')).save(f'{out}/{name}.rough.png')
    return name, T, [round(float(x), 3) for x in lin(a).mean((0, 1))], round(float(r.mean()), 2)


if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    names = sys.argv[2:] or list(SET)
    with ProcessPoolExecutor(4) as ex:
        for res in ex.map(make, [(n, out) for n in names]):
            print(*res, flush=True)
