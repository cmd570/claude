"""studio.py - estudio fotografico para la camioneta.

Blanco (lo que prefiere el cliente: claro, que resalten los colores): ciclorama redondo real
(piso, curva y pared con el mismo material epoxico), banco cenital grande, tiras laterales y
banderas negras atadas a la tornamesa (giran con el auto) que solo se ven en los reflejos y
dibujan la pintura, lavado de pared sin sombra del auto, relleno frontal que no se refleja.
Vista Khronos PBR Neutral.

Noche: piso negro brillante, fondo oscuro con degradado, contraluces y luces del auto
encendidas (estilo de la foto de referencia)."""
import math
import os
import bpy
import numpy as np
import bl

WALL_Y = 9.0          # pared del fondo (la camara mira hacia +Y)
COVE_R = 3.2


def _mat_cyc(name, base=0.86, rough=0.36, refl_k=1.0, refl_hi=None, z_lo=3.0, z_hi=7.5, glass_bg=None):
    """Material epoxico del ciclorama. refl_k < 1: para los rayos que NO vienen de la camara
    (reflejos y rebotes sobre el auto) el ciclorama se ve refl_k veces mas oscuro. Asi el fondo
    sale blanco en la foto, pero no lava la pintura oscura ni deja grises la goma y los plasticos
    (lo que en un estudio real hacen las banderas negras alrededor del auto).
    refl_hi: factor para la parte alta de la pared (sube suave de z_lo a z_hi). El capot, el techo
    y los vidrios miran hacia arriba y reflejan esa zona: con el mismo 0,25 el capot salia negro;
    con la pared alta clara se ven como bajo un techo de luz (los costados reflejan la parte baja
    y conservan el contraste).
    glass_bg: brillo del fondo para la camara A TRAVES de los vidrios (rayos de camara que ya
    cruzaron una superficie transparente). La pared iluminada queda ~10 veces sobre el blanco (en
    la foto se satura igual), pero detras de un vidrio oscuro seguia blanca: la luneta se veia
    como una barra blanca y el parabrisas del faro como una placa. Con el blanco justo (~1,6)
    un vidrio claro deja ver un fondo blanco y uno oscuro, gris oscuro, como en un estudio real."""
    m = bl.new_mat(name)
    b = bl.principled(m)
    bl.setp(b, base=(base, base, base), rough=rough, spec=0.5)
    if refl_k < 1.0:
        nt = m.node_tree
        out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        blk = nt.nodes.new('ShaderNodeEmission')
        blk.inputs['Strength'].default_value = 0.0
        dim = nt.nodes.new('ShaderNodeMixShader')
        dim.inputs['Fac'].default_value = refl_k
        if refl_hi is not None:
            geo = nt.nodes.new('ShaderNodeNewGeometry')
            sep = nt.nodes.new('ShaderNodeSeparateXYZ')
            mr = nt.nodes.new('ShaderNodeMapRange')
            mr.name = 'ReflAltura'
            mr.interpolation_type = 'SMOOTHSTEP'
            mr.inputs['From Min'].default_value = z_lo
            mr.inputs['From Max'].default_value = z_hi
            mr.inputs['To Min'].default_value = refl_k
            mr.inputs['To Max'].default_value = refl_hi
            nt.links.new(geo.outputs['Position'], sep.inputs[0])
            nt.links.new(sep.outputs['Z'], mr.inputs['Value'])
            nt.links.new(mr.outputs['Result'], dim.inputs['Fac'])
        nt.links.new(blk.outputs[0], dim.inputs[1])
        nt.links.new(b.outputs[0], dim.inputs[2])
        lp = nt.nodes.new('ShaderNodeLightPath')
        mix = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(lp.outputs['Is Camera Ray'], mix.inputs['Fac'])
        nt.links.new(dim.outputs[0], mix.inputs[1])
        nt.links.new(b.outputs[0], mix.inputs[2])
        final = mix
        if glass_bg is not None:
            gt = nt.nodes.new('ShaderNodeMath')
            gt.operation = 'GREATER_THAN'
            gt.inputs[1].default_value = 0.5
            nt.links.new(lp.outputs['Transparent Depth'], gt.inputs[0])
            cam_tr = nt.nodes.new('ShaderNodeMath')
            cam_tr.operation = 'MULTIPLY'
            nt.links.new(lp.outputs['Is Camera Ray'], cam_tr.inputs[0])
            nt.links.new(gt.outputs[0], cam_tr.inputs[1])
            em = nt.nodes.new('ShaderNodeEmission')
            em.name = 'FondoTrasVidrio'
            em.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
            em.inputs['Strength'].default_value = glass_bg
            thr = nt.nodes.new('ShaderNodeMixShader')
            nt.links.new(cam_tr.outputs[0], thr.inputs['Fac'])
            nt.links.new(mix.outputs[0], thr.inputs[1])
            nt.links.new(em.outputs[0], thr.inputs[2])
            final = thr
        nt.links.new(final.outputs[0], out.inputs['Surface'])
    return m


