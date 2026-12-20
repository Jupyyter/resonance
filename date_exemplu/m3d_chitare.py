"""The sample guitars and basses: the parts they share (necks, headstocks, tuners, pickups, knobs,
bridges, strings) and then each instrument.

A guitar is built standing up, its front facing +z: x runs across it (the treble strings on the
+x side, as on a right-handed guitar seen from the front), y along the strings (the body's
bottom edge at 0, the headstock at the top), z from the back to the front. Units are metres;
outlines are easier to read in millimetres, so mm() converts them.
"""
import numpy as np
import shapely
from trimesh.geometry import align_vectors
from trimesh.transformations import rotation_matrix, translation_matrix

from m3d_fisier import Model, finisaje
from m3d_forme import (
    Plasa, bombare, cale, cerc, cilindru, contur_neted, cupola, curba, cutie, decaleaza, dreptunghi_rotunjit, elipsa, inel,
    loft, oglinda, placa, poligon, din_poligon, rotunjeste, saiba, sfera, strung, tub, tub_curb, umbra,
)


def mm(valori):
    return np.asarray(valori, float) / 1000


def orientat(plasa, punct, directie):
    """A piece built along +z, turned to point along `directie` and moved to `punct`."""
    return plasa.transforma(align_vectors([0, 0, 1], np.asarray(directie, float))).muta(punct)


def rotit(plasa, grade, punct=(0, 0, 0)):
    """A piece built around the origin, turned by `grade` around z and moved to `punct`."""
    return plasa.roteste(grade, [0, 0, 1]).muta(punct)


def pe_margine(contur, punct):
    """The place on an outline nearest to `punct`, and the direction pointing out of the outline
    there: where a strap button or a jack goes on a body's side."""
    forma = poligon(contur)
    linie = forma.exterior
    t = linie.project(shapely.Point(punct))
    p = np.array(linie.interpolate(t).coords[0])
    a, b = np.array(linie.interpolate(t - 0.002).coords[0]), np.array(linie.interpolate(t + 0.002).coords[0])
    normala = np.array([(b - a)[1], -(b - a)[0]])
    normala /= np.linalg.norm(normala)
    if forma.contains(shapely.Point(p + normala * 0.001)):
        normala = -normala
    return p, normala


def pe_rama(plasa, punct, normala, z=0.0):
    """A piece built lying on the ground (its face up, its y axis towards the guitar's front), put
    on a body's side at `punct`, facing out along `normala`: a jack plate."""
    matrice = np.eye(4)
    matrice[:3, 0] = (-normala[1], normala[0], 0)
    matrice[:3, 1] = (0, 0, 1)
    matrice[:3, 2] = (normala[0], normala[1], 0)
    matrice[:3, 3] = (punct[0], punct[1], z)
    return plasa.transforma(matrice)


def simetric(*bucati_dreapta, pe_segment=10):
    """A symmetric outline from the pieces of its right half, given as for cale(): from the bottom
    of the middle line, up the right side, to the top of the middle line."""
    stanga = [np.asarray(b, float)[::-1] * [-1, 1] for b in reversed(bucati_dreapta)]
    return cale(*bucati_dreapta, *stanga, pe_segment=pe_segment)


class Fata:
    """The front of a body, for the parts that stand on it: flat at height z or, given the body's
    outline, carved: `inaltime` lower at the edge, rising over `latime` (see placa's bombat)."""

    def __init__(self, z, contur=None, latime=0.0, inaltime=0.0):
        self.z_sus, self.latime, self.inaltime = z, latime, inaltime
        self.margine = None if contur is None else poligon(contur).exterior

    def z(self, x, y):
        if self.margine is None:
            return self.z_sus
        return self.z_sus - float(bombare(self.margine.distance(shapely.Point(x, y)), self.latime, self.inaltime))

    def normala(self, x, y, pas=0.002):
        n = np.array([(self.z(x - pas, y) - self.z(x + pas, y)) / (2 * pas),
                      (self.z(x, y - pas) - self.z(x, y + pas)) / (2 * pas), 1.0])
        return n / np.linalg.norm(n)

    def pune(self, plasa, x, y, ridicat=0.0):
        """A piece built on the ground around the origin, stood on the front at (x, y)."""
        return orientat(plasa, (x, y, self.z(x, y) + ridicat), self.normala(x, y))


# ---------- Small hardware ----------


def surub(x, y, z, raza=0.002, sectiuni=10):
    """A screw's head: a low dome."""
    return cupola([(raza, 0), (raza * 0.92, raza * 0.24), (raza * 0.58, raza * 0.42), (0, raza * 0.46)], (x, y, z), sectiuni)


def buton_curea(punct, directie):
    """A strap button."""
    profil = [(0, 0), (0.0062, 0), (0.0062, 0.0012), (0.0034, 0.0035), (0.0034, 0.0062), (0.0068, 0.0085),
              (0.0068, 0.0098), (0.004, 0.0108), (0, 0.0108)]
    return orientat(strung(profil, sectiuni=24, axa="z"), punct, directie)


def buton_control(tip, x, y, z):
    """A control knob, as (material, piece) pairs: "fusta" a skirted plastic one, "joben" a top hat,
    "metal" a knurled metal one with a domed top, "plat" a low metal one."""
    if tip == "fusta":
        profil = [(0, 0), (0.0122, 0), (0.0124, 0.0018), (0.0101, 0.0062), (0.0094, 0.0118), (0.0086, 0.0128), (0, 0.0128)]
        return [("butoane", strung(profil, (x, y, z), 40, axa="z"))]
    if tip == "joben":
        profil = [(0, 0), (0.0135, 0), (0.0135, 0.0022), (0.0112, 0.0042), (0.0103, 0.0135), (0.0092, 0.0145), (0, 0.0145)]
        return [("butoane", strung(profil, (x, y, z), 40, axa="z")),
                ("crom", cilindru(0.0048, 0.0006, (x, y, z + 0.0147), axa="z", sectiuni=20))]
    if tip == "metal":
        profil = [(0, 0), (0.0096, 0), (0.0096, 0.0155), (0.0086, 0.0178), (0.006, 0.019), (0, 0.0194)]
        return [("crom", strung(profil, (x, y, z), 32, axa="z", unghi=30))]
    profil = [(0, 0), (0.0102, 0), (0.0102, 0.0105), (0.0092, 0.012), (0, 0.012)]
    return [("crom", strung(profil, (x, y, z), 32, axa="z", unghi=30))]


def suruburi(m, puncte, z, material="crom", raza=0.002):
    for x, y in puncte:
        m.adauga(material, surub(x, y, z, raza))


# ---------- The neck ----------


class Gat:
    """A neck's measurements, and where things are along it.

    Its pieces are built with the fretboard level, then leaned back by `inclinare` degrees around
    the place where the neck meets the body (y_pivot): on guitars with a tall bridge the neck
    leans back, so the strings come down to the fretboard."""

    def __init__(self, y_nut, scala, taste, l_nut, l_capat, z_tastiera, raza_tastiera=0.241, g_tastiera=0.0055,
                 grosime=(0.0208, 0.0228), inclinare=0.0, y_pivot=0.0):
        self.y_nut, self.scala, self.taste = y_nut, scala, taste
        self.l_nut, self.l_capat = l_nut, l_capat
        self.z_tastiera, self.raza_tastiera, self.g_tastiera = z_tastiera, raza_tastiera, g_tastiera
        self.grosime = grosime
        self.y_capat = self.tasta(taste) - 0.007  # where the fretboard ends
        self.y_pod = y_nut - scala  # the saddles sit one scale length from the nut
        self.matrice = rotation_matrix(np.radians(-inclinare), [1, 0, 0], (0, y_pivot, z_tastiera))

    def tasta(self, n):
        """Where fret n is: each one shortens the string by the twelfth root of 2."""
        return self.y_nut - self.scala * (1 - 2 ** (-n / 12))

    def latime(self, y):
        """The fretboard's width at y: it widens from the nut to its end."""
        return self.l_nut + (self.l_capat - self.l_nut) * (self.y_nut - y) / (self.y_nut - self.y_capat)

    def z_sus(self, x=0.0):
        """The height of the fretboard's surface: curved across, highest in the middle."""
        if not self.raza_tastiera:
            return self.z_tastiera + 0 * np.asarray(x, float)
        return self.z_tastiera - (self.raza_tastiera - np.sqrt(self.raza_tastiera**2 - np.asarray(x, float) ** 2))

    @property
    def z_jos(self):
        """The fretboard's flat underside, where it's glued to the neck."""
        return self.z_tastiera - self.g_tastiera

    def x_corzi(self, cate, margine=0.0033):
        """Where the strings cross the nut."""
        return np.linspace(-self.l_nut / 2 + margine, self.l_nut / 2 - margine, cate)

    def punct(self, x, y, z):
        """A place given in the neck's own measurements, after the neck has leaned back."""
        return (self.matrice @ np.array([x, y, z, 1.0]))[:3]

    def z_corzi(self, y, peste=0.0045):
        """How high the strings pass at y, `peste` above the line of the fretboard."""
        return float(self.punct(0, y, self.z_tastiera + peste)[2])

    def pune(self, m, material, *plase):
        for plasa in plase:
            m.adauga(material, plasa.transforma(self.matrice))


