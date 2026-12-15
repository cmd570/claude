"""chassis.py - lo que se ve bajo la carroceria (diseno propio): guardaplast de los arcos,
piso de cabina y de caja, umbrales, largueros y travesanos, suspension delantera de brazos
con coilover (resorte naranjo y deposito remoto), eje trasero rigido con ballestas,
cardanes, escape con doble cola y rueda de repuesto bajo la caja."""
import numpy as np
from dims import *
from geo import (MeshData, normalize, resample_polyline, rounded_rect, round_polygon, grid_faces,
                 orient_grid_faces, grid_normals, lathe, arclen, sstep)
from details_front import tube, slab, revolve_local, basis
import body_front as bf
import body_bed as bb
from body_bed import X_BED_REAR, Z_BED_BOT

MIR = np.diag([1.0, -1.0, 1.0, 1.0])


def circle(r, n=18):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.stack([r * np.cos(a), r * np.sin(a)], -1)


def chaikin(P, it=3, closed=False):
    P = np.asarray(P, float)
    for _ in range(it):
        Q = []
        n = len(P)
        rng = range(n) if closed else range(n - 1)
        if not closed:
            Q.append(P[0])
        for i in rng:
            a, b = P[i], P[(i + 1) % n]
            Q.append(0.75 * a + 0.25 * b)
            Q.append(0.25 * a + 0.75 * b)
        if not closed:
            Q.append(P[-1])
        P = np.array(Q)
    return P


def rod(md, a, b, r, mat, n=18, caps=True):
    a, b = np.asarray(a, float), np.asarray(b, float)
    path = np.array([a + (b - a) * t for t in np.linspace(0, 1, 4)])
    ax = normalize(b - a)
    up = np.array([0, 0, 1.0]) if abs(ax[2]) < 0.9 else np.array([1.0, 0, 0])
    tube(md, path, up, circle(r, n), mat, caps=caps)


def pipe(md, pts, r, mat, n=18, it=3, step=0.02, caps=True, up=None):
    P = chaikin(pts, it)
    L = arclen(P)[-1]
    P = resample_polyline(P, max(4, int(L / step)))
    tube(md, P, up, circle(r, n), mat, caps=caps)
    return P


def helix(md, a, b, R, wire, turns, mat, n_per_turn=40, closed_ends=True):
    """Resorte helicoidal de a a b (espiras juntas en los extremos)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ax = normalize(b - a)
    e1, _, e2 = basis(ax)
    L = np.linalg.norm(b - a)
    n = int(turns * n_per_turn)
    t = np.linspace(0, 1, n)
    # paso variable: espiras cerradas en los extremos
    u = t + (0.06 * np.sin(2 * np.pi * t) / (2 * np.pi) if closed_ends else 0.0)
    h = np.clip(wire + (L - 2 * wire) * (t - 0.9 * np.sin(2 * np.pi * t) / (2 * np.pi * turns)), wire, L - wire)
    ang = 2 * np.pi * turns * t
    P = a + h[:, None] * ax + R * (np.cos(ang)[:, None] * e1 + np.sin(ang)[:, None] * e2)
    tube(md, P, None, circle(wire, 12), mat)


def bellows(md, a, b, r0, r1, folds, mat, amp=0.006, n=24):
    """Fuelle (guardapolvo) de a a b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a)
    h = np.linspace(0, L, folds * 8 + 1)
    r = r0 + (r1 - r0) * h / L + amp * (0.5 + 0.5 * np.cos(2 * np.pi * folds * h / L))
    prof = np.stack([r, h], -1)[::-1]
    revolve_local(md, prof, a, b - a, mat, n=n)