def cyclorama(name='Ciclorama', base=0.86, rough=0.36, width=40.0, front=-25.0, height=12.0, refl_k=1.0,
              refl_hi=None, glass_bg=None):
    """Piso (y desde front hasta la curva), curva de radio COVE_R y pared en y = WALL_Y."""
    ys = list(np.linspace(front, WALL_Y - COVE_R, 30))
    zs = [0.0] * len(ys)
    for a in np.linspace(0, math.pi / 2, 24)[1:]:
        ys.append(WALL_Y - COVE_R + COVE_R * math.sin(a))
        zs.append(COVE_R - COVE_R * math.cos(a))
    for z in np.linspace(COVE_R, height, 10)[1:]:
        ys.append(WALL_Y)
        zs.append(z)
    xs = np.linspace(-width / 2, width / 2, 41)
    V = np.array([[x, y, z] for x in xs for (y, z) in zip(ys, zs)])
    nb = len(ys)
    F = []
    for i in range(len(xs) - 1):
        for j in range(nb - 1):
            F.append([i * nb + j, (i + 1) * nb + j, (i + 1) * nb + j + 1, i * nb + j + 1])
    m = _mat_cyc(name + '_mat', base, rough, refl_k, refl_hi, glass_bg=glass_bg)
    ob = bl.obj_from_arrays(name, V, F, m)
    # caras hacia arriba / hacia la camara
    me = ob.data
    me.flip_normals() if me.polygons[0].normal.z < 0 else None
    return ob


def area(name, loc, target, size, size_y, power, color=(1, 1, 1), cam=False, glossy=True, diffuse=True,
         spread=None, parent=None):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.shape = 'RECTANGLE'
    ld.size = size
    ld.size_y = size_y
    ld.energy = power
    ld.color = color
    if spread is not None:
        ld.spread = math.radians(spread)
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    bl.look_at(ob, target)
    ob.visible_camera = cam
    ob.visible_glossy = glossy
    ob.visible_diffuse = diffuse
    if parent is not None:
        mw = ob.matrix_world.copy()
        ob.parent = parent
        ob.matrix_parent_inverse = parent.matrix_world.inverted()
    return ob


def emitter_plane(name, center, normal_to, w, h, strength, color=(1, 1, 1), parent=None, black=False):
    """Plano emisor (o bandera negra) visible solo en reflejos."""
    V = np.array([[-w / 2, 0, -h / 2], [w / 2, 0, -h / 2], [w / 2, 0, h / 2], [-w / 2, 0, h / 2]])
    m = bl.new_mat(name + '_mat')
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n)
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    if black:
        sh = nt.nodes.new('ShaderNodeBsdfDiffuse')
        sh.inputs['Color'].default_value = (0.004, 0.004, 0.004, 1)
    else:
        sh = nt.nodes.new('ShaderNodeEmission')
        sh.inputs['Color'].default_value = tuple(color) + (1,)
        sh.inputs['Strength'].default_value = strength
    nt.links.new(sh.outputs[0], out.inputs['Surface'])
    ob = bl.obj_from_arrays(name, V, [[0, 1, 2, 3]], m)
    ob.location = center
    # el plano mira hacia normal_to (eje -Y local hacia el objetivo)
    import mathutils
    d = mathutils.Vector(normal_to) - mathutils.Vector(center)
    ob.rotation_euler = d.to_track_quat('-Y', 'Z').to_euler()
    ob.visible_camera = False
    ob.visible_shadow = False
    if parent is not None:
        ob.parent = parent
    return ob


def no_recibe(emisores, excluidos, nombre):
    """Light linking de Cycles: los objetos 'excluidos' no reciben luz de los 'emisores' (ni
    directa ni en sus reflejos); todo lo demas si."""
    coll = bpy.data.collections.get(nombre) or bpy.data.collections.new(nombre)
    for ob in excluidos:
        if ob.name not in coll.objects:
            coll.objects.link(ob)
    for co in coll.collection_objects:
        co.light_linking.link_state = 'EXCLUDE'
    for em in emisores:
        em.light_linking.receiver_collection = coll