def gat(m, g, y_corp, lemn="artar", calcai=0.0254, calcai_patrat=12.0, tranzitie=0.05, intra=None,
        semne=(3, 5, 7, 9, 12, 15, 17, 19, 21, 24), tip_semne="puncte", binding=None, nut="os"):
    """Neck, fretboard, frets, position markers and nut. y_corp: where the neck reaches the body;
    towards it the neck's back grows into the heel, `calcai` thick: square on a bolted neck
    (calcai_patrat 12), a deep rounded one on an acoustic (2). intra: how far past y_corp the neck
    goes on (to the fretboard's end, unless given).

    The fretboard is the part "tastiera", the markers "semne" and the frets "taste": the model says
    what they're made of, so a finish can change them."""

    def sectiune(y, latime, adancime, patrat):
        # half a "superellipse" hanging under the fretboard: patrat 2 is an ellipse, more is boxier
        u = np.linspace(0, np.pi, 19)
        x = latime / 2 * np.sign(np.cos(u)) * np.abs(np.cos(u)) ** (2 / patrat)
        z = g.z_jos - adancime * np.abs(np.sin(u)) ** (2 / patrat)
        return np.column_stack([x, np.full(len(u), y), z])

    def grosime(y):  # the whole neck's thickness: it grows a little from the first fret to the twelfth
        t = np.clip((g.tasta(1) - y) / (g.tasta(1) - g.tasta(12)), 0, 1)
        return g.grosime[0] + (g.grosime[1] - g.grosime[0]) * t

    statii = [(y, 2.5, grosime(y) - g.g_tastiera) for y in np.linspace(g.y_nut + 0.004, y_corp + tranzitie, 5)]
    for t in np.linspace(0, 1, 7)[1:]:  # the heel: rounder to squarer, thinner to thicker
        y = y_corp + tranzitie * (1 - t)
        neted = t * t * (3 - 2 * t)
        statii.append((y, 2.5 + (calcai_patrat - 2.5) * neted, grosime(y) - g.g_tastiera + (calcai - grosime(y)) * neted))
    statii.append((min(g.y_capat, y_corp - 0.01) if intra is None else y_corp - intra, calcai_patrat, calcai - g.g_tastiera))
    g.pune(m, lemn, loft([sectiune(y, g.latime(y), a, p) for y, p, a in statii]))

    # the fretboard: curved on top, flat underneath
    def tastiera(y, ingust=0.0, ridicat=0.0):
        latime = g.latime(y) - 2 * ingust
        x = np.linspace(latime / 2, -latime / 2, 11)
        sus = np.column_stack([x, np.full(11, y), g.z_sus(x) + ridicat])
        return np.vstack([sus, [(-latime / 2, y, g.z_jos), (latime / 2, y, g.z_jos)]])

    capete = (g.y_nut, g.y_capat)
    if binding:  # a strip of plastic along each edge: the wood is a little narrower, the plastic shows around it
        g.pune(m, binding, loft([tastiera(y) for y in capete]))
        g.pune(m, "tastiera", loft([tastiera(y + d, 0.0016, 0.00012) for y, d in zip(capete, (0, 0.0016))]))
    else:
        g.pune(m, "tastiera", loft([tastiera(y) for y in capete]))

    # frets: thin bars that follow the fretboard's curve
    for n in range(1, g.taste + 1):
        y = g.tasta(n)
        x = np.linspace(-g.latime(y) / 2 + 0.0004, g.latime(y) / 2 - 0.0004, 5 if g.raza_tastiera else 2)
        g.pune(m, "taste", tub_curb(np.column_stack([x, np.full(len(x), y), g.z_sus(x) + 0.0001]), 0.0012, 6))

    # position markers, between the frets
    for n in semne:
        if n > g.taste or not tip_semne:
            continue
        y0, y1 = g.tasta(n), g.tasta(n - 1)
        y = (y0 + y1) / 2
        if tip_semne == "puncte":
            departe = g.latime(y) * 0.2
            for x in ([-departe, departe] if n % 12 == 0 else [0.0]):
                g.pune(m, "semne", cupola([(0.0031, 0), (0, 0)], (x, y, float(g.z_sus(x)) + 0.0003), 16))
        else:  # "trapeze" follow the fretboard's taper, "blocuri" are rectangles
            margine = 0.0055 if tip_semne == "trapeze" else 0.004
            a, b = g.latime(y0) / 2 - margine, g.latime(y1) / 2 - margine
            if tip_semne == "blocuri":
                a = b = min(a, b)
            # a strip lying on the fretboard's curve
            t = np.linspace(-1, 1, 7)
            x = np.concatenate([t * a, t * b])
            v = np.column_stack([x, np.repeat([y0 + 0.0035, y1 - 0.0035], 7), g.z_sus(x) + 0.0003])
            n = np.column_stack([x / g.raza_tastiera if g.raza_tastiera else 0 * x, 0 * x, 0 * x + 1])
            k = np.arange(6)
            fete = np.vstack([np.column_stack([k, k + 1, k + 8]), np.column_stack([k, k + 8, k + 7])])
            g.pune(m, "semne", Plasa(v, fete, n / np.linalg.norm(n, axis=1, keepdims=True)))
    inaltime = g.g_tastiera + 0.0015
    g.pune(m, nut, cutie((g.l_nut, 0.0042, inaltime), (0, g.y_nut + 0.0021, g.z_jos + inaltime / 2)))


# ---------- The headstock and its tuners ----------


class Cap:
    """A headstock: its pieces are built lying flat, in its own measurements (x across, y up from
    the nut, z = 0 at its face), then put in place: lower than the fretboard and, on guitars built
    that way, leaning back by `inclinare` degrees."""

    def __init__(self, m, g, z_fata, inclinare=0.0, y_cot=0.004):
        self.m, self.g = m, g
        self.matrice = g.matrice @ translation_matrix((0, g.y_nut, z_fata))
        if inclinare:
            self.matrice = self.matrice @ rotation_matrix(np.radians(-inclinare), [1, 0, 0], (0, y_cot, 0))

    def adauga(self, material, *plase):
        for plasa in plase:
            self.m.adauga(material, plasa.transforma(self.matrice))

    def punct(self, x, y, z=0.0):
        return (self.matrice @ np.array([x, y, z, 1.0]))[:3]

    def chei(self, tip, pozitii, grosime, **optiuni):
        """Tuners of one kind at (x, y, direction to the key in degrees, distance to the key)."""
        functie = {"sigilata": cheie_sigilata, "vintage": cheie_vintage, "bas": cheie_bas}[tip]
        for x, y, directie, departare in pozitii:
            for material, plasa in functie(grosime, departare, **optiuni):
                self.adauga(material, rotit(plasa, directie, (x, y, 0)))
            self.adauga("umbra", umbra(cerc(0.0095 if tip == "bas" else 0.0058, (x, y), 20), 0.00008, 0.0025, 0.35))


def cheie_sigilata(grosime, departare, buton=None, metal="crom"):
    """A sealed tuner, as on most modern guitars: a post on the front; on the back a small housing,
    a shaft and a key. Built around the post, the key along +x."""
    buton = buton or metal
    return [(metal if material == "crom" else material, plasa) for material, plasa in [
        ("crom", cupola([(0.0058, 0), (0.0058, 0.0006), (0.0047, 0.0006), (0.0047, 0.0022), (0.003, 0.0022), (0.003, 0.0102),
                         (0.0024, 0.0106), (0, 0.0106)], sectiuni=12)),  # washer, nut and the post the string winds on
        ("crom", placa(dreptunghi_rotunjit(0.0165, 0.0145, 0.004, (0.0015, 0), pe_colt=4), -grosime - 0.0105, -grosime,
                       raza=0, raza_jos=0.003, trepte=2)),
        ("crom", cilindru(0.0017, departare - 0.009, ((departare + 0.009) / 2, 0, -grosime - 0.0055), axa="x", sectiuni=8)),
        (buton, placa(dreptunghi_rotunjit(0.0125, 0.02, 0.005, (departare + 0.0045, 0), pe_colt=5), -grosime - 0.0083,
                      -grosime - 0.0027, raza=0.0024, trepte=2)),
    ]]


def cheie_vintage(grosime, departare, buton="crem", metal="nichel"):
    """An older kind of tuner: a pressed metal cover on the back and a small "keystone" key."""
    cheie = rotunjeste(mm([(0, -4.2), (13, -8.2), (17, -6.5), (17, 6.5), (13, 8.2), (0, 4.2)]), 0.002)
    return [
        (metal, cupola([(0.0046, 0), (0.0044, 0.0012), (0.003, 0.0012), (0.003, 0.0098), (0.0024, 0.0102), (0, 0.0102)], sectiuni=12)),
        (metal, placa(dreptunghi_rotunjit(0.0105, 0.024, 0.003, pe_colt=4), -grosime - 0.0085, -grosime, raza=0, raza_jos=0.0025, trepte=2)),
        (metal, cilindru(0.0015, departare - 0.005, ((departare + 0.005) / 2, 0, -grosime - 0.0045), axa="x", sectiuni=8)),
        (buton, placa(cheie + [departare - 0.002, 0], -grosime - 0.007, -grosime - 0.002, raza=0.002, trepte=2)),
    ]


def cheie_bas(grosime, departare, buton=None, metal="crom"):
    """A bass tuner: a thick post on the front, an open gear on a plate on the back, and a wide,
    flat key shaped like a clover leaf."""
    cheie = contur_neted(mm([(0, -3), (6, -5), (12, -13), (20, -17), (28, -14), (31, -6), (31, 6), (28, 14),
                             (20, 17), (12, 13), (6, 5), (0, 3)]), pe_segment=5)
    return [
        (metal, cupola([(0.0095, 0), (0.0095, 0.0018), (0.0068, 0.0018), (0.0062, 0.004), (0.0062, 0.013), (0.0072, 0.0155),
                        (0.0066, 0.0172), (0, 0.0172)], sectiuni=18)),
        (metal, placa(dreptunghi_rotunjit(0.036, 0.034, 0.007, (0.002, 0), pe_colt=4), -grosime - 0.002, -grosime, raza=0, raza_jos=0.0006)),
        (metal, cilindru(0.0098, 0.006, (0, 0, -grosime - 0.005), axa="z", sectiuni=18)),
        (metal, cilindru(0.0046, 0.02, (0.006, 0.0118, -grosime - 0.0066), axa="x", sectiuni=12)),
        (metal, cilindru(0.0024, departare - 0.014, ((departare + 0.014) / 2, 0.0118, -grosime - 0.0066), axa="x", sectiuni=8)),
        (buton or metal, placa(cheie + [departare - 0.002, 0.0118], -grosime - 0.0082, -grosime - 0.005, raza=0.001)),
    ]


def corzi(m, g, x_pod, y_pod, z_pod, posturi, raze, materiale, dupa_pod=None):
    """The strings: from the saddles to the nut, then on to their tuner posts. dupa_pod: where each
    one ends behind its saddle, on instruments where that part shows."""
    x_nut = g.x_corzi(len(x_pod))
    y_pod = np.broadcast_to(np.asarray(y_pod, float), (len(x_pod),))
    z_pod = np.broadcast_to(np.asarray(z_pod, float), (len(x_pod),))
    for i, (raza, material) in enumerate(zip(raze, materiale)):
        la_pod = (x_pod[i], y_pod[i], z_pod[i])
        la_nut = g.punct(x_nut[i], g.y_nut + 0.002, float(g.z_sus(x_nut[i])) + 0.0014 + raza)
        m.adauga(material, tub(la_pod, la_nut, raza, 6), tub(la_nut, posturi[i], raza, 6))
        if dupa_pod is not None:
            m.adauga(material, tub(dupa_pod[i], la_pod, raza, 6))


# string thicknesses, a little heavier than real ones so the thin strings still show in a picture
RAZE_6 = [0.00062, 0.0005, 0.0004, 0.0003, 0.00026, 0.00023]
RAZE_BAS = [0.00125, 0.001, 0.0008, 0.00062]
OTEL_6 = ["corzi_infasurate"] * 3 + ["corzi"] * 3  # three wound strings, three plain


# ---------- Pickups ----------


def doza_single(m, x, y, z, unghi=0.0, capac="capace", lungime=0.0705, latime=0.0178):
    """A single-coil pickup: a plastic cover with round ends, six magnets showing through it, and
    a mounting screw at each end."""
    m.adauga(capac, rotit(placa(dreptunghi_rotunjit(lungime + 0.013, 0.0105, 0.005), 0, 0.0012, raza=0.0004, fara_fund=True), unghi, (x, y, z)))
    m.adauga(capac, rotit(placa(dreptunghi_rotunjit(lungime, latime, latime / 2, pe_colt=10), 0, 0.0058, raza=0.0016, fara_fund=True), unghi, (x, y, z)))
    inaltimi = [0.0, 0.0005, 0.0008, 0.0008, 0.0002, 0.0004]
    for k, dx in enumerate(np.linspace(-0.026, 0.026, 6)):
        h = 0.0062 + inaltimi[k]
        m.adauga("otel", rotit(cupola([(0.0024, 0.005), (0.0024, h - 0.0003), (0.0021, h), (0, h)], (dx, 0, 0), 12), unghi, (x, y, z)))
    for dx in (-lungime / 2 - 0.0035, lungime / 2 + 0.0035):
        m.adauga("crom", rotit(surub(dx, 0, 0.0012, 0.0019), unghi, (x, y, z)))
    m.adauga("umbra", rotit(umbra(dreptunghi_rotunjit(lungime + 0.004, latime, latime / 2, pe_colt=10), 0.00008, 0.0045, 0.42), unghi, (x, y, z)))


