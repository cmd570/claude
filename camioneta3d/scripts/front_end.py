"""front_end.py - frente: marco de la parrilla, faros, parachoques, cubrecarter y parachoques trasero."""
import numpy as np
from geo import (normalize, round_polygon, resample_polyline, grid_faces, orient_grid_faces,
                 grid_normals, MeshData, poly_area, arclen, sweep, frames_along, sstep)
from dims import *

# ---------------------------------------------------------------------------
# superficie frontal: x = X_face(y, z)
# ---------------------------------------------------------------------------
X_FACE0 = 2.768


def X_face(y, z):
    y = np.asarray(y, float)
    z = np.asarray(z, float)
    ay = np.abs(y)
    x = X_FACE0 - 0.030 * (ay / 0.95) ** 2 - 0.040 * np.clip((z - 0.90) / 0.45, 0, 1.2)
    c = np.clip((ay - 0.80) / 0.185, 0, None)
    x = x - 0.078 * c ** 2.1
    return x


def face_normal(y, z, h=1e-4):
    y = np.asarray(y, float)
    z = np.asarray(z, float)
    dxdy = (X_face(y + h, z) - X_face(y - h, z)) / (2 * h)
    dxdz = (X_face(y, z + h) - X_face(y, z - h)) / (2 * h)
    return normalize(np.stack([np.ones_like(y), -dxdy, -dxdz], -1))


def grille_outline():
    """Hueco de la parrilla (vista frontal y,z), antihorario."""
    pts = [(0.598, 1.262), (-0.598, 1.262), (-0.598, 0.985), (-0.505, 0.882), (0.505, 0.882),
           (0.598, 0.985)]
    return round_polygon(np.array(pts), [0.030, 0.030, 0.026, 0.040, 0.040, 0.026], n_arc=10)


def projected_sweep(md, outline, profile_fn, mat, n=None, closed=True, face=X_face):
    """Barre un perfil (w, h) a lo largo de un contorno frontal (y,z):
    (y,z) = p + w * normal_hacia_afuera ; x = face(y,z) + h."""
    P = np.asarray(outline, float)
    if n:
        P = resample_polyline(P, n, closed=closed)
    if closed:
        t = np.roll(P, -1, 0) - np.roll(P, 1, 0)
    else:
        t = np.gradient(P, axis=0)
    t = normalize(t)
    nout = np.stack([t[:, 1], -t[:, 0]], -1)
    if closed and poly_area(P) < 0:
        nout = -nout
    rows = []
    for i in range(len(P)):
        prof = np.asarray(profile_fn(i, P[i]), float)
        yz = P[i][None] + prof[:, 0:1] * nout[i][None]
        x = face(yz[:, 0], yz[:, 1]) + prof[:, 1]
        rows.append(np.stack([x, yz[:, 0], yz[:, 1]], -1))
    V = np.array(rows)
    N = grid_normals(V, closed_a=closed)
    # orientar hacia adelante en promedio
    if np.mean(N[..., 0]) < 0:
        N = -N
    F = grid_faces(V.shape[0], V.shape[1], closed_a=closed)
    F = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, N.reshape(-1, 3), mat)
    return V, N


def _profile(pts, radii, n):
    return resample_polyline(round_polygon(np.array(pts), radii, n_arc=6, closed=False), n)


def grille_surround(md, mat_paint, mat_black):
    G = resample_polyline(grille_outline(), 560, closed=True)

    def prof(i, p):
        y, z = p
        top = sstep((z - 1.16) / 0.06)          # barra superior mas ancha (luces ambar)
        W = 0.052 + 0.026 * top
        pts = [(-0.030, -0.075), (-0.006, -0.064), (-0.002, -0.020), (0.000, -0.004), (0.010, 0.004),
               (W * 0.55, 0.009), (W - 0.010, 0.004), (W, -0.008), (W + 0.001, -0.050)]
        rad = [0, 0.004, 0.003, 0.003, 0.006, 0.02, 0.008, 0.004, 0]
        return _profile(pts, rad, 34)
    return projected_sweep(md, G, prof, mat_paint)