def gradient_plane(name, center, normal_to, w, h, strength, parent=None, color=(1, 1, 1), t_lo=0.0, t_hi=0.80,
                   top_soft=0.20, power=1.6, end_soft=0.0):
    """Tira suave para los reflejos: emision que crece de abajo (t_lo) hacia arriba (t_hi) con
    curva suave y se apaga suave en el borde de arriba (top_soft). Solo se ve en los reflejos
    (no ilumina difuso ni se ve en camara): en la pintura queda un degradado sin bordes duros,
    como las tiras con difusor degradado de los estudios de autos. end_soft: fraccion del largo en
    que se apaga suave en cada punta (en las vistas 3/4 el reflejo llega a las puntas de la tira y
    un corte recto se lee como una calcomania). El nodo 'TS_Fuerza' guarda la intensidad."""
    ob = emitter_plane(name, center, normal_to, w, h, strength, color=color, parent=parent)
    m = ob.active_material
    nt = m.node_tree
    em = next(n for n in nt.nodes if n.type == 'EMISSION')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    up = nt.nodes.new('ShaderNodeMapRange')
    up.interpolation_type = 'SMOOTHERSTEP'
    up.inputs['From Min'].default_value = t_lo
    up.inputs['From Max'].default_value = t_hi
    dn = nt.nodes.new('ShaderNodeMapRange')
    dn.interpolation_type = 'SMOOTHERSTEP'
    dn.inputs['From Min'].default_value = 1.0
    dn.inputs['From Max'].default_value = 1.0 - top_soft
    pw = nt.nodes.new('ShaderNodeMath')
    pw.operation = 'POWER'
    pw.inputs[1].default_value = power
    mul = nt.nodes.new('ShaderNodeMath')
    mul.operation = 'MULTIPLY'
    mul2 = nt.nodes.new('ShaderNodeMath')
    mul2.operation = 'MULTIPLY'
    mul2.name = 'TS_Fuerza'
    mul2.inputs[1].default_value = strength
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['Z'], up.inputs['Value'])
    nt.links.new(sep.outputs['Z'], dn.inputs['Value'])
    nt.links.new(up.outputs['Result'], pw.inputs[0])
    nt.links.new(pw.outputs[0], mul.inputs[0])
    nt.links.new(dn.outputs['Result'], mul.inputs[1])
    prof = mul
    if end_soft > 0.0:
        e0 = nt.nodes.new('ShaderNodeMapRange')
        e0.interpolation_type = 'SMOOTHERSTEP'
        e0.inputs['From Min'].default_value = 0.0
        e0.inputs['From Max'].default_value = end_soft
        e1 = nt.nodes.new('ShaderNodeMapRange')
        e1.interpolation_type = 'SMOOTHERSTEP'
        e1.inputs['From Min'].default_value = 1.0
        e1.inputs['From Max'].default_value = 1.0 - end_soft
        nt.links.new(sep.outputs['X'], e0.inputs['Value'])
        nt.links.new(sep.outputs['X'], e1.inputs['Value'])
        ee = nt.nodes.new('ShaderNodeMath')
        ee.operation = 'MULTIPLY'
        nt.links.new(e0.outputs['Result'], ee.inputs[0])
        nt.links.new(e1.outputs['Result'], ee.inputs[1])
        pe = nt.nodes.new('ShaderNodeMath')
        pe.operation = 'MULTIPLY'
        nt.links.new(mul.outputs[0], pe.inputs[0])
        nt.links.new(ee.outputs[0], pe.inputs[1])
        prof = pe
    # una sola cara (hacia el auto): por detras la tira de 20 m se reflejaba en la pared negra
    # brillante de la noche como un triangulo claro sobre el techo
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    front = nt.nodes.new('ShaderNodeMath')
    front.operation = 'SUBTRACT'
    front.inputs[0].default_value = 1.0
    nt.links.new(geo.outputs['Backfacing'], front.inputs[1])
    one = nt.nodes.new('ShaderNodeMath')
    one.operation = 'MULTIPLY'
    nt.links.new(prof.outputs[0], one.inputs[0])
    nt.links.new(front.outputs[0], one.inputs[1])
    nt.links.new(one.outputs[0], mul2.inputs[0])
    nt.links.new(mul2.outputs[0], em.inputs['Strength'])
    ob.visible_diffuse = False
    ob.visible_transmission = False
    ob.visible_volume_scatter = False
    return ob


def turntable(objs, heading_deg):
    emp = bpy.data.objects.new('Tornamesa', None)
    bpy.context.scene.collection.objects.link(emp)
    for ob in objs:
        if ob.parent is None:
            ob.parent = emp
    emp.rotation_euler = (0, 0, math.radians(heading_deg))
    return emp


