"""flares.py - extensiones de guardabarros (diseno propio): plastico negro texturado sobre
los cuatro arcos. Siguen la superficie de la carroceria, tienen un escalon en el borde
exterior, un labio que envuelve el canto del arco y pernos hexagonales a la vista."""
import numpy as np
from dims import *
from geo import (MeshData, normalize, grid_with_rolls, roll_profile, resample_polyline, arclen,
                 grid_normals, sstep)
import body_front as bf
import body_bed as bb
from body_bed import X_BED_REAR, Z_BED_BOT

W_FLARE = 0.072      # ancho visto de costado
H_LIP = 0.024        # cuanto sale sobre la carroceria junto al arco
H_EDGE = 0.003       # en el borde exterior (se mete 1-2 mm en la pintura con su rollo)


def _arch(kind):
    if kind == 'front':
        A = bf.arch_curve(XF)
        z_end_f, z_end_r = 0.872, 0.560
    else:
        A = bb.arch_curve(XR, z0=Z_BED_BOT)
        z_end_f, z_end_r = 0.676, 0.676
    # recortar por altura en cada extremo (el arco va de adelante hacia atras)
    top = int(np.argmax(A[:, 1]))
    f = A[:top + 1]
    r = A[top:]
    i0 = int(np.argmax(f[:, 1] >= z_end_f))
    i1 = len(r) - 1 - int(np.argmax(r[::-1, 1] >= z_end_r))
    A = np.vstack([f[i0:], r[1:i1 + 1]])
    return resample_polyline(A, 170)


def _h(d):
    """Altura del perfil sobre la carroceria segun la distancia d al canto del arco."""
    t = np.clip(d / W_FLARE, 0, 1)
    step = sstep(np.clip((W_FLARE - d) / 0.013, 0, 1))          # escalon del borde exterior
    return H_EDGE + (0.010 - H_EDGE) * step + (H_LIP - 0.010) * (1 - t) ** 1.25


def flare_surface(kind, side=1):
    M = bf.fender_master() if kind == 'front' else bb.bed_master()
    vr = bf.V_SIDE if kind == 'front' else bb.V_BED_SIDE
    A = _arch(kind)
    t = normalize(np.gradient(A, axis=0))
    n2 = np.stack([t[:, 1], -t[:, 0]], -1)            # hacia afuera del arco (lejos de la rueda)
    ds = np.concatenate([[-0.007, -0.004, -0.0015], np.linspace(0.0015, W_FLARE, 15)])
    na, nb = len(A), len(ds)
    P = np.zeros((na, nb, 3))
    NB = np.zeros((na, nb, 3))
    for j, d in enumerate(ds):
        XZ = A + d * n2
        v = np.array([M.v_at(x, 2, z, vr) for x, z in XZ])
        Pb = M.eval(XZ[:, 0], v)
        Nb = M.normal(XZ[:, 0], v)
        P[:, j] = Pb + float(_h(max(d, 0.0))) * Nb
        NB[:, j] = Nb
    N = grid_normals(P)
    if np.sum(N * NB) < 0:
        N = -N
    if side < 0:
        P = P * np.array([1, -1, 1])
        N = N * np.array([1, -1, 1])
    return P, N, A, n2, ds


def hex_bolt(md, P, N, mat, af=0.013, h=0.0055, washer=0.0105):
    """Perno hexagonal con golilla, perpendicular a la superficie (P, N)."""
    from details_front import slab, revolve_local
    N = normalize(N)
    e1 = normalize(np.cross(N, [0, 0, 1.0]) if abs(N[2]) < 0.9 else np.cross(N, [1.0, 0, 0]))
    e2 = np.cross(N, e1)
    revolve_local(md, [(0.0, 0.0016), (washer - 0.0006, 0.0016), (washer, 0.0010), (washer, -0.0010)],
                  P, N, mat, n=20)
    rc = af / np.sqrt(3)
    ang = np.radians(30 + 60 * np.arange(6))
    hexp = np.stack([rc * np.cos(ang), rc * np.sin(ang)], -1)
    slab(md, hexp, (P, e1, e2, N), 0.0012, 0.0012 + h, mat, bevel=0.0007, bevel_n=2)


def flare(md, R, kind, side=1, n_bolts=7):
    P, N, A, n2, ds = flare_surface(kind, side)
    rolls = {'b0': roll_profile(0.0065, 100, 0.036, 7),      # labio que envuelve el canto del arco
             'b1': roll_profile(0.0015, 90, 0.0045, 3),
             'a0': roll_profile(0.004, 95, 0.016, 4),
             'a1': roll_profile(0.004, 95, 0.016, 4)}
    grid_with_rolls(P, N, rolls, md, R['black'])
    # pernos sobre el escalon, repartidos por longitud de arco
    s = arclen(A)
    jb = int(np.argmin(np.abs(ds - (W_FLARE - 0.024))))
    for sb in np.linspace(0.06, s[-1] - 0.06, n_bolts):
        i = int(np.argmin(np.abs(s - sb)))
        hex_bolt(md, P[i, jb] - 0.0004 * N[i, jb], N[i, jb], R['bolt_dark'])
    return P


def all_flares(md, R):
    for s in (1, -1):
        flare(md, R, 'front', s, n_bolts=7)
        flare(md, R, 'rear', s, n_bolts=7)
