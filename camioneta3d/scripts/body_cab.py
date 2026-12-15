"""body_cab.py - cabina doble: costados, puertas, invernadero (vidrios y pilares), techo,
parabrisas y pared trasera. Diseno propio."""
import numpy as np
from geo import (Section, Master, MeshData, Curve1, ramp, sstep, normalize, side_panel,
                 grid_with_rolls, roll_profile, xz_to_xv, region_panel, resample_polyline,
                 round_polygon, grid_faces, sweep, frames_along, orient_grid_faces, arclen,
                 inset_loop, PolyTest)
from dims import *


def z_belt(x):
    return 1.448 + 0.012 * (1.22 - np.asarray(x, float)) / 2.44


# ---------------------------------------------------------------------------
# costado de la cabina (bajo la linea de cintura)
# ---------------------------------------------------------------------------
Z_CREASE = 1.125        # base del escalon del hombro (sigue en guardabarros y caja)


def cab_side_section(x):
    """Misma estructura que el guardabarros sin salpicadera: cara baja casi vertical,
    canto del hombro marcado (radio 5 mm) y cara alta inclinada ~7 grados hasta la cintura."""
    zb = float(z_belt(x))
    yup = 0.990 + 0.038
    yfl = yup + 0.003
    dz = 0.014 + 0.32 * 0.010
    P = [(yfl - 0.060, 0.470), (yfl, 0.650), (yfl - 0.003, Z_CREASE), (yup, Z_CREASE + dz),
         (0.990, zb), (0.968, zb + 0.008)]
    sags = [-0.010, -0.008, -0.0015, -0.0045, -0.0015]
    radii = [0, 0.060, min(0.0055, 0.28 * dz), min(0.011, 0.30 * dz), 0.0075, 0]
    return Section(np.array(P), sags, radii)


CAB_COUNTS = [8, 10, 30, 8, 8, 8, 24, 12, 14]
V_BELT = 9.0


def cab_side_master(dst=0.008):
    to3d = lambda x, P: np.stack([np.full(len(P), x), P[:, 0], P[:, 1]], -1)
    return Master(-1.24, 1.26, dst, cab_side_section, CAB_COUNTS, to3d, outward=(0, 1, 0))


def x_door_front(z):
    zb = float(z_belt(X_DOOR_F))
    return X_DOOR_F + 0.020 * np.clip((np.asarray(z) - Z_DOOR_BOT) / (zb - Z_DOOR_BOT), 0, 1)


def door_loop(M, x_front_fn, x_rear_fn, v_bot=0.12, v_top=V_BELT, n_side=50, n_bot=80):
    """Lazo (x,v) de una puerta: abajo iso-v, arriba iso-v, lados funcion de z."""
    vv = np.linspace(v_bot, v_top, n_side)
    zs = np.array([M.eval(np.array([x_rear_fn(0.9)]), np.array([v]))[0, 2] for v in vv])
    xr = np.array([x_rear_fn(z) for z in zs])
    zf = np.array([M.eval(np.array([x_front_fn(0.9)]), np.array([v]))[0, 2] for v in vv])
    xf = np.array([x_front_fn(z) for z in zf])
    # abajo: del frente (x mayor) hacia atras
    xb = np.linspace(xf[0], xr[0], n_bot)
    bottom = np.stack([xb, np.full(n_bot, v_bot)], -1)
    rear = np.stack([xr, vv], -1)[1:]
    xt = np.linspace(xr[-1], xf[-1], n_bot)[1:-1]
    top = np.stack([xt, np.full(len(xt), v_top)], -1)
    front = np.stack([xf, vv], -1)[::-1][:-1]
    loop = np.vstack([bottom, rear, top, front])
    c0, c1 = 0, n_bot - 1
    c2 = c1 + len(rear)
    c3 = c2 + len(top) + 1
    return loop, [c0, c1, c2, c3]


