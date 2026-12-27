"""The pictures painted onto the sample 3D models: wood grain, sunbursts, tortoiseshell.

Nothing here is a photograph: every picture is computed from random numbers that are the same on
every run (each has its own seed), so the models come out the same every time.

Two kinds, as m3d_fisier.py uses them:
- TEXTURI: pictures that repeat across a piece, half a metre to a side (PAS), like a maple neck's grain;
- PICTURI: pictures painted for one piece's own outline, like a sunburst that follows the body's edge.
"""
import io

import numpy as np
import shapely
from PIL import Image
from scipy.ndimage import map_coordinates

PAS = 0.5  # metres of wood one repeating picture covers, across and along


class Zgomot:
    """Smooth random values between 0 and 1 over the plane: random numbers on a grid, `celula_x`
    by `celula_y` metres, with smooth slopes between them. The same seed gives the same values."""

    def __init__(self, seed, celula_x, celula_y=None, marime=64):
        self.cx, self.cy = celula_x, celula_y or celula_x
        self.grila = np.random.default_rng(seed).random((marime, marime))

    def __call__(self, x, y):
        coordonate = np.array([np.asarray(y, float) / self.cy, np.asarray(x, float) / self.cx])
        return np.clip(map_coordinates(self.grila, coordonate, order=3, mode="grid-wrap"), 0, 1)


def _culoare(hex_):
    return np.array([int(hex_[i : i + 2], 16) for i in (1, 3, 5)], float) / 255


def _poza(pixeli):
    """Values 0-1, shaped (rows, columns, 3), as a PIL picture."""
    return Image.fromarray((np.clip(pixeli, 0, 1) * 255).round().astype(np.uint8), "RGB")


def jpeg(poza, calitate=86):
    iesire = io.BytesIO()
    poza.save(iesire, "JPEG", quality=calitate, optimize=True)
    return iesire.getvalue()


# ---------- Wood, as functions of the place on the wood (in metres) ----------


def fibra(x, y, pas=0.0026, ondulare=0.004, contrast=0.2, seed=1):
    """The growth lines of straight-grained wood (spruce, maple), running along y, `pas` apart and
    wandering sideways by `ondulare`. Returns 0 between the lines, up to 1 on them."""
    x = x + ondulare * (2 * Zgomot(seed, 0.06, 0.5)(x, y) - 1) + 0.25 * ondulare * (2 * Zgomot(seed + 1, 0.015, 0.12)(x, y) - 1)
    faza = x / pas + 2.5 * Zgomot(seed + 2, 0.04, 50.0)(x, y)  # the lines aren't evenly spaced
    r = faza - np.floor(faza)
    linie = np.clip(1 - np.abs(r - 0.5) / 0.22, 0, 1)
    tarie = 0.55 + 0.9 * Zgomot(seed + 3, 0.011, 0.4)(x, y)  # some lines are stronger than others
    return contrast * linie * tarie


def fibra_lata(x, y, seed=11, contrast=0.3):
    """Flat-sawn wood (ash, alder): wide lines that swing apart and close into arches."""
    deal = 0.05 * Zgomot(seed, 0.11, 0.6)(x, y) + 0.012 * Zgomot(seed + 1, 0.03, 0.25)(x, y)
    faza = (x * 0.35 + deal) / 0.0042
    r = faza - np.floor(faza)
    linie = np.clip(1 - np.abs(r - 0.35) / 0.3, 0, 1) ** 1.6
    return contrast * linie * (0.5 + Zgomot(seed + 2, 0.02, 0.3)(x, y))


def pori(x, y, seed=21, contrast=0.22):
    """Open-pored wood (mahogany, rosewood): short dark dashes along the grain, and slow stripes."""
    dashes = Zgomot(seed, 0.0009, 0.012, marime=256)(x, y)
    dungi = Zgomot(seed + 1, 0.012, 0.6)(x, y)
    return contrast * (np.clip((dashes - 0.68) / 0.2, 0, 1) * 0.7 + 0.5 * dungi)


