"""face.py - frente envolvente (diseno propio).

La fascia (cara con parrilla, faros y tomas) dobla la esquina y se junta con el
guardabarros en el costado con una junta vertical; el capot y el hombro del
guardabarros llegan por arriba y sus bordes enrollados tapan el canto superior de la
fascia (como en las pickups grandes reales: el faro queda bajo el capot y contra el
guardabarros).

Superficie de la fascia, para cada altura z: curva en planta = arco frontal (radio
R_PLAN) + empalme de esquina (radio R_CORNER) que termina tangente al costado del
guardabarros (y = y_f(z), tomado de su superficie maestra). Parametros (u, z):
u = largo de arco en planta desde el centro (u < 0: lado derecho)."""
import numpy as np
from scipy.interpolate import CubicSpline
from dims import *
from geo import (normalize, sstep, ramp, resample_polyline, round_polygon, poly_area, arclen,
                 MeshData, roll_profile, surface_region, blend_profiles, roll_along, grid_faces,
                 orient_grid_faces, grid_normals, PolyTest)
import body_front as bf

X_FACE0 = 2.715      # cara al centro, a la altura de la base de la parrilla
# planta: el frente se curva mas arriba (a la altura de los faros) que en el parachoques. Con un
# radio de 15 m y esquinas de 0,105 m la cara era una pared plana con cantos vivos ("cuadrada").
R_PLAN_LO, R_PLAN_HI = 4.6, 3.7          # radio del frente en planta (abajo / arriba)
R_CORNER_LO, R_CORNER_HI = 0.150, 0.235  # radio de la esquina en planta
Z_PLAN_LO, Z_PLAN_HI = 0.90, 1.30


def _plan_t(z):
    return sstep((np.asarray(z, float) - Z_PLAN_LO) / (Z_PLAN_HI - Z_PLAN_LO))


def R_PLAN(z):
    return R_PLAN_LO + (R_PLAN_HI - R_PLAN_LO) * _plan_t(z)


def R_CORNER(z):
    return R_CORNER_LO + (R_CORNER_HI - R_CORNER_LO) * _plan_t(z)

V_C = 6.985          # comienzo del redondeo del hombro en la maestra del guardabarros
EPS_FWD = 0.0012     # el canto del capot / hombro queda apenas delante de la fascia
D_TOP = 0.018        # la fascia sube este tanto bajo el canto del capot (oculta)
DJ = GAP / 2 + ROLL_R  # retiro de cada panel desde la linea nominal de junta

U_HL_IN = 0.625      # borde interior del faro (u)
Z_SAMPLE_BUMPER = 0.862
# el parachoques en "V" de la version 2 sobresale 32 mm mas adelante que su camino (punta de la V):
# para que la punta quede en X_FRONT (voladizo real de 942 mm) el camino se retira BUMPER_BACK al centro
BUMPER_BACK = 0.028


def X0(z):
    """x de la cara al centro: se inclina hacia atras arriba para recibir la nariz del capot."""
    t = np.clip((np.asarray(z, float) - 0.88) / 0.52, 0, None)
    return X_FACE0 - 0.030 * t ** 1.4 - 0.065 * t ** 3


def bumper_ztop(y):
    return 0.864 - 0.030 * sstep((np.abs(np.asarray(y, float)) - 0.76) / 0.24)


def nose_profiles():
    small = roll_profile(ROLL_R, 100, 0.014, 8)
    nose = roll_profile(0.008, 95, 0.020, 8)
    return small, nose


