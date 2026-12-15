"""geo.py - geometria numerica (sin bpy) para modelar la camioneta.

Convencion: X adelante, Y a la izquierda, Z arriba; metros.

Ideas de modelado (las mismas que usan los modeladores de autos):
  * Cada panel sale de una "superficie maestra" suave (secciones que varian con
    curvas C2 a lo largo del auto). Asi los reflejos corren continuos de un panel
    al siguiente, aunque haya una junta entre ellos.
  * Las secciones son poligonos con "corona" (lados apenas abombados, nada plano)
    y esquinas con radio real: las lineas de caracter son radios chicos (3-8 mm).
  * Los paneles se recortan de la maestra con parches de Coons en el espacio de
    parametros; las filas siguen las lineas de caracter (flujo de aristas).
  * Cada borde de panel se enrolla hacia adentro (radio ~2 mm) y baja en una
    pestana: es lo que hace que una junta se vea real.
  * Las normales se toman de la superficie maestra (exactas), no de la malla.
"""
import numpy as np
from scipy.interpolate import CubicSpline
from scipy import ndimage

TAU = 2 * np.pi


# ----------------------------------------------------------------------------
# Interpolacion suave
# ----------------------------------------------------------------------------
def sstep(t):
    """smootherstep C2 en [0,1]."""
    t = np.clip(np.asarray(t, float), 0.0, 1.0)
    return t * t * t * (t * (t * 6 - 15) + 10)


def ramp(x, x0, x1):
    """0 antes de x0, 1 despues de x1, transicion C2 (x0 > x1 invierte)."""
    return sstep((np.asarray(x, float) - x0) / (x1 - x0))


def lerp(a, b, t):
    return a + (b - a) * t


class Curve1:
    """Spline cubica C2 y(x) por puntos; extremos con pendiente 0 y valor constante fuera."""

    def __init__(self, xs, ys, bc='clamped'):
        xs = np.asarray(xs, float)
        ys = np.asarray(ys, float)
        o = np.argsort(xs)
        xs, ys = xs[o], ys[o]
        self.x0, self.x1 = xs[0], xs[-1]
        self.cs = CubicSpline(xs, ys, bc_type=bc, axis=0)

    def __call__(self, x):
        return self.cs(np.clip(np.asarray(x, float), self.x0, self.x1))


def resample_polyline(P, n, closed=False, cluster=0.0):
    """Remuestrea una polilinea (k,d) en n puntos por longitud de arco.
    cluster>0 concentra puntos en los extremos (coseno)."""
    P = np.asarray(P, float)
    if closed:
        P = np.vstack([P, P[:1]])
    d = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(d)])
    if closed:
        t = np.linspace(0, s[-1], n + 1)[:-1]
    else:
        u = np.linspace(0, 1, n)
        if cluster > 0:
            u = (1 - cluster) * u + cluster * (0.5 - 0.5 * np.cos(np.pi * u))
        t = u * s[-1]
    return np.stack([np.interp(t, s, P[:, k]) for k in range(P.shape[1])], -1)


def arclen(P, closed=False):
    P = np.asarray(P, float)
    if closed:
        P = np.vstack([P, P[:1]])
    d = np.linalg.norm(np.diff(P, axis=0), axis=1)
    return np.concatenate([[0], np.cumsum(d)])


def normalize(v, axis=-1):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.maximum(n, 1e-12)


# ----------------------------------------------------------------------------
# Poligono redondeado con corona (seccion 2D)
# ----------------------------------------------------------------------------
_SMIN = 1e-5  # sagita minima: un lado "recto" es un arco de radio enorme


def _arc(A, B, s):
    d = B - A
    L = np.hypot(d[0], d[1])
    t = d / L
    nl = np.array([-t[1], t[0]])
    if abs(s) < _SMIN:
        s = _SMIN if s >= 0 else -_SMIN
    R = (L * L / 4 + s * s) / (2 * abs(s))
    C = (A + B) / 2 + nl * (s - np.sign(s) * R)
    return C, R, bool(s > 0)  # s>0: arco abombado a la izquierda = horario


def _tan(C, p, cw):
    r = p - C
    r = r / np.hypot(r[0], r[1])
    return np.array([r[1], -r[0]]) if cw else np.array([-r[1], r[0]])


def _ccx(C1, R1, C2, R2, near):
    d = C2 - C1
    D = np.hypot(d[0], d[1])
    a = (R1 * R1 - R2 * R2 + D * D) / (2 * D)
    h2 = R1 * R1 - a * a
    if h2 < 0:
        h2 = 0.0
    h = np.sqrt(h2)
    u = d / D
    P = C1 + a * u
    pp = np.array([-u[1], u[0]])
    S1, S2 = P + h * pp, P - h * pp
    return S1 if np.hypot(*(S1 - near)) < np.hypot(*(S2 - near)) else S2


def _arc_pts(C, R, S, E, cw, t):
    a0 = np.arctan2(S[1] - C[1], S[0] - C[0])
    a1 = np.arctan2(E[1] - C[1], E[0] - C[0])
    d = a1 - a0
    if cw:
        while d > 1e-12:
            d -= TAU
    else:
        while d < -1e-12:
            d += TAU
    ang = a0 + d * t
    P = C + R * np.stack([np.cos(ang), np.sin(ang)], -1)
    P[0] = S
    P[-1] = E
    return P, d


class Section:
    """Polilinea 2D de esquinas P0..Pn con lados de sagita `sags` (corona) y
    radios de empalme `radii` en las esquinas interiores.

    Piezas en orden: lado0, empalme1, lado1, empalme2, ..., lado_{n-1}.
    """

    def __init__(self, pts, sags=None, radii=None):
        P = np.asarray(pts, float)
        n = len(P)
        self.P = P
        sags = np.zeros(n - 1) if sags is None else np.asarray(sags, float)
        radii = np.zeros(n) if radii is None else np.asarray(radii, float)
        self.arcs = [_arc(P[i], P[i + 1], sags[i]) for i in range(n - 1)]
        Tin = [None] * n
        Tout = [None] * n
        fil = [None] * n
        Tout[0] = P[0]
        Tin[n - 1] = P[n - 1]
        for j in range(1, n - 1):
            Ca, Ra, cwa = self.arcs[j - 1]
            Cb, Rb, cwb = self.arcs[j]
            ta = _tan(Ca, P[j], cwa)
            tb = _tan(Cb, P[j], cwb)
            cr = ta[0] * tb[1] - ta[1] * tb[0]
            r = radii[j]
            if r <= 0 or abs(cr) < 1e-9:
                Tin[j] = Tout[j] = P[j].copy()
                fil[j] = None
                continue
            left = cr > 0
            Ra2 = Ra + r if (left == cwa) else Ra - r
            Rb2 = Rb + r if (left == cwb) else Rb - r
            F = _ccx(Ca, Ra2, Cb, Rb2, P[j])
            Ta = Ca + Ra * (F - Ca) / np.hypot(*(F - Ca))
            Tb = Cb + Rb * (F - Cb) / np.hypot(*(F - Cb))
            Tin[j], Tout[j] = Ta, Tb
            fil[j] = (F, r, not left)
        self.Tin, self.Tout, self.fil = Tin, Tout, fil
        self.n = n

    def npieces(self):
        return 2 * self.n - 3

    def sample(self, counts, cluster=0.6):
        """counts: intervalos por pieza (lados y empalmes alternados).
        Devuelve (pts (M,2), v (M,)) con v = indice de pieza + fraccion."""
        n = self.n
        assert len(counts) == 2 * n - 3, (len(counts), 2 * n - 3)
        out = []
        vs = []
        k = 0
        for i in range(n - 1):
            # lado i: de Tout[i] a Tin[i+1]
            C, R, cw = self.arcs[i]
            m = counts[k]
            u = np.linspace(0, 1, m + 1)
            cl = cluster if (i > 0 or i < n - 2) else 0.0
            t = (1 - cl) * u + cl * (0.5 - 0.5 * np.cos(np.pi * u))
            pts, d = _arc_pts(C, R, self.Tout[i], self.Tin[i + 1], cw, t)
            # verificacion: el lado recortado no puede invertirse
            _, d0 = _arc_pts(C, R, self.P[i], self.P[i + 1], cw, np.array([0.0, 1.0]))
            if np.sign(d) != np.sign(d0) or abs(d) > abs(d0) * 1.0001 + 1e-12:
                raise ValueError('empalmes demasiado grandes en el lado %d' % i)
            out.append(pts if not out else pts[1:])
            vs.append(k + u if not vs else (k + u)[1:])
            k += 1
            if i < n - 2:
                j = i + 1
                m = counts[k]
                u = np.linspace(0, 1, m + 1)
                if self.fil[j] is None:
                    pts = np.repeat(self.P[j][None], m + 1, 0)
                else:
                    F, r, cwf = self.fil[j]
                    pts, _ = _arc_pts(F, r, self.Tin[j], self.Tout[j], cwf, u)
                out.append(pts[1:])
                vs.append((k + u)[1:])
                k += 1
        return np.vstack(out), np.concatenate(vs)


