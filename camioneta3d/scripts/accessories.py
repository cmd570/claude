"""accessories.py - accesorios todo terreno (diseno propio): guia del cabrestante con gancho,
barra LED de techo, focos de pilar A, snorkel, parrilla de carga en la caja con tablas de
rescate y bidon.

Todas las piezas son genericas (sin marcas). Medidas tomadas de accesorios reales tipicos:
guia de cabrestante "hawse" de 254 mm (10") con ranura de 152 x 32 mm, cuerda sintetica de
10 mm, barra LED curva de doble fila de ~1,3 m, focos cubicos de 3" (76 mm) en los pilares A,
snorkel de seccion ~90 x 110 mm y tablas de rescate de ~1,15 x 0,33 m."""
import numpy as np
from dims import *
from geo import (normalize, sstep, rounded_rect, resample_polyline, round_polygon, poly_area,
                 grid_faces, orient_grid_faces, triangulate)
from details_front import slab, tube, revolve_local, basis
import details_front as dfr


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------
def _outward(L):
    """Normales 2D hacia afuera de un lazo (cualquier sentido)."""
    L = np.asarray(L, float)
    t = normalize(np.roll(L, -1, 0) - np.roll(L, 1, 0))
    n = np.stack([t[:, 1], -t[:, 0]], -1)
    return n if poly_area(L) > 0 else -n


def ring_slab(md, outer, holes, frame, z0, z1, mat, bevel=0.0, hole_bevel=0.0, bevel_n=4):
    """Placa con agujeros (p. ej. la guia con su ranura): contorno y agujeros 2D (u, v) extruidos de
    z0 a z1 en el marco (o, eu, ev, ez). Solo se redondean los cantos de la cara de adelante (z1):
    el de afuera con `bevel` y el de cada agujero con `hole_bevel` (embudo)."""
    o, eu, ev, ez = [np.asarray(a, float) for a in frame]

    def at(Q, z):
        return o + Q[:, 0:1] * eu + Q[:, 1:2] * ev + z * ez

    loops = [(np.asarray(outer, float), bevel, -1.0)] + [(np.asarray(h, float), hole_bevel, 1.0)
                                                          for h in holes]
    Vs, Fs, front, back = [], [], [], []
    nv = 0
    for L, r, s in loops:
        no = _outward(L)
        k = len(L)
        rings = [at(L, z0)]
        if r > 0:
            for i in range(bevel_n + 1):
                a = np.pi / 2 * i / bevel_n
                rings.append(at(L + s * r * (1 - np.cos(a)) * no, z1 - r * (1 - np.sin(a))))
            front.append(L + s * r * no)
        else:
            rings.append(at(L, z1))
            front.append(L)
        back.append(L)
        V = np.vstack(rings)
        for a in range(len(rings) - 1):
            for i in range(k):
                i2 = (i + 1) % k
                Fs.append([nv + a * k + i, nv + a * k + i2, nv + (a + 1) * k + i2, nv + (a + 1) * k + i])
        Vs.append(V)
        nv += len(V)
    Vw = np.vstack(Vs)
    # caras de adelante y de atras (triangulacion con agujeros, sin puntos nuevos en los bordes)
    for loops2d, z in ((front, z1), (back, z0)):
        pts, tris, nb = triangulate(loops2d[0], loops2d[1:])
        W = at(pts, z)
        base = len(Vw)
        Vw = np.vstack([Vw, W])
        for t in tris:
            Fs.append([base + int(t[0]), base + int(t[1]), base + int(t[2])])
    # orientar: paredes hacia afuera del material, caras segun ez
    Fo = []
    cen2 = np.asarray(outer, float).mean(0)
    for f in Fs:
        p = Vw[f]
        g = np.cross(p[1] - p[0], p[2] - p[0])
        c = p.mean(0)
        dz = np.dot(c - o, ez)
        if abs(np.dot(normalize(g), ez)) > 0.9:            # cara plana
            want = ez if dz > 0.5 * (z0 + z1) else -ez
        else:                                                # pared: lejos del centro de su lazo
            cu = np.array([np.dot(c - o, eu), np.dot(c - o, ev)])
            # el lazo mas cercano decide
            best, sgn = 1e9, 1.0
            for L, r, s in loops:
                d = np.min(np.hypot(*(L - cu).T))
                if d < best:
                    best, Lc, sgn = d, L, s
            ctr = Lc.mean(0)
            w2 = (cu - ctr) * (-sgn)          # contorno: hacia afuera; agujero: hacia su centro
            want = w2[0] * eu + w2[1] * ev
        Fo.append(list(f) if np.dot(g, want) >= 0 else list(f)[::-1])
    md.add(Vw, Fo, None, mat)


