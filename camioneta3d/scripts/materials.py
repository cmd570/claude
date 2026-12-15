"""materials.py - materiales realistas (Cycles) de la camioneta.

Pintura metalizada con escamas y barniz (piel de naranja suave), plasticos texturados,
negro brillante, cromo, vidrios delgados con Fresnel de Schlick (|cos|), micas ambar,
LEDs, goma, aluminio, naranjo y azul de marca (#F06E30 / #336799).

LIGHTS_ON (0..1) enciende luces diurnas, proyectores y ambar."""
import bpy
import numpy as np
import bl

ORANGE = '#F06E30'
BLUE = '#336799'


def _nodes(m):
    nt = m.node_tree
    return nt, nt.nodes, nt.links


def _bump(nt, scale, strength, distance=0.0005, kind='noise', detail=2.0, coords='Object'):
    tc = nt.nodes.new('ShaderNodeTexCoord')
    if kind == 'noise':
        tx = nt.nodes.new('ShaderNodeTexNoise')
        tx.inputs['Scale'].default_value = scale
        tx.inputs['Detail'].default_value = detail
        out = tx.outputs['Fac']
    else:
        tx = nt.nodes.new('ShaderNodeTexVoronoi')
        tx.inputs['Scale'].default_value = scale
        out = tx.outputs['Distance']
    nt.links.new(tc.outputs[coords], tx.inputs['Vector'])
    bp = nt.nodes.new('ShaderNodeBump')
    bp.inputs['Strength'].default_value = strength
    bp.inputs['Distance'].default_value = distance
    nt.links.new(out, bp.inputs['Height'])
    return bp


def paint(name='Pintura', color=(0.028, 0.030, 0.033), metallic=0.75, rough=0.30, flake=0.35):
    m = bl.new_mat(name)
    nt, N, L = _nodes(m)
    b = bl.principled(m)
    bl.setp(b, base=color, metal=metallic, rough=rough, coat=1.0, coat_rough=0.018, coat_ior=1.52,
            spec=0.5)
    # escamas metalicas: normales de Voronoi muy finas solo en la capa base
    tc = N.new('ShaderNodeTexCoord')
    vor = N.new('ShaderNodeTexVoronoi')
    vor.inputs['Scale'].default_value = 3500.0
    vor.feature = 'F1'
    L.new(tc.outputs['Object'], vor.inputs['Vector'])
    mapr = N.new('ShaderNodeVectorMath')
    mapr.operation = 'SUBTRACT'
    L.new(vor.outputs['Color'], mapr.inputs[0])
    mapr.inputs[1].default_value = (0.5, 0.5, 0.5)
    sc = N.new('ShaderNodeVectorMath')
    sc.operation = 'SCALE'
    sc.inputs['Scale'].default_value = flake
    L.new(mapr.outputs[0], sc.inputs[0])
    geo = N.new('ShaderNodeNewGeometry')
    add = N.new('ShaderNodeVectorMath')
    add.operation = 'ADD'
    L.new(geo.outputs['Normal'], add.inputs[0])
    L.new(sc.outputs[0], add.inputs[1])
    nrm = N.new('ShaderNodeVectorMath')
    nrm.operation = 'NORMALIZE'
    L.new(add.outputs[0], nrm.inputs[0])
    L.new(nrm.outputs[0], b.inputs['Normal'])
    # piel de naranja muy suave en el barniz
    bp = _bump(nt, 180.0, 0.025, 0.0002, detail=1.0)
    L.new(bp.outputs['Normal'], b.inputs['Coat Normal'])
    return m


def plastic_textured(name='Plastico texturado', color=(0.016, 0.016, 0.018), rough=0.50, spec=0.40):
    """Plastico negro con grano. Mas oscuro y algo mas satinado que antes (0,022 / 0,58 / 0,45):
    bajo el banco cenital el parachoques trasero se leia gris arcilla."""
    m = bl.new_mat(name)
    nt, N, L = _nodes(m)
    b = bl.principled(m)
    bl.setp(b, base=color, rough=rough, spec=spec)
    bp = _bump(nt, 900.0, 0.18, 0.0003, detail=3.0)
    L.new(bp.outputs['Normal'], b.inputs['Normal'])
    return m


