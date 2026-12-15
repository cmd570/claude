"""interior.py - habitaculo (diseno propio) visto a traves de los vidrios: tablero con
pantalla, cuadro de instrumentos y salidas de aire, volante de 3 rayos a la izquierda (Chile),
asientos con laterales, banca trasera, consola, paneles de puertas, piso, techo interior,
parasoles y espejo retrovisor."""
import numpy as np
from dims import *
from geo import (MeshData, normalize, round_polygon, resample_polyline, rounded_rect, sstep, grid_faces,
                 orient_grid_faces, grid_normals)
from details_front import slab, tube, revolve_local, basis
from details_body import loft_sections
import body_cab as bc

Z_FLOOR = 0.585
DRIVER_Y = 0.400


def profile(pts, radii, n=64):
    return resample_polyline(round_polygon(np.array(pts, float), radii, n_arc=8), n, closed=True)


def extrude_y(md, poly_xz, y0, y1, mat, bevel=0.0):
    """Solido de seccion (x, z) entre y0 e y1."""
    fr = (np.array([0, y0, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0]))
    slab(md, poly_xz, fr, 0.0, y1 - y0, mat, bevel=bevel, bevel_n=3)


# ---------------------------------------------------------------------------
# tablero
# ---------------------------------------------------------------------------
def dashboard(md, R):
    sec = profile([(1.27, 1.445), (0.96, 1.418), (0.855, 1.378), (0.835, 1.215), (0.880, 1.040),
                   (1.040, 0.960), (1.270, 0.960)], [0, 0.06, 0.03, 0.05, 0.06, 0.03, 0], 120)
    extrude_y(md, sec, -0.885, 0.885, R['interior'], bevel=0.02)
    # cubierta del cuadro de instrumentos (conductor)
    hood = profile([(0.990, 1.405), (0.815, 1.440), (0.790, 1.418), (0.800, 1.330), (0.990, 1.330)],
                   [0, 0.025, 0.012, 0.01, 0], 80)
    extrude_y(md, hood, DRIVER_Y - 0.190, DRIVER_Y + 0.190, R['interior'], bevel=0.018)
    # cuadro (pantalla negra) con dos anillos
    fr = (np.array([0.822, DRIVER_Y, 1.372]), np.array([0, -1.0, 0]), np.array([0.12, 0, 1.0]) / 1.007,
          np.array([-1.0, 0, 0.12]) / 1.007)
    slab(md, rounded_rect(0.320, 0.085, 0.02), fr, 0.0, 0.004, R['black_gloss'])
    for du in (-0.090, 0.090):
        c = fr[0] + du * fr[1] + 0.004 * fr[3]
        revolve_local(md, [(0.034, 0.002), (0.038, 0.004), (0.041, 0.0)], c, fr[3], R['chrome'], n=32)
    # pantalla central y salidas de aire
    n = normalize(np.array([-1.0, 0, 0.18]))
    eu = np.array([0, -1.0, 0])
    ev = normalize(np.cross(n, eu))
    if ev[2] < 0:
        ev = -ev
    P = np.array([0.836, 0.0, 1.255])
    slab(md, rounded_rect(0.330, 0.205, 0.014), (P, eu, ev, n), 0.0, 0.012, R['black_gloss'], bevel=0.003)
    slab(md, rounded_rect(0.300, 0.180, 0.008), (P, eu, ev, n), 0.012, 0.0135, R['glass_dark'])
    for yc in (-0.740, -0.230, 0.230, 0.740):
        c = np.array([0.838, yc, 1.335])
        slab(md, rounded_rect(0.130, 0.048, 0.012), (c, eu, np.array([0, 0, 1.0]), np.array([-1.0, 0, 0])),
             -0.004, 0.003, R['black_gloss'], bevel=0.002)
        for k in range(4):
            slab(md, rounded_rect(0.118, 0.004, 0.0015, center=(0, -0.016 + k * 0.011)),
                 (c, eu, np.array([0, 0, 1.0]), np.array([-1.0, 0, 0])), 0.003, 0.005, R['chrome_dark'])
    # franja naranja de acento sobre el tablero (marca)
    acc = profile([(0.858, 1.300), (0.842, 1.300), (0.842, 1.292), (0.858, 1.292)], [0.002] * 4, 16)
    extrude_y(md, acc, -0.86, -0.34, R['orange'])
    extrude_y(md, acc, 0.62, 0.86, R['orange'])


