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
R_PLAN = 15.0        # radio del frente en planta
R_CORNER = 0.105     # radio de la esquina en planta
V_C = 6.985          # comienzo del redondeo del hombro en la maestra del guardabarros
EPS_FWD = 0.0012     # el canto del capot / hombro queda apenas delante de la fascia
D_TOP = 0.018        # la fascia sube este tanto bajo el canto del capot (oculta)
DJ = GAP / 2 + ROLL_R  # retiro de cada panel desde la linea nominal de junta

U_HL_IN = 0.625      # borde interior del faro (u)
Z_SAMPLE_BUMPER = 0.862


def X0(z):
    t = np.clip((np.asarray(z, float) - 0.88) / 0.52, 0, None)
    return X_FACE0 - 0.050 * t ** 1.5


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
        bx = X0(z) - R_PLAN
        return bx + np.sqrt((R_PLAN - R_CORNER) ** 2 - (yf - R_CORNER) ** 2)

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
        bx = x0 - R_PLAN
        cxC = bx + np.sqrt((R_PLAN - R_CORNER) ** 2 - (yf - R_CORNER) ** 2)
        phit = np.arctan2(yf - R_CORNER, cxC - bx)
        uA = R_PLAN * phit
        uB = R_CORNER * (np.pi / 2 - phit)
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
        phi = au / R_PLAN
        psi = phit + (au - uA) / R_CORNER
        inA = au <= uA
        inB = (au > uA) & (au <= uA + uB)
        x = np.where(inA, bx + R_PLAN * np.cos(phi),
                     np.where(inB, cxC + R_CORNER * np.cos(psi), cxC - (au - uA - uB)))
        y = np.where(inA, R_PLAN * np.sin(phi),
                     np.where(inB, yf - R_CORNER + R_CORNER * np.sin(psi), yf))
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
        # canto de la fascia monotono hacia el costado (sin lomo donde el borde baja por el hombro)
        zt = np.maximum.accumulate(zt[::-1])[::-1]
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


def u_of_y(y):
    return R_PLAN * np.arcsin(np.clip(np.asarray(y, float) / R_PLAN, -1, 1))


def grille_opening():
    """Hueco de la parrilla en (u, z), antihorario (vista de frente)."""
    pts = [(0.565, 1.300), (-0.565, 1.300), (-0.565, 1.018), (-0.472, 0.935), (0.472, 0.935),
           (0.565, 1.018)]
    P = round_polygon(np.array(pts), [0.026, 0.026, 0.022, 0.034, 0.034, 0.022], n_arc=10)
    P = resample_polyline(P, 640, closed=True)
    return np.stack([u_of_y(P[:, 0]), P[:, 1]], -1)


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
    pts = [(0.672, 1.078), (0.672, 0.962), (0.712, 0.918), (0.905, 0.918), (0.905, 1.078)]
    P = round_polygon(np.array(pts), [0.012, 0.016, 0.022, 0.016, 0.012], n_arc=8)
    P = resample_polyline(P, 220, closed=True)
    P[:, 0] *= side
    return P if side > 0 else P[::-1]


def _dense_line(a, b, step):
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = max(2, int(np.ceil(np.linalg.norm(b - a) / step)) + 1)
    t = np.linspace(0, 1, n)
    return a[None] + t[:, None] * (b - a)[None]