def color_management(sc, view='Khronos PBR Neutral', look='None', exposure=-0.7, gamma=1.0):
    vs = sc.view_settings
    try:
        vs.view_transform = view
    except TypeError:
        vs.view_transform = 'AgX'
    try:
        vs.look = look
    except TypeError:
        pass
    vs.exposure = exposure
    vs.gamma = gamma
    sc.display_settings.display_device = 'sRGB'


def world(sc, color=(0.5, 0.5, 0.5), strength=0.25):
    w = bpy.data.worlds.new('W_estudio')
    sc.world = w
    nt = w.node_tree
    bg = nt.nodes.get('Background')
    if bg is None:
        bg = nt.nodes.new('ShaderNodeBackground')
        nt.links.new(bg.outputs[0], nt.nodes.new('ShaderNodeOutputWorld').inputs[0])
    bg.inputs['Color'].default_value = tuple(color) + (1,)
    bg.inputs['Strength'].default_value = strength
    return w


def link_only(light_ob, receivers):
    """Light linking (Blender 4+): la luz ilumina solo a `receivers`."""
    coll = bpy.data.collections.new(light_ob.name + '_recibe')
    for r in receivers:
        coll.objects.link(r)
    try:
        light_ob.light_linking.receiver_collection = coll
    except AttributeError:
        pass
    return coll


def build_white(sc, car_objs, heading=0.0, k=1.0, strips=True, refl_k=0.25, refl_hi=0.85, front_flags=False,
                glass_bg=1.6):
    world(sc, (0.80, 0.80, 0.82), 0.22)
    cyc = cyclorama(refl_k=refl_k, refl_hi=refl_hi, glass_bg=float(os.environ.get('GLASS_BG', glass_bg)))
    tt = turntable(car_objs, heading)
    # banco cenital (fijo) con degradado suave (spread)
    area('Cenital', (0.0, 0.2, 6.2), (0.0, 0.2, 0.0), 7.5, 4.0, 5200 * k, spread=70)
    # lavado de pared: solo el ciclorama (sin sombra del auto sobre la pared)
    w = area('LavadoPared', (0.0, WALL_Y - 5.5, 5.5), (0.0, WALL_Y, 2.5), 14.0, 4.0, 9000 * k, glossy=False)
    link_only(w, [cyc])
    wf = area('LavadoPiso', (0.0, -6.0, 7.0), (0.0, -2.0, 0.0), 12.0, 6.0, 2600 * k, glossy=False)
    link_only(wf, [cyc])
    # relleno frontal grande que no se refleja
    area('Relleno', (0.0, -9.0, 2.2), (0.0, 0.0, 0.9), 6.0, 3.0, 1300 * k, glossy=False)
    # tiras y banderas atadas a la tornamesa (en coordenadas del auto). Largas (14-16 m) para que
    # tambien se reflejen en los costados en las vistas 3/4 (el reflejo cae 5-7 m hacia atras).
    suaves = []
    if strips:
        for s in (1, -1):
            area('Tira%+d' % s, (0.0, s * 4.6, 2.30), (0.0, 0.0, 1.10), 14.0, 0.30, 1100 * k, parent=tt,
                 diffuse=False)
            area('TiraBaja%+d' % s, (0.0, s * 4.6, 0.55), (0.0, 0.0, 0.95), 14.0, 0.18, 420 * k, parent=tt,
                 diffuse=False)
            # bandera negra sobre el horizonte: la mitad alta del costado refleja oscuro
            emitter_plane('Bandera%+d' % s, (0.0, s * 6.0, 2.65), (0.0, 0.0, 2.65), 16.0, 3.5, 0.0,
                          parent=tt, black=True)
            # tira suave (degradado): las tiras duras quedaban como franjas pintadas (perfil, 3/4 y
            # cola); render_final elige cual se usa en cada toma. 20 m con puntas suaves de 3 m: el
            # tramo central de 14 m es el mismo del perfil aprobado y en las vistas 3/4 el reflejo
            # se apaga suave en vez de cortarse recto.
            suaves.append(gradient_plane('TiraSuave%+d' % s, (0.0, s * 4.6, 2.05), (0.0, 0.0, 1.30), 20.0, 2.30,
                                         float(os.environ.get('TS_K', 90.0)) * k, parent=tt,
                                         t_lo=float(os.environ.get('TS_LO', 0.62)),
                                         t_hi=float(os.environ.get('TS_HI', 0.90)),
                                         top_soft=0.12, power=float(os.environ.get('TS_P', 2.0)), end_soft=0.15))
        # los vidrios no reflejan las tiras suaves (como con un polarizador): en el heroe la mica del faro
        # se veia empañada y en el perfil y la trasera 3/4 la base de las ventanas quedaba con un velo
        excl = [o for o in car_objs if o.name in os.environ.get('TS_EXCL', 'Vidrios').split(',')]
        if excl:
            no_recibe(suaves, excl, 'SinTirasSuaves')
        if front_flags:     # banderas adelante y atras (oscurecen portalon y frente: apagadas)
            for s in (1, -1):
                emitter_plane('BanderaX%+d' % s, (s * 6.5, 0.0, 1.20), (0.0, 0.0, 1.10), 4.5, 2.0, 0.0,
                              parent=tt, black=True)
    color_management(sc, exposure=-0.7)
    return tt