def _bolt(md, mi, c, n, r=0.0062, h=0.0045, mat='bolt'):
    """Cabeza de perno allen con golilla."""
    revolve_local(md, [(0.0, h), (r * 0.62, h), (r * 0.62, h - 0.0022), (r * 0.40, h - 0.0022),
                       (r * 0.40, h - 0.0026), (r * 0.88, h - 0.0026), (r, h - 0.0008), (r, 0.0012),
                       (r * 1.35, 0.0012), (r * 1.35, 0.0)], c, n, mi[mat], n=28)


# ---------------------------------------------------------------------------
# cabrestante: guia "hawse" de aluminio, cuerda sintetica, tope y gancho naranja
# ---------------------------------------------------------------------------
def winch(md, mi):
    P, N, nout = dfr.bumper_point(0.0, 0.626)
    eu = normalize(np.cross([0, 0, 1.0], N))
    ev = normalize(np.cross(N, eu))
    if ev[2] < 0:
        ev, eu = -ev, -eu
    fr = (P, eu, ev, N)
    # placa de montaje negra (sale del parachoques) con cuatro pernos
    slab(md, rounded_rect(0.300, 0.098, 0.014, n_corner=6), fr, -0.012, 0.005, mi['black_gloss'],
         bevel=0.0025, bevel_n=3)
    for du, dv in ((-0.136, 0.033), (0.136, 0.033), (-0.136, -0.033), (0.136, -0.033)):
        _bolt(md, mi, P + du * eu + dv * ev + 0.005 * N, N, r=0.0050)
    # guia: placa de 254 x 74 mm, 22 mm de espesor, ranura de 152 x 32 con embudo de 11 mm
    outer = rounded_rect(0.254, 0.074, 0.030, n_corner=12)
    slot = rounded_rect(0.152, 0.032, 0.0159, n_corner=12)
    ring_slab(md, outer, [slot], fr, 0.005, 0.027, mi['alu'], bevel=0.0035, hole_bevel=0.0105)
    for du in (-0.104, 0.104):
        _bolt(md, mi, P + du * eu + 0.027 * N, N, r=0.0068, mat='chrome')
    # fondo de la ranura: rodillo/tambor oscuro (no se ve el interior del parachoques)
    slab(md, rounded_rect(0.170, 0.050, 0.020, n_corner=6), fr, -0.030, -0.010, mi['chrome_dark'])
    # cuerda (10 mm) horizontal desde el fondo de la ranura hasta el tope
    f = normalize(np.array([N[0], N[1], 0.0]))
    up = np.array([0, 0, 1.0])
    c0 = P + 0.016 * N
    d_face = 0.011 + 0.006      # el tope queda delante de la cara inclinada de la guia
    p_st = c0 + 0.011 * N + d_face * f
    rope = np.array([c0 - 0.040 * f + t * (p_st + 0.004 * f - (c0 - 0.040 * f)) for t in np.linspace(0, 1, 16)])
    circ = np.stack([np.cos(np.linspace(0, 2 * np.pi, 20, endpoint=False)),
                     np.sin(np.linspace(0, 2 * np.pi, 20, endpoint=False))], -1) * 0.0050
    tube(md, rope, np.tile(up, (len(rope), 1)), circ, mi['rope'])
    # tope de goma (cilindro redondeado de 38 mm) y casquillo de aluminio
    revolve_local(md, [(0.0, 0.0), (0.012, 0.0), (0.019, 0.006), (0.019, 0.034), (0.016, 0.040),
                       (0.0, 0.040)], p_st, f, mi['rubber'], n=32, rad=[0, 0.003, 0.004, 0.004, 0.003, 0])
    revolve_local(md, [(0.0, 0.040), (0.011, 0.040), (0.011, 0.052), (0.0, 0.052)], p_st, f, mi['alu'], n=28,
                  rad=[0, 0.002, 0.002, 0])
    # gancho forjado naranja colgando del pasador (plano girado 28 grados hacia el costado, para que
    # su forma de J se lea en el 3/4 y de frente)
    pin = p_st + 0.064 * f
    lat = normalize(np.cross(up, f))
    a = np.radians(28.0)
    ga = normalize(np.cos(a) * lat + np.sin(a) * f)       # eje horizontal del plano del gancho
    gn = normalize(np.cross(ga, up))                      # normal del plano
    # horquilla: bloque con pasador cromado
    clev = (pin, ga, up, gn)
    slab(md, rounded_rect(0.024, 0.030, 0.008, n_corner=5, center=(0.0, -0.004)), clev, -0.012, 0.012,
         mi['orange'], bevel=0.0025, bevel_n=2)
    revolve_local(md, [(0.0, -0.016), (0.0045, -0.016), (0.0045, 0.016), (0.0, 0.016)], pin, gn, mi['chrome'],
                  n=20, rad=[0, 0.001, 0.001, 0])
    # cuerpo del gancho (J): cana, taza y punta afilada
    ang = np.linspace(np.pi, 2.15 * np.pi, 46)
    Rb = 0.023
    cb = np.array([0.023, -0.062])
    shank = np.stack([np.zeros(10), np.linspace(-0.016, -0.062, 10)], -1)
    bowl = cb + Rb * np.stack([np.cos(ang), np.sin(ang)], -1)
    pts2 = np.vstack([shank[:-1], bowl])
    pts2 = resample_polyline(pts2, 60)
    path = pin + pts2[:, 0:1] * ga + pts2[:, 1:2] * up
    sizes = np.interp(np.linspace(0, 1, 60), [0, 0.55, 0.85, 1.0], [1.0, 1.0, 0.78, 0.42])
    secs = []
    base_sec = rounded_rect(0.017, 0.013, 0.0045, n_corner=4)
    # barrido con seccion que se afina: se arma a mano (tube usa una seccion fija)
    from geo import frames_along
    T, Nn, B = frames_along(path, np.tile(gn, (len(path), 1)))
    ring = np.array([path[i] + sizes[i] * (base_sec[:, 0:1] * Nn[i] + base_sec[:, 1:2] * B[i])
                     for i in range(len(path))])
    Vg = ring.reshape(-1, 3)
    Fg = grid_faces(ring.shape[0], ring.shape[1], closed_b=True)
    Ng = (ring - path[:, None, :]).reshape(-1, 3)
    Fg = orient_grid_faces(Vg, normalize(Ng), Fg)
    md.add(Vg, Fg, None, mi['orange'])
    for k, sgn in ((0, -1.0), (len(path) - 1, 1.0)):
        Vc = np.vstack([ring[k], path[k][None]])
        m = len(ring[k])
        Fc = orient_grid_faces(Vc, np.tile(T[k] * sgn, (m + 1, 1)), [[i, (i + 1) % m, m] for i in range(m)])
        md.add(Vc, Fc, None, mi['orange'])
    # pestillo de seguridad: lamina cromada de la cana a la punta
    l0 = pin + 0.006 * ga - 0.022 * up
    l1 = path[-1] - 0.004 * up - 0.002 * ga
    lp = np.array([l0 + t * (l1 - l0) + 0.004 * np.sin(np.pi * t) * up for t in np.linspace(0, 1, 12)])
    tube(md, lp, np.tile(gn, (len(lp), 1)), rounded_rect(0.0016, 0.0060, 0.0007, n_corner=2), mi['chrome'])