class Face:
    def __init__(self):
        M = self.M = bf.fender_master()
        self.Mh = bf.hood_master()
        zs = np.linspace(0.62, 1.47, 851)
        x = np.full(len(zs), 2.56)
        for _ in range(3):
            vs = np.array([M.v_at(xx, 2, zz, (0.0, V_C)) for xx, zz in zip(x, zs)])
            yf = M.eval(x, vs)[:, 1]
            x = self._cx(zs, yf)
        self._yf = CubicSpline(zs, yf)
        self._z0, self._z1 = zs[0], zs[-1]
        zc = 1.38
        for _ in range(4):
            zc = float(M.eval(np.array([self.x_hl(zc)]), np.array([V_C]))[0, 2])
        self.z_c = zc
        self._edges()

    # ---------------- curva en planta ----------------
    @staticmethod
    def _cx(z, yf):
        R, Rc = R_PLAN(z), R_CORNER(z)
        bx = X0(z) - R
        return bx + np.sqrt((R - Rc) ** 2 - (yf - Rc) ** 2)

    def y_f(self, z):
        return self._yf(np.clip(np.asarray(z, float), self._z0, self._z1))

    def x_hl(self, z):
        """x de la junta vertical fascia / guardabarros (tangente al costado)."""
        z = np.asarray(z, float)
        return self._cx(z, self.y_f(z))

    def _seg(self, z):
        z = np.asarray(z, float)
        x0 = X0(z)
        yf = self.y_f(z)
        R, Rc = R_PLAN(z), R_CORNER(z)
        bx = x0 - R
        cxC = bx + np.sqrt((R - Rc) ** 2 - (yf - Rc) ** 2)
        phit = np.arctan2(yf - Rc, cxC - bx)
        uA = R * phit
        uB = Rc * (np.pi / 2 - phit)
        return x0, yf, bx, cxC, phit, uA, uB

    def u_side(self, z):
        """u donde termina el empalme de esquina (junta lateral nominal)."""
        _, _, _, _, _, uA, uB = self._seg(z)
        return uA + uB

    def plan(self, u, z):
        u = np.asarray(u, float)
        z = np.broadcast_to(np.asarray(z, float), u.shape)
        s = np.where(u < 0, -1.0, 1.0)
        au = np.abs(u)
        x0, yf, bx, cxC, phit, uA, uB = self._seg(z)
        R, Rc = R_PLAN(z), R_CORNER(z)
        phi = au / R
        psi = phit + (au - uA) / Rc
        inA = au <= uA
        inB = (au > uA) & (au <= uA + uB)
        x = np.where(inA, bx + R * np.cos(phi),
                     np.where(inB, cxC + Rc * np.cos(psi), cxC - (au - uA - uB)))
        y = np.where(inA, R * np.sin(phi),
                     np.where(inB, yf - Rc + Rc * np.sin(psi), yf))
        nx = np.where(inA, np.cos(phi), np.where(inB, np.cos(psi), 0.0))
        ny = np.where(inA, np.sin(phi), np.where(inB, np.sin(psi), 1.0))
        return x, y * s, nx, ny * s

    def S(self, u, z):
        x, y, _, _ = self.plan(u, z)
        return np.stack([x, y, np.broadcast_to(np.asarray(z, float), x.shape)], -1)

    def SN(self, u, z, h=2e-4):
        u = np.asarray(u, float)
        z = np.broadcast_to(np.asarray(z, float), u.shape)
        P = self.S(u, z)
        Pu = (self.S(u + h, z) - self.S(u - h, z)) / (2 * h)
        Pz = (self.S(u, z + h) - self.S(u, z - h)) / (2 * h)
        N = normalize(np.cross(Pu, Pz))
        return P, N

    # ---------------- junta superior ----------------
    def _edges(self):
        M, Mh = self.M, self.Mh
        u_end = float(self.u_side(self.z_c - DJ))
        u = np.concatenate([np.linspace(0.0, 0.78, 157, endpoint=False), np.linspace(0.78, u_end, 500)])
        zt = np.full(len(u), 1.40)
        for _ in range(5):
            x, y, nx, ny = self.plan(u, zt)
            ys = bf.y_seam(x)
            on_hood = y < ys
            vf = np.array([M.v_at(a, 1, b, (V_C, 9.0)) for a, b in zip(x, y)])
            vh = np.array([Mh.v_at(a, 1, b, (0.0, 4.5)) for a, b in zip(x, y)])
            zf = M.eval(x, vf)[:, 2]
            zh = Mh.eval(x, vh)[:, 2]
            zE = np.where(on_hood, zh, zf)
            w = np.where(on_hood, 1.0, sstep((vf - V_C) / (8.2 - V_C)))
            zt = zE - (DJ + (D_TOP - DJ) * w)
        # canto de la fascia: sube del centro (la nariz del capot es lo mas bajo) hasta el hombro y
        # despues solo baja (sin lomo donde el borde baja por el hombro)
        k = int(np.argmax(zt))
        zt[:k + 1] = np.maximum.accumulate(zt[:k + 1])
        zt[k:] = np.maximum.accumulate(zt[k:][::-1])[::-1]
        x, y, nx, ny = self.plan(u, zt)
        off = (EPS_FWD + DJ) * w
        xn, yn = x + off * nx, y + off * ny
        self.E = dict(u=u, z_top=zt, x=xn, y=yn, z=zE, w=w, on_hood=on_hood,
                      vf=np.array([M.v_at(a, 1, b, (V_C, 9.0)) for a, b in zip(xn, yn)]))
        self._ztop = CubicSpline(u, zt)
        self.u_end = u_end

    def z_top(self, u):
        au = np.clip(np.abs(np.asarray(u, float)), 0, self.u_end)
        return self._ztop(au)

    def fender_front_xv(self, z_bot):
        """Borde delantero nominal del guardabarros en (x, v): desde la junta del capot,
        por la esquina y bajando por la junta lateral hasta z_bot."""
        E = self.E
        m = ~E['on_hood']
        top = np.stack([E['x'][m], E['vf'][m]], -1)
        # primer punto exacto en la junta del capot (v = 9)
        top = top[top[:, 1] < 9.0 - 1e-6]
        i0 = np.argmax(~E['on_hood'])
        x_seam = 0.5 * (E['x'][i0 - 1] + E['x'][i0])
        top = np.vstack([[x_seam, 9.0], top])
        zz = np.linspace(self.z_c, z_bot, 70)
        xs = self.x_hl(zz)
        side = np.array([(a, self.M.v_at(a, 2, b, (0.0, V_C))) for a, b in zip(xs, zz)])
        if np.hypot(*(side[0] - top[-1])) < 2e-3:
            side = side[1:]
        return np.vstack([top, side])

    def hood_front_x(self, y):
        E = self.E
        m = E['on_hood']
        yy, xx = E['y'][m], E['x'][m]
        o = np.argsort(yy)
        # extrapolar un poco mas alla de la junta con la pendiente final
        return np.interp(np.abs(np.asarray(y, float)), yy[o], xx[o])


