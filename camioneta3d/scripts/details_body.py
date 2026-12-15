"""details_body.py - detalles laterales (diseno propio): espejos, manillas, pisaderas de
aluminio, tomas de aire del guardabarros y plumillas."""
import numpy as np
from dims import *
from geo import (MeshData, normalize, sstep, round_polygon, resample_polyline, rounded_rect,
                 grid_faces, orient_grid_faces, grid_normals, poly_area, surface_region)
from details_front import slab, tube, revolve_local, basis
import body_cab as bc


def loft_sections(md, rings, mat, cap0=True, cap1=True, closed=True):
    """Une anillos (n_sec, k, 3) con quads; tapas en abanico."""
    V = np.asarray(rings, float)
    ns, k = V.shape[:2]
    Nv = grid_normals(V, closed_b=closed)
    c = V.reshape(-1, 3).mean(0)
    if np.sum(Nv * (V - c)) < 0:
        Nv = -Nv
    F = grid_faces(ns, k, closed_b=closed)
    F = orient_grid_faces(V.reshape(-1, 3), Nv.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, Nv.reshape(-1, 3), mat)
    for flag, i, sgn in ((cap0, 0, -1), (cap1, ns - 1, 1)):
        if not flag:
            continue
        ring = V[i]
        cen = ring.mean(0)
        nrm = normalize(V[i].mean(0) - V[i - sgn].mean(0)) if ns > 1 else np.array([0, 0, 1.0])
        Vc = np.vstack([ring, cen[None]])
        Fc = [[j, (j + 1) % k, k] for j in range(k)]
        Fc = orient_grid_faces(Vc, np.tile(nrm, (k + 1, 1)), Fc)
        md.add(Vc, Fc, np.tile(nrm, (k + 1, 1)), mat)
    return V


# ---------------------------------------------------------------------------
# espejos
# ---------------------------------------------------------------------------
def _mirror_section(d, h, n=80):
    """Seccion (x local desde la cara del espejo, z local) en forma de D:
    espalda plana (radios chicos) y frente abombado."""
    rb = min(0.012, 0.25 * d, 0.25 * h)
    rf = min(0.050, 0.45 * d, 0.45 * h)
    pts = np.array([(0.0, -h / 2), (d, -h / 2), (d, h / 2), (0.0, h / 2)])
    P = round_polygon(pts, [rb, rf, rf, rb], n_arc=10)
    return resample_polyline(P, n, closed=True)


GH_TILT = -0.224      # dy/dz del costado del invernadero (lado izquierdo)


def _gh_y(z):
    return 0.968 + GH_TILT * (np.asarray(z, float) - 1.468)


def loft_strip(md, rings, idx, mat, center):
    """Franja abierta de un loft (solo los indices idx de cada anillo)."""
    V = np.asarray(rings, float)[:, idx]
    Nv = grid_normals(V)
    if np.sum(Nv * (V - center)) < 0:
        Nv = -Nv
    F = grid_faces(V.shape[0], V.shape[1])
    F = orient_grid_faces(V.reshape(-1, 3), Nv.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, Nv.reshape(-1, 3), mat)


