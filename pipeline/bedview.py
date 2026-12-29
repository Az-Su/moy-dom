"""быстрый взгляд на постель"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, math
from mathutils import Vector
import kit; from kit import Obj
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; B = np.load(kit.ROOT + '/build/bedding.npz')
for n, m in (('mattress', 'fabric.cotton'), ('duvet', 'fabric.cotton'), ('pillows', 'fabric.cotton'), ('throw', 'fabric.throw')):
    o = Obj(n, '', n); o.mesh(B[n + '_v'].tolist(), B[n + '_f'].tolist(), m, uvs=B[n + '_uv'].tolist())
f = Obj('f', '', 'f'); f.box((-.93, -.02, -.24), (.93, 2.03, 0), 'fabric.head', .02, 3); f.box((-1.6, -.08, -.3), (1.6, -.02, .9), 'fabric.head', .02, 3); f.quad([(-4, -1, -.3), (4, -1, -.3), (4, 5, -.3), (-4, 5, -.3)], 'oak_plank')
for o in Obj.all: o.done()
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.8, .85, 1, 1); w.node_tree.nodes['Background'].inputs[1].default_value = .5
s = bpy.data.lights.new('s', 'AREA'); s.energy = 260; s.size = 2; so = bpy.data.objects.new('s', s); so.location = (3.2, 1.2, 1.8); so.rotation_euler = (Vector((-3, 0, -1.6))).to_track_quat('-Z', 'Y').to_euler(); sc.collection.objects.link(so)
c = bpy.data.cameras.new('c'); c.lens = 32; co = bpy.data.objects.new('c', c); co.location = (-2.0, 3.5, 1.35); co.rotation_euler = (Vector((0, .75, .1)) - co.location).to_track_quat('-Z', 'Y').to_euler(); sc.collection.objects.link(co); sc.camera = co
sc.render.engine = 'CYCLES'; sc.cycles.samples = 48; sc.cycles.use_denoising = True; sc.render.resolution_x = 1000; sc.render.resolution_y = 640; sc.view_settings.view_transform = 'AgX'; sc.render.image_settings.file_format = 'JPEG'; sc.render.filepath = sys.argv[1]; bpy.ops.render.render(write_still=True)