def doors_lower(md, M, mat_paint):
    d = GAP / 2 + ROLL_R
    roll = roll_profile(ROLL_R, 100, 0.014, 5)
    roll_top = roll_profile(0.0025, 95, 0.010, 5)
    out = {}
    # puerta delantera
    loop, c = door_loop(M, lambda z: float(x_door_front(z)), lambda z: X_BPILLAR)
    P, N, XV = side_panel(M, loop, c, na=170, n_morph=0, inset=d)
    grid_with_rolls(P, N, {'b0': roll, 'a0': roll, 'a1': roll, 'b1': roll_top}, md, mat_paint)
    out['front'] = (P, N, XV)
    # puerta trasera
    loop, c = door_loop(M, lambda z: X_BPILLAR, lambda z: X_DOOR_R_END)
    P, N, XV = side_panel(M, loop, c, na=160, n_morph=0, inset=d)
    grid_with_rolls(P, N, {'b0': roll, 'a0': roll, 'a1': roll, 'b1': roll_top}, md, mat_paint)
    out['rear'] = (P, N, XV)
    # cuarto trasero bajo la cintura (detras de la puerta trasera): su borde trasero se
    # enrolla con radio grande hacia la pared trasera de la cabina
    xb = X_CAB_BACK + 0.040
    loop, c = door_loop(M, lambda z: X_DOOR_R_END, lambda z: xb, n_bot=40)
    ins = np.full(len(loop), d)
    P, N, XV = side_panel(M, loop, c, na=40, n_morph=0, inset=ins)
    big = roll_profile(0.040, 90, 0.030, 10)
    grid_with_rolls(P, N, {'b0': roll, 'a0': roll, 'a1': big, 'b1': roll_top}, md, mat_paint)
    out['quarter'] = (P, N, XV)
    return out


# ---------------------------------------------------------------------------
# invernadero (vidrios laterales, marcos y techo): seccion de lado a lado
# ---------------------------------------------------------------------------
def roof_corner_z(x):
    return 1.960 - 0.010 * ((np.asarray(x, float) + 0.33) / 0.80) ** 2


def gh_section(x):
    zb = float(z_belt(x)) + 0.008
    yb = 0.968
    zc = float(roof_corner_z(x))
    yc = 0.860
    P = [(yb, zb), (yc, zc), (-yc, zc), (-yb, zb)]
    sags = [-0.004, -0.034, -0.004]
    radii = [0, 0.085, 0.085, 0]
    return Section(np.array(P), sags, radii)


GH_COUNTS = [44, 16, 90, 16, 44]


def greenhouse_master(dst=0.008):
    to3d = lambda x, P: np.stack([np.full(len(P), x), P[:, 0], P[:, 1]], -1)
    return Master(-1.24, 1.30, dst, gh_section, GH_COUNTS, to3d, outward=(0, 0, 1))


# lineas del invernadero en vista lateral (lado izquierdo)
WS_BASE = (1.205, float(z_belt(1.205)) + 0.010)   # base del pilar A
WS_TOP = (0.505, 1.928)                             # arriba del pilar A
Z_DLO_TOP = 1.872
Z_FRAME_TOP = 1.905


def a_line_x(z, off=0.0):
    """x de la linea del pilar A a la altura z (off>0 la corre hacia atras)."""
    (x0, z0), (x1, z1) = WS_BASE, WS_TOP
    return x0 + (x1 - x0) * (z - z0) / (z1 - z0) - off


def dlo_front_xz():
    zb = float(z_belt(1.0)) + 0.016
    pts = [(a_line_x(zb, 0.090), zb), (0.135, zb), (0.135, Z_DLO_TOP), (a_line_x(Z_DLO_TOP, 0.090), Z_DLO_TOP)]
    return round_polygon(np.array(pts), [0.018, 0.010, 0.030, 0.050], n_arc=10)


def dlo_rear_xz():
    zb = float(z_belt(-0.4)) + 0.016
    pts = [(0.065, zb), (-0.840, zb), (-0.840, Z_DLO_TOP - 0.004), (0.065, Z_DLO_TOP)]
    return round_polygon(np.array(pts), [0.010, 0.012, 0.060, 0.030], n_arc=10)


def frame_front_xz():
    zb = float(z_belt(1.0)) + 0.008
    pts = [(a_line_x(zb, 0.030), zb), (X_BPILLAR, zb), (X_BPILLAR, Z_FRAME_TOP),
           (a_line_x(Z_FRAME_TOP, 0.030), Z_FRAME_TOP)]
    return round_polygon(np.array(pts), [0.0, 0.0, 0.0, 0.030], n_arc=8)


def frame_rear_xz():
    zb = float(z_belt(-0.4)) + 0.008
    pts = [(X_BPILLAR, zb), (X_DOOR_R_END, zb), (X_DOOR_R_END, Z_FRAME_TOP), (X_BPILLAR, Z_FRAME_TOP)]
    return round_polygon(np.array(pts), [0.0, 0.0, 0.045, 0.0], n_arc=8)


