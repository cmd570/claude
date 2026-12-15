"""details_front.py - detalles del frente (diseno propio, sin piezas ni marcas de terceros):
interior de los faros (dos proyectores, guia de luz diurna en "C" abierta hacia afuera,
intermitente ambar en la esquina), parrilla de panal con letras, tres luces de galibo
ambar, neblineros, ganchos de arrastre naranjos, patente y pernos del cubrecarter."""
import numpy as np
from dims import *
from geo import (MeshData, normalize, sstep, round_polygon, resample_polyline, rounded_rect,
                 grid_faces, orient_grid_faces, grid_normals, lathe, sweep, frames_along,
                 poly_area, arclen, surface_region, PolyTest)
import face as fc


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------
def basis(axis, ref=(0, 0, 1.0)):
    axis = normalize(np.asarray(axis, float))
    ref = np.asarray(ref, float)
    if abs(np.dot(ref, axis)) > 0.95:
        ref = np.array([0, 1.0, 0])
    e1 = normalize(ref - axis * np.dot(ref, axis))
    e2 = np.cross(axis, e1)
    return e1, axis, e2


def revolve_local(md, prof_rh, center, axis, mat, n=48, rad=None, ref=(0, 0, 1.0), n_res=None,
                  flip=False):
    """Gira un perfil (radio, altura sobre el eje) alrededor de `axis` por `center`.
    La cara visible queda a la izquierda del perfil en el plano (r, h)."""
    P = np.asarray(prof_rh, float)
    if rad is not None:
        P = round_polygon(P, rad, n_arc=5, closed=False)
    if n_res:
        P = resample_polyline(P, n_res)
    e1, ax, e2 = basis(axis, ref)
    V = lathe(P, n, axis='y')
    W = np.asarray(center, float) + V[..., 0:1] * e1 + V[..., 1:2] * ax + V[..., 2:3] * e2
    # normal analitica: (-dh, dr) en el plano (radial, axial)
    d = np.gradient(P, axis=0)
    nr, nh = -d[:, 1], d[:, 0]
    if flip:
        nr, nh = -nr, -nh
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    radial = np.cos(ang)[:, None, None] * e1 + np.sin(ang)[:, None, None] * e2
    Nw = normalize(nr[None, :, None] * radial + nh[None, :, None] * ax)
    F = grid_faces(W.shape[0], W.shape[1], closed_a=True)
    F = orient_grid_faces(W.reshape(-1, 3), Nw.reshape(-1, 3), F)
    md.add(W.reshape(-1, 3), F, Nw.reshape(-1, 3), mat)
    return W


def tube(md, path, up, prof2d, mat, closed_path=False, caps=True):
    """Barrido de una seccion 2D cerrada (k,2) a lo largo de path (n,3);
    el primer eje de la seccion sigue `up` (vector o (n,3))."""
    path = np.asarray(path, float)
    T, Nn, B = frames_along(path, up, closed_path)
    V = sweep(path, prof2d, frames=(T, Nn, B))
    Nv = grid_normals(V, closed_a=closed_path, closed_b=True)
    c = path[:, None, :]
    if np.sum(Nv * (V - c)) < 0:
        Nv = -Nv
    F = grid_faces(V.shape[0], V.shape[1], closed_a=closed_path, closed_b=True)
    F = orient_grid_faces(V.reshape(-1, 3), Nv.reshape(-1, 3), F)
    md.add(V.reshape(-1, 3), F, Nv.reshape(-1, 3), mat)
    if caps and not closed_path:
        for k, sgn in ((0, -1.0), (len(path) - 1, 1.0)):
            ring = V[k]
            nrm = T[k] * sgn
            Vc = np.vstack([ring, path[k][None]])
            m = len(ring)
            Fc = [[i, (i + 1) % m, m] for i in range(m)]
            Fc = orient_grid_faces(Vc, np.tile(nrm, (m + 1, 1)), Fc)
            md.add(Vc, Fc, np.tile(nrm, (m + 1, 1)), mat)
    return V