# ----------------------------------------------------------------------------
# Superficie maestra
# ----------------------------------------------------------------------------
class Master:
    """Superficie suave definida por secciones a lo largo de una estacion `st`.

    section_at(st) -> Section ; to3d(st, pts2d) -> (M,3).
    Estaciones uniformes: la superficie se evalua con splines cubicas (C2) sobre la
    grilla (estacion, muestra), y las normales salen de la grilla."""

    def __init__(self, st0, st1, dst, section_at, counts, to3d, flip=False, cluster=0.6,
                 outward=None):
        n = int(round((st1 - st0) / dst)) + 1
        self.st = np.linspace(st0, st1, n)
        self.st0, self.dst = st0, (st1 - st0) / (n - 1)
        rows = []
        v = None
        for s in self.st:
            sec = section_at(s)
            P2, v = sec.sample(counts, cluster)
            rows.append(to3d(s, P2))
        self.G = np.array(rows)
        self.v = v
        self.jv = np.arange(len(v), dtype=float)
        seg = np.linalg.norm(np.diff(self.G, axis=1), axis=2)
        self.S = np.concatenate([np.zeros((n, 1)), np.cumsum(seg, axis=1)], axis=1)
        self.coef = [ndimage.spline_filter(self.G[..., k], order=3, mode='nearest') for k in range(3)]
        dI = np.gradient(self.G, axis=0)
        dJ = np.gradient(self.G, axis=1)
        N = np.cross(dI, dJ)
        N = normalize(N)
        if outward is not None:
            # orientar con un vector de referencia (o una funcion del punto)
            c = self.G[len(self.st) // 2, len(v) // 2]
            ref = outward(c) if callable(outward) else np.asarray(outward, float)
            flip = np.dot(N[len(self.st) // 2, len(v) // 2], ref) < 0
        self.flipped = bool(flip)
        self.N = -N if flip else N
        self.section_at, self.to3d, self.counts = section_at, to3d, counts

    # indices fraccionarios
    def fi(self, st):
        return (np.asarray(st, float) - self.st0) / self.dst

    def fj(self, v):
        return np.interp(np.asarray(v, float), self.v, self.jv)

    def eval(self, st, v):
        st = np.asarray(st, float)
        sh = st.shape
        I = self.fi(st).ravel()
        J = self.fj(np.asarray(v, float)).ravel()
        out = np.stack([ndimage.map_coordinates(c, [I, J], order=3, prefilter=False, mode='nearest')
                        for c in self.coef], -1)
        return out.reshape(sh + (3,))

    def normal(self, st, v):
        st = np.asarray(st, float)
        sh = st.shape
        I = self.fi(st).ravel()
        J = self.fj(np.asarray(v, float)).ravel()
        out = np.stack([ndimage.map_coordinates(self.N[..., k], [I, J], order=1, mode='nearest')
                        for k in range(3)], -1)
        return normalize(out).reshape(sh + (3,))

    def column(self, st):
        """Seccion (M,3) y largo de arco (M,) en una estacion cualquiera (interp. lineal)."""
        f = np.clip(self.fi(st), 0, len(self.st) - 1)
        i0 = int(np.floor(f))
        i1 = min(i0 + 1, len(self.st) - 1)
        w = f - i0
        return (1 - w) * self.G[i0] + w * self.G[i1], (1 - w) * self.S[i0] + w * self.S[i1]

    def s_of_v(self, st, v):
        _, S = self.column(st)
        return np.interp(self.fj(v), self.jv, S)

    def v_of_s(self, st, s):
        _, S = self.column(st)
        return np.interp(np.interp(s, S, self.jv), self.jv, self.v)

    def v_at(self, st, axis, value, vrange):
        """v donde la coordenada `axis` de la seccion vale `value`, buscando en vrange."""
        G, _ = self.column(st)
        j0, j1 = self.fj(vrange[0]), self.fj(vrange[1])
        a, b = int(np.floor(min(j0, j1))), int(np.ceil(max(j0, j1)))
        c = G[a:b + 1, axis]
        js = self.jv[a:b + 1]
        if c[0] > c[-1]:
            c, js = c[::-1], js[::-1]
        j = np.interp(value, c, js)
        return np.interp(j, self.jv, self.v)


# ----------------------------------------------------------------------------
# Parches de Coons en el espacio de parametros
# ----------------------------------------------------------------------------
def coons(B, T, L, R):
    """B,T: (na,2) curvas inferior/superior; L,R: (nb,2) izquierda/derecha.
    Esquinas: B[0]=L[0], B[-1]=R[0], T[0]=L[-1], T[-1]=R[-1].
    Parametros de mezcla por largo de arco normalizado de cada curva."""
    B, T, L, R = [np.asarray(c, float) for c in (B, T, L, R)]
    na, nb = len(B), len(L)

    def nrm(c):
        s = arclen(c)
        return s / max(s[-1], 1e-12)
    a = 0.5 * (nrm(B) + nrm(T))
    b = 0.5 * (nrm(L) + nrm(R))
    A = a[:, None, None]
    Bb = b[None, :, None]
    P = ((1 - Bb) * B[:, None, :] + Bb * T[:, None, :] + (1 - A) * L[None, :, :] + A * R[None, :, :]
         - ((1 - A) * (1 - Bb) * B[0] + A * (1 - Bb) * B[-1] + (1 - A) * Bb * T[0] + A * Bb * T[-1]))
    return P  # (na, nb, 2)


def coons_rows(L, R, b_levels, na, cluster=0.0):
    """Parche simple: para cada nivel (fila) une L[j] con R[j] con na puntos."""
    L = np.asarray(L, float)
    R = np.asarray(R, float)
    u = np.linspace(0, 1, na)
    if cluster:
        u = (1 - cluster) * u + cluster * (0.5 - 0.5 * np.cos(np.pi * u))
    return L[None, :, :] + u[:, None, None] * (R - L)[None, :, :]


# ----------------------------------------------------------------------------
# Mallas
# ----------------------------------------------------------------------------
class MeshData:
    """Acumulador de vertices/caras/normales por esquina (para normales exactas)."""

    def __init__(self):
        self.V = []
        self.F = []
        self.N = []  # normales por vertice (o None)
        self.mat = []
        self.nv = 0

    def add(self, V, F, N=None, mat=0):
        V = np.asarray(V, float).reshape(-1, 3)
        self.V.append(V)
        if N is None:
            N = np.full_like(V, np.nan)
        self.N.append(np.asarray(N, float).reshape(-1, 3))
        for f in F:
            self.F.append([i + self.nv for i in f])
            self.mat.append(mat)
        self.nv += len(V)
        return self.nv - len(V)

    def merge(self, other):
        off = self.add(np.vstack(other.V) if other.V else np.zeros((0, 3)), [],
                       np.vstack(other.N) if other.N else None)
        for f, m in zip(other.F, other.mat):
            self.F.append([i + off for i in f])
            self.mat.append(m)

    def arrays(self):
        V = np.vstack(self.V) if self.V else np.zeros((0, 3))
        N = np.vstack(self.N) if self.N else np.zeros((0, 3))
        return V, self.F, N, self.mat

    def transformed(self, M):
        """Copia con matriz 4x4 aplicada (normales con la inversa transpuesta)."""
        o = MeshData()
        V, F, N, mat = self.arrays()
        M = np.asarray(M, float)
        V2 = V @ M[:3, :3].T + M[:3, 3]
        Ni = np.linalg.inv(M[:3, :3]).T
        N2 = N @ Ni.T
        N2 = normalize(N2)
        o.V, o.N, o.F, o.mat, o.nv = [V2], [N2], [list(f) for f in F], list(mat), len(V2)
        if np.linalg.det(M[:3, :3]) < 0:
            o.F = [f[::-1] for f in o.F]
        return o


def grid_faces(na, nb, off=0, closed_a=False, closed_b=False, flip=False):
    F = []
    ia = na if closed_a else na - 1
    ib = nb if closed_b else nb - 1
    for i in range(ia):
        i2 = (i + 1) % na
        for j in range(ib):
            j2 = (j + 1) % nb
            f = [off + i * nb + j, off + i2 * nb + j, off + i2 * nb + j2, off + i * nb + j2]
            F.append(f[::-1] if flip else f)
    return F


def orient_grid_faces(P, N, F):
    """Da vuelta las caras cuya normal geometrica no coincide con N (por vertice)."""
    P = np.asarray(P).reshape(-1, 3)
    N = np.asarray(N).reshape(-1, 3)
    out = []
    for f in F:
        a, b, c = P[f[0]], P[f[1]], P[f[2]]
        g = np.cross(b - a, c - a)
        if len(f) == 4 and np.dot(g, g) < 1e-20:
            g = np.cross(c - a, P[f[3]] - a)
        out.append(f if np.dot(g, N[f[0]]) >= 0 else f[::-1])
    return out


# ----------------------------------------------------------------------------
# Bordes enrollados (juntas de panel)
# ----------------------------------------------------------------------------
def roll_profile(r=0.002, ang=100.0, flange=0.012, k=5):
    """Perfil del borde: lista de (desplazamiento en e, en n, normal_e, normal_n)."""
    prof = []
    for i in range(k + 1):
        ph = np.radians(ang) * i / k
        prof.append((r * np.sin(ph), -r * (1 - np.cos(ph)), np.sin(ph), np.cos(ph)))
    if flange > 0:
        ph = np.radians(ang)
        de, dn = np.cos(ph), -np.sin(ph)
        e0, n0 = prof[-1][0], prof[-1][1]
        for f in (0.35, 1.0):
            prof.append((e0 + de * flange * f, n0 + dn * flange * f, np.sin(ph), np.cos(ph)))
    return prof


def _slerp(a, b, t):
    a = normalize(a)
    b = normalize(b)
    d = np.clip(np.dot(a, b), -1, 1)
    w = np.arccos(d)
    if w < 1e-6:
        return normalize(a * (1 - t) + b * t)
    return (np.sin((1 - t) * w) * a + np.sin(t * w) * b) / np.sin(w)


def grid_with_rolls(P, N, rolls, md=None, mat=0, mat_roll=None, closed_a=False):
    """P,N: (na,nb,3) panel y normales exactas. rolls: dict lado->perfil, lados
    'b0' (fila j=0), 'a1' (columna i=na-1), 'b1' (fila j=nb-1), 'a0' (columna i=0).
    Agrega el panel con sus bordes enrollados a md (MeshData)."""
    if md is None:
        md = MeshData()
    na, nb = P.shape[:2]
    mat_roll = mat if mat_roll is None else mat_roll
    F0 = grid_faces(na, nb, closed_a=closed_a)
    F0 = orient_grid_faces(P.reshape(-1, 3), N.reshape(-1, 3), F0)
    off = md.add(P.reshape(-1, 3), [], N.reshape(-1, 3), mat)
    for f in F0:
        md.F.append([i + off for i in f])
        md.mat.append(mat)
    idx = lambda i, j: off + i * nb + j

    # recorrido del borde (antihorario mirando la cara): b0 -> a1 -> b1 -> a0
    sides = []
    if closed_a:
        sides.append(('b0', [(i, 0) for i in range(na)] + [(0, 0)]))
        sides.append(('b1', [(i, nb - 1) for i in range(na - 1, -1, -1)] + [(na - 1, nb - 1)]))
    else:
        sides.append(('b0', [(i, 0) for i in range(na)]))
        sides.append(('a1', [(na - 1, j) for j in range(nb)]))
        sides.append(('b1', [(i, nb - 1) for i in range(na - 1, -1, -1)]))
        sides.append(('a0', [(0, j) for j in range(nb - 1, -1, -1)]))
    centroid = P.reshape(-1, 3).mean(0)
    edir = {}
    for name, ij in sides:
        if name not in rolls or rolls[name] is None:
            continue
        pts = np.array([P[i, j] for i, j in ij])
        nrm = np.array([N[i, j] for i, j in ij])
        t = np.gradient(pts, axis=0)
        e = normalize(np.cross(t, nrm))
        # hacia afuera: comparar con el vecino interior
        inner = []
        for (i, j) in ij:
            ii = min(max(i + (1 if i == 0 else -1 if i == na - 1 else 0), 0), na - 1)
            jj = min(max(j + (1 if j == 0 else -1 if j == nb - 1 else 0), 0), nb - 1)
            if name in ('b0', 'b1'):
                ii = i
            else:
                jj = j
            inner.append(P[ii, jj])
        inner = np.array(inner)
        sgn = np.sign(np.sum(e * (pts - inner)))
        if sgn == 0:
            sgn = np.sign(np.sum(e * (pts - centroid)))
        e = e * sgn
        prof = rolls[name]
        if callable(prof):
            prof = prof(pts, nrm)
        prof = np.asarray(prof, float)
        if prof.ndim == 2:
            prof = np.broadcast_to(prof, (len(pts),) + prof.shape)
        rows_v = [np.array([idx(i, j) for i, j in ij])]
        for kk in range(1, prof.shape[1]):
            de, dn, ne, nn = [prof[:, kk, c][:, None] for c in range(4)]
            Vr = pts + de * e + dn * nrm
            Nr = normalize(ne * e + nn * nrm)
            o2 = md.add(Vr, [], Nr, mat_roll)
            rows_v.append(o2 + np.arange(len(pts)))
        F = []
        for k in range(len(rows_v) - 1):
            A, Bv = rows_v[k], rows_v[k + 1]
            for i in range(len(pts) - 1):
                F.append([A[i], A[i + 1], Bv[i + 1], Bv[i]])
        Vall, _, Nall, _ = md.arrays()
        F = orient_grid_faces(Vall, Nall, F)
        for f in F:
            md.F.append(f)
            md.mat.append(mat_roll)
        edir[name] = (ij, e, nrm, pts, prof)
    # esquinas: abanico entre bordes enrollados consecutivos
    order = [s[0] for s in sides]
    for k in range(len(order)):
        a, b = order[k], order[(k + 1) % len(order)]
        if closed_a or a not in edir or b not in edir:
            continue
        ija, ea, na_, pa, prof = edir[a]
        ijb, eb, nb_, pb, profb = edir[b]
        prof = prof[-1]
        if ija[-1] != ijb[0]:
            continue
        e0, e1 = ea[-1], eb[0]
        nn = na_[-1]
        ang = np.degrees(np.arccos(np.clip(np.dot(e0, e1), -1, 1)))
        m = int(np.ceil(ang / 12.0))
        if m < 1:
            continue
        p0 = pa[-1]
        prev = None
        Vall_list = []
        fans = []
        for q in range(m + 1):
            e = normalize(_slerp(e0, e1, q / m))
            col = []
            for (de, dn, ne, nN) in prof:
                col.append((p0 + de * e + dn * nn, normalize(ne * e + nN * nn)))
            fans.append(col)
        cols = []
        for col in fans:
            Vc = np.array([c[0] for c in col])
            Nc = np.array([c[1] for c in col])
            o2 = md.add(Vc, [], Nc, mat_roll)
            cols.append(o2 + np.arange(len(col)))
        F = []
        for q in range(m):
            A, Bv = cols[q], cols[q + 1]
            for r_ in range(len(prof) - 1):
                F.append([A[r_], Bv[r_], Bv[r_ + 1], A[r_ + 1]])
        Vall, _, Nall, _ = md.arrays()
        F = orient_grid_faces(Vall, Nall, F)
        for f in F:
            md.F.append(f)
            md.mat.append(mat_roll)
    return md


# ----------------------------------------------------------------------------
# Barridos y tornos
# ----------------------------------------------------------------------------
def frames_along(path, up=None, closed=False):
    """Marco (T, N, B) a lo largo de un camino: N lo mas cercano a `up`.
    Si up es None usa transporte paralelo (marco de minima rotacion)."""
    path = np.asarray(path, float)
    if closed:
        T = normalize(np.roll(path, -1, 0) - np.roll(path, 1, 0))
    else:
        T = normalize(np.gradient(path, axis=0))
    n = len(path)
    if up is not None:
        up = np.asarray(up, float)
        if up.ndim == 1:
            up = np.repeat(up[None], n, 0)
        Nn = normalize(up - T * np.sum(up * T, -1, keepdims=True))
        B = np.cross(T, Nn)
        return T, Nn, B
    # transporte paralelo
    ref = np.array([0, 0, 1.0]) if abs(T[0, 2]) < 0.9 else np.array([1.0, 0, 0])
    Nn = np.zeros_like(path)
    Nn[0] = normalize(ref - T[0] * np.dot(ref, T[0]))
    for i in range(1, n):
        v = Nn[i - 1] - T[i] * np.dot(Nn[i - 1], T[i])
        Nn[i] = normalize(v)
    B = np.cross(T, Nn)
    return T, Nn, B


def sweep(path, profile, up=None, closed_path=False, closed_prof=True, scale=None,
          frames=None, cap=False):
    """Barre `profile` (k,2) en el plano (N,B) a lo largo de `path` (n,3).
    profile puede ser una funcion i->(k,2) para perfiles que cambian.
    Devuelve (V (n,k,3), Nrm (n,k,3) estimadas)."""
    path = np.asarray(path, float)
    n = len(path)
    if frames is None:
        T, Nn, B = frames_along(path, up, closed_path)
    else:
        T, Nn, B = frames
    rows = []
    for i in range(n):
        pr = profile(i) if callable(profile) else profile
        pr = np.asarray(pr, float)
        sc = 1.0 if scale is None else scale[i]
        rows.append(path[i] + sc * (pr[:, 0:1] * Nn[i] + pr[:, 1:2] * B[i]))
    V = np.array(rows)
    return V


def grid_normals(V, closed_a=False, closed_b=False, flip=False):
    """Normales por diferencias centrales en una grilla (na,nb,3)."""
    if closed_a:
        da = np.roll(V, -1, 0) - np.roll(V, 1, 0)
    else:
        da = np.gradient(V, axis=0)
    if closed_b:
        db = np.roll(V, -1, 1) - np.roll(V, 1, 1)
    else:
        db = np.gradient(V, axis=1)
    Nn = normalize(np.cross(da, db))
    return -Nn if flip else Nn


def lathe(profile, n=96, axis='x', a0=0.0, a1=TAU, closed=True):
    """Gira un perfil (k,2) = (radio, posicion axial) alrededor de un eje.
    Devuelve V (n,k,3). Eje 'y' es el de las ruedas."""
    profile = np.asarray(profile, float)
    m = n if closed else n + 1
    ang = np.linspace(a0, a1, m, endpoint=not closed)
    r = profile[:, 0][None, :]
    h = profile[:, 1][None, :]
    c = np.cos(ang)[:, None]
    s = np.sin(ang)[:, None]
    if axis == 'y':
        V = np.stack([r * c, np.broadcast_to(h, (m, len(profile))), r * s], -1)
    elif axis == 'x':
        V = np.stack([np.broadcast_to(h, (m, len(profile))), r * c, r * s], -1)
    else:
        V = np.stack([r * c, r * s, np.broadcast_to(h, (m, len(profile)))], -1)
    return V


def rounded_rect(w, h, r, n_corner=8, n_side=None, center=(0, 0)):
    """Rectangulo redondeado cerrado (antihorario) en 2D."""
    cx, cy = center
    pts = []
    r = min(r, w / 2 - 1e-6, h / 2 - 1e-6)
    for (sx, sy, a0) in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        ccx, ccy = cx + sx * (w / 2 - r), cy + sy * (h / 2 - r)
        for k in range(n_corner + 1):
            a = np.radians(a0 + 90 * k / n_corner)
            pts.append((ccx + r * np.cos(a), ccy + r * np.sin(a)))
    P = np.array(pts)
    if n_side:
        P = resample_polyline(P, n_side, closed=True)
    return P


def round_polygon(pts, radii, n_arc=8, closed=True):
    """Poligono (k,2) con esquinas redondeadas (lados rectos). Devuelve polilinea."""
    P = np.asarray(pts, float)
    k = len(P)
    if np.isscalar(radii):
        radii = [radii] * k
    out = []
    rng = range(k) if closed else range(1, k - 1)
    if not closed:
        out.append(P[0])
    for i in rng:
        a, b, c = P[(i - 1) % k], P[i], P[(i + 1) % k]
        r = radii[i]
        u = normalize(a - b)
        w = normalize(c - b)
        cosang = np.clip(np.dot(u, w), -1, 1)
        ang = np.arccos(cosang)
        if r <= 0 or ang > np.pi - 1e-3:
            out.append(b)
            continue
        d = r / np.tan(ang / 2)
        d = min(d, 0.49 * np.linalg.norm(a - b), 0.49 * np.linalg.norm(c - b))
        rr = d * np.tan(ang / 2)
        p0 = b + u * d
        p1 = b + w * d
        bis = normalize(u + w)
        C = b + bis * (rr / np.sin(ang / 2))
        a0 = np.arctan2(*(p0 - C)[::-1])
        a1 = np.arctan2(*(p1 - C)[::-1])
        da = (a1 - a0 + np.pi) % TAU - np.pi
        for t in np.linspace(0, 1, n_arc + 1):
            out.append(C + rr * np.array([np.cos(a0 + da * t), np.sin(a0 + da * t)]))
    if not closed:
        out.append(P[-1])
    return np.array(out)


def offset_polyline2d(P, d, closed=True):
    """Desplaza una polilinea 2D d hacia la izquierda (d<0 derecha)."""
    P = np.asarray(P, float)
    if closed:
        t = np.roll(P, -1, 0) - np.roll(P, 1, 0)
    else:
        t = np.gradient(P, axis=0)
    t = normalize(t)
    n = np.stack([-t[:, 1], t[:, 0]], -1)
    return P + d * n


def poly_area(P):
    P = np.asarray(P)
    x, y = P[:, 0], P[:, 1]
    return 0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)


def triangulate(outer, holes=(), max_area=None, min_angle=None):
    """Triangulacion de Delaunay restringida (paquete triangle) de un poligono 2D
    con agujeros. Devuelve (puntos (m,2), triangulos (t,3), n_borde)."""
    import triangle as tr
    loops = [np.asarray(outer, float)] + [np.asarray(h, float) for h in holes]
    verts = np.vstack(loops)
    segs = []
    off = 0
    for L in loops:
        k = len(L)
        segs += [(off + i, off + (i + 1) % k) for i in range(k)]
        off += k
    d = {'vertices': verts, 'segments': np.array(segs)}
    if holes:
        hp = []
        for h in holes:
            h = np.asarray(h)
            # punto interior al agujero: centroide desplazado si hace falta
            c = h.mean(0)
            hp.append(c)
        d['holes'] = np.array(hp)
    opts = 'pQ'
    if max_area:
        opts += 'a%.10f' % max_area
    if min_angle:
        opts += 'q%.1f' % min_angle
    opts += 'Y'  # no agregar puntos en los segmentos del borde
    r = tr.triangulate(d, opts)
    return r['vertices'], r['triangles'], len(verts)


# ----------------------------------------------------------------------------
# Paneles recortados de una superficie maestra
# ----------------------------------------------------------------------------
def xz_to_xv(M, pts, vrange, axis=2):
    """Convierte puntos (x, z) de una vista lateral a (x, v) de la maestra."""
    pts = np.asarray(pts, float)
    return np.array([(x, M.v_at(x, axis, z, vrange)) for x, z in pts])


def _jac(M, xv, hx=1e-3, hv=2e-3):
    x, v = xv[:, 0], xv[:, 1]
    Px = (M.eval(x + hx, v) - M.eval(x - hx, v)) / (2 * hx)
    Pv = (M.eval(x, v + hv) - M.eval(x, v - hv)) / (2 * hv)
    return Px, Pv


def inset_loop(M, xv, d, iters=40):
    """Encoge un lazo cerrado (n,2) en parametros una distancia 3D d (escalar o (n,); d < 0 agranda).

    La direccion sale del jacobiano (perpendicular al borde en el plano tangente), pero el largo del
    paso se busca midiendo la distancia 3D real: la parametrizacion de la maestra no es uniforme
    (en las uniones de tramos dP/dv -> 0) y un paso lineal llegaba a correrse 3-30 veces de mas."""
    xv = np.asarray(xv, float)
    n = len(xv)
    d = np.array(np.broadcast_to(np.asarray(d, float), (n,)))
    P = M.eval(xv[:, 0], xv[:, 1])
    N = M.normal(xv[:, 0], xv[:, 1])
    Px, Pv = _jac(M, xv)
    T = np.roll(P, -1, 0) - np.roll(P, 1, 0)
    w = normalize(np.cross(N, T))
    area = poly_area(xv)
    tp = np.roll(xv, -1, 0) - np.roll(xv, 1, 0)
    lp = np.stack([-tp[:, 1], tp[:, 0]], -1) * (1.0 if area > 0 else -1.0)
    sol = np.zeros((n, 2))
    for i in range(n):
        J = np.stack([Px[i], Pv[i]], 1)
        s = np.linalg.lstsq(J, w[i], rcond=None)[0]
        if np.dot(s, lp[i]) < 0:
            s = -s
        sol[i] = s
    sol *= np.sign(d)[:, None]
    ad = np.abs(d)
    act = (ad > 0) & np.isfinite(sol).all(1) & (np.abs(sol).sum(1) > 0)

    def dist(t):
        Q = xv + t[:, None] * sol
        return np.linalg.norm(M.eval(Q[:, 0], Q[:, 1]) - P, axis=1)

    lo = np.zeros(n)
    hi = ad.copy()
    for _ in range(40):                       # agrandar hasta pasar la distancia buscada
        short = act & (dist(hi) < ad)
        if not short.any():
            break
        hi[short] *= 2.0
    for _ in range(iters):                    # biseccion
        mid = 0.5 * (lo + hi)
        far = dist(mid) >= ad
        hi = np.where(act & far, mid, hi)
        lo = np.where(act & ~far, mid, lo)
    t = np.where(act, 0.5 * (lo + hi), 0.0)
    return untangle_loop(xv + t[:, None] * sol)


def untangle_loop(L, window=24):
    """Quita cruces locales de un lazo cerrado (n,2) desplazado: si el tramo i cruza al tramo j
    (j - i < window), los puntos i+1..j pasan al punto de cruce (es el inglete correcto de una
    esquina desplazada). Conserva la cantidad de puntos (quedan duplicados consecutivos)."""
    L = np.array(L, float)
    n = len(L)
    if n < 4:
        return L

    def inter(p1, p2, p3, p4):
        d1 = p2 - p1
        d2 = p4 - p3
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-20:
            return None
        w = p3 - p1
        t = (w[0] * d2[1] - w[1] * d2[0]) / den
        u = (w[0] * d1[1] - w[1] * d1[0]) / den
        if 1e-9 < t < 1 - 1e-9 and 1e-9 < u < 1 - 1e-9:
            return p1 + t * d1
        return None

    for _ in range(4):
        changed = False
        for i in range(n):
            a, b = L[i % n], L[(i + 1) % n]
            if np.abs(b - a).sum() < 1e-15:
                continue
            for k in range(2, min(window, n - 2)):
                j = i + k
                c, e = L[j % n], L[(j + 1) % n]
                X = inter(a, b, c, e)
                if X is not None:
                    for m in range(i + 1, j + 1):
                        L[m % n] = X
                    changed = True
                    break
        if not changed:
            break
    return L


def robust_tangent(P, eps=1e-11):
    """Tangente (siguiente distinto - anterior distinto) de un lazo cerrado con duplicados."""
    P = np.asarray(P, float)
    n = len(P)
    t = np.zeros_like(P)
    for i in range(n):
        j = (i + 1) % n
        c = 0
        while np.abs(P[j] - P[i]).sum() < eps and c < n:
            j = (j + 1) % n
            c += 1
        k = (i - 1) % n
        c = 0
        while np.abs(P[k] - P[i]).sum() < eps and c < n:
            k = (k - 1) % n
            c += 1
        t[i] = P[j] - P[k]
    return t


def resample_on(M, pts, n, cluster=0.0):
    """Remuestrea una curva en parametros (k,2) en n puntos equiespaciados en 3D."""
    pts = np.asarray(pts, float)
    P = M.eval(pts[:, 0], pts[:, 1])
    s = arclen(P)
    u = np.linspace(0, 1, n)
    if cluster:
        u = (1 - cluster) * u + cluster * (0.5 - 0.5 * np.cos(np.pi * u))
    t = u * s[-1]
    return np.stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])], -1)


