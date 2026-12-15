"""export_glb.py - exporta la camioneta a glTF binario (.glb) para visores 3D, web o motores.

Uso:  python export_glb.py <auto.blend> <salida.glb> [--sin-draco]

glTF solo entiende materiales PBR simples (Principled BSDF). Los vidrios de una cara
(mezcla transparente + reflejo con Fresnel) se convierten en vidrio PBR con transparencia;
la pintura conserva color, metalizado, rugosidad y barniz (clearcoat). Las escamas y la
textura de los plasticos (nodos procedurales) no viajan en glTF.
Con Draco (por omision) el archivo pesa ~8-10 veces menos; casi todos los visores web lo leen."""
import sys
import os
import bpy

GLASS = {   # material -> (color, alfa)
    'Vidrio': ((0.80, 0.86, 0.84), 0.30),
    'Vidrio privacidad': ((0.10, 0.11, 0.11), 0.78),
    'Cristal faro': ((0.96, 0.97, 0.97), 0.18),
    'Lente proyector': ((0.90, 0.93, 0.95), 0.20),
    'Mica roja foco': ((0.62, 0.035, 0.030), 0.70),
    'Vidrio arcilla': ((0.25, 0.27, 0.27), 0.50),
}


def surface_node(m):
    nt = m.node_tree
    if nt is None:
        return None
    out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
    if out is None or not out.inputs['Surface'].links:
        return None
    return out.inputs['Surface'].links[0].from_node


def to_pbr_glass(m, color, alpha):
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    b.inputs['Base Color'].default_value = tuple(color) + (1.0,)
    b.inputs['Roughness'].default_value = 0.02
    b.inputs['Metallic'].default_value = 0.0
    b.inputs['Alpha'].default_value = alpha
    nt.links.new(b.outputs[0], out.inputs['Surface'])
    try:
        m.surface_render_method = 'BLENDED'
    except (AttributeError, TypeError):
        pass


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    blend, out = argv[0], argv[1]
    draco = '--sin-draco' not in argv
    bpy.ops.wm.open_mainfile(filepath=blend)
    for m in bpy.data.materials:
        s = surface_node(m)
        if m.name in GLASS:
            to_pbr_glass(m, *GLASS[m.name])
        elif s is not None and s.type != 'BSDF_PRINCIPLED':
            print('aviso: material sin Principled BSDF:', m.name)
    # solo la camioneta (si el .blend trae estudio, se deja fuera)
    for ob in bpy.data.objects:
        ob.select_set(False)
    col = bpy.data.collections.get('Camioneta')
    objs = list(col.all_objects) if col else [o for o in bpy.data.objects if o.type == 'MESH']
    for ob in objs:
        ob.hide_set(False)
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    kw = dict(filepath=out, export_format='GLB', use_selection=True, export_apply=False,
              export_yup=True, export_texcoords=False, export_normals=True,
              export_materials='EXPORT', export_cameras=False, export_lights=False)
    if draco:
        kw.update(export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
                  export_draco_position_quantization=16, export_draco_normal_quantization=12)
    bpy.ops.export_scene.gltf(**kw)
    print('guardado %s (%.1f MB)' % (out, os.path.getsize(out) / 1e6))


if __name__ == '__main__':
    main()