def build_night(sc, car_objs, heading=0.0, k=1.0):
    world(sc, (0.02, 0.025, 0.03), 0.15)
    cyc = cyclorama(base=0.02, rough=0.12)
    tt = turntable(car_objs, heading)
    area('CenitalN', (0.0, 0.0, 6.5), (0.0, 0.0, 0.0), 6.0, 2.5, 900 * k, spread=50)
    # luz suave desde el lado de la camara (como el alumbrado de la calle en la foto de referencia):
    # deja leer la parrilla, las letras y el parachoques negro
    area('FrenteN', (0.0, -7.5, 3.4), (0.0, 0.0, 0.9), 5.0, 2.2, 420 * k, color=(0.80, 0.86, 1.0))
    tiras = []
    for s in (1, -1):
        area('Contra%+d' % s, (s * 3.5, 6.0, 2.2), (0.0, 0.0, 1.0), 4.0, 0.4, 1500 * k, color=(0.75, 0.85, 1.0))
        # tira suave fria (antes un area de 7 x 0,25 m: en el heroe se leia como un sticker que
        # terminaba en corte recto a mitad del guardabarros)
        tiras.append(gradient_plane('TiraNS%+d' % s, (0.0, s * 4.6, 2.2), (0.0, 0.0, 1.1), 20.0, 1.6,
                                    float(os.environ.get('TN_K', 45.0)) * k, parent=tt, color=(0.85, 0.9, 1.0),
                                    t_lo=float(os.environ.get('TN_LO', 0.45)),
                                    t_hi=float(os.environ.get('TN_HI', 0.85)),
                                    top_soft=0.15, power=2.0, end_soft=0.15))
    # las tiras de 20 m solo deben verse en el auto: la curva del ciclorama negro brillante las
    # reflejaba como dos arcos blancos en los bordes de la toma frontal
    if os.environ.get('TN_LL', '1') == '1':
        no_recibe(tiras, [cyc] + [o for o in car_objs if o.name in os.environ.get('TN_EXCL', '').split(',')],
                  'SinTirasN')
    # haces de los faros: dos focos dentro de los proyectores (en coordenadas del auto)
    for s in (1, -1):
        ld = bpy.data.lights.new('Haz%+d' % s, 'SPOT')
        ld.energy = 900 * k
        ld.spot_size = math.radians(55)
        ld.spot_blend = 0.75
        ld.shadow_soft_size = 0.05
        ld.color = (1.0, 0.97, 0.92)
        ob = bpy.data.objects.new('Haz%+d' % s, ld)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = (2.76, s * 0.80, 1.287)
        bl.look_at(ob, (9.0, s * 1.4, 0.0))
        ob.visible_camera = False
        ob.visible_glossy = False
        ob.parent = tt
    color_management(sc, view='AgX', look='AgX - Medium High Contrast', exposure=0.0)
    return tt


# vistas finales (4:5): camara en -Y mirando hacia la pared; el auto gira (rumbo en grados)
SHOTS = {
    'heroe': dict(heading=-128.0, cam=(0.0, -9.6, 1.05), target=(0.0, 0.0, 0.95), lens=40),
    'frontal': dict(heading=-90.0, cam=(0.0, -9.8, 0.80), target=(0.0, 0.0, 1.02), lens=48),
    'trasera34': dict(heading=128.0, cam=(0.0, -10.2, 1.30), target=(0.0, 0.0, 0.95), lens=40),
    'perfil': dict(heading=180.0, cam=(0.0, -11.5, 1.05), target=(0.0, 0.0, 0.98), lens=36),
    'rueda': dict(heading=-150.0, cam=(0.6, -3.6, 0.65), target=(0.62, 0.0, 0.55), lens=50),
}