def simple(name, base, rough=0.5, metal=0.0, coat=0.0, coat_rough=0.03, spec=0.5, aniso=0.0):
    m = bl.new_mat(name)
    b = bl.principled(m)
    bl.setp(b, base=base, rough=rough, metal=metal, coat=coat, coat_rough=coat_rough, spec=spec)
    if aniso:
        bl.setp(b, aniso=aniso)
    return m


def glowing(name, base, emit_color, rough=0.1, metal=0.0, strength=0.0):
    """Superficie normal que ademas emite cuando se enciende (Emission Strength en tiempo de render)."""
    m = simple(name, base, rough=rough, metal=metal)
    bl.setp(bl.principled(m), emit=emit_color, emit_s=strength)
    return m


def thin_glass(name, tint=(0.85, 0.9, 0.88), f0=0.045, rough=0.0, pol=1.0):
    """Vidrio de una sola cara: transparente teñido + reflejo con Fresnel de Schlick sobre
    |cos| (sin reflexion total por la cara de atras). pol < 1 baja el reflejo (polarizador)."""
    m = bl.new_mat(name)
    nt, N, L = _nodes(m)
    for n in list(N):
        if n.type != 'OUTPUT_MATERIAL':
            N.remove(n)
    out = next(n for n in N if n.type == 'OUTPUT_MATERIAL')
    lw = N.new('ShaderNodeLayerWeight')
    lw.inputs['Blend'].default_value = 0.5
    pw = N.new('ShaderNodeMath')
    pw.operation = 'POWER'
    pw.inputs[1].default_value = 5.0
    L.new(lw.outputs['Facing'], pw.inputs[0])
    mr = N.new('ShaderNodeMapRange')
    mr.inputs['To Min'].default_value = f0 * pol
    mr.inputs['To Max'].default_value = 1.0 * pol
    L.new(pw.outputs[0], mr.inputs['Value'])
    tr = N.new('ShaderNodeBsdfTransparent')
    tr.inputs['Color'].default_value = tuple(tint) + (1.0,)
    gl = N.new('ShaderNodeBsdfGlossy')
    gl.inputs['Roughness'].default_value = rough
    gl.inputs['Color'].default_value = (1, 1, 1, 1)
    mix = N.new('ShaderNodeMixShader')
    L.new(mr.outputs[0], mix.inputs['Fac'])
    L.new(tr.outputs[0], mix.inputs[1])
    L.new(gl.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs['Surface'])
    return m


def emissive_lens(name, base, emit_color, strength, trans=0.85, rough=0.12):
    """Mica (ambar) o guia de luz: se ve como plastico translucido apagada y emite encendida."""
    m = bl.new_mat(name)
    b = bl.principled(m)
    bl.setp(b, base=base, rough=rough, trans=trans, ior=1.49, emit=emit_color, emit_s=strength)
    return m