def mirror(md, R, side=1):
    """Espejo en dos tonos: tapa delantera color carroceria, carcasa trasera negra con el
    espejo, intermitente ambar en la tapa y brazo a la vela de la puerta."""
    s = side
    x_back = 1.064
    D, H = 0.108, 0.186
    y0, y1 = 1.002, MIRROR_HALF_W
    zc0 = 1.598
    nsec = 48
    npts = 96
    rings = []
    ts = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nsec))
    dims = []
    for t in ts:
        e = (1 - abs(2 * t - 1) ** 4) ** (1 / 4)
        e = max(e, 0.07)
        k = (0.70 + 0.30 * e) if t < 0.5 else e
        # la punta exterior baja un poco y se afina hacia atras (forma de gota)
        d = max(D * (0.84 + 0.16 * np.sin(np.pi * t)) * k, 0.012)
        h = max(H * (0.82 + 0.18 * np.sin(np.pi * t ** 0.8)) * k, 0.014)
        y = y0 + (y1 - y0) * t
        zc = zc0 + 0.012 * t - 0.010 * t ** 3
        Q = _mirror_section(d, h, n=npts)
        rings.append(np.stack([x_back + Q[:, 0], np.full(len(Q), s * y), zc + Q[:, 1]], -1))
        dims.append((t, y, zc, d, h))
    rings = np.array(rings)
    center = rings.reshape(-1, 3).mean(0)
    # division de tonos: la tapa es lo que queda delante del 38 % de la profundidad
    mid = rings[nsec // 2]
    front = (mid[:, 0] - x_back) > 0.38 * (mid[:, 0].max() - x_back)
    idx_f = np.nonzero(front)[0]
    # indices contiguos (el anillo es cerrado): rotar para que la franja delantera no se corte
    start = int(idx_f[np.argmax(np.diff(np.concatenate([idx_f, [idx_f[0] + npts]])) > 1)] + 1) % npts
    order = np.roll(np.arange(npts), -start)
    fr = front[order]
    n_back = int(np.sum(~fr))
    back_idx = order[:n_back + 1]
    front_idx = np.concatenate([order[n_back:], order[:1]])
    # carcasa trasera, tapas, vela y brazo en negro piano: en plastico texturado se leian grises
    # como arcilla y su borde claro se reflejaba en la puerta como una raya en forma de C
    loft_strip(md, rings, back_idx, R['black_gloss'], center)
    loft_strip(md, rings, front_idx, R['paint'], center)
    # tapas de los extremos (negras)
    for i, sgn in ((0, -1), (nsec - 1, 1)):
        ring = rings[i]
        cen = ring.mean(0)
        nrm = np.array([0, s * sgn * 1.0, 0])
        Vc = np.vstack([ring, cen[None]])
        Fc = [[j, (j + 1) % npts, npts] for j in range(npts)]
        Fc = orient_grid_faces(Vc, np.tile(nrm, (npts + 1, 1)), Fc)
        md.add(Vc, Fc, np.tile(nrm, (npts + 1, 1)), R['black_gloss'])
    # espejo sobre la espalda plana, con marco
    tg = 0.53
    _, yg, zg, dg, hg = min(dims, key=lambda q: abs(q[0] - tg))
    frm = (np.array([x_back, s * yg, zg]), np.array([0, s * 1.0, 0]), np.array([0, 0, 1.0]),
           np.array([-1.0, 0, 0]))
    slab(md, rounded_rect(0.196, 0.142, 0.030, n_corner=8), frm, -0.003, 0.0012, R['black_gloss'])
    slab(md, rounded_rect(0.186, 0.132, 0.026, n_corner=8), frm, 0.0010, 0.0024, R['chrome'])
    # intermitente ambar: franja en la tapa, hacia la punta y abajo
    tl = 0.74
    _, yl, zl, dl, hl = min(dims, key=lambda q: abs(q[0] - tl))
    lamp = rounded_rect(0.085, 0.011, 0.0050, n_corner=4)
    frl = (np.array([x_back + dl, s * yl, zl - 0.22 * hl]), np.array([0, s * 1.0, 0]),
           np.array([0, 0, 1.0]), np.array([1.0, 0, 0]))
    slab(md, lamp, frl, -0.008, 0.0012, R['amber'], bevel=0.0012)
    # vela (base triangular negra) sobre el marco de la puerta, siguiendo la inclinacion
    ev = normalize(np.array([0, s * GH_TILT, 1.0]))
    ez = normalize(np.array([0, s * 1.0, -GH_TILT * 1.0]))
    o = np.array([0, s * float(_gh_y(1.468)), 1.468])
    sail = np.array([(1.200, -0.004), (1.098, -0.004), (1.098, 0.098), (1.165, 0.122)])
    sail = round_polygon(sail, [0.008, 0.012, 0.018, 0.018], n_arc=6)
    slab(md, sail, (o, np.array([1.0, 0, 0]), ev, ez), -0.003, 0.016, R['black_gloss'], bevel=0.004)
    # brazo: de la vela a la carcasa (por debajo, como en los espejos de camioneta)
    arm = []
    for t in np.linspace(0, 1, 14):
        y = 0.955 + (y0 + 0.040 - 0.955) * t
        rr = rounded_rect(0.070 - 0.012 * t, 0.046 - 0.008 * t, 0.015, n_corner=5, n_side=40)
        arm.append(np.stack([1.140 - 0.020 * t + rr[:, 0], np.full(len(rr), s * y),
                             1.535 + 0.022 * t + rr[:, 1]], -1))
    loft_sections(md, arm, R['black_gloss'])


# ---------------------------------------------------------------------------
# manillas
# ---------------------------------------------------------------------------
def door_handles(md, R, Mc):
    for x in (0.335, -0.655):
        for s in (1, -1):
            z = 1.298
            v = Mc.v_at(x, 2, z, (2.0, 9.0))
            P = Mc.eval(np.array([x]), np.array([v]))[0]
            N = Mc.normal(np.array([x]), np.array([v]))[0]
            P = P * np.array([1, s, 1])
            N = normalize(N * np.array([1, s, 1]))
            ex = np.array([1.0, 0, 0])
            ez = normalize(np.cross(N, ex))
            if ez[2] < 0:
                ez = -ez
            ex = normalize(np.cross(ez, N))
            # cuenco (sombra) detras de la manilla
            bowl = rounded_rect(0.205, 0.072, 0.034, n_corner=8)
            slab(md, bowl, (P + 0.0004 * N, ex, ez, N), -0.002, 0.0006, R['black_gloss'])
            # manilla: arco suave que sale 22 mm al centro
            path = []
            for t in np.linspace(-1, 1, 30):
                bow = 0.022 * (1 - t ** 2) ** 0.6
                path.append(P + t * 0.118 * ex + (0.004 + bow) * N + 0.004 * ez)
            path = np.array(path)
            sec = rounded_rect(0.012, 0.038, 0.0055, n_corner=4)
            tube(md, path, np.tile(N, (len(path), 1)), sec, R['black'])


# ---------------------------------------------------------------------------
# pisaderas
# ---------------------------------------------------------------------------
def running_boards(md, R):
    x0, x1 = -1.105, 1.230
    xs = np.linspace(x1, x0, 80)
    prof = np.array([(0.900, 0.398), (0.905, 0.428), (1.040, 0.432), (1.058, 0.422), (1.062, 0.404),
                     (1.045, 0.392)])
    prof = resample_polyline(round_polygon(prof, [0.003, 0.004, 0.006, 0.006, 0.004, 0.003], n_arc=5),
                             90, closed=True)
    for s in (1, -1):
        rings = []
        for x in xs:
            rings.append(np.stack([np.full(len(prof), x), s * prof[:, 0], prof[:, 1]], -1))
        loft_sections(md, rings, R['alu'], cap0=False, cap1=False)
        # tapas de plastico en los extremos
        for xe, d in ((x1, 1), (x0, -1)):
            cap = round_polygon(np.array([(0.895, 0.392), (1.066, 0.392), (1.066, 0.436), (0.895, 0.436)]),
                                0.012, n_arc=6)
            fr = (np.array([xe, 0, 0]), np.array([0, s * 1.0, 0]), np.array([0, 0, 1.0]),
                  np.array([d * 1.0, 0, 0]))
            slab(md, cap, fr, -0.004, 0.030, R['black'], bevel=0.008, bevel_n=3)
        # tiras de goma en la pisada
        for yc in (0.935, 0.975, 1.015):
            strip = rounded_rect(x1 - x0 - 0.05, 0.014, 0.006, n_corner=3, center=((x0 + x1) / 2, s * yc))
            fr = (np.array([0, 0, 0.430]), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]))
            slab(md, strip, fr, -0.001, 0.004, R['black'], bevel=0.0015)
        # soportes al chasis
        for xb in (0.95, 0.05, -0.85):
            br = rounded_rect(0.06, 0.30, 0.01, n_corner=3)
            fr = (np.array([xb, s * 0.75, 0.415]), np.array([1.0, 0, 0]), np.array([0, s * 1.0, 0]),
                  np.array([0, 0, 1.0]))
            slab(md, br, fr, -0.020, 0.000, R['frame'])


