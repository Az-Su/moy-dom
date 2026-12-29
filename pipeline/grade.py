"""Проявка: линейный свет -> экран. Та же математика, что в шейдере вьювера (viewer/js/shaders.js, GRADE_FRAG)."""
import numpy as np
from PIL import Image

IN = np.array([[.856627153315983, .0951212405381588, .0482516061458583], [.137318972929847, .761241990602591, .101439036467562], [.11189821299995, .0767994186031903, .811302368396859]])
OUT = np.array([[1.1271005818144368, -.11060664309660323, -.016493938717834573], [-.1413297634984383, 1.157823702216272, -.016493938717834257], [-.14132976349843826, -.11060664309660294, 1.2519364065950405]])
TO2020 = np.array([[.6274, .3293, .0433], [.0691, .9195, .0113], [.0164, .0880, .8956]]); FROM2020 = np.linalg.inv(TO2020)
SAT, CON = 1.16, 1.14          # лёгкий «фотографический» контраст поверх AgX
SH_A, SH_B = .35, .36          # насыщенность в тенях (те же числа в шейдере)
HUE = .7                      # сколько золотого в свете лент


def curve(c): x = np.clip((np.log2(np.maximum(c, 1e-10)) + 12.47393) / 16.5, 0, 1); x2 = x * x; x4 = x2 * x2; return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + .4298 * x2 + .1191 * x - .00232


def agx(c):
    y = curve(np.maximum(c, 0) @ TO2020.T @ IN.T)
    l = (y * [.2126, .7152, .0722]).sum(-1, keepdims=True); y = l + (y - l) * SAT; y = np.maximum(y, 0) ** CON * 1.02
    l = (y * [.2126, .7152, .0722]).sum(-1, keepdims=True); t = np.clip(l / SH_B, 0, 1); y = l + (y - l) * (SH_A + (1 - SH_A) * t * t * (3 - 2 * t))
    return np.clip(np.maximum(y @ OUT.T, 0) ** 2.2 @ FROM2020.T, 0, 1)


def soft(c, a=.8, b=.75):
    """сжатие светов (HL_A, HL_B в шейдере): солнце на ковре не выбивается в белое"""
    m = c.max(-1, keepdims=True); return np.where(m > a, c * (a + b * np.log(1 + np.maximum(m - a, 0) / b)) / np.maximum(m, 1e-6), c)


def gold(c, a):
    """насыщенный тёплый свет лент: AgX ведёт его в персиковый, а в рендерах дизайнера, где кривая поканальная, он к яркому месту желтеет. Берём оттенок оттуда, яркость оставляем (HUE в шейдере)"""
    y = np.array([.2126, .7152, .0722]); b = np.clip(np.maximum(curve(c), 0) ** (2.2 * CON) * 1.02, 0, 1); la = (a @ y)[..., None]; b = b * la / np.maximum((b @ y)[..., None], 1e-6)
    s = 1 - c.min(-1, keepdims=True) / np.maximum(c.max(-1, keepdims=True), 1e-6); st = lambda x, lo, hi: (lambda t: t * t * (3 - 2 * t))(np.clip((x - lo) / (hi - lo), 0, 1)); return np.clip(a + (b - a) * HUE * st(s, .5, .8) * st(la, .05, .2), 0, 1)


def grade(c, ev=0, wb=(1, 1, 1)):
    c = np.maximum(c * (2. ** ev) * np.asarray(wb), 0); c = gold(c, agx(soft(c))); return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)


def balance(e, keep=(.6, .03), tone=(-.12, .10)):
    """баланс белого по среднему свету, те же числа, что balance() в viewer/js/sky.js"""
    f = lambda x: x * keep[0] if x > 0 else x * keep[1]; g = max(e[1], 1e-6); r = np.log(np.clip(e[0] / g, .2, 5)); b = -np.log(np.clip(e[2] / g, .05, 5)); return (np.exp(f(r) + tone[0] - r), 1., np.exp(b - f(b) + tone[1]))


def read(im):
    w, h = im.size; a = np.empty(w * h * im.channels, np.float32); im.pixels.foreach_get(a); return a.reshape(h, w, -1)[::-1, :, :3].astype(np.float64)


def save(a, path, ev, wb, q=93): Image.fromarray((grade(a, ev, wb) * 255 + .5).astype('uint8')).save(path, quality=q)
