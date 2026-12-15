"""build_truck.py - arma la camioneta completa (carroceria, frente, detalles, ruedas).

Uso:  python build_truck.py <salida.blend|-> [--clay] [--lights 0..1] [--preview vistas]"""
import sys, os, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import bl, geo
from geo import MeshData
from dims import *
import body_front as bf
import body_cab as bc
import body_bed as bb
import front_end as fe
import face
import details_front as dfr
import wheels
import materials as mt
import flares
import details_body as dbd
import details_rear as drr
import chassis
import interior
import accessories as acc

T0 = time.time()


def log(*a):
    print('[%6.1f s]' % (time.time() - T0), *a, flush=True)


def remap(md, pred, new_mat, old_mats=None):
    """Cambia el material de las caras cuyo centroide cumple pred(c)."""
    V, F, N, mi = md.arrays()
    for k, f in enumerate(F):
        if old_mats is not None and md.mat[k] not in old_mats:
            continue
        c = V[f].mean(0)
        if pred(c):
            md.mat[k] = new_mat


def mirror(md):
    return md.transformed(np.diag([1.0, -1.0, 1.0, 1.0]))


def build(clay=False, lights=0.0, paint_color=None, text='TECHNICAL'):
    sc = bl.reset_scene()
    mats, R = mt.build_all(lights_on=lights, paint_color=paint_color, clay=clay)
    col = bl.collection('Camioneta')
    body, blk, gls, lamps, det, chas = (MeshData() for _ in range(6))
    left = MeshData()
    # --- carroceria ---
    Mf = bf.fender_master()
    bf.fender(left, Mf, R['paint'], R['paint'])
    Mh = bf.hood_master()
    bf.hood(body, Mh, R['paint'])
    Mc = bc.cab_side_master()
    bc.doors_lower(left, Mc, R['paint'])
    Mg = bc.greenhouse_master()
    bc.greenhouse(body, blk, gls, Mg, {'paint': R['paint'], 'black': R['black_gloss'], 'glass': R['glass']})
    bc.roof(body, Mg, R['paint'])
    bc.windshield(gls, blk, R['glass'], R['black'])
    bc.a_pillars(body, Mg, R['paint'])
    bc.cab_back(body, R['paint'], gls, R['glass_dark'])
    Mb = bb.bed_master()
    bb.bed_side(left, Mb, R['paint'])
    bb.bed_inner(blk, R['liner'])
    Mt = bb.tailgate(body, R['paint'])
    body.merge(left)
    body.merge(mirror(left))
    # vidrios traseros de privacidad
    remap(gls, lambda c: c[0] < X_BPILLAR - 0.02 and abs(c[1]) > 0.5, R['glass_dark'], [R['glass']])
    log('carroceria')
    # --- frente ---
    face.face_panel(body, R['paint'])
    face.grille_frame(blk, R['black_gloss'])
    region = face.grille_opening()
    region = region - 0.004 * face._outward2d(region)
    nh = dfr.hex_mesh(det, R['grille'], region)
    for s in (1, -1):
        v = face.vent_loop(s)
        v = v - 0.003 * face._outward2d(v)
        dfr.hex_mesh(det, R['grille'], v, depth_front=0.012, depth=0.016, cell=0.024, wall=0.0045)
    w = dfr.grille_letters(body, R['letters'], text=text)
    dfr.marker_lamps(lamps, R)
    face.grille_back(det, R['radiator'], depth=0.075)
    face.vent_back(det, R['radiator'], depth=0.045)
    for s in (1, -1):
        face.headlight_shell(gls, lamps, R['lens'], R['black'], s)
        dfr.headlight_internals(lamps, R, s)
        dfr.fog_lamp(lamps, R, s)
        dfr.tow_hook(det, R, s)
    face.front_bumper(blk, R['black'])
    face.skid_plate(det, R['alu'])
    dfr.skid_bolts(det, R)
    dfr.license_plate(det, R)
    fe.rear_bumper(blk, R['black'])
    drr.tailgate_cap(blk, R, Mt)
    log('frente (panal: %d celdas, letras %.2f m)' % (nh, w))
    # --- accesorios ---
    accs = MeshData()
    acc.winch(accs, R)
    acc.light_bar(accs, R)
    for s in (1, -1):
        acc.ditch_light(accs, R, s)
    acc.bed_rack(accs, R)
    acc.rack_cargo(accs, R)
    acc.mud_flaps(accs, R, text=text)
    log('accesorios')
    # --- costados, cola, chasis e interior ---
    flares.all_flares(blk, R)
    # espejos en su propio objeto: en el estudio se apaga su reflejo en la pintura (como lo haria un
    # retocador): en el hombro de la puerta dejaban una raya en "C" y un punto naranjo en el guardabarros
    esp = MeshData()
    for s in (1, -1):
        m = MeshData()
        dbd.mirror(m, R, 1)
        esp.merge(m if s > 0 else mirror(m))
    dbd.door_handles(det, R, Mc)
    dbd.running_boards(det, R)
    dbd.wipers(det, R)
    wt = drr.build_all(lamps, R, Mt, text)
    log('costados y cola (letras portalon %.2f m)' % wt)
    chassis.build_all(chas, R)
    log('chasis')
    inter = MeshData()
    interior.build_all(inter, R)
    log('interior')
    objs = {}
    for name, md in (('Carroceria', body), ('Negros', blk), ('Vidrios', gls), ('Luces', lamps),
                     ('Detalles', det), ('Espejos', esp), ('Chasis', chas), ('Interior', inter),
                     ('Accesorios', accs)):
        objs[name] = bl.obj_from_md(name, md, mats, coll=col)
    # --- ruedas ---
    wm = {k: R[k] for k in ('rim', 'lip', 'bolt', 'cap', 'rotor', 'hat', 'caliper', 'hub')}
    rng = np.random.default_rng(7)
    for (x, tr, nm) in ((XF, TRACK_F, 'Del'), (XR, TRACK_R, 'Tra')):
        for s, sn in ((1, 'Izq'), (-1, 'Der')):
            rot = float(rng.uniform(0, 2 * np.pi))
            md = MeshData()
            md.merge(wheels.tire_mesh(R['rubber'], rot))
            md.merge(wheels.wheel_mesh(wm, rot * 0.37))
            T = np.diag([1.0, float(s), 1.0, 1.0])
            T[:3, 3] = [x, s * tr / 2, WHEEL_Z]
            objs['Rueda' + nm + sn] = bl.obj_from_md('Rueda' + nm + sn, md.transformed(T), mats, coll=col)
    log('ruedas')
    return sc, objs, mats, R