# ---------------------------------------------------------------------------
# toma de aire detras de la rueda delantera
# ---------------------------------------------------------------------------
def fender_vents(md, R, Mf):
    loop_xz = round_polygon(np.array([(1.205, 0.745), (1.275, 0.760), (1.300, 0.985), (1.225, 0.985)]),
                            [0.010, 0.010, 0.012, 0.012], n_arc=6)
    loop_xz = resample_polyline(loop_xz, 160, closed=True)
    from body_front import V_SIDE

    def to_xv(L):
        return np.array([(x, Mf.v_at(x, 2, z, V_SIDE)) for x, z in L])

    L = to_xv(loop_xz)
    if poly_area(L) < 0:
        L = L[::-1]
    for s in (1, -1):
        def SN(x, v, off=0.0):
            P = Mf.eval(x, v)
            N = Mf.normal(x, v)
            P = P * np.array([1, s, 1])
            N = normalize(N * np.array([1, s, 1]))
            return P + off * N, N
        surface_region(lambda x, v: SN(x, v, 0.0008), L, (), md, R['black_gloss'], spacing=(0.004, 0.02),
                       margin=0.45)
        # lamas
        for k in range(5):
            z = 0.790 + k * 0.042
            x = 1.215 + 0.012 + 0.0005 * (z - 0.79) * 100
            xa, xb = 1.222 + 0.03 * (z - 0.745) / 0.24, 1.283 + 0.07 * (z - 0.745) / 0.24
            pts = []
            for xx in np.linspace(xa, xb, 12):
                v = Mf.v_at(xx, 2, z, V_SIDE)
                P, N = SN(np.array([xx]), np.array([v]), 0.0)
                pts.append((P[0], N[0]))
            path = np.array([p for p, n in pts])
            nn = np.array([n for p, n in pts])
            sec = np.array([(0.0, -0.003), (0.010, -0.002), (0.012, 0.004), (0.0, 0.004)])
            tube(md, path + 0.0005 * nn, nn, sec, R['black'])


