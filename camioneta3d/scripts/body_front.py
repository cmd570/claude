"""body_front.py - guardabarros delanteros, capot y frontal (diseno propio)."""
import numpy as np
from geo import (Section, Master, MeshData, Curve1, ramp, sstep, normalize, side_panel,
                 grid_with_rolls, roll_profile, xz_to_xv, resample_polyline, arclen,
                 blend_profiles)
from dims import *

# ---------------------------------------------------------------------------
# lineas maestras (vista lateral y planta) del frente
# ---------------------------------------------------------------------------
_z_hood_base = Curve1([1.10, 1.60, 2.10, 2.50, 2.82], [1.452, 1.442, 1.425, 1.406, 1.390])
# nariz del capot: desde HOOD_X0 la superficie cae cada vez mas hacia adelante, una curva que mira
# hacia abajo y entra en la cara (con el capot plano hasta el canto, el frente se leia como una caja).
# El hombro de los guardabarros usa la misma linea, asi que tambien baja en la esquina.
# potencia 3: la caida se concentra en el ultimo tramo y el canto entra a la cara mirando ~28 grados
# hacia abajo (con 2,3 eran ~20 y la curva se leia poco); al centro la nariz queda a la misma altura
HOOD_X0, HOOD_X1, HOOD_DROP, HOOD_P = 2.05, 2.80, 0.205, 3.0


def z_hood(x):
    x = np.asarray(x, float)
    t = np.clip((x - HOOD_X0) / (HOOD_X1 - HOOD_X0), 0, None)
    return _z_hood_base(x) - HOOD_DROP * t ** HOOD_P

y_shoulder = Curve1([1.10, 1.60, 2.20, 2.45, 2.84], [0.990, 0.997, 1.000, 0.990, 0.990])
X_HL_TOP = 2.537     # junta fascia / guardabarros (arriba, aprox.; la exacta sale de face.py)
X_HL_BOT = 2.582     # (abajo)
Z_HL_BOT = 0.905     # base del faro
Z_BUMPER_CAP = 0.842 # canto inferior del guardabarros sobre el parachoques


def z_shelf(x):
    return 1.126 - 0.020 * ramp(x, 1.4, 2.7)


def bulge(x):
    """Cuanto sale la salpicadera sobre el costado (m)."""
    # la salpicadera crece suave desde la puerta hasta el eje (con una transicion corta el reflejo
    # se doblaba en "V" junto a la puerta, como una abolladura)
    return 0.010 + 0.029 * ramp(x, 1.17, 1.85) * (1 - 0.86 * ramp(x, 2.20, 2.47))


Y_CREASE_OUT = 0.038   # el canto del hombro sale 38 mm sobre la linea superior (cara alta inclinada ~7 grados)


def y_seam(x):
    return y_shoulder(x) - 0.205


def fender_section(x):
    zh, ysh, zs, b = float(z_hood(x)), float(y_shoulder(x)), float(z_shelf(x)), float(bulge(x))
    yup = ysh + Y_CREASE_OUT
    yfl = yup + (b - 0.010) + 0.003
    shelf_dz = 0.014 + 0.32 * b
    # pasado x ~2,78 (oculto: ahi manda la fascia) la nariz del capot bajaria hasta la repisa y no
    # caben los empalmes del hombro: se limita la caida
    zh = max(zh, zs + shelf_dz + 0.075)
    P = [(yfl - 0.060, 0.470),
         (yfl, 0.650),
         (yfl - 0.003, zs),
         (yup, zs + shelf_dz),
         (ysh, zh),
         (y_seam(x), zh + 0.009)]
    sags = [-0.010, -0.008, -0.0015, -0.0045, -0.004]
    shelf = np.hypot(b - 0.010, shelf_dz)
    # canto de abajo de la repisa blando (hasta 12 mm, minimo suave sin quiebre): con 5,5 mm se
    # dibujaba una segunda linea dura y la repisa se leia como un huso hundido (abolladura)
    smin = lambda a, c: (a ** -4 + c ** -4) ** -0.25
    # hombro: canto vivo a lo largo del costado que se redondea hacia adelante (de frente, las
    # esquinas de arriba del frente quedan redondas en vez de en angulo recto)
    r_sh = 0.0135 + (0.075 - 0.0135) * float(sstep((x - 2.12) / 0.50))
    radii = [0, 0.060, smin(0.012, 0.45 * shelf), min(0.011, 0.30 * shelf), r_sh, 0]
    return Section(np.array(P), sags, radii)


