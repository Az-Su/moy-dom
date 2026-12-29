"""Камеры рендеров дизайнера: по точкам «место в квартире → пиксель» находит положение, поворот, угол и сдвиг объектива.
    $PY pipeline/cameras.py [рендер …] [--draw DIR]
Точки лежат в data/home/cameras.json: [x, y, z, u, v] в миллиметрах и пикселях, null — координата не видна.
--draw накладывает на рендер каркас плана: зелёный — стены, красный — проёмы, синий — короба, жёлтый — точки."""
import json, sys, math, os
import numpy as np
from scipy.optimize import least_squares
KV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); HOME = KV + '/data/home/'


def project(q, P, W, H):
    """q = x, y, z, курс, наклон, фокус в долях ширины, сдвиг по высоте. Возвращает пиксели и глубину."""
    x, y, z, yaw, pitch, f, cy = q; P = np.asarray(P, float) - [x, y, z]
    c, s = math.cos(yaw), math.sin(yaw); fw = P[:, 0] * c + P[:, 1] * s; rt = P[:, 0] * s - P[:, 1] * c; up = P[:, 2]
    c, s = math.cos(pitch), math.sin(pitch); fw, up = fw * c + up * s, -fw * s + up * c
    d = np.where(np.abs(fw) < 1, 1, fw)
    return np.stack([W / 2 + f * W * rt / d, H / 2 + cy * H - f * W * up / d], 1), fw


def solve(pts, W, H, guess):
    P = [p[:3] for p in pts]; U = np.array([[np.nan if v is None else v for v in p[3:]] for p in pts], float); ok = ~np.isnan(U)
    # вертикали на рендерах параллельны: камера стоит ровно, а кадр по высоте сдвинут объективом. Сдвиг спорит с высотой камеры, поэтому его тянет к нулю
    full = lambda v: np.array([*v[:4], 0, *v[4:]]) * sc; sc = np.array([1000, 1000, 1000, .3, 1, .3, .05])
    g = np.array([*guess[:3], math.radians(guess[3]), guess[4], 0], float) / sc[[0, 1, 2, 3, 5, 6]]; k = sc[[0, 1, 2, 3, 5, 6]]
    lo = np.array([-15000, -9000, 300, -9, .25, -.3]) / k; hi = np.array([15000, 20000, 2900, 9, 1.9, .3]) / k
    fn = lambda v: np.r_[(project(full(v), P, W, H)[0] - U)[ok], full(v)[6] * 60]
    r = least_squares(fn, g, loss='soft_l1', f_scale=6, bounds=(lo, hi)); q = full(r.x)
    return q, np.sqrt(np.nansum((project(q, P, W, H)[0] - U) ** 2, axis=1))


def draw(name, c, q, out):
    from PIL import Image, ImageDraw
    D = json.load(open(HOME + 'plan.json')); im = Image.open(f'{KV}/design/renders/{name}.jpeg').convert('RGB'); W, H = im.size; d = ImageDraw.Draw(im)
    def line(a, b, col):
        t = np.linspace(0, 1, 60)[:, None]; uv, fw = project(q, np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t, W, H)
        for i in range(59):
            if min(fw[i], fw[i + 1]) > 60 and np.abs(uv[i:i + 2]).max() < 20000: d.line([tuple(uv[i]), tuple(uv[i + 1])], fill=col, width=3)
    def prism(poly, z, col):
        for i, a in enumerate(poly):
            for h in z: line((*a, h), (*poly[i - 1], h), col)
            line((*a, z[0]), (*a, z[1]), col)
    rect = lambda r: [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
    for r in D['rooms']:
        if r['id'] in c['rooms']: prism([tuple(p) for p in r['poly']], (0, D['project']['ceiling']), (0, 230, 110))
    for o in D['openings']:
        if o.get('room') in c['rooms']: prism(rect(o['rect']), o['z'], (255, 50, 40))
    for o in D['boxes']:
        if o['room'] in c['rooms']: prism(rect(o['rect']), o['z'], (70, 150, 255))
    for (u, v) in project(q, [p[:3] for p in c['points']], W, H)[0]: d.ellipse([u - 8, v - 8, u + 8, v + 8], outline=(255, 230, 0), width=4)
    im.save(f'{out}/{name}.jpg', quality=88)


if __name__ == '__main__':
    a = sys.argv[1:]; out = a[a.index('--draw') + 1] if '--draw' in a else None
    names = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] != '--draw')]
    C = json.load(open(HOME + 'cameras.json'))
    for n, c in C.items():
        if names and n not in names: continue
        W, H = c['size']; q, e = solve(c['points'], W, H, c['guess'])
        c['camera'] = {'pos': [round(v) for v in q[:3]], 'yaw': round(math.degrees(q[3]) % 360, 2), 'pitch': round(math.degrees(q[4]), 2), 'fov': round(2 * math.degrees(math.atan(.5 / q[5])), 2), 'shift': round(q[6], 4)}
        c['error'] = {'mean': round(float(e.mean()), 1), 'max': round(float(e.max()), 1)}
        print(f"{n:16s} {c['camera']['pos']} курс {c['camera']['yaw']:.1f} угол {c['camera']['fov']:.1f}  ошибка {e.mean():.1f} / {e.max():.1f} px")
        if out: draw(n, c, q, out)
    s = json.dumps(C, ensure_ascii=False, indent=1); import re
    s = re.sub(r'\[\s+([^\[\]]+?)\s+\]', lambda m: '[' + re.sub(r'\s+', ' ', m[1]) + ']', s); open(HOME + 'cameras.json', 'w').write(s + '\n')