# ---------------------------------------------------------------------------
# barra LED curva sobre el techo (doble fila, ~1,3 m)
# ---------------------------------------------------------------------------
LB_HALF = 0.640       # media cuerda de la barra
LB_Z = 2.052          # centro de la carcasa (~3 cm sobre el techo al centro)


def lb_x(y):
    """x del frente de la barra (curva en planta, sigue el cabezal del parabrisas)."""
    return 0.462 - 0.085 * (np.asarray(y, float) / LB_HALF) ** 2


def _roof_z(x, y):
    import body_cab as bc
    M = bc.greenhouse_master()
    vv = np.linspace(1.0, 4.0, 600)
    P = M.eval(np.full(len(vv), x), vv)
    o = np.argsort(P[:, 1])
    return float(np.interp(y, P[o, 1], P[o, 2]))


def _frames_h(path):
    """Tangente, adelante (horizontal) y arriba de una curva horizontal."""
    T = normalize(np.gradient(path, axis=0))
    up = np.array([0, 0, 1.0])
    f = normalize(np.cross(T, up))
    if f[len(f) // 2, 0] < 0:
        f = -f
    return T, f, np.tile(up, (len(path), 1))


def light_bar(md, mi):
    n = 241
    ys = np.linspace(-LB_HALF, LB_HALF, n)
    path = resample_polyline(np.stack([lb_x(ys), ys, np.full(n, LB_Z)], -1), n)
    T, f, up = _frames_h(path)
    # carcasa en "C" (a = arriba, b = adelante): bisel delantero de 7 mm arriba y abajo, fondo a 13 mm
    C = np.array([(0.041, 0.000), (0.041, -0.046), (0.030, -0.070), (-0.030, -0.070), (-0.041, -0.046),
                  (-0.041, 0.000), (-0.0345, 0.000), (-0.0345, -0.013), (0.0345, -0.013), (0.0345, 0.000)])
    Cr = round_polygon(C, [0.0025, 0.012, 0.016, 0.016, 0.012, 0.0025, 0.0015, 0.002, 0.002, 0.0015], n_arc=6)
    # tube(): el primer eje de la seccion sigue `up`, el segundo es T x up = adelante
    tube(md, path, up, Cr, mi['black'], caps=False)
    # aletas de disipacion en la espalda (cada 14 mm)
    L = float(np.sum(np.linalg.norm(np.diff(path, axis=0), axis=1)))
    s_all = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    fin = round_polygon(np.array([(-0.062, 0.030), (-0.084, 0.024), (-0.084, -0.024), (-0.062, -0.030)]),
                        [0, 0.006, 0.006, 0], n_arc=4)
    fin = np.vstack([fin, [(-0.058, -0.030), (-0.058, 0.030)]])
    for s in np.arange(0.030, L - 0.029, 0.014):
        i = int(np.searchsorted(s_all, s))
        o = path[i]
        slab(md, fin, (o, f[i], up[i], T[i]), -0.00125, 0.00125, mi['black'])
    # copas de reflector cromadas con su chip, dos filas
    for s in np.arange(0.045, L - 0.044, 0.0325):
        i = int(np.searchsorted(s_all, s))
        for a in (-0.0168, 0.0168):
            c = path[i] + a * up[i] - 0.013 * f[i]
            revolve_local(md, [(0.0152, 0.0115), (0.0128, 0.0075), (0.0088, 0.0032), (0.0040, 0.0006),
                               (0.0, 0.0)], c, f[i], mi['chrome'], n=24, flip=True)
            revolve_local(md, [(0.0, 0.0016), (0.0030, 0.0016), (0.0030, 0.0004), (0.0, 0.0004)], c, f[i],
                          mi['led_bar'], n=12, flip=True)
    # mica: lamina curva entre los biseles
    A = np.linspace(-0.0350, 0.0350, 4)
    G = path[:, None, :] + A[None, :, None] * up[:, None, :] - 0.0012 * f[:, None, :]
    Ng = np.repeat(f[:, None, :], len(A), 1)
    Fg = orient_grid_faces(G.reshape(-1, 3), Ng.reshape(-1, 3), grid_faces(n, len(A)))
    md.add(G.reshape(-1, 3), Fg, Ng.reshape(-1, 3), mi['lens'])
    # tapas de los extremos con la pata que baja al techo (placa de 6 mm) y su pie de goma
    for k, sgn in ((0, -1.0), (n - 1, 1.0)):
        o = path[k]
        t = T[k] * sgn
        xr, yr = o[0] - 0.035 * f[k][0], o[1] - 0.035 * f[k][1]
        zr = _roof_z(xr, yr)
        drop = LB_Z - zr
        # contorno en (adelante, arriba): tapa + pata trapezoidal hasta el techo
        cap = np.array([(0.003, 0.044), (-0.074, 0.044), (-0.074, 0.0), (-0.058, -drop + 0.010),
                        (-0.016, -drop + 0.010), (0.003, -0.030)])
        cap = round_polygon(cap, [0.010, 0.016, 0.004, 0.006, 0.006, 0.010], n_arc=5)
        slab(md, cap, (o, f[k], up[k], t), -0.004, 0.006, mi['black'], bevel=0.0015)
        # perno de giro (permite apuntar la barra)
        _bolt(md, mi, o - 0.035 * f[k] + 0.006 * t, t, r=0.0075, mat='bolt_dark')
        # pie sobre el techo
        pc = o - 0.037 * f[k] - (drop - 0.006) * up[k] + 0.001 * t
        foot = rounded_rect(0.070, 0.060, 0.012, n_corner=5)
        slab(md, foot, (np.array([pc[0], pc[1], zr - 0.002]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]),
                        np.array([0, 0, 1.0])), 0.0, 0.010, mi['rubber'], bevel=0.003)


