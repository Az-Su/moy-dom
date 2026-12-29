"""Рендеры по ракурсам: трассировка пути в Cycles с тем же небом, городом, экспозицией и балансом белого, что в живой модели.
    python pipeline/stills.py W H SPP day|evening[,…] view[,view]|all [--out DIR] [--cam x,y,z,lx,ly,lz,fov,room]…
--grade только проявляет заново уже отрендеренное: нужно, когда изменились карты света (от них зависит экспозиция), CON или sky.js
Результат: viewer/data/stills/<ракурс>.<свет>.webp, превью и index.json"""
import sys, os, json, math, time, subprocess, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from PIL import Image
from render import setup, level, frame, cycles, sun_dir, ROOT, SITE
import grade
import sunspots
import seal

ap = argparse.ArgumentParser(); [ap.add_argument(a, type=int) for a in ('w', 'h', 'spp')]; ap.add_argument('sets'); ap.add_argument('views'); ap.add_argument('--out', default=ROOT + '/viewer/data/stills'); ap.add_argument('--cam', action='append', default=[]); ap.add_argument('--thr', type=float, default=.012); ap.add_argument('--grade', action='store_true'); a = ap.parse_args()
D = json.load(open(ROOT + '/data/apartment.json')); ROOMS = [r['id'] for r in D['rooms']] if isinstance(D['rooms'], list) else list(D['rooms']); DARK = [r for r in ROOMS if r not in {o['room'] for o in D['openings'] if o['kind'] == 'window'}]      # комнаты без окон


def lamps(general, led, decor): return {r: {'general': 1 if r in DARK else general, 'led': 1 if r in DARK else led, 'decor': decor} for r in ROOMS}


# вечер: солнце на восемь градусов ниже горизонта, час зависит от широты и дня года
DUSK = next(h for h in np.arange(12, 24, .05) if sun_dir(h)[0] < math.radians(-8)); DUSK = round(float(DUSK), 2)
SETS = {'day': {'hour': D['site'].get('day', 13.4), 'lamps': lamps(0, 0, 0), 'groups': ('sky', 'sun')}, 'evening': {'hour': DUSK, 'lamps': lamps(0, 1, 1), 'groups': ('sky', 'led', 'decor')}, 'night': {'hour': 22, 'lamps': lamps(1, 1, 1), 'groups': ('sky', 'general', 'hall', 'led', 'decor')}}
ST = json.loads(subprocess.run([os.environ.get('NODE', 'node'), ROOT + '/pipeline/state.mjs', json.dumps({'sets': {k: SETS[k] for k in a.sets.split(',')}})], capture_output=True, text=True, check=True).stdout)


def dome(st, out, W=8192):
    """то, что видно за окном: формулы outside() из shaders.js, разложенные в равнопромежуточную панораму"""
    H = W // 2; ph = (.5 - (np.arange(W, dtype=np.float32) + .5) / W) * 2 * math.pi; th = ((np.arange(H, dtype=np.float32) + .5) / H - .5) * math.pi; z = np.sin(th)[:, None]; c = np.cos(th)[:, None]; x, y = np.cos(ph)[None] * c, np.sin(ph)[None] * c; z = np.broadcast_to(z, x.shape)
    V = lambda k: np.array(st[k], np.float32); e = np.maximum(z, 0); k = (1 - np.exp(-e * 3.4))[..., None]; s = V('hor') * (1 - k) + V('zen') * k; g = np.maximum(x * st['dir'][0] + y * st['dir'][1] + z * st['dir'][2], 0); s += V('glow') * ((g ** 6 * .35 + g ** 48 * .9) * np.exp(-e * 2.2))[..., None]
    from scipy.ndimage import map_coordinates
    az = np.arctan2(y, np.abs(x)); el = np.degrees(np.arcsin(np.clip(z, -1, 1))); u, v = .5 - az / math.pi, np.clip((el + 50) / 75, .002, .998); C = ROOT + '/build/city/'; day = np.asarray(Image.open(C + 'city_day.png').convert('RGBA')).astype(np.float32) / 255; ni = np.asarray(Image.open(C + 'city_night.png').convert('RGB')).astype(np.float32) / 255
    day[..., :3] = np.where(day[..., :3] <= .04045, day[..., :3] / 12.92, ((day[..., :3] + .055) / 1.055) ** 2.4); ni = ni ** 2; ni = ni / np.maximum(1 - ni, .004); f = np.abs(az) <= math.pi / 2; res = np.where((z >= 0)[..., None], s, V('haze'))
    at = lambda t: np.stack([map_coordinates(t[..., i], [(1 - v[f]) * t.shape[0] - .5, u[f] * t.shape[1] - .5], order=1, mode='nearest') for i in range(t.shape[-1])], -1)
    d, n = at(day), at(ni); res[f] = s[f] * (1 - d[:, 3:]) + (d[:, :3] * V('tint') + n * V('night')) * d[:, 3:]; return (res * out).astype(np.float32)