# ---------------------------------------------------------------------------
# guardaplast de los arcos
# ---------------------------------------------------------------------------
def liner(md, mat, kind):
    if kind == 'front':
        A = bf.arch_curve(XF, n=160)
        z_bot, y_out, y_in = 0.44, 1.045, 0.600
    else:
        A = bb.arch_curve(XR, n=160, z0=Z_BED_BOT)
        z_bot, y_out, y_in = 0.55, 1.050, 0.630
    t = normalize(np.gradient(A, axis=0))
    n2 = np.stack([t[:, 1], -t[:, 0]], -1)
    L = A + 0.016 * n2
    # extender verticalmente hasta z_bot en cada punta. Adelante del arco delantero solo hasta
    # 0,53 m (queda tras el parachoques): mas abajo colgaba como una lamina plana cortada recta
    z_front = 0.530 if kind == 'front' else z_bot
    f = np.linspace([L[0, 0], z_front], L[0], 8)[:-1]
    r = np.linspace(L[-1], [L[-1, 0], z_bot], 8)[1:]
    L = resample_polyline(np.vstack([f, L, r]), 200)
    ys = np.linspace(y_out, y_in, 26)
    P = np.stack([np.repeat(L[:, 0:1], len(ys), 1), np.repeat(ys[None], len(L), 0),
                  np.repeat(L[:, 1:2], len(ys), 1)], -1)
    # leve textura de nervios (ondulacion radial) para que no se vea como lata lisa
    c = np.array([L[:, 0].mean(), (L[:, 1].max() + z_bot) / 2])
    N = grid_normals(P)
    cen = np.array([c[0], (y_out + y_in) / 2, c[1]])
    if np.sum(N * (cen - P)) < 0:
        N = -N
    F = orient_grid_faces(P.reshape(-1, 3), N.reshape(-1, 3), grid_faces(*P.shape[:2]))
    md.add(P.reshape(-1, 3), F, N.reshape(-1, 3), mat)
    # pared interior (cierra la vista al otro lado)
    poly = np.vstack([L, [[L[-1, 0], z_bot - 0.001]], [[L[0, 0], z_front - 0.001]]])
    fr = (np.array([0, y_in, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0]))
    slab(md, resample_polyline(poly, 220, closed=True), fr, -0.006, 0.0, mat)


# ---------------------------------------------------------------------------
# piso, umbrales y cierres bajo la caja
# ---------------------------------------------------------------------------
def underbody(md, R):
    blk = R['frame']
    # piso de cabina con tunel central
    ys = np.linspace(-0.955, 0.955, 90)
    zt = 0.500 + 0.110 * sstep(np.clip((0.20 - np.abs(ys)) / 0.07, 0, 1))
    xs = np.linspace(1.24, -1.14, 50)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    Z = np.repeat(zt[None], len(xs), 0)
    P = np.stack([X, Y, Z], -1)
    N = grid_normals(P)
    if N[..., 2].mean() > 0:
        N = -N
    F = orient_grid_faces(P.reshape(-1, 3), N.reshape(-1, 3), grid_faces(*P.shape[:2]))
    md.add(P.reshape(-1, 3), F, N.reshape(-1, 3), blk)
    # muro de fuego (frente del piso) y bajo motor
    slab(md, rounded_rect(1.90, 0.40, 0.02), (np.array([1.245, 0, 0.700]), np.array([0, 1.0, 0]),
                                                np.array([0, 0, 1.0]), np.array([1.0, 0, 0])), 0.0, 0.006, blk)
    slab(md, rounded_rect(0.72, 0.86, 0.06, center=(1.62, 0.0)),
         (np.array([0, 0, 0.425]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])),
         0.0, 0.010, blk, bevel=0.004)
    for s in (1, -1):
        # umbral bajo las puertas
        sec = rounded_rect(0.060, 0.070, 0.010, n_corner=4)
        path = np.array([[x, s * 0.950, 0.478] for x in np.linspace(1.25, -1.15, 6)])
        tube(md, path, np.array([0, 0, 1.0]), sec[:, ::-1], R['black'])
        # bajo los costados de la caja (adelante y atras del arco)
        for x0, x1 in ((X_BED_FRONT - 0.010, XR + 0.600), (XR - 0.600, X_BED_REAR + 0.012)):
            poly = rounded_rect(abs(x1 - x0), 0.185, 0.004, center=((x0 + x1) / 2, s * 0.915))
            slab(md, poly, (np.array([0, 0, Z_BED_BOT + 0.012]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]),
                            np.array([0, 0, 1.0])), 0.0, 0.004, blk)
            poly = rounded_rect(abs(x1 - x0), 0.245, 0.004, center=((x0 + x1) / 2, 0.790))
            slab(md, poly, (np.array([0, s * 0.826, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]),
                            np.array([0, s * 1.0, 0])), 0.0, 0.004, blk)
    # fondo del piso de la caja con sus travesanos
    poly = rounded_rect(abs(X_BED_FRONT - X_TAILGATE) - 0.03, 1.66, 0.01,
                        center=((X_BED_FRONT + X_TAILGATE) / 2, 0.0))
    slab(md, poly, (np.array([0, 0, 0.902]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])),
         0.0, 0.004, blk)
    for x in np.linspace(X_BED_FRONT - 0.12, X_TAILGATE + 0.10, 6):
        sec = rounded_rect(0.060, 0.050, 0.006, n_corner=3)
        path = np.array([[x, y, 0.876] for y in np.linspace(-0.83, 0.83, 4)])
        tube(md, path, np.array([0, 0, 1.0]), sec[:, ::-1], blk)