def grille_backing(md, mat_mesh, mat_rad):
    """Malla de panal propia y radiador detras (para que no se vea hueco)."""
    import triangle as tr
    G = resample_polyline(grille_outline(), 300, closed=True)
    G2 = G * 1.02
    d = {'vertices': G2, 'segments': np.array([(i, (i + 1) % len(G2)) for i in range(len(G2))])}
    r = tr.triangulate(d, 'pqa0.004Q')
    V2 = r['vertices']
    x = X_face(V2[:, 0], V2[:, 1]) - 0.070
    V = np.stack([x, V2[:, 0], V2[:, 1]], -1)
    N = np.tile([1.0, 0, 0], (len(V), 1))
    F = orient_grid_faces(V, N, [list(f) for f in r['triangles']])
    md.add(V, F, N, mat_mesh)
    # radiador
    Vr = np.array([[2.50, -0.75, 0.75], [2.50, 0.75, 0.75], [2.50, 0.75, 1.30], [2.50, -0.75, 1.30]])
    md.add(Vr, [[0, 1, 2, 3]], np.tile([1.0, 0, 0], (4, 1)), mat_rad)


def headlight_outline(side=1):
    pts = [(0.668, 1.345), (0.668, 0.952), (0.900, 0.946), (0.978, 0.992), (0.978, 1.345)]
    P = round_polygon(np.array(pts), [0.020, 0.030, 0.050, 0.030, 0.030], n_arc=10)
    P = P * np.array([side, 1.0])
    if side < 0:
        P = P[::-1]
    return P


def headlight_lens(md, mat_lens, mat_housing, side=1):
    import triangle as tr
    O = resample_polyline(headlight_outline(side), 260, closed=True)
    d = {'vertices': O, 'segments': np.array([(i, (i + 1) % len(O)) for i in range(len(O))])}
    r = tr.triangulate(d, 'pqa0.0002Q')
    V2 = r['vertices']
    x = X_face(V2[:, 0], V2[:, 1]) + 0.004
    V = np.stack([x, V2[:, 0], V2[:, 1]], -1)
    N = face_normal(V2[:, 0], V2[:, 1])
    F = orient_grid_faces(V, N, [list(f) for f in r['triangles']])
    md.add(V, F, N, mat_lens)
    # carcasa: el mismo contorno 70 mm hacia atras (fondo negro) + paredes
    xb = X_face(V2[:, 0], V2[:, 1]) - 0.075
    Vb = np.stack([xb, V2[:, 0], V2[:, 1]], -1)
    md.add(Vb, [list(f) for f in r['triangles']], np.tile([1.0, 0, 0], (len(Vb), 1)), mat_housing)
    wall = []
    for k in np.linspace(0, 1, 6):
        wall.append(np.stack([X_face(O[:, 0], O[:, 1]) + 0.004 - 0.079 * k, O[:, 0], O[:, 1]], -1))
    W = np.array(wall).transpose(1, 0, 2)
    Nw = grid_normals(W, closed_a=True)
    F = grid_faces(W.shape[0], W.shape[1], closed_a=True)
    md.add(W.reshape(-1, 3), F, Nw.reshape(-1, 3), mat_housing)


# ---------------------------------------------------------------------------
# parachoques (barridos sobre un camino en planta)
# ---------------------------------------------------------------------------
def plan_path(pts, radii, n):
    P = round_polygon(np.array(pts), radii, n_arc=14, closed=False)
    return resample_polyline(P, n)


def bumper_sweep(md, path_xy, profile_fn, mat, outward_sign=1.0, caps=True):
    """path_xy: (n,2) en planta (x,y); perfil (n_off, z) con n_off hacia afuera del camino.
    caps: cierra los extremos con tapas planas."""
    P = np.asarray(path_xy, float)
    t = normalize(np.gradient(P, axis=0))
    nout = np.stack([t[:, 1], -t[:, 0]], -1) * outward_sign
    rows = []
    for i in range(len(P)):
        prof = np.asarray(profile_fn(i, P[i]), float)
        xy = P[i][None] + prof[:, 0:1] * nout[i][None]
        rows.append(np.stack([xy[:, 0], xy[:, 1], prof[:, 1]], -1))
    V = np.array(rows)
    N = grid_normals(V)
    c = V.mean((0, 1))
    if np.sum(N * (V - c)) < 0:
        N = -N
    F = grid_faces(V.shape[0], V.shape[1])
    F = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, N.reshape(-1, 3), mat)
    if caps:
        for k, sgn in ((0, -1), (len(P) - 1, 1)):
            ring = V[k]
            ctr = ring.mean(0)
            nrm = normalize(np.array([t[k][0], t[k][1], 0.0]) * sgn)
            Vc = np.vstack([ring, ctr[None]])
            m = len(ring)
            Fc = [[i, i + 1, m] for i in range(m - 1)]
            Fc = orient_grid_faces(Vc, np.tile(nrm, (m + 1, 1)), Fc)
            md.add(Vc, Fc, np.tile(nrm, (m + 1, 1)), mat)
    return V, N


