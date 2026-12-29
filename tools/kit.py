"""Двоичная часть проекта обычными файлами: постель и чужие модели мебели, если они есть в квартире, — JSON, их текстуры и вид за окном — WebP.
    python tools/kit.py pack         обновить kit/ из build/: что не менялось, остаётся байт в байт
    python tools/kit.py unpack       собрать build/ из kit/"""
import sys, os, json, glob, base64
import numpy as np
from PIL import Image
KV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); B = KV + '/build/'; K = KV + '/kit/'
INT = ('<u1', '<u2', '<u4')


def write(src, dst, info=None):
    # массив: исходный тип, тип в файле (целые ужаты до нужной ширины), форма, байты в base64
    z = np.load(src); o = {'info': info} if info else {}
    for k in z.files:
        a = z[k]; t = a.dtype.str; s = next((q for q in INT if a.size and a.min() >= 0 and a.max() <= np.iinfo(q).max), t) if a.dtype.kind in 'iu' else t
        if a.dtype.kind == 'U': o[k] = ['U', 'U', list(a.shape), a.tolist()]; continue
        o[k] = [t, s, list(a.shape), base64.b64encode(a.astype(s).tobytes()).decode()]
    open(dst, 'w').write('{\n' + ',\n'.join(json.dumps(k) + ': ' + json.dumps(v, ensure_ascii=False) for k, v in o.items()) + '\n}\n')


def read(src, dst):
    o = json.load(open(src)); info = o.pop('info', None)
    np.savez_compressed(dst, **{k: np.array(d) if t == 'U' else np.frombuffer(base64.b64decode(d), s).reshape(n).astype(t) for k, (t, s, n, d) in o.items()}); return info


def same(a, b):
    # распакованную картинку обратно не сжимать: от каждого круга она становится хуже
    if not os.path.exists(b): return False
    p, q = Image.open(a), Image.open(b); return p.size == q.size and np.array_equal(np.asarray(p.convert('RGBA')), np.asarray(q.convert('RGBA')))


def pack():
    old = {f for q in ('bedding.*.json', 'models/*.json', 'tex/*.webp', 'city/*.webp') for f in glob.glob(K + q)}; new = set()
    def to(r): os.makedirs(os.path.dirname(K + r) or '.', exist_ok=True); new.add(K + r); return K + r
    D = json.load(open(KV + '/data/apartment.json')); Q = D['objects'] + D.get('decor', []); M = sorted({o['model'].replace(':', '.') for o in Q if 'model' in o})          # только то, что стоит в этой квартире
    for n in M: write(f'{B}models/{n}.npz', to(f'models/{n}.json'), json.load(open(f'{B}models/{n}.json')))
    for o in Q:
        if 'bedding' in o: write(f"{B}bedding.{o['id']}.npz", to(f"bedding.{o['id']}.json"))
    for f in sorted([f for n in M for f in glob.glob(f'{B}tex/{n}.*.png')] + glob.glob(B + 'city/city_*.png')):
        d = to(os.path.relpath(f, B)[:-4] + '.webp')
        if not same(f, d): Image.open(f).save(d, 'WEBP', quality=90, method=6)
    for f in old - new: os.remove(f)
    print(f'{len(new)} файлов, {sum(map(os.path.getsize, new)) / 1e6:.1f} МБ')


def unpack():
    for d in ('models', 'tex', 'city'): os.makedirs(B + d, exist_ok=True)
    M = sorted(glob.glob(K + 'models/*.json')); I = sorted(glob.glob(K + 'tex/*.webp') + glob.glob(K + 'city/*.webp'))
    for f in M: n = B + 'models/' + os.path.basename(f)[:-5]; json.dump(read(f, n + '.npz'), open(n + '.json', 'w'), indent=1, ensure_ascii=False)
    for f in glob.glob(K + 'bedding.*.json'): read(f, B + os.path.basename(f)[:-5] + '.npz')
    for f in I: Image.open(f).save(B + os.path.relpath(f, K)[:-5] + '.png')
    print(f'{len(M)} моделей, {len(I)} картинок в build/')


if __name__ == '__main__': {'pack': pack, 'unpack': unpack}[sys.argv[1]]()