def face_outline(F, step=0.004):
    """Contorno exterior de la fascia en (u, z) (cerrado, antihorario)."""
    gh = DJ
    # lado izquierdo, de abajo al centro hacia la junta lateral y arriba al faro
    ub_end = float(F.u_side(0.845)) - DJ
    ub = np.arange(0.0, ub_end, step)
    ub = np.append(ub, ub_end)
    xb, yb, _, _ = F.plan(ub, np.full(len(ub), Z_SAMPLE_BUMPER))
    bottom = np.stack([ub, bumper_ztop(yb) + 0.0065], -1)
    z_hl_out = float(z_hl_bottom(F.u_side(1.2))) - gh
    zs = np.arange(bottom[-1, 1], z_hl_out, step)[1:]
    zs = np.append(zs, z_hl_out)
    side = np.stack([F.u_side(zs) - DJ, zs], -1)
    uh = np.arange(side[-1, 0], U_HL_IN - gh, -step)[1:]
    uh = np.append(uh, U_HL_IN - gh)
    hlb = np.stack([uh, z_hl_bottom(uh) - gh], -1)
    zi = np.arange(hlb[-1, 1], float(F.z_top(U_HL_IN - gh)), step)[1:]
    zi = np.append(zi, float(F.z_top(U_HL_IN - gh)))
    inner = np.stack([np.full(len(zi), U_HL_IN - gh), zi], -1)
    ut = np.arange(U_HL_IN - gh, 0.0, -step)[1:]
    top = np.stack([ut, F.z_top(ut)], -1)
    left = np.vstack([bottom, side, hlb, inner, top])
    # redondear las esquinas de la muesca del faro y la esquina inferior
    right = left[::-1] * np.array([-1.0, 1.0])
    loop = np.vstack([left, right[1:-1]])
    return _round_loop(loop, 0.009)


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
    # zonas finas: esquinas (pliegue que dobla) y cantos
    dense = []
    for s in (1, -1):
        u0, u1 = (0.84, 1.08) if s > 0 else (-1.08, -0.84)
        dense.append((u0, u1, 0.84, 1.42, 0.003, 0.003))
    small = roll_profile(ROLL_R, 95, 0.014, 5)
    deep = roll_profile(ROLL_R, 95, 0.028, 5)
    md, info = surface_region(F.SN, outer, holes, md, mat_paint, spacing=(0.008, 0.008), dense=dense,
                              margin=0.45, roll_outer=small, roll_holes=deep)
    return md


def headlight_region(side=1, inset=GAP / 2, step=0.003):
    """Contorno del cristal del faro en (u, z)."""
    F = get()
    uo = lambda z: F.u_side(z) - DJ
    z_out_bot = float(z_hl_bottom(F.u_side(1.2))) + inset
    ui = U_HL_IN + inset
    # abajo: desde el borde interior hacia afuera
    ub = np.arange(ui, float(uo(z_out_bot)), step)
    ub = np.append(ub, float(uo(z_out_bot)))
    bottom = np.stack([ub, z_hl_bottom(ub) + inset], -1)
    zt_out = float(F.z_top(uo(1.38)))
    zs = np.arange(bottom[-1, 1], zt_out, step)[1:]
    zs = np.append(zs, zt_out)
    outer = np.stack([uo(zs), zs], -1)
    ut = np.arange(outer[-1, 0], ui, -step)[1:]
    top = np.stack([ut, F.z_top(ut)], -1)
    zi = np.arange(float(F.z_top(ui)), bottom[0, 1], -step)[1:-1]
    inner = np.stack([np.full(len(zi), ui), zi], -1)
    L = np.vstack([bottom, outer, top, inner])
    L = _round_loop(L, 0.008)
    if side < 0:
        L = (L * np.array([-1.0, 1.0]))[::-1]
    return L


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
    dB = 0.078 * (1 - t) - 0.012 * t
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
    zb = 0.488 + 0.085 * t_end + 0.050 * t_side
    pts = [(-0.200, ztop - 0.002), (-0.008, ztop), (0.005, ztop - 0.012), (0.009, zg + 0.016),
           (0.001, zg + 0.007), (0.001, zg - 0.007), (0.011, zg - 0.016), (0.008, zb + 0.070),
           (-0.026, zb + 0.012), (-0.070, zb), (-0.240, zb + 0.010)]
    rad = [0, 0.010, 0.008, 0.004, 0.002, 0.002, 0.004, 0.012, 0.014, 0.02, 0]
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
    x_front = X_FRONT - 0.080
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
