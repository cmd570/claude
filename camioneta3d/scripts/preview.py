"""preview.py - vistas rapidas para revisar formas (arcilla, cebra) y hojas de contacto."""
import bpy
import math
import numpy as np
from mathutils import Vector
import bl


def world_clay(sc, strength=1.0):
    w = bpy.data.worlds.new('W_clay')
    sc.world = w
    nt = w.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.45
    ramp.color_ramp.elements[0].color = (0.10, 0.10, 0.11, 1)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.95, 0.95, 0.97, 1)
    mp = nt.nodes.new('ShaderNodeMapRange')
    mp.inputs['From Min'].default_value = -1
    mp.inputs['From Max'].default_value = 1
    bg = nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Strength'].default_value = strength
    out = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['Z'], mp.inputs['Value'])
    nt.links.new(mp.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs['Color'])
    nt.links.new(bg.outputs[0], out.inputs[0])
    return w


def world_zebra(sc, freq=40, axis='Z'):
    w = bpy.data.worlds.new('W_zebra')
    sc.world = w
    nt = w.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    m = nt.nodes.new('ShaderNodeMath'); m.operation = 'MULTIPLY'; m.inputs[1].default_value = freq
    sn = nt.nodes.new('ShaderNodeMath'); sn.operation = 'SINE'
    gt = nt.nodes.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = 0
    bg = nt.nodes.new('ShaderNodeBackground')
    out = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs[axis], m.inputs[0])
    nt.links.new(m.outputs[0], sn.inputs[0])
    nt.links.new(sn.outputs[0], gt.inputs[0])
    nt.links.new(gt.outputs[0], bg.inputs['Color'])
    nt.links.new(bg.outputs[0], out.inputs[0])
    return w


def area(name, loc, target, size, power, color=(1, 1, 1), shape='RECTANGLE', size_y=None):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = power
    ld.shape = shape
    ld.size = size
    if size_y is not None:
        ld.size_y = size_y
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    bl.look_at(ob, target)
    return ob


def ground(size=40, color=(0.6, 0.6, 0.6), rough=0.6, name='Piso'):
    V = np.array([[-size, -size, 0], [size, -size, 0], [size, size, 0], [-size, size, 0]])
    m = bl.new_mat(name + '_mat')
    b = bl.principled(m)
    bl.setp(b, base=color, rough=rough)
    return bl.obj_from_arrays(name, V, [[0, 1, 2, 3]], m)


def clay_mat():
    m = bl.new_mat('Arcilla')
    b = bl.principled(m)
    bl.setp(b, base=(0.55, 0.55, 0.57), rough=0.35, coat=0.6, coat_rough=0.08)
    return m


def zebra_mat():
    m = bl.new_mat('Cebra')
    b = bl.principled(m)
    bl.setp(b, base=(0.92, 0.92, 0.92), metal=1.0, rough=0.0)
    return m


VIEWS = {
    # nombre: (posicion camara, objetivo, lente)
    'frente34': ((7.2, 4.6, 1.25), (0.2, 0.0, 0.95), 50),
    'frontal': ((9.5, 0.0, 1.05), (0.0, 0.0, 1.0), 70),
    'perfil': ((0.0, 11.0, 1.05), (-0.15, 0.0, 1.0), 50),
    'trasera34': ((-7.0, 4.6, 1.5), (-0.3, 0.0, 0.95), 50),
    'arriba': ((0.0, 0.0, 14.0), (0.0, 0.0, 0.0), 50),
    'trasera': ((-10.0, 0.0, 1.2), (0.0, 0.0, 1.0), 70),
    'ref': ((7.6, 0.9, 0.62), (0.0, -0.10, 1.05), 40),
    'arco': ((4.4, 3.3, 0.62), (1.85, 0.95, 0.78), 55),
    'cola': ((-4.9, 2.7, 1.35), (-3.0, 0.90, 1.12), 65),
    'cabina': ((4.6, 1.3, 2.45), (0.6, 0.15, 1.30), 50),
    'bajo': ((-5.6, 3.4, 0.42), (-1.4, 0.0, 0.52), 40),
    'lado': ((0.2, 6.2, 0.38), (0.0, 0.0, 0.62), 32),
    'espejo': ((2.6, 2.6, 1.75), (1.10, 1.10, 1.52), 60),
}


def render_views(sc, views, out_prefix, res=(800, 500), samples=24):
    bl.cycles(sc, samples=samples, res=res)
    paths = []
    for name in views:
        loc, tgt, lens = VIEWS[name] if isinstance(name, str) else name
        cam = bl.camera('Cam_' + str(name), loc, tgt, lens=lens)
        if name == 'arriba':
            cam.rotation_euler = (0, 0, math.pi / 2)
        p = '%s_%s.png' % (out_prefix, name)
        bl.render_to(sc, p, cam)
        paths.append(p)
    return paths


def contact_sheet(paths, out, cols=2, label=True):
    from PIL import Image, ImageDraw
    ims = [Image.open(p).convert('RGB') for p in paths]
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * w + (cols + 1) * 6, rows * h + (rows + 1) * 6), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for k, im in enumerate(ims):
        r, c = divmod(k, cols)
        x, y = 6 + c * (w + 6), 6 + r * (h + 6)
        sheet.paste(im, (x, y))
        if label:
            d.text((x + 8, y + 6), paths[k].split('_')[-1].replace('.png', ''), fill=(255, 40, 40))
    sheet.save(out)
    return out