# ---------------------------------------------------------------------------
# largueros y travesanos
# ---------------------------------------------------------------------------
# la punta de los largueros queda dentro del parachoques: con el parachoques 28 mm mas atras (voladizo de
# 942 mm) la esquina de abajo, en x 2,62, asomaba bajo el cubrecarter (se veia flotando en el perfil)
RAIL_PTS = np.array([(2.55, 0.420, 0.520), (2.25, 0.420, 0.520), (1.40, 0.440, 0.470), (0.90, 0.495, 0.418),
                     (-1.05, 0.500, 0.418), (-1.42, 0.515, 0.480), (-1.62, 0.520, 0.660), (-2.15, 0.520, 0.700),
                     (-2.42, 0.520, 0.700), (-3.02, 0.520, 0.700)])


def rail_path():
    return resample_polyline(chaikin(RAIL_PTS, 4), 160)


def rail_at(x):
    P = rail_path()
    i = int(np.argmin(np.abs(P[:, 0] - x)))
    return P[i]


def frame(md, R):
    sec = rounded_rect(0.160, 0.066, 0.009, n_corner=4)    # (alto, ancho) en el marco (up, lado)
    for s in (1, -1):
        P = rail_path() * np.array([1, s, 1])
        tube(md, P, np.array([0, 0, 1.0]), sec, R['frame'])
    for x, w, h in ((2.48, 0.10, 0.11), (1.30, 0.08, 0.09), (0.15, 0.07, 0.08), (-1.20, 0.08, 0.09),
                    (-2.32, 0.07, 0.10), (-2.98, 0.09, 0.10)):
        c = rail_at(x)
        path = np.array([[x, y, c[2]] for y in np.linspace(-c[1], c[1], 4)])
        tube(md, path, np.array([0, 0, 1.0]), rounded_rect(h, w, 0.012, n_corner=4), R['frame'])


