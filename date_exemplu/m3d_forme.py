"""The shapes the sample 3D models are built from: boxes, cylinders, tubes, shapes turned on a
lathe, flat pieces cut to an outline, and surfaces stretched over a row of rings.

Used by genereaza_modele.py and the m3d_* files next to it. Units are metres. Every function
returns a Plasa: a piece of a model, ready to be moved, turned and added to a Model.
"""
import mapbox_earcut
import numpy as np
import shapely
import trimesh
from shapely.geometry.polygon import orient
from trimesh.transformations import rotation_matrix


def _unitate(v):
    lungime = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(lungime == 0, 1, lungime)


class Plasa:
    """A piece of a model: its points, its triangles, the way each point faces (that's what the
    light is computed from, so a round shape looks round) and, for a textured piece, each point's
    place on the picture."""

    def __init__(self, puncte, fete, normale, uv=None, culori=None):
        self.v = np.asarray(puncte, float)
        self.f = np.asarray(fete, np.int64)
        self.n = np.asarray(normale, float)
        self.uv = None if uv is None else np.asarray(uv, float)
        self.culori = None if culori is None else np.asarray(culori, float)  # red, green, blue, opacity: 0-1

    @classmethod
    def din(cls, plasa, unghi=35):
        """From a trimesh shape: smooth on curved surfaces, sharp where faces meet at more than
        `unghi` degrees."""
        plasa.update_faces(plasa.nondegenerate_faces())
        neteda = trimesh.graph.smooth_shade(plasa, angle=np.radians(unghi))
        return cls(neteda.vertices, neteda.faces, neteda.vertex_normals)

    def transforma(self, matrice):
        """Moves the piece by a 4x4 matrix. A mirroring matrix turns the triangles around too."""
        m = np.asarray(matrice, float)
        self.v = self.v @ m[:3, :3].T + m[:3, 3]
        self.n = _unitate(self.n @ np.linalg.inv(m[:3, :3]))
        if np.linalg.det(m[:3, :3]) < 0:
            self.f = self.f[:, ::-1]
        return self

    def muta(self, vector):
        self.v = self.v + np.asarray(vector, float)
        return self

    def roteste(self, grade, axa, centru=(0, 0, 0)):
        return self.transforma(rotation_matrix(np.radians(grade), axa, centru))

    def copie(self):
        return Plasa(self.v.copy(), self.f.copy(), self.n.copy(), None if self.uv is None else self.uv.copy(),
                     None if self.culori is None else self.culori.copy())


def uneste(plase):
    """Several pieces as one."""
    puncte, fete, normale, uv, culori, decalaj = [], [], [], [], [], 0
    cu_uv = any(p.uv is not None for p in plase)
    cu_culori = any(p.culori is not None for p in plase)
    for p in plase:
        puncte.append(p.v)
        normale.append(p.n)
        fete.append(p.f + decalaj)
        if cu_uv:
            uv.append(p.uv if p.uv is not None else np.zeros((len(p.v), 2)))
        if cu_culori:
            culori.append(p.culori if p.culori is not None else np.ones((len(p.v), 4)))
        decalaj += len(p.v)
    return Plasa(np.vstack(puncte), np.vstack(fete), np.vstack(normale), np.vstack(uv) if cu_uv else None,
                 np.vstack(culori) if cu_culori else None)


# ---------- Simple solids ----------


def cutie(dimensiuni, centru=(0, 0, 0)):
    return Plasa.din(trimesh.creation.box(extents=dimensiuni)).muta(centru)


def cilindru(raza, inaltime, centru=(0, 0, 0), axa="y", sectiuni=48):
    """A cylinder standing along the axis x, y or z, centred on `centru`."""
    c = Plasa.din(trimesh.creation.cylinder(radius=raza, height=inaltime, sections=sectiuni))  # along z
    if axa == "y":
        c.roteste(-90, [1, 0, 0])
    elif axa == "x":
        c.roteste(90, [0, 1, 0])
    return c.muta(centru)


def tub(a, b, raza, sectiuni=14):
    """A thin round bar from point a to point b: strings, stand legs."""
    return Plasa.din(trimesh.creation.cylinder(radius=raza, segment=[a, b], sections=sectiuni))


def sfera(raza, centru=(0, 0, 0), detaliu=2):
    return Plasa.din(trimesh.creation.icosphere(detaliu, raza), 80).muta(centru)