def xz_loop_to_xv(M, P, side=1):
    """Convierte un lazo lateral (x,z) a (x,v) sobre el costado izquierdo (v en [0,1])
    o derecho (v en [4,5])."""
    P = resample_polyline(P, max(60, int(arclen(P, closed=True)[-1] / 0.006)), closed=True)
    vr = (0.0, 1.02) if side > 0 else (3.98, 5.0)
    return np.array([(x, M.v_at(x, 2, z, vr)) for x, z in P])


def greenhouse(md_body, md_black, md_glass, M, mats):
    """mats: dict con indices 'paint', 'black', 'glass', 'frit'."""
    d = GAP / 2 + ROLL_R
    roll = roll_profile(ROLL_R, 100, 0.014, 5)
    roll_win = roll_profile(0.003, 92, 0.016, 5)
    for side in (1, -1):
        dlo_f = xz_loop_to_xv(M, dlo_front_xz(), side)
        dlo_r = xz_loop_to_xv(M, dlo_rear_xz(), side)
        fr_f = xz_loop_to_xv(M, frame_front_xz(), side)
        fr_r = xz_loop_to_xv(M, frame_rear_xz(), side)
        # marcos de puertas (negro brillante) con el hueco de la ventana
        region_panel(M, fr_f, [dlo_f], md_black, mats['black'], roll_outer=roll, roll_holes=roll_win,
                     inset_outer=d)
        region_panel(M, fr_r, [dlo_r], md_black, mats['black'], roll_outer=roll, roll_holes=roll_win,
                     inset_outer=d)
        # vidrios: 8 mm hacia adentro, un poco mas grandes que el hueco
        for dl in (dlo_f, dlo_r):
            g = inset_loop(M, dl, -0.010)
            region_panel(M, g, [], md_glass, mats['glass'], nrm_offset=-0.008)
        # pilar C (pintado): desde el marco trasero hasta la pared trasera
        zb = float(z_belt(-1.0)) + 0.008
        xb = X_CAB_BACK + 0.040
        pts = [(X_DOOR_R_END, zb), (xb, zb), (xb, Z_FRAME_TOP), (X_DOOR_R_END, Z_FRAME_TOP)]
        cp = xz_loop_to_xv(M, round_polygon(np.array(pts), [0, 0, 0, 0], n_arc=2), side)
        # el borde trasero (x = xb) se enrolla grande hacia la pared trasera
        ins = np.where(cp[:, 0] < xb + 0.002, 0.0, d)
        cpi = inset_loop(M, cp, ins)
        back = np.nonzero(cpi[:, 0] < xb + 0.002)[0]
        runs = runs_from_mask(cpi[:, 0] < xb + 0.002, roll_profile(0.040, 90, 0.030, 10), roll)
        region_panel(M, cpi, [], md_body, mats['paint'], roll_outer=runs)
    return md_body


def runs_from_mask(mask, prof_true, prof_false):
    """Tramos consecutivos de un lazo cerrado segun una mascara -> [(i0, i1, perfil)].
    Los tramos se solapan en un vertice para que no queden huecos."""
    mask = np.asarray(mask, bool)
    n = len(mask)
    if mask.all() or (~mask).all():
        return [(0, n - 1, prof_true if mask[0] else prof_false), (n - 1, 0, prof_true if mask[0] else prof_false)]
    # empezar en un cambio
    k0 = int(np.nonzero(mask != np.roll(mask, 1))[0][0])
    runs = []
    i = k0
    start = k0
    while True:
        j = (i + 1) % n
        if mask[j] != mask[start] or j == k0:
            runs.append((start, j, prof_true if mask[start] else prof_false))
            start = j
            if j == k0:
                break
        i = j
    return runs