# ---------------------------------------------------------------------------
# suspension delantera (lado izquierdo; el derecho es espejo)
# ---------------------------------------------------------------------------
def front_suspension(md, R):
    yc = TRACK_F / 2
    hub = np.array([XF, yc, WHEEL_Z])
    k_lo = np.array([XF + 0.005, 0.795, 0.300])
    k_hi = np.array([XF - 0.015, 0.765, 0.600])
    cast = R['hub']
    # mangueta: cuerpo fundido entre rotulas, por detras del disco
    pipe(md, [k_lo, hub + np.array([0.0, -0.140, -0.040]), hub + np.array([0.0, -0.145, 0.060]), k_hi],
         0.026, cast, step=0.012, it=2)
    rod(md, hub + np.array([0, -0.165, 0]), hub + np.array([0, -0.090, 0]), 0.060, cast, n=24)
    # brazo inferior (A) y superior
    for (k, pf, pr, r) in ((k_lo, (XF + 0.250, 0.440, 0.350), (XF - 0.240, 0.445, 0.365), 0.024),
                           (k_hi, (XF + 0.180, 0.520, 0.640), (XF - 0.170, 0.520, 0.655), 0.019)):
        pf, pr = np.array(pf), np.array(pr)
        rod(md, pf, k, r, R['frame'])
        rod(md, pr, k, r, R['frame'])
        for p in (pf, pr):     # bujes
            rod(md, p - np.array([0.030, 0, 0]), p + np.array([0.030, 0, 0]), r + 0.012, R['black'])
        revolve_local(md, [(0.0, 0.028), (0.030, 0.020), (0.032, -0.010), (0.0, -0.016)], k, [0, 0, 1.0],
                      R['hub'], n=20)
    # coilover: deposito remoto, resorte naranjo de marca
    lo = np.array([XF - 0.060, 0.650, 0.350])
    hi = np.array([XF - 0.085, 0.640, 0.900])
    ax = normalize(hi - lo)
    rod(md, lo, lo + 0.210 * ax, 0.032, R['frame'])                    # cuerpo
    rod(md, lo + 0.200 * ax, hi, 0.011, R['chrome'])                    # vastago
    for p, rr in ((lo + 0.195 * ax, 0.050), (hi - 0.030 * ax, 0.055)):  # platillos
        revolve_local(md, [(0.0, 0.006), (rr, 0.006), (rr, -0.006), (0.0, -0.006)], p, ax, R['hub'], n=28)
    helix(md, lo + 0.200 * ax, hi - 0.036 * ax, 0.047, 0.0095, 6.2, R['orange'])
    rod(md, hi - 0.030 * ax, hi + 0.030 * ax, 0.040, R['frame'])
    res_a = lo + 0.06 * ax + np.array([-0.010, -0.060, 0.0])
    rod(md, res_a, res_a + 0.200 * ax, 0.026, R['frame'])
    pipe(md, [lo + 0.03 * ax, lo + 0.03 * ax + np.array([0, -0.04, 0.01]), res_a], 0.007, R['black'], it=2)
    # torre del amortiguador
    slab(md, rounded_rect(0.20, 0.14, 0.02), (hi + np.array([0, 0, 0.035]), np.array([1.0, 0, 0]),
                                             np.array([0, 1.0, 0]), np.array([0, 0, 1.0])), 0.0, 0.010, R['frame'])
    # semieje con guardapolvos
    a = np.array([XF + 0.010, 0.230, 0.405])
    b = hub + np.array([0, -0.170, 0])
    rod(md, a, b, 0.019, R['frame'])
    ab = normalize(b - a)
    bellows(md, a + 0.02 * ab, a + 0.14 * ab, 0.032, 0.022, 6, R['black'])
    bellows(md, b - 0.13 * ab, b - 0.01 * ab, 0.024, 0.038, 6, R['black'])
    # barra de direccion
    rod(md, np.array([XF + 0.135, 0.300, 0.430]), np.array([XF + 0.140, 0.760, 0.445]), 0.012, R['frame'])
    revolve_local(md, [(0.0, 0.012), (0.020, 0.008), (0.020, -0.008), (0.0, -0.012)],
                  np.array([XF + 0.140, 0.760, 0.445]), [0, 0, 1.0], R['hub'], n=16)
    bellows(md, np.array([XF + 0.135, 0.230, 0.430]), np.array([XF + 0.135, 0.330, 0.430]), 0.024, 0.016, 5,
            R['black'])