def inel(raza_mica, raza_mare, inaltime, centru=(0, 0, 0), axa="y", sectiuni=64):
    """A flat ring (a washer, a drum hoop) around the axis x, y or z."""
    i = Plasa.din(trimesh.creation.annulus(r_min=raza_mica, r_max=raza_mare, height=inaltime, sections=sectiuni))
    if axa == "y":
        i.roteste(-90, [1, 0, 0])
    elif axa == "x":
        i.roteste(90, [0, 1, 0])
    return i.muta(centru)


def strung(profil, centru=(0, 0, 0), sectiuni=72, axa="y", unghi=40):
    """A shape turned on a lathe. profil: (radius, height) points, from the axis out and back to
    it: cymbals, knobs, drum hoops. It stands along y unless `axa` says z or x."""
    p = trimesh.creation.revolve(np.asarray(profil, float), sections=sectiuni)  # around z
    if p.volume < 0:
        p.invert()
    p = Plasa.din(p, unghi)
    if axa == "y":
        p.roteste(-90, [1, 0, 0])
    elif axa == "x":
        p.roteste(90, [0, 1, 0])
    return p.muta(centru)


def cupola(profil, centru=(0, 0, 0), sectiuni=10):
    """A small shape turned on a lathe around z, with no bottom face: screw heads, magnets, the
    tops of small parts. profil: (radius, height) points from the rim up to the axis; the last
    one, on the axis, closes it. Far lighter than strung(), for parts there are dozens of."""
    profil = np.asarray(profil, float)
    u = np.linspace(0, 2 * np.pi, sectiuni, endpoint=False)
    cerc_ = np.column_stack([np.cos(u), np.sin(u)])
    # the way each ring faces: across the profile's line there
    d = np.gradient(profil, axis=0)
    spre = _unitate(np.column_stack([d[:, 1], -d[:, 0]]))
    v, n, fete = [], [], []
    for (r, h), (nr, nh) in zip(profil[:-1], spre[:-1]):
        v.append(np.column_stack([cerc_ * r, np.full(sectiuni, h)]))
        n.append(np.column_stack([cerc_ * nr, np.full(sectiuni, nh)]))
    v.append([[0.0, 0.0, profil[-1][1]]])
    n.append([[0.0, 0.0, 1.0]])
    i = np.arange(sectiuni)
    j = (i + 1) % sectiuni
    for k in range(len(profil) - 2):
        a, b = k * sectiuni, (k + 1) * sectiuni
        fete += [np.column_stack([a + i, a + j, b + j]), np.column_stack([a + i, b + j, b + i])]
    ultim = (len(profil) - 2) * sectiuni
    fete.append(np.column_stack([ultim + i, ultim + j, np.full(sectiuni, ultim + sectiuni)]))
    return Plasa(np.vstack(v) + np.asarray(centru, float), np.vstack(fete), _unitate(np.vstack(n)))


def saiba(raza_mica, raza_mare, centru=(0, 0, 0), sectiuni=48):
    """A flat ring lying face up, with no thickness: the inlaid rings around a sound hole."""
    u = np.linspace(0, 2 * np.pi, sectiuni, endpoint=False)
    cerc_ = np.column_stack([np.cos(u), np.sin(u), np.zeros(sectiuni)])
    i = np.arange(sectiuni)
    j = (i + 1) % sectiuni
    fete = np.vstack([np.column_stack([i, j, sectiuni + j]), np.column_stack([i, sectiuni + j, sectiuni + i])])
    v = np.vstack([cerc_ * raza_mare, cerc_ * raza_mica]) + np.asarray(centru, float)
    return Plasa(v, fete, np.tile([0.0, 0.0, 1.0], (2 * sectiuni, 1)))


# ---------- Curves and outlines ----------


def _catmull_rom(p0, p1, p2, p3, cate):
    """Points from p1 towards p2 (p2 itself left out) on the centripetal Catmull-Rom curve through
    the four points: unlike the plain one, it makes no loops or bulges where points sit close."""
    t0 = 0.0
    t1 = t0 + max(np.linalg.norm(p1 - p0) ** 0.5, 1e-9)
    t2 = t1 + max(np.linalg.norm(p2 - p1) ** 0.5, 1e-9)
    t3 = t2 + max(np.linalg.norm(p3 - p2) ** 0.5, 1e-9)
    t = np.linspace(t1, t2, cate, endpoint=False)[:, None]
    a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
    a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
    a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
    b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
    b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
    return (t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2


def contur_neted(puncte, pe_segment=12):
    """A smooth closed curve through the points: guitar bodies, headstocks."""
    p = np.asarray(puncte, float)
    n = len(p)
    return np.vstack([_catmull_rom(p[i - 1], p[i], p[(i + 1) % n], p[(i + 2) % n], pe_segment) for i in range(n)])


def curba(puncte, pe_segment=10):
    """A smooth open curve through the points, from the first to the last."""
    p = np.asarray(puncte, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])  # one more point past each end, to aim the ends
    bucati = [_catmull_rom(p[i], p[i + 1], p[i + 2], p[i + 3], pe_segment) for i in range(len(p) - 3)]
    return np.vstack(bucati + [p[-2][None]])