def doza_humbucker(m, x, y, z, capac="nichel", rama="crem", inaltime_rama=0.004, deschisa=None, adanc=0.0):
    """A humbucker in its plastic mounting ring: under a metal cover, or (deschisa: the colours of
    its two coils) with the coils showing. adanc: how far the ring goes on below z, on a carved
    top that falls away under its corners."""
    afara = dreptunghi_rotunjit(0.0905, 0.0455, 0.004, (x, y), pe_colt=4)
    inauntru = dreptunghi_rotunjit(0.0715, 0.0392, 0.003, (x, y), pe_colt=4)
    m.adauga(rama, placa(afara, z - adanc, z + inaltime_rama, raza=0.0008, gauri=[inauntru], fara_fund=True))
    m.adauga("umbra", umbra(afara, z + 0.0001, 0.004, 0.4))
    sus = z + inaltime_rama + 0.0038
    if deschisa:
        for dy, material in zip((-0.0096, 0.0096), deschisa):
            m.adauga(material, placa(dreptunghi_rotunjit(0.068, 0.0182, 0.0045, (x, y + dy)), z, sus - 0.0006, raza=0.0012, fara_fund=True))
            for dx in np.linspace(-0.0255, 0.0255, 6):
                m.adauga("nichel", cupola([(0.0024, 0), (0.0024, 0.0003), (0, 0.0003)], (x + dx, y + dy, sus - 0.0006), 10))
    else:
        m.adauga(capac, placa(dreptunghi_rotunjit(0.0695, 0.038, 0.004, (x, y)), z, sus, raza=0.0026, fara_fund=True))
        for dx in np.linspace(-0.0255, 0.0255, 6):
            m.adauga("otel", cupola([(0.0024, 0), (0.0024, 0.0004), (0, 0.0004)], (x + dx, y + 0.0096, sus), 10))
    for dx, dy in [(-0.041, 0.0185), (0.041, 0.0185), (-0.041, -0.0185), (0.041, -0.0185)]:
        m.adauga("crom", surub(x + dx, y + dy, z + inaltime_rama, 0.0014, 8))
    for dx in (-0.0405, 0.0405):
        m.adauga("crom", surub(x + dx, y, z + inaltime_rama, 0.0018, 8))


def doza_p(m, x, y, z, capac="plastic_negru"):
    """A split-coil bass pickup: two halves, each under two strings, one a little nearer the neck."""
    for sx, sy in [(-1, 1), (1, -1)]:
        cx, cy = x + sx * 0.0285, y + sy * 0.0145
        contur = dreptunghi_rotunjit(0.056, 0.0275, 0.006, (cx, cy))
        m.adauga(capac, placa(contur, z, z + 0.0075, raza=0.0015, fara_fund=True))
        m.adauga(capac, placa(dreptunghi_rotunjit(0.069, 0.0105, 0.004, (cx, cy)), z, z + 0.0015, raza=0.0004, fara_fund=True))
        for dx in (-0.0312, 0.0312):
            m.adauga("crom", surub(cx + dx, cy, z + 0.0015, 0.0018, 8))
        for dx in (-0.0143, -0.0048, 0.0048, 0.0143):
            m.adauga("otel", cupola([(0.0024, 0.007), (0.0024, 0.0079), (0, 0.0079)], (cx + dx, cy, z), 10))
        m.adauga("umbra", umbra(contur, z + 0.0001, 0.0045, 0.42))


def doza_bara(m, x, y, z, lungime=0.089, latime=0.038, capac="plastic_negru", unghi=0.0):
    """A pickup under a plain cover with no magnets showing: a bass "soapbar"."""
    contur = dreptunghi_rotunjit(lungime, latime, 0.005)
    m.adauga(capac, rotit(placa(contur, 0, 0.0085, raza=0.002, fara_fund=True), unghi, (x, y, z)))
    m.adauga("umbra", rotit(umbra(contur, 0.0001, 0.0045, 0.42), unghi, (x, y, z)))
    for dx, dy in [(-lungime / 2 + 0.006, -latime / 2 + 0.006), (lungime / 2 - 0.006, latime / 2 - 0.006)]:
        m.adauga("metal_negru", rotit(surub(dx, dy, 0.0085, 0.0017, 8), unghi, (x, y, z)))


# ---------- Bridges ----------


def punte_tremolo(m, y_pod, z_corp, z_corzi, x_corzi):
    """A tremolo bridge: a steel plate screwed to the body by its front edge, with one bent steel
    saddle for each string and the screws that move the saddles back and forth."""
    z = z_corp + 0.003
    m.adauga("crom", placa(dreptunghi_rotunjit(0.0835, 0.0395, 0.0018, (0, y_pod - 0.0042)), z_corp, z, raza=0.0005))
    m.adauga("crom", cutie((0.0835, 0.0022, 0.0085), (0, y_pod - 0.0229, z + 0.00425)))
    m.adauga("umbra", umbra(dreptunghi_rotunjit(0.0835, 0.0395, 0.0018, (0, y_pod - 0.0042)), z_corp + 0.0001, 0.005, 0.45))
    for x in x_corzi:
        m.adauga("otel", placa(dreptunghi_rotunjit(0.0101, 0.0185, 0.0012, (x, y_pod - 0.0042)), z + 0.0008, z_corzi - 0.0004,
                               raza=(0.0012, 0.003)))
        m.adauga("otel", cilindru(0.0017, 0.0105, (x, y_pod - 0.0185, z + 0.0048), axa="y", sectiuni=10))
        m.adauga("crom", surub(x, y_pod + 0.0118, z, 0.0026))
    

def punte_tom(m, y_pod, z_corp, z_corzi, x_corzi, metal="nichel", inclinat=2.5):
    """A tune-o-matic bridge: a bar on two posts with thumbwheels, and a small saddle for each
    string. It stands a little askew: the bass strings are longer."""
    z_sus = z_corzi - 0.0018
    z_bara = z_sus - 0.0072
    piese = [(metal, placa(dreptunghi_rotunjit(0.0865, 0.0118, 0.0055, pe_colt=6), z_bara, z_sus, raza=0.0022))]
    for x in (-0.037, 0.037):
        piese += [
            (metal, cilindru(0.003, z_bara - z_corp, (x, 0, (z_corp + z_bara) / 2), axa="z", sectiuni=10)),
            (metal, cilindru(0.0078, 0.0026, (x, 0, z_bara - 0.0021), axa="z", sectiuni=20)),
            (metal, surub(x, 0, z_sus, 0.0034)),
            ("umbra", umbra(cerc(0.0078, (x, 0), 20), z_corp + 0.0001, 0.004, 0.4)),
        ]
    for x in x_corzi:
        piese.append((metal, cutie((0.0052, 0.0056, 0.0024), (x, 0.0004, z_sus + 0.0006))))
    for material, plasa in piese:
        m.adauga(material, rotit(plasa, inclinat, (0, y_pod, 0)))


def cordar_bara(m, y, z_corp, metal="nichel"):
    """A stop tailpiece: the bar the strings hook into, on two studs. Returns the height at which
    the strings leave it."""
    contur = dreptunghi_rotunjit(0.104, 0.0138, 0.0065, (0, y), pe_colt=6)
    m.adauga(metal, placa(contur, z_corp + 0.0035, z_corp + 0.0125, raza=0.004, raza_jos=0.002))
    for x in (-0.041, 0.041):
        m.adauga(metal, cilindru(0.0045, 0.0035, (x, y, z_corp + 0.00175), axa="z", sectiuni=12))
        m.adauga(metal, cupola([(0.0062, 0.0115), (0.0062, 0.0132), (0.005, 0.014), (0, 0.014)], (x, y, z_corp), 14))
    m.adauga("umbra", umbra(contur, z_corp + 0.0001, 0.006, 0.3))
    return z_corp + 0.0105


def punte_bas(m, y_pod, z_corp, z_corzi, x_corzi, metal="crom"):
    """A bass bridge: a bent steel plate, a barrel saddle for each string, and the long screws that
    move the saddles back and forth."""
    latime = x_corzi[-1] - x_corzi[0] + 0.024
    z = z_corp + 0.0022
    contur = dreptunghi_rotunjit(latime, 0.052, 0.002, (0, y_pod - 0.009))
    m.adauga(metal, placa(contur, z_corp, z, raza=0.0005, fara_fund=True))
    m.adauga(metal, cutie((latime, 0.0024, 0.0115), (0, y_pod - 0.0338, z_corp + 0.00575)))
    m.adauga("umbra", umbra(contur, z_corp + 0.0001, 0.005, 0.45))
    raza = (z_corzi - z) / 2
    for x in x_corzi:
        m.adauga(metal, cilindru(raza, 0.0128, (x, y_pod, z + raza), axa="x", sectiuni=14))
        m.adauga(metal, cilindru(0.0016, 0.03, (x, y_pod - 0.018, z + raza), axa="y", sectiuni=8))
    for x in np.linspace(-latime / 2 + 0.008, latime / 2 - 0.008, 5):
        m.adauga(metal, surub(x, y_pod - 0.027, z, 0.0026))


def punte_t(m, y_pod, z_corp, z_corzi, x_corzi):
    """The bridge of a T-style guitar: a steel plate with raised sides that also holds the slanted
    bridge pickup, and three brass saddles, each carrying two strings."""
    z = z_corp + 0.0018
    y0, y1 = y_pod - 0.034, y_pod + 0.088
    contur = dreptunghi_rotunjit(0.086, y1 - y0, 0.003, (0, (y0 + y1) / 2))
    m.adauga("crom", placa(contur, z_corp, z, raza=0.0004, fara_fund=True))
    m.adauga("umbra", umbra(contur, z_corp + 0.0001, 0.005, 0.45))
    for x in (-0.0421, 0.0421):  # the raised sides, and the back wall the saddles' screws go through
        m.adauga("crom", cutie((0.0018, 0.062, 0.0105), (x, y0 + 0.031, z + 0.00525)))
    m.adauga("crom", cutie((0.086, 0.0018, 0.0105), (0, y0 + 0.0009, z + 0.00525)))
    raza = 0.004
    for k in range(3):
        x = (x_corzi[2 * k] + x_corzi[2 * k + 1]) / 2
        m.adauga("alama", cilindru(raza, 0.0205, (x, y_pod, z_corzi - raza + 0.0002), axa="x", sectiuni=14))
        m.adauga("otel", cilindru(0.0015, 0.031, (x, y_pod - 0.017, z_corzi - raza), axa="y", sectiuni=8))
    for x in np.linspace(-0.03, 0.03, 4):
        m.adauga("crom", surub(x, y_pod + 0.016, z, 0.0026))
    # the bridge pickup, through a slanted opening in the plate
    doza = dreptunghi_rotunjit(0.068, 0.0185, 0.00925, pe_colt=8)
    centru = (0, y_pod + 0.045, z)
    m.adauga("plastic_negru", rotit(placa(doza, 0, 0.0028, raza=0.001, fara_fund=True), -14, centru))
    for dx in np.linspace(-0.026, 0.026, 6):
        m.adauga("otel", rotit(cupola([(0.0024, 0.0026), (0.0024, 0.0034), (0, 0.0034)], (dx, 0, 0), 10), -14, centru))
    for dx, dy in [(-0.04, -0.004), (0.04, -0.004), (0, 0.0145)]:
        m.adauga("crom", rotit(surub(dx, dy, 0, 0.0021, 8), -14, centru))