# ---------------------------------------------------------------------------
# eje trasero, ballestas y amortiguadores
# ---------------------------------------------------------------------------
def rear_axle(md, R):
    z = WHEEL_Z
    yc = TRACK_R / 2
    rod(md, (XR, -yc + 0.16, z), (XR, yc - 0.16, z), 0.046, R['frame'], n=24)
    for s in (1, -1):    # campanas de freno / punta de eje
        rod(md, (XR, s * (yc - 0.17), z), (XR, s * (yc - 0.10), z), 0.085, R['hub'], n=28)
    # diferencial
    c = np.array([XR, 0.060, z])
    revolve_local(md, [(0.0, 0.150), (0.090, 0.140), (0.150, 0.060), (0.160, -0.020), (0.120, -0.110),
                       (0.060, -0.140), (0.0, -0.145)], c, [1.0, 0, 0], R['hub'], n=40)
    revolve_local(md, [(0.0, -0.140), (0.048, -0.160), (0.044, -0.260), (0.0, -0.265)], c,
                  [-1.0, 0, 0], R['hub'], n=24)
    # tapa con nervios y pernos
    revolve_local(md, [(0.0, -0.165), (0.120, -0.150), (0.150, -0.130)][::-1], c, [1.0, 0, 0], R['frame'], n=40)
    for s in (1, -1):
        ys = s * 0.560
        # ballesta: hojas apiladas que siguen el mismo arco
        x0, x1 = XR + 0.720, XR - 0.700
        z_c = z - 0.046 - 0.012
        for k, (L, dz) in enumerate(((1.42, 0.0), (1.30, 0.010), (1.05, 0.020), (0.80, 0.030), (0.55, 0.040))):
            xs = np.linspace(-L / 2, L / 2, 40)
            u = xs / 0.71
            zz = z_c - dz + 0.125 * u ** 2
            path = np.stack([XR + 0.010 + xs, np.full(len(xs), ys), zz], -1)
            tube(md, path, np.array([0, 0, 1.0]), rounded_rect(0.0085, 0.064, 0.002, n_corner=2), R['frame'])
        # ojos y gemelo
        for xe, ze in ((x0, z_c + 0.125 * ((x0 - XR - 0.01) / 0.71) ** 2),
                       (x1, z_c + 0.125 * ((x1 - XR - 0.01) / 0.71) ** 2)):
            rod(md, (xe, ys - 0.040, ze + 0.012), (xe, ys + 0.040, ze + 0.012), 0.022, R['frame'])
            rod(md, (xe, ys - 0.045, ze + 0.012), (xe, ys + 0.045, ze + 0.012), 0.010, R['bolt_dark'])
            top = rail_at(xe)[2] - 0.080
            slab(md, rounded_rect(0.070, top - ze + 0.04, 0.01, center=(xe, (top + ze) / 2 + 0.01)),
                 (np.array([0, ys + 0.048, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]),
                  np.array([0, 1.0, 0])), 0.0, 0.006, R['frame'])
        # abrazaderas en U
        for dx in (-0.055, 0.055):
            for dy in (-0.040, 0.040):
                rod(md, (XR + dx, ys + dy, z_c - 0.060), (XR + dx, ys + dy, z + 0.050), 0.008, R['bolt_dark'])
        slab(md, rounded_rect(0.15, 0.10, 0.01), (np.array([XR, ys, z_c - 0.060]), np.array([1.0, 0, 0]),
                                                  np.array([0, 1.0, 0]), np.array([0, 0, 1.0])), -0.012, 0.0,
             R['frame'])
        # amortiguador (escalonado: uno adelante y otro atras del eje)
        dxs = 0.16 if s > 0 else -0.16
        lo = np.array([XR + dxs, ys + 0.005, z - 0.060])
        hi = np.array([XR + dxs * 1.55, 0.500 * s, 0.860])
        ax = normalize(hi - lo)
        rod(md, lo, lo + 0.26 * ax, 0.033, R['frame'])
        rod(md, lo + 0.25 * ax, hi, 0.011, R['chrome'])
        rod(md, hi - 0.17 * ax, hi, 0.036, R['frame'])
        rod(md, lo + 0.03 * ax + np.array([0, 0.065 * s, 0]), lo + 0.24 * ax + np.array([0, 0.065 * s, 0]),
            0.024, R['orange'])                                   # deposito remoto naranjo
        rod(md, lo - np.array([0, 0.035, 0]), lo + np.array([0, 0.035, 0]), 0.018, R['black'])