FENDER_COUNTS = [8, 10, 30, 8, 8, 8, 24, 12, 14]
V_SEAM = 9.0
V_SIDE = (0.0, 7.0)  # piezas del costado (z creciente)


def fender_master(dst=0.006):
    to3d = lambda x, P: np.stack([np.full(len(P), x), P[:, 0], P[:, 1]], -1)
    return Master(1.08, 2.84, dst, fender_section, FENDER_COUNTS, to3d, outward=(0, 1, 0))


# ---------------------------------------------------------------------------
# arcos de rueda (vista lateral)
# ---------------------------------------------------------------------------
def arch_curve(xc, n=220, z0=0.548, top=ARCH_TOP, half=ARCH_HALF, p=3.1, shear=0.14):
    """Arco cuadrado propio: superelipse con los costados inclinados.
    De adelante (x mayor) hacia atras."""
    th = np.linspace(0, np.pi, n)
    c, s = np.cos(th), np.sin(th)
    ex = 2.0 / p
    cx = np.sign(c) * np.abs(c) ** ex
    sz = np.abs(s) ** ex
    x = xc + half * cx * (1 - shear * sz)
    z = z0 + (top - z0) * sz
    return np.stack([x, z], -1)


def fender_outline(M, xc=XF):
    """Lazo (x,v) del guardabarros izquierdo y sus 4 esquinas.
    El borde delantero sale de face.py: junta vertical con la fascia en el costado y,
    arriba, el canto que pasa sobre el faro siguiendo la esquina hasta la junta del capot."""
    import face
    Fc = face.get()
    x_cap = float(Fc.x_hl(Z_BUMPER_CAP))
    A = arch_curve(xc)
    i0 = np.argmax(A[:, 1] >= Z_BUMPER_CAP)
    arch = A[i0:]
    t = (Z_BUMPER_CAP - A[i0 - 1, 1]) / (A[i0, 1] - A[i0 - 1, 1])
    p0 = A[i0 - 1] + t * (A[i0] - A[i0 - 1])
    arch = np.vstack([p0, arch])
    front_bot = np.array([[x_cap, Z_BUMPER_CAP]])
    seg_cap = np.linspace(front_bot[0], p0, 16)[:-1]
    rear_bot = np.array([X_DOOR_F, Z_DOOR_BOT])
    seg_rear = np.linspace(arch[-1], rear_bot, 10)[1:]
    bottom_xz = np.vstack([seg_cap, arch, seg_rear])
    bottom = xz_to_xv(M, bottom_xz, V_SIDE)
    # lado trasero: junta de puerta (sube y se inclina un poco hacia adelante)
    zr = np.linspace(Z_DOOR_BOT, float(z_hood(X_DOOR_F)) - 0.035, 40)
    xr = X_DOOR_F + 0.020 * (zr - Z_DOOR_BOT) / (zr[-1] - Z_DOOR_BOT)
    rear_side = xz_to_xv(M, np.stack([xr, zr], -1), V_SIDE)
    v_hi = rear_side[-1, 1]
    vv = np.linspace(v_hi, V_SEAM, 16)[1:]
    rear_top = np.stack([np.full(len(vv), xr[-1]), vv], -1)
    rear = np.vstack([rear_side[1:], rear_top])
    front = Fc.fender_front_xv(Z_BUMPER_CAP)      # desde la junta del capot hacia abajo
    xt = np.linspace(xr[-1], front[0, 0], 70)[1:-1]
    top = np.stack([xt, np.full(len(xt), V_SEAM)], -1)
    front = front[:-1]                             # el ultimo punto es el inicio de 'bottom'
    loop = np.vstack([bottom, rear, top, front])
    c0 = 0
    c1 = len(bottom) - 1
    c2 = c1 + len(rear)
    c3 = len(bottom) + len(rear) + len(top)
    return loop, [c0, c1, c2, c3]