def slab(md, poly2d, frame, z0, z1, mat, bevel=0.0, bevel_n=2):
    """Placa: poligono 2D (u,v) extruido de z0 a z1 en el marco (o, eu, ev, ez), con bisel."""
    import triangle as tr
    o, eu, ev, ez = [np.asarray(a, float) for a in frame]
    P = np.asarray(poly2d, float)
    if poly_area(P) < 0:
        P = P[::-1]
    k = len(P)
    tt = normalize(np.roll(P, -1, 0) - np.roll(P, 1, 0))
    no = np.stack([tt[:, 1], -tt[:, 0]], -1)

    def at(Q, z):
        return o + Q[:, 0:1] * eu + Q[:, 1:2] * ev + z * ez

    rings, nrms = [], []
    if bevel > 0:
        for i in range(bevel_n + 1):           # bisel de abajo
            a = np.pi / 2 * i / bevel_n
            rings.append(at(P - bevel * (1 - np.sin(a)) * no, z0 + bevel * (1 - np.cos(a))))
        for i in range(bevel_n + 1):           # bisel de arriba
            a = np.pi / 2 * i / bevel_n
            rings.append(at(P - bevel * (1 - np.cos(a)) * no, z1 - bevel * (1 - np.sin(a))))
    else:
        rings = [at(P, z0), at(P, z1)]
    V = np.vstack(rings)
    F = []
    for a in range(len(rings) - 1):
        for i in range(k):
            i2 = (i + 1) % k
            F.append([a * k + i, a * k + i2, (a + 1) * k + i2, (a + 1) * k + i])
    d = {'vertices': P, 'segments': np.array([(i, (i + 1) % k) for i in range(k)])}
    r = tr.triangulate(d, 'pQ')
    T = r['triangles']
    top0 = (len(rings) - 1) * k
    if len(r['vertices']) == k:
        for a, b, c in T:
            F.append([a, c, b])
            F.append([top0 + a, top0 + b, top0 + c])
    # orientar hacia afuera del centro
    cen = V.mean(0)
    Fo = []
    for f in F:
        p = V[f]
        g = np.cross(p[1] - p[0], p[2] - p[0])
        Fo.append(list(f) if np.dot(g, p.mean(0) - cen) >= 0 else list(f)[::-1])
    md.add(V, Fo, None, mat)
    return V


def face_frame(u, z, depth=0.0):
    """Punto, normal y ejes (eu hacia +u, ez hacia arriba) sobre la fascia."""
    F = fc.get()
    P, N = F.SN(np.array([u]), np.array([z]))
    P, N = P[0], N[0]
    Pu, _ = F.SN(np.array([u + 1e-3]), np.array([z]))
    eu = normalize(Pu[0] - P)
    ez = normalize(np.cross(N, eu))
    if ez[2] < 0:
        ez = -ez
    eu = normalize(np.cross(ez, N))
    return P - depth * N, N, eu, ez


# ---------------------------------------------------------------------------
# faros
# ---------------------------------------------------------------------------
EYE_IRIS = (0.825, 1.206 + fc.EYE_DZ)  # centro del iris (proyector) en (u, z), lado izquierdo
R_IRIS = 0.064                # radio exterior del aro del iris (los parpados lo tapan un poco)


def _lid_band(curve, t0, t1, d0, d1, side, n=120):
    """Franja (u, z) a lo largo de un parpado: entre los retiros d0 y d1 hacia el centro del ojo."""
    from geo import offset_polyline2d
    L = fc.eye_outline(1, 0.0, n=840)
    c = resample_polyline(curve, 400)
    s_ = arclen(c)
    a, b = np.searchsorted(s_, [t0 * s_[-1], t1 * s_[-1]])
    seg = resample_polyline(c[a:b], n)
    ctr = np.array([np.mean(L[:, 0]), np.mean(L[:, 1])])
    # normal hacia el interior del ojo
    t = normalize(np.gradient(seg, axis=0))
    nrm = np.stack([-t[:, 1], t[:, 0]], -1)
    if np.mean(np.sum(nrm * (ctr - seg), 1)) < 0:
        nrm = -nrm
    # el ancho se afina en las puntas
    w = np.maximum(np.sin(np.linspace(0, np.pi, n)) ** 0.35, 0.22)
    A = seg + (d0 * nrm)
    B = seg + ((d0 + (d1 - d0) * w)[:, None] * nrm)
    loop = np.vstack([A, B[::-1]])
    if poly_area(loop) < 0:
        loop = loop[::-1]
    if side < 0:
        loop = (loop * np.array([-1.0, 1.0]))[::-1]
    return loop


