"""wheels.py - neumatico todo terreno LT315/70R17 (taco propio), llanta 17x8,5 tipo beadlock
de diseno propio, disco y caliper de freno.

Marco local: eje de la rueda = +Y (hacia afuera del auto), centro en el origen.
Angulo th alrededor de Y: punto = (r sin th, w, r cos th)."""
import numpy as np
from geo import (MeshData, normalize, round_polygon, resample_polyline, arclen, grid_faces,
                 orient_grid_faces, grid_normals, lathe, sstep, poly_area)
from dims import TIRE_R, TIRE_W, RIM_D, RIM_W, WHEEL_Z

R_BEAD = RIM_D / 2            # 0.2159
TREAD_D = 0.0135               # profundidad del taco
R_CARC = TIRE_R - TREAD_D      # base de los tacos (centro)


# ---------------------------------------------------------------------------
# perfil meridiano del neumatico (mitad exterior, desde el centro hacia el talon)
# ---------------------------------------------------------------------------
def tire_half_profile(n=240):
    pts = [(0.000, R_CARC + 0.0025), (0.105, R_CARC + 0.0005), (0.132, R_CARC - 0.006),
           (0.148, 0.395), (0.1575, 0.330), (0.154, 0.285), (0.136, 0.248), (0.121, 0.232),
           (0.112, R_BEAD + 0.004), (0.104, R_BEAD - 0.004)]
    rad = [0, 0.10, 0.022, 0.05, 0.10, 0.06, 0.02, 0.012, 0.004, 0]
    P = round_polygon(np.array(pts), rad, n_arc=10, closed=False)
    return resample_polyline(P, n)


class Profile:
    """Perfil meridiano completo parametrizado por largo de arco t (t=0 en el centro;
    t>0 lado exterior, t<0 lado interior)."""

    def __init__(self):
        H = tire_half_profile()
        self.t_half = arclen(H)
        self.H = H
        # normal hacia afuera de la carcasa (en (w, r))
        d = np.gradient(H, axis=0)
        d = normalize(d)
        nrm = np.stack([d[:, 1], -d[:, 0]], -1)
        # en el centro la normal debe apuntar a +r
        if nrm[0, 1] < 0:
            nrm = -nrm
        self.Nh = nrm
        self.tmax = self.t_half[-1]

    def at(self, t):
        t = np.asarray(t, float)
        s = np.sign(t)
        s[s == 0] = 1
        a = np.abs(t)
        w = np.interp(a, self.t_half, self.H[:, 0]) * s
        r = np.interp(a, self.t_half, self.H[:, 1])
        nw = np.interp(a, self.t_half, self.Nh[:, 0]) * s
        nr = np.interp(a, self.t_half, self.Nh[:, 1])
        n = normalize(np.stack([nw, nr], -1))
        return np.stack([w, r], -1), n


PROF = None


def prof():
    global PROF
    if PROF is None:
        PROF = Profile()
    return PROF


def to3d(th, wr):
    """(th, (w, r)) -> xyz local."""
    w, r = wr[..., 0], wr[..., 1]
    return np.stack([r * np.sin(th), w, r * np.cos(th)], -1)


def carcass(md, mat, n_th=256):
    pr = prof()
    t = np.concatenate([-pr.t_half[::-1], pr.t_half[1:]])
    wr, nn = pr.at(t)
    th = np.linspace(0, 2 * np.pi, n_th, endpoint=False)
    TH, _ = np.meshgrid(th, t, indexing='ij')
    V = to3d(TH, np.broadcast_to(wr, (n_th,) + wr.shape))
    Nl = to3d(TH, np.broadcast_to(nn, (n_th,) + nn.shape))
    F = grid_faces(n_th, len(t), closed_a=True)
    F = orient_grid_faces(V.reshape(-1, 3), Nl.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, Nl.reshape(-1, 3), mat)


# ---------------------------------------------------------------------------
# tacos
# ---------------------------------------------------------------------------
N_PITCH = 54
R_REF = TIRE_R


