"""Готовит покупные модели: упрощает сетку, ужимает текстуры, складывает в build/.
    python pipeline/prep_models.py LIB_DIR key:tris:tex [...]     key = abo:ID | ph:name
Модели — недоверенные данные: читаем только геометрию и картинки, скриптов в GLB нет."""
import bpy, bmesh, sys, os, json, math
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = ROOT + '/build'
os.makedirs(OUT + '/models', exist_ok=True); os.makedirs(OUT + '/tex', exist_ok=True)


def pil(im):
    w, h = im.size; a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h, w, 4)[::-1]
    return Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype('uint8'), 'RGBA')


def follow(sock):
    """найти картинку, питающую вход"""
    if not sock.is_linked: return None, None
    n = sock.links[0].from_node; ch = sock.links[0].from_socket.name
    if n.type == 'TEX_IMAGE': return n.image, ch
    for i in n.inputs:
        r, c = follow(i)
        if r: return r, ch if n.type in ('SEPARATE_COLOR', 'SEPRGB') else c
    return None, None


def prep(lib, key, tris, tex):
    kind, name = key.split(':'); path = f'{lib}/abo/{name}.glb' if kind == 'abo' else f'{lib}/models_ph/{name}.glb'; k = f'{kind}.{name}'
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=path)
    obs = [o for o in bpy.context.scene.objects if o.type == 'MESH']; dg = bpy.context.evaluated_depsgraph_get()
    total = 0
    for o in obs: o.data.calc_loop_triangles(); total += len(o.data.loop_triangles)
    V, F, U, MI, mats = [], [], [], [], []; base = 0
    for o in obs:
        if total > tris:
            d = o.modifiers.new('d', 'DECIMATE'); d.ratio = tris / total; d.use_collapse_triangulate = True
        dg.update(); me = o.evaluated_get(dg).to_mesh(); me.calc_loop_triangles(); mw = np.array(o.matrix_world)
        v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        n = len(me.loop_triangles); t = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get('vertices', t); lp = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get('loops', lp); mi = np.empty(n, np.int32); me.loop_triangles.foreach_get('material_index', mi)
        uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[0].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)[lp]
        sl = []
        for s in o.material_slots:
            if s.material not in mats: mats.append(s.material)
            sl.append(mats.index(s.material))
        V.append(v); F.append(t.reshape(-1, 3) + base); U.append(uv.reshape(-1, 3, 2)); MI.append(np.array(sl or [0])[mi]); base += len(v)
    info = []
    for i, mt in enumerate(mats):
        p = [n for n in mt.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]; e = {'name': mt.name}; b = f'{OUT}/tex/{k}.{i}'
        im, _ = follow(p.inputs['Base Color'])
        if im:
            c = pil(im); c.thumbnail((tex, tex), Image.LANCZOS); al = np.asarray(c)[..., 3]; e['alpha'] = bool((al < 200).mean() > .02) and mt.name != ''
            (c if e['alpha'] else c.convert('RGB')).save(b + '.color.png'); e['color'] = True
        else: e['rgb'] = list(p.inputs['Base Color'].default_value)[:3]
        im, _ = follow(p.inputs['Normal'])
        if im: c = pil(im).convert('RGB'); c.thumbnail((tex, tex), Image.LANCZOS); c.save(b + '.normal.png'); e['normal'] = True
        im, _ = follow(p.inputs['Roughness'])
        if im:
            c = pil(im).convert('RGB'); c.thumbnail((tex, tex), Image.LANCZOS); a = np.asarray(c); Image.fromarray(a[..., 1]).save(b + '.rough.png'); e['rough'] = True
            if a[..., 2].std() > 6: Image.fromarray(a[..., 2]).save(b + '.metal.png'); e['metal'] = True
            else: e['metalness'] = float(a[..., 2].mean() / 255)
        else: e['roughness'] = p.inputs['Roughness'].default_value; e['metalness'] = p.inputs['Metallic'].default_value
        info.append(e)
    V = np.concatenate(V); F = np.concatenate(F); U = np.concatenate(U); MI = np.concatenate(MI)
    # занимает ли развёртка каждый тексел один раз (годится ли она под карту света)
    from PIL import ImageDraw
    N = 512; cnt = np.zeros((N, N), np.int32); uu = U - np.floor(U.reshape(-1, 2).min(0))
    for tr in uu[:: max(1, len(uu) // 9000)]:
        q = tr * N; x0, y0 = np.floor(q.min(0)).astype(int); x1, y1 = np.ceil(q.max(0)).astype(int) + 1
        if x1 - x0 > N or y1 - y0 > N or x0 >= N or y0 >= N or x1 <= 0 or y1 <= 0: continue
        im = Image.new('1', (x1 - x0, y1 - y0)); ImageDraw.Draw(im).polygon([(a - x0, b - y0) for a, b in q], fill=1); a = np.asarray(im)
        xs = slice(max(x0, 0), min(x1, N)); ys = slice(max(y0, 0), min(y1, N)); cnt[ys, xs] += a[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    over = float((cnt > 2).sum() / max(1, (cnt > 0).sum()))
    np.savez_compressed(f'{OUT}/models/{k}.npz', v=V, f=F, uv=U, mi=MI)
    json.dump({'mats': info, 'overlap': over, 'range': [uu.reshape(-1, 2).min(0).tolist(), uu.reshape(-1, 2).max(0).tolist()], 'size': (V.max(0) - V.min(0)).tolist()}, open(f'{OUT}/models/{k}.json', 'w'), indent=1)
    print('PREP', k, len(F), 'tris', len(mats), 'mats', 'overlap %.2f' % over, 'uv', np.round(uu.reshape(-1, 2).max(0), 2), [m['name'] for m in info], flush=True)


for a in sys.argv[2:]:
    k = a.split(':'); prep(sys.argv[1], ':'.join(k[:2]), int(k[2]), int(k[3]))