# ---------------------------------------------------------------------------
# focos auxiliares en la base de los pilares A (cubos de 3")
# ---------------------------------------------------------------------------
def _fender_top_z(x, y):
    import body_front as bf
    M = bf.fender_master()
    vv = np.linspace(5.0, 9.0, 500)
    P = M.eval(np.full(len(vv), x), vv)
    o = np.argsort(P[:, 1])
    return float(np.interp(y, P[o, 1], P[o, 2]))


def ditch_light(md, mi, side=1):
    s = side
    xb, yb = 1.330, s * 0.915
    zb = _fender_top_z(xb, abs(yb))
    up = np.array([0, 0, 1.0])
    yaw = np.radians(14.0) * s                    # apuntados hacia afuera
    f = np.array([np.cos(yaw), np.sin(yaw), 0.0])
    lat = normalize(np.cross(up, f))              # hacia la izquierda del foco
    c = np.array([xb, yb, zb + 0.112])            # centro del cubo
    # base atornillada al guardabarros y poste
    slab(md, rounded_rect(0.080, 0.050, 0.010, n_corner=5), (np.array([xb, yb, zb - 0.001]), f, lat, up),
         0.0, 0.006, mi['black'], bevel=0.0018)
    for du in (-0.026, 0.026):
        _bolt(md, mi, np.array([xb, yb, zb + 0.005]) + du * f, up, r=0.0048, mat='bolt_dark')
    # escuadra en L de pletina de 5 mm (como las que se apernan a la bisagra del capot): sube desde la
    # base y recibe la horquilla con un perno (un poste delgado se veia fragil)
    yk_bot = 0.112 - 0.050 - 0.003
    plate = np.array([(-0.034, 0.004), (0.034, 0.004), (0.018, yk_bot + 0.004), (-0.018, yk_bot + 0.004)])
    plate = round_polygon(plate, [0.004, 0.004, 0.008, 0.008], n_arc=5)
    slab(md, plate, (np.array([xb, yb, zb]), f, up, lat), -0.0025, 0.0025, mi['black'], bevel=0.0010)
    for sl in (-1, 1):       # nervios de refuerzo a los dos lados
        rib = np.array([(-0.004, 0.006), (0.004, 0.006), (0.0015, yk_bot - 0.004), (-0.0015, yk_bot - 0.004)])
        slab(md, rib, (np.array([xb, yb, zb]) + sl * 0.0025 * lat, f, up, sl * lat), 0.0, 0.006, mi['black'])
    slab(md, rounded_rect(0.050, 0.030, 0.006, n_corner=4),
         (np.array([xb, yb, zb]) + yk_bot * up, f, lat, up), -0.004, 0.0035, mi['black'], bevel=0.0012)
    # horquilla (pletina 25 x 6 mm) por debajo y los costados del cubo
    yk = np.array([(-0.047, 0.004), (-0.047, -0.050), (0.047, -0.050), (0.047, 0.004)])
    yk = resample_polyline(round_polygon(yk, [0, 0.010, 0.010, 0], n_arc=8, closed=False), 40)
    pathk = c[None] + yk[:, 0:1] * lat + yk[:, 1:2] * up
    tube(md, pathk, np.tile(f, (len(pathk), 1)), rounded_rect(0.025, 0.006, 0.0022, n_corner=3), mi['black'])
    for sl in (-1, 1):
        _bolt(md, mi, c + sl * 0.050 * lat, sl * lat, r=0.0085, mat='bolt_dark')
    # cuerpo del cubo con aletas atras
    fr = (c, lat, up, f)
    # (la caja termina detras del fondo de las copas: cerrada hasta el bisel, su cara de adelante tapaba
    # copas y LED y el foco se veia apagado de noche) y un marco abierto entre el fondo y el bisel
    slab(md, rounded_rect(0.076, 0.076, 0.012, n_corner=6), fr, -0.050, -0.012, mi['black'], bevel=0.004)
    ring_slab(md, rounded_rect(0.076, 0.076, 0.012, n_corner=6), [rounded_rect(0.062, 0.062, 0.007, n_corner=6)],
              fr, -0.0125, 0.004, mi['black'], bevel=0.0015)
    for a in np.linspace(-0.027, 0.027, 6):
        slab(md, rounded_rect(0.066, 0.0035, 0.0015, n_corner=2, center=(0.0, a)), fr, -0.062, -0.049,
             mi['black'])
    # bisel delantero, fondo cromado oscuro, 4 copas con LED y mica
    ring_slab(md, rounded_rect(0.074, 0.074, 0.011, n_corner=6), [rounded_rect(0.060, 0.060, 0.007, n_corner=6)],
              fr, 0.004, 0.009, mi['black_gloss'], bevel=0.0015)
    slab(md, rounded_rect(0.0615, 0.0615, 0.007, n_corner=6), fr, -0.010, -0.008, mi['chrome_dark'])
    for du in (-0.0148, 0.0148):
        for dv in (-0.0148, 0.0148):
            cc = c + du * lat + dv * up - 0.008 * f
            revolve_local(md, [(0.0138, 0.0120), (0.0115, 0.0075), (0.0078, 0.0030), (0.0036, 0.0006),
                               (0.0, 0.0)], cc, f, mi['cup_lit'], n=24, flip=True)
            revolve_local(md, [(0.0, 0.0016), (0.0028, 0.0016), (0.0028, 0.0004), (0.0, 0.0004)], cc, f,
                          mi['led_bar'], n=12, flip=True)
    slab(md, rounded_rect(0.061, 0.061, 0.007, n_corner=6), fr, 0.0055, 0.0060, mi['lens'])