def block(md, poly_st, height, mat, bevel=0.0018, draft=0.0025, th0=0.0):
    """Taco: poligono (k,2) en (s, t) [s circunferencial a R_REF, t meridiano].
    Se levanta `height` sobre la carcasa siguiendo la normal del perfil."""
    pr = prof()
    P = np.asarray(poly_st, float)
    if poly_area(P) < 0:
        P = P[::-1]
    k = len(P)
    ctr = P.mean(0)
    # contornos: base (con desmoldeo, mas grande), arriba (bisel)
    def ring(off, h):
        # off: desplazamiento hacia afuera del contorno en (s,t); h: altura
        tt = np.roll(P, -1, 0) - np.roll(P, 1, 0)
        tt = normalize(tt)
        no = np.stack([tt[:, 1], -tt[:, 0]], -1)
        Q = P + off * no
        wr, nn = pr.at(Q[:, 1])
        r = wr[:, 1]
        th = th0 + Q[:, 0] / R_REF
        base = to3d(th, wr)
        nrm3 = to3d(th, nn)
        return base + h * nrm3
    rings = [ring(draft, -0.0015), ring(draft * 0.35, height * 0.55), ring(0.0, height - bevel),
             ring(-bevel, height)]
    V = np.vstack(rings + [ring(-bevel * 4, height + 0.0002).mean(0)[None]])
    F = []
    for a in range(len(rings) - 1):
        for i in range(k):
            i2 = (i + 1) % k
            F.append([a * k + i, a * k + i2, (a + 1) * k + i2, (a + 1) * k + i])
    top = (len(rings) - 1) * k
    c = len(rings) * k
    for i in range(k):
        F.append([top + i, top + (i + 1) % k, c])
    F = _orient_out(V, F)
    md.add(V, F, None, mat)


def _orient_out(V, F):
    """Orienta cada cara hacia afuera del centroide de la pieza (piezas casi convexas)."""
    V = np.asarray(V, float)
    c = V.mean(0)
    out = []
    for f in F:
        p = V[f]
        g = np.cross(p[1] - p[0], p[2] - p[0])
        if len(f) == 4 and np.dot(g, g) < 1e-20:
            g = np.cross(p[2] - p[0], p[3] - p[0])
        out.append(list(f) if np.dot(g, p.mean(0) - c) >= 0 else list(f)[::-1])
    return out


def rpoly(pts, r=0.0025, n=3):
    return round_polygon(np.array(pts, float), r, n_arc=n)


def tread(md, mat):
    """Dibujo de taco todo terreno propio, 54 pasos alrededor."""
    pr = prof()
    L = 2 * np.pi * R_REF / N_PITCH      # largo de un paso (~50.8 mm)
    t_sh0 = 0.127                         # borde del ancho de rodado (t)
    for p in range(N_PITCH):
        s0 = p * L
        alt = 1 if p % 2 == 0 else -1
        for side in (1, -1):
            sh = 0.5 * L if side < 0 else 0.0   # escalonado entre mitades
            # bloque central (en Z)
            c = [(s0 + sh + 0.000, 0.006), (s0 + sh + 0.030, 0.006), (s0 + sh + 0.036, 0.022),
                 (s0 + sh + 0.040, 0.040), (s0 + sh + 0.008, 0.040), (s0 + sh + 0.004, 0.024)]
            c = [(a, side * b) for a, b in c]
            block(md, rpoly(c, 0.003), TREAD_D, mat)
            # bloque intermedio (con angulo)
            m = [(s0 + sh + 0.016, 0.050), (s0 + sh + 0.046, 0.050), (s0 + sh + 0.052, 0.072),
                 (s0 + sh + 0.050, 0.093), (s0 + sh + 0.020, 0.093), (s0 + sh + 0.012, 0.072)]
            m = [(a, side * b) for a, b in m]
            block(md, rpoly(m, 0.003), TREAD_D, mat)
            # bloque de hombro: largo/corto alternado, sigue sobre el hombro (taco lateral)
            ext = 0.178 if (p + (0 if side > 0 else 1)) % 2 == 0 else 0.160
            s1 = s0 + sh + 0.004
            sh_pts = [(s1, 0.101), (s1 + 0.040, 0.101), (s1 + 0.042, 0.128), (s1 + 0.036, ext),
                      (s1 + 0.006, ext), (s1 + 0.000, 0.128)]
            sh_pts = [(a, side * b) for a, b in sh_pts]
            hh = TREAD_D if ext < 0.17 else TREAD_D * 0.9
            block(md, rpoly(sh_pts, 0.003), hh, mat)