def headlight_internals(md, mi, side=1):
    """Faro con forma de ojo: "esclerotica" de plata satinada (de cromo oscuro la cara se leia como
    una pared negra), iris (proyector con aro de cromo oscuro y
    lente), guia de luz diurna a lo largo del parpado superior y el intermitente ambar en el
    parpado inferior, hacia la esquina exterior.
    md recibe todo; mi: indices de material."""
    F = fc.get()
    s = side
    uc, zc = EYE_IRIS
    # 1) placa interior (el blanco del ojo, plata satinada 'eye_white') a 30 mm de la cara, con el hueco
    #    del proyector
    L = fc.headlight_region(side, inset=fc.GAP / 2 + 0.004)
    th = np.linspace(0, 2 * np.pi, 96, endpoint=False)
    rh = 0.047
    h = np.stack([s * uc + rh * np.cos(th), zc + rh * np.sin(th)], -1)
    hole = h[::-1] if s > 0 else h

    def SNb(u, z):
        P, N = F.SN(u, z)
        return P - 0.030 * N, N
    surface_region(SNb, L, [hole], md, mi['eye_white'], spacing=(0.005, 0.005), margin=0.45)
    # 2) iris: aro conico de cromo oscuro, cuerpo negro, anillo cromado fino, lente y fondo
    P, N, eu, ez = face_frame(s * uc, zc, depth=0.0)
    c = P - 0.030 * N
    revolve_local(md, [(R_IRIS + 0.012, -0.0005), (R_IRIS, 0.004), (0.052, 0.012), (0.0475, 0.0135)], c, N,
                  mi['chrome_dark'], n=96, n_res=16, flip=True)
    revolve_local(md, [(0.0465, -0.040), (0.0475, -0.006), (0.0475, 0.0130)], c, N, mi['black'], n=64,
                  n_res=8, flip=True)
    revolve_local(md, [(0.0405, 0.0110), (0.0462, 0.0118), (0.0470, 0.0150), (0.0448, 0.0172),
                       (0.0405, 0.0160)], c, N, mi['chrome'], n=96, n_res=14, flip=True)
    Rl, a = 0.070, 0.0410
    h0 = np.sqrt(Rl ** 2 - a ** 2)
    tt = np.linspace(np.arcsin(a / Rl), 0, 16)
    prof = np.stack([Rl * np.sin(tt), 0.0150 + (Rl * np.cos(tt) - h0)], -1)
    revolve_local(md, prof, c, N, mi['lens_proj'], n=96, flip=True)
    revolve_local(md, [(0.0, 0.0010), (0.0400, 0.0030)], c, N, mi['proj_glow'], n=48)
    # 3) guia de luz diurna a lo largo del parpado superior (el "delineado" del ojo)
    lo, up = fc.eye_lids(400)
    from geo import offset_polyline2d
    sU = arclen(up)
    k0, k1 = np.searchsorted(sU, [0.05 * sU[-1], 0.965 * sU[-1]])
    g = resample_polyline(up[k0:k1], 300)
    tg = normalize(np.gradient(g, axis=0))
    ng = np.stack([tg[:, 1], -tg[:, 0]], -1)          # hacia abajo (interior del ojo)
    if np.mean(ng[:, 1]) > 0:
        ng = -ng
    ins = 0.0105 + 0.004 * np.sin(np.linspace(0, np.pi, len(g)))
    g = g + ins[:, None] * ng
    g[:, 0] *= s
    Pg, Ng = F.SN(g[:, 0], g[:, 1])
    path = Pg - 0.014 * Ng
    sec = rounded_rect(0.0062, 0.0075, 0.0028, n_corner=4)
    tube(md, path, Ng, sec, mi['drl'])
    chan = np.array([(-0.0068, -0.0080), (0.0040, -0.0080), (0.0040, -0.0064), (-0.0052, -0.0064),
                     (-0.0052, 0.0064), (0.0040, 0.0064), (0.0040, 0.0080), (-0.0068, 0.0080)])
    tube(md, path - 0.003 * Ng, Ng, chan, mi['chrome'])
    # 4) intermitente ambar: franja a lo largo del parpado inferior, hacia la esquina exterior
    band = _lid_band(lo, 0.60, 0.94, 0.009, 0.021, s)

    def SNa(u, z):
        P, N = F.SN(u, z)
        return P - 0.016 * N, N
    surface_region(SNa, band, (), md, mi['amber'], spacing=(0.003, 0.003), margin=0.45)
    # chips LED detras del ambar
    sL = arclen(lo)
    for f in np.linspace(0.64, 0.90, 7):
        k = int(np.searchsorted(sL, f * sL[-1]))
        q = lo[k]
        tq = normalize(lo[min(k + 1, len(lo) - 1)] - lo[max(k - 1, 0)])
        nq = np.array([-tq[1], tq[0]])
        if nq[1] < 0:
            nq = -nq
        q = q + 0.015 * nq
        Pp, Nn, eu2, ez2 = face_frame(s * q[0], q[1], depth=0.0215)
        sq = rounded_rect(0.006, 0.004, 0.001, n_corner=2)
        slab(md, sq, (Pp, eu2, ez2, Nn), 0.0, 0.0015, mi['led'])