_FACE = None


def get():
    global _FACE
    if _FACE is None:
        _FACE = Face()
    return _FACE


# ---------------------------------------------------------------------------
# contornos en (u, z)
# ---------------------------------------------------------------------------
def z_hl_bottom(u):
    au = np.abs(np.asarray(u, float))
    return 1.162 + 0.040 * np.clip((au - U_HL_IN) / 0.42, 0, 1)


def u_of_y(y, z):
    R = R_PLAN(z)
    return R * np.arcsin(np.clip(np.asarray(y, float) / R, -1, 1))


GRILLE_TOP = 1.214      # borde superior del hueco al centro (la nariz del capot baja a ~1,31)


def grille_opening():
    """Hueco de la parrilla en (u, z), antihorario (vista de frente). Hexagono: el borde de arriba
    baja un poco hacia las esquinas (sigue la nariz del capot y apunta al lagrimal de los ojos)."""
    t = GRILLE_TOP
    pts = [(0.470, t - 0.022), (0.0, t), (-0.470, t - 0.022), (-0.500, 1.020), (-0.415, 0.935),
           (0.415, 0.935), (0.500, 1.020)]
    P = round_polygon(np.array(pts), [0.030, 0.30, 0.030, 0.030, 0.034, 0.034, 0.030], n_arc=10)
    P = resample_polyline(P, 640, closed=True)
    return np.stack([u_of_y(P[:, 0], P[:, 1]), P[:, 1]], -1)


def grille_W(z):
    """Ancho del marco de la parrilla segun la altura (barra superior mas ancha)."""
    z = np.asarray(z, float)
    return 0.046 + 0.022 * sstep((z - 1.20) / 0.07) - 0.006 * sstep((0.99 - z) / 0.04)


def _outward2d(P):
    t = normalize(np.roll(P, -1, 0) - np.roll(P, 1, 0))
    n = np.stack([t[:, 1], -t[:, 0]], -1)
    if poly_area(P) < 0:
        n = -n
    return n


def grille_frame_outer(extra=0.0):
    G = grille_opening()
    n = _outward2d(G)
    return G + (grille_W(G[:, 1]) + extra)[:, None] * n


def vent_loop(side=1):
    """Toma lateral bajo el ojo: el borde de arriba sube hacia afuera, paralelo al parpado
    inferior (como un pomulo)."""
    pts = [(0.668, 1.040), (0.648, 0.962), (0.690, 0.920), (0.930, 0.920), (0.955, 1.072)]
    P = round_polygon(np.array(pts), [0.016, 0.016, 0.024, 0.020, 0.016], n_arc=8)
    P = resample_polyline(P, 220, closed=True)
    P[:, 0] *= side
    return P if side > 0 else P[::-1]


