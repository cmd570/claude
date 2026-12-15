"""render_final.py - fotos de estudio de la camioneta.

Uso: python render_final.py <auto.blend> <carpeta> <tomas> <WxH> <muestras> [--noche] [--ev x] [--luces x]
     [--barra x]
tomas: heroe,frontal,trasera34,perfil,rueda,faro,cola (ver SHOTS)."""
import sys, os, math, argparse, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
import bl
import studio
from dims import *

T0 = time.time()

# camara en -Y mirando hacia la pared; el auto gira (rumbo en grados). 'obj' = punto del auto
# (coordenadas propias) al que apunta la camara; 'dist' y 'alt' relativos a ese punto.
SHOTS = {
    # fill = fraccion del ancho del cuadro que ocupa el auto (la distancia se ajusta sola);
    # vc = altura del centro del auto en el cuadro (0 abajo, 1 arriba)
    # strips: 'hard' (tiras finas), 'soft' (tira con degradado, la de todas las tomas: las tiras duras
    # se leian como franjas pintadas) u 'off'; pol: factor del reflejo de los vidrios (polarizador:
    # el parabrisas reflejaba el banco cenital y salia blanco); refl_hi: brillo de la pared alta en
    # los reflejos (studio._mat_cyc); ts_k: factor de la tira suave
    # heroe: los accesorios tampoco reflejan la tira suave (la mica de la barra LED quedaba lavada) y las
    # tablas de rescate van al 65 % (de frente al relleno se lavaban a salmon, dE00 8; asi 3)
    'heroe': dict(heading=-128.0, obj=(0.15, 0.0, 0.92), alt=1.25, lens=45, fill=0.90, vc=0.46, strips='soft',
                  ts_excl='Vidrios,Luces,Accesorios', board_k=0.65),
    # el parabrisas queda a ~56 grados de la camara (angulo de Brewster del vidrio): un polarizador
    # real borra casi todo el reflejo del banco cenital y deja ver el interior. Sin tiras: de frente,
    # cualquier tira lateral se refleja en el canto de los guardabarros como una raya blanca junto a
    # los faros (se lee como un hueco al fondo blanco); las letras se leen igual porque su aluminio
    # satinado tiene algo de difuso (materials.py)
    # cen_excl: el banco cenital no se refleja en la carroceria (la nariz curva del capo de la version 2 lo
    # reflejaba entero: franja blanca sobre una mascara negra); el parabrisas si (sin el se ve negro)
    'frontal': dict(heading=-90.0, obj=(0.0, 0.0, 1.00), alt=0.95, lens=55, fill=0.82, vc=0.46, strips='off',
                    pol=0.06, cen_excl='Carroceria'),
    'trasera34': dict(heading=130.0, obj=(-0.35, 0.0, 0.95), alt=1.45, lens=45, fill=0.90, vc=0.46,
                      strips='soft'),
    # perfil: la tira al 70 % (al 100 % la linea de cintura quedaba blanca quemada y borraba el borde
    # de las ventanas); fill 0,90 (con 0,93 los margenes eran de 38-41 px); sin el banco cenital en la
    # carroceria (el canto de arriba del capo y el techo se fundian con el fondo blanco)
    'perfil': dict(heading=180.0, obj=(-0.12, 0.0, 0.98), alt=1.05, lens=50, fill=0.90, vc=0.46, strips='soft',
                   cen_excl='Carroceria',
                   ts_k=0.7),
    'rueda': dict(heading=-155.0, obj=(XF, TRACK_F / 2, 0.50), dist=3.2, alt=0.55, lens=55, strips='soft'),
    # acercamiento del frente: faro, parrilla con el nombre completo, neblinero y ganchos. El costado
    # se ve casi rasante y reflejaba la pared baja como plata (refl_k bajo, como una bandera negra
    # al costado); la tira dura baja dibujaba dos medialunas en el guardabarros (tira suave). El
    # parabrisas queda a ~60 grados, cerca del angulo de Brewster: polarizador como en el frontal.
    # Teleobjetivo de 85 mm desde 5,7 m y rumbo -102: la punta del ojo lejano queda 13 px fuera del cuadro
    # (con 55 mm entraba por el borde izquierdo como una cuna blanca), el gancho lejano, el foco del pilar
    # lejano y el espejo cercano quedan enteros; el espejo lejano se corta en el borde, como la rueda.
    # Los accesorios no reflejan la tira suave (la punta de la barra LED salia lavada)
    'faro': dict(heading=-102.0, obj=(2.70, 0.49, 1.18), dist=5.72, alt=1.30, lens=85, pol=0.06,
                 strips='soft', refl_k=0.10, ts_excl='Vidrios,Accesorios'),
    'cola': dict(heading=148.0, obj=(-3.00, 0.80, 1.12), dist=3.0, alt=1.30, lens=55, strips='soft'),
}