def _loop_part(loop, i0, i1):
    n = len(loop)
    if i1 >= i0:
        return loop[i0:i1 + 1]
    return np.vstack([loop[i0:], loop[:i1 + 1]])


def side_panel(M, loop, corners, na, v_k=None, n_morph=10, inset=0.0, row_v=None,
               extra_rows=None, cluster_a=0.0):
    """Panel recortado de la maestra M.

    loop: lazo cerrado (n,2) en (x,v): abajo (c0->c1), lado 1 (c1->c2), arriba (c2->c3),
          lado 0 (c3->c0). corners = [c0,c1,c2,c3].
    Las filas sobre v_k son lineas iso-v (siguen las lineas de caracter de la maestra);
    bajo v_k las filas se deforman hasta el borde inferior (p. ej. un arco de rueda).
    Devuelve (P (na,nb,3), N (na,nb,3), XV (na,nb,2))."""
    loop = np.asarray(loop, float)
    if np.any(np.asarray(inset) != 0):
        loop = inset_loop(M, loop, inset)
    c0, c1, c2, c3 = corners
    Bc = _loop_part(loop, c0, c1)
    S1 = _loop_part(loop, c1, c2)            # lado 1 de abajo hacia arriba
    Tc = _loop_part(loop, c2, c3)[::-1]      # arriba, del lado 0 al lado 1
    S0 = _loop_part(loop, c3, c0)[::-1]      # lado 0 de abajo hacia arriba
    v_top = float(np.mean(Tc[:, 1]))
    if v_k is None:
        v_k = max(Bc[:, 1].max(), S0[0, 1], S1[0, 1])
    # niveles iso-v
    if row_v is None:
        lv = M.v[(M.v > v_k + 1e-6) & (M.v < v_top - 1e-6)]
        lv = np.concatenate([[v_k], lv, [v_top]])
    else:
        lv = np.asarray(row_v, float)
    if extra_rows is not None:
        lv = np.unique(np.concatenate([lv, extra_rows]))

    def x_at(S, v):
        # x del lado en el nivel v (zona superior, monotona en v)
        m = S[:, 1] >= v_k - 1e-9
        Ssub = S[m]
        if len(Ssub) < 2:
            Ssub = S[-2:]
        o = np.argsort(Ssub[:, 1])
        return np.interp(v, Ssub[o, 1], Ssub[o, 0])

    u = np.linspace(0, 1, na)
    if cluster_a:
        u = (1 - cluster_a) * u + cluster_a * (0.5 - 0.5 * np.cos(np.pi * u))
    rows = []
    # zona baja (deformada)
    if n_morph > 0:
        def lower(S):
            m = S[:, 1] <= v_k + 1e-9
            part = S[m]
            end = np.array([[x_at(S, v_k), v_k]])
            part = np.vstack([part, end]) if np.hypot(*(part[-1] - end[0])) > 1e-9 else part
            return resample_on(M, part, n_morph + 1)
        L0 = lower(S0)
        L1 = lower(S1)
        Bs = resample_on(M, Bc, na, cluster_a)
        lin = (1 - u[:, None]) * Bs[0] + u[:, None] * Bs[-1]
        dev = Bs - lin
        for k in range(n_morph):
            tau = k / n_morph
            ruled = (1 - u[:, None]) * L0[k] + u[:, None] * L1[k]
            w = 1 - sstep(tau)
            rows.append(ruled + w * dev)
    for v in lv:
        xa, xb = x_at(S0, v), x_at(S1, v)
        rows.append(np.stack([xa + (xb - xa) * u, np.full(na, v)], -1))
    XV = np.stack(rows, 1)  # (na, nb, 2)
    P = M.eval(XV[..., 0], XV[..., 1])
    N = M.normal(XV[..., 0], XV[..., 1])
    return P, N, XV


