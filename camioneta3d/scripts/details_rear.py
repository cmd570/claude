"""details_rear.py - parte trasera (diseno propio): pilares de la caja con focos verticales
(tres barras LED rojas como firma, seccion de retroceso transparente y viraje ambar),
portalon con manilla, camara y letras, patente, parachoques con pisaderas de goma,
enganche y tercera luz de freno."""
import numpy as np
from dims import *
from geo import (MeshData, normalize, sstep, round_polygon, resample_polyline, rounded_rect, poly_area)
from details_front import slab, tube, revolve_local, text_outline_mesh, FONT_BOLD
import body_bed as bb
from body_bed import X_BED_REAR, Z_BED_BOT

MIR = np.diag([1.0, -1.0, 1.0, 1.0])
X_PILLAR = -3.004          # cara trasera del pilar (detras queda el foco)
X_LENS = -3.040            # cara trasera de la mica
Z_LAMP0, Z_LAMP1 = 0.955, 1.418
Z_BUMPER_TOP = 0.804       # tope del parachoques trasero (front_end.rear_bumper)


def bed_y_out(z, x=X_BED_REAR + 0.004):
    """y del costado de la caja (lado izquierdo) a la altura z, junto al borde trasero."""
    M = bb.bed_master()
    zz = np.atleast_1d(np.asarray(z, float))
    v = np.array([M.v_at(x, 2, q, bb.V_BED_SIDE) for q in zz])
    P = M.eval(np.full(len(zz), x), v)
    return P[:, 1]


def y_in(z):
    return 0.806 + 0.030 * sstep((np.asarray(z, float) - 1.05) / 0.36)


def lamp_outline(z0, z1, inset=0.0, r=(0.010, 0.016, 0.016, 0.010), n=24):
    """Contorno (y, z) de un tramo del foco entre z0 y z1: borde interior inclinado y
    borde exterior que sigue el costado de la caja (6 mm adentro)."""
    zs = np.linspace(z0 + inset, z1 - inset, n)
    yo = bed_y_out(zs) - 0.006 - inset
    yi = y_in(zs) + inset
    pts = np.vstack([np.stack([yi, zs], -1), np.stack([yo[::-1], zs[::-1]], -1)])
    rad = np.zeros(len(pts))
    rad[[0, n - 1, n, 2 * n - 1]] = r
    return round_polygon(pts, list(rad), n_arc=6)