# ---------------------------------------------------------------------------
# parrilla de carga a la altura de la cabina, tablas de rescate naranjas y bidon azul
# ---------------------------------------------------------------------------
RK_XF, RK_XM, RK_XR = -1.380, -2.080, -2.780
RK_Y = 0.905            # sobre el riel de la caja (0,842 - 0,990)
RK_Z = 1.952            # eje de los tubos de arriba (techo de la cabina ~1,96-1,99)
RK_ZL = 1.665           # riel bajo de los costados (sostiene las tablas por su centro)
TUBE = rounded_rect(0.040, 0.040, 0.006, n_corner=4)


def _bar(md, mi, p0, p1, up, sec=TUBE, mat='black'):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    path = np.array([p0 + t * (p1 - p0) for t in np.linspace(0, 1, 6)])
    tube(md, path, np.tile(np.asarray(up, float), (6, 1)), sec, mi[mat])


TW_H = 0.056     # alto de las torres de montaje de la parrilla (sobre su placa de 10 mm)


def bed_rack(md, mi):
    zr = Z_RAIL - 0.002
    X = np.array([1.0, 0, 0])
    Y = np.array([0, 1.0, 0])
    Z = np.array([0, 0, 1.0])
    for x in (RK_XF, RK_XR):
        for s in (1, -1):
            y = s * RK_Y
            # torre de montaje (como las de las parrillas comerciales): placa con dos pernos sobre el riel,
            # cuerpo de 56 mm de alto con tapa escalonada y perno de la mordaza por fuera. Con un pie
            # plano, en la cola el portalon tapaba el apoyo y la pata se veia flotando
            zt = zr + 0.010 + TW_H                    # tope de la torre
            slab(md, rounded_rect(0.124, 0.070, 0.010, n_corner=5), (np.array([x, y, zr]), X, Y, Z), 0.0, 0.010,
                 mi['black'], bevel=0.002)
            for dx in (-0.050, 0.050):
                _bolt(md, mi, np.array([x + dx, y, zr + 0.010]), Z, r=0.0055, mat='bolt_dark')
            slab(md, rounded_rect(0.076, 0.058, 0.012, n_corner=6), (np.array([x, y, zr + 0.010]), X, Y, Z), 0.0,
                 TW_H - 0.006, mi['black'], bevel=0.004)
            slab(md, rounded_rect(0.062, 0.050, 0.010, n_corner=6), (np.array([x, y, zt - 0.006]), X, Y, Z),
                 -0.001, 0.006, mi['black'], bevel=0.003)
            _bolt(md, mi, np.array([x, y + s * 0.029, zr + 0.010 + 0.45 * TW_H]), s * Y, r=0.0060,
                  mat='bolt_dark')
            # pata
            _bar(md, mi, (x, y, zt - 0.004), (x, y, RK_Z + 0.020), X)
            # escuadras (cartelas) en la union pata / riel de arriba, en el plano del costado
            sx = 1.0 if x == RK_XR else -1.0          # la cartela va hacia el centro de la parrilla
            tri = np.array([(0.0, -0.020), (0.0, -0.110), (sx * 0.090, -0.020)])
            if poly_area(tri) < 0:
                tri = tri[::-1]
            slab(md, tri, (np.array([x, y, RK_Z]), X, Z, Y), -0.003, 0.003, mi['black'], bevel=0.001)
            # mismo en el plano transversal (pata / travesano)
            tri2 = np.array([(0.0, -0.020), (0.0, -0.110), (-s * 0.090, -0.020)])
            if poly_area(tri2) < 0:
                tri2 = tri2[::-1]
            slab(md, tri2, (np.array([x, y, RK_Z]), Y, Z, X), -0.003, 0.003, mi['black'], bevel=0.001)
    # rieles de los costados (arriba y abajo) y travesanos
    for s in (1, -1):
        y = s * RK_Y
        _bar(md, mi, (RK_XF + 0.020, y, RK_Z), (RK_XR - 0.020, y, RK_Z), Z)
        _bar(md, mi, (RK_XF, y, RK_ZL), (RK_XR, y, RK_ZL), Z)
    for x in (RK_XF, RK_XM, RK_XR):
        _bar(md, mi, (x, RK_Y - 0.020, RK_Z), (x, -RK_Y + 0.020, RK_Z), Z)
    # pletinas de amarre en los travesanos (con ranuras: se leen como piezas de verdad)
    for x in (RK_XF, RK_XR):
        for y in (-0.45, 0.0, 0.45):
            ring_slab(md, rounded_rect(0.060, 0.050, 0.010, n_corner=5),
                      [rounded_rect(0.030, 0.012, 0.0059, n_corner=5, center=(0.0, 0.008))],
                      (np.array([x, y, RK_Z + 0.020]), Y, X, Z), 0.0, 0.004, mi['black'], bevel=0.001)