def cale(*bucati, pe_segment=10):
    """A closed outline made of smooth curves that meet in corners: each piece is a list of points
    for curba(), or two points for a straight edge. A piece starts where the one before it ended."""
    puncte = []
    for bucata in bucati:
        c = curba(bucata, pe_segment) if len(bucata) > 2 else np.asarray(bucata, float)
        puncte.extend(c if not puncte or np.linalg.norm(c[0] - puncte[-1]) > 1e-9 else c[1:])
    if np.linalg.norm(puncte[0] - puncte[-1]) < 1e-9:
        puncte.pop()
    return np.array(puncte)


def dreptunghi_rotunjit(latime, inaltime, raza, centru=(0, 0), pe_colt=6):
    cx, cy = centru
    raza = min(raza, latime / 2, inaltime / 2)
    puncte = []
    for colt, (sx, sy) in enumerate([(1, -1), (1, 1), (-1, 1), (-1, -1)]):
        ox, oy = cx + sx * (latime / 2 - raza), cy + sy * (inaltime / 2 - raza)
        for u in np.linspace(0, np.pi / 2, pe_colt):
            a = -np.pi / 2 + colt * np.pi / 2 + u
            puncte.append((ox + raza * np.cos(a), oy + raza * np.sin(a)))
    return np.array(puncte)


def cerc(raza, centru=(0, 0), puncte=40):
    u = np.linspace(0, 2 * np.pi, puncte, endpoint=False)
    return np.column_stack([centru[0] + raza * np.cos(u), centru[1] + raza * np.sin(u)])


def elipsa(raza_x, raza_y, centru=(0, 0), unghi=0.0, puncte=48):
    """An ellipse turned by `unghi` degrees."""
    u = np.linspace(0, 2 * np.pi, puncte, endpoint=False)
    x, y = raza_x * np.cos(u), raza_y * np.sin(u)
    c, s = np.cos(np.radians(unghi)), np.sin(np.radians(unghi))
    return np.column_stack([centru[0] + x * c - y * s, centru[1] + x * s + y * c])


def poligon(contur):
    """The outline as a shapely polygon, for cutting, joining and resizing."""
    if isinstance(contur, shapely.Polygon):
        return contur
    return shapely.Polygon(np.asarray(contur, float)).buffer(0)


def din_poligon(forma):
    """A shapely polygon's outline back as points, counter-clockwise. Of several pieces, the largest."""
    if forma.geom_type != "Polygon":
        forma = max(forma.geoms, key=lambda g: g.area)
    return np.array(orient(forma, 1.0).exterior.coords)[:-1]


def decaleaza(contur, distanta, fin=8):
    """The outline moved out by `distanta` (in, for a negative one), keeping its shape."""
    return din_poligon(poligon(contur).buffer(distanta, quad_segs=fin))


def rotunjeste(contur, raza, raza_scobituri=None, fin=8):
    """The outline with its corners rounded: the ones pointing out by `raza`, the ones pointing in
    by `raza_scobituri` (the same, unless given)."""
    r2 = raza if raza_scobituri is None else raza_scobituri
    forma = poligon(contur)
    if raza:
        forma = forma.buffer(-raza, quad_segs=fin).buffer(raza, quad_segs=fin)
    if r2:
        forma = forma.buffer(r2, quad_segs=fin).buffer(-r2, quad_segs=fin)
    return din_poligon(forma)


def oglinda(puncte_dreapta):
    """A symmetric outline from its right half: points from the bottom of the middle line up to its
    top, mirrored to the left. The ends, on the middle line, aren't repeated."""
    p = np.asarray(puncte_dreapta, float)
    stanga = p[::-1].copy()
    stanga[:, 0] *= -1
    if abs(p[-1][0]) < 1e-9:
        stanga = stanga[1:]
    if abs(p[0][0]) < 1e-9:
        stanga = stanga[:-1]
    return np.vstack([p, stanga])