def build_all(lights_on=0.0, paint_color=None, clay=False):
    """Crea todos los materiales. Devuelve (lista, indice por nombre de rol)."""
    pc = paint_color if paint_color is not None else (0.028, 0.030, 0.033)   # gris oscuro metalizado
    roles = {}
    mats = []

    def add(role, m):
        roles[role] = len(mats)
        mats.append(m)

    if clay:
        cl = simple('Arcilla', (0.62, 0.62, 0.62), rough=0.55)
        dk = simple('Arcilla oscura', (0.06, 0.06, 0.06), rough=0.5)
        gl = thin_glass('Vidrio arcilla', (0.25, 0.27, 0.27))
    on = float(lights_on)
    add('paint', cl if clay else paint('Pintura', pc))
    # parachoques, salpicaderas y molduras: mas rugoso y con menos brillo (0,60 / 0,25). Con 0,50 / 0,40
    # el parachoques trasero reflejaba el piso blanco y se leia gris medio (91-121) en la cola
    add('black', dk if clay else plastic_textured('Plastico negro texturado', rough=0.60, spec=0.25))
    add('black_gloss', dk if clay else simple('Negro brillante', (0.008, 0.008, 0.009), rough=0.06,
                                              coat=1.0, coat_rough=0.02))
    add('glass', gl if clay else thin_glass('Vidrio', (0.80, 0.86, 0.84), pol=0.9))
    add('glass_dark', gl if clay else thin_glass('Vidrio privacidad', (0.10, 0.11, 0.11), pol=0.9))
    add('lens', gl if clay else thin_glass('Cristal faro', (0.96, 0.97, 0.97), f0=0.05))
    add('lens_proj', gl if clay else thin_glass('Lente proyector', (0.9, 0.93, 0.95), f0=0.06))
    add('chrome', cl if clay else simple('Cromo', (0.92, 0.92, 0.93), rough=0.04, metal=1.0))
    add('chrome_dark', dk if clay else simple('Cromo oscuro', (0.30, 0.31, 0.32), rough=0.10, metal=1.0))
    add('drl', cl if clay else emissive_lens('Guia LED', (0.85, 0.85, 0.82), (1.0, 0.97, 0.92), 18.0 * on,
                                             trans=0.4, rough=0.35))
    amber = (1.0, 0.36, 0.02)
    add('amber', cl if clay else emissive_lens('Mica ambar', amber, (1.0, 0.33, 0.01), 12.0 * on))
    add('led', cl if clay else emissive_lens('LED', (0.85, 0.78, 0.35), (1.0, 0.96, 0.9), 40.0 * on,
                                             trans=0.0, rough=0.4))
    add('led_amber', cl if clay else emissive_lens('LED ambar', (0.9, 0.5, 0.1), (1.0, 0.33, 0.01), 30.0 * on,
                                                   trans=0.0, rough=0.4))
    add('rubber', dk if clay else simple('Goma', (0.016, 0.016, 0.017), rough=0.72, spec=0.30))
    add('rim', dk if clay else simple('Llanta', (0.050, 0.052, 0.055), rough=0.32, metal=0.85, coat=0.6,
                                      coat_rough=0.06))
    add('lip', dk if clay else simple('Aro beadlock', (0.020, 0.020, 0.021), rough=0.45, metal=0.3))
    add('bolt', cl if clay else simple('Pernos', (0.75, 0.75, 0.77), rough=0.22, metal=1.0))
    add('bolt_dark', dk if clay else simple('Perno zincado oscuro', (0.22, 0.22, 0.23), rough=0.38, metal=1.0))
    add('cap', dk if clay else simple('Tapa central', (0.018, 0.018, 0.019), rough=0.42, metal=0.3))
    # disco de acero: mas oscuro y rugoso; con 0,32 / 0,30 reflejaba el barril claro de la llanta y
    # detras de los rayos se veia un plano casi blanco (211) que parecia un hueco
    # disco: fundicion gris con algo de difuso (100 % metalico se veia negro dentro de la rueda: no se
    # leia como disco); detras lleva el guardapolvo oscuro
    add('rotor', dk if clay else simple('Disco freno', (0.30, 0.30, 0.31), rough=0.38, metal=0.7, aniso=0.5))
    add('hat', dk if clay else simple('Campana disco', (0.06, 0.06, 0.06), rough=0.55, metal=0.4))
    orange = bl.srgb(ORANGE)
    add('caliper', cl if clay else simple('Caliper naranja', orange, rough=0.30, coat=0.7, coat_rough=0.05))
    # naranjo de marca medido en la foto (#F06E30). Pintura en polvo satinada sin barniz y con poco
    # brillo (el brillo del banco cenital lo lavaba a #F87E54: se sumaba blanco) y albedo x0,70 (de
    # frente el relleno los iluminaba 1,5 veces de mas). Medido: ganchos dE00 0,7-2,8 en frontal,
    # faro y heroe; "WORK" de la patente 2,8.
    add('orange', cl if clay else simple('Naranja', tuple(0.70 * c for c in orange), rough=0.50, spec=0.15))
    # pasador del enganche: queda en la sombra del parachoques; con el mismo x0,70 salia oscuro
    # (dE00 7-9): albedo completo
    add('orange_pin', cl if clay else simple('Naranja pasador', orange, rough=0.50, spec=0.15))
    # azul de las letras de la patente (#336799): la patente va muy iluminada y salia #387FBF. Con poco
    # brillo (spec 0,1): la patente delantera se inclina con el parachoques (~10 grados hacia arriba) y el
    # brillo de las luces de arriba lavaba el azul a gris (de noche dE00 17; asi 2,3)
    add('blue', cl if clay else simple('Azul', tuple(0.62 * c for c in bl.srgb(BLUE)), rough=0.4, spec=0.10))
    add('alu', cl if clay else simple('Aluminio', (0.86, 0.86, 0.88), rough=0.26, metal=1.0, aniso=0.6))
    add('plate', cl if clay else simple('Patente', (0.82, 0.82, 0.80), rough=0.35, coat=0.5))
    add('hub', dk if clay else simple('Maza', (0.04, 0.04, 0.04), rough=0.5, metal=0.5))
    add('frame', dk if clay else simple('Chasis', (0.018, 0.018, 0.019), rough=0.45, coat=0.3))
    add('grille', dk if clay else plastic_textured('Panal', (0.012, 0.012, 0.013), rough=0.5))
    add('radiator', dk if clay else simple('Radiador', (0.03, 0.03, 0.03), rough=0.6, metal=0.4))
    add('interior', dk if clay else simple('Interior', (0.030, 0.030, 0.032), rough=0.7))
    add('seat', dk if clay else simple('Asiento', (0.025, 0.025, 0.027), rough=0.55, spec=0.4))
    add('tail_red', cl if clay else emissive_lens('Mica roja', (0.6, 0.02, 0.02), (1.0, 0.02, 0.01), 6.0 * on,
                                                  trans=0.85, rough=0.08))
    add('tail_lens', gl if clay else thin_glass('Mica roja foco', (0.62, 0.035, 0.030), f0=0.05))
    add('led_red', cl if clay else emissive_lens('LED rojo', (0.30, 0.02, 0.02), (1.0, 0.02, 0.01), 25.0 * on,
                                                 trans=0.0, rough=0.35))
    add('liner', dk if clay else plastic_textured('Guardaplast', (0.015, 0.015, 0.016), rough=0.8))
    # fondo del proyector: oscuro apagado, encendido llena el lente de luz
    add('proj_glow', dk if clay else emissive_lens('Proyector', (0.035, 0.036, 0.040), (1.0, 0.97, 0.93),
                                                   30.0 * on, trans=0.0, rough=0.22))
    # letras de la parrilla: aluminio satinado (se leen claras sobre el panal negro)
    # (algo de difuso, metalico 0,75: de frente, sin tiras, el aluminio 100 % metalico solo reflejaba
    # el lado de la camara y las letras salian grises, p90 64; ahora 171)
    add('letters', cl if clay else simple('Letras satinadas', (0.72, 0.73, 0.75), rough=0.30, metal=0.75,
                                          aniso=0.3))
    # accesorios: LED de la barra del techo y de los faros auxiliares (apagados aunque se enciendan los
    # faros: tienen su propio interruptor; render_final --barra los enciende), cuerda sintetica del
    # huinche y plastico de las planchas de rescate
    add('led_bar', cl if clay else emissive_lens('LED barra', (0.85, 0.80, 0.55), (1.0, 0.97, 0.92), 0.0,
                                                 trans=0.0, rough=0.30))
    # copas de los focos auxiliares: cromo que se enciende con la barra (render_final --barra). Con
    # solo el chip de 5,6 mm encendido, de noche los focos se veian apagados (1-2 px de luz)
    add('cup_lit', cl if clay else glowing('Copa foco', (0.92, 0.92, 0.93), (1.0, 0.97, 0.92), rough=0.10,
                                           metal=1.0))
    # "blanco del ojo" de los faros: plata satinada con difuso (de aluminio 100 % metalico solo
    # reflejaba el estudio y en el heroe y el frontal se veia gris oscuro, ~62, como ojo de gato)
    add('eye_white', cl if clay else simple('Fondo faro', (0.82, 0.83, 0.85), rough=0.30, metal=0.5))
    # tablas de rescate: nylon naranjo mate (con el naranjo satinado de los ganchos se lavaban a salmon
    # en el heroe: reciben de frente el relleno y el banco cenital)
    add('board', cl if clay else simple('Plastico naranja', tuple(0.70 * c for c in orange), rough=0.65,
                                        spec=0.08))
    add('rope', dk if clay else simple('Cuerda sintetica', (0.020, 0.020, 0.022), rough=0.62, spec=0.30,
                                       aniso=0.4))
    return mats, roles