def _dense_line(a, b, step):
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = max(2, int(np.ceil(np.linalg.norm(b - a) / step)) + 1)
    t = np.linspace(0, 1, n)
    return a[None] + t[:, None] * (b - a)[None]


def face_outline(F, step=0.004):
    """Contorno exterior de la fascia en (u, z) (cerrado, antihorario): parachoques abajo, junta
    lateral con el guardabarros y canto bajo la nariz del capot y el hombro. Los faros son
    agujeros en forma de ojo (eye_outline)."""
    ub_end = float(F.u_side(0.845)) - DJ
    ub = np.arange(0.0, ub_end, step)
    ub = np.append(ub, ub_end)
    xb, yb, _, _ = F.plan(ub, np.full(len(ub), Z_SAMPLE_BUMPER))
    bottom = np.stack([ub, bumper_ztop(yb) + 0.0065], -1)
    z_end = float(F.z_top(F.u_end))
    zs = np.arange(bottom[-1, 1], z_end, step)[1:]
    side = np.stack([F.u_side(zs) - DJ, zs], -1)
    ut = np.arange(min(side[-1, 0], F.u_end), 0.0, -step)[1:]
    top = np.stack([ut, F.z_top(ut)], -1)
    left = np.vstack([bottom, side, top])
    right = left[::-1] * np.array([-1.0, 1.0])
    loop = np.vstack([left, right[1:-1]])
    return _round_loop(loop, 0.009)


# ---------------------------------------------------------------------------
# faros con forma de ojo (en (u, z) sobre la fascia, lado izquierdo u > 0)
# ---------------------------------------------------------------------------
# (con la planta mas curva el canto del capot queda mas alto sobre el ojo: el ojo sube 14 mm para
# seguir metido bajo la "ceja")
EYE_DZ = 0.014
EYE_A = (0.578, 1.176 + EYE_DZ)                       # lagrimal (esquina interior, junto a la parrilla)
EYE_B = (1.080, 1.250 + EYE_DZ)                       # esquina exterior: sube un poco y dobla la esquina
EYE_UP = ((0.665, 1.300 + EYE_DZ), (0.950, 1.309 + EYE_DZ))  # parpado superior (A -> B): bajo la nariz del capot
EYE_LO = ((0.700, 1.088 + EYE_DZ), (0.975, 1.112 + EYE_DZ))  # parpado inferior (A -> B)


def offset_loop(L, d):
    """Desplaza un lazo cerrado d hacia adentro (d < 0: hacia afuera), sea cual sea su sentido."""
    from geo import offset_polyline2d
    return offset_polyline2d(L, d if poly_area(L) > 0 else -d, closed=True)


def clean_loop(L, n=None):
    """Quita los cruces locales que deja un desplazamiento en las puntas y los puntos repetidos."""
    from geo import untangle_loop
    L = untangle_loop(L, window=60)
    d = np.linalg.norm(L - np.roll(L, 1, 0), axis=1)
    L = L[d > 1e-7]
    return resample_polyline(L, n or len(L), closed=True)


def _bez(P0, P1, P2, P3, n):
    t = np.linspace(0, 1, n)[:, None]
    P0, P1, P2, P3 = (np.asarray(p, float) for p in (P0, P1, P2, P3))
    return (1 - t) ** 3 * P0 + 3 * (1 - t) ** 2 * t * P1 + 3 * (1 - t) * t ** 2 * P2 + t ** 3 * P3


def eye_lids(n=200):
    """Parpado inferior (A -> B) y superior (A -> B), lado izquierdo."""
    lo = _bez(EYE_A, EYE_LO[0], EYE_LO[1], EYE_B, n)
    up = _bez(EYE_A, EYE_UP[0], EYE_UP[1], EYE_B, n)
    return lo, up