# ---------------------------------------------------------------------------
# plumillas
# ---------------------------------------------------------------------------
def wipers(md, R):
    for (u0, u1, piv) in ((-0.80, -0.08, -0.30), (0.04, 0.72, 0.42)):
        us = np.linspace(u0, u1, 50)
        P = bc.windshield_point(us, np.full(len(us), 0.055))
        P2 = bc.windshield_point(us, np.full(len(us), 0.065))
        nrm = normalize(np.cross(np.gradient(P, axis=0), P2 - P))
        if nrm[len(us) // 2, 2] < 0:
            nrm = -nrm
        blade = rounded_rect(0.016, 0.010, 0.004, n_corner=3)
        tube(md, P + 0.008 * nrm, nrm, blade, R['black'])
        # brazo: del pivote (bajo la base del vidrio) al centro de la plumilla
        pv = bc.windshield_point(np.array([piv]), np.array([-0.02]))[0]
        mid = P[len(P) // 2]
        n0 = nrm[len(P) // 2]
        path = np.array([pv + 0.010 * n0 + (mid + 0.020 * n0 - pv - 0.010 * n0) * t for t in np.linspace(0, 1, 20)])
        arm = rounded_rect(0.010, 0.014, 0.003, n_corner=3)
        tube(md, path, np.tile(n0, (len(path), 1)), arm, R['black'])
        revolve_local(md, [(0.0, 0.012), (0.014, 0.010), (0.016, 0.0)], pv, n0, R['black'], n=24)