def preview_render(sc, views, tag, res=(800, 500), samples=16):
    import preview
    preview.world_clay(sc, 1.0)
    preview.ground()
    preview.area('Key', (4, 5, 7), (0, 0, 1), 6, 2500)
    preview.area('Fill', (-6, -4, 4), (0, 0, 1), 6, 900)
    preview.area('Front', (9, -2, 2.5), (0, 0, 1), 4, 900)
    paths = preview.render_views(sc, views, '/home/claude/out/' + tag, res=res, samples=samples)
    preview.contact_sheet(paths, '/home/claude/out/%s_sheet.png' % tag, cols=2)


if __name__ == '__main__':
    argv = sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('--clay', action='store_true')
    ap.add_argument('--lights', type=float, default=0.0)
    ap.add_argument('--preview', default='')
    ap.add_argument('--tag', default='truck')
    ap.add_argument('--res', default='800x500')
    ap.add_argument('--samples', type=int, default=16)
    a = ap.parse_args(argv)
    sc, objs, mats, R = build(clay=a.clay, lights=a.lights)
    if a.out != '-':
        bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=True)
        log('guardado', a.out)
    if a.preview:
        w, h = [int(v) for v in a.res.split('x')]
        preview_render(sc, a.preview.split(','), a.tag, (w, h), a.samples)
        log('render')