def offset_surface(P, N, d):
    return P + d * N


def loop_roll(md, pts, nrm, edir, prof, mat, closed=True):
    """Borde enrollado a lo largo de una curva (pts, normales, direccion hacia afuera)."""
    n = len(pts)
    rows_v = []
    for k, (de, dn, ne, nn) in enumerate(prof):
        Vr = pts + de * edir + dn * nrm
        Nr = normalize(ne * edir + nn * nrm)
        o2 = md.add(Vr, [], Nr, mat)
        rows_v.append(o2 + np.arange(n))
    F = []
    m = n if closed else n - 1
    for k in range(len(rows_v) - 1):
        A, Bv = rows_v[k], rows_v[k + 1]
        for i in range(m):
            i2 = (i + 1) % n
            F.append([A[i], A[i2], Bv[i2], Bv[i]])
    Vall, _, Nall, _ = md.arrays()
    F = orient_grid_faces(Vall, Nall, F)
    for f in F:
        md.F.append(f)
        md.mat.append(mat)
    return rows_v


class PolyTest:
    """Punto dentro de poligono (par/impar), vectorizado."""

    def __init__(self, poly):
        self.P = np.asarray(poly, float)

    def contains_points(self, pts):
        pts = np.asarray(pts, float)
        x, y = pts[:, 0][:, None], pts[:, 1][:, None]
        a = self.P
        b = np.roll(self.P, -1, 0)
        xa, ya, xb, yb = a[:, 0][None], a[:, 1][None], b[:, 0][None], b[:, 1][None]
        cond = (ya > y) != (yb > y)
        with np.errstate(divide='ignore', invalid='ignore'):
            xi = xa + (y - ya) * (xb - xa) / (yb - ya)
        hit = cond & (x < xi)
        return (np.sum(hit, axis=1) % 2) == 1