def roof(md, M, mat_paint):
    """Techo: entre el marco de las puertas (iso-v) y del parabrisas a la pared trasera."""
    d = GAP / 2 + ROLL_R
    vl = M.v_at(0.0, 2, Z_FRAME_TOP, (0.0, 1.02))
    vr = M.v_at(0.0, 2, Z_FRAME_TOP, (3.98, 5.0))
    xb = X_CAB_BACK + 0.040
    vv = np.linspace(vl, vr, 120)
    # borde delantero: linea del cabezal del parabrisas en planta
    P0 = M.eval(np.full(len(vv), 0.5), vv)
    yy = P0[:, 1]
    x_head = WS_TOP[0] + 0.050 - 0.055 * (yy / 0.86) ** 2
    n = 140
    bottom = np.stack([np.linspace(x_head[0], xb, n), np.full(n, vl)], -1)       # costado izq.
    rear = np.stack([np.full(len(vv), xb), vv], -1)[1:]
    top = np.stack([np.linspace(xb, x_head[-1], n), np.full(n, vr)], -1)[1:-1]
    front = np.stack([x_head, vv], -1)[::-1][:-1]
    loop = np.vstack([bottom, rear, top, front])
    c = [0, n - 1, n - 1 + len(rear), n - 1 + len(rear) + len(top) + 1]
    P, N, XV = side_panel(M, loop, c, na=150, n_morph=0, inset=d)
    roll = roll_profile(ROLL_R, 100, 0.014, 5)
    big = roll_profile(0.040, 90, 0.030, 10)
    # a1 = lado del borde trasero (x = xb)
    grid_with_rolls(P, N, {'b0': roll, 'a0': roll_profile(0.004, 95, 0.02, 5), 'a1': big, 'b1': roll}, md,
                    mat_paint)
    return P, N, XV


# ---------------------------------------------------------------------------
# parabrisas, pilar A y pared trasera
# ---------------------------------------------------------------------------
def windshield_point(u, t):
    """u en [-1,1] (izq.=+1), t en [0,1] de la base al cabezal."""
    u = np.asarray(u, float)
    t = np.asarray(t, float)
    yb, yt = 0.902, 0.838
    xb_c, xt_c = WS_BASE[0] + 0.058, WS_TOP[0] + 0.050
    zb, zt = WS_BASE[1], WS_TOP[1] + 0.006
    y0 = u * yb
    y1 = u * yt
    x0 = xb_c - 0.058 * u ** 2
    x1 = xt_c - 0.050 * u ** 2
    z1 = zt - 0.006 * u ** 2
    P0 = np.stack([x0, y0, np.full_like(u, zb)], -1)
    P1 = np.stack([x1, y1, z1], -1)
    P = P0 + t[..., None] * (P1 - P0)
    # combadura: hacia afuera (perpendicular al plano medio)
    nrm = normalize(np.array([0.545, 0.0, 0.838]))
    P = P + (0.010 * 4 * t * (1 - t))[..., None] * nrm
    return P


def windshield(md_glass, md_black, mat_glass, mat_black):
    nu, nt = 120, 60
    u = np.linspace(-1, 1, nu)
    t = np.linspace(0, 1, nt)
    U, T = np.meshgrid(u, t, indexing='ij')
    P = windshield_point(U, T)
    from geo import grid_normals
    N = grid_normals(P)
    if N[nu // 2, nt // 2, 2] < 0:
        N = -N
    F = grid_faces(nu, nt)
    F = orient_grid_faces(P.reshape(-1, 3), N.reshape(-1, 3), F)
    md_glass.add(P.reshape(-1, 3), F, N.reshape(-1, 3), mat_glass)
    # moldura negra alrededor del parabrisas
    edge = np.vstack([P[:, 0], P[-1, :], P[::-1, -1], P[0, ::-1]])
    edge = resample_polyline(edge, 520, closed=True)
    return P, N


def a_pillars(md, M, mat_paint):
    """Pilar A: superficie de Hermite entre el borde del parabrisas y la junta del marco
    de la puerta sobre el invernadero (llega tangente al costado, como una pieza estampada)."""
    from geo import grid_normals, loop_roll_from
    d = GAP / 2
    for side in (1, -1):
        t = np.linspace(-0.01, 1.0, 90)
        E = windshield_point(np.full(len(t), side * 1.0), t)
        En = windshield_point(np.full(len(t), side * 0.98), t)
        T = normalize(np.gradient(E, axis=0))
        lat = normalize(E - En)
        nw = normalize(np.cross(T, lat))
        if np.mean(nw[:, 2]) < 0:
            nw = -nw
        E = E + 0.0015 * nw
        # punto destino sobre el invernadero, a la altura de E
        vr = (0.0, 1.02) if side > 0 else (3.98, 5.0)
        G = []
        TG = []
        for p in E:
            z = p[2]
            xg = a_line_x(z, 0.030 - d - ROLL_R)
            vg = M.v_at(xg, 2, z, vr)
            g = M.eval(np.array([xg]), np.array([vg]))[0]
            gx = (M.eval(np.array([xg + 0.003]), np.array([vg]))[0] - M.eval(np.array([xg - 0.003]),
                                                                              np.array([vg]))[0])
            G.append(g)
            TG.append(normalize(gx))
        G = np.array(G)
        TG = np.array(TG)
        L = np.linalg.norm(G - E, axis=1)[:, None]
        m0 = normalize(0.55 * lat + 0.85 * nw) * L * 1.25
        m1 = -TG * L * 1.30
        s = np.linspace(0, 1, 36)
        s = 0.5 - 0.5 * np.cos(np.pi * s)
        h00 = 2 * s ** 3 - 3 * s ** 2 + 1
        h10 = s ** 3 - 2 * s ** 2 + s
        h01 = -2 * s ** 3 + 3 * s ** 2
        h11 = s ** 3 - s ** 2
        V = (h00[None, :, None] * E[:, None] + h10[None, :, None] * m0[:, None] +
             h01[None, :, None] * G[:, None] + h11[None, :, None] * m1[:, None])
        N = grid_normals(V)
        c = np.array([0.0, 0.0, 1.0])
        if np.sum(N[:, 18] * (nw + lat * 0.3)) < 0:
            N = -N
        F = grid_faces(V.shape[0], V.shape[1])
        F = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), F)
        off = md.add(V.reshape(-1, 3), F, N.reshape(-1, 3), mat_paint)
        # borde trasero (junta con el marco de la puerta): enrollado
        ids = off + np.arange(V.shape[0]) * V.shape[1] + (V.shape[1] - 1)
        pts = V[:, -1]
        nr = N[:, -1]
        e = -TG
        loop_roll_from(md, ids, pts, nr, e, roll_profile(ROLL_R, 100, 0.014, 5), mat_paint, closed=False)