# ---------------------------------------------------------------------------
# caja, transfer, cardanes
# ---------------------------------------------------------------------------
def drivetrain(md, R):
    cast = R['hub']
    rings = []
    for x, w, h, zc in ((1.30, 0.40, 0.26, 0.520), (1.05, 0.34, 0.24, 0.505), (0.80, 0.26, 0.20, 0.495),
                        (0.55, 0.22, 0.17, 0.490), (0.40, 0.28, 0.20, 0.480), (0.22, 0.24, 0.17, 0.485)):
        Q = rounded_rect(w, h, 0.05, n_corner=6, n_side=64)
        rings.append(np.stack([np.full(len(Q), x), Q[:, 0], zc + Q[:, 1]], -1))
    from details_body import loft_sections
    loft_sections(md, rings, cast)
    # cardan delantero y diferencial delantero
    fd = np.array([XF + 0.010, 0.110, 0.405])
    revolve_local(md, [(0.0, 0.120), (0.080, 0.110), (0.120, 0.040), (0.125, -0.030), (0.080, -0.100),
                       (0.0, -0.110)], fd, [0, 1.0, 0], cast, n=36)
    rod(md, (0.42, 0.090, 0.440), fd + np.array([-0.130, 0, 0]), 0.030, R['frame'])
    # cardan trasero en dos tramos con soporte central
    a = np.array([0.20, 0.010, 0.450])
    m = np.array([-0.700, 0.035, 0.445])
    b = np.array([XR + 0.265, 0.060, WHEEL_Z + 0.010])
    rod(md, a, m, 0.045, R['frame'], n=24)
    rod(md, m, b, 0.045, R['frame'], n=24)
    rod(md, m - np.array([0.040, 0, 0]), m + np.array([0.040, 0, 0]), 0.060, R['black'])
    for p in (a, m, b):
        rod(md, p - np.array([0.022, 0, 0]), p + np.array([0.022, 0, 0]), 0.055, cast)


# ---------------------------------------------------------------------------
# escape: silenciador central y doble cola al lado derecho
# ---------------------------------------------------------------------------
def exhaust(md, R):
    pipe_mat = R['hub']
    P1 = pipe(md, [(1.20, -0.230, 0.360), (0.80, -0.300, 0.350), (0.10, -0.330, 0.350), (-0.25, -0.330, 0.360)],
              0.035, pipe_mat)
    # silenciador ovalado
    rings = []
    for x in np.linspace(-0.25, -0.95, 14):
        Q = rounded_rect(0.22, 0.14, 0.065, n_corner=8, n_side=56)
        k = 0.92 + 0.08 * np.sin(np.pi * (x + 0.25) / -0.70)
        rings.append(np.stack([np.full(len(Q), x), -0.330 + k * Q[:, 0], 0.385 + k * Q[:, 1]], -1))
    from details_body import loft_sections
    loft_sections(md, rings, R['frame'])
    pipe(md, [(-0.95, -0.330, 0.380), (-1.30, -0.360, 0.400), (-1.55, -0.420, 0.610), (-2.15, -0.430, 0.620),
              (-2.35, -0.500, 0.460), (-2.55, -0.585, 0.400), (-2.80, -0.615, 0.415), (-2.90, -0.620, 0.425)],
         0.035, pipe_mat)
    # doble cola de acero inoxidable (divisor en Y)
    for dy in (-0.045, 0.045):
        # la punta queda ~14 mm detras de la cara del parachoques trasero (X_REAR - 0.012)
        pipe(md, [(-2.89, -0.620, 0.425), (-2.94, -0.620 + dy * 0.8, 0.425), (-2.978, -0.620 + dy, 0.425),
                  (-2.993, -0.620 + dy, 0.425)], 0.029, pipe_mat, it=2, step=0.008)
        c = np.array([-2.988, -0.620 + dy, 0.425])
        prof = [(0.0335, 0.0), (0.0335, 0.074), (0.0395, 0.084), (0.0405, 0.090), (0.0355, 0.092),
                (0.0330, 0.084)]
        revolve_local(md, prof, c, [-1.0, 0, 0], R['chrome'], n=28, flip=True)