def deform_loaded(V, z_center=WHEEL_Z, bulge=0.006):
    """Aplana la huella contra el suelo (z_mundo = 0) y abomba el flanco abajo.
    V en coordenadas locales (centro en el origen)."""
    V = V.copy()
    zmin = -z_center
    z = V[:, 2]
    zlow = z.min()
    d = zmin + 0.014
    m = z < d
    k = (d - zmin) / max(d - zlow, 1e-6)
    V[m, 2] = d + (z[m] - d) * k
    V[:, 2] = np.maximum(V[:, 2], zmin)
    # abombar flancos cerca del suelo
    low = np.clip((-V[:, 2] - 0.25) / (z_center - 0.25), 0, 1)
    side = np.abs(V[:, 1]) > 0.09
    r = np.hypot(V[:, 0], V[:, 2])
    w = np.clip((r - 0.24) / 0.15, 0, 1) * np.clip((0.43 - r) / 0.05, 0, 1)
    V[:, 1] += np.sign(V[:, 1]) * bulge * low ** 2 * w * side
    return V


def _rot_y(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def tire_mesh(mat_rubber, rot=0.0, loaded=True):
    md = MeshData()
    carcass(md, mat_rubber)
    tread(md, mat_rubber)
    V, F, N, mi = md.arrays()
    if rot:
        R = _rot_y(rot)
        V = V @ R.T
        N = N @ R.T
    V2 = deform_loaded(V) if loaded else V
    md2 = MeshData()
    md2.add(V2, F, N, 0)
    md2.mat = mi
    return md2


# ---------------------------------------------------------------------------
# llanta 17x8,5 (diseno propio: 6 rayos con bolsillo, aro beadlock con 24 pernos)
# ---------------------------------------------------------------------------
def revolve(md, pts, rad, mat, n=128, n_arc=5, flip=False):
    P = round_polygon(np.array(pts, float), rad, n_arc=n_arc, closed=False)
    P = resample_polyline(P, max(12, int(arclen(P)[-1] / 0.003)))
    # pts en (r, w)
    V = lathe(np.stack([P[:, 0], P[:, 1]], -1), n, axis='y')
    N = grid_normals(V, closed_a=True, flip=flip)
    F = grid_faces(V.shape[0], V.shape[1], closed_a=True)
    F = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, N.reshape(-1, 3), mat)
    return V, N


def prism(md, poly2d, z0, z1, mat, frame, bevel=0.0):
    """Extruye un poligono 2D (u,v) entre z0 y z1 en un marco (origen, eje_u, eje_v, eje_z)."""
    o, eu, ev, ez = [np.asarray(a, float) for a in frame]
    P = np.asarray(poly2d, float)
    if poly_area(P) < 0:
        P = P[::-1]
    k = len(P)
    def at(Q, z):
        return o + Q[:, 0:1] * eu + Q[:, 1:2] * ev + z * ez
    rings = []
    if bevel > 0:
        tt = normalize(np.roll(P, -1, 0) - np.roll(P, 1, 0))
        no = np.stack([tt[:, 1], -tt[:, 0]], -1)
        rings = [at(P - bevel * no, z0), at(P, z0 + bevel), at(P, z1 - bevel), at(P - bevel * no, z1)]
    else:
        rings = [at(P, z0), at(P, z1)]
    V = np.vstack(rings)
    F = []
    for a in range(len(rings) - 1):
        for i in range(k):
            i2 = (i + 1) % k
            F.append([a * k + i, a * k + i2, (a + 1) * k + i2, (a + 1) * k + i])
    import triangle as tr
    d = {'vertices': P, 'segments': np.array([(i, (i + 1) % k) for i in range(k)])}
    r = tr.triangulate(d, 'pQ')
    T = r['triangles']
    if len(r['vertices']) == k:
        nb = (len(rings) - 1) * k
        for a, b, c in T:
            F.append([a, c, b])
            F.append([nb + a, nb + b, nb + c])
    F = _orient_out(V, F)
    md.add(V, F, None, mat)