def steering_wheel(md, R):
    C = np.array([0.660, DRIVER_Y, 1.265])
    ax = normalize(np.array([0.906, 0.0, -0.423]))      # de la rueda hacia el tablero
    e1, a, e2 = basis(ax, (0, 0, 1.0))
    # aro
    ang = np.linspace(0, 2 * np.pi, 96, endpoint=False)
    rim = C + 0.188 * (np.cos(ang)[:, None] * e1 + np.sin(ang)[:, None] * e2)
    sec = np.stack([0.0165 * np.cos(np.linspace(0, 2 * np.pi, 16, endpoint=False)),
                    0.0200 * np.sin(np.linspace(0, 2 * np.pi, 16, endpoint=False))], -1)
    tube(md, rim, np.tile(ax, (len(rim), 1)), sec, R['seat'], closed_path=True)
    # rayos (izquierdo, derecho e inferior)
    for th in (0.0, np.pi, -np.pi / 2):
        d = np.cos(th) * e1 + np.sin(th) * e2
        path = np.array([C + 0.050 * d + 0.012 * ax, C + 0.110 * d + 0.020 * ax, C + 0.178 * d + 0.004 * ax])
        tube(md, path, np.tile(ax, (3, 1)), rounded_rect(0.012, 0.040, 0.005, n_corner=3), R['chrome_dark'])
    # cubo (bolsa de aire) y columna
    revolve_local(md, [(0.0, -0.030), (0.062, -0.028), (0.072, -0.010), (0.070, 0.030), (0.040, 0.050),
                       (0.0, 0.052)], C + 0.035 * ax, -ax, R['interior'], n=40)
    revolve_local(md, [(0.0, 0.0), (0.048, 0.0), (0.050, -0.230), (0.0, -0.232)], C + 0.07 * ax, -ax, R['interior'],
                  n=28)


# ---------------------------------------------------------------------------
# asientos
# ---------------------------------------------------------------------------
def cushion_section(W, h=0.13, bol=0.035):
    return profile([(-W / 2, 0.0), (W / 2, 0.0), (W / 2, h - 0.010), (W / 2 - 0.045, h + bol),
                    (W / 2 - 0.115, h), (-W / 2 + 0.115, h), (-W / 2 + 0.045, h + bol), (-W / 2, h - 0.010)],
                   [0.02, 0.02, 0.03, 0.03, 0.03, 0.03, 0.03, 0.03], 96)