# ---------- Flat pieces cut to an outline ----------


def _capac(inele, sus):
    """The flat face closing an outline with holes: triangles facing up (sus) or down. `inele` are
    2D rings, the outline first; returns triangles numbered over the rings put end to end."""
    toate = np.vstack(inele)
    capete = np.cumsum([len(i) for i in inele]).astype(np.uint32)
    tri = mapbox_earcut.triangulate_float64(toate, capete).reshape(-1, 3).astype(np.int64)
    a, b, c = (toate[tri[:, k]] for k in range(3))
    orientare = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    gresite = (orientare < 0) if sus else (orientare > 0)
    tri[gresite] = tri[gresite][:, ::-1]
    return tri


def _inel_cu_normale(p, colt=40.0):
    """A ring's points and the way each faces, seen from above. A corner sharper than `colt`
    degrees gets two points in the same place, one for each side, so it stays a corner in the light."""
    inainte = _unitate(np.roll(p, -1, 0) - p)  # the edge leaving each point
    inapoi = np.roll(inainte, 1, 0)  # the edge arriving at it
    cos = np.clip(np.sum(inainte * inapoi, axis=1), -1, 1)
    ascutit = np.degrees(np.arccos(cos)) > colt
    puncte_noi, normale = [], []
    for i in range(len(p)):
        if ascutit[i]:
            puncte_noi += [p[i], p[i]]
            normale += [(inapoi[i][1], -inapoi[i][0]), (inainte[i][1], -inainte[i][0])]
        else:
            t = _unitate(inainte[i] + inapoi[i])
            puncte_noi.append(p[i])
            normale.append((t[1], -t[0]))
    return np.array(puncte_noi), np.array(normale)


def _cusatura(a, b, decalaj_a, decalaj_b):
    """Triangles between two rings with different numbers of points, the second a resized copy of
    the first: each point of b is matched to the place on a nearest to it, and the two rings are
    walked together."""
    linie = shapely.LineString(np.vstack([a, a[:1]]))
    ta = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([a, a[:1]]), axis=0), axis=1))])
    tb = shapely.line_locate_point(linie, shapely.points(b))
    start = int(np.argmin(np.linalg.norm(b - a[0], axis=1)))
    ordine = (np.arange(len(b)) + start) % len(b)
    tb = tb[ordine]
    tb[0] = 0.0
    # a point matched to the ring's start from the far side belongs to its end
    jumatate = len(tb) // 2
    tb[jumatate:] = np.where(tb[jumatate:] < ta[-1] / 4, ta[-1], tb[jumatate:])
    tb[:jumatate] = np.where(tb[:jumatate] > 3 * ta[-1] / 4, 0.0, tb[:jumatate])
    tb = np.concatenate([np.maximum.accumulate(tb), [ta[-1]]])
    na, nb, i, j, fete = len(a), len(b), 0, 0, []
    while i < na or j < nb:
        if j >= nb or (i < na and ta[i + 1] <= tb[j + 1]):
            fete.append((decalaj_a + i, decalaj_a + (i + 1) % na, decalaj_b + ordine[j % nb]))
            i += 1
        else:
            fete.append((decalaj_a + i % na, decalaj_b + ordine[(j + 1) % nb], decalaj_b + ordine[j]))
            j += 1
    return fete


FINETE = 0.00007  # outlines keep only the points they need to stay within this far of their curve


def _trepte(raza):
    """How many steps a rounded edge gets: more for a wider one."""
    return 1 if raza < 0.0005 else 2 if raza < 0.0015 else 3 if raza < 0.004 else 4 if raza < 0.009 else 5


def _fin(forma, finete):
    """The outline with only the points it needs. A small piece keeps a finer outline than a
    large one: a knob is looked at closer than a body."""
    x0, y0, x1, y1 = forma.bounds
    return forma.simplify(min(finete, max(x1 - x0, y1 - y0) / 600))


def bombare(d, latime, inaltime):
    """How far below its highest a carved top is, d away from its edge: level at the edge, rising
    in an S over `latime`, level again from there on."""
    t = np.clip(np.asarray(d, float) / latime, 0, 1)
    return inaltime * (1 + np.cos(np.pi * t)) / 2