def front_bumper(md, mat_bumper, mat_skid):
    xa = XF + 0.490
    pts = [(xa, -1.030), (2.56, -1.040), (X_FRONT - 0.020, -0.84), (X_FRONT, 0.0),
           (X_FRONT - 0.020, 0.84), (2.56, 1.040), (xa, 1.030)]
    path = plan_path(pts, [0, 0.16, 0.55, 0, 0.55, 0.16, 0], 320)
    n = len(path)

    def prof(i, p):
        y = abs(p[1])
        side = sstep((y - 0.80) / 0.22)            # en las puntas el tope baja a la tapa
        ztop = 0.864 - 0.030 * side
        pts = [(-0.150, ztop - 0.004), (-0.004, ztop), (0.006, ztop - 0.012), (0.014, 0.712),
               (0.002, 0.702), (0.002, 0.690), (0.012, 0.680), (0.012, 0.565), (0.000, 0.540),
               (-0.075, 0.492), (-0.200, 0.482)]
        rad = [0, 0.010, 0.006, 0.004, 0.002, 0.002, 0.004, 0.012, 0.010, 0.02, 0]
        return _profile(pts, rad, 52)
    return bumper_sweep(md, path, prof, mat_bumper)


def skid_plate(md, mat_skid):
    """Cubrecarter de aluminio bajo el parachoques (sube hacia adelante)."""
    ys = np.linspace(-0.60, 0.60, 70)
    xs = np.linspace(X_FRONT - 0.075, XF + 0.08, 48)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    t = (X_FRONT - 0.075 - X) / (X_FRONT - 0.075 - (XF + 0.08))
    Z = 0.490 - 0.175 * sstep(t / 0.45) - 0.004 * (1 - (Y / 0.6) ** 2)
    # bordes laterales doblados hacia arriba
    edge = np.clip((np.abs(Y) - 0.56) / 0.04, 0, 1)
    Z = Z + 0.030 * edge ** 2
    V = np.stack([X, Y, Z], -1)
    N = grid_normals(V)
    if N[..., 2].mean() > 0:
        N = -N
    F = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), grid_faces(*V.shape[:2]))
    md.add(V.reshape(-1, 3), F, N.reshape(-1, 3), mat_skid)


def rear_bumper(md, mat_bumper):
    xa = XR - 0.540
    # esquinas casi rectas (como los parachoques de acero de las camionetas off-road): cubren la
    # esquina de la caja (x -3,01, y +-0,99); con la esquina redonda de 0,30 m la caja y el pilar
    # asomaban por fuera y la pisadera de la esquina quedaba volando
    pts = [(xa, 1.000), (X_REAR + 0.050, 1.012), (X_REAR, 0.900), (X_REAR, -0.900), (X_REAR + 0.050, -1.012),
           (xa, -1.000)]
    path = plan_path(pts, [0, 0.040, 0.100, 0.100, 0.040, 0], 280)

    def prof(i, p):
        pts = [(-0.215, 0.802), (-0.004, 0.804), (0.004, 0.792), (0.010, 0.660), (0.002, 0.650),
               (0.010, 0.640), (0.012, 0.560), (0.000, 0.522), (-0.12, 0.480)]
        rad = [0, 0.010, 0.006, 0.004, 0.002, 0.004, 0.010, 0.010, 0]
        return _profile(pts, rad, 120)     # ~5 mm: la ranura de la pisadera queda redonda
    return bumper_sweep(md, path, prof, mat_bumper)