def seat(md, R, yc, x_front=0.540, x_back=0.020, z_base=0.800, W=0.540, front=True, heads=(0.0,)):
    m = R['seat']
    # base y riel
    slab(md, rounded_rect(x_front - x_back - 0.06, W - 0.10, 0.02, center=((x_front + x_back) / 2, yc)),
         (np.array([0, 0, Z_FLOOR]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])),
         0.0, z_base - Z_FLOOR, R['interior'])
    # cojin: secciones a lo largo de x, inclinado 4 grados
    rings = []
    Q = cushion_section(W)
    xs = np.linspace(x_back, x_front, 26)
    for x in xs:
        t = (x - x_back) / (x_front - x_back)
        k = np.sqrt(max(1 - ((t - 0.55) / 0.45) ** 8, 0.02)) if t > 0.55 else 1.0
        zz = z_base + 0.07 * t
        rings.append(np.stack([np.full(len(Q), x), yc + Q[:, 0], zz + k * Q[:, 1]], -1))
    loft_sections(md, rings, m)
    # respaldo: secciones a lo largo de su eje (inclinado ~17 grados hacia atras)
    lean = np.radians(17 if front else 12)
    base = np.array([x_back + 0.045, yc, z_base + 0.080])
    up = np.array([-np.sin(lean), 0, np.cos(lean)])
    fwd = np.array([np.cos(lean), 0, np.sin(lean)])
    H = 0.640
    rings = []
    for t in np.linspace(0, 1, 30):
        wt = W * (1.0 - 0.10 * t ** 2)
        bol = 0.040 * (1 - 0.6 * t)
        sec = profile([(-wt / 2, -0.06), (wt / 2, -0.06), (wt / 2, 0.050), (wt / 2 - 0.040, 0.050 + bol + 0.03),
                       (wt / 2 - 0.110, 0.045), (-wt / 2 + 0.110, 0.045), (-wt / 2 + 0.040, 0.050 + bol + 0.03),
                       (-wt / 2, 0.050)], [0.02, 0.02, 0.03, 0.03, 0.03, 0.03, 0.03, 0.03], 96)
        k = np.sqrt(max(1 - ((t - 0.80) / 0.20) ** 6, 0.03)) if t > 0.80 else 1.0
        c = base + t * H * up
        rings.append(c + sec[:, 0:1] * np.array([0, 1.0, 0]) + (k * sec[:, 1:2]) * fwd)
    loft_sections(md, rings, m)
    # cabeceras con postes cromados
    top0 = base + (H + 0.060) * up
    for hy in heads:
        top = top0 + np.array([0, hy, 0])
        rings = []
        for t in np.linspace(0, 1, 14):
            k = np.sqrt(max(1 - (2 * t - 1) ** 6, 0.05))
            sec = rounded_rect(0.250 * (0.85 + 0.15 * k), 0.100 * k, 0.040 * k + 0.002, n_corner=8, n_side=64)
            c = top + (t * 0.170) * up
            rings.append(c + sec[:, 0:1] * np.array([0, 1.0, 0]) + sec[:, 1:2] * fwd)
        loft_sections(md, rings, m)
        for dy in (-0.075, 0.075):
            a = base + (H - 0.05) * up + np.array([0, hy + dy, 0])
            tube(md, np.array([a, a + 0.12 * up]), np.array([1.0, 0, 0]),
                 np.stack([0.0065 * np.cos(np.linspace(0, 6.28, 12, endpoint=False)),
                           0.0065 * np.sin(np.linspace(0, 6.28, 12, endpoint=False))], -1), R['chrome'])
    if not front:
        return
    # vivo naranjo sobre la cresta de los laterales del respaldo
    ts = np.linspace(0.08, 0.76, 24)
    for sgn in (-1, 1):
        path = []
        for t in ts:
            wt = W * (1.0 - 0.10 * t ** 2)
            bol = 0.040 * (1 - 0.6 * t)
            d = 0.080 + bol - 0.0085
            path.append(base + t * H * up + np.array([0, sgn * (wt / 2 - 0.042), 0]) + d * fwd)
        path = np.array(path)
        tube(md, path, np.tile(fwd, (len(path), 1)),
             np.stack([0.0028 * np.cos(np.linspace(0, 6.28, 8, endpoint=False)),
                       0.0028 * np.sin(np.linspace(0, 6.28, 8, endpoint=False))], -1), R['orange'])


def rear_bench(md, R):
    seat(md, R, 0.0, x_front=-0.440, x_back=-0.940, z_base=0.800, W=1.40, front=False,
         heads=(-0.50, 0.0, 0.50))


def console(md, R):
    sec = profile([(0.80, 0.585), (0.80, 0.86), (0.70, 0.90), (0.18, 0.95), (0.06, 0.93), (0.06, 0.585)],
                  [0, 0.04, 0.03, 0.03, 0.03, 0], 90)
    extrude_y(md, sec, -0.125, 0.125, R['interior'], bevel=0.02)
    # perilla de cambios rotatoria
    revolve_local(md, [(0.0, 0.030), (0.030, 0.028), (0.032, 0.0)], np.array([0.62, 0.0, 0.905]), [0, 0, 1.0],
                  R['chrome_dark'], n=32)