def placa(contur, z_jos, z_sus, raza=0.0, raza_jos=None, trepte=None, gauri=(), tesit=False, finete=FINETE,
          fara_fund=False, bombat=None):
    """A flat piece cut to `contur` (points around it), from z_jos to z_sus: guitar bodies,
    pickguards, headstocks, pickup covers.

    raza rounds the top edge and raza_jos the bottom one (the same, unless given). A pair
    (how far in, how far down) makes a slanted roundover; with tesit it's a flat bevel instead.
    gauri are outlines of holes cut straight through. fara_fund leaves out the bottom face, on a
    piece that lies on another. bombat (how far in, how high) makes a carved top instead of a
    rounded edge: it rises from the edge towards the middle, as on an archtop guitar; z_sus is
    then its highest."""
    forma = orient(_fin(poligon(contur), finete), 1.0)

    def pereche(r):
        return (float(r[0]), float(r[1])) if isinstance(r, (tuple, list)) else (float(r), float(r))

    (rs, hs), (rj, hj) = pereche(raza), pereche(raza if raza_jos is None else raza_jos)
    inaltime = z_sus - z_jos
    if hs + hj > inaltime:  # a piece thinner than its rounded edges
        hs, hj = hs * inaltime / (hs + hj), hj * inaltime / (hs + hj)

    # the edge's profile, bottom to top: (how far in from the outline, height, slope of the surface there)
    profil = []
    if rj > 0:
        if tesit:
            panta = np.arctan2(-rj, hj)
            profil += [(rj, z_jos, panta), (0.0, z_jos + hj, panta)]
        else:
            for u in np.linspace(0, np.pi / 2, (trepte or _trepte(max(rj, hj))) + 1):
                profil.append((rj * (1 - np.sin(u)), z_jos + hj * (1 - np.cos(u)), np.arctan2(-rj * np.cos(u), hj * np.sin(u))))
    profil.append((0.0, z_jos + (hj if rj > 0 else 0), 0.0))
    if bombat:
        latime, cat = bombat
        profil.append((0.0, z_sus - cat, 0.0))
        for d in np.linspace(0, latime, 8):
            panta_sus = cat * np.pi / (2 * latime) * np.sin(np.pi * d / latime)  # how steeply it rises there
            profil.append((d, z_sus - bombare(d, latime, cat), np.arctan2(1.0, panta_sus)))
        rs = 0
    else:
        profil.append((0.0, z_sus - (hs if rs > 0 else 0), 0.0))
    if rs > 0:
        if tesit:
            panta = np.arctan2(rs, hs)
            profil += [(0.0, z_sus - hs, panta), (rs, z_sus, panta)]
        else:
            for u in np.linspace(0, np.pi / 2, (trepte or _trepte(max(rs, hs))) + 1):
                profil.append((rs * (1 - np.cos(u)), z_sus - hs + hs * np.sin(u), np.arctan2(rs * np.sin(u), hs * np.cos(u))))

    inele_2d = {}  # how far in: the outline there

    def inel_la(d):
        d = round(d, 7)
        if d not in inele_2d:
            mic = forma if d == 0 else _fin(forma.buffer(-d, quad_segs=6), finete)
            if mic.is_empty:
                raise ValueError(f"placa: the outline is too narrow for an edge rounded by {d * 1000:.1f} mm")
            inele_2d[d] = din_poligon(mic)
        return inele_2d[d]

    v, n, fete, inele = [], [], [], []
    numar = 0
    for d, z, panta in profil:
        p, normale = _inel_cu_normale(inel_la(d))
        v.append(np.column_stack([p, np.full(len(p), z)]))
        n.append(np.column_stack([normale * np.cos(panta), np.full(len(p), np.sin(panta))]))
        inele.append((p, numar))
        numar += len(p)
    for (a, da), (b, db) in zip(inele, inele[1:]):
        fete += _cusatura(a, b, da, db)

    # holes: straight walls, facing into the hole
    gauri_2d = []
    for gaura in gauri:
        g = din_poligon(_fin(poligon(gaura), finete))[::-1]  # clockwise: the wall then faces the hole's middle
        p, normale = _inel_cu_normale(g)
        for z in (z_jos, z_sus):
            v.append(np.column_stack([p, np.full(len(p), z)]))
            n.append(np.column_stack([normale, np.zeros(len(p))]))
        m = len(p)
        i = np.arange(m)
        j = (i + 1) % m
        fete += list(zip(numar + i, numar + j, numar + m + j)) + list(zip(numar + i, numar + m + j, numar + m + i))
        numar += 2 * m
        gauri_2d.append(g)

    # the two flat faces, with points of their own: they face straight down and straight up
    for sus in ((True,) if fara_fund else (False, True)):
        contur_capac = inele[-1][0] if sus else inele[0][0]
        _, indici = np.unique(np.round(contur_capac, 9), axis=0, return_index=True)
        contur_capac = contur_capac[np.sort(indici)]  # no doubled corner points
        bucati = [contur_capac] + gauri_2d
        tri = _capac(bucati, sus)
        toate = np.vstack(bucati)
        v.append(np.column_stack([toate, np.full(len(toate), z_sus if sus else z_jos)]))
        n.append(np.tile([0.0, 0.0, 1.0 if sus else -1.0], (len(toate), 1)))
        fete += list(tri + numar)
        numar += len(toate)

    v, fete = np.vstack(v), np.array(fete, np.int64)
    a, b, c = (v[fete[:, k]] for k in range(3))
    fete = fete[np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-14]  # the corners' doubled points leave empty triangles
    return Plasa(v, fete, np.vstack(n))


