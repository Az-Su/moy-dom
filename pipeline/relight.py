"""Допекает свет после правки: только то, что изменилось, и соседей.
    python pipeline/relight.py [--plan] [--near 0.6] [--only id,id]      --plan показывает список и ничего не печёт
Сравнивает build/scene.json с viewer/data/lay.json — геометрией и лампами, под которые испечён свет на странице. Сначала make.sh geo.
Мебель: сама вещь, место, где она стояла, и соседи во всех группах света. Лампа: вся комната, но только её группа. Стена, пол, потолок, окно: вся комната во всех группах.
Дальние стены при перестановке мебели сохраняют прежний отражённый свет, на глаз разницы нет."""
import sys, os, json, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
lay = json.load(open(ROOT + '/viewer/data/lay.json')); was = lay['objects']; D = json.load(open(ROOT + '/data/apartment.json')); SJ = json.load(open(ROOT + '/build/scene.json')); now = {o['id']: o for o in SJ['objects'] if 'lm' in o and 'variant' not in o}
same = lambda p, q, e=3e-6, k=2: p[:k] == q[:k] and all(abs(x - y) < e for x, y in zip(p[k:], q[k:])); near = float(arg('--near', .6)); SPP = {'sky': 96, 'led': 64, 'general': 64, 'decor': 64}          # остальным 32, а если их карты вдвое меньше, 128
GROUPS = list(json.load(open(ROOT + '/viewer/data/light.json'))['scale']); SKY = [g for g in GROUPS if g[:3] in ('sky', 'sun')]