def recovery_board(md, mi, center, L=1.150, W=0.320, side=1):
    """Tabla de rescate (diseno propio): placa con borde alzado, nervios en V, dos asas y dos
    pasadores de montaje. Plano x-z, cara de los nervios hacia +y*side."""
    c = np.asarray(center, float)
    X = np.array([1.0, 0, 0])
    Z = np.array([0, 0, 1.0])
    N = np.array([0, side * 1.0, 0])
    fr = (c, X, Z, N)
    slots = [rounded_rect(0.165, 0.046, 0.0229, n_corner=8, center=(sx * (L / 2 - 0.100), 0.0)) for sx in (-1, 1)]
    outer = rounded_rect(L, W, 0.045, n_corner=10)
    ring_slab(md, outer, slots, fr, 0.0, 0.009, mi['board'], bevel=0.002, hole_bevel=0.003)
    inner = rounded_rect(L - 0.040, W - 0.040, 0.028, n_corner=10)
    ring_slab(md, outer, [inner], fr, 0.009, 0.036, mi['board'], bevel=0.005, hole_bevel=0.003)
    # bordes de las asas (aro alzado alrededor de cada ranura)
    for sl in slots:
        ring_slab(md, sl + 0.010 * _outward(sl) * 1.0, [sl], fr, 0.009, 0.030, mi['board'], bevel=0.004,
                  hole_bevel=0.003)
    # nervios en V (chevron) con dientes: banda central, sin tocar las asas
    for xc in np.arange(-L / 2 + 0.215, L / 2 - 0.210, 0.070):
        V2 = np.array([(xc - 0.028, -W / 2 + 0.032), (xc + 0.022, 0.0), (xc - 0.028, W / 2 - 0.032)])
        V2 = resample_polyline(round_polygon(V2, [0, 0.025, 0], n_arc=8, closed=False), 30)
        P3 = c[None] + V2[:, 0:1] * X + V2[:, 1:2] * Z + 0.009 * N
        # tube: primer eje de la seccion = normal de la tabla (alto del nervio)
        sec = rounded_rect(0.042, 0.011, 0.004, n_corner=3, center=(0.0, 0.0))
        tube(md, P3, np.tile(N, (len(P3), 1)), sec, mi['board'])
    # pasadores de montaje con perilla negra (a 1/4 del largo desde cada punta)
    for sx in (-1, 1):
        p = c + sx * 0.300 * X
        revolve_local(md, [(0.0, 0.040), (0.026, 0.040), (0.030, 0.052), (0.030, 0.070), (0.024, 0.076),
                           (0.0, 0.076)], p, N, mi['black_gloss'], n=32, rad=[0, 0.003, 0.004, 0.004, 0.004, 0])
        revolve_local(md, [(0.0, -0.040), (0.008, -0.040), (0.008, 0.041), (0.0, 0.041)], p, N, mi['black'], n=20)


