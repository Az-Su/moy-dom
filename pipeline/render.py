"""Кадры Cycles по ракурсам.  python pipeline/render.py OUT W H SPP LIGHTSET view[,view]   LIGHTSET: day|evening|night|flat"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, math, time, json
from mathutils import Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


SITE = json.load(open(ROOT + '/data/apartment.json'))['site']
GROUP = {k: v['group'] for k, v in json.load(open(ROOT + '/data/materials.json')).items() if 'emit' in v}      # к какой группе ламп относится светящийся материал


def sun_dir(hour, decl=SITE.get('decl', 0), lat=SITE['lat']):
    h = math.radians((hour - 12) * 15); d, l = math.radians(decl), math.radians(lat); alt = math.asin(math.sin(l) * math.sin(d) + math.cos(l) * math.cos(d) * math.cos(h))
    az = math.atan2(math.sin(h), math.cos(h) * math.sin(l) - math.tan(d) * math.cos(l)) + math.pi      # от севера по часовой
    return alt, az


def plan_dir(alt, az): a = az - math.radians(SITE['north']); return Vector((math.sin(a) * math.cos(alt), math.cos(a) * math.cos(alt), math.sin(alt)))      # north — азимут оси y плана


SUN = 620        # Вт/м²: чуть мягче настоящего, как лёгкая дымка


def OFF():
    m = bpy.data.materials.get('emit.off')
    if not m: m = bpy.data.materials.new('emit.off'); m.use_nodes = True; m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.8, .78, .74, 1)
    return m


def level(cam, v, H=None):
    """камера смотрит горизонтально, наклон заменён сдвигом объектива: вертикали остаются вертикальными. shift — доля высоты кадра, вверх плюс, aspect — ширина к высоте"""
    p, l = [Vector([x * .001 for x in v[k]]) for k in ('pos', 'look')]; d = l - p; h = math.hypot(d.x, d.y); f = math.radians(v['fov'])
    cam.location = p; cam.rotation_euler = Vector((d.x, d.y, 0)).to_track_quat('-Z', 'Y').to_euler(); cam.data.angle = f; cam.data.shift_y = (d.z / h) / (2 * math.tan(f / 2)) + v.get('shift', 0) / v.get('aspect', 1.6); cam.data.clip_start = v.get('clip', 30) * .001


def frame(v, w, h):
    """размер кадра под форму ракурса при том же числе пикселей"""
    a = v.get('aspect') or w / h; q = math.sqrt(w * h * a); return round(q / 2) * 2, round(q / a / 2) * 2


def setup(groups, hour=None, sky=1, rooms=()):
    """groups — включённые группы света; rooms — комнаты без окон, где общий свет и подсветка горят и днём.
    Лампы прихожей — отдельная группа hall: её свет падает в соседние комнаты через проёмы."""
    sc = bpy.context.scene

    def lit(g, room): return ('hall' if room == 'hall' and g == 'general' else g) in groups or room in rooms and g in ('general', 'led')
    for o in sc.objects:
        if o.type == 'LIGHT' and 'group' in o: g = o['group']; o.hide_render = not ('sky' in groups if g == 'portal' else 'sun' in groups if g == 'sun' else lit(g, o.get('room')))
        if o.get('kind') == 'emit':          # потухшая лампа — просто белый плафон
            for sl in o.material_slots:
                if sl.material.name.startswith('emit.') and sl.material.name != 'emit.off' and not lit(GROUP[sl.material.name], o['room']): sl.material = OFF()
    sc.world.node_tree.nodes['Background'].inputs[1].default_value = sky if 'sky' in groups else 0
    if hour is not None:
        alt, az = sun_dir(hour); d = plan_dir(alt, az); s = bpy.data.objects['sun']; s.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
        air = 1 / max(math.sin(alt), .05); s.data.energy = SUN * .72 ** (air ** .678); s.data.color = (1, .72 ** (air * .28), .5 ** (air * .28))
        t = [n for n in sc.world.node_tree.nodes if n.type == 'TEX_SKY'][0]; t.sun_elevation = alt; t.sun_rotation = az - math.radians(SITE['north'])


def cycles(spp, bounces=8, thr=.02):
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; c = sc.cycles; c.device = 'CPU'; c.samples = spp; c.use_adaptive_sampling = True; c.adaptive_threshold = thr; c.use_denoising = True; c.denoiser = 'OPENIMAGEDENOISE'; c.max_bounces = bounces; c.diffuse_bounces = bounces; c.glossy_bounces = 4; c.transparent_max_bounces = 12; c.sample_clamp_indirect = 6; c.caustics_reflective = False; c.caustics_refractive = False; c.use_light_tree = True; c.blur_glossy = 1
    sc.render.use_persistent_data = True


SETS = {   # свет: группы, час, яркость неба, комнаты со светом, экспозиция, баланс белого
    'day': (('sky', 'sun'), SITE.get('day', 13.4), 1, ('hall', 'bath1', 'bath2'), -1.15, (.90, 1, 1.20)),
    'evening': (('sky', 'led', 'decor'), 19, .012, ('hall', 'bath1', 'bath2'), 1.2, (.56, 1, 2.3)),
    'night': (('general', 'hall', 'led', 'decor'), None, 0, (), .2, (.56, 1, 2.3)),
}

if __name__ == '__main__':
    out, W, H, spp, ls, views = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6]
    bpy.ops.wm.open_mainfile(filepath=ROOT + '/build/scene.blend'); sc = bpy.context.scene; cycles(spp)
    if os.environ.get('THREADS'): sc.render.threads_mode = 'FIXED'; sc.render.threads = int(os.environ['THREADS'])
    groups, hour, sky, rooms, ev, wb = SETS[ls]; setup(groups, hour, sky, rooms); V = {v['id']: v for v in json.load(open(ROOT + '/data/apartment.json'))['views']}
    sc.render.resolution_x, sc.render.resolution_y = W, H; sc.render.image_settings.file_format = 'OPEN_EXR'; sc.render.image_settings.color_depth = '16'
    import grade
    for v in views.split(','):
        t = time.time(); cam = bpy.data.objects['view.' + v]; level(cam, V[v]); sc.camera = cam; sc.render.resolution_x, sc.render.resolution_y = frame(V[v], W, H); f = f'{out}/{ls}_{v}'; sc.render.filepath = f + '.exr'; bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(f + '.exr'); grade.save(grade.read(im), f + '.jpg', ev + float(os.environ.get('EV', 0)), wb); bpy.data.images.remove(im); print('RENDER', v, f'{time.time() - t:.1f} с', flush=True)