def fender(md, M, mat_paint, mat_inner):
    loop, corners = fender_outline(M)
    d = GAP / 2 + ROLL_R
    P, N, XV = side_panel(M, loop, corners, na=240, n_morph=16, inset=d)
    import face
    small, nose = face.nose_profiles()

    def front_roll(pts, nrm):
        # canto delantero: chico en la junta lateral, nariz redondeada sobre el faro
        w = np.clip((nrm[:, 2] - 0.35) / 0.45, 0, 1)
        w = w * w * (3 - 2 * w)
        return blend_profiles(small, nose, w)
    rolls = {
        'b0': roll_profile(0.004, 105, 0.045, 6),   # labio del arco: profundo
        'a0': front_roll,
        'a1': roll_profile(ROLL_R, 100, 0.014, 5),
        'b1': roll_profile(ROLL_R, 100, 0.014, 5),
    }
    grid_with_rolls(P, N, rolls, md, mat=mat_paint, mat_roll=mat_paint)
    return P, N, XV


# ---------------------------------------------------------------------------
# capot con domo central
# ---------------------------------------------------------------------------
X_HOOD_REAR = 1.238
def x_hood_front(y):
    import face
    return face.get().hood_front_x(y)


def hood_section(x):
    zh = float(z_hood(x))
    ze = zh + 0.009
    ys = float(y_seam(x))
    hd = 0.010 + 0.040 * float(ramp(x, 2.70, 1.40))      # altura del domo
    yb, yt = 0.405, 0.352
    zb = ze + 0.010
    P = [(ys, ze), (yb, zb), (yt, zb + hd), (-yt, zb + hd), (-yb, zb), (-ys, ze)]
    sags = [-0.008, -0.002, -0.009, -0.002, -0.008]
    radii = [0, 0.032, 0.010, 0.010, 0.032, 0]
    return Section(np.array(P), sags, radii)


HOOD_COUNTS = [30, 10, 10, 8, 56, 8, 10, 10, 30]


def hood_master(dst=0.008):
    to3d = lambda x, P: np.stack([np.full(len(P), x), P[:, 0], P[:, 1]], -1)
    return Master(1.15, 2.80, dst, hood_section, HOOD_COUNTS, to3d, outward=(0, 0, 1))


def hood(md, M, mat_paint):
    d = GAP / 2 + ROLL_R
    v0, v1 = 0.0, 9.0
    n = 120
    vv = np.linspace(v0, v1, n)
    P0 = M.eval(np.full(n, 2.70), vv)
    xf = x_hood_front(P0[:, 1])
    na = 200
    bottom = np.stack([np.linspace(xf[0], X_HOOD_REAR, na), np.full(na, v0)], -1)
    rear = np.stack([np.full(n, X_HOOD_REAR), vv], -1)[1:]
    top = np.stack([np.linspace(X_HOOD_REAR, xf[-1], na), np.full(na, v1)], -1)[1:-1]
    front = np.stack([xf, vv], -1)[::-1][:-1]
    loop = np.vstack([bottom, rear, top, front])
    c = [0, na - 1, na - 1 + len(rear), na - 1 + len(rear) + len(top) + 1]
    P, N, XV = side_panel(M, loop, c, na=210, n_morph=0, inset=d)
    roll = roll_profile(ROLL_R, 100, 0.014, 5)
    import face
    small, big = face.nose_profiles()

    def nose(pts, nrm):
        # nariz redonda al centro que se afina en las esquinas hasta el doblez de los costados:
        # asi las dos esquinas quedan iguales y no invaden la junta con el guardabarros
        s = arclen(pts)
        w = sstep(np.clip(np.minimum(s, s[-1] - s) / 0.070, 0, 1))
        return blend_profiles(small, big, w)
    grid_with_rolls(P, N, {'b0': roll, 'b1': roll, 'a0': nose, 'a1': roll_profile(0.003, 90, 0.02, 4)},
                    md, mat_paint)
    return P, N, XV