def car_objects():
    col = bpy.data.collections.get('Camioneta')
    return [o for o in col.objects] if col else [o for o in bpy.data.objects if o.type == 'MESH']


_PTS = None
_NOCHE = [False]     # main() lo fija: algunos retoques por toma son solo del estudio blanco


def car_points(objs, target=60000):
    """Muestra de vertices del auto en reposo (rumbo 0), en el mundo."""
    global _PTS
    if _PTS is None:
        allp = []
        for ob in objs:
            if ob.type != 'MESH':
                continue
            n = len(ob.data.vertices)
            co = np.empty(n * 3)
            ob.data.vertices.foreach_get('co', co)
            M = np.array(ob.matrix_basis)
            allp.append(co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
        P = np.vstack(allp)
        step = max(1, len(P) // target)
        _PTS = P[::step]
    return _PTS


def project(sc, cam, P):
    """(u, v) en el cuadro (0..1, v desde abajo) de los puntos P del mundo."""
    bpy.context.view_layer.update()
    Mi = np.array(cam.matrix_world.inverted())
    Pc = P @ Mi[:3, :3].T + Mi[:3, 3]
    fr = [np.array(v) for v in cam.data.view_frame(scene=sc)]
    d = -fr[0][2]
    xs = Pc[:, 0] / -Pc[:, 2] * d
    ys = Pc[:, 1] / -Pc[:, 2] * d
    xl, xr = min(f[0] for f in fr), max(f[0] for f in fr)
    yb, yt = min(f[1] for f in fr), max(f[1] for f in fr)
    return (xs - xl) / (xr - xl), (ys - yb) / (yt - yb)


def place_camera(sc, tt, shot, objs=None):
    S = dict(SHOTS[shot])
    for kv in filter(None, os.environ.get('SHOT_OVR', '').split(',')):   # pruebas: SHOT_OVR=alt=0.7,lens=50
        key, val = kv.split('=')
        S[key] = float(val)
    h = math.radians(S['heading'])
    tt.rotation_euler = (0, 0, h)
    ox, oy, oz = S['obj']
    # punto del auto en el mundo
    wx = ox * math.cos(h) - oy * math.sin(h)
    wy = ox * math.sin(h) + oy * math.cos(h)
    tgt = (wx, wy, oz)

    def put(dist):
        cam = bl.camera('Cam_' + shot, (wx, wy - dist, S['alt']), tgt, lens=S['lens'])
        cam.data.shift_x = cam.data.shift_y = 0.0
        return cam

    if 'fill' not in S:
        return put(S['dist'])
    c, s_ = math.cos(h), math.sin(h)
    P0 = car_points(objs)
    P = np.stack([P0[:, 0] * c - P0[:, 1] * s_, P0[:, 0] * s_ + P0[:, 1] * c, P0[:, 2]], -1)
    lo, hi = 3.0, 40.0
    for _ in range(26):           # distancia para que el auto ocupe 'fill' del ancho
        mid = 0.5 * (lo + hi)
        cam = put(mid)
        u, v = project(sc, cam, P)
        if u.max() - u.min() > S['fill']:
            lo = mid
        else:
            hi = mid
        bpy.data.objects.remove(cam, do_unlink=True)
    cam = put(hi)
    u, v = project(sc, cam, P)
    W, H = sc.render.resolution_x, sc.render.resolution_y
    big = max(W, H)
    cam.data.shift_x = (0.5 * (u.min() + u.max()) - 0.5) * W / big
    cam.data.shift_y = (0.5 * (v.min() + v.max()) - S.get('vc', 0.5)) * H / big
    print('  %s: distancia %.2f m, alto del auto %.0f %% del cuadro' % (shot, hi, 100 * (v.max() - v.min())),
          flush=True)
    return cam


GLASS = ('Vidrio', 'Vidrio privacidad')
_GLASS0 = {}
_LOOK0 = {}


def _scaled(key, socket, factor=None, value=None):
    """Fija un valor de nodo por toma (desde el original guardado la primera vez)."""
    if key not in _LOOK0:
        _LOOK0[key] = socket.default_value
    socket.default_value = value if value is not None else _LOOK0[key] * (1.0 if factor is None else factor)


def set_shot_look(shot, pol=None, refl_k=None, refl_hi=None, strips=None):
    """Tiras, reflejo del ciclorama (parte baja refl_k, pared alta refl_hi) y polarizador de los
    vidrios segun la toma. Los valores dados aqui (linea de comandos) mandan sobre los de SHOTS."""
    S = SHOTS[shot]
    mode = strips or S.get('strips', 'hard')
    for ob in bpy.data.objects:
        if ob.name.startswith('TiraSuave'):
            ob.hide_render = mode != 'soft'
            n = ob.active_material.node_tree.nodes.get('TS_Fuerza') if ob.active_material else None
            if n is not None:
                _scaled(('ts', ob.name), n.inputs[1], factor=S.get('ts_k', 1.0))
        elif ob.name.startswith('Tira') and not ob.name.startswith('TiraN'):
            ob.hide_render = mode != 'hard'
    m = bpy.data.materials.get('Ciclorama_mat')
    mr = m.node_tree.nodes.get('ReflAltura') if m is not None else None
    if mr is not None:
        for key, sock, cli in (('refl_hi', 'To Max', refl_hi), ('refl_k', 'To Min', refl_k)):
            v = cli if cli is not None else S.get(key)
            _scaled(key, mr.inputs[sock], value=v)
    # objetos que no reflejan las tiras suaves (light linking): por omision los vidrios; en el heroe
    # tambien las luces (el fondo negro brillante del faro cercano reflejaba la tira y quedaba gris
    # claro, distinto del otro faro)
    coll = bpy.data.collections.get('SinTirasSuaves')
    if coll is not None:
        want = set(S.get('ts_excl', os.environ.get('TS_EXCL', 'Vidrios')).split(','))
        for ob in list(coll.objects):
            if ob.name not in want:
                coll.objects.unlink(ob)
        for name in want:
            ob = bpy.data.objects.get(name)
            if ob is not None and ob.name not in coll.objects:
                coll.objects.link(ob)
        for co in coll.collection_objects:
            co.light_linking.link_state = 'EXCLUDE'
    # tablas de rescate (solo en el estudio blanco: de noche ya salen oscuras)
    m = bpy.data.materials.get('Plastico naranja')
    b = m.node_tree.nodes.get('Principled BSDF') if m is not None else None
    if b is not None:
        if 'board' not in _LOOK0:
            _LOOK0['board'] = tuple(b.inputs['Base Color'].default_value)
        k = 1.0 if _NOCHE[0] else S.get('board_k', 1.0)
        c0 = _LOOK0['board']
        b.inputs['Base Color'].default_value = (c0[0] * k, c0[1] * k, c0[2] * k, 1.0)
    # banco cenital excluido de algunos objetos (light linking)
    cen = bpy.data.objects.get('Cenital')
    if cen is not None:
        want = [n for n in S.get('cen_excl', '').split(',') if n and bpy.data.objects.get(n) is not None]
        if want:
            coll = bpy.data.collections.get('SinCenital') or bpy.data.collections.new('SinCenital')
            for ob in list(coll.objects):
                if ob.name not in want:
                    coll.objects.unlink(ob)
            for name in want:
                if name not in coll.objects:
                    coll.objects.link(bpy.data.objects[name])
            cen.light_linking.receiver_collection = coll
            for co in coll.collection_objects:
                co.light_linking.link_state = 'EXCLUDE'
        else:
            cen.light_linking.receiver_collection = None
    pol = S.get('pol', 1.0) if pol is None else pol
    for name in GLASS:
        m = bpy.data.materials.get(name)
        if m is None:
            continue
        mr = next((n for n in m.node_tree.nodes if n.type == 'MAP_RANGE'), None)
        if mr is None:
            continue
        if name not in _GLASS0:
            _GLASS0[name] = (mr.inputs['To Min'].default_value, mr.inputs['To Max'].default_value)
        lo, hi = _GLASS0[name]
        mr.inputs['To Min'].default_value = lo * pol
        mr.inputs['To Max'].default_value = hi * pol


def guardar_escena(sc, ruta, nombre):
    """Guarda la escena armada (auto, estudio, luces, camara y ajustes de la toma) lista para abrirla
    en Blender y renderizar con F12. Dispositivo GPU: en un PC con tarjeta (Preferencias > Sistema >
    Cycles Render Devices: OptiX o CUDA) renderiza en ella; sin tarjeta configurada, Cycles usa la CPU."""
    sc.cycles.device = 'GPU'
    sc.render.filepath = '//' + nombre          # la imagen queda junto al .blend
    sc.render.image_settings.file_format = 'PNG'
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    bpy.ops.file.pack_all()                     # todo dentro del archivo (hoy no usa imagenes externas)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(ruta), compress=True, relative_remap=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('blend')
    ap.add_argument('outdir')
    ap.add_argument('shots')
    ap.add_argument('res')
    ap.add_argument('spp', type=int)
    ap.add_argument('--noche', action='store_true')
    ap.add_argument('--ev', type=float, default=None)
    ap.add_argument('--luces', type=float, default=None)
    ap.add_argument('--barra', type=float, default=None,
                    help='enciende la barra LED del techo y los focos de los pilares (tienen su propio '
                         'interruptor: --luces no los prende)')
    ap.add_argument('--k', type=float, default=1.0)
    ap.add_argument('--refl', type=float, default=None)
    ap.add_argument('--paint', default=None, help='r,g,b[,metalico[,rugosidad]] de la pintura (lineal)')
    ap.add_argument('--tag', default='')
    ap.add_argument('--pol', type=float, default=None, help='factor del reflejo de los vidrios (todas las tomas)')
    ap.add_argument('--reflhi', type=float, default=None, help='brillo de la pared alta en los reflejos')
    ap.add_argument('--strips', default=None, choices=('hard', 'soft', 'off'), help='tiras (todas las tomas)')
    ap.add_argument('--umbral', type=float, default=None,
                    help='umbral del muestreo adaptativo (0,01 por omision)')
    ap.add_argument('--border', default=None, help='x0,y0,x1,y1 en pixeles (desde arriba a la izquierda): '
                                                   'renderiza solo ese recorte')
    ap.add_argument('--guardar', default=None, metavar='ESCENA.blend',
                    help='no renderiza: guarda la escena de la primera toma (estudio, luces, camara y ajustes) '
                         'lista para abrir en Blender y renderizar con F12; la carpeta no se usa')
    a = ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    _NOCHE[0] = a.noche
    sc = bpy.context.scene
    objs = car_objects()
    if a.luces is not None:
        base = {'Guia LED': 18.0, 'Mica ambar': 12.0, 'LED': 40.0, 'LED ambar': 30.0, 'LED rojo': 25.0,
                'Proyector': 30.0}
        for m in bpy.data.materials:
            if m.name in base and m.node_tree:
                b = m.node_tree.nodes.get('Principled BSDF')
                if b is not None:
                    b.inputs['Emission Strength'].default_value = base[m.name] * a.luces
    if a.barra is not None:
        # chips de la barra y de los focos auxiliares; en los focos tambien brilla la copa entera (con
        # solo el chip de 5,6 mm se veian apagados). COPA_K ajusta la copa en pruebas
        for name, base in (('LED barra', 40.0), ('Copa foco', float(os.environ.get('COPA_K', 6.0)))):
            m = bpy.data.materials.get(name)
            b = m.node_tree.nodes.get('Principled BSDF') if m and m.node_tree else None
            if b is not None:
                b.inputs['Emission Strength'].default_value = base * a.barra
    if a.paint:
        v = [float(t) for t in a.paint.split(',')]
        b = bpy.data.materials['Pintura'].node_tree.nodes.get('Principled BSDF')
        b.inputs['Base Color'].default_value = (v[0], v[1], v[2], 1.0)
        if len(v) > 3:
            b.inputs['Metallic'].default_value = v[3]
        if len(v) > 4:
            b.inputs['Roughness'].default_value = v[4]
    if a.noche:
        tt = studio.build_night(sc, objs, 0.0, a.k)
    else:
        tt = studio.build_white(sc, objs, 0.0, a.k)
        # retoque: los espejos no se reflejan en la pintura (raya en "C" en la puerta)
        esp = bpy.data.objects.get('Espejos')
        if esp is not None:
            esp.visible_glossy = False
    if a.ev is not None:
        sc.view_settings.exposure = a.ev
    w, h = [int(v) for v in a.res.split('x')]
    bl.cycles(sc, samples=a.spp, res=(w, h))
    if a.umbral is not None:      # muestreo adaptativo: mas bajo = mas muestras en zonas oscuras
        sc.cycles.adaptive_threshold = a.umbral
    if a.refl is not None:
        m = bpy.data.materials.get('Ciclorama_mat')
        mx = [n for n in m.node_tree.nodes if n.type == 'MIX_SHADER' and not n.inputs['Fac'].is_linked]
        for n in mx:
            n.inputs['Fac'].default_value = a.refl
        mr = m.node_tree.nodes.get('ReflAltura')
        if mr is not None:
            mr.inputs['To Min'].default_value = a.refl
    if a.border:
        x0, y0, x1, y1 = [float(t) for t in a.border.split(',')]
        r = sc.render
        r.use_border = True
        r.use_crop_to_border = True
        r.border_min_x, r.border_max_x = x0 / w, x1 / w
        r.border_min_y, r.border_max_y = 1.0 - y1 / h, 1.0 - y0 / h
    if a.guardar:
        shot = a.shots.split(',')[0]
        sc.camera = place_camera(sc, tt, shot, objs)
        set_shot_look(shot, a.pol, a.refl, a.reflhi, a.strips)
        guardar_escena(sc, a.guardar, shot + ('_noche' if a.noche else '') + a.tag)
        print('[%6.1f s] escena guardada: %s' % (time.time() - T0, a.guardar), flush=True)
        return
    os.makedirs(a.outdir, exist_ok=True)
    for shot in a.shots.split(','):
        cam = place_camera(sc, tt, shot, objs)
        set_shot_look(shot, a.pol, a.refl, a.reflhi, a.strips)
        out = os.path.join(a.outdir, shot + ('_noche' if a.noche else '') + a.tag + '.png')
        bl.render_to(sc, out, cam)
        print('[%6.1f s] %s' % (time.time() - T0, out), flush=True)


if __name__ == '__main__':
    main()
