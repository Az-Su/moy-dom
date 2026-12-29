"""Шумодав, дымка и упаковка панорамы: build/city/{day,night}.exr -> build/city/city_{day,night}.png (sRGB, альфа = здания).
Ночью земля и стены темнее, чем дают фонари в рендере: из освещённой комнаты двор почти чёрный, видны окна напротив и пятна под фонарями.
   python pipeline/city_post.py [day] [night]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, OpenEXR
from PIL import Image
import oidn
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); D = ROOT + '/build/city/'


def load(p):
    ch = {k: v for q in OpenEXR.File(p, separate_channels=True).parts for k, v in q.channels.items()}; g = lambda end: next(np.array(v.pixels) for k, v in ch.items() if k.endswith(end))
    return np.stack([g('Combined.' + c) for c in 'RGB'], -1).astype(np.float32), g('Combined.A').astype(np.float32), g('Layer.Depth.Z').astype(np.float32)


DO = sys.argv[1:] or ['day', 'night']
dn = oidn.Denoiser(); dn.kind = b'RT'; srgb = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - .055)

def clouds(h, w):
    """кучевые облака над крышами: шум на плоскости в полутора километрах, к горизонту они сбиваются в гряду, к верхнему краю панорамы тают"""
    from scipy.ndimage import gaussian_filter, map_coordinates
    R = np.random.default_rng(5); n = 1024; F = np.zeros((n, n), np.float32)
    for i, s in enumerate((90, 42, 20, 10, 5, 2.4)): q = gaussian_filter(R.standard_normal((n, n)).astype(np.float32), s, mode='wrap'); F += q / q.std() * .56 ** i
    F /= F.std(); el = np.radians(25 - (np.arange(h) + .5) / h * 75)[:, None]; az = ((np.arange(w) + .5) / w - .5)[None] * np.pi; r = 1 / np.tan(np.maximum(el, .02)) ** .8; X, Y = r * np.cos(az), r * np.sin(az)
    f = lambda dz: map_coordinates(F, [(X * 190 + dz) % n, (Y * 190) % n], order=1, mode='wrap'); a = f(0); sh = np.clip((f(12) - a) * .5 + .5, 0, 1); e = np.degrees(el)
    t = np.clip((a + .15) / 1.15, 0, 1); t = t * t * (3 - 2 * t) * np.clip(e / 1.5, 0, 1) * np.clip((24.5 - e) / 7, 0, 1) * .92; c = np.array([.86, .89, .93]) + sh[..., None] * np.array([.14, .11, .07]); return t.astype(np.float32), c.astype(np.float32)


def day():
    c, a, z = load(D + 'day.exr'); c = np.maximum(dn(c), 0); a = np.clip(a, 0, 1); z = np.where(z > 1e6, 4000, z); f = 1 - np.exp(-np.maximum(z - 60, 0) / 1500); q = np.percentile(c[a > .9], 97) ; k = .62 / q
    haze = np.array([.74, .77, .80]) * .92; col = c * k / np.maximum(a, 1e-3)[..., None]; col = col * (1 - f[..., None]) + haze * f[..., None]
    w, cl = clouds(*a.shape); w = w * (1 - a); t = a + w; col = (np.clip(col, 0, 1) * a[..., None] + cl * w[..., None]) / np.maximum(t, 1e-4)[..., None]; a = t
    Image.fromarray((np.dstack([np.clip(srgb(np.clip(col, 0, 1)), 0, 1), a]) * 255 + .5).astype('uint8')).save(D + 'city_day.png')
    print('DAY', c.shape, 'коэффициент', round(float(k), 4), 'покрытие', round(float(a.mean()), 3))


def night():
    c, a, z = load(D + 'night.exr'); c = np.maximum(dn(np.minimum(c, 30)), 0); z = np.where(z > 1e6, 4000, z); f = np.exp(-np.maximum(z - 60, 0) / 2600)[..., None]; col = c * f
    l = np.clip((col @ np.array([.2126, .7152, .0722], np.float32) - .08) / .5, 0, 1)[..., None]; col = col * (.30 + .70 * l * l * (3 - 2 * l))
    x = col / (1 + col); Image.fromarray((np.sqrt(np.clip(x, 0, 1)) * 255 + .5).astype('uint8')).save(D + 'city_night.png'); print('NIGHT', 'p50 %.4f p99 %.3f max %.1f' % (np.median(col), np.percentile(col, 99), col.max()))


for k in DO: globals()[k]()