def jerry_can(md, mi, base, side=1):
    """Bidon de 20 L (forma clasica de los anos 30, de dominio publico) en azul (agua)."""
    b = np.asarray(base, float)          # centro de la cara de abajo
    X = np.array([1.0, 0, 0])
    Y = np.array([0, side * 1.0, 0])
    Z = np.array([0, 0, 1.0])
    Lx, Wy, Hz = 0.345, 0.165, 0.470
    c = b + Hz / 2 * Z
    body = rounded_rect(Lx, Hz, 0.030, n_corner=8)
    slab(md, body, (c, X, Z, Y), -Wy / 2, Wy / 2, mi['blue'], bevel=0.016, bevel_n=4)
    # estampado en X y reborde en las dos caras grandes
    for sy in (1, -1):
        fr = (c, X, Z, Y * sy)
        z0 = Wy / 2 - 0.002
        ring_slab(md, rounded_rect(Lx - 0.040, Hz - 0.060, 0.022, n_corner=6),
                  [rounded_rect(Lx - 0.070, Hz - 0.090, 0.012, n_corner=6)], fr, z0, z0 + 0.006, mi['blue'],
                  bevel=0.003)
        for sg in (1, -1):
            a = np.arctan2(Hz - 0.090, Lx - 0.070) * sg
            ln = np.hypot(Lx - 0.070, Hz - 0.090) - 0.010
            R2 = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
            strip = rounded_rect(ln, 0.028, 0.012, n_corner=5) @ R2.T
            slab(md, strip, fr, z0, z0 + 0.0055, mi['blue'], bevel=0.0025)
    # tres asas arriba y pico con tapa
    for dx in (-0.075, 0.0, 0.075):
        p0 = c + Hz / 2 * Z + dx * X
        h = np.array([p0 + (-0.050 + 0.100 * t) * Y * 0.6 + 0.032 * np.sin(np.pi * t) * Z for t in np.linspace(0, 1, 16)])
        tube(md, h, np.tile(X, (16, 1)), rounded_rect(0.016, 0.010, 0.004, n_corner=3), mi['blue'])
    sp = c + (Hz / 2 - 0.010) * Z + (Lx / 2 - 0.060) * X
    ax = normalize(Z + 0.9 * X)
    revolve_local(md, [(0.0, 0.0), (0.024, 0.0), (0.024, 0.034), (0.027, 0.036), (0.027, 0.060), (0.0, 0.060)],
                  sp, ax, mi['black'], n=32, rad=[0, 0.002, 0.002, 0.002, 0.003, 0])
    return c