# ---------------------------------------------------------------------------
# puertas, piso, techo, pared trasera
# ---------------------------------------------------------------------------
def door_trims(md, R):
    for s in (1, -1):
        for x0, x1 in ((1.15, 0.115), (0.085, -0.915)):
            poly = round_polygon(np.array([(x0, 0.62), (x1, 0.62), (x1, 1.440), (x0, 1.440)]), [0.03] * 4, 6)
            yb = s * 0.935
            fr = (np.array([0, yb, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, s * 1.0, 0]))
            slab(md, poly, fr, 0.0, 0.020, R['interior'])
            # apoyabrazos y bolsillo
            arm = round_polygon(np.array([(x0 - 0.10, 0.955), (x1 + 0.08, 0.955), (x1 + 0.08, 1.010),
                                          (x0 - 0.10, 1.010)]), [0.02] * 4, 5)
            slab(md, arm, fr, -0.070, 0.0, R['seat'], bevel=0.012)
            pocket = round_polygon(np.array([(x0 - 0.12, 0.66), (x1 + 0.10, 0.66), (x1 + 0.10, 0.80),
                                             (x0 - 0.12, 0.80)]), [0.02] * 4, 5)
            slab(md, pocket, fr, -0.040, 0.0, R['interior'], bevel=0.010)


def floor_and_roof(md, R):
    ys = np.linspace(-0.94, 0.94, 70)
    zt = Z_FLOOR + 0.130 * sstep(np.clip((0.21 - np.abs(ys)) / 0.08, 0, 1))
    xs = np.linspace(-1.135, 1.10, 40)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    P = np.stack([X, Y, np.repeat(zt[None], len(xs), 0)], -1)
    N = grid_normals(P)
    if N[..., 2].mean() < 0:
        N = -N
    md.add(P.reshape(-1, 3), orient_grid_faces(P.reshape(-1, 3), N.reshape(-1, 3), grid_faces(*P.shape[:2])),
           N.reshape(-1, 3), R['interior'])
    # techo interior
    poly = rounded_rect(1.76, 1.70, 0.10, center=(-0.25, 0.0))
    slab(md, poly, (np.array([0, 0, 1.888]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])),
         0.0, 0.008, R['interior'])
    # pared trasera por dentro (bajo la luneta)
    poly = rounded_rect(1.86, 0.90, 0.04, center=(0.0, 1.05))
    slab(md, poly, (np.array([X_CAB_BACK + 0.030, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]),
                    np.array([1.0, 0, 0])), 0.0, 0.010, R['interior'])


def visors_and_mirror(md, R):
    for yc in (0.40, -0.40):
        o = np.array([0.470, yc, 1.872])
        ev = normalize(np.array([1.0, 0, 0.12]))
        slab(md, rounded_rect(0.360, 0.160, 0.030, n_corner=6), (o, np.array([0, 1.0, 0]), ev,
                                                                 normalize(np.cross([0, 1.0, 0], ev))),
             -0.012, 0.012, R['interior'], bevel=0.008)
    # espejo retrovisor
    P = bc.windshield_point(np.array([0.0]), np.array([0.86]))[0]
    m = P + np.array([-0.075, 0, -0.075])
    tube(md, np.array([P + np.array([-0.004, 0, 0]), m]), np.array([0, 1.0, 0]),
         rounded_rect(0.020, 0.030, 0.008, n_corner=3), R['interior'])
    slab(md, rounded_rect(0.250, 0.070, 0.025, n_corner=6), (m, np.array([0, 1.0, 0]), np.array([0, 0, 1.0]),
                                                             np.array([-1.0, 0, 0])), -0.020, 0.012, R['black'],
         bevel=0.008)
    slab(md, rounded_rect(0.236, 0.058, 0.020, n_corner=6), (m, np.array([0, 1.0, 0]), np.array([0, 0, 1.0]),
                                                             np.array([-1.0, 0, 0])), 0.012, 0.0135, R['chrome'])


def build_all(md, R):
    dashboard(md, R)
    steering_wheel(md, R)
    for yc in (DRIVER_Y, -DRIVER_Y):
        seat(md, R, yc)
    rear_bench(md, R)
    console(md, R)
    door_trims(md, R)
    floor_and_roof(md, R)
    visors_and_mirror(md, R)