# ---------------------------------------------------------------------------
# parrilla: panal y letras
# ---------------------------------------------------------------------------
def hex_mesh(md, mat, region_uv, depth_front=0.030, depth=0.022, cell=0.034, wall=0.0055,
             u_shift=0.0):
    """Malla de panal (hexagonos con punta arriba) sobre la fascia, retirada depth_front."""
    import triangle as tr
    F = fc.get()
    R = np.asarray(region_uv, float)
    pin = PolyTest(R)
    rad = cell / np.sqrt(3)               # radio al vertice
    dx = cell
    dz = 1.5 * rad
    u0, z0 = R.min(0)
    u1, z1 = R.max(0)
    holes = []
    rows = int((z1 - z0) / dz) + 2
    cols = int((u1 - u0) / dx) + 2
    hr = rad - wall / np.sqrt(3)           # hueco
    ang = np.radians(90 + 60 * np.arange(6))
    for j in range(rows):
        zc = z0 + j * dz
        off = 0.5 * dx if j % 2 else 0.0
        for i in range(cols):
            uc = u0 + i * dx + off + u_shift
            hx = np.stack([uc + hr * np.cos(ang), zc + hr * np.sin(ang)], -1)
            if pin.contains_points(hx).all():
                # lejos del borde (al menos media pared)
                holes.append(hx)
    Rl = resample_polyline(R, max(60, int(arclen(R, closed=True)[-1] / 0.006)), closed=True)
    verts = [Rl]
    segs = [(i, (i + 1) % len(Rl)) for i in range(len(Rl))]
    off = len(Rl)
    hp = []
    for h in holes:
        verts.append(h)
        segs += [(off + i, off + (i + 1) % 6) for i in range(6)]
        hp.append(h.mean(0))
        off += 6
    d = {'vertices': np.vstack(verts), 'segments': np.array(segs), 'holes': np.array(hp)}
    r = tr.triangulate(d, 'pQY')
    UV = r['vertices']
    P, N = F.SN(UV[:, 0], UV[:, 1])
    Pf = P - depth_front * N
    o = md.add(Pf, [], N, mat)
    for a, b, c in r['triangles']:
        g = np.cross(Pf[b] - Pf[a], Pf[c] - Pf[a])
        f = [o + a, o + b, o + c] if np.dot(g, N[a]) >= 0 else [o + a, o + c, o + b]
        md.F.append(f)
        md.mat.append(mat)
    # paredes de cada celda (hacia atras), con normales hacia el centro de la celda
    for h in holes:
        Ph, Nh = F.SN(h[:, 0], h[:, 1])
        ring0 = Ph - depth_front * Nh
        ring1 = Ph - (depth_front + depth) * Nh
        cen = ring0.mean(0)
        V = np.vstack([ring0, ring1])
        Fw = [[i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i] for i in range(6)]
        Fo = []
        for f in Fw:
            p = V[f]
            g = np.cross(p[1] - p[0], p[2] - p[0])
            Fo.append(f if np.dot(g, cen - p.mean(0)) >= 0 else f[::-1])
        md.add(V, Fo, None, mat)
    return len(holes)