def world(st, out, key):
    """камере, зеркалам и стеклу — панорама; рассеянному свету — то же небо, что запечено в картах"""
    nt = bpy.context.scene.world.node_tree; N, L = nt.nodes.new, nt.links.new; bg = nt.nodes['Background']; o = next(n for n in nt.nodes if n.type == 'OUTPUT_WORLD'); p = dome(st, out); f = f'{ROOT}/build/dome.{key}.exr'; h, w = p.shape[:2]
    im = bpy.data.images.new('dome', w, h, alpha=False, float_buffer=True, is_data=True); im.pixels.foreach_set(np.dstack([p, np.ones((h, w), np.float32)]).ravel()); im.filepath_raw = f; im.file_format = 'OPEN_EXR'; im.save(); bpy.data.images.remove(im); im = bpy.data.images.load(f); im.colorspace_settings.name = 'Non-Color'; im.use_half_precision = True
    for n in [n for n in nt.nodes if n.name.startswith('st.')]: nt.nodes.remove(n)
    def new(t, name): n = N(t); n.name = 'st.' + name; return n
    t = new('ShaderNodeTexEnvironment', 'env'); t.image = im; b2 = new('ShaderNodeBackground', 'bg'); L(t.outputs[0], b2.inputs[0]); lp = new('ShaderNodeLightPath', 'lp'); m1 = new('ShaderNodeMath', 'm1'); m1.operation = 'MAXIMUM'; m2 = new('ShaderNodeMath', 'm2'); m2.operation = 'MAXIMUM'; L(lp.outputs['Is Camera Ray'], m1.inputs[0]); L(lp.outputs['Is Glossy Ray'], m1.inputs[1]); L(m1.outputs[0], m2.inputs[0]); L(lp.outputs['Is Transmission Ray'], m2.inputs[1]); mx = new('ShaderNodeMixShader', 'mx'); L(m2.outputs[0], mx.inputs[0]); L(bg.outputs[0], mx.inputs[1]); L(b2.outputs[0], mx.inputs[2]); L(mx.outputs[0], o.inputs[0])
    sky = next(n for n in nt.nodes if n.type == 'TEX_SKY'); alt, az = sun_dir(13); sky.sun_elevation, sky.sun_rotation = alt, az - math.radians(SITE['north'])          # карта неба испечена с этим солнцем, вечер получается подкраской st['sky']
    src = next(l.from_socket for l in nt.links if l.to_node == bg and l.to_socket == bg.inputs[0]) if not hasattr(world, 'src') else world.src; world.src = src; tn = new('ShaderNodeMix', 'tint'); tn.data_type = 'RGBA'; tn.blend_type = 'MULTIPLY'; tn.inputs[0].default_value = 1; L(src, tn.inputs[6]); tn.inputs[7].default_value = (*st['sky'], 1); L(tn.outputs[2], bg.inputs[0]); bg.inputs[1].default_value = 1