# ---------------------------------------------------------------------------
# rueda de repuesto (horizontal, colgada bajo la caja)
# ---------------------------------------------------------------------------
def spare(md, R):
    import wheels
    T = np.eye(4)
    T[:3, :3] = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])     # eje y -> eje z
    T[:3, 3] = [-2.470, 0.0, 0.470]
    md.merge(wheels.tire_mesh(R['rubber'], 0.4, loaded=False).transformed(T))
    # llanta de acero simple (vista por dentro)
    c = np.array([-2.470, 0.0, 0.470])
    prof = [(0.0, -0.020), (0.090, -0.020), (0.120, -0.045), (0.180, -0.050), (0.200, -0.110), (0.214, -0.125),
            (0.218, 0.110), (0.200, 0.120)]
    revolve_local(md, prof, c, [0, 0, 1.0], R['rim'], n=48)
    rod(md, c + np.array([0, 0, -0.030]), c + np.array([0, 0, 0.400]), 0.010, R['bolt_dark'])


def engine_bay(md, R):
    """Vano motor oscuro bajo el capot (por la junta capot/guardabarros no se ve hacia la cabina)."""
    blk = R['frame']
    X = lambda: np.array([1.0, 0, 0])
    # muro de fuego superior y bandeja del vano
    slab(md, rounded_rect(1.84, 0.56, 0.02), (np.array([1.255, 0, 1.170]), np.array([0, 1.0, 0]),
                                              np.array([0, 0, 1.0]), np.array([1.0, 0, 0])), 0.0, 0.006, blk)
    slab(md, rounded_rect(1.20, 1.50, 0.04, center=(1.86, 0.0)),
         (np.array([0, 0, 0.985]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])),
         0.0, 0.006, blk)
    # faldones interiores de los guardabarros: el borde de arriba sigue la junta del capot 40 mm
    # mas abajo (si no, se mete en el doblez del capot y se ve por la junta)
    import body_front as bf
    Mh = bf.hood_master()
    xs = np.linspace(1.26, 2.46, 40)
    zt = Mh.eval(xs, np.zeros(len(xs)))[:, 2] - 0.040
    poly = np.array([(x, 0.98) for x in xs] + [(x, z) for x, z in zip(xs[::-1], zt[::-1])])
    for s in (1, -1):
        slab(md, poly, (np.array([0, s * 0.765, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]),
                        np.array([0, s * 1.0, 0])), 0.0, 0.006, blk)
    # frente del vano (detras del radiador, entre los faros)
    slab(md, rounded_rect(1.24, 0.34, 0.02, center=(0.0, 1.15)),
         (np.array([2.465, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), np.array([1.0, 0, 0])),
         0.0, 0.006, blk)
    # motor (tapa) para que el vano no sea una caja vacia
    rings = []
    for x in np.linspace(1.45, 2.35, 12):
        k = np.sqrt(max(1 - ((x - 1.90) / 0.45) ** 8, 0.05))
        Q = rounded_rect(0.62 * (0.9 + 0.1 * k), 0.20 * k, 0.06 * k + 0.002, n_corner=6, n_side=56)
        rings.append(np.stack([np.full(len(Q), x), Q[:, 0], 1.09 + Q[:, 1]], -1))
    from details_body import loft_sections
    loft_sections(md, rings, R['hub'])


def build_all(md, R):
    engine_bay(md, R)
    for s in (1, -1):
        for kind in ('front', 'rear'):
            m = MeshData()
            liner(m, R['liner'], kind)
            md.merge(m if s > 0 else m.transformed(MIR))
    underbody(md, R)
    frame(md, R)
    m = MeshData()
    front_suspension(m, R)
    md.merge(m)
    md.merge(m.transformed(MIR))
    rear_axle(md, R)
    drivetrain(md, R)
    exhaust(md, R)
    spare(md, R)