def cab_back(md, mat_paint, md_glass=None, mat_glass=None, mat_black=None, md_black=None):
    """Pared trasera de la cabina (plana con leve corona) con la luneta."""
    import triangle as tr
    x0 = X_CAB_BACK
    # contorno (y, z) de la pared: siguiendo el borde enrollado del techo y costados
    yh, zt = 0.900, float(roof_corner_z(-1.16)) - 0.004
    outer = round_polygon(np.array([[0.985, 0.60], [0.985, 1.44], [yh, zt], [-yh, zt], [-0.985, 1.44],
                                    [-0.985, 0.60]]), [0, 0.03, 0.12, 0.12, 0.03, 0], n_arc=10)
    outer = resample_polyline(outer, 260, closed=True)
    win = round_polygon(np.array([[0.70, 1.50], [0.66, 1.86], [-0.66, 1.86], [-0.70, 1.50]]),
                        [0.04, 0.05, 0.05, 0.04], n_arc=8)
    win = resample_polyline(win, 160, closed=True)
    d = {'vertices': np.vstack([outer, win]),
         'segments': np.array([(i, (i + 1) % len(outer)) for i in range(len(outer))] +
                              [(len(outer) + i, len(outer) + (i + 1) % len(win)) for i in range(len(win))]),
         'holes': np.array([[0.0, 1.68]])}
    r = tr.triangulate(d, 'pqa0.0012Q')
    V2 = r['vertices']
    T = r['triangles']
    y, z = V2[:, 0], V2[:, 1]
    x = x0 + 0.006 * (1 - (y / 1.0) ** 2)
    V = np.stack([x, y, z], -1)
    N = normalize(np.stack([-np.ones_like(y), 0.012 * y, np.zeros_like(y)], -1))
    F = [list(f) for f in T]
    F = orient_grid_faces(V, N, F)
    md.add(V, F, N, mat_paint)
    if md_glass is not None:
        # luneta en tres panos (la del medio corrediza), 12 mm hacia adentro
        wv = resample_polyline(round_polygon(np.array([[0.69, 1.505], [0.655, 1.855], [-0.655, 1.855],
                                                       [-0.69, 1.505]]), [0.04, 0.05, 0.05, 0.04], 8),
                               160, closed=True)
        d = {'vertices': wv, 'segments': np.array([(i, (i + 1) % len(wv)) for i in range(len(wv))])}
        r = tr.triangulate(d, 'pqa0.002Q')
        V2 = r['vertices']
        V = np.stack([np.full(len(V2), x0 + 0.010), V2[:, 0], V2[:, 1]], -1)
        N = np.tile([-1.0, 0, 0], (len(V), 1))
        F = orient_grid_faces(V, N, [list(f) for f in r['triangles']])
        md_glass.add(V, F, N, mat_glass)