def region_panel(M, outer, holes=(), md=None, mat=0, mat_roll=None, roll_outer=None,
                 roll_holes=None, inset_outer=0.0, inset_holes=0.0, margin=0.6, nrm_offset=0.0):
    """Panel con forma libre (y agujeros) sobre la maestra M, por triangulacion
    restringida en el espacio (x, s) (s = largo de arco), con los puntos de la
    grilla de la maestra adentro (asi las lineas de caracter quedan bien resueltas).
    outer/holes: lazos cerrados en (x, v)."""
    import triangle as tr
    if md is None:
        md = MeshData()
    mat_roll = mat if mat_roll is None else mat_roll
    outer = np.asarray(outer, float)
    if np.any(np.asarray(inset_outer) != 0):
        outer = inset_loop(M, outer, inset_outer)
    hl = []
    for h in holes:
        h = np.asarray(h, float)
        if np.any(np.asarray(inset_holes) != 0):
            h = inset_loop(M, h, -np.asarray(inset_holes))  # agrandar el agujero
        hl.append(h)

    def to_xs(xv):
        return np.stack([xv[:, 0], np.array([M.s_of_v(x, v) for x, v in xv])], -1)

    def from_xs(xs):
        return np.stack([xs[:, 0], np.array([M.v_of_s(x, s) for x, s in xs])], -1)

    loops_xs = [to_xs(outer)] + [to_xs(h) for h in hl]
    # puntos interiores: muestras de la maestra
    xmin, xmax = outer[:, 0].min(), outer[:, 0].max()
    i0 = max(int(np.floor(M.fi(xmin))) - 1, 0)
    i1 = min(int(np.ceil(M.fi(xmax))) + 1, len(M.st) - 1)
    pin = PolyTest(loops_xs[0])
    pts = []
    spacing = []
    for i in range(i0, i1 + 1):
        S = M.S[i]
        xs = np.stack([np.full(len(S), M.st[i]), S], -1)
        ins = pin.contains_points(xs)
        for h in loops_xs[1:]:
            ins &= ~PolyTest(h).contains_points(xs)
        dsj = np.gradient(S)
        for k in np.nonzero(ins)[0]:
            pts.append(xs[k])
            spacing.append(max(min(dsj[k], M.dst), 1e-4))
    pts = np.array(pts) if pts else np.zeros((0, 2))
    spacing = np.array(spacing)
    # quitar puntos muy cerca del borde
    if len(pts):
        allb = np.vstack(loops_xs)
        from scipy.spatial import cKDTree
        tree = cKDTree(allb)
        dist, _ = tree.query(pts)
        keep = dist > margin * np.maximum(spacing, 0.5 * M.dst)
        pts = pts[keep]
    # vertices unicos (los lazos desplazados pueden traer duplicados consecutivos: el triangulador
    # se cae con ellos) y mapa lazo -> vertice
    uniq, maps, segs = [], [], []
    for L in loops_xs:
        first = len(uniq)
        mp = np.zeros(len(L), int)
        for k, p in enumerate(L):
            if len(uniq) > first and np.abs(p - uniq[-1]).sum() < 1e-12:
                mp[k] = len(uniq) - 1
            else:
                uniq.append(p)
                mp[k] = len(uniq) - 1
        if len(uniq) - first > 1 and np.abs(uniq[-1] - uniq[first]).sum() < 1e-12:
            uniq.pop()
            mp[mp == len(uniq)] = first
        last = len(uniq)
        segs += [(q, q + 1 if q + 1 < last else first) for q in range(first, last)]
        maps.append(mp)
    verts = np.vstack([np.array(uniq)] + ([pts] if len(pts) else []))
    d = {'vertices': verts, 'segments': np.array(segs)}
    if len(loops_xs) > 1:
        hp = []
        for h in loops_xs[1:]:
            # punto dentro del agujero: centro del lazo encogido
            c = h.mean(0)
            if not PolyTest(h).contains_points(c[None])[0]:
                c = h[0] + 0.25 * (h[len(h) // 2] - h[0])
            hp.append(c)
        d['holes'] = np.array(hp)
    r = tr.triangulate(d, 'pQY')
    V2 = r['vertices']
    T = r['triangles']
    XV = from_xs(V2)
    P = M.eval(XV[:, 0], XV[:, 1])
    N = M.normal(XV[:, 0], XV[:, 1])
    if nrm_offset:
        P = P + nrm_offset * N
    off = md.add(P, [], N, mat)
    F = [[off + a, off + b, off + c] for a, b, c in T]
    Vall, _, Nall, _ = md.arrays()
    F = orient_grid_faces(Vall, Nall, F)
    for f in F:
        md.F.append(f)
        md.mat.append(mat)
    # bordes enrollados
    for li, L in enumerate(loops_xs):
        k = len(L)
        ids = off + maps[li]
        prof = roll_outer if li == 0 else roll_holes
        if prof is None:
            continue
        pts3 = P[ids - off]
        nr = N[ids - off]
        t = robust_tangent(pts3)
        e = normalize(np.cross(t, nr))
        # hacia afuera: el borde de un lazo exterior se aleja del interior
        xs2 = L
        area = poly_area(xs2)
        tp = robust_tangent(xs2)
        out2 = np.stack([tp[:, 1], -tp[:, 0]], -1) * (1.0 if area > 0 else -1.0)  # normal exterior 2D
        if li > 0:
            out2 = -out2  # agujero: hacia adentro del agujero
        # comparar con la proyeccion 3D aproximada de la normal 2D
        XVl = XV[ids - off]
        Pp = M.eval(XVl[:, 0] + 1e-3 * normalize(out2)[:, 0],
                    np.array([M.v_of_s(x + 1e-3 * o[0], M.s_of_v(x, v) + 1e-3 * o[1])
                              for (x, v), o in zip(XVl, normalize(out2))]))
        sgn = np.sign(np.sum(e * (Pp - pts3), axis=1))
        sgn[sgn == 0] = 1
        e = e * sgn[:, None]
        runs = prof if isinstance(prof, list) and prof and isinstance(prof[0], tuple) and len(prof[0]) == 3 \
            and isinstance(prof[0][2], list) else None
        if runs is None:
            loop_roll_from(md, ids, pts3, nr, e, prof, mat_roll, closed=True)
        else:
            for (a, b, pr) in runs:
                idx = np.arange(a, b + 1) % k if b >= a else np.concatenate([np.arange(a, k), np.arange(0, b + 1)])
                loop_roll_from(md, ids[idx], pts3[idx], nr[idx], e[idx], pr, mat_roll, closed=False)
    return md


def loop_roll_from(md, ids, pts, nrm, edir, prof, mat, closed=True):
    """Igual que loop_roll pero la primera fila son vertices ya existentes (ids)."""
    n = len(pts)
    rows_v = [np.asarray(ids)]
    for (de, dn, ne, nn) in prof[1:]:
        Vr = pts + de * edir + dn * nrm
        Nr = normalize(ne * edir + nn * nrm)
        o2 = md.add(Vr, [], Nr, mat)
        rows_v.append(o2 + np.arange(n))
    F = []
    m = n if closed else n - 1
    for k in range(len(rows_v) - 1):
        A, Bv = rows_v[k], rows_v[k + 1]
        for i in range(m):
            i2 = (i + 1) % n
            F.append([A[i], A[i2], Bv[i2], Bv[i]])
    Vall, _, Nall, _ = md.arrays()
    F = orient_grid_faces(Vall, Nall, F)
    for f in F:
        md.F.append(f)
        md.mat.append(mat)
    return rows_v


# ----------------------------------------------------------------------------
# Perfiles de borde variables y regiones sobre superficies parametricas
# ----------------------------------------------------------------------------
def blend_profiles(pA, pB, w):
    """Perfil de borde por punto (n,k,4): mezcla pA y pB (mismo largo) con pesos w (n,)."""
    A = np.asarray(pA, float)
    B = np.asarray(pB, float)
    w = np.clip(np.asarray(w, float), 0, 1)[:, None, None]
    P = (1 - w) * A[None] + w * B[None]
    nrm = np.linalg.norm(P[..., 2:4], axis=-1, keepdims=True)
    P[..., 2:4] = P[..., 2:4] / np.maximum(nrm, 1e-9)
    return P


def roll_along(md, ids, pts, nrm, edir, prof, mat, closed=True):
    """Borde enrollado a lo largo de una curva. prof: (k,4) comun o (n,k,4) por punto.
    ids: vertices existentes de la primera fila (o None para crearlos)."""
    pts = np.asarray(pts, float)
    n = len(pts)
    prof = np.asarray(prof, float)
    if prof.ndim == 2:
        prof = np.broadcast_to(prof, (n,) + prof.shape)
    if ids is None:
        o = md.add(pts, [], nrm, mat)
        ids = o + np.arange(n)
    rows_v = [np.asarray(ids)]
    for k in range(1, prof.shape[1]):
        de, dn, ne, nn = [prof[:, k, c][:, None] for c in range(4)]
        Vr = pts + de * edir + dn * nrm
        Nr = normalize(ne * edir + nn * nrm)
        o2 = md.add(Vr, [], Nr, mat)
        rows_v.append(o2 + np.arange(n))
    F = []
    m = n if closed else n - 1
    for k in range(len(rows_v) - 1):
        A, Bv = rows_v[k], rows_v[k + 1]
        for i in range(m):
            i2 = (i + 1) % n
            F.append([A[i], A[i2], Bv[i2], Bv[i]])
    # orientar con las normales de los vertices
    Vloc = {}
    Fo = []
    allV = np.vstack([np.vstack(md.V)])
    allN = np.vstack(md.N)
    for f in F:
        a, b, c = allV[f[0]], allV[f[1]], allV[f[2]]
        g = np.cross(b - a, c - a)
        if np.dot(g, g) < 1e-20:
            g = np.cross(c - a, allV[f[3]] - a)
        nref = allN[f[0]]
        if not np.all(np.isfinite(nref)):
            nref = allN[f[3]]
        Fo.append(f if np.dot(g, nref) >= 0 else f[::-1])
    for f in Fo:
        md.F.append(f)
        md.mat.append(mat)
    return rows_v


def surface_region(Ffun, outer, holes=(), md=None, mat=0, spacing=(0.01, 0.01), dense=(),
                   margin=0.5, roll_outer=None, roll_holes=None, mat_roll=None, offset=0.0):
    """Region con agujeros de una superficie parametrica Ffun(u, v) -> (P (n,3), N (n,3)),
    triangulada en (u, v) con una grilla interior.
    outer, holes: lazos cerrados (n,2) en (u, v) (ya muestreados finos).
    dense: lista de (u0, u1, v0, v1, du, dv) con zonas de grilla mas fina.
    roll_outer / roll_holes: perfil (k,4), o funcion(P, N, loop_uv) -> (n,k,4), o None.
    Devuelve (md, info) con los indices de borde de cada lazo."""
    import triangle as tr
    from scipy.spatial import cKDTree
    if md is None:
        md = MeshData()
    mat_roll = mat if mat_roll is None else mat_roll
    loops = [np.asarray(outer, float)] + [np.asarray(h, float) for h in holes]
    u0, v0 = loops[0].min(0)
    u1, v1 = loops[0].max(0)
    du, dv = spacing
    gu = np.arange(u0 + du / 2, u1, du)
    gv = np.arange(v0 + dv / 2, v1, dv)
    G = np.stack(np.meshgrid(gu, gv, indexing='ij'), -1).reshape(-1, 2)
    zones = [G]
    loc = [np.full(len(G), min(du, dv))]
    for (a0, a1, b0, b1, ddu, ddv) in dense:
        gu2 = np.arange(a0, a1, ddu)
        gv2 = np.arange(b0, b1, ddv)
        G2 = np.stack(np.meshgrid(gu2, gv2, indexing='ij'), -1).reshape(-1, 2)
        # quitar de la grilla gruesa lo que cae en la zona fina
        m = ~((zones[0][:, 0] >= a0 - du / 2) & (zones[0][:, 0] <= a1 + du / 2) &
              (zones[0][:, 1] >= b0 - dv / 2) & (zones[0][:, 1] <= b1 + dv / 2))
        zones[0] = zones[0][m]
        loc[0] = loc[0][m]
        zones.append(G2)
        loc.append(np.full(len(G2), min(ddu, ddv)))
    pts = np.vstack(zones)
    sp = np.concatenate(loc)
    ins = PolyTest(loops[0]).contains_points(pts)
    for h in loops[1:]:
        ins &= ~PolyTest(h).contains_points(pts)
    pts, sp = pts[ins], sp[ins]
    allb = np.vstack(loops)
    tree = cKDTree(allb)
    dist, _ = tree.query(pts)
    keep = dist > margin * sp
    pts = pts[keep]
    # quitar duplicados entre zonas
    if len(pts):
        t2 = cKDTree(pts)
        pairs = t2.query_pairs(1e-6)
        if pairs:
            drop = {j for i, j in pairs}
            pts = pts[[k for k in range(len(pts)) if k not in drop]]
    verts = np.vstack(loops + ([pts] if len(pts) else []))
    segs = []
    off = 0
    for L in loops:
        k = len(L)
        segs += [(off + i, off + (i + 1) % k) for i in range(k)]
        off += k
    d = {'vertices': verts, 'segments': np.array(segs)}
    if len(loops) > 1:
        hp = []
        for h in loops[1:]:
            c = h.mean(0)
            if not PolyTest(h).contains_points(c[None])[0]:
                # punto interior: buscar en una grilla chica
                hb0, hb1 = h.min(0), h.max(0)
                cand = np.stack(np.meshgrid(np.linspace(hb0[0], hb1[0], 15), np.linspace(hb0[1], hb1[1], 15)),
                                -1).reshape(-1, 2)
                c = cand[PolyTest(h).contains_points(cand)][0]
            hp.append(c)
        d['holes'] = np.array(hp)
    r = tr.triangulate(d, 'pQY')
    UV = r['vertices']
    T = r['triangles']
    P, N = Ffun(UV[:, 0], UV[:, 1])
    if offset:
        P = P + offset * N
    o = md.add(P, [], N, mat)
    for a, b, c in T:
        g = np.cross(P[b] - P[a], P[c] - P[a])
        f = [o + a, o + b, o + c] if np.dot(g, N[a]) >= 0 else [o + a, o + c, o + b]
        md.F.append(f)
        md.mat.append(mat)
    info = []
    boff = 0
    for li, L in enumerate(loops):
        k = len(L)
        ids = o + boff + np.arange(k)
        P3, N3 = P[boff:boff + k], N[boff:boff + k]
        boff += k
        # direccion hacia afuera de la region, en la superficie
        t = np.roll(P3, -1, 0) - np.roll(P3, 1, 0)
        e = normalize(np.cross(t, N3))
        area = poly_area(L)
        tp = np.roll(L, -1, 0) - np.roll(L, 1, 0)
        out2 = normalize(np.stack([tp[:, 1], -tp[:, 0]], -1) * (1.0 if area > 0 else -1.0))
        if li > 0:
            out2 = -out2
        Pp, _ = Ffun(L[:, 0] + 1e-4 * out2[:, 0], L[:, 1] + 1e-4 * out2[:, 1])
        sgn = np.sign(np.sum(e * (Pp - P3), axis=1))
        sgn[sgn == 0] = 1
        e = e * sgn[:, None]
        info.append((ids, P3, N3, e))
        prof = roll_outer if li == 0 else roll_holes
        if prof is None:
            continue
        if callable(prof):
            prof = prof(P3, N3, L)
        roll_along(md, ids, P3, N3, e, prof, mat_roll, closed=True)
    return md, info
