"""Arma la carroceria (primera pasada) para revisar proporciones."""
import sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import bl, geo
from geo import MeshData, lathe, grid_faces, grid_normals, orient_grid_faces
from dims import *
import body_front as bf
import body_cab as bc
import body_bed as bb
import front_end as fe

T0 = time.time()


def log(*a):
    print('[%6.1f s]' % (time.time() - T0), *a, flush=True)


def simple_wheel(md, x, y, mat_tire, mat_rim):
    # perfil del neumatico (radio, ancho)
    w = TIRE_W / 2
    prof = [(RIM_D / 2 + 0.010, -0.110), (0.28, -0.150), (0.36, -0.152), (0.405, -0.140),
            (TIRE_R, -0.115), (TIRE_R, 0.115), (0.405, 0.140), (0.36, 0.152), (0.28, 0.150),
            (RIM_D / 2 + 0.010, 0.110)]
    prof = geo.resample_polyline(geo.round_polygon(np.array(prof), [0, 0.06, 0.04, 0.03, 0.03, 0.03, 0.03,
                                                                    0.04, 0.06, 0], 6, closed=False), 60)
    V = lathe(prof, 160, axis='y')
    V = V + np.array([x, y, WHEEL_Z])
    N = grid_normals(V, closed_a=True)
    c = np.array([x, y, WHEEL_Z])
    if np.sum(N * (V - c)) < 0:
        N = -N
    F = grid_faces(V.shape[0], V.shape[1], closed_a=True)
    F = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, N.reshape(-1, 3), mat_tire)
    # disco de llanta
    s = np.sign(y)
    prof = [(0.0, 0.0), (RIM_D / 2 + 0.012, 0.0)]
    V = lathe(np.array([(r, 0.0) for r in np.linspace(0, RIM_D / 2 + 0.012, 12)]), 96, axis='y')
    V = V + np.array([x, y + s * 0.06, WHEEL_Z])
    F = grid_faces(V.shape[0], V.shape[1], closed_a=True)
    md.add(V.reshape(-1, 3), F, None, mat_rim)


def build(out_blend=None):
    sc = bl.reset_scene()
    import preview
    clay = preview.clay_mat()
    dark = bl.new_mat('Negro')
    bl.setp(bl.principled(dark), base=(0.02, 0.02, 0.022), rough=0.4)
    glass = bl.new_mat('Vidrio')
    bl.setp(bl.principled(glass), base=(0.05, 0.06, 0.06), rough=0.02, metal=0.0)
    mats = [clay, dark, glass]
    PAINT, BLACK, GLASS = 0, 1, 2
    body = MeshData()
    blk = MeshData()
    gls = MeshData()

    left = MeshData()
    Mf = bf.fender_master()
    bf.fender(left, Mf, PAINT, PAINT)
    log('guardabarros')
    Mh = bf.hood_master()
    bf.hood(body, Mh, PAINT)
    log('capot')
    Mc = bc.cab_side_master()
    bc.doors_lower(left, Mc, PAINT)
    log('puertas')
    Mg = bc.greenhouse_master()
    bc.greenhouse(body, blk, gls, Mg, {'paint': PAINT, 'black': BLACK, 'glass': GLASS})
    log('invernadero')
    bc.roof(body, Mg, PAINT)
    bc.windshield(gls, blk, GLASS, BLACK)
    bc.a_pillars(body, Mg, PAINT)
    bc.cab_back(body, PAINT, gls, GLASS)
    log('techo, parabrisas, pilares')
    Mb = bb.bed_master()
    bb.bed_side(left, Mb, PAINT)
    bb.bed_inner(blk, BLACK)
    bb.tailgate(body, PAINT)
    log('caja')
    import face
    face.face_panel(body, PAINT)
    face.grille_frame(blk, BLACK)
    face.grille_back(blk, BLACK)
    face.vent_back(blk, BLACK)
    for s in (1, -1):
        face.headlight_shell(gls, blk, GLASS, BLACK, s)
    face.front_bumper(blk, BLACK)
    face.skid_plate(body, PAINT)
    fe.rear_bumper(blk, BLACK)
    log('frente')
    # paneles laterales: el lado derecho es el espejo del izquierdo
    body.merge(left)
    body.merge(left.transformed(np.diag([1.0, -1.0, 1.0, 1.0])))
    ob_body = bl.obj_from_md('Carroceria', body, mats)
    ob_blk = bl.obj_from_md('Negros', blk, mats)
    ob_gls = bl.obj_from_md('Vidrios', gls, mats)
    whl = MeshData()
    for (x, tr) in ((XF, TRACK_F), (XR, TRACK_R)):
        for s in (1, -1):
            simple_wheel(whl, x, s * tr / 2, BLACK, PAINT)
    bl.obj_from_md('Ruedas', whl, mats)
    log('objetos')
    return sc


if __name__ == '__main__':
    sc = build()
    import preview
    # espejar los paneles laterales que se hicieron solo a la izquierda
    for name in ('Carroceria',):
        pass
    mode = sys.argv[1] if len(sys.argv) > 1 else 'clay'
    if mode == 'zebra':
        for m in bpy.data.materials:
            if m.name == 'Arcilla':
                bl.setp(bl.principled(m), metal=1.0, rough=0.0, base=(0.9, 0.9, 0.9), coat=0.0)
        preview.world_zebra(sc, 50)
    else:
        preview.world_clay(sc, 1.0)
        preview.ground()
        preview.area('Key', (4, 5, 7), (0, 0, 1), 6, 2500)
        preview.area('Fill', (-6, -4, 4), (0, 0, 1), 6, 900)
    views = sys.argv[2].split(',') if len(sys.argv) > 2 else ['frente34', 'perfil', 'frontal', 'trasera34']
    paths = preview.render_views(sc, views, '/home/claude/out/body_' + mode, res=(800, 500), samples=16)
    preview.contact_sheet(paths, '/home/claude/out/body_%s_sheet.png' % mode, cols=2)
    log('render')