def room(p):
    """комната, в которой лежит точка (мм)"""
    for r in D['rooms']:
        q = r.get('poly') or [[r['rect'][i], r['rect'][j]] for i, j in ((0, 1), (2, 1), (2, 3), (0, 3))]; n = 0
        for (x0, y0), (x1, y1) in zip(q, q[1:] + q[:1]): n += (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0
        if n % 2: return r['id']


def beside(o):
    """комнаты по обе стороны проёма"""
    x0, y0, x1, y1 = o['rect']; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; return {room(p) for p in ((x0 - 50, cy), (x1 + 50, cy), (cx, y0 - 50), (cx, y1 + 50))} - {None}


def dist(a, b): return max(0, *(max(a[0][k] - b[1][k], b[0][k] - a[1][k]) for k in range(3)))


OPEN = [beside(o) for o in D['openings'] if o['kind'] in ('portal', 'balcony')]; reach = lambda r: {r}.union(*[q for q in OPEN if r in q])          # свет проходит в комнаты через проёмы без двери и через стекло балконного блока
moved = [i for i in now if i in was and now[i]['lm'] != was[i]['lm']]
if len(moved) > .4 * len(now): sys.exit('Раскладка карт света новая, допечь нельзя: bash tools/make.sh light final')
diff = [i for i, o in now.items() if i not in was or not same(o['sig'], was[i]['sig'])]; moved = [i for i in moved if i not in diff]; new = diff + [i for i in arg('--only', '').split(',') if i in now and i not in diff]; gone = [i for i in was if i not in now]
L0, L1 = lay.get('lights', SJ['lights']), SJ['lights']; lamps = [a for a, b in ((L0, L1), (L1, L0)) for a in a if not any(same(a, q, .003, 3) for q in b)]
if not new and not gone and not lamps and not moved: print('Геометрия и лампы те же, что на странице: допекать нечего'); sys.exit()
B = [(o['room'], o['box']) for i in dict.fromkeys(new + gone) for o in (now.get(i), was.get(i)) if o]; job = {g: {} for g in GROUPS}          # группа -> предметы


def put(groups, ids):
    for g in groups: job[g].update(dict.fromkeys(ids)) if g in job else None


whole = lambda rooms: [i for i, o in now.items() if o['room'] in rooms]
put(GROUPS, new + moved + [i for i, o in now.items() if near > 0 and any(r == o['room'] and dist(b, o['box']) < near for r, b in B)])
walls = {o['room'] for i in diff + gone for o in (now.get(i), was.get(i)) if o and o.get('kind') in ('wall', 'floor', 'ceiling')}
for r in walls: put(GROUPS, whole({r}))
for g, r in sorted({(q[0], q[1]) for q in lamps}):
    if g == 'portal': continue
    put(['hall' if (g, r) == ('general', 'hall') else g], whole(reach(r)))
for q in lamps:          # окно: комната, в которую оно смотрит. Последние 12 чисел — матрица, в четвёртом столбце место
    if q[0] == 'portal': x, y = q[-9] * 1000, q[-5] * 1000; [put(SKY, whole(reach(r))) for r in {room((x + a, y + b)) for a, b in ((0, 600), (0, -600), (600, 0), (-600, 0))} - {None}]
px = lambda ids: sum(now[i]['lm'][2] * now[i]['lm'][3] for i in ids) / 1e6; mins = sum(1.7 * px(q) for q in job.values()) + 1 + .5 * sum(bool(q) for q in job.values()) + .5 * len({(tuple(q), g in ('sky', 'led', 'general', 'decor') and SPP[g]) for g, q in job.items() if q})          # лучи, сборка листов, чистка двух листов каждой группы, запуски Blender
print('Изменилось:', ', '.join(new) or '—', *(['| новое место на карте:', ', '.join(moved)] if moved else []), '| убрано:', ', '.join(gone) or '—', '| лампы:', ', '.join(sorted({f'{q[0]} ({q[1]})' if q[1] else q[0] for q in lamps})) or '—')
runs = {}
for g, q in job.items():
    if q: runs.setdefault(tuple(q), []).append(g)
for q, g in runs.items(): print(f'Допечь {len(q)} предметов, {px(q):.2f} млн текселей, группы {", ".join(g)}:', ', '.join(q) if len(q) < 25 else 'комнаты ' + ', '.join(sorted({now[i]['room'] for i in q})))
print(f'Займёт около {max(1, mins):.0f} мин на 4 ядрах')


def seen(v):
    """попадает ли изменившееся в кадр ракурса. Лампа видна во всей своей комнате"""
    p = np.array(v['pos']) / 1000; f = np.array(v['look']) / 1000 - p; f /= np.linalg.norm(f); r = np.cross(f, [0, 0, 1]); r /= np.linalg.norm(r); u = np.cross(r, f); t = np.tan(np.radians(v['fov'] / 2)); a_ = v.get('aspect', 1.6); up = 2 * t / a_ * v.get('shift', 0)          # сдвиг объектива поднимает кадр
    for _, (a, b) in B:
        for c in np.stack(np.meshgrid(*[np.linspace(a[k], b[k], 5) for k in range(3)]), -1).reshape(-1, 3) - p:
            z = c @ f
            if z > .1 and abs(c @ r) < z * t and abs(c @ u - z * up) < z * t / a_: return True


glow = set().union(*[reach(q[1]) for q in lamps if q[1]], walls); views = [v['id'] for v in D['views'] if v['room'] in glow or v['room'] in {r for r, _ in B} and seen(v)]
if '--plan' in sys.argv: sys.exit()
LM = lay['from']; L = f'{ROOT}/build/{LM}/'; t0 = time.time(); env = {**os.environ, 'LM': LM}; run = lambda *a, **k: subprocess.run([sys.executable, f'{ROOT}/pipeline/{a[0]}', *a[1:]], check=True, env={**env, **k})
if not os.path.exists(L + 'S.mask.npy'): run('export.py', 'unlight')
for q, gs in runs.items():
    G = {}
    for g in gs: G.setdefault((np.load(L + f'S.{g}.npy', mmap_mode='r').shape[0], SPP.get(g, 32 if np.load(L + f'S.{g}.npy', mmap_mode='r').shape[0] == 2048 else 128)), []).append(g)
    for (size, spp), g in sorted(G.items(), reverse=True): run('bake.py', 'SF', str(size), str(spp), ','.join(g), ONLY=','.join(q))
run('export.py', 'light'); run('stills.py', '1440', '900', '64', 'day,evening', 'all', '--grade'); run('export.py', 'manifest')
print(f'Свет допечён за {(time.time() - t0) / 60:.0f} мин.', f'В рендерах правка попадает в кадр: bash tools/make.sh stills day,evening {",".join(views)}' if views else 'В рендеры правка не попадает.')