def eye_outline(side=1, inset=0.0, n=420, corner_r=0.010):
    """Contorno del ojo en (u, z), antihorario para side=1. inset > 0 achica el contorno."""
    lo, up = eye_lids(n // 2)
    L = np.vstack([lo[:-1], up[::-1][:-1]])
    L = _round_loop(resample_polyline(L, n, closed=True), corner_r, angle_min=20.0)
    L = resample_polyline(L, n, closed=True)
    if inset:
        L = clean_loop(offset_loop(L, inset), n)
    if side < 0:
        L = (L * np.array([-1.0, 1.0]))[::-1]
    return L


def _round_loop(L, r, angle_min=25.0):
    """Redondea esquinas vivas de un lazo denso (en 2D) con radio r."""
    L = np.asarray(L, float)
    n = len(L)
    t0 = normalize(L - np.roll(L, 1, 0))
    t1 = normalize(np.roll(L, -1, 0) - L)
    ang = np.degrees(np.arccos(np.clip(np.sum(t0 * t1, 1), -1, 1)))
    corners = np.nonzero(ang > angle_min)[0]
    if len(corners) == 0:
        return L
    s = arclen(L, closed=True)
    total = s[-1]
    s = s[:-1]
    keep = np.ones(n, bool)
    new_pts = {}
    for c in corners:
        # puntos a distancia ~r antes y despues de la esquina
        a = L[c]
        sb = (s[c] - r) % total
        sa = (s[c] + r) % total
        pb = np.array([np.interp(sb, np.append(s, total), np.append(L[:, k], L[0, k])) for k in range(2)])
        pa = np.array([np.interp(sa, np.append(s, total), np.append(L[:, k], L[0, k])) for k in range(2)])
        # curva de Bezier cuadratica pb -> a -> pa
        tt = np.linspace(0, 1, 9)
        arc = ((1 - tt) ** 2)[:, None] * pb + (2 * (1 - tt) * tt)[:, None] * a + (tt ** 2)[:, None] * pa
        # marcar para quitar los puntos dentro de la ventana
        d = (s - s[c] + total / 2) % total - total / 2
        win = np.abs(d) < r
        keep &= ~win
        new_pts[c] = arc
    out = []
    for i in range(n):
        if i in new_pts:
            out.extend(list(new_pts[i]))
        elif keep[i]:
            out.append(L[i])
    return np.array(out)


# ---------------------------------------------------------------------------
# piezas
# ---------------------------------------------------------------------------
def face_panel(md, mat_paint):
    F = get()
    outer = face_outline(F)
    holes = [grille_frame_outer(0.0035)[::-1]]
    holes = [resample_polyline(h, 700, closed=True) for h in holes]
    holes += [vent_loop(1)[::-1], vent_loop(-1)[::-1]]
    holes += [eye_outline(1, -GAP / 2)[::-1], eye_outline(-1, -GAP / 2)[::-1]]
    # zonas finas: esquinas (pliegue que dobla) y cantos
    dense = []
    for s in (1, -1):
        u0, u1 = (0.80, 1.16) if s > 0 else (-1.16, -0.80)
        dense.append((u0, u1, 0.84, 1.40, 0.003, 0.003))
    small = roll_profile(ROLL_R, 95, 0.014, 5)
    deep = roll_profile(ROLL_R, 95, 0.028, 5)
    md, info = surface_region(F.SN, outer, holes, md, mat_paint, spacing=(0.008, 0.008), dense=dense,
                              margin=0.45, roll_outer=small, roll_holes=deep)
    return md


def headlight_region(side=1, inset=GAP / 2, step=0.003):
    """Contorno del cristal del faro en (u, z): el ojo, achicado `inset`."""
    return eye_outline(side, inset)


def headlight_shell(md_lens, md_housing, mat_lens, mat_housing, side=1, depth=0.085):
    """Cristal (sigue la superficie de la fascia) y caja negra detras."""
    F = get()
    L = headlight_region(side)
    md_lens, info = surface_region(lambda u, z: F.SN(u, z), L, (), md_lens, mat_lens,
                                   spacing=(0.006, 0.006), margin=0.45, offset=0.0015)
    ids, P3, N3, e = info[0]
    # paredes de la caja (del cristal hacia atras) y fondo
    rows = []
    for k in np.linspace(0, 1, 5):
        rows.append(P3 - 0.004 * e * (1 - k) - (0.002 + depth * k) * N3 - 0.002 * e * k)
    W = np.array(rows).transpose(1, 0, 2)
    Nw = grid_normals(W, closed_a=True)
    c = P3.mean(0) - 0.05 * N3.mean(0)
    if np.sum(Nw * (W - c)) > 0:
        Nw = -Nw     # la cara visible mira hacia adentro de la caja
    Fw = grid_faces(W.shape[0], W.shape[1], closed_a=True)
    Fw = orient_grid_faces(W.reshape(-1, 3), Nw.reshape(-1, 3), Fw)
    md_housing.add(W.reshape(-1, 3), Fw, Nw.reshape(-1, 3), mat_housing)
    back = W[:, -1]
    cb = back.mean(0)
    Vb = np.vstack([back, cb[None]])
    m = len(back)
    nb = normalize(N3.mean(0))
    Fb = [[i, (i + 1) % m, m] for i in range(m)]
    Fb = orient_grid_faces(Vb, np.tile(nb, (m + 1, 1)), Fb)
    md_housing.add(Vb, Fb, np.tile(nb, (m + 1, 1)), mat_housing)
    return L


def frame_sweep(md, loop_uv, prof_fn, mat, closed=True):
    """Barre un perfil (w, h) a lo largo de un lazo en (u, z) sobre la fascia:
    punto = S(uz + w * n2d) + h * N."""
    F = get()
    L = np.asarray(loop_uv, float)
    n2 = _outward2d(L) if closed else None
    rows = []
    for i in range(len(L)):
        prof = np.asarray(prof_fn(i, L[i]), float)
        uz = L[i][None] + prof[:, 0:1] * n2[i][None]
        P, N = F.SN(uz[:, 0], uz[:, 1])
        rows.append(P + prof[:, 1:2] * N)
    V = np.array(rows)
    Nv = grid_normals(V, closed_a=closed)
    P0, N0 = F.SN(L[:, 0], L[:, 1])
    if np.sum(Nv[:, Nv.shape[1] // 2] * N0) < 0:
        Nv = -Nv
    Fs = grid_faces(V.shape[0], V.shape[1], closed_a=closed)
    Fs = orient_grid_faces(V.reshape(-1, 3), Nv.reshape(-1, 3), Fs)
    md.add(V.reshape(-1, 3), Fs, Nv.reshape(-1, 3), mat)
    return V, Nv


def _prof(pts, radii, n):
    P = round_polygon(np.array(pts, float), radii, n_arc=6, closed=False)
    return resample_polyline(P, n)


def grille_frame(md, mat):
    G = grille_opening()

    def prof(i, p):
        W = float(grille_W(p[1]))
        pts = [(-0.003, -0.070), (-0.0015, -0.012), (0.000, 0.004), (0.006, 0.0115), (W * 0.5, 0.0145),
               (W - 0.006, 0.0115), (W, 0.002), (W + 0.0008, -0.030)]
        rad = [0, 0.003, 0.003, 0.010, 0.04, 0.010, 0.003, 0]
        return _prof(pts, rad, 30)
    return frame_sweep(md, G, prof, mat)


def grille_back(md, mat, depth=0.045):
    """Plano oscuro detras de la parrilla (provisorio hasta poner el panal)."""
    import triangle as tr
    F = get()
    G = resample_polyline(grille_opening(), 300, closed=True)
    G2 = G + 0.02 * _outward2d(G)
    d = {'vertices': G2, 'segments': np.array([(i, (i + 1) % len(G2)) for i in range(len(G2))])}
    r = tr.triangulate(d, 'pqa0.002Q')
    UV = r['vertices']
    P, N = F.SN(UV[:, 0], UV[:, 1])
    P = P - depth * N
    Fc = orient_grid_faces(P, N, [list(f) for f in r['triangles']])
    md.add(P, Fc, N, mat)


def vent_back(md, mat, depth=0.030):
    import triangle as tr
    F = get()
    for s in (1, -1):
        G = vent_loop(s)
        G2 = G + 0.015 * _outward2d(G)
        d = {'vertices': G2, 'segments': np.array([(i, (i + 1) % len(G2)) for i in range(len(G2))])}
        r = tr.triangulate(d, 'pqa0.001Q')
        UV = r['vertices']
        P, N = F.SN(UV[:, 0], UV[:, 1])
        P = P - depth * N
        Fc = orient_grid_faces(P, N, [list(f) for f in r['triangles']])
        md.add(P, Fc, N, mat)


# ---------------------------------------------------------------------------
# parachoques delantero
# ---------------------------------------------------------------------------
def bumper_path(n=420):
    F = get()
    u_side = float(F.u_side(Z_SAMPLE_BUMPER))
    u_end = u_side + 0.265
    u = np.linspace(-u_end, u_end, n)
    x, y, nx, ny = F.plan(u, np.full(n, Z_SAMPLE_BUMPER))
    t = sstep((np.abs(u) - 0.45) / (u_side - 0.02 - 0.45))
    dB = (0.078 - BUMPER_BACK) * (1 - t) - 0.012 * t
    P = np.stack([x + dB * nx, y + dB * ny], -1)
    return P, u, u_side


def bumper_sweep(md, path_xy, profile_fn, mat, caps=True):
    """path_xy: (n,2) en planta; perfil (w, z) con w hacia afuera del camino."""
    P = np.asarray(path_xy, float)
    t = normalize(np.gradient(P, axis=0))
    nout = np.stack([t[:, 1], -t[:, 0]], -1)
    # hacia afuera = alejandose del centro del auto (x ~ 0.5 * WB)
    if np.dot(nout[len(P) // 2], [1, 0]) < 0:
        nout = -nout
    rows = []
    for i in range(len(P)):
        prof = np.asarray(profile_fn(i, P[i]), float)
        xy = P[i][None] + prof[:, 0:1] * nout[i][None]
        rows.append(np.stack([xy[:, 0], xy[:, 1], prof[:, 1]], -1))
    V = np.array(rows)
    N = grid_normals(V)
    if np.sum(N[len(P) // 2, :, 0]) < 0:
        N = -N
    Fq = grid_faces(V.shape[0], V.shape[1])
    Fq = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), Fq)
    md.add(V.reshape(-1, 3), Fq, N.reshape(-1, 3), mat)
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
    return V, N, nout


def bumper_profile(au, y, u_side):
    t_end = float(sstep((au - 0.55) / (u_side - 0.55)))
    t_side = float(sstep((au - u_side + 0.03) / 0.10))
    ztop = float(bumper_ztop(y))
    zg = 0.706 - 0.018 * t_end
    zb = 0.488 + 0.105 * t_end + 0.050 * t_side
    # perfil en "V" (con las dos caras verticales el parachoques se leia como un cajon): la cara de
    # arriba se inclina hacia adelante al bajar (~10 grados, mira un poco al suelo) y la de abajo se
    # recoge hacia atras (~17 grados al centro y mas en las puntas: angulo de ataque); la ranura
    # queda en la punta de la V, que es lo mas adelantado
    a_up = 0.024 * (1 - 0.6 * t_side)
    a_lo = 0.040 + 0.022 * t_end
    pts = [(-0.200, ztop - 0.002), (-0.008, ztop), (0.004, ztop - 0.014), (0.004 + a_up, zg + 0.016),
           (-0.003 + a_up, zg + 0.007), (-0.003 + a_up, zg - 0.007), (0.008 + a_up, zg - 0.016),
           (0.008 + a_up - a_lo, zb + 0.070), (-0.030 - 0.3 * a_lo, zb + 0.014), (-0.075 - 0.3 * a_lo, zb),
           (-0.240, zb + 0.010)]
    rad = [0, 0.010, 0.010, 0.005, 0.002, 0.002, 0.005, 0.018, 0.014, 0.02, 0]
    return pts, rad


def front_bumper(md, mat):
    P, u, u_side = bumper_path()

    def prof(i, p):
        pts, rad = bumper_profile(abs(u[i]), p[1], u_side)
        # 150 puntos (~4 mm): con 60 (~11 mm) la ranura de 16 mm quedaba con 2-3 puntos que se
        # corrian de una fila a otra (la ranura baja hacia las puntas) y la malla se doblaba:
        # en la rueda se veia un pellizco en el costado del parachoques
        return _prof(pts, rad, 150)
    return bumper_sweep(md, P, prof, mat)


def skid_plate(md, mat):
    """Cubrecarter de aluminio bajo el parachoques (sube hacia adelante)."""
    x_front = X_FRONT - 0.080 - BUMPER_BACK
    ys = np.linspace(-0.58, 0.58, 80)
    xs = np.linspace(x_front, XF + 0.06, 56)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    t = (x_front - X) / (x_front - (XF + 0.06))
    Z = 0.500 - 0.185 * sstep(t / 0.42) - 0.004 * (1 - (Y / 0.58) ** 2)
    edge = np.clip((np.abs(Y) - 0.54) / 0.04, 0, 1)
    Z = Z + 0.028 * edge ** 2
    V = np.stack([X, Y, Z], -1)
    N = grid_normals(V)
    if N[..., 2].mean() > 0:
        N = -N
    Fq = orient_grid_faces(V.reshape(-1, 3), N.reshape(-1, 3), grid_faces(*V.shape[:2]))
    md.add(V.reshape(-1, 3), Fq, N.reshape(-1, 3), mat)