def text_outline_mesh(text, font_path, size, extrude, bevel=0.0012, spacing=1.0):
    """Malla (V, F) de un texto en el plano XY (alto de caja ~ size), extruido en Z.
    Usa el texto de Blender y lo convierte a malla."""
    import bpy
    cu = bpy.data.curves.new('txt_tmp', 'FONT')
    cu.body = text
    cu.font = bpy.data.fonts.load(font_path, check_existing=True)
    cu.size = size
    cu.extrude = extrude
    cu.bevel_depth = bevel
    cu.bevel_resolution = 2
    cu.space_character = spacing
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.resolution_u = 6
    ob = bpy.data.objects.new('txt_tmp', cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    obe = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(obe)
    V = np.array([v.co[:] for v in me.vertices])
    F = [list(p.vertices) for p in me.polygons]
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    bpy.data.meshes.remove(me)
    return V, F


FONT_BOLD = '/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf'


def grille_letters(md, mat, text='TECHNICAL', cap_h=0.100, z_c=1.088, front=-0.003, depth=0.020,
                   spacing=1.12, target_w=0.84):
    """Letras grandes en la parrilla, curvadas segun la fascia."""
    F = fc.get()
    V, Fc = text_outline_mesh(text, FONT_BOLD, cap_h / 0.727, depth / 2, bevel=0.0014, spacing=spacing)
    # en Inter la altura de mayusculas es ~0.727 del cuerpo
    V[:, 1] -= 0.5 * (V[:, 1].max() + V[:, 1].min())
    V[:, 0] -= 0.5 * (V[:, 0].max() + V[:, 0].min())
    width = float(V[:, 0].max() - V[:, 0].min())
    if target_w and width > target_w:
        V[:, :2] *= target_w / width
        width = target_w
    u = V[:, 0]
    z = z_c + V[:, 1]
    P, N = F.SN(u, z)
    W = P + (front + V[:, 2] - V[:, 2].max())[:, None] * N
    md.add(W, Fc, None, mat)
    return width


def marker_lamps(md, mi, n=3, pitch=0.165, z=None):
    """Tres luces de galibo ambar en la barra de arriba del marco de la parrilla."""
    F = fc.get()
    G = fc.grille_opening()
    top = G[G[:, 1] > fc.GRILLE_TOP - 0.06]
    for k in range(n):
        u = (k - (n - 1) / 2) * pitch
        zo = float(np.interp(u, *top[np.argsort(top[:, 0])].T))
        zk = zo + 0.5 * float(fc.grille_W(zo)) if z is None else z
        P, N, eu, ez = face_frame(u, zk, depth=-0.0135)
        base = rounded_rect(0.082, 0.020, 0.0095, n_corner=6)
        slab(md, base, (P, eu, ez, N), -0.004, 0.0018, mi['black_gloss'], bevel=0.0012)
        lens = rounded_rect(0.072, 0.0125, 0.006, n_corner=6)
        slab(md, lens, (P, eu, ez, N), 0.0, 0.0042, mi['amber'], bevel=0.0018, bevel_n=3)
        chip = rounded_rect(0.050, 0.004, 0.0015, n_corner=2)
        slab(md, chip, (P, eu, ez, N), 0.0005, 0.0015, mi['led_amber'])


# ---------------------------------------------------------------------------
# parachoques: puntos de montaje
# ---------------------------------------------------------------------------
def bumper_point(u, z):
    """Punto y normal sobre la cara del parachoques en (u, z)."""
    F = fc.get()
    Pp, uu, u_side = fc.bumper_path(n=1201)
    x, y, nx, ny = F.plan(np.array([u]), np.array([fc.Z_SAMPLE_BUMPER]))
    i = int(np.argmin(np.abs(uu - u)))
    pts, rad = fc.bumper_profile(abs(u), float(y[0]), u_side)
    prof = round_polygon(np.array(pts), rad, n_arc=6, closed=False)
    prof = resample_polyline(prof, 400)
    # parte frontal (w > -0.03), buscar z
    m = prof[:, 0] > -0.03
    pf = prof[m]
    o = np.argsort(pf[:, 1])
    w = np.interp(z, pf[o, 1], pf[o, 0])
    k = int(np.argmin(np.abs(pf[:, 1] - z) + 10 * np.abs(pf[:, 0] - w)))
    t = np.gradient(pf, axis=0)[k]
    t = normalize(t)
    nout = normalize(np.array([nx[0], ny[0]]))
    # normal del perfil en el plano (w, z): perpendicular a t, hacia +w
    n2 = np.array([t[1], -t[0]])
    if n2[0] < 0:
        n2 = -n2
    P = np.array([Pp[i, 0] + w * nout[0], Pp[i, 1] + w * nout[1], z])
    N = normalize(np.array([n2[0] * nout[0], n2[0] * nout[1], n2[1]]))
    return P, N, nout


def fog_lamp(md, mi, side=1):
    # en la cara de arriba del parachoques (mira ~10 grados al suelo, como un neblinero real); la de
    # abajo queda para los ganchos y la guia del cabrestante
    u = side * 0.800
    P, N, nout = bumper_point(u, 0.781)
    eu = normalize(np.cross([0, 0, 1.0], N))
    ez = normalize(np.cross(N, eu))
    if ez[2] < 0:
        ez, eu = -ez, -eu
    fr = (P, eu, ez, N)
    body = rounded_rect(0.150, 0.066, 0.016, n_corner=6)
    slab(md, body, fr, -0.020, 0.006, mi['black'], bevel=0.003, bevel_n=2)
    # marco negro brillante con filete de cromo oscuro
    bez = rounded_rect(0.140, 0.056, 0.012, n_corner=6)
    slab(md, bez, fr, 0.004, 0.0125, mi['black_gloss'], bevel=0.002)
    rim = rounded_rect(0.130, 0.047, 0.009, n_corner=6)
    slab(md, rim, fr, 0.0118, 0.0128, mi['chrome_dark'], bevel=0.0004)
    # fondo negro (deja ver un filete de 3 mm del cromo) y tres copas de cromo oscuro con su LED
    back = rounded_rect(0.124, 0.041, 0.007, n_corner=6)
    slab(md, back, fr, 0.0128, 0.0134, mi['black_gloss'])
    for k in (-1, 0, 1):
        c = P + k * 0.040 * eu + 0.0134 * N
        revolve_local(md, [(0.0165, 0.0046), (0.012, 0.0012), (0.004, 0.0)], c, N, mi['chrome_dark'], n=32,
                      n_res=8, flip=True)
        revolve_local(md, [(0.0, 0.0012), (0.0035, 0.0012), (0.0035, 0.0002), (0.0, 0.0002)], c, N,
                      mi['led'], n=16, flip=True)
    # cristal: lamina delgada (una sola cara visible, sin cantos que brillen)
    lens = rounded_rect(0.126, 0.043, 0.008, n_corner=6)
    slab(md, lens, fr, 0.0180, 0.0186, mi['lens'])


def tow_hook(md, mi, side=1):
    u = side * 0.395
    P, N, nout = bumper_point(u, 0.605)
    eu = normalize(np.cross([0, 0, 1.0], N))
    ez = np.array([0, 0, 1.0])
    # ranura negra en el parachoques
    slot = rounded_rect(0.060, 0.072, 0.010, n_corner=5)
    slab(md, slot, (P - 0.004 * N, eu, ez, N), -0.008, 0.006, mi['black_gloss'], bevel=0.002)
    # gancho: seccion 24 x 18 mm, forma de C abierta hacia arriba
    t = np.linspace(-np.pi * 0.62, np.pi * 0.62, 60)
    R = 0.034
    cx = 0.046
    path = np.array([P + N * (0.010 + cx - R * np.cos(a)) + ez * (R * np.sin(a) - 0.004) for a in t])
    # tramo recto que entra al parachoques
    stem = np.array([P + N * (0.010 + cx - R * np.cos(t[0])) * f + ez * (R * np.sin(t[0]) - 0.004)
                     for f in np.linspace(-0.4, 1.0, 10)])[:-1]
    path = np.vstack([stem, path])
    sec = rounded_rect(0.024, 0.019, 0.006, n_corner=4)
    tube(md, path, np.tile(eu, (len(path), 1)), sec, mi['orange'])
    # perno pasador
    c = P + N * 0.012 + ez * 0.0
    revolve_local(md, [(0.0, 0.016), (0.009, 0.016), (0.010, 0.014), (0.010, -0.016), (0.0, -0.016)], c, eu,
                  mi['chrome'], n=32)


def license_plate(md, mi, text='TECHNICAL WORK', w=0.360, h=0.130):
    P, N, nout = bumper_point(0.0, 0.786)
    eu = normalize(np.cross([0, 0, 1.0], N))
    # en el plano de la cara de arriba del parachoques, que se inclina ~10 grados hacia adelante al
    # bajar: vertical, el borde de abajo de la patente quedaba "mordido" por el parachoques
    ez = normalize(np.cross(N, eu))
    if ez[2] < 0:
        ez = -ez
    P = P + 0.010 * N
    frame = rounded_rect(w + 0.016, h + 0.016, 0.010, n_corner=5)
    slab(md, frame, (P - 0.006 * N, eu, ez, N), 0.0, 0.006, mi['black_gloss'], bevel=0.0015)
    plate = rounded_rect(w, h, 0.006, n_corner=5)
    slab(md, plate, (P, eu, ez, N), 0.0, 0.0012, mi['plate'], bevel=0.0004, bevel_n=1)
    # textos del cartel (concesionario / taller): azul y naranjo de marca
    V, Ft = text_outline_mesh('TECHNICAL', FONT_BOLD, 0.050 / 0.727, 0.0006, bevel=0.0, spacing=1.05)
    V[:, 0] -= 0.5 * (V[:, 0].max() + V[:, 0].min())
    V[:, 1] -= 0.5 * (V[:, 1].max() + V[:, 1].min())
    sc = min(1.0, (w - 0.05) / (V[:, 0].max() - V[:, 0].min()))
    V[:, :2] *= sc
    W = P + V[:, 0:1] * eu + (V[:, 1:2] + 0.018) * ez + (0.0016 + V[:, 2:3]) * N
    md.add(W, Ft, None, mi['blue'])
    V2, F2 = text_outline_mesh('WORK', FONT_BOLD, 0.030 / 0.727, 0.0006, bevel=0.0, spacing=1.6)
    V2[:, 0] -= 0.5 * (V2[:, 0].max() + V2[:, 0].min())
    V2[:, 1] -= 0.5 * (V2[:, 1].max() + V2[:, 1].min())
    W2 = P + V2[:, 0:1] * eu + (V2[:, 1:2] - 0.035) * ez + (0.0016 + V2[:, 2:3]) * N
    md.add(W2, F2, None, mi['orange'])
    # pernos
    for du in (-0.13, 0.13):
        c = P + du * eu + 0.050 * ez + 0.0012 * N
        revolve_local(md, [(0.0, 0.004), (0.006, 0.0035), (0.0075, 0.0)], c, N, mi['chrome'], n=24)


def skid_bolts(md, mi):
    x0 = X_FRONT - 0.080 - fc.BUMPER_BACK          # canto del cubrecarter (face.skid_plate)
    x = x0 - 0.030
    for y in np.linspace(-0.50, 0.50, 7):
        t = 0.030 / (x0 - (XF + 0.06))
        z = 0.500 - 0.185 * sstep(t / 0.42) - 0.004 * (1 - (y / 0.58) ** 2)
        c = np.array([x, y, z - 0.001])
        revolve_local(md, [(0.0, -0.007), (0.009, -0.0065), (0.011, -0.004), (0.011, 0.0), (0.0, 0.0)], c,
                      [0, 0, 1.0], mi['chrome'], n=6, flip=True)