def umbra(contur, z, latime=0.004, tarie=0.4):
    """The soft shade around a part that sits on a surface, at height z: darkest at the part's
    outline, gone `latime` away from it. The viewer draws no such shade by itself, and without it
    a white pickup on a white pickguard can't be told apart. It's a see-through strip: the
    opacity of each point says how dark it is there. Add it to the part "umbra"."""
    forma = orient(_fin(poligon(contur), 0.0002), 1.0)
    trepte = [(-0.0006, tarie), (latime * 0.3, tarie * 0.42), (latime, 0.0)]
    v, culori, fete, inele, numar = [], [], [], [], 0
    for d, opacitate in trepte:
        p = din_poligon(_fin(forma.buffer(d, quad_segs=3), 0.0002))
        v.append(np.column_stack([p, np.full(len(p), z)]))
        culori.append(np.tile([0.0, 0.0, 0.0, opacitate], (len(p), 1)))
        inele.append((p, numar))
        numar += len(p)
    for (a, da), (b, db) in zip(inele, inele[1:]):
        fete += [f[::-1] for f in _cusatura(a, b, da, db)]  # the rings grow outwards, so the strip faces up this way round
    v = np.vstack(v)
    return Plasa(v, fete, np.tile([0.0, 0.0, 1.0], (len(v), 1)), culori=np.vstack(culori))


# ---------- Surfaces over a row of rings ----------


def loft(inele, capete=True, unghi=35):
    """A surface stretched over a row of rings (each one the same number of points), closed at the
    two ends with flat faces: necks, bent tubes."""
    inele = [np.asarray(i, float) for i in inele]
    n = len(inele[0])
    v = np.vstack(inele)
    fete = []
    for k in range(len(inele) - 1):
        a = k * n + np.arange(n)
        b = k * n + (np.arange(n) + 1) % n
        fete += [np.column_stack([a, b, b + n]), np.column_stack([a, b + n, a + n])]
    if capete:
        i = np.arange(n)
        j = (i + 1) % n
        ultim = (len(inele) - 1) * n
        v = np.vstack([v, inele[0].mean(axis=0), inele[-1].mean(axis=0)])
        fete += [np.column_stack([np.full(n, len(v) - 2), j, i]), np.column_stack([np.full(n, len(v) - 1), ultim + i, ultim + j])]
    plasa = trimesh.Trimesh(v, np.vstack(fete), process=False)
    if plasa.volume < 0:
        plasa.invert()
    return Plasa.din(plasa, unghi)


def tub_curb(puncte_3d, raza, sectiuni=12, unghi=50):
    """A round bar following a line of points: a tremolo arm, a stand's bent leg. `raza` can be a
    list, one radius for each point."""
    p = np.asarray(puncte_3d, float)
    raze = np.broadcast_to(np.asarray(raza, float), (len(p),))
    tangente = _unitate(np.gradient(p, axis=0))
    # a first direction across the bar, then carried along it without twisting
    lateral = np.cross(tangente[0], [0.0, 0.0, 1.0])
    if np.linalg.norm(lateral) < 1e-6:
        lateral = np.cross(tangente[0], [0.0, 1.0, 0.0])
    lateral = _unitate(lateral)
    u = np.linspace(0, 2 * np.pi, sectiuni, endpoint=False)
    inele = []
    for i in range(len(p)):
        lateral = _unitate(lateral - tangente[i] * np.dot(lateral, tangente[i]))
        sus = np.cross(tangente[i], lateral)
        inele.append(p[i] + raze[i] * (np.outer(np.cos(u), lateral) + np.outer(np.sin(u), sus)))
    return loft(inele, unghi=unghi)