def lamp_frame(x):
    """Marco (o, eu, ev, ez) para extruir en (y, z) hacia atras (-x)."""
    return (np.array([x, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), np.array([-1.0, 0, 0]))


def taillight(md, R):
    # carcasa negra (detras de las micas)
    hous = lamp_outline(Z_LAMP0, Z_LAMP1)
    slab(md, hous, lamp_frame(X_PILLAR + 0.006), 0.0, 0.012, R['black_gloss'])
    # tramos: rojo (arriba), retroceso (transparente), viraje (ambar)
    secs = (('red', 1.128, Z_LAMP1), ('rev', 1.041, 1.122), ('amb', Z_LAMP0, 1.035))
    for kind, z0, z1 in secs:
        o = lamp_outline(z0, z1)
        mat = {'red': R['tail_lens'], 'rev': R['lens'], 'amb': R['amber']}[kind]
        slab(md, o, lamp_frame(X_PILLAR - 0.004), 0.0, X_PILLAR - 0.004 - X_LENS, mat, bevel=0.009, bevel_n=4)
        # reflector cromado al fondo del tramo
        slab(md, lamp_outline(z0, z1, inset=0.006), lamp_frame(X_PILLAR - 0.006), 0.0, 0.0015, R['chrome'])
    # separadores negros entre tramos
    for zc in (1.125, 1.038):
        sep = lamp_outline(zc - 0.003, zc + 0.003, r=(0.001, 0.001, 0.001, 0.001), n=6)
        slab(md, sep, lamp_frame(X_PILLAR - 0.004), 0.0, X_PILLAR - 0.004 - X_LENS + 0.0005, R['black_gloss'],
             bevel=0.002)
    # tres barras LED (firma de la marca, igual que las tres luces de galibo del frente)
    for zb in (1.352, 1.272, 1.192):
        yi_, yo_ = float(y_in(zb)) + 0.016, float(bed_y_out(zb)[0]) - 0.022
        bar = rounded_rect(yo_ - yi_, 0.016, 0.008, n_corner=6, center=((yi_ + yo_) / 2, zb))
        slab(md, bar, lamp_frame(X_PILLAR - 0.008), 0.0, 0.016, R['led_red'], bevel=0.003)
        slab(md, rounded_rect(yo_ - yi_ + 0.012, 0.030, 0.014, n_corner=6, center=((yi_ + yo_) / 2, zb)),
             lamp_frame(X_PILLAR - 0.007), 0.0, 0.002, R['black_gloss'])
    # retroceso: dos copas cromadas con LED
    for yc in (0.845, 0.915):
        c = np.array([X_PILLAR - 0.008, yc, 1.0815])
        revolve_local(md, [(0.0, 0.0), (0.012, 0.001), (0.024, 0.010), (0.026, 0.014)], c, [-1.0, 0, 0],
                      R['chrome'], n=28, flip=True)
        slab(md, rounded_rect(0.006, 0.006, 0.001), (c + np.array([-0.002, 0, 0]), np.array([0, 1.0, 0]),
                                                     np.array([0, 0, 1.0]), np.array([-1.0, 0, 0])),
             0.0, 0.0015, R['led'])


def pillar(md, R):
    """Cierra la esquina entre el costado de la caja y el portalon (color carroceria).
    Termina justo sobre el parachoques (tope a 0,804 m): mas abajo asomaba por el costado
    del parachoques como una barra negra."""
    zs = np.linspace(Z_BUMPER_TOP + 0.008, Z_RAIL - 0.008, 30)
    yo = bed_y_out(zs) - 0.045
    poly = np.vstack([np.stack([np.full(len(zs), 0.797), zs], -1), np.stack([yo[::-1], zs[::-1]], -1)])
    poly = round_polygon(np.array([poly[0], poly[len(zs) - 1], poly[len(zs)], poly[-1]]),
                         [0.004, 0.006, 0.006, 0.004], n_arc=4)
    slab(md, poly, lamp_frame(X_PILLAR + 0.012), 0.0, 0.012, R['paint'], bevel=0.003)
    # remate arriba del foco: cierra el extremo de la tapa de baranda
    zs = np.linspace(Z_LAMP1 + 0.004, Z_RAIL - 0.003, 8)
    yo = bed_y_out(zs) - 0.010
    top = np.vstack([np.stack([np.full(len(zs), 0.797), zs], -1), np.stack([yo[::-1], zs[::-1]], -1)])
    rad = np.zeros(len(top))
    rad[[0, len(zs) - 1, len(zs), 2 * len(zs) - 1]] = [0.003, 0.004, 0.006, 0.003]
    slab(md, round_polygon(top, list(rad), n_arc=4), lamp_frame(X_PILLAR + 0.010), 0.0, 0.012, R['paint'],
         bevel=0.004)


def tailgate_details(md, R, Mt, text='TECHNICAL'):
    """Mt: maestra del portalon (st = y, v por pieza; sale de body_bed.tailgate)."""
    def SN(y, z):
        y = np.atleast_1d(np.asarray(y, float))
        z = np.atleast_1d(np.asarray(z, float))
        v = np.array([Mt.v_at(a, 2, b, (0.2, 8.9)) for a, b in zip(y, z)])
        P = Mt.eval(y, v)
        N = Mt.normal(y, v)
        return P, N

    # manilla: cuenca negra brillante con la manilla y la camara encima
    P, N = SN(0.0, 1.372)
    P, N = P[0], N[0]
    eu = np.array([0, -1.0, 0])
    ez = normalize(np.cross(N, eu))
    if ez[2] < 0:
        ez = -ez
    slab(md, rounded_rect(0.300, 0.082, 0.030, n_corner=8), (P, eu, ez, N), -0.006, 0.004, R['black_gloss'],
         bevel=0.0025)
    slab(md, rounded_rect(0.230, 0.030, 0.012, n_corner=6, center=(0, -0.012)), (P, eu, ez, N), 0.003, 0.012,
         R['black'], bevel=0.003)
    cam = P + 0.022 * ez + 0.0045 * N
    revolve_local(md, [(0.0, 0.004), (0.006, 0.0035), (0.0085, 0.0)], cam, N, R['glass_dark'], n=24)
    revolve_local(md, [(0.0085, 0.0005), (0.011, 0.0), (0.011, -0.004)], cam, N, R['chrome'], n=24)
    # letras grandes en relieve, curvadas segun la superficie. Aluminio satinado como las de la
    # parrilla: del color de la carroceria la luz cenital se comia los trazos horizontales
    # (la C se leia G y la L como I)
    V, Fc = text_outline_mesh(text, FONT_BOLD, 0.115 / 0.727, 0.005, bevel=0.0012, spacing=1.25)
    V[:, 1] -= 0.5 * (V[:, 1].max() + V[:, 1].min())
    V[:, 0] -= 0.5 * (V[:, 0].max() + V[:, 0].min())
    w = float(V[:, 0].max() - V[:, 0].min())
    if w > 1.10:
        V[:, :2] *= 1.10 / w
    y = -V[:, 0]
    z = 1.180 + V[:, 1]
    P, N = SN(y, z)
    W = P + (V[:, 2] - V[:, 2].min() - 0.001)[:, None] * N
    F2 = [f[::-1] for f in Fc]          # x se espejo al pasar a -y
    md.add(W, F2, None, R['letters'])
    return w


def tailgate_cap(md, R, Mt):
    """Tapa de plastico negro texturado sobre el canto de arriba del portalon (como las de las
    camionetas de trabajo): envuelve la esquina de arriba y el canto inclinado y se dobla hacia la
    caja. Sin ella el canto (pintura) reflejaba la parte alta de la tira suave y en la cola quedaba
    blanco como el fondo: el poste trasero de la parrilla de carga se veia flotando sobre el portalon.
    Mt: maestra del portalon (body_bed.tailgate)."""
    from geo import grid_with_rolls, roll_profile
    T = 0.0025                                     # separacion de la pintura (espesor de la tapa)
    yl = 0.792 - GAP / 2 - ROLL_R - 0.004          # 4 mm adentro de los cantos laterales del portalon
    v_lo = Mt.v_at(0.0, 2, 1.421, (6.0, 8.5))      # 8 mm sobre la cuenca de la manilla (tope a 1,413)
    v_hi = 9.0                                     # canto de arriba (Z_RAIL), donde el portalon se dobla
    vv = Mt.v[(Mt.v > v_lo + 1e-6) & (Mt.v < v_hi - 1e-6)]
    lv = np.concatenate([[v_lo], vv, [v_hi]])
    ys = np.linspace(-yl, yl, 200)
    Y, V = np.meshgrid(ys, lv, indexing='ij')
    N = Mt.normal(Y, V)
    P = Mt.eval(Y, V) + T * N
    close = roll_profile(0.0012, 90.0, T + 0.0006, 3)          # los bordes bajan hasta la pintura
    rolls = {'b0': close, 'a0': close, 'a1': close,
             'b1': roll_profile(0.003 + T, 95.0, 0.020, 5)}     # concentrico con el doblez del portalon
    grid_with_rolls(P, N, rolls, md, R['black'])


def plate(md, R, P, eu, ez, N, w=0.360, h=0.130):
    fr = rounded_rect(w + 0.016, h + 0.016, 0.010, n_corner=5)
    slab(md, fr, (P - 0.006 * N, eu, ez, N), 0.0, 0.006, R['black_gloss'], bevel=0.0015)
    slab(md, rounded_rect(w, h, 0.006, n_corner=5), (P, eu, ez, N), 0.0, 0.0012, R['plate'], bevel=0.0004,
         bevel_n=1)
    V, Ft = text_outline_mesh('TECHNICAL', FONT_BOLD, 0.050 / 0.727, 0.0006, bevel=0.0, spacing=1.05)
    V[:, 0] -= 0.5 * (V[:, 0].max() + V[:, 0].min())
    V[:, 1] -= 0.5 * (V[:, 1].max() + V[:, 1].min())
    V[:, :2] *= min(1.0, (w - 0.05) / (V[:, 0].max() - V[:, 0].min()))
    md.add(P + V[:, 0:1] * eu + (V[:, 1:2] + 0.018) * ez + (0.0016 + V[:, 2:3]) * N, Ft, None, R['blue'])
    V2, F2 = text_outline_mesh('WORK', FONT_BOLD, 0.030 / 0.727, 0.0006, bevel=0.0, spacing=1.6)
    V2[:, 0] -= 0.5 * (V2[:, 0].max() + V2[:, 0].min())
    V2[:, 1] -= 0.5 * (V2[:, 1].max() + V2[:, 1].min())
    md.add(P + V2[:, 0:1] * eu + (V2[:, 1:2] - 0.035) * ez + (0.0016 + V2[:, 2:3]) * N, F2, None, R['orange'])
    for du in (-0.13, 0.13):
        c = P + du * eu + 0.050 * ez + 0.0012 * N
        revolve_local(md, [(0.0, 0.004), (0.006, 0.0035), (0.0075, 0.0)], c, N, R['chrome'], n=24)


def bumper_details(md, R):
    xf = X_REAR - 0.010           # cara del parachoques (sale ~10 mm sobre la linea base)
    N = np.array([-1.0, 0, 0])
    eu = np.array([0, -1.0, 0])
    ez = np.array([0, 0, 1.0])
    # nicho y patente
    P = np.array([xf, 0.0, 0.715])
    slab(md, rounded_rect(0.420, 0.170, 0.016, n_corner=6), (P, eu, ez, N), -0.004, 0.005, R['black'],
         bevel=0.002)
    plate(md, R, P + 0.0065 * N, eu, ez, N)
    # luces de patente
    for du in (-0.09, 0.09):
        slab(md, rounded_rect(0.040, 0.008, 0.0035), (P + du * eu + 0.0765 * ez, eu, ez, N), 0.003, 0.0068,
             R['lens'])
    # sensores de estacionamiento
    for yy in (-0.62, -0.30, 0.30, 0.62):
        c = np.array([X_REAR - 0.012, yy, 0.600])
        revolve_local(md, [(0.0, 0.0035), (0.0105, 0.003), (0.0115, 0.0), (0.0115, -0.004)], c, N, R['black'], n=24)
    # pisaderas de goma sobre el parachoques (centro y esquinas)
    for yc, w in ((0.0, 0.62), (0.785, 0.20), (-0.785, 0.20)):
        pad = rounded_rect(0.074, w, 0.016, n_corner=6, center=(X_REAR + 0.048, yc))
        slab(md, pad, (np.array([0, 0, 0.804]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]),
                       np.array([0, 0, 1.0])), -0.002, 0.004, R['black'], bevel=0.0015)
        for k in range(int(w / 0.030)):
            yy = yc - w / 2 + 0.015 + k * 0.030
            rib = rounded_rect(0.058, 0.008, 0.003, n_corner=3, center=(X_REAR + 0.048, yy))
            slab(md, rib, (np.array([0, 0, 0.808]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]),
                           np.array([0, 0, 1.0])), 0.0, 0.003, R['black'], bevel=0.001)
    # enganche: receptor cuadrado de 2", pasador y argollas de cadena
    zc = 0.452
    sec = rounded_rect(0.064, 0.064, 0.006, n_corner=4)
    tube(md, np.array([[X_REAR + 0.020, 0, zc], [X_REAR + 0.210, 0, zc]]), np.array([0, 0, 1.0]), sec, R['frame'])
    slab(md, rounded_rect(0.052, 0.052, 0.004), (np.array([X_REAR + 0.019, 0, zc]), np.array([0, 1.0, 0]),
                                                 np.array([0, 0, 1.0]), np.array([-1.0, 0, 0])),
         -0.002, 0.0005, R['black'])
    tube(md, np.array([[X_REAR + 0.060, -0.050, zc], [X_REAR + 0.060, 0.050, zc]]), np.array([0, 0, 1.0]),
         np.stack([0.0065 * np.cos(np.linspace(0, 6.28, 14, endpoint=False)),
                   0.0065 * np.sin(np.linspace(0, 6.28, 14, endpoint=False))], -1), R['chrome'])
    for s in (1, -1):
        c = np.array([X_REAR + 0.090, s * 0.070, zc - 0.035])
        ang = np.linspace(0, 2 * np.pi, 40)
        path = c + np.stack([0.022 * np.cos(ang), np.zeros_like(ang), 0.022 * np.sin(ang)], -1)
        tube(md, path[:-1], np.array([0, 1.0, 0]), np.stack([0.006 * np.cos(np.linspace(0, 6.28, 12, endpoint=False)),
                                                            0.006 * np.sin(np.linspace(0, 6.28, 12, endpoint=False))], -1),
             R['orange_pin'], closed_path=True)


def third_brake_light(md, R):
    x = X_CAB_BACK - 0.004
    z = 1.918
    o = np.array([x, 0, z])
    fr = (o, np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), np.array([-1.0, 0, 0]))
    slab(md, rounded_rect(0.420, 0.034, 0.012, n_corner=6), fr, -0.004, 0.010, R['black_gloss'], bevel=0.003)
    slab(md, rounded_rect(0.300, 0.014, 0.006, n_corner=4), fr, 0.008, 0.014, R['tail_lens'], bevel=0.002)
    slab(md, rounded_rect(0.290, 0.006, 0.003, n_corner=3), fr, 0.009, 0.011, R['led_red'])
    for yy in (-0.180, 0.180):     # luces de carga
        slab(md, rounded_rect(0.040, 0.014, 0.006, center=(yy, 0)), fr, 0.008, 0.014, R['lens'], bevel=0.002)


def build_all(md, R, Mt, text='TECHNICAL'):
    left = MeshData()
    pillar(left, R)
    taillight(left, R)
    md.merge(left)
    md.merge(left.transformed(MIR))
    w = tailgate_details(md, R, Mt, text)
    bumper_details(md, R)
    third_brake_light(md, R)
    return w