def wheel_mesh(mats, rot=0.0):
    """mats: dict 'rim', 'lip', 'bolt', 'cap', 'rotor', 'hat', 'caliper', 'hub'.
    rot: giro de la llanta (el caliper y la maza no giran)."""
    md = MeshData()
    W2 = RIM_W / 2
    # barril y pestana interior (r, w)
    revolve(md, [(R_BEAD + 0.012, -W2 - 0.006), (R_BEAD - 0.004, -W2 + 0.004), (R_BEAD - 0.006, -0.016),
                 (0.186, 0.000), (0.186, 0.052), (R_BEAD - 0.006, 0.072), (R_BEAD - 0.004, W2 - 0.004)],
            [0, 0.004, 0.01, 0.01, 0.01, 0.01, 0], mats['rim'])
    # aro beadlock exterior (anillo con cantos redondeados)
    revolve(md, [(0.198, W2 - 0.010), (0.198, W2 + 0.016), (0.236, W2 + 0.016), (0.236, W2 - 0.004),
                 (0.226, W2 - 0.012)], [0, 0.003, 0.004, 0.003, 0], mats['lip'])
    # cara interior del aro (donde nacen los rayos)
    revolve(md, [(0.199, W2 - 0.012), (0.178, W2 - 0.020), (0.176, W2 - 0.045)], [0, 0.006, 0],
            mats['rim'])
    # pernos del beadlock (24)
    for k in range(24):
        a = 2 * np.pi * k / 24 + np.pi / 24
        c = np.array([0.217 * np.sin(a), W2 + 0.016, 0.217 * np.cos(a)])
        hexa = np.array([[0.0052 * np.cos(q), 0.0052 * np.sin(q)] for q in np.linspace(0, 2 * np.pi, 7)[:-1]])
        eu = np.array([np.cos(a), 0, -np.sin(a)])
        ev = np.array([np.sin(a), 0, np.cos(a)])
        prism(md, hexa, 0.0, 0.0045, mats['bolt'], (c, eu, ev, np.array([0, 1.0, 0])), bevel=0.0007)
    # cubo central (r, w)
    revolve(md, [(0.0, W2 - 0.012), (0.046, W2 - 0.012), (0.052, W2 - 0.020), (0.090, W2 - 0.030),
                 (0.096, W2 - 0.045), (0.096, W2 - 0.075), (0.060, W2 - 0.080)],
            [0, 0.004, 0.006, 0.008, 0.006, 0.004, 0], mats['rim'])
    # tapa central: cara plana con chaflan (la cupula brillante reflejaba las tiras del estudio
    # como un logo en forma de "M")
    revolve(md, [(0.0, W2 - 0.0035), (0.031, W2 - 0.0035), (0.035, W2 - 0.0050), (0.041, W2 - 0.0110),
                 (0.045, W2 - 0.016)], [0, 0.0015, 0.002, 0.002, 0], mats['cap'])
    # 6 tuercas (PCD 135)
    for k in range(6):
        a = 2 * np.pi * k / 6
        c = np.array([0.0675 * np.sin(a), W2 - 0.027, 0.0675 * np.cos(a)])
        hexa = np.array([[0.0095 * np.cos(q), 0.0095 * np.sin(q)] for q in np.linspace(0, 2 * np.pi, 7)[:-1]])
        eu = np.array([np.cos(a), 0, -np.sin(a)])
        ev = np.array([np.sin(a), 0, np.cos(a)])
        prism(md, hexa, 0.0, 0.020, mats['bolt'], (c, eu, ev, np.array([0, 1.0, 0])), bevel=0.0012)
    # 6 rayos con bolsillo: poligono en (radial, tangencial), extruido en w
    for k in range(6):
        a = 2 * np.pi * k / 6 + np.pi / 6
        er = np.array([np.sin(a), 0, np.cos(a)])
        et = np.array([np.cos(a), 0, -np.sin(a)])
        ew = np.array([0, 1.0, 0])
        o = np.zeros(3)
        outer = rpoly([(0.088, -0.024), (0.182, -0.034), (0.188, -0.030), (0.188, 0.030), (0.182, 0.034),
                       (0.088, 0.024)], 0.006, 4)
        # cara del rayo con plato: se arma en dos mitades (un bolsillo al medio)
        for half in (-1, 1):
            poly = rpoly([(0.090, half * 0.006), (0.184, half * 0.010), (0.186, half * 0.032),
                          (0.180, half * 0.036), (0.090, half * 0.025)], 0.004, 4)
            # inclinacion: los rayos bajan hacia el aro (plato concavo)
            prism_dish(md, poly, W2 - 0.044, W2 - 0.014, mats['rim'], er, et, ew)
        # fondo del bolsillo
        pk = rpoly([(0.096, -0.007), (0.178, -0.011), (0.178, 0.011), (0.096, 0.007)], 0.003, 3)
        prism_dish(md, pk, W2 - 0.046, W2 - 0.024, mats['rim'], er, et, ew)
    if rot:
        R = _rot_y(rot)
        md.V = [v @ R.T for v in md.V]
        md.N = [n @ R.T for n in md.N]
    # freno: disco (r, w) con campana
    revolve(md, [(0.100, -0.072), (0.175, -0.072), (0.176, -0.070), (0.176, -0.040), (0.175, -0.038),
                 (0.100, -0.038)], [0, 0.002, 0, 0, 0.002, 0], mats['rotor'], n=160)
    revolve(md, [(0.050, -0.006), (0.105, -0.006), (0.108, -0.040), (0.108, -0.072), (0.090, -0.074)],
            [0, 0.006, 0.004, 0, 0], mats['hat'])
    # caliper (arco sobre el disco, atras-arriba)
    cal = MeshData()
    th0, th1 = np.radians(-80), np.radians(-20)
    nth = 40
    sec = round_polygon(np.array([(0.118, -0.098), (0.196, -0.098), (0.204, -0.056), (0.198, -0.014),
                                  (0.118, -0.014)]), [0.010, 0.012, 0.02, 0.012, 0.010], n_arc=5)
    sec = resample_polyline(sec, 60, closed=True)
    th = np.linspace(th0, th1, nth)
    V = np.array([[[s[0] * np.sin(a), s[1], s[0] * np.cos(a)] for s in sec] for a in th])
    N = grid_normals(V, closed_b=True)
    cc = V.mean((0, 1))
    F = grid_faces(nth, len(sec), closed_b=True)
    F = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, N.reshape(-1, 3), mats['caliper'])
    for end in (0, nth - 1):
        ring = V[end]
        c = ring.mean(0)
        Vc = np.vstack([ring, c[None]])
        m = len(ring)
        Fc = [[i, (i + 1) % m, m] for i in range(m)]
        md.add(Vc, Fc, None, mats['caliper'])
    # guardapolvo: chapa estampada detras del disco, con pestaña hacia el disco y un recorte para el
    # caliper. Sin ella, entre el disco y el barril se veia el piso blanco del estudio por debajo del
    # auto (en la toma de la rueda parecia un hueco que atravesaba la llanta).
    prof = resample_polyline(np.array([(0.084, -0.090), (0.120, -0.090), (0.155, -0.087), (0.190, -0.084),
                                       (0.200, -0.080), (0.203, -0.072), (0.203, -0.062)]), 24)
    th = np.linspace(np.radians(-12.0), np.radians(272.0), 96)
    V = np.array([[[p[0] * np.sin(a), p[1], p[0] * np.cos(a)] for p in prof] for a in th])
    N = grid_normals(V)
    F = grid_faces(len(th), len(prof))
    F = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, N.reshape(-1, 3), mats['hub'])
    # maza / mangueta detras
    revolve(md, [(0.0, -0.075), (0.070, -0.075), (0.075, -0.110), (0.080, -0.160), (0.0, -0.160)],
            [0, 0.005, 0.01, 0, 0], mats['hub'])
    return md


