"""body_bed.py - caja (costados con salpicadera, tapa de baranda, interior) y porton."""
import numpy as np
from geo import (Section, Master, MeshData, Curve1, ramp, normalize, side_panel, grid_with_rolls,
                 roll_profile, xz_to_xv, grid_faces, orient_grid_faces, grid_normals, resample_polyline,
                 round_polygon, blend_profiles, sstep)
from dims import *
from body_front import arch_curve

Z_BED_BOT = 0.665
X_BED_REAR = X_TAILGATE + 0.008   # borde trasero del costado (antes del pilar de la luz)


def bed_zshelf(x):
    return 1.125 + 0.006 * ramp(x, -2.3, -3.0)


def bed_bulge(x):
    return 0.010 + 0.029 * ramp(x, X_BED_FRONT, X_BED_FRONT - 0.26) * (1 - 0.50 * ramp(x, -2.45, -2.98))


def bed_section(x):
    zs, b = float(bed_zshelf(x)), float(bed_bulge(x))
    ysh = 0.990
    yup = ysh + 0.038
    yfl = yup + (b - 0.010) + 0.003
    shelf_dz = 0.014 + 0.32 * b
    P = [(yfl - 0.060, 0.585),
         (yfl, 0.730),
         (yfl - 0.003, zs),
         (yup, zs + shelf_dz),
         (ysh, Z_RAIL - 0.004),
         (0.842, Z_RAIL),
         (0.832, Z_RAIL - 0.040)]
    sags = [-0.010, -0.008, -0.0015, -0.0045, -0.003, 0.0]
    shelf = np.hypot(b - 0.010, shelf_dz)
    radii = [0, 0.050, min(0.0055, 0.28 * shelf), min(0.011, 0.30 * shelf), 0.012, 0.008, 0]
    return Section(np.array(P), sags, radii)


BED_COUNTS = [8, 10, 30, 8, 8, 8, 24, 12, 16, 8, 6]
V_BED_TOP = 11.0
V_BED_SIDE = (0.0, 7.0)


def bed_master(dst=0.006):
    to3d = lambda x, P: np.stack([np.full(len(P), x), P[:, 0], P[:, 1]], -1)
    return Master(X_TAILGATE - 0.03, X_BED_FRONT + 0.03, dst, bed_section, BED_COUNTS, to3d,
                  outward=(0, 1, 0))


def bed_side(md, M, mat_paint):
    A = arch_curve(XR, z0=Z_BED_BOT)          # de adelante hacia atras
    seg_f = np.linspace([X_BED_FRONT, Z_BED_BOT], A[0], 12)[:-1]
    seg_r = np.linspace(A[-1], [X_BED_REAR, Z_BED_BOT], 40)[1:]
    bottom_xz = np.vstack([seg_f, A, seg_r])
    bottom = xz_to_xv(M, bottom_xz, V_BED_SIDE)
    z_hi = Z_RAIL - 0.035
    zz = np.linspace(Z_BED_BOT, z_hi, 40)
    rear_side = xz_to_xv(M, np.stack([np.full(40, X_BED_REAR), zz], -1), V_BED_SIDE)
    vv = np.linspace(rear_side[-1, 1], V_BED_TOP, 30)[1:]
    rear = np.vstack([rear_side[1:], np.stack([np.full(len(vv), X_BED_REAR), vv], -1)])
    xt = np.linspace(X_BED_REAR, X_BED_FRONT, 200)[1:-1]
    top = np.stack([xt, np.full(len(xt), V_BED_TOP)], -1)
    vv = np.linspace(V_BED_TOP, rear_side[-1, 1], 30)
    front_top = np.stack([np.full(len(vv), X_BED_FRONT), vv], -1)
    front_side = xz_to_xv(M, np.stack([np.full(40, X_BED_FRONT), zz[::-1]], -1), V_BED_SIDE)[1:-1]
    front = np.vstack([front_top, front_side])
    loop = np.vstack([bottom, rear, top, front])
    c0 = 0
    c1 = len(bottom) - 1
    c2 = c1 + len(rear)
    c3 = c2 + len(top) + 1
    d = GAP / 2 + ROLL_R
    ins = np.full(len(loop), d)
    ins[c1:c2 + 1] = 0.0           # atras no hay junta: se enrolla grande hacia el pilar trasero
    ins[c3:] = d
    P, N, XV = side_panel(M, loop, [c0, c1, c2, c3], na=280, n_morph=16, inset=ins)
    big = roll_profile(0.022, 90, 0.050, 8)
    small = roll_profile(0.003, 90, 0.004, 8)

    def rear_roll(pts, nrm):
        # grande en el costado; chico en la tapa de baranda (sus esquinas tienen radios de 8-12 mm
        # y un rollo mas grande se doblaria sobre si mismo)
        w = sstep(np.clip((pts[:, 2] - 1.385) / 0.040, 0, 1))
        return blend_profiles(big, small, w)
    rolls = {
        'b0': roll_profile(0.004, 105, 0.045, 6),
        'a0': roll_profile(0.010, 90, 0.030, 6),          # adelante: hacia la cabina
        'a1': rear_roll,                                   # atras: esquina hacia el pilar de la luz
        'b1': None,                                        # pie del labio interior (oculto)
    }
    grid_with_rolls(P, N, rolls, md, mat_paint)
    return P, N, XV


def box(md, c, s, mat, r=0.0):
    """Caja simple (centro, tamano)."""
    c = np.asarray(c, float)
    s = np.asarray(s, float) / 2
    V = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * s + c
    F = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    md.add(V, F, None, mat)