def punte_acustica(m, y_pod, z_corp, x_corzi, lemn="palisandru", clasica=False):
    """An acoustic guitar's bridge: a wooden bar glued to the top, with a strip of bone for a
    saddle. The strings are held by pins behind the saddle or, on a classical guitar, tied to
    the block at the bridge's back. Returns (how high the strings pass the saddle, where each
    string ends behind it)."""
    if clasica:
        latime, adancime = 0.186, 0.029
        y0 = y_pod - 0.021
        m.adauga(lemn, placa(dreptunghi_rotunjit(latime, adancime, 0.0015, (0, y0 + adancime / 2)), z_corp, z_corp + 0.0042, raza=0.0008, fara_fund=True))
        m.adauga(lemn, placa(dreptunghi_rotunjit(0.084, adancime, 0.001, (0, y0 + adancime / 2)), z_corp, z_corp + 0.0085, raza=0.0006, fara_fund=True))
        m.adauga("gaura", cutie((0.08, 0.0035, 0.004), (0, y_pod - 0.006, z_corp + 0.0068)))  # the channel between tie block and saddle
        m.adauga("os", cutie((0.08, 0.0026, 0.0035), (0, y_pod, z_corp + 0.0098)))
        m.adauga("os", cutie((0.08, 0.0012, 0.0006), (0, y_pod - 0.0195, z_corp + 0.0088)), cutie((0.08, 0.0012, 0.0006), (0, y_pod - 0.0105, z_corp + 0.0088)))
        m.adauga("umbra", umbra(dreptunghi_rotunjit(latime, adancime, 0.0015, (0, y0 + adancime / 2)), z_corp + 0.0001, 0.006, 0.4))
        z_corzi = z_corp + 0.0118
        return z_corzi, [(x, y_pod - 0.02, z_corp + 0.0092) for x in x_corzi]
    contur = contur_neted(mm([(-76, 0), (-73, -9), (-60, -13), (-36, -15), (0, -19), (36, -15), (60, -13), (73, -9), (76, 0), (73, 9),
                              (60, 12), (0, 12), (-60, 12), (-73, 9)]) + [0, y_pod - 0.004], pe_segment=6)
    m.adauga(lemn, placa(contur, z_corp, z_corp + 0.0085, raza=0.003, fara_fund=True))
    m.adauga("umbra", umbra(contur, z_corp + 0.0001, 0.006, 0.4))
    m.adauga("os", rotit(placa(dreptunghi_rotunjit(0.074, 0.0028, 0.0012), 0.0082, 0.0112, raza=0.0008, fara_fund=True), -3, (0, y_pod, z_corp)))
    capete = []
    for x in x_corzi:  # the pins: white, a dark dot on each
        y = y_pod - 0.0105 - 0.0008 * abs(x) / 0.027
        m.adauga("os", cupola([(0.0027, 0.0085), (0.0027, 0.0098), (0.0019, 0.0108), (0, 0.011)], (x, y, z_corp), 10))
        m.adauga("gaura", cupola([(0.0009, 0), (0, 0)], (x, y, z_corp + 0.01105), 8))
        capete.append((x, y + 0.0022, z_corp + 0.0088))
    return z_corp + 0.0116, capete


# ---------- The instruments ----------


S_CORP = mm([
    (15, 0), (60, 4), (105, 18), (137, 42), (156, 74), (164, 108), (161, 140), (150, 168), (135, 192), (123, 208),
    (118, 222), (118, 238), (122, 256), (129, 278), (135, 302), (137, 326), (134, 350), (127, 373), (118, 392),
    (108, 408), (98, 418), (89, 420), (81, 414), (75, 403), (70, 388), (64, 372), (56, 359), (47, 352), (36, 351),
    (29, 357), (26, 380), (24, 398), (0, 401), (-24, 398), (-27, 392), (-33, 386), (-44, 385), (-52, 392),
    (-58, 405), (-62, 422), (-66, 440), (-72, 455), (-81, 465), (-92, 470), (-103, 468), (-113, 460), (-121, 446),
    (-128, 426), (-134, 402), (-140, 375), (-144, 348), (-145, 322), (-141, 300), (-133, 282), (-125, 268),
    (-121, 256), (-123, 242), (-131, 222), (-143, 196), (-154, 166), (-161, 134), (-161, 104), (-153, 74),
    (-136, 45), (-108, 20), (-68, 5), (-25, 0),
])


def _cap_fender(m, g, lemn, contur_mm, posturi_mm, directie, departare=0.0245, tip="sigilata", grosime=0.0145, **optiuni):
    """A flat headstock with all its tuners on one side, a step lower than the fretboard, and the
    hollow that leads down to it from the nut. Returns the Cap and where the posts are."""
    cap = Cap(m, g, g.z_jos - 0.0003)
    cap.adauga(lemn, placa(mm(contur_mm), -grosime, 0, raza=0.0018, raza_jos=0.004))
    h = g.g_tastiera - 0.0002
    rampa = [(0.0042, 0), (0.0042, h), (0.007, 0.7 * h), (0.011, 0.36 * h), (0.016, 0.1 * h), (0.022, 0)]
    cap.adauga(lemn, loft([[(x, y, z) for y, z in rampa] for x in (-g.l_nut / 2, g.l_nut / 2)]))
    posturi = mm(posturi_mm)
    cap.chei(tip, [(x, y, directie, departare) for x, y in posturi], grosime, **optiuni)
    return cap, posturi


# an acoustic in a solid colour has its back and sides painted too; its neck stays wood
COLORATE = ("Olympic White", "Cherry", "Sea Foam Green", "Candy Apple Red", "Vintage White", "Ocean Blue", "Walnut")


def chitara_s():
    """A double-cutaway solid-body electric guitar: three single-coil pickups on a pickguard, a
    tremolo bridge, a bolt-on maple neck with six tuners in a row."""
    deschis = {"tastiera": "artar", "semne": "plastic_negru"}
    m = Model(
        finisaje("Sunburst", "Black", "Olympic White", "Candy Apple Red", "Sea Foam Green", "Ocean Blue", "Natural", "Cherry",
                 "Vintage White", "Walnut",
                 restul={"garda": "alb", "tastiera": "palisandru", "semne": "sidef"},
                 altfel={"Black": deschis, "Sea Foam Green": deschis, "Olympic White": {"garda": "carapace"},
                         "Natural": {**deschis, "garda": "plastic_negru"}, "Vintage White": {"garda": "menta"},
                         "Walnut": {"garda": "plastic_negru"}}),
        roluri={"capace": "alb", "butoane": "alb", "taste": "nichel"},
    )
    corp = contur_neted(S_CORP)
    z = 0.0225  # the body's front
    m.adauga("corp", placa(corp, -z, z, raza=0.011))
    m.contururi["corp"] = corp

    g = Gat(y_nut=0.793, scala=0.648, taste=22, l_nut=0.043, l_capat=0.0565, z_tastiera=z + 0.0098)
    gat(m, g, y_corp=0.4)
    y_pod = g.y_pod

    # pickguard: three layers, the black one in the middle shows as a line around its edge
    garda = rotunjeste(cale(
        mm([(45, 126), (53, 100), (66, 76), (86, 57), (108, 50), (124, 61), (135, 84), (141, 115), (139, 146), (131, 172),
            (117, 196), (103, 214), (97, 230), (98, 246), (103, 266), (110, 290), (115, 316), (117, 340), (113, 362),
            (105, 380), (96, 394), (88, 400), (81, 395), (76, 384), (71, 372), (64, 358), (54, 346), (42, 342), (29, 342)]),
        mm([(29, 342), (29, 333)]), mm([(29, 333), (-29, 333)]), mm([(-29, 333), (-29, 374)]),
        mm([(-29, 374), (-40, 375), (-50, 380), (-59, 393), (-65, 409), (-70, 426), (-76, 440), (-85, 447), (-95, 442),
            (-104, 428), (-112, 404), (-118, 376), (-122, 350), (-121, 322), (-115, 298), (-106, 278), (-99, 258),
            (-93, 238), (-83, 215), (-69, 193), (-54, 175), (-44, 166)]),
        mm([(-44, 166), (44, 165)]), mm([(44, 165), (45, 126)]),
    ), 0.004, 0.003)
    zg = z + 0.0024  # the pickguard's top
    m.adauga("plastic_negru", placa(garda, z, z + 0.0013, fara_fund=True))
    m.adauga("garda", placa(decaleaza(garda, -0.0007), z + 0.0013, zg, raza=0.0003, fara_fund=True))
    m.adauga("umbra", umbra(garda, z + 0.00008, 0.004, 0.42))
    suruburi(m, mm([(114, 60), (135, 116), (121, 184), (102, 250), (112, 338), (88, 392), (-85, 439), (-117, 350),
                    (-102, 268), (-62, 191), (56, 108)]), zg, raza=0.0021)

    for dy, unghi in [(0.160, 0), (0.098, 0), (0.041, -10)]:
        doza_single(m, 0, y_pod + dy, zg, unghi=unghi)
    for x, y in mm([(68, 152), (86, 113), (104, 74)]):
        for material, plasa in buton_control("fusta", x, y, zg):
            m.adauga(material, plasa)
        m.adauga("umbra", umbra(cerc(0.0124, (x, y), 28), zg + 0.00008, 0.005, 0.45))
    # pickup switch: a slot with a screw at each end, and the lever's plastic tip
    for material, plasa in [("metal_negru", placa(dreptunghi_rotunjit(0.026, 0.0022, 0.001), 0, 0.0002)),
                            ("crom", surub(-0.0205, 0, 0, 0.0021)), ("crom", surub(0.0205, 0, 0, 0.0021)),
                            ("crom", cutie((0.0016, 0.0016, 0.008), (0.006, 0, 0.004))),
                            ("butoane", placa(dreptunghi_rotunjit(0.0052, 0.0064, 0.0018, (0.006, 0)), 0.007, 0.0155, raza=0.0016))]:
        m.adauga(material, rotit(plasa, 119, (0.093, 0.2, zg)))
    # output jack: a metal dish sunk into the front
    jack = (0.07, 0.047, z)
    for material, plasa in [("crom", placa(elipsa(0.027, 0.0138), 0, 0.0013, raza=0.0006)),
                            ("metal_negru", placa(elipsa(0.0125, 0.0082, (0.004, 0)), 0.0013, 0.0015)),
                            ("crom", cilindru(0.0048, 0.003, (0.006, 0, 0.002), axa="z", sectiuni=18)),
                            ("crom", surub(-0.021, 0, 0.0013, 0.0019)), ("crom", surub(0.021, 0, 0.0013, 0.0019)),
                            ("umbra", umbra(elipsa(0.027, 0.0138), 0.00008, 0.003, 0.4))]:
        m.adauga(material, rotit(plasa, -42, jack))

    x_corzi = np.linspace(-0.0263, 0.0263, 6)
    z_corzi = g.z_tastiera + 0.0045
    punte_tremolo(m, y_pod, z, z_corzi, x_corzi)
    # the shade of the neck on the body and on the pickguard
    m.adauga("umbra", umbra([(-g.latime(0.4) / 2, 0.4), (-g.l_capat / 2, g.y_capat), (g.l_capat / 2, g.y_capat),
                             (g.latime(0.358) / 2, 0.358), (g.latime(0.4) / 2, 0.4)], zg + 0.00012, 0.007, 0.4))

    cap, posturi = _cap_fender(
        m, g, "artar",
        cale([(21.5, -8), (21.5, 0)],
             [(21.5, 0), (22.5, 12), (25, 28), (29, 50), (32, 72), (33.5, 95), (34, 112), (36, 124), (42, 133), (52, 142),
              (60, 154), (62, 168), (57, 181), (47, 190), (34, 193), (22, 190), (13, 181), (6, 162)],
             [(6, 162), (-29.5, 34)], [(-29.5, 34), (-27.5, 20), (-23, 8), (-21.5, 0)],
             [(-21.5, 0), (-21.5, -8)], [(-21.5, -8), (21.5, -8)]),
        [(-16.0 + 6.75 * i, 39.2 + 24.1 * i) for i in range(6)], directie=164.3)
    for x, y in mm([(8.5, 92), (15, 117)]):  # string trees: they press the thin strings down behind the nut
        cap.adauga("crom", cilindru(0.0032, 0.0042, (x, y, 0.0021), axa="z", sectiuni=14))
    corzi(m, g, x_corzi, y_pod, z_corzi, [cap.punct(x, y, 0.0055) for x, y in posturi], RAZE_6, OTEL_6)

    # strap buttons, and on the back the plate the neck's four screws go through
    m.adauga("crom", buton_curea((0.015, 0, 0), (0, -1, 0)))
    p, n = pe_margine(corp, mm((-92, 470)))
    m.adauga("crom", buton_curea((*p, 0), (*n, 0)))
    m.adauga("crom", placa(dreptunghi_rotunjit(0.051, 0.064, 0.006, (0, 0.366)), -z - 0.002, -z, raza=0, raza_jos=0.0006))
    for x, y in [(-0.019, 0.341), (0.019, 0.341), (-0.019, 0.391), (0.019, 0.391)]:
        m.adauga("crom", surub(x, y, -z - 0.002, 0.003).roteste(180, [0, 1, 0], (x, y, -z - 0.002)))
    m.adauga("alb", placa(dreptunghi_rotunjit(0.094, 0.15, 0.012, (0, y_pod + 0.045)), -z - 0.0016, -z, raza=0, raza_jos=0.0004))
    return m