def bloom(c, k=.045, n=6, mixk=.62):
    """то же свечение ярких мест, что во вьювере"""
    from scipy.ndimage import gaussian_filter, zoom
    L = []; s = c
    for _ in range(n): s = np.stack([gaussian_filter(s[..., i], 1.1) for i in range(3)], -1)[::2, ::2]; L.append(s)
    r = L[-1]
    for t in L[-2::-1]: up = np.stack([zoom(r[..., i], (t.shape[0] / r.shape[0], t.shape[1] / r.shape[1]), order=1) for i in range(3)], -1); r = t * (1 - mixk) + up * mixk
    up = np.stack([zoom(r[..., i], (c.shape[0] / r.shape[0], c.shape[1] / r.shape[1]), order=1) for i in range(3)], -1); return c * (1 - k) + up * k


os.makedirs(a.out, exist_ok=True); IX = a.out + '/index.json'; V = {v['id']: v for v in D['views']}
for i, c in enumerate(a.cam): *n, room = c.split(','); n = [float(x) for x in n]; V[f'cam{i}'] = {'id': f'cam{i}', 'pos': n[:3], 'look': n[3:6], 'fov': n[6], 'room': room}
ids = [*V] if a.views == 'all' else [v for v in a.views.split(',') if v] + [f'cam{i}' for i in range(len(a.cam))]; ids = list(dict.fromkeys(ids))
for key in a.sets.split(','):
    s = SETS[key]; st = ST[key]['st']
    if not a.grade:
        bpy.ops.wm.open_mainfile(filepath=os.environ.get('SCENE', ROOT + '/build/scene.blend')); world.__dict__.clear(); sc = bpy.context.scene; cycles(a.spp, 12, a.thr); sc.cycles.sample_clamp_indirect = 0; setup(s['groups'], s['hour'], 1, DARK); world(st, ST[key]['out'], key)
        if os.environ.get('THREADS'): sc.render.threads_mode = 'FIXED'; sc.render.threads = int(os.environ['THREADS'])
        sun = bpy.data.objects['sun']; col = st['col']; sun.hide_render = col[0] <= 0; sun.data.energy = col[0]; sun.data.color = [x / max(col[0], 1e-6) for x in col]
        if col[0] > 0 and 'sun' in s['groups']: sunspots.place(keep=True)
        seal.seal(sc); sc.render.image_settings.file_format = 'OPEN_EXR'; sc.render.image_settings.color_depth = '16'; cam = bpy.data.objects.new('still', bpy.data.cameras.new('still')); sc.collection.objects.link(cam); cam.data.sensor_fit = 'HORIZONTAL'; cam.data.clip_start = .03; sc.camera = cam
    for v in ids:
        t = time.time(); f = f'{ROOT}/build/still.{v}.{key}.exr'
        if not a.grade: level(cam, V[v]); sc.render.resolution_x, sc.render.resolution_y = frame(V[v], a.w, a.h); sc.render.filepath = f; bpy.ops.render.render(write_still=True)
        elif not os.path.exists(f): continue
        im = bpy.data.images.load(f); c = grade.read(im); bpy.data.images.remove(im); ad = ST[key]['rooms'][V[v]['room']]
        out = Image.fromarray((grade.grade(bloom(c), math.log2(ad['exp']), ad['wb']) * 255 + .5).astype('uint8')); n = f'{v}.{key}'; out.save(f'{a.out}/{n}.webp', quality=88, method=6); out.resize((400, round(400 * out.height / out.width)), Image.LANCZOS).save(f'{a.out}/{n}.s.webp', quality=80, method=6)
        if not v.startswith('cam'):
            J = json.load(open(IX)) if os.path.exists(IX) else {}; J.setdefault(v, {})[key] = {'file': n + '.webp', 'thumb': n + '.s.webp', 'hour': s['hour'], 'lamps': s['lamps']}; json.dump(J, open(IX, 'w'), ensure_ascii=False)
        print('STILL', n, f'{time.time() - t:.0f} с', flush=True)
