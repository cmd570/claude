"""bl.py - utilidades de Blender (bpy) para crear mallas, materiales y renders."""
import bpy
import numpy as np
import math
from mathutils import Vector, Matrix

from geo import MeshData


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    return sc


def collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def mesh_from_arrays(name, V, F, N=None, mat_idx=None):
    V = np.asarray(V, np.float32).reshape(-1, 3)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set('co', V.ravel())
    if len(F):
        sizes = np.fromiter((len(f) for f in F), np.int32, len(F))
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32)
        loops = np.fromiter((i for f in F for i in f), np.int32, int(sizes.sum()))
        me.loops.add(len(loops))
        me.loops.foreach_set('vertex_index', loops)
        me.polygons.add(len(F))
        me.polygons.foreach_set('loop_start', starts)
        if mat_idx is not None:
            me.polygons.foreach_set('material_index', np.asarray(mat_idx, np.int32))
    me.update(calc_edges=True)
    me.validate(clean_customdata=False)
    if len(F):
        me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    if N is not None and len(F):
        N = np.asarray(N, float).reshape(-1, 3)
        N = np.where(np.isfinite(N), N, 0.0)
        if len(N) == len(me.vertices):
            me.normals_split_custom_set_from_vertices([tuple(n) for n in N])
    me.update()
    return me


def obj_from_md(name, md, mats, coll=None, parent=None):
    """md: MeshData; mats: lista de materiales (indice = md.mat)."""
    V, F, N, mi = md.arrays()
    me = mesh_from_arrays(name, V, F, N, mi)
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def obj_from_arrays(name, V, F, mat, coll=None, N=None, smooth=True):
    me = mesh_from_arrays(name, V, F, N)
    if mat is not None:
        me.materials.append(mat)
    if not smooth:
        me.polygons.foreach_set('use_smooth', np.zeros(len(me.polygons), bool))
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


def mirror_y(ob, name=None, coll=None):
    """Copia espejada en Y (aplicada en los datos, normales incluidas)."""
    me = ob.data.copy()
    me.transform(Matrix.Scale(-1, 4, (0, 1, 0)))
    me.flip_normals()
    o2 = bpy.data.objects.new(name or (ob.name + '_R'), me)
    for c in (ob.users_collection if coll is None else [coll]):
        c.objects.link(o2)
    o2.parent = ob.parent
    return o2


def look_at(ob, target, roll=0.0):
    d = Vector(target) - ob.location
    q = d.to_track_quat('-Z', 'Y')
    ob.rotation_euler = q.to_euler()
    if roll:
        ob.rotation_euler.rotate_axis('Z', roll)


def camera(name, loc, target, lens=50, sensor=36.0, coll=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = sensor
    cd.clip_start = 0.05
    cd.clip_end = 500
    ob = bpy.data.objects.new(name, cd)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = loc
    look_at(ob, target)
    return ob


def cycles(sc, samples=64, res=(1080, 1350), denoise=True, threads=0):
    sc.render.engine = 'CYCLES'
    cy = sc.cycles
    cy.device = 'CPU'
    cy.samples = samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.01
    cy.use_denoising = denoise
    try:
        cy.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    cy.max_bounces = 12
    cy.glossy_bounces = 6
    cy.transmission_bounces = 12
    cy.transparent_max_bounces = 16
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.blur_glossy = 0.5
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    if threads:
        sc.render.threads_mode = 'FIXED'
        sc.render.threads = threads
    sc.render.use_persistent_data = False


def render_to(sc, path, cam=None):
    if cam is not None:
        sc.camera = cam
    sc.render.filepath = path
    sc.render.image_settings.file_format = 'PNG'
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# nodos
# ---------------------------------------------------------------------------
def new_mat(name):
    m = bpy.data.materials.get(name)
    if m is not None:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m


def principled(m):
    return next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def setp(bsdf, **kw):
    alias = {
        'base': 'Base Color', 'metal': 'Metallic', 'rough': 'Roughness', 'ior': 'IOR',
        'alpha': 'Alpha', 'coat': 'Coat Weight', 'coat_rough': 'Coat Roughness',
        'coat_ior': 'Coat IOR', 'spec': 'Specular IOR Level', 'trans': 'Transmission Weight',
        'emit': 'Emission Color', 'emit_s': 'Emission Strength', 'sheen': 'Sheen Weight',
        'sheen_rough': 'Sheen Roughness', 'aniso': 'Anisotropic', 'aniso_rot': 'Anisotropic Rotation',
        'sss': 'Subsurface Weight', 'coat_tint': 'Coat Tint', 'thin_film': 'Thin Film Thickness',
    }
    for k, v in kw.items():
        key = alias.get(k, k)
        inp = bsdf.inputs[key]
        if isinstance(v, (tuple, list)) and len(v) == 3:
            v = (v[0], v[1], v[2], 1.0)
        inp.default_value = v


def srgb(h):
    """'#RRGGBB' -> color lineal (r,g,b)."""
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c)