def prism_dish(md, poly, w0, w1, mat, er, et, ew, dish=0.018):
    """Prisma de un rayo: (radial, tangencial) extruido entre w0 y w1, con la cara
    bajando hacia afuera (plato)."""
    P = np.asarray(poly, float)
    if poly_area(P) < 0:
        P = P[::-1]
    k = len(P)
    def at(Q, w, top):
        rr = Q[:, 0]
        dw = -dish * np.clip((rr - 0.09) / 0.09, 0, 1) if top else 0.0
        return (Q[:, 0:1] * er + Q[:, 1:2] * et + (w + dw)[..., None] * ew if np.ndim(dw)
                else Q[:, 0:1] * er + Q[:, 1:2] * et + w * ew)
    tt = normalize(np.roll(P, -1, 0) - np.roll(P, 1, 0))
    no = np.stack([tt[:, 1], -tt[:, 0]], -1)
    b = 0.0015
    rings = [at(P, w0, False), at(P, w1 - b, True), at(P - b * no, w1, True)]
    V = np.vstack(rings)
    F = []
    for a in range(len(rings) - 1):
        for i in range(k):
            i2 = (i + 1) % k
            F.append([a * k + i, a * k + i2, (a + 1) * k + i2, (a + 1) * k + i])
    import triangle as tr
    Q = P - b * no
    d = {'vertices': Q, 'segments': np.array([(i, (i + 1) % k) for i in range(k)])}
    r = tr.triangulate(d, 'pQ')
    if len(r['vertices']) == k:
        nb = 2 * k
        for a_, b_, c_ in r['triangles']:
            F.append([nb + a_, nb + b_, nb + c_])
    F = _orient_out(V, F)
    md.add(V, F, None, mat)