def flacari(x, y, seed=31, pas=0.011):
    """The "flames" of figured maple: bands across the grain, the same on both sides of the middle
    (the top is one board cut in two and opened like a book). Returns 0 to 1."""
    x = np.abs(x)
    faza = y / pas + 1.1 * Zgomot(seed, 0.09, 0.03)(x, y) + 0.35 * Zgomot(seed + 1, 0.02, 0.012)(x, y)
    banda = 0.5 + 0.5 * np.sin(2 * np.pi * faza)
    # a band fades and comes back along its length, and some are stronger than others
    tarie = 0.35 + 0.65 * Zgomot(seed + 2, 0.035, 0.006)(x, y)
    return banda**1.5 * tarie


def _grila(latime, inaltime, x0, x1, y0, y1):
    """Where each pixel falls on the wood, in metres: the first row is the top (the largest y)."""
    xs = x0 + (np.arange(latime) + 0.5) / latime * (x1 - x0)
    ys = y1 - (np.arange(inaltime) + 0.5) / inaltime * (y1 - y0)
    return np.meshgrid(xs, ys)


def _inmulteste(intuneric, nuanta=(1.0, 1.25, 1.6)):
    """A picture that darkens what it's laid over: white where `intuneric` is 0. The lines come out
    warmer as well as darker: they take away more blue than red."""
    return 1 - intuneric[..., None] * np.array(nuanta)


# ---------- Pictures that repeat ----------


def _fibra_fina():
    x, y = _grila(1024, 256, 0, PAS, 0, PAS)
    return _poza(_inmulteste(fibra(x, y, contrast=0.13, seed=3)))


def _fibra_molid():
    x, y = _grila(1024, 256, 0, PAS, 0, PAS)
    return _poza(_inmulteste(fibra(x, y, pas=0.0022, contrast=0.2, seed=5) + 0.04 * Zgomot(7, 0.004, 0.004, 128)(x, y)))


def _fibra_frasin():
    x, y = _grila(512, 512, 0, PAS, 0, PAS)
    return _poza(_inmulteste(fibra_lata(x, y)))


def _fibra_frasin_stearsa():
    """Ash under a paint thin enough for the grain to show through faintly."""
    x, y = _grila(512, 512, 0, PAS, 0, PAS)
    return _poza(_inmulteste(fibra_lata(x, y, contrast=0.11)))


def _fibra_pori():
    x, y = _grila(1024, 512, 0, PAS, 0, PAS)
    return _poza(_inmulteste(pori(x, y), (1.0, 1.1, 1.2)))


def _palisandru():
    """Rosewood: brown, with nearly black streaks along the grain."""
    x, y = _grila(1024, 256, 0, PAS, 0, PAS)
    dungi = Zgomot(41, 0.0035, 0.5)(x, y) * 0.6 + Zgomot(42, 0.014, 0.8)(x, y) * 0.4
    baza = _culoare("#4a2c1c") * (1 - dungi[..., None]) + _culoare("#1d110c") * dungi[..., None]
    return _poza(baza * (1 - pori(x, y, seed=43, contrast=0.35)[..., None]))


def _abanos():
    """Ebony: black, with a few barely lighter streaks."""
    x, y = _grila(512, 128, 0, PAS, 0, PAS)
    dungi = Zgomot(51, 0.006, 0.7)(x, y)
    return _poza(_culoare("#191614") * (1 - dungi[..., None] * 0.6) + _culoare("#2b221d") * dungi[..., None] * 0.6)


def _carapace():
    """Tortoiseshell, as on pickguards: dark brown with amber blotches."""
    x, y = _grila(512, 512, 0, PAS, 0, PAS)
    pete = Zgomot(61, 0.0075)(x, y) * 0.7 + Zgomot(62, 0.003, marime=128)(x, y) * 0.3
    t = np.clip((pete - 0.44) / 0.2, 0, 1)[..., None]
    return _poza(_culoare("#1c0b06") * (1 - t) + _culoare("#a8531a") * t * (0.75 + 0.5 * Zgomot(63, 0.02)(x, y)[..., None]))


def _perlat():
    """Pearloid, as on tuner buttons and some pickguards: milky white with soft clouds."""
    x, y = _grila(256, 256, 0, 0.12, 0, 0.12)
    nori = Zgomot(71, 0.006, 0.011)(x, y) * 0.6 + Zgomot(72, 0.002, 0.004)(x, y) * 0.4
    return _poza(_culoare("#f1ecdf") * (0.86 + 0.14 * nori[..., None]))