def _cap_inclinat(m, g, contur, posturi, lemn, fata="negru_lucios", inclinare=17.0, grosime=0.0148, tip="vintage",
                  departare=0.022, **optiuni):
    """A headstock that leans back from the nut, with tuners down both sides and a dark veneer on
    its face. Returns the Cap and its posts in the strings' order."""
    cap = Cap(m, g, g.z_jos, inclinare)
    cap.adauga(lemn, placa(contur, -grosime, -0.0012 if fata else 0, raza=0 if fata else 0.001, raza_jos=0.003))
    if fata:
        cap.adauga(fata, placa(decaleaza(contur, -0.0004), -0.0012, 0, raza=0.0004, fara_fund=True))
    cap.chei(tip, [(x, y, 0 if x > 0 else 180, departare) for x, y in posturi], grosime, **optiuni)
    stanga = sorted([q for q in posturi if q[0] < 0], key=lambda q: q[1])
    dreapta = sorted([q for q in posturi if q[0] > 0], key=lambda q: -q[1])
    return cap, [tuple(q) for q in stanga + dreapta]


def _cap_carte(m, g, lemn, **optiuni):
    """The "open book" headstock of single-cut and SG-style guitars, with the bell-shaped cover of
    the truss rod's nut."""
    contur = simetric(mm([(0, -6), (21.5, -6), (21.5, 0)]),
                      mm([(21.5, 0), (24.5, 12), (31, 30), (36, 62), (38.5, 100), (40, 138), (40.5, 164)]),
                      mm([(40.5, 164), (34, 173), (23, 177), (11, 173), (0, 165)]))
    cap, posturi = _cap_inclinat(m, g, contur, mm([(-27, 38), (-29.5, 77.5), (-32, 117), (27, 38), (29.5, 77.5), (32, 117)]),
                                 lemn, **optiuni)
    capac = contur_neted(oglinda(mm([(0, 7), (6, 8), (8.5, 13), (10.5, 28), (12.5, 40), (10, 47), (0, 50)])), pe_segment=6)
    cap.adauga("crem", placa(decaleaza(capac, 0.0009), 0, 0.0007, fara_fund=True))
    cap.adauga("plastic_negru", placa(capac, 0, 0.0015, raza=0.0004, fara_fund=True))
    for y in (0.012, 0.044):
        cap.adauga("crom", surub(0, y, 0.0015, 0.0014, 8))
    return cap, posturi


def _comutator(tip="crem"):
    """A three-way toggle switch, as (material, piece) pairs, standing on the ground at the origin."""
    return [("nichel", cupola([(0.0068, 0), (0.0068, 0.0024), (0.004, 0.003), (0, 0.003)], sectiuni=12)),
            ("nichel", tub((0, 0, 0.002), (0.002, 0.0026, 0.0125), 0.0015, 8)),
            (tip, sfera(0.0031, (0.0024, 0.0031, 0.0145), 1))]


LP_CORP = mm([
    (0, 0), (45, 1), (90, 9), (128, 28), (152, 58), (163, 92), (165, 125), (160, 155), (147, 184), (129, 210), (111, 234),
    (98, 254), (92, 272), (93, 290), (99, 308), (107, 326), (113, 346), (114, 366), (110, 384), (104, 398), (97, 404),
    (88, 400), (76, 389), (62, 378), (48, 371), (37, 370), (30, 376), (28.5, 390), (27, 437), (0, 439), (-27, 437),
    (-50, 435), (-74, 428), (-95, 414), (-108, 394), (-114, 370), (-112, 346), (-105, 322), (-97, 298), (-92, 274),
    (-94, 254), (-104, 234), (-122, 210), (-141, 184), (-156, 156), (-164, 125), (-163, 92), (-152, 58), (-128, 28),
    (-90, 9), (-45, 1),
])


def chitara_lp():
    """A single-cutaway electric guitar with a carved top and a cream binding around it: two
    humbuckers, a tune-o-matic bridge and a stop tailpiece, a glued-in neck leaning back, three
    tuners on each side of the headstock."""
    negru = {"rame": "plastic_negru", "garda": "plastic_negru", "butoane": "plastic_negru"}
    m = Model(
        finisaje("Sunburst", "Gold Top", "Black", "Vintage White", "Wine Red", "Cherry", "Olympic White", "Natural",
                 "Sea Foam Green", "Candy Apple Red", "Ocean Blue", "Walnut", piese=("corp", "spate"),
                 restul={"rame": "crem", "garda": "crem", "butoane": "chihlimbar"},
                 altfel={"Sunburst": {"corp": "Sunburst flacari", "spate": "mahon"}, "Gold Top": {"spate": "mahon"},
                         "Natural": {"corp": "Flacari miere", "spate": "mahon"}, "Black": negru, "Vintage White": negru,
                         "Olympic White": negru, "Ocean Blue": negru}),
        roluri={"capace": "nichel", "taste": "nichel", "tastiera": "palisandru", "semne": "sidef"},
    )
    corp = contur_neted(LP_CORP)
    z_spate, z_rama, z_sus = -0.026, 0.022, 0.03  # the back, the top's edge, the top's highest
    fata = Fata(z_sus, corp, 0.048, z_sus - z_rama)
    m.adauga("spate", placa(corp, z_spate, z_rama - 0.006, raza=0, raza_jos=0.004))
    m.adauga("crem", placa(corp, z_rama - 0.006, z_rama + 0.0002, gauri=[decaleaza(corp, -0.0018)]))  # the binding
    m.adauga("corp", placa(decaleaza(corp, -0.0015), z_rama - 0.003, z_sus, bombat=(0.048, z_sus - z_rama), fara_fund=True))
    m.contururi["corp"] = corp

    g = Gat(y_nut=0.818, scala=0.628, taste=22, l_nut=0.043, l_capat=0.0565, z_tastiera=z_sus + 0.0062, raza_tastiera=0.305,
            grosime=(0.021, 0.0235), inclinare=2.2, y_pivot=0.366)
    gat(m, g, y_corp=0.439, lemn="spate", calcai=0.055, calcai_patrat=5, tranzitie=0.045,
        semne=(1, 3, 5, 7, 9, 12, 15, 17, 19, 21), tip_semne="trapeze", binding="crem")
    y_pod = g.y_pod

    for y in (y_pod + 0.036, 0.334):
        doza_humbucker(m, 0, y, z_sus, capac="capace", rama="rame", inaltime_rama=0.0045, adanc=0.004)
    x_corzi = np.linspace(-0.026, 0.026, 6)
    z_corzi = g.z_corzi(y_pod)
    punte_tom(m, y_pod, z_sus, z_corzi, x_corzi)
    z_cordar = cordar_bara(m, y_pod - 0.04, z_sus)

    for x, y in mm([(76, 150), (116, 122), (52, 96), (92, 68)]):
        for material, plasa in buton_control("joben", 0, 0, 0):
            m.adauga(material, fata.pune(plasa, x, y))
        m.adauga("umbra", fata.pune(umbra(cerc(0.0135, puncte=28), 0.0001, 0.005, 0.45), x, y))
    m.adauga("rame", fata.pune(placa(cerc(0.0165, puncte=32), 0, 0.0009, fara_fund=True), -0.078, 0.372))
    for material, plasa in _comutator():
        m.adauga(material, fata.pune(plasa, -0.078, 0.372, 0.0009))
    # the pickguard stands a little above the top, by the pickups
    garda = rotunjeste(cale(
        mm([(46, 357), (46, 214)]),
        mm([(46, 214), (58, 206), (70, 213), (78, 232), (80, 254), (80, 276), (82, 298), (88, 318), (94, 338), (91, 353),
            (80, 361), (64, 365), (52, 362), (46, 357)]),
    ), 0.003)
    m.adauga("garda", placa(garda, z_sus + 0.0042, z_sus + 0.0062, raza=0.0005))
    m.adauga("umbra", umbra(garda, z_sus + 0.0002, 0.009, 0.3))

    cap, posturi = _cap_carte(m, g, "spate")
    corzi(m, g, x_corzi, y_pod, z_corzi, [cap.punct(x, y, 0.0055) for x, y in posturi], RAZE_6, OTEL_6,
          dupa_pod=[(x, y_pod - 0.036, z_cordar) for x in x_corzi])

    m.adauga("crom", buton_curea((0, 0, 0), (0, -1, 0)))
    punct, normala = pe_margine(corp, mm((-95, 414)))
    m.adauga("crom", buton_curea((*punct, 0), (*normala, 0)))
    punct, normala = pe_margine(corp, mm((152, 58)))  # the output jack, on a square plate on the side
    m.adauga("rame", pe_rama(placa(dreptunghi_rotunjit(0.035, 0.035, 0.003), 0, 0.0016, raza=0.0005), punct, normala, -0.003))
    m.adauga("nichel", pe_rama(cupola([(0.0062, 0.0016), (0.0062, 0.0036), (0.0036, 0.0036), (0.0034, 0.002), (0, 0.002)], sectiuni=12),
                               punct, normala, -0.003))
    return m


SG_DREAPTA = mm([(0, 0), (50, 1), (95, 11), (130, 31), (153, 62), (163, 98), (162, 134), (152, 166), (136, 192), (120, 212),
                 (110, 232), (108, 254), (112, 276), (119, 300), (126, 326), (131, 352), (131, 374), (126, 390), (118, 398)])
SG_STANGA = mm([(-124, 412), (-132, 402), (-136, 384), (-135, 358), (-129, 330), (-121, 304), (-113, 278), (-108, 254),
                (-110, 232), (-120, 212), (-136, 192), (-152, 166), (-162, 134), (-163, 98), (-153, 62), (-130, 31),
                (-95, 11), (-50, 1), (0, 0)])