def quad_grid(md, P, mat, flip=False, N=None):
    na, nb = P.shape[:2]
    if N is None:
        N = grid_normals(P, flip=flip)
    F = grid_faces(na, nb)
    F = orient_grid_faces(P.reshape(-1, 3), N.reshape(-1, 3), F)
    md.add(P.reshape(-1, 3), F, N.reshape(-1, 3), mat)


def bed_inner(md, mat_liner):
    """Interior de la caja con revestimiento rociado: piso con nervios, paredes, pasos de rueda."""
    yi = 0.828           # pared interior (ancho interior maximo 1656 mm)
    x0, x1 = X_TAILGATE + 0.075, X_BED_FRONT - 0.045
    zf = Z_LOAD
    # piso con nervios longitudinales (seccion en y)
    ys = np.linspace(-yi, yi, 400)
    rib = np.zeros_like(ys)
    pitch = 0.118
    for k in range(-7, 8):
        yc = k * pitch
        rib += 0.012 * np.clip(1 - np.abs(ys - yc) / 0.030, 0, 1) ** 0.6 * (np.abs(ys - yc) < 0.03)
    xs = np.linspace(x0, x1, 60)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    Z = zf + rib[None, :].repeat(len(xs), 0)
    quad_grid(md, np.stack([X, Y, Z], -1), mat_liner)
    # paredes laterales interiores
    for sgn in (1, -1):
        zs = np.linspace(zf, Z_RAIL - 0.040, 30)
        X, Zg = np.meshgrid(xs, zs, indexing='ij')
        Y = np.full_like(X, sgn * yi) + sgn * 0.004 * np.sin(np.pi * (Zg - zf) / (Z_RAIL - zf))
        quad_grid(md, np.stack([X, Y, Zg], -1), mat_liner)
        # paso de rueda (caja redondeada)
        wx = np.linspace(XR - 0.50, XR + 0.50, 50)
        wz = np.linspace(zf, zf + 0.285, 14)
        WX, WZ = np.meshgrid(wx, wz, indexing='ij')
        top = zf + 0.285
        ytub = sgn * (0.6425 + 0.0 * WX)
        # cara interior vertical
        quad_grid(md, np.stack([WX, ytub, WZ], -1), mat_liner)
        # tapa superior
        wy = np.linspace(0.6425, yi, 10) * sgn
        WX2, WY2 = np.meshgrid(wx, wy, indexing='ij')
        quad_grid(md, np.stack([WX2, WY2, np.full_like(WX2, top)], -1), mat_liner)
        # extremos
        for xe in (XR - 0.50, XR + 0.50):
            YY, ZZ = np.meshgrid(wy, wz, indexing='ij')
            quad_grid(md, np.stack([np.full_like(YY, xe), YY, ZZ], -1), mat_liner)
    # pared delantera
    ys2 = np.linspace(-yi, yi, 80)
    zs = np.linspace(zf, Z_RAIL - 0.030, 30)
    Y, Zg = np.meshgrid(ys2, zs, indexing='ij')
    quad_grid(md, np.stack([np.full_like(Y, x1), Y, Zg], -1), mat_liner)
    # tapa superior de la pared delantera
    xs3 = np.linspace(x1, X_BED_FRONT + 0.004, 6)
    X3, Y3 = np.meshgrid(xs3, ys2, indexing='ij')
    quad_grid(md, np.stack([X3, Y3, np.full_like(X3, Z_RAIL - 0.004)], -1), mat_liner)


def tailgate_section(y):
    """Seccion vertical (x, z) del porton a la altura lateral y."""
    cr = -0.010 * (1 - (y / 0.80) ** 2)          # corona: el centro sale 10 mm
    xo = X_TAILGATE + cr
    P = [(xo + 0.045, Z_BED_BOT + 0.010),
         (xo, Z_BED_BOT + 0.070),
         (xo - 0.010, 1.080),
         (xo - 0.002, 1.395),
         (xo + 0.004, 1.432),
         (xo + 0.060, Z_RAIL)]
    sags = [0.004, -0.004, 0.003, 0.0, -0.002]
    radii = [0, 0.030, 0.008, 0.010, 0.010, 0]
    return Section(np.array(P), sags, radii)


def tailgate(md, mat_paint):
    to3d = lambda y, P: np.stack([P[:, 0], np.full(len(P), y), P[:, 1]], -1)
    counts = [6, 10, 30, 8, 30, 8, 6, 8, 8]
    M = Master(-0.80, 0.80, 0.006, tailgate_section, counts, to3d, outward=(-1, 0, 0))
    yl = 0.792 - GAP / 2 - ROLL_R
    n = 230
    v0, v1 = 0.15, 9.0
    vv = M.v[(M.v > v0) & (M.v < v1)]
    lv = np.concatenate([[v0], vv, [v1]])
    ys = np.linspace(-yl, yl, n)
    XV = np.stack(np.meshgrid(ys, lv, indexing='ij'), -1)
    P = M.eval(XV[..., 0], XV[..., 1])
    N = M.normal(XV[..., 0], XV[..., 1])
    roll = roll_profile(ROLL_R, 100, 0.016, 5)
    grid_with_rolls(P, N, {'b0': roll, 'b1': roll_profile(0.003, 95, 0.03, 5), 'a0': roll, 'a1': roll},
                    md, mat_paint)
    return M