def _santuri():
    """The fine grooves a lathe leaves on a cymbal, for a picture wrapped around it: bands along
    the picture's height (the way from the cymbal's middle to its edge)."""
    rng = np.random.default_rng(81)
    banda = 0.82 + 0.18 * rng.random(512)
    banda = np.convolve(banda, [0.25, 0.5, 0.25], mode="same")
    banda[:40] *= 0.94  # the bell is a little darker
    return _poza(np.tile(banda[:, None, None], (1, 8, 3)))


TEXTURI = {
    "fibra_fina": _fibra_fina,
    "fibra_molid": _fibra_molid,
    "fibra_frasin": _fibra_frasin,
    "fibra_frasin_stearsa": _fibra_frasin_stearsa,
    "fibra_pori": _fibra_pori,
    "palisandru": _palisandru,
    "abanos": _abanos,
    "carapace": _carapace,
    "perlat": _perlat,
    "santuri": _santuri,
}


# ---------- Pictures painted for one outline ----------


def _distanta_la_margine(contur, x, y):
    """How far inside the outline each point is, in metres (0 outside it)."""
    forma = shapely.Polygon(contur)
    d = shapely.distance(shapely.points(x.ravel(), y.ravel()), forma.exterior).reshape(x.shape)
    d[~shapely.contains_xy(forma, x, y)] = 0
    return d


def _burst(contur, opriri, lemn=None, latime=768, inaltime=768):
    """A burst sprayed by hand: the colour of each point comes from how far it is from the edge
    (`opriri`: distance in metres, colour), over the wood's own figure (`lemn`: a function of the
    place that says how much darker the wood is there)."""
    x0, y0 = contur.min(axis=0)
    x1, y1 = contur.max(axis=0)
    x, y = _grila(latime, inaltime, x0, x1, y0, y1)
    d = _distanta_la_margine(contur, x, y)
    distante = np.array([o[0] for o in opriri])
    culori = np.array([_culoare(o[1]) for o in opriri])
    pixeli = np.stack([np.interp(d, distante, culori[:, k]) for k in range(3)], axis=-1)
    if lemn is not None:
        pixeli = pixeli * _inmulteste(lemn(x, y), (1.0, 1.15, 1.35))
    return _poza(pixeli)


def sunburst(contur):
    """Three colours, as on solid-body guitars: black at the edge, through red, to amber."""
    return _burst(contur, [(0.0, "#0d0604"), (0.012, "#1a0906"), (0.03, "#5f1509"), (0.05, "#a3401a"),
                           (0.075, "#d4872f"), (0.11, "#e8b455")],
                  lambda x, y: 0.6 * fibra_lata(x, y, contrast=0.22))


def sunburst_tutun(contur):
    """Two colours, as on acoustic tops: dark brown at the edge, fading to the spruce's amber."""
    return _burst(contur, [(0.0, "#160a05"), (0.012, "#27110a"), (0.04, "#6b3413"), (0.07, "#b87a33"),
                           (0.1, "#dba955"), (0.13, "#e6bd70")],
                  lambda x, y: fibra(x, y, pas=0.0022, contrast=0.16, seed=5))


def sunburst_flacari(contur):
    """A cherry sunburst over flamed maple, as on single-cut guitars with a maple top."""
    return _burst(contur, [(0.0, "#4a0707"), (0.01, "#6e0d0a"), (0.03, "#a82a10"), (0.055, "#d0661c"),
                           (0.085, "#e39a36"), (0.12, "#ecb651")],
                  lambda x, y: 0.26 * flacari(x, y) + fibra(x, y, contrast=0.07, seed=9))


def flacari_miere(contur):
    """Flamed maple under a clear honey-coloured varnish, with no burst."""
    return _burst(contur, [(0.0, "#c98a35"), (0.03, "#dba24a"), (0.2, "#e3b05a")],
                  lambda x, y: 0.3 * flacari(x, y) + fibra(x, y, contrast=0.08, seed=9))


PICTURI = {
    "sunburst": sunburst,
    "sunburst_tutun": sunburst_tutun,
    "sunburst_flacari": sunburst_flacari,
    "flacari_miere": flacari_miere,
}