def chitara_sg():
    """A thin double-cutaway electric guitar with pointed horns and bevelled edges: two humbuckers,
    a tune-o-matic bridge and a stop tailpiece, a glued-in neck, a small black pickguard."""
    m = Model(
        finisaje("Cherry", "Black", "Vintage White", "Walnut", "Sunburst", "Olympic White", "Natural", "Sea Foam Green",
                 "Candy Apple Red", "Ocean Blue"),
        roluri={"capace": "nichel", "taste": "nichel", "tastiera": "palisandru", "semne": "sidef", "rame": "plastic_negru",
                "garda": "plastic_negru", "butoane": "plastic_negru"},
    )
    corp = rotunjeste(cale(
        SG_DREAPTA,  # up the treble side to the tip of its horn
        mm([(118, 398), (108, 386), (94, 368), (78, 352), (60, 343), (44, 341), (33, 344), (29, 349)]),
        mm([(29, 349), (-29, 349)]),
        mm([(-29, 349), (-44, 345), (-62, 349), (-80, 360), (-98, 378), (-113, 398), (-124, 412)]),
        SG_STANGA,
    ), 0.003, 0.002)
    z = 0.0175
    m.adauga("corp", placa(corp, -z, z, raza=(0.011, 0.0055), tesit=True))
    m.contururi["corp"] = corp

    g = Gat(y_nut=0.763, scala=0.628, taste=22, l_nut=0.043, l_capat=0.0565, z_tastiera=z + 0.0075, raza_tastiera=0.305,
            grosime=(0.0205, 0.0225), inclinare=1.8, y_pivot=0.304)
    gat(m, g, y_corp=0.347, lemn="corp", calcai=0.041, calcai_patrat=5, tranzitie=0.04,
        semne=(3, 5, 7, 9, 12, 15, 17, 19, 21), tip_semne="trapeze", binding="crem")
    y_pod = g.y_pod

    for y in (y_pod + 0.036, 0.279):
        doza_humbucker(m, 0, y, z, capac="capace", rama="rame", inaltime_rama=0.004)
    x_corzi = np.linspace(-0.026, 0.026, 6)
    z_corzi = g.z_corzi(y_pod)
    punte_tom(m, y_pod, z, z_corzi, x_corzi)
    z_cordar = cordar_bara(m, y_pod - 0.04, z)

    garda = rotunjeste(cale(
        mm([(47, 322), (47, 190)]),
        mm([(47, 190), (56, 182), (70, 186), (84, 204), (93, 228), (94, 254), (98, 276), (106, 300), (111, 322), (108, 338),
            (100, 346), (86, 338), (70, 329), (54, 324), (47, 322)]),
    ), 0.0025)
    m.adauga("garda", placa(garda, z, z + 0.002, raza=0.0005, fara_fund=True))
    m.adauga("umbra", umbra(garda, z + 0.0001, 0.004, 0.35))
    suruburi(m, mm([(52, 196), (88, 222), (104, 304), (100, 338), (52, 318)]), z + 0.002, raza=0.0019)

    for x, y in mm([(70, 128), (104, 108), (58, 84), (92, 62)]):
        for material, plasa in buton_control("joben", x, y, z):
            m.adauga(material, plasa)
        m.adauga("umbra", umbra(cerc(0.0135, (x, y), 28), z + 0.0001, 0.005, 0.45))
    for material, plasa in _comutator("crem"):
        m.adauga(material, plasa.muta((0.124, 0.08, z)))
    m.adauga("nichel", cupola([(0.0068, 0), (0.0068, 0.002), (0.0038, 0.002), (0.0036, 0.0006), (0, 0.0006)], (0.106, 0.034, z), 12))

    cap, posturi = _cap_carte(m, g, "corp")
    corzi(m, g, x_corzi, y_pod, z_corzi, [cap.punct(x, y, 0.0055) for x, y in posturi], RAZE_6, OTEL_6,
          dupa_pod=[(x, y_pod - 0.036, z_cordar) for x in x_corzi])
    m.adauga("crom", buton_curea((0, 0, 0), (0, -1, 0)))
    m.adauga("crom", buton_curea((0, 0.33, -z), (0, 0, -1)))  # the other strap button sits on the back, behind the neck
    return m


T_CORP = mm([
    (0, 0), (50, 1), (98, 10), (134, 32), (154, 64), (162, 100), (160, 136), (150, 170), (135, 200), (121, 226), (113, 250),
    (112, 272), (117, 294), (123, 314), (126, 334), (123, 352), (115, 366), (103, 375), (90, 377), (78, 371), (68, 360),
    (59, 347), (49, 336), (39, 330), (31, 333), (29, 345), (28, 370), (26.5, 396), (0, 400), (-26.5, 398), (-45, 401),
    (-70, 400), (-95, 394), (-117, 381), (-134, 361), (-144, 336), (-146, 312), (-142, 290), (-132, 272), (-121, 258),
    (-115, 244), (-116, 228), (-123, 208), (-136, 182), (-150, 152), (-160, 118), (-161, 86), (-152, 56), (-132, 29),
    (-98, 9), (-50, 1),
])


def chitara_t():
    """A single-cutaway slab-bodied electric guitar: a bridge plate that holds the slanted bridge
    pickup and three brass saddles, a small metal-covered neck pickup, the controls on a metal
    plate, a bolt-on maple neck with six tuners in a row."""
    inchis = {"tastiera": "palisandru", "semne": "sidef"}
    m = Model(
        finisaje("Butterscotch", "Sunburst", "Black", "Olympic White", "Sea Foam Green", "Natural", "Cherry", "Candy Apple Red",
                 "Vintage White", "Ocean Blue", "Walnut",
                 restul={"garda": "alb", "tastiera": "artar", "semne": "plastic_negru"},
                 altfel={"Butterscotch": {"garda": "plastic_negru"}, "Natural": {"garda": "plastic_negru"}, "Sunburst": inchis,
                         "Olympic White": {**inchis, "garda": "carapace"}, "Cherry": inchis, "Ocean Blue": inchis,
                         "Vintage White": {**inchis, "garda": "menta"}, "Walnut": {**inchis, "garda": "plastic_negru"}}),
        roluri={"taste": "nichel"},
    )
    corp = contur_neted(T_CORP)
    z = 0.0222
    m.adauga("corp", placa(corp, -z, z, raza=0.0035))
    m.contururi["corp"] = corp

    g = Gat(y_nut=0.795, scala=0.648, taste=21, l_nut=0.042, l_capat=0.056, z_tastiera=z + 0.0098, raza_tastiera=0.241)
    gat(m, g, y_corp=0.4)
    y_pod = g.y_pod

    garda = rotunjeste(cale(
        mm([(29, 328), (33, 322), (42, 321), (54, 327), (66, 340), (75, 353), (83, 361), (92, 366), (101, 364), (109, 357),
            (114, 347), (116, 334), (113, 316), (107, 297), (103, 274), (103, 252), (100, 234), (95, 225), (89, 222)]),
        mm([(89, 222), (56, 222)]), mm([(56, 222), (50, 226), (45, 231), (43, 236)]), mm([(43, 236), (-43, 236)]),
        mm([(-43, 236), (-58, 232), (-76, 226), (-92, 226), (-102, 236), (-106, 252), (-117, 272), (-130, 292),
            (-134, 314), (-133, 336), (-126, 356), (-112, 372), (-92, 383), (-68, 388), (-45, 389), (-29, 387)]),
        mm([(-29, 387), (-29, 328)]), mm([(-29, 328), (29, 328)]),
    ), 0.003, 0.003)
    zg = z + 0.0016
    m.adauga("garda", placa(garda, z, zg, raza=0.0004, fara_fund=True))
    m.adauga("umbra", umbra(garda, z + 0.00008, 0.004, 0.4))
    suruburi(m, mm([(38, 318), (98, 360), (104, 240), (-50, 228), (-100, 240), (-128, 330), (-90, 378), (-36, 382)]), zg, raza=0.0021)

    # the neck pickup under its metal cover
    doza = dreptunghi_rotunjit(0.0655, 0.018, 0.009, (0, y_pod + 0.158), pe_colt=8)
    m.adauga("crom", placa(doza, zg, zg + 0.0082, raza=0.0022, fara_fund=True))
    m.adauga("umbra", umbra(doza, zg + 0.00008, 0.0045, 0.45))
    suruburi(m, [(-0.0385, y_pod + 0.158), (0.0385, y_pod + 0.158)], zg, raza=0.0019)

    x_corzi = np.linspace(-0.027, 0.027, 6)
    z_corzi = g.z_tastiera + 0.0045
    punte_t(m, y_pod, z, z_corzi, x_corzi)

    # the control plate: a pickup switch and two knurled knobs
    panou = dreptunghi_rotunjit(0.033, 0.16, 0.009, (0.0725, 0.142), pe_colt=6)
    zp = z + 0.0016
    m.adauga("crom", placa(panou, z, zp, raza=0.0004, fara_fund=True))
    m.adauga("umbra", umbra(panou, z + 0.00008, 0.004, 0.42))
    suruburi(m, [(0.0725, 0.069), (0.0725, 0.215)], zp, raza=0.0021)
    for y in (0.136, 0.092):
        for material, plasa in buton_control("metal", 0.0725, y, zp):
            m.adauga(material, plasa)
    m.adauga("metal_negru", placa(dreptunghi_rotunjit(0.0022, 0.026, 0.001, (0.0725, 0.184)), zp, zp + 0.0002))
    m.adauga("crom", cutie((0.0016, 0.0016, 0.008), (0.0725, 0.19, zp + 0.004)))
    m.adauga("plastic_negru", cupola([(0.0036, 0.006), (0.0036, 0.0148), (0.0028, 0.0158), (0, 0.0158)], (0.0725, 0.19, zp), 12))
    punct, normala = pe_margine(corp, mm((160, 112)))  # the output jack: a metal cup in the body's side
    m.adauga("crom", pe_rama(cupola([(0.0115, 0), (0.0108, 0.0014), (0.0068, 0.0014), (0.0056, 0.0002), (0, 0.0002)], sectiuni=16),
                             punct, normala, 0))

    cap, posturi = _cap_fender(
        m, g, "artar",
        cale([(21, -8), (21, 0)],
             [(21, 0), (21.5, 14), (23, 32), (24.5, 60), (25.5, 90), (26.5, 116), (29, 134), (35, 146), (39, 158), (38, 170),
              (31, 180), (20, 183), (10, 177), (4, 165)],
             [(4, 165), (-28.5, 30)], [(-28.5, 30), (-27, 18), (-23, 7), (-21, 0)],
             [(-21, 0), (-21, -8)], [(-21, -8), (21, -8)]),
        [(-16.0 + 6.75 * i, 39.2 + 24.1 * i) for i in range(6)], directie=166.4, tip="vintage", buton="nichel", grosime=0.0142)
    cap.adauga("crom", cupola([(0.0048, 0.0024), (0.0048, 0.0036), (0.004, 0.0042), (0, 0.0042)], (0.0118, 0.104, 0), 12))
    corzi(m, g, x_corzi, y_pod, z_corzi, [cap.punct(x, y, 0.0055) for x, y in posturi], RAZE_6, OTEL_6,
          dupa_pod=[(x, y_pod - 0.021, z + 0.003) for x in x_corzi])

    m.adauga("crom", buton_curea((0, 0, 0), (0, -1, 0)))
    punct, normala = pe_margine(corp, mm((-134, 361)))
    m.adauga("crom", buton_curea((*punct, 0), (*normala, 0)))
    m.adauga("crom", placa(dreptunghi_rotunjit(0.051, 0.064, 0.006, (0, 0.366)), -z - 0.002, -z, raza=0, raza_jos=0.0006))
    for x, y in [(-0.019, 0.341), (0.019, 0.341), (-0.019, 0.391), (0.019, 0.391)]:
        m.adauga("crom", surub(x, y, -z - 0.002, 0.003).roteste(180, [0, 1, 0], (x, y, -z - 0.002)))
    return m