def rack_cargo(md, mi, can=False):
    """Tablas (2, apiladas) en el costado izquierdo de la parrilla (y bidon atras, opcional: sobresale
    ~6 cm del ancho de la caja)."""
    s = 1
    y0 = RK_Y + 0.020 + 0.004
    xc = 0.5 * (RK_XF + RK_XR) + 0.090
    # tablas bajas, sobre el riel de la caja (arriba, junto al riel de la parrilla, se leian como un
    # letrero sobre la camioneta)
    zc = RK_ZL + 0.003
    recovery_board(md, mi, (xc, s * y0, zc), side=s)
    recovery_board(md, mi, (xc + 0.012, s * (y0 + 0.040), zc + 0.006), side=s)
    if not can:
        return
    # soporte del bidon: bandeja y correa
    bx = RK_XR - 0.005
    by = s * (RK_Y + 0.020 + 0.090)
    bz = Z_RAIL + 0.040
    X = np.array([1.0, 0, 0]); Y = np.array([0, 1.0, 0]); Z = np.array([0, 0, 1.0])
    slab(md, rounded_rect(0.360, 0.180, 0.010, n_corner=4), (np.array([bx, by, bz - 0.006]), X, Y, Z), 0.0, 0.006,
         mi['black'], bevel=0.0015)
    _bar(md, mi, (bx, s * (RK_Y + 0.020), bz - 0.003), (bx, by + s * 0.085, bz - 0.003), X,
         sec=rounded_rect(0.030, 0.006, 0.002, n_corner=2))
    c = jerry_can(md, mi, (bx, by, bz), side=s)
    strap = np.array([(-0.178, -0.040), (-0.178, 0.0855), (0.178, 0.0855), (0.178, -0.040)])
    strap = resample_polyline(round_polygon(strap, [0, 0.012, 0.012, 0], n_arc=6, closed=False), 40)
    for zz in (0.16, 0.36):
        P3 = np.array([bx, by, bz + zz])[None] + strap[:, 0:1] * X + strap[:, 1:2] * Y * s
        tube(md, P3, np.tile(Z, (len(P3), 1)), rounded_rect(0.030, 0.003, 0.0012, n_corner=2), mi['black'])


# ---------------------------------------------------------------------------
# faldones de barro detras de las cuatro ruedas (goma con letras naranjas y pletina de peso)
# ---------------------------------------------------------------------------
def mud_flaps(md, mi, text='TECHNICAL'):
    V0, F0 = dfr.text_outline_mesh(text, dfr.FONT_BOLD, 0.024 / 0.727, 0.0004, bevel=0.0, spacing=1.08)
    V0[:, 0] -= 0.5 * (V0[:, 0].max() + V0[:, 0].min())
    V0[:, 1] -= 0.5 * (V0[:, 1].max() + V0[:, 1].min())
    V0[:, :2] *= min(1.0, 0.200 / (V0[:, 0].max() - V0[:, 0].min()))
    up = np.array([0, 0, 1.0])
    nb = np.array([-1.0, 0, 0])            # cara de atras (la que se ve)
    for (x, z_top, h, yc) in ((XF - 0.556, 0.566, 0.300, 0.9385), (XR - 0.566, 0.590, 0.318, 0.9345)):
        for s in (1, -1):
            right = np.array([0, -1.0, 0])     # derecha de quien mira desde atras (lectura del texto)
            c = np.array([x, s * yc, z_top - h / 2])
            w = 0.300
            # contorno (derecha, arriba): esquinas de abajo redondeadas
            outl = round_polygon(np.array([(w / 2, h / 2), (-w / 2, h / 2), (-w / 2, -h / 2), (w / 2, -h / 2)]),
                                 [0.006, 0.006, 0.030, 0.030], n_arc=8)
            fr = (c, right, up, nb)
            slab(md, outl, fr, -0.004, 0.004, mi['rubber'], bevel=0.0018)
            # nervios por la cara de la rueda
            for k in range(6):
                hz = h / 2 - 0.060 - k * 0.036
                slab(md, rounded_rect(w - 0.050, 0.008, 0.003, n_corner=2, center=(0.0, hz)), fr, -0.0072, -0.0038,
                     mi['rubber'])
            # pletina de arriba (montaje) con tres pernos
            slab(md, rounded_rect(w + 0.010, 0.036, 0.004, n_corner=2, center=(0.0, h / 2 - 0.014)), fr, 0.0035,
                 0.0085, mi['black'], bevel=0.0012)
            for du in (-0.110, 0.0, 0.110):
                _bolt(md, mi, c + du * right + (h / 2 - 0.014) * up + 0.0085 * nb, nb, r=0.0050, mat='bolt_dark')
            # pletina de peso abajo (acero inoxidable cepillado)
            slab(md, rounded_rect(w - 0.040, 0.022, 0.004, n_corner=2, center=(0.0, -h / 2 + 0.030)), fr, 0.0035,
                 0.0060, mi['alu'], bevel=0.0010)
            # letras naranjas en relieve
            W = c + V0[:, 0:1] * right + (V0[:, 1:2] - h / 2 + 0.075) * up + (0.0040 + V0[:, 2:3] + 0.0004) * nb
            md.add(W, F0, None, mi['orange'])