P_CORP = mm([
    (15, 0), (62, 4), (108, 18), (142, 43), (161, 76), (169, 112), (166, 146), (155, 176), (140, 200), (128, 217), (123, 232),
    (123, 249), (127, 268), (134, 291), (140, 316), (142, 342), (139, 366), (132, 389), (123, 408), (113, 423), (103, 432),
    (94, 433), (86, 427), (80, 416), (75, 402), (69, 387), (61, 374), (51, 366), (40, 364), (32, 369), (29, 390), (27, 408),
    (0, 411), (-27, 408), (-30, 402), (-36, 396), (-47, 395), (-55, 402), (-61, 416), (-65, 436), (-69, 458), (-74, 478),
    (-82, 495), (-92, 506), (-103, 510), (-113, 504), (-121, 490), (-128, 468), (-134, 440), (-140, 408), (-146, 374),
    (-149, 340), (-146, 312), (-138, 290), (-130, 274), (-126, 260), (-128, 246), (-136, 226), (-148, 200), (-159, 170),
    (-166, 138), (-166, 106), (-158, 75), (-140, 46), (-111, 20), (-70, 5), (-26, 0),
])


def _cap_bas(m, g, lemn="artar", metal="crom"):
    """The long headstock of a four-string bass, its big tuners in a row."""
    return _cap_fender(
        m, g, lemn,
        cale([(20.6, -8), (20.6, 0)],
             [(20.6, 0), (22, 18), (25.5, 44), (30, 76), (34, 108), (37, 134), (41, 152), (50, 166), (60, 180), (66, 196),
              (63, 212), (52, 223), (37, 226), (23, 220), (13, 208), (8, 196)],
             [(8, 196), (-33, 38)], [(-33, 38), (-31, 22), (-26, 8), (-20.6, 0)],
             [(-20.6, 0), (-20.6, -8)], [(-20.6, -8), (20.6, -8)]),
        [(-15 + 10.2 * i, 50 + 39.5 * i) for i in range(4)], directie=165.5, departare=0.031, tip="bas", grosime=0.015,
        metal=metal)


def bas_p():
    """A four-string bass with a split pickup, a large pickguard that also carries the two knobs
    and the jack, a bolt-on maple neck and four big tuners in a row."""
    inchis = {"tastiera": "palisandru", "semne": "sidef"}
    m = Model(
        finisaje("Sunburst", "Black", "Olympic White", "Sea Foam Green", "Candy Apple Red", "Ocean Blue", "Natural", "Cherry",
                 "Vintage White", "Walnut",
                 restul={"garda": "alb", "tastiera": "artar", "semne": "plastic_negru"},
                 altfel={"Sunburst": {**inchis, "garda": "carapace"}, "Olympic White": {**inchis, "garda": "carapace"},
                         "Candy Apple Red": inchis, "Ocean Blue": inchis, "Natural": {"garda": "plastic_negru"}, "Cherry": inchis,
                         "Vintage White": {**inchis, "garda": "menta"}, "Walnut": {**inchis, "garda": "plastic_negru"}}),
        roluri={"taste": "nichel"},
    )
    corp = contur_neted(P_CORP)
    z = 0.022
    m.adauga("corp", placa(corp, -z, z, raza=0.011))
    m.contururi["corp"] = corp

    g = Gat(y_nut=0.922, scala=0.864, taste=20, l_nut=0.0413, l_capat=0.0635, z_tastiera=z + 0.0105, raza_tastiera=0.241,
            grosime=(0.0215, 0.0245))
    gat(m, g, y_corp=0.411, calcai=0.027)
    y_pod = g.y_pod

    garda = rotunjeste(cale(
        mm([(40, 120), (50, 96), (64, 72), (84, 54), (108, 48), (128, 60), (140, 86), (146, 118), (144, 150), (134, 178),
            (120, 200), (108, 216), (102, 232), (102, 250), (106, 270), (113, 294), (119, 318), (121, 342), (118, 366),
            (111, 386), (102, 402), (95, 410), (89, 408), (84, 398), (79, 384), (72, 368), (62, 354), (50, 346), (38, 344),
            (31, 348)]),
        mm([(31, 348), (31, 335)]), mm([(31, 335), (-31, 335)]), mm([(-31, 335), (-31, 384)]),
        mm([(-31, 384), (-42, 384), (-52, 390), (-60, 404), (-66, 424), (-71, 446), (-77, 466), (-85, 480), (-94, 484),
            (-102, 476), (-108, 458), (-114, 432), (-120, 402), (-125, 372), (-127, 344), (-124, 320), (-116, 300),
            (-108, 282), (-100, 262), (-92, 240), (-80, 216), (-64, 190), (-50, 170), (-44, 160)]),
        mm([(-44, 160), (40, 158)]), mm([(40, 158), (40, 120)]),
    ), 0.004, 0.003)
    zg = z + 0.0024
    m.adauga("plastic_negru", placa(garda, z, z + 0.0013, fara_fund=True))
    m.adauga("garda", placa(decaleaza(garda, -0.0007), z + 0.0013, zg, raza=0.0003, fara_fund=True))
    m.adauga("umbra", umbra(garda, z + 0.00008, 0.004, 0.42))
    suruburi(m, mm([(46, 112), (86, 60), (126, 66), (142, 124), (126, 186), (104, 252), (117, 340), (95, 402), (-93, 476),
                    (-122, 344), (-104, 270), (-62, 194), (-20, 166), (24, 166)]), zg, raza=0.0021)

    doza_p(m, 0, y_pod + 0.138, zg)
    for x, y in mm([(84, 128), (104, 96)]):
        for material, plasa in buton_control("plat", x, y, zg):
            m.adauga(material, plasa)
        m.adauga("umbra", umbra(cerc(0.0102, (x, y), 24), zg + 0.00008, 0.005, 0.45))
    m.adauga("crom", cupola([(0.0068, 0), (0.0068, 0.002), (0.0038, 0.002), (0.0036, 0.0006), (0, 0.0006)], (0.118, 0.068, zg), 12))

    x_corzi = np.linspace(-0.0285, 0.0285, 4)
    z_corzi = g.z_tastiera + 0.005
    punte_bas(m, y_pod, z, z_corzi, x_corzi)
    m.adauga("umbra", umbra([(-g.latime(0.411) / 2, 0.411), (-g.l_capat / 2, g.y_capat), (g.l_capat / 2, g.y_capat),
                             (g.latime(0.366) / 2, 0.366), (g.latime(0.411) / 2, 0.411)], zg + 0.00012, 0.007, 0.4))

    cap, posturi = _cap_bas(m, g)
    cap.adauga("crom", cupola([(0.0075, 0.003), (0.0075, 0.0042), (0.006, 0.005), (0, 0.005)], (0.0165, 0.152, 0), 14))
    corzi(m, g, x_corzi, y_pod, z_corzi, [cap.punct(x, y, 0.009) for x, y in posturi], RAZE_BAS, ["corzi_infasurate"] * 4,
          dupa_pod=[(x, y_pod - 0.032, z + 0.006) for x in x_corzi])

    m.adauga("crom", buton_curea((0.015, 0, 0), (0, -1, 0)))
    punct, normala = pe_margine(corp, mm((-103, 510)))
    m.adauga("crom", buton_curea((*punct, 0), (*normala, 0)))
    m.adauga("crom", placa(dreptunghi_rotunjit(0.051, 0.064, 0.006, (0, 0.375)), -z - 0.002, -z, raza=0, raza_jos=0.0006))
    for x, y in [(-0.019, 0.35), (0.019, 0.35), (-0.019, 0.4), (0.019, 0.4)]:
        m.adauga("crom", surub(x, y, -z - 0.002, 0.003).roteste(180, [0, 1, 0], (x, y, -z - 0.002)))
    return m


BAS_MODERN_CORP = mm([
    (12, 0), (55, 4), (98, 17), (130, 40), (149, 72), (156, 106), (153, 138), (143, 166), (130, 190), (120, 208), (116, 224),
    (117, 242), (122, 262), (128, 284), (132, 308), (131, 332), (125, 354), (115, 372), (104, 384), (94, 388), (85, 383),
    (79, 372), (73, 357), (65, 338), (55, 320), (44, 308), (35, 304), (30, 310), (28, 330), (27, 348), (0, 351), (-27, 348),
    (-31, 343), (-38, 339), (-48, 341), (-55, 350), (-60, 366), (-64, 388), (-68, 412), (-74, 434), (-83, 452), (-94, 463),
    (-105, 464), (-114, 455), (-121, 438), (-127, 412), (-132, 382), (-136, 350), (-137, 320), (-133, 296), (-126, 278),
    (-120, 264), (-118, 250), (-121, 234), (-130, 212), (-141, 186), (-150, 156), (-155, 124), (-153, 94), (-144, 66),
    (-126, 40), (-98, 18), (-60, 5), (-22, 0),
])


def bas_modern():
    """A modern four-string bass: a slim body with deep cutaways and no pickguard, two covered
    pickups, black hardware, 24 frets and a small headstock with two tuners on each side."""
    m = Model(
        finisaje("Black", "Candy Apple Red", "Ocean Blue", "Olympic White", "Natural", "Sunburst", "Cherry", "Sea Foam Green",
                 "Vintage White", "Walnut"),
        roluri={"taste": "nichel", "tastiera": "palisandru", "semne": "sidef"},
    )
    corp = contur_neted(BAS_MODERN_CORP)
    z = 0.02
    m.adauga("corp", placa(corp, -z, z, raza=0.012))
    m.contururi["corp"] = corp

    g = Gat(y_nut=0.924, scala=0.864, taste=24, l_nut=0.038, l_capat=0.062, z_tastiera=z + 0.0105, raza_tastiera=0.25,
            grosime=(0.0205, 0.0235))
    gat(m, g, y_corp=0.351, lemn="artar", calcai=0.026, calcai_patrat=8)
    y_pod = g.y_pod

    for dy in (0.055, 0.135):
        doza_bara(m, 0, y_pod + dy, z)
    for x, y in mm([(66, 112), (94, 96), (80, 66), (108, 52)]):
        m.adauga("metal_negru", cupola([(0.0092, 0), (0.0092, 0.011), (0.0082, 0.0122), (0, 0.0124)], (x, y, z), 20))
        m.adauga("umbra", umbra(cerc(0.0092, (x, y), 24), z + 0.00008, 0.005, 0.45))
    m.adauga("metal_negru", cupola([(0.0045, 0), (0.0045, 0.002), (0.0015, 0.002), (0.0012, 0.009), (0, 0.009)], (0.05, 0.084, z), 10))
    punct, normala = pe_margine(corp, mm((149, 72)))
    m.adauga("metal_negru", pe_rama(cupola([(0.0105, 0), (0.0098, 0.0014), (0.0062, 0.0014), (0.005, 0.0002), (0, 0.0002)], sectiuni=14),
                                    punct, normala, 0))

    x_corzi = np.linspace(-0.0285, 0.0285, 4)
    z_corzi = g.z_tastiera + 0.005
    punte_bas(m, y_pod, z, z_corzi, x_corzi, metal="metal_negru")
    m.adauga("umbra", umbra([(-g.latime(0.351) / 2, 0.351), (-g.l_capat / 2, g.y_capat), (g.l_capat / 2, g.y_capat),
                             (g.latime(0.306) / 2, 0.306), (g.latime(0.351) / 2, 0.351)], z + 0.00012, 0.007, 0.4))

    contur = simetric(mm([(0, -8), (19, -8), (19, 0)]),
                      mm([(19, 0), (23, 14), (31, 36), (38, 70), (40, 108), (36, 140), (26, 158), (12, 166), (0, 167)]))
    cap, posturi = _cap_inclinat(m, g, contur, mm([(-25, 56), (-27.5, 112), (25, 56), (27.5, 112)]), "artar", fata="corp",
                                 inclinare=9, grosime=0.015, tip="bas", departare=0.027, metal="metal_negru")
    corzi(m, g, x_corzi, y_pod, z_corzi, [cap.punct(x, y, 0.009) for x, y in posturi], RAZE_BAS, ["corzi_infasurate"] * 4,
          dupa_pod=[(x, y_pod - 0.032, z + 0.006) for x in x_corzi])

    m.adauga("metal_negru", buton_curea((0.012, 0, 0), (0, -1, 0)))
    punct, normala = pe_margine(corp, mm((-105, 464)))
    m.adauga("metal_negru", buton_curea((*punct, 0), (*normala, 0)))
    return m


RAZE_ACUSTICA = [0.00068, 0.00055, 0.00043, 0.00033, 0.00024, 0.00021]


def _cutie_de_rezonanta(m, corp, z_spate, z_sus, y_gaura, raza_gaura, inele):
    """An acoustic guitar's sound box: the back and sides (the part "spate"), the top with its
    sound hole (the part "corp"), a cream binding around both edges, and the rings inlaid around
    the hole: `inele` are (from, to, material), measured out from the hole's edge."""
    m.adauga("spate", placa(corp, z_spate, z_sus - 0.003, raza=0, raza_jos=0.0025))
    m.adauga("crem", placa(corp, z_sus - 0.0045, z_sus + 0.0002, gauri=[decaleaza(corp, -0.002)]))
    m.adauga("crem", placa(decaleaza(corp, 0.0002), z_spate + 0.0025, z_spate + 0.0062, gauri=[decaleaza(corp, -0.0015)]))
    gaura = cerc(raza_gaura, (0, y_gaura), 56)
    m.adauga("corp", placa(decaleaza(corp, -0.0018), z_sus - 0.003, z_sus, gauri=[gaura], fara_fund=True))
    m.contururi["corp"] = corp
    # what shows through the hole: the dark inside, and the back's bare wood at the bottom
    m.adauga("gaura", inel(raza_gaura + 0.0005, raza_gaura + 0.003, 0.06, (0, y_gaura, z_sus - 0.033), axa="z", sectiuni=40))
    m.adauga("interior", cupola([(raza_gaura + 0.003, 0), (0, 0)], (0, y_gaura, z_sus - 0.062), 32))
    for de_la, pana_la, material in inele:
        m.adauga(material, saiba(raza_gaura + de_la, raza_gaura + pana_la, (0, y_gaura, z_sus + 0.00015)))


ACUSTICA_DREAPTA = mm([
    (0, 0), (50, 0), (100, 7), (145, 27), (176, 60), (193, 98), (198.5, 138), (194, 178), (181, 214), (164, 248), (149, 276),
    (140, 300), (137.5, 322), (139, 346), (143, 372), (146, 400), (146, 428), (142, 456), (130, 480), (108, 497), (75, 505),
    (38, 508), (0, 508),
])


def chitara_acustica():
    """A steel-string acoustic guitar with a large square-shouldered body (a "dreadnought"): a
    spruce top, a pin bridge, a tortoiseshell pickguard, a neck joined at the 14th fret."""
    m = Model(
        finisaje("Natural", "Sunburst", "Black", *COLORATE, piese=("corp",),
                 restul={"spate": "mahon", "gat": "mahon"},
                 altfel={"Natural": {"corp": "molid"}, "Sunburst": {"corp": "Sunburst tutun"},
                         "Black": {"spate": "Black", "gat": "Black"}, **{f: {"spate": f} for f in COLORATE}}),
        roluri={"taste": "nichel", "tastiera": "palisandru", "semne": "sidef", "garda": "carapace"},
    )
    corp = contur_neted(oglinda(ACUSTICA_DREAPTA))
    z_spate, z_sus = -0.055, 0.055
    y_gaura, raza_gaura = 0.361, 0.05
    _cutie_de_rezonanta(m, corp, z_spate, z_sus, y_gaura, raza_gaura,
                        [(0.004, 0.005, "rozeta"), (0.007, 0.0078, "crem"), (0.0078, 0.0122, "rozeta"), (0.0122, 0.013, "crem"),
                         (0.015, 0.016, "rozeta")])

    g = Gat(y_nut=0.8685, scala=0.65, taste=20, l_nut=0.043, l_capat=0.056, z_tastiera=z_sus + 0.006, raza_tastiera=0.4,
            g_tastiera=0.006, grosime=(0.021, 0.0235))
    gat(m, g, y_corp=0.508, lemn="gat", calcai=0.085, calcai_patrat=2.6, tranzitie=0.035, intra=0.004,
        semne=(3, 5, 7, 9, 12, 15, 17))
    y_pod = g.y_pod

    # the pickguard: it follows the sound hole on one side and swells towards the waist on the other
    arc = [(0.066 * np.cos(u), y_gaura + 0.066 * np.sin(u)) for u in np.radians(np.linspace(-95, 62, 14))]
    garda = rotunjeste(cale(arc, [arc[-1], (0.04, 0.427)],
                            np.vstack([mm([(40, 427), (66, 420), (90, 402), (106, 374), (114, 342), (114, 310), (106, 284),
                                           (90, 270), (68, 266), (44, 272), (20, 284)]), [arc[0]]])), 0.003)
    m.adauga("garda", placa(garda, z_sus, z_sus + 0.0007, fara_fund=True))
    m.adauga("umbra", umbra(garda, z_sus + 0.00008, 0.003, 0.3))

    x_corzi = np.linspace(-0.0275, 0.0275, 6)
    z_corzi, capete = punte_acustica(m, y_pod, z_sus, x_corzi)

    contur = simetric(mm([(0, -6), (21.5, -6), (21.5, 0)]), mm([(21.5, 0), (24, 10), (28.5, 24)]), mm([(28.5, 24), (35, 162)]),
                      mm([(35, 162), (20, 167), (0, 169)]))
    cap, posturi = _cap_inclinat(m, g, contur, mm([(-23.5, 42), (-25.5, 79.5), (-27.5, 117), (23.5, 42), (25.5, 79.5), (27.5, 117)]),
                                 "gat", fata="palisandru", inclinare=15, tip="sigilata", departare=0.0235)
    corzi(m, g, x_corzi, y_pod, z_corzi, [cap.punct(x, y, 0.0055) for x, y in posturi], RAZE_ACUSTICA,
          ["corzi_bronz"] * 4 + ["corzi"] * 2, dupa_pod=capete)
    m.adauga("crom", buton_curea((0, 0, 0), (0, -1, 0)))
    return m


CLASICA_DREAPTA = mm([
    (0, 0), (48, 0), (95, 7), (135, 26), (164, 58), (180, 96), (185, 135), (180, 172), (166, 206), (148, 236), (131, 262),
    (120, 286), (117.5, 308), (120, 332), (127, 358), (135, 384), (140, 410), (139, 436), (130, 460), (112, 478), (84, 487),
    (45, 490), (0, 490),
])


def chitara_clasica():
    """A classical guitar: nylon strings tied to the bridge, a wide flat fretboard with no
    markers, a neck joined at the 12th fret, and a slotted headstock with rollers."""
    m = Model(
        finisaje("Natural", "Cedar", "Black", "Sunburst", *COLORATE, piese=("corp",), restul={"spate": "mahon", "gat": "mahon"},
                 altfel={"Natural": {"corp": "molid"}, "Cedar": {"corp": "cedru"}, "Sunburst": {"corp": "Sunburst tutun"},
                         "Black": {"spate": "Black", "gat": "Black"}, **{f: {"spate": f} for f in COLORATE}}),
        roluri={"taste": "nichel", "tastiera": "palisandru"},
    )
    corp = contur_neted(oglinda(CLASICA_DREAPTA))
    z_spate, z_sus = -0.0475, 0.0475
    y_gaura, raza_gaura = 0.329, 0.043
    _cutie_de_rezonanta(m, corp, z_spate, z_sus, y_gaura, raza_gaura,
                        [(0.0025, 0.0032, "crem"), (0.0032, 0.007, "rozeta"), (0.0075, 0.0115, "chihlimbar"), (0.012, 0.0158, "rozeta"),
                         (0.0158, 0.0165, "crem")])

    g = Gat(y_nut=0.815, scala=0.65, taste=19, l_nut=0.052, l_capat=0.062, z_tastiera=z_sus + 0.006, raza_tastiera=0,
            g_tastiera=0.006, grosime=(0.022, 0.024))
    gat(m, g, y_corp=0.49, lemn="gat", calcai=0.08, calcai_patrat=2.6, tranzitie=0.035, intra=0.004, tip_semne=None)
    y_pod = g.y_pod
    x_corzi = np.linspace(-0.029, 0.029, 6)
    z_corzi, capete = punte_acustica(m, y_pod, z_sus, x_corzi, clasica=True)

    # the slotted headstock: the strings wind on rollers inside two slots
    cap = Cap(m, g, g.z_jos, 14)
    contur = simetric(mm([(0, -6), (26, -6), (26, 0)]), mm([(26, 0), (28, 8), (31, 20)]), mm([(31, 20), (34, 168)]),
                      mm([(34, 168), (30, 180), (20, 188), (8, 184), (0, 178)]))
    fante = [dreptunghi_rotunjit(0.0115, 0.106, 0.0055, (x, 0.089), pe_colt=6) for x in (-0.0125, 0.0125)]
    cap.adauga("gat", placa(contur, -0.019, -0.0012, raza=0, raza_jos=0.002, gauri=fante))
    cap.adauga("palisandru", placa(decaleaza(contur, -0.0004), -0.0012, 0, gauri=fante, fara_fund=True))
    capete_cap = {}
    for semn in (-1, 1):
        cap.adauga("aur", cutie((0.0014, 0.108, 0.013), (semn * 0.0335, 0.089, -0.0102)))
        for k, y in enumerate((0.052, 0.089, 0.126)):
            cap.adauga("os", cilindru(0.003, 0.0115, (semn * 0.0125, y, -0.0092), axa="x", sectiuni=10))
            cap.adauga("aur", cilindru(0.0014, 0.014, (semn * 0.041, y, -0.0102), axa="x", sectiuni=8))
            cap.adauga("perlat", placa(elipsa(0.0064, 0.0094, (semn * 0.0535, y), puncte=20), -0.0128, -0.0076, raza=0.002, trepte=2))
            capete_cap[(semn, k)] = cap.punct(semn * (0.0165 - 0.004 * k), y, -0.0065)
    ordine = [(-1, 0), (-1, 1), (-1, 2), (1, 2), (1, 1), (1, 0)]
    corzi(m, g, x_corzi, y_pod, z_corzi, [capete_cap[o] for o in ordine], [0.00055, 0.00045, 0.00038, 0.0005, 0.00041, 0.00036],
          ["corzi"] * 3 + ["nailon"] * 3, dupa_pod=capete)
    return m
