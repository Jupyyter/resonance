"""Makes the sample 3D models in date_exemplu/modele3d/: simplified stand-ins for the sample
instruments, built in code from simple shapes, so the 3D viewer has something to show.

You don't need this to run the site: the .glb files are already there. Run it only to change
or remake them, from the project folder:

    pip install trimesh shapely mapbox-earcut scipy networkx pillow
    python date_exemplu/genereaza_modele.py
    python date_exemplu/genereaza_poze.py      then the product pictures, from the new models

They're generic shapes, not copies of any brand's instrument. For a real shop, replace them with
models of the real instruments (docs/model3d.md says where to find some).

One file holds every finish of its instrument (Black, Ocean Blue, Sunburst...) as glTF "material
variants": the shapes are stored once, the finishes are a few extra materials. The guitars and
basses also get a left-handed file (-stangaci), a mirror image of the right-handed one.

Units are metres, like in every glTF file, so the viewer can show them at their real size in
augmented reality. Y points up and the front faces +Z: glTF's convention.
"""
import io
import json
import struct
from collections import defaultdict
from pathlib import Path

import mapbox_earcut
import numpy as np
import shapely
import trimesh
from PIL import Image
from trimesh.transformations import rotation_matrix
from trimesh.visual.material import PBRMaterial

DOSAR = Path(__file__).resolve().parent / "modele3d"

# name: (colour, metallic 0-1, roughness 0-1, clearcoat 0-1). A metal reflects its surroundings;
# roughness blurs the reflection; clearcoat is a glossy varnish layer on top, as on a lacquered body.
MATERIALE = {
    "lac_tobe": ("#4a1026", 0.0, 0.4, 0.6),
    "artar": ("#d6ad74", 0.0, 0.55, 0.6),
    "mahon": ("#5e2e18", 0.0, 0.5, 0.8),
    "molid": ("#e0bd85", 0.0, 0.5, 0.8),
    "palisandru": ("#3a2218", 0.0, 0.65, 0.0),
    "sidef": ("#efe9dc", 0.0, 0.3, 0.0),
    "os": ("#ece3cc", 0.0, 0.45, 0.0),
    "negru_lucios": ("#101011", 0.0, 0.25, 1.0),
    "negru_mat": ("#161617", 0.0, 0.6, 0.0),
    "gaura": ("#060505", 0.0, 1.0, 0.0),
    "rozeta": ("#2a1a12", 0.0, 0.5, 0.0),
    "carapace": ("#3c1a0f", 0.0, 0.35, 0.6),
    "crom": ("#e8e8ea", 1.0, 0.15, 0.0),
    "nichel": ("#c9c9c6", 1.0, 0.3, 0.0),
    "corzi": ("#c4c4c4", 1.0, 0.35, 0.0),
    "corzi_bronz": ("#b38a52", 1.0, 0.35, 0.0),
    "bronz": ("#c99d4a", 1.0, 0.3, 0.0),
    "pian": ("#1a1a1c", 0.0, 0.4, 0.5),
    "clapa_alba": ("#f2efe7", 0.0, 0.35, 0.3),
    "clapa_neagra": ("#0e0e0f", 0.0, 0.3, 0.5),
    "grila": ("#2c2d2f", 0.0, 0.85, 0.0),
    "buton": ("#3d3e42", 0.0, 0.5, 0.0),
    # a fifth number makes the material glow by itself (0-1): lights and screens
    "led": ("#5fd38a", 0.0, 0.3, 0.0, 1.0),
    "ecran": ("#9fc7d8", 0.0, 0.2, 0.0, 0.85),
    "sticla": ("#0b1013", 0.0, 0.1, 1.0),
    "fata_toba": ("#eeeadf", 0.0, 0.7, 0.0),
    "fata_neagra": ("#141414", 0.0, 0.55, 0.0),
    "plasa": ("#3a3b3e", 0.0, 0.9, 0.0),
    "cauciuc": ("#1d1d1f", 0.0, 0.8, 0.0),
    "rack": ("#2a2b2e", 0.6, 0.4, 0.0),
    "otel": ("#cfd1d3", 1.0, 0.28, 0.0),
}

# The finishes, with the same names as in genereaza_inserturi.py and in the instruments' names
# ("Fender Player Mustang, Ocean Blue"). They're materials too, named after the finish.
FINISAJE = {
    "Black": ("#101011", 0.0, 0.25, 1.0),
    "Sunburst": ("#ffffff", 0.0, 0.45, 1.0),  # white: the colours come from the picture painted on it
    "Olympic White": ("#e6e3d8", 0.0, 0.35, 1.0),
    "Natural": ("#d2a467", 0.0, 0.5, 0.7),
    "Cherry": ("#7d1426", 0.0, 0.45, 1.0),
    "Sea Foam Green": ("#93cfb6", 0.0, 0.4, 1.0),
    "Candy Apple Red": ("#b0131f", 0.35, 0.35, 1.0),
    "Vintage White": ("#e3d5b3", 0.0, 0.4, 1.0),
    "Ocean Blue": ("#1f4f7a", 0.25, 0.4, 1.0),
    "Walnut": ("#4b2a17", 0.0, 0.5, 0.7),
    "Wine Red": MATERIALE["lac_tobe"],
    "Steel": MATERIALE["otel"],
}
MATERIALE.update(FINISAJE)


def finisaje(implicit, piese=("corp",), fara=(), altfel=None):
    """The variants of a model: {finish: {part: material}}. `piese` are the parts that take the
    finish's colour. `implicit` comes first: it's the one shown by viewers that know nothing of
    variants. `altfel` changes some finishes, like the acoustic's Natural: spruce and mahogany."""
    nume = [implicit] + [f for f in FINISAJE if f not in (implicit, "Wine Red", "Steel") and f not in fara]
    variante = {f: {p: f for p in piese} for f in nume}
    variante.update(altfel or {})
    return variante


# drum shells: their own set of finishes (a drum kit is rarely sunburst or sea foam green)
TOBE = {"Wine Red": {"corp": "Wine Red"}, "Black": {"corp": "Black"}, "Ocean Blue": {"corp": "Ocean Blue"},
        "Natural": {"corp": "Natural"}, "Olympic White": {"corp": "Olympic White"}}


# ---------- Simple shapes ----------


def neted(plasa, unghi=35):
    """Smooth shading on curved surfaces, sharp where faces meet at more than `unghi` degrees."""
    return trimesh.graph.smooth_shade(plasa, angle=np.radians(unghi))


def roteste(plasa, unghi_grade, axa, centru=(0, 0, 0)):
    plasa.apply_transform(rotation_matrix(np.radians(unghi_grade), axa, centru))
    return plasa


def cutie(dimensiuni, centru):
    b = trimesh.creation.box(extents=dimensiuni)
    b.apply_translation(centru)
    return neted(b)


def cilindru(raza, inaltime, centru, axa="y", sectiuni=48):
    """A cylinder standing along the axis x, y or z, centred on `centru`."""
    c = trimesh.creation.cylinder(radius=raza, height=inaltime, sections=sectiuni)  # along z
    if axa == "y":
        roteste(c, -90, [1, 0, 0])
    elif axa == "x":
        roteste(c, 90, [0, 1, 0])
    c.apply_translation(centru)
    return neted(c)


def tub(a, b, raza, sectiuni=14):
    """A thin round bar from point a to point b: strings, stand legs, the drum rack's tubes."""
    return neted(trimesh.creation.cylinder(radius=raza, segment=[a, b], sections=sectiuni))


def strung(profil, centru=(0, 0, 0), sectiuni=72):
    """A shape turned on a lathe around the vertical axis. profil: (radius, height) points, from
    the axis out and back to it: cymbals, drum hoops, knobs."""
    p = trimesh.creation.revolve(np.asarray(profil, float), sections=sectiuni)  # around z
    roteste(p, -90, [1, 0, 0])
    if p.volume < 0:
        p.invert()
    p.apply_translation(centru)
    return neted(p, 40)


def contur_neted(puncte, pe_segment=14):
    """A smooth closed curve through the points (a Catmull-Rom spline): guitar bodies, headstocks."""
    p = np.asarray(puncte, float)
    n, iesire = len(p), []
    for i in range(n):
        p0, p1, p2, p3 = p[i - 1], p[i], p[(i + 1) % n], p[(i + 2) % n]
        for t in np.linspace(0, 1, pe_segment, endpoint=False):
            iesire.append(
                0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t**2 + (3 * p1 - p0 - 3 * p2 + p3) * t**3)
            )
    return np.array(iesire)


def dreptunghi_rotunjit(latime, inaltime, raza, centru=(0, 0), pe_colt=6):
    cx, cy = centru
    puncte = []
    for colt, (sx, sy) in enumerate([(1, -1), (1, 1), (-1, 1), (-1, -1)]):
        ox, oy = cx + sx * (latime / 2 - raza), cy + sy * (inaltime / 2 - raza)
        for u in np.linspace(0, np.pi / 2, pe_colt):
            a = -np.pi / 2 + colt * np.pi / 2 + u
            puncte.append((ox + raza * np.cos(a), oy + raza * np.sin(a)))
    return np.array(puncte)


def _arie(p):
    x, y = p[:, 0], p[:, 1]
    return 0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)


def _capac(inel, sus, decalaj):
    """The flat face closing a ring of points, its triangles facing up (sus) or down."""
    tri = mapbox_earcut.triangulate_float64(inel[:, :2], np.array([len(inel)], dtype=np.uint32)).reshape(-1, 3)
    a, b, c = (inel[tri[:, k], :2] for k in range(3))
    orientare = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    gresite = (orientare < 0) if sus else (orientare > 0)
    tri[gresite] = tri[gresite][:, ::-1]
    return tri + decalaj


def placa(contur, z_jos, z_sus, raza=0.0, trepte=5):
    """A flat piece cut to `contur` (points around it, in metres), from z_jos to z_sus, its
    edges rounded with `raza`: guitar bodies, necks, headstocks, pickups."""
    p = np.asarray(contur, float)
    if _arie(p) < 0:
        p = p[::-1]
    t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    normale = np.column_stack([t[:, 1], -t[:, 0]])
    normale /= np.linalg.norm(normale, axis=1, keepdims=True)  # pointing out of the outline

    # (how far in from the outline, height): a quarter circle at the bottom edge, one at the top
    if raza > 0:
        u = np.linspace(0, np.pi / 2, trepte + 1)
        profil = list(zip(raza * (1 - np.sin(u)), z_jos + raza * (1 - np.cos(u))))
        profil += list(zip(raza * (1 - np.cos(u)), z_sus - raza + raza * np.sin(u)))
    else:
        profil = [(0, z_jos), (0, z_sus)]

    n = len(p)
    inele = [np.column_stack([p - normale * d, np.full(n, z)]) for d, z in profil]
    fete = []
    for k in range(len(inele) - 1):
        a = k * n + np.arange(n)
        b = k * n + (np.arange(n) + 1) % n
        fete.append(np.column_stack([a, b, b + n]))
        fete.append(np.column_stack([a, b + n, a + n]))
    fete.append(_capac(inele[0], sus=False, decalaj=0))
    fete.append(_capac(inele[-1], sus=True, decalaj=(len(inele) - 1) * n))
    return neted(trimesh.Trimesh(np.vstack(inele), np.vstack(fete), process=False))


# ---------- Saving ----------


class Model:
    """The parts of one instrument, grouped by material: one mesh per material in the file.

    A part can also be named after its role, like "corp" (the body): its material then depends on
    the finish, as `variante` says ({finish: {part: material}}, the first finish the default)."""

    def __init__(self, variante=None):
        self.parti = defaultdict(list)
        self.variante = variante or {}
        self.contururi = {}  # part: its outline seen from the front, for painting a sunburst on it

    def adauga(self, material, *plase):
        self.parti[material].extend(plase)

    def salveaza(self, nume, oglindit=False):
        scena = trimesh.Scene()
        for material, plase in self.parti.items():
            plasa = trimesh.util.concatenate(plase)
            # texture coordinates: where each point of the part falls on the sunburst picture
            uv = _uv(plasa.vertices, self.contururi[material]) if material in self.contururi else None
            if oglindit:  # the left-handed version: the same model, mirrored left to right
                plasa.apply_transform(np.diag([-1.0, 1, 1, 1]))
                if plasa.volume < 0:
                    plasa.invert()
            plasa.visual = trimesh.visual.TextureVisuals(uv=uv, material=PBRMaterial(name=material))
            scena.add_geometry(plasa, node_name=material, geom_name=material)
        glb = self._finiseaza(trimesh.exchange.gltf.export_glb(scena, include_normals=True))
        (DOSAR / nume).write_bytes(glb)
        print(f"{nume}: {len(glb) // 1024} KB" + (f", {len(self.variante)} finishes" if self.variante else ""))

    def _finiseaza(self, glb):
        """Writes the exact colours, metal, roughness and clearcoat, and the finishes, into the file.

        A .glb is a 12-byte header, then a JSON chunk (the scene, the materials, where the data is)
        and a binary chunk (the points and triangles, and any pictures)."""
        lungime_json = struct.unpack_from("<I", glb, 12)[0]
        date = json.loads(glb[20 : 20 + lungime_json])
        binar = glb[20 + lungime_json + 8 :]  # after the binary chunk's own 8-byte header
        for mesh in date["meshes"]:
            mesh.pop("extras", None)  # trimesh's notes about the original parts: big, and of no use here
        implicit = next(iter(self.variante.values()), {})
        extensii = {"KHR_materials_clearcoat"}

        def material(nume):
            """The JSON of one material from MATERIALE, under its own name."""
            culoare, metal, asperitate, lac, *lumina = MATERIALE[nume]
            m = {"name": nume, "pbrMetallicRoughness": {
                "baseColorFactor": _liniar(culoare) + [1.0], "metallicFactor": metal, "roughnessFactor": asperitate}}
            if lac:
                m["extensions"] = {"KHR_materials_clearcoat": {"clearcoatFactor": lac, "clearcoatRoughnessFactor": 0.06}}
            if lumina:
                m["emissiveFactor"] = [c * lumina[0] for c in _liniar(culoare)]
            return m

        # the parts named after their role take the default finish's material
        rol = {}  # material index: the part it belongs to
        for i, m in enumerate(date["materials"]):
            parte = m["name"]
            if parte in implicit:
                rol[i] = parte
            date["materials"][i] = material(implicit.get(parte, parte))

        if self.variante:
            # KHR_materials_variants: the list of finishes, and for each part, which material it
            # takes in which finish. A viewer that doesn't know the extension shows the default.
            nume_variante = list(self.variante)
            extra = {}  # material name: its index, for the materials only the other finishes use
            for mesh in date["meshes"]:
                for primitiva in mesh["primitives"]:
                    parte = rol.get(primitiva.get("material"))
                    if parte is None:
                        continue
                    pe_material = defaultdict(list)
                    for k, finisaj in enumerate(nume_variante):
                        pe_material[self.variante[finisaj][parte]].append(k)
                    legaturi = []
                    for nume, variante in pe_material.items():
                        if nume == implicit[parte]:
                            index = primitiva["material"]
                        else:
                            if nume not in extra:
                                extra[nume] = len(date["materials"])
                                date["materials"].append(material(nume))
                            index = extra[nume]
                        legaturi.append({"material": index, "variants": variante})
                    primitiva["extensions"] = {"KHR_materials_variants": {"mappings": legaturi}}
            date["extensions"] = {"KHR_materials_variants": {"variants": [{"name": v} for v in nume_variante]}}
            extensii.add("KHR_materials_variants")

        # the sunburst's picture, painted for the outline of the part that wears it
        poze = []  # (material index, the JPEG's bytes)
        for i, m in enumerate(date["materials"]):
            if m["name"] == "Sunburst":
                parte = next(p for v in self.variante.values() for p, mat in v.items() if mat == "Sunburst")
                poze.append((i, _sunburst(self.contururi[parte])))

        binar = _impacheteaza(date, binar, poze)
        date["extensionsUsed"] = sorted(extensii)
        date["asset"] = {"version": "2.0", "generator": "Resonance date_exemplu/genereaza_modele.py"}
        text = json.dumps(date, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)  # chunks must be a multiple of 4 bytes long
        corp = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(binar), 0x004E4942) + binar
        return struct.pack("<III", 0x46546C67, 2, 12 + len(corp)) + corp  # "glTF", version 2, length


def _liniar(culoare):
    """#rrggbb as the light it stands for: glTF stores linear values, screens show sRGB."""
    canale = (int(culoare[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canale]


def _impacheteaza(date, binar, poze):
    """Rebuilds the binary chunk: the triangles' corner numbers as 16-bit numbers where they fit
    (trimesh writes 32-bit ones: twice the space), then the pictures. Returns the new bytes."""
    bucati, vederi, pozitie = [], [], 0

    def pune(octeti, **altele):
        nonlocal pozitie
        vederi.append({"buffer": 0, "byteOffset": pozitie, "byteLength": len(octeti), **altele})
        octeti += b"\0" * (-len(octeti) % 4)  # every piece starts at a multiple of 4
        bucati.append(octeti)
        pozitie += len(octeti)
        return len(vederi) - 1

    accesori = {a["bufferView"]: a for a in date["accessors"]}
    assert len(accesori) == len(date["accessors"]), "one buffer view per accessor, as trimesh writes them"
    for i, vedere in enumerate(date["bufferViews"]):
        start = vedere.get("byteOffset", 0)
        octeti = binar[start : start + vedere["byteLength"]]
        a = accesori[i]
        if a["type"] == "SCALAR" and a["componentType"] == 5125:  # UNSIGNED_INT
            numere = np.frombuffer(octeti, "<u4")
            if numere.max() < 65536:
                octeti = numere.astype("<u2").tobytes()
                a["componentType"] = 5123  # UNSIGNED_SHORT
        altele = {k: v for k, v in vedere.items() if k not in ("buffer", "byteOffset", "byteLength")}
        pune(octeti, **altele)
    date["bufferViews"] = vederi

    for index_material, jpeg in poze:
        date.setdefault("samplers", []).append({"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071})
        date.setdefault("images", []).append({"bufferView": pune(jpeg), "mimeType": "image/jpeg"})
        date.setdefault("textures", []).append({"sampler": len(date["samplers"]) - 1, "source": len(date["images"]) - 1})
        date["materials"][index_material]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": len(date["textures"]) - 1}
    date["buffers"] = [{"byteLength": pozitie}]
    return b"".join(bucati)


def _uv(puncte, contur):
    """Each point's place on a picture that covers the outline's bounding box: 0 to 1 across, 0 to
    1 up (trimesh turns it upside down when it writes the file, as glTF wants)."""
    x0, y0 = contur.min(axis=0)
    x1, y1 = contur.max(axis=0)
    return np.column_stack([(puncte[:, 0] - x0) / (x1 - x0), (puncte[:, 1] - y0) / (y1 - y0)])


# a sunburst's colours by how far they are from the edge, in metres: dark at the edge, through
# red, to amber in the middle. The burst follows the outline, like one sprayed by hand.
SUNBURST = [(0.0, "#140803"), (0.01, "#2a0f05"), (0.028, "#64200a"), (0.048, "#a8471a"), (0.072, "#d4842f"), (0.11, "#e6ad4f")]


def _sunburst(contur, latime=512):
    """The sunburst painted for one outline, as a JPEG. Each pixel's colour comes from how far it is
    from the outline (shapely measures it); pixels outside the outline get the edge's colour."""
    x0, y0 = contur.min(axis=0)
    x1, y1 = contur.max(axis=0)
    xs = x0 + (np.arange(latime) + 0.5) / latime * (x1 - x0)
    ys = y1 - (np.arange(latime) + 0.5) / latime * (y1 - y0)  # the first row is the top
    x, y = np.meshgrid(xs, ys)
    forma = shapely.Polygon(contur)
    distanta = shapely.distance(shapely.points(x.ravel(), y.ravel()), forma.exterior).reshape(x.shape)
    distanta[~shapely.contains_xy(forma, x, y)] = 0
    opriri = np.array([d for d, _ in SUNBURST])
    culori = np.array([[int(c[i : i + 2], 16) for i in (1, 3, 5)] for _, c in SUNBURST], float)
    pixeli = np.stack([np.interp(distanta, opriri, culori[:, k]) for k in range(3)], axis=-1)
    iesire = io.BytesIO()
    Image.fromarray(pixeli.round().astype(np.uint8)).save(iesire, "JPEG", quality=90)
    return iesire.getvalue()


# ---------- Guitar parts ----------


def gat_si_corzi(m, g):
    """Neck, fretboard, frets, nut, headstock, tuners and strings, from the settings in g."""
    y_nut, scala = g["y_nut"], g["scala"]
    y_pod = y_nut - scala  # the saddles sit one scale length from the nut

    def taste(n):  # where fret n is: each one shortens the string by the twelfth root of 2
        return y_nut - scala * (1 - 2 ** (-n / 12))

    y_tastiera = taste(g["taste"]) - 0.006  # the fretboard's end; the neck starts there too

    def latime(y):  # the neck widens from the nut to the body
        return g["l_nut"] + (g["l_calcai"] - g["l_nut"]) * (y_nut - y) / (y_nut - y_tastiera)
    z0, z1 = g["z_gat"]
    z_sus = z1 + 0.006  # top of the fretboard

    def trapez(y_jos):
        return [(-latime(y_jos) / 2, y_jos), (latime(y_jos) / 2, y_jos), (g["l_nut"] / 2, y_nut), (-g["l_nut"] / 2, y_nut)]

    m.adauga(g["lemn_gat"], placa(trapez(y_tastiera), z0, z1, raza=0.007))
    m.adauga("palisandru", placa(trapez(y_tastiera), z1, z_sus, raza=0.001))
    for n in range(1, g["taste"] + 1):
        m.adauga("nichel", cilindru(0.0011, latime(taste(n)) - 0.001, (0, taste(n), z_sus), axa="x", sectiuni=10))
    for n in g["semne"]:
        y = (taste(n - 1) + taste(n)) / 2
        for x in ([-0.012, 0.012] if n == 12 else [0]):
            m.adauga("sidef", cilindru(0.003, 0.0008, (x, y, z_sus - 0.0003), axa="z", sectiuni=20))
    m.adauga("os", cutie((g["l_nut"], 0.004, 0.009), (0, y_nut + 0.002, z_sus - 0.0015)))

    # headstock: wood, with a black glossy face
    cap = contur_neted(g["cap"])
    z_cap = (z1 - 0.014, z1)
    m.adauga(g["lemn_gat"], placa(cap, *z_cap, raza=0.003))
    fata = cap * 0.97 + np.array([0, 0.03 * np.mean(cap[:, 1])])
    m.adauga("negru_lucios", placa(fata, z_cap[1] - 0.0005, z_cap[1] + 0.0008, raza=0.0004))

    # tuners: a post on the front, a housing and a key on the back
    for x, y in g["chei"]:
        semn = np.sign(x)
        m.adauga("crom", cilindru(g["raza_ax"], 0.014, (x, y, z_cap[1] + 0.007), axa="z", sectiuni=16))
        m.adauga("crom", cilindru(g["raza_ax"] + 0.0025, 0.002, (x, y, z_cap[1] + 0.001), axa="z", sectiuni=20))
        m.adauga("crom", cutie((0.016, 0.014, 0.012), (x + semn * 0.006, y, z_cap[0] - 0.006)))
        m.adauga("crom", cilindru(g["raza_cheie"], 0.005, (x + semn * 0.026, y, z_cap[0] - 0.006), axa="x", sectiuni=24))

    # strings: from the saddles to the nut, then on to their tuner posts
    z_nut = z_sus + 0.003
    for i, (x_pod, x_nut, raza) in enumerate(zip(g["x_pod"], g["x_nut"], g["raze_corzi"])):
        post = np.array([*g["chei"][g["ordine_chei"][i]], z_cap[1] + 0.01])
        m.adauga(g["corzi"], tub((x_pod, y_pod, g["z_pod"]), (x_nut, y_nut, z_nut), raza, 8))
        m.adauga(g["corzi"], tub((x_nut, y_nut + 0.004, z_nut), post, raza, 8))
    return y_pod


def doze(m, pozitii, latime, z_corp, coloane):
    """Pickups: black covers with a row of metal pole pieces."""
    for y in pozitii:
        m.adauga("negru_mat", placa(dreptunghi_rotunjit(latime, 0.038, 0.006, (0, y)), z_corp, z_corp + 0.008, raza=0.002))
        for x in np.linspace(-latime / 2 + 0.012, latime / 2 - 0.012, coloane):
            m.adauga("nichel", cilindru(0.0024, 0.0016, (x, y, z_corp + 0.0083), axa="z", sectiuni=16))


def butoane(m, pozitii, z_corp, raza=0.011):
    """Control knobs: a black cylinder with a metal top."""
    for x, y in pozitii:
        m.adauga("negru_mat", strung([(0, 0), (raza, 0), (raza * 0.9, 0.016), (0, 0.016)], (0, 0, 0), 40)
                 .apply_transform(rotation_matrix(np.radians(90), [1, 0, 0])).apply_translation((x, y, z_corp)))
        m.adauga("crom", cilindru(raza * 0.55, 0.0012, (x, y, z_corp + 0.0165), axa="z", sectiuni=24))


# ---------- The instruments ----------


def chitara_electrica():
    """A generic solid-body electric guitar: double cutaway, two pickups, six strings."""
    m = Model(finisaje("Cherry"))
    corp = contur_neted([
        (0, 0), (0.1, 0.012), (0.158, 0.075), (0.168, 0.15), (0.148, 0.24), (0.134, 0.29),
        (0.14, 0.35), (0.128, 0.42), (0.104, 0.475), (0.083, 0.494), (0.064, 0.472), (0.052, 0.435),
        (0.037, 0.42), (0, 0.418), (-0.039, 0.425), (-0.055, 0.46), (-0.069, 0.508), (-0.09, 0.53),
        (-0.115, 0.515), (-0.134, 0.462), (-0.145, 0.38), (-0.138, 0.3), (-0.155, 0.24),
        (-0.17, 0.15), (-0.16, 0.07), (-0.1, 0.012),
    ])
    m.adauga("corp", placa(corp, -0.0225, 0.0225, raza=0.007))
    m.contururi["corp"] = corp
    y_pod = gat_si_corzi(m, {
        "y_nut": 0.872, "scala": 0.648, "l_nut": 0.043, "l_calcai": 0.057,
        "z_gat": (0.012, 0.0265), "taste": 22, "semne": [3, 5, 7, 9, 12, 15, 17, 19, 21],
        "lemn_gat": "artar",
        "cap": [(-0.021, 0.873), (0.021, 0.873), (0.044, 0.937), (0.05, 1.007), (0.04, 1.055), (0, 1.069),
                (-0.04, 1.055), (-0.05, 1.007), (-0.044, 0.937)],
        "chei": [(-0.034, 0.932), (-0.037, 0.982), (-0.034, 1.029), (0.034, 0.932), (0.037, 0.982), (0.034, 1.029)],
        "ordine_chei": [0, 1, 2, 5, 4, 3], "raza_ax": 0.003, "raza_cheie": 0.008,
        "x_pod": np.linspace(-0.026, 0.026, 6), "x_nut": np.linspace(-0.0175, 0.0175, 6),
        "z_pod": 0.0355, "raze_corzi": [0.0007, 0.0006, 0.0005, 0.0004, 0.00035, 0.0003], "corzi": "corzi",
    })
    # bridge: a plate and six saddles
    m.adauga("crom", placa(dreptunghi_rotunjit(0.078, 0.034, 0.004, (0, y_pod - 0.006)), 0.0225, 0.0245, raza=0.0008))
    for x in np.linspace(-0.026, 0.026, 6):
        m.adauga("crom", cutie((0.0085, 0.012, 0.011), (x, y_pod, 0.03)))
    doze(m, [0.268, 0.36], 0.07, 0.0225, 6)
    butoane(m, [(0.088, 0.125), (0.112, 0.085), (0.118, 0.165)], 0.0225)
    # pickup switch and strap button
    m.adauga("crom", cilindru(0.006, 0.003, (0.105, 0.33, 0.024), axa="z"))
    m.adauga("crom", tub((0.105, 0.33, 0.024), (0.105, 0.33, 0.044), 0.0012, 10))
    m.adauga("os", trimesh.creation.icosphere(2, 0.0035).apply_translation((0.105, 0.33, 0.046)))
    m.adauga("crom", cilindru(0.005, 0.01, (0, -0.004, 0), axa="y", sectiuni=20))
    return m


def chitara_acustica():
    """A generic dreadnought acoustic guitar: spruce top, mahogany back and sides, bronze strings."""
    # "corp" is the back and sides, "fata" the top. Natural: the woods themselves; a sunburst is
    # sprayed on the top only; the other finishes paint the whole body.
    m = Model(finisaje("Natural", piese=("corp", "fata"), altfel={
        "Natural": {"corp": "mahon", "fata": "molid"},
        "Sunburst": {"corp": "mahon", "fata": "Sunburst"},
    }))
    contur = [
        (0, 0), (0.12, 0.012), (0.185, 0.07), (0.196, 0.145), (0.178, 0.225), (0.136, 0.282),
        (0.139, 0.325), (0.149, 0.39), (0.133, 0.46), (0.085, 0.497), (0, 0.507),
        (-0.085, 0.497), (-0.133, 0.46), (-0.149, 0.39), (-0.139, 0.325), (-0.136, 0.282),
        (-0.178, 0.225), (-0.196, 0.145), (-0.185, 0.07), (-0.12, 0.012),
    ]
    corp = contur_neted(contur)
    m.adauga("corp", placa(corp, -0.0475, 0.0505, raza=0.004))
    # the spruce top, a little smaller: the dark edge around it reads as binding
    mijloc = corp.mean(axis=0)
    fata = (corp - mijloc) * 0.985 + mijloc
    m.adauga("fata", placa(fata, 0.0495, 0.0525, raza=0.0008))
    m.contururi["fata"] = fata
    # sound hole, rosette and pickguard
    m.adauga("gaura", cilindru(0.049, 0.0006, (0, 0.36, 0.0525), axa="z", sectiuni=64))
    inel = trimesh.creation.annulus(r_min=0.053, r_max=0.06, height=0.0006, sections=64)
    m.adauga("rozeta", neted(inel.apply_translation((0, 0.36, 0.0525))))
    m.adauga("carapace", placa(contur_neted([(0.07, 0.315), (0.1, 0.3), (0.128, 0.322), (0.133, 0.37),
                                              (0.115, 0.405), (0.085, 0.398), (0.072, 0.36)]),
                               0.0525, 0.0533, raza=0.0003))
    y_pod = gat_si_corzi(m, {
        "y_nut": 0.863, "scala": 0.645, "l_nut": 0.0435, "l_calcai": 0.056,
        "z_gat": (0.033, 0.0535), "taste": 20, "semne": [3, 5, 7, 9, 12, 15, 17],
        "lemn_gat": "mahon",
        "cap": [(-0.022, 0.864), (0.022, 0.864), (0.04, 0.92), (0.045, 1.0), (0.036, 1.045), (0, 1.052),
                (-0.036, 1.045), (-0.045, 1.0), (-0.04, 0.92)],
        "chei": [(-0.031, 0.915), (-0.033, 0.963), (-0.031, 1.01), (0.031, 0.915), (0.033, 0.963), (0.031, 1.01)],
        "ordine_chei": [0, 1, 2, 5, 4, 3], "raza_ax": 0.003, "raza_cheie": 0.009,
        "x_pod": np.linspace(-0.0275, 0.0275, 6), "x_nut": np.linspace(-0.018, 0.018, 6),
        "z_pod": 0.067, "raze_corzi": [0.0008, 0.0007, 0.0006, 0.0005, 0.0004, 0.00035], "corzi": "corzi_bronz",
    })
    # bridge with its bone saddle and six pins
    m.adauga("palisandru", placa(dreptunghi_rotunjit(0.16, 0.032, 0.012, (0, y_pod - 0.006)), 0.0525, 0.0615, raza=0.003))
    m.adauga("os", cutie((0.072, 0.003, 0.006), (0, y_pod, 0.064)))
    for x in np.linspace(-0.0275, 0.0275, 6):
        m.adauga("os", cilindru(0.0028, 0.003, (x, y_pod - 0.014, 0.0625), axa="z", sectiuni=16))
    m.adauga("negru_mat", cilindru(0.005, 0.01, (0, -0.004, 0), axa="y", sectiuni=20))
    return m


def chitara_bas():
    """A generic four-string bass guitar: longer neck, two pickups, two knobs."""
    m = Model(finisaje("Ocean Blue"))
    corp = contur_neted([
        (0, 0), (0.11, 0.013), (0.172, 0.08), (0.182, 0.17), (0.158, 0.26), (0.142, 0.32),
        (0.15, 0.38), (0.138, 0.45), (0.112, 0.51), (0.09, 0.53), (0.07, 0.507), (0.056, 0.468),
        (0.039, 0.455), (0, 0.452), (-0.041, 0.46), (-0.058, 0.497), (-0.074, 0.55), (-0.097, 0.574),
        (-0.124, 0.558), (-0.144, 0.5), (-0.156, 0.41), (-0.148, 0.33), (-0.166, 0.26),
        (-0.184, 0.17), (-0.172, 0.078), (-0.11, 0.013),
    ])
    m.adauga("corp", placa(corp, -0.022, 0.022, raza=0.008))
    m.contururi["corp"] = corp
    y_pod = gat_si_corzi(m, {
        "y_nut": 1.03, "scala": 0.864, "l_nut": 0.041, "l_calcai": 0.064,
        "z_gat": (0.0115, 0.026), "taste": 20, "semne": [3, 5, 7, 9, 12, 15, 17, 19],
        "lemn_gat": "artar",
        "cap": [(-0.021, 1.031), (0.021, 1.031), (0.048, 1.1), (0.053, 1.17), (0.04, 1.21), (0, 1.222),
                (-0.04, 1.21), (-0.053, 1.17), (-0.048, 1.1)],
        "chei": [(-0.034, 1.105), (-0.036, 1.17), (0.034, 1.105), (0.036, 1.17)],
        "ordine_chei": [0, 1, 3, 2], "raza_ax": 0.0045, "raza_cheie": 0.013,
        "x_pod": np.linspace(-0.029, 0.029, 4), "x_nut": np.linspace(-0.0155, 0.0155, 4),
        "z_pod": 0.0345, "raze_corzi": [0.0012, 0.001, 0.0008, 0.00065], "corzi": "corzi",
    })
    m.adauga("crom", placa(dreptunghi_rotunjit(0.085, 0.05, 0.004, (0, y_pod - 0.012)), 0.022, 0.024, raza=0.0008))
    for x in np.linspace(-0.029, 0.029, 4):
        m.adauga("crom", cutie((0.013, 0.016, 0.01), (x, y_pod, 0.029)))
    doze(m, [0.25, 0.365], 0.085, 0.022, 4)
    butoane(m, [(0.1, 0.1), (0.122, 0.145)], 0.022, raza=0.012)
    m.adauga("crom", cilindru(0.005, 0.01, (0, -0.004, 0), axa="y", sectiuni=20))
    return m


CULCAT = rotation_matrix(np.radians(-90), [1, 0, 0])  # placa() builds along z; this stands it up


def bloc(m, material, lat, adanc, inalt, x, z, y0, raza):
    """A box with rounded corners and edges, standing on y0: keyboard cases, the pad's body.
    x, z: its middle seen from above."""
    p = placa(dreptunghi_rotunjit(lat, adanc, min(0.02, adanc / 3), (x, -z)), y0, y0 + inalt, raza=raza)
    m.adauga(material, p.apply_transform(CULCAT))


def clape(m, prima, ultima, x0, pas):
    """The keys from note `prima` to `ultima` (MIDI numbers: 21 is the lowest A of a piano, 108 its
    top C), the white ones `pas` wide, starting at x0. Returns where the last white key ends."""
    albe = (0, 2, 4, 5, 7, 9, 11)  # the white notes of an octave, counted from C
    index_alba = 0
    for nota in range(prima, ultima + 1):
        if nota % 12 in albe:
            x = x0 + pas * (index_alba + 0.5)
            m.adauga("clapa_alba", cutie((pas - 0.0009, 0.022, 0.142), (x, 0.083, 0.075)))
            index_alba += 1
        else:
            x = x0 + pas * index_alba
            m.adauga("clapa_neagra", cutie((pas * 0.53, 0.013, 0.092), (x, 0.1, 0.05)))
    return x0 + pas * index_alba


# the case of a keyboard takes any finish but a sunburst; black is the satin "pian"
CLAVIATURI = finisaje("Black", fara=("Sunburst",), altfel={"Black": {"corp": "pian"}})


def pian_digital():
    """A generic portable 88-key digital piano."""
    m = Model(CLAVIATURI)
    latime, adancime = 1.326, 0.29
    bloc(m, "corp", latime, adancime, 0.072, 0, 0, 0, 0.012)  # base
    bloc(m, "corp", latime, 0.13, 0.128, 0, -0.08, 0, 0.012)  # back panel, behind the keys
    for x in (-latime / 2 + 0.017, latime / 2 - 0.017):  # end blocks
        bloc(m, "corp", 0.034, adancime, 0.104, x, 0, 0, 0.008)
    # notes 21 (A0) to 108 (C8): 52 white keys between the end blocks
    clape(m, 21, 108, -latime / 2 + 0.034, (latime - 0.068) / 52)

    # on the back panel: speaker grilles, buttons, a light
    for x in (-0.47, 0.47):
        m.adauga("grila", cutie((0.26, 0.002, 0.07), (x, 0.1285, -0.08)))
    for x in np.linspace(-0.12, 0.12, 7):
        m.adauga("buton", cutie((0.022, 0.004, 0.012), (x, 0.13, -0.06)))
    m.adauga("buton", cilindru(0.008, 0.004, (-0.22, 0.13, -0.06), axa="y", sectiuni=24))
    m.adauga("led", cilindru(0.0025, 0.002, (-0.2, 0.1295, -0.06), axa="y", sectiuni=12))
    return m


def sintetizator():
    """A generic 61-key synthesizer: pitch and modulation wheels, a screen, knobs and sliders."""
    m = Model(CLAVIATURI)
    latime, adancime, pas = 0.99, 0.33, 0.0236
    x_clape = -latime / 2 + 0.025 + 0.09  # a strip on the left for the two wheels
    bloc(m, "corp", latime, adancime, 0.072, 0, -0.02, 0, 0.01)  # base
    bloc(m, "corp", latime, 0.17, 0.11, 0, -0.1, 0, 0.01)  # panel behind the keys
    for x in (-latime / 2 + 0.0125, latime / 2 - 0.0125):  # end blocks
        bloc(m, "corp", 0.025, adancime, 0.09, x, -0.02, 0, 0.006)
    clape(m, 36, 96, x_clape, pas)  # C2 to C7: 36 white keys

    # pitch and modulation wheels, half sunk into the case
    for x in (-0.445, -0.415):
        m.adauga("cauciuc", cilindru(0.026, 0.014, (x, 0.068, 0.07), axa="x", sectiuni=40))
    # on the panel (its top is at 0.11): a screen in a glass frame, sliders, knobs, buttons
    m.adauga("sticla", cutie((0.17, 0.004, 0.07), (-0.02, 0.111, -0.1)))
    m.adauga("ecran", cutie((0.15, 0.002, 0.05), (-0.02, 0.1135, -0.1)))
    for x in np.linspace(-0.4, -0.25, 4):
        m.adauga("gaura", cutie((0.004, 0.001, 0.08), (x, 0.1105, -0.1)))
        m.adauga("buton", cutie((0.014, 0.012, 0.009), (x, 0.116, -0.1 + 0.03 * np.sin(x * 40))))
    for x in np.linspace(0.12, 0.42, 6):
        for z in (-0.13, -0.075):
            m.adauga("negru_mat", strung([(0, 0), (0.011, 0), (0.0095, 0.018), (0, 0.018)], (x, 0.11, z), 32))
            m.adauga("crom", cilindru(0.004, 0.001, (x, 0.1285, z), axa="y", sectiuni=16))
    for i, x in enumerate(np.linspace(-0.2, 0.07, 10)):
        m.adauga("led" if i in (2, 7) else "buton", cutie((0.016, 0.004, 0.01), (x, 0.112, -0.035)))
    return m


def _toba(m, raza, adancime, centru, inclinare=0.0, fata_fata="fata_toba", axa="y"):
    """A drum: shell, two heads, two hoops and the lugs on the shell. The shell is the "corp"
    part, whose material comes from the finish."""
    piese = []
    shell = trimesh.creation.cylinder(radius=raza, height=adancime - 0.012, sections=64)
    piese.append(("corp", shell))
    for semn, material in ((1, fata_fata), (-1, "fata_toba")):
        piese.append((material, trimesh.creation.cylinder(radius=raza - 0.004, height=0.003, sections=64)
                      .apply_translation((0, 0, semn * (adancime / 2 - 0.004)))))
        piese.append(("crom", trimesh.creation.annulus(r_min=raza - 0.004, r_max=raza + 0.006, height=0.014, sections=64)
                      .apply_translation((0, 0, semn * (adancime / 2 - 0.005)))))
    # the lugs: rounded, like small capsules on the shell
    lungime = min(0.06, adancime * 0.4)
    for k in range(10 if raza > 0.2 else 8):
        unghi = 2 * np.pi * k / (10 if raza > 0.2 else 8)
        piese.append(("crom", trimesh.creation.capsule(height=lungime - 0.012, radius=0.006, count=[12, 6])
                      .apply_translation((np.cos(unghi) * (raza + 0.004), np.sin(unghi) * (raza + 0.004), 0))))
    for material, p in piese:
        if axa == "y":
            roteste(p, -90, [1, 0, 0])
        roteste(p, inclinare, [1, 0, 0])
        p.apply_translation(centru)
        m.adauga(material, neted(p))


def _cinel(m, raza, centru, inclinare=10.0, material="bronz"):
    profil = [(0, 0.016), (0.03, 0.015), (0.048, 0.006), (raza, -0.005), (raza, -0.0065), (0.047, 0.0045), (0.03, 0.0135), (0, 0.0145)]
    c = strung(profil, sectiuni=96)
    roteste(c, inclinare, [1, 0, 0])
    m.adauga(material, c.apply_translation(centru))


def _stativ(m, jos, sus, material="crom", raza_picioare=0.27):
    """A stand: three legs from a collar down to the floor, and a tube up to the top."""
    jos = np.asarray(jos, float)
    guler = jos + (0, 0.3, 0)
    m.adauga(material, tub(guler, sus, 0.0095))
    for k in range(3):
        u = 2 * np.pi * k / 3 + np.pi / 6
        m.adauga(material, tub(guler, jos + (np.cos(u) * raza_picioare, 0.01, np.sin(u) * raza_picioare), 0.007))


def set_tobe():
    """A generic five-piece drum kit with hi-hat, crash and ride. The drummer sits at -z."""
    m = Model(TOBE)
    _toba(m, 0.28, 0.44, (0, 0.3, 0), axa="z", fata_fata="fata_neagra")  # bass drum, on its side
    for x in (-0.18, 0.18):  # its two front legs
        m.adauga("crom", tub((x * 1.3, 0.16, 0.16), (x * 1.9, 0.0, 0.25), 0.006))
    _toba(m, 0.127, 0.19, (-0.15, 0.74, -0.04), inclinare=-14)  # rack toms
    _toba(m, 0.152, 0.21, (0.17, 0.75, -0.03), inclinare=-14)
    m.adauga("crom", tub((0, 0.58, -0.02), (0, 0.7, -0.04), 0.011))
    _toba(m, 0.178, 0.36, (0.55, 0.44, -0.3))  # floor tom and its legs
    for u in (0.3, 2.4, 4.4):
        m.adauga("crom", tub((0.55 + np.cos(u) * 0.19, 0.48, -0.3 + np.sin(u) * 0.19),
                             (0.55 + np.cos(u) * 0.25, 0.0, -0.3 + np.sin(u) * 0.25), 0.006))
    _toba(m, 0.178, 0.14, (-0.47, 0.62, -0.3), inclinare=-6)  # snare on its stand
    _stativ(m, (-0.47, 0, -0.3), (-0.47, 0.54, -0.3))
    _stativ(m, (-0.82, 0, -0.18), (-0.82, 0.93, -0.18))  # hi-hat: two cymbals
    _cinel(m, 0.178, (-0.82, 0.93, -0.18), inclinare=0)
    _cinel(m, 0.178, (-0.82, 0.955, -0.18), inclinare=0)
    _stativ(m, (-0.6, 0, 0.12), (-0.6, 1.3, 0.1))  # crash
    _cinel(m, 0.203, (-0.6, 1.33, 0.1), inclinare=-14)
    _stativ(m, (0.82, 0, -0.02), (0.82, 1.1, -0.06))  # ride
    _cinel(m, 0.254, (0.82, 1.13, -0.06), inclinare=-12)
    return m


def set_tobe_electronice():
    """A generic electronic drum kit: rubber and mesh pads on a rack, and a sound module."""
    m = Model()

    def pad(raza, centru, inclinare, adancime=0.05):
        pad_ = trimesh.creation.cylinder(radius=raza, height=adancime, sections=48)
        plasa_ = trimesh.creation.cylinder(radius=raza - 0.012, height=0.004, sections=48).apply_translation((0, 0, adancime / 2))
        for material, p in (("cauciuc", pad_), ("plasa", plasa_)):
            roteste(p, -90, [1, 0, 0])
            roteste(p, inclinare, [1, 0, 0])
            m.adauga(material, neted(p.apply_translation(centru)))

    def cinel_pad(raza, centru, inclinare):
        _cinel(m, raza, centru, inclinare=inclinare, material="cauciuc")

    # rack: two posts, a bar across, two arms forward
    for x in (-0.42, 0.42):
        m.adauga("rack", tub((x, 0.0, 0.05), (x, 1.05, 0.05), 0.019, 20))
        m.adauga("rack", tub((x, 0.02, -0.2), (x, 0.02, 0.3), 0.017, 20))
        m.adauga("rack", tub((x, 0.62, 0.05), (x * 1.15, 0.62, -0.3), 0.017, 20))
    m.adauga("rack", tub((-0.45, 0.88, 0.05), (0.45, 0.88, 0.05), 0.019, 20))
    pad(0.127, (-0.3, 0.68, -0.25), -12)  # snare
    pad(0.1, (-0.14, 0.94, -0.06), -18)  # toms
    pad(0.1, (0.14, 0.94, -0.06), -18)
    pad(0.1, (0.45, 0.72, -0.28), -10)
    # kick tower with its pad facing the drummer
    m.adauga("rack", cutie((0.16, 0.3, 0.12), (0, 0.15, -0.05)))
    m.adauga("cauciuc", cilindru(0.075, 0.03, (0, 0.2, -0.125), axa="z"))
    m.adauga("plasa", cilindru(0.064, 0.004, (0, 0.2, -0.14), axa="z"))
    cinel_pad(0.15, (-0.62, 0.95, -0.15), 0)  # hi-hat
    m.adauga("rack", tub((-0.62, 0.0, -0.15), (-0.62, 0.95, -0.15), 0.008))
    cinel_pad(0.16, (-0.5, 1.2, 0.05), -14)  # crash
    m.adauga("rack", tub((-0.42, 0.88, 0.05), (-0.5, 1.2, 0.05), 0.008))
    cinel_pad(0.18, (0.58, 1.08, 0.0), -12)  # ride
    m.adauga("rack", tub((0.42, 0.88, 0.05), (0.58, 1.08, 0.0), 0.008))
    # sound module, turned toward the drummer
    modul = cutie((0.2, 0.13, 0.05), (0, 0, 0))
    roteste(modul, -60, [1, 0, 0])
    m.adauga("negru_mat", modul.apply_translation((-0.42, 1.12, 0.05)))
    m.adauga("led", cutie((0.08, 0.002, 0.03), (-0.42, 1.14, 0.025)))
    return m


def toba_mica():
    """A generic 14 x 5.5 inch snare drum, standing on the floor: a drum with a strainer, the lever
    that presses the snare wires against the bottom head."""
    m = Model({**TOBE, "Steel": {"corp": "Steel"}})
    raza = 0.178
    _toba(m, raza, 0.14, (0, 0.075, 0))
    m.adauga("crom", cutie((0.018, 0.05, 0.03), (raza + 0.012, 0.075, 0)))  # strainer
    m.adauga("crom", tub((raza + 0.022, 0.06, 0), (raza + 0.03, 0.105, 0.006), 0.003, 10))  # its lever
    m.adauga("crom", cutie((0.014, 0.03, 0.022), (-raza - 0.009, 0.075, 0)))  # butt plate, opposite
    return m


def cinel():
    """A generic 18 inch cymbal, lying on its edge on the floor."""
    m = Model()
    _cinel(m, 0.229, (0, 0.0066, 0), inclinare=0)
    return m


def hi_hat():
    """A generic pair of 14 inch hi-hat cymbals, closed: the bottom one upside down."""
    m = Model()
    _cinel(m, 0.178, (0, 0.016, 0), inclinare=180)
    _cinel(m, 0.178, (0, 0.03, 0), inclinare=0)
    return m


def pad():
    """A generic sampling pad: nine rubber pads to hit with sticks, a screen and knobs behind them.
    The player stands at +z."""
    m = Model()
    bloc(m, "negru_mat", 0.38, 0.32, 0.06, 0, 0, 0, 0.008)
    for rand, z in enumerate((0.115, 0.035, -0.045)):
        for x in (-0.105, 0, 0.105):
            p = placa(dreptunghi_rotunjit(0.094, 0.07, 0.01, (x, -z)), 0.06, 0.068, raza=0.003)
            m.adauga("plasa", p.apply_transform(CULCAT))
            m.adauga("ecran", cutie((0.05, 0.0015, 0.003), (x, 0.0605, z - 0.039)))  # a light above each
    m.adauga("sticla", cutie((0.12, 0.003, 0.05), (-0.09, 0.0605, -0.122)))
    m.adauga("ecran", cutie((0.105, 0.002, 0.036), (-0.09, 0.0625, -0.122)))
    for x in (0.04, 0.09, 0.14):
        m.adauga("negru_lucios", strung([(0, 0), (0.01, 0), (0.0085, 0.016), (0, 0.016)], (x, 0.06, -0.122), 32))
    return m


def chitara_electrica_singlecut():
    """A generic single-cutaway electric guitar: a thicker body, the bass side rounded, two
    humbuckers, four knobs, a bridge and a separate tailpiece."""
    m = Model(finisaje("Sunburst"))
    corp = contur_neted([
        (0, 0.025), (0.105, 0.04), (0.16, 0.1), (0.168, 0.17), (0.152, 0.245), (0.127, 0.3),
        (0.128, 0.345), (0.115, 0.4), (0.094, 0.445), (0.075, 0.468), (0.058, 0.452), (0.046, 0.418),
        (0.033, 0.402), (0, 0.47), (-0.04, 0.472), (-0.085, 0.458), (-0.118, 0.43), (-0.136, 0.385),
        (-0.137, 0.335), (-0.128, 0.3), (-0.152, 0.245), (-0.168, 0.17), (-0.16, 0.1), (-0.105, 0.04),
    ])
    m.adauga("corp", placa(corp, -0.025, 0.025, raza=0.006))
    m.contururi["corp"] = corp
    y_pod = gat_si_corzi(m, {
        "y_nut": 0.872, "scala": 0.648, "l_nut": 0.043, "l_calcai": 0.057,
        "z_gat": (0.016, 0.0305), "taste": 22, "semne": [3, 5, 7, 9, 12, 15, 17, 19, 21],
        "lemn_gat": "mahon",
        "cap": [(-0.021, 0.873), (0.021, 0.873), (0.044, 0.937), (0.05, 1.007), (0.04, 1.055), (0, 1.069),
                (-0.04, 1.055), (-0.05, 1.007), (-0.044, 0.937)],
        "chei": [(-0.034, 0.932), (-0.037, 0.982), (-0.034, 1.029), (0.034, 0.932), (0.037, 0.982), (0.034, 1.029)],
        "ordine_chei": [0, 1, 2, 5, 4, 3], "raza_ax": 0.003, "raza_cheie": 0.008,
        "x_pod": np.linspace(-0.026, 0.026, 6), "x_nut": np.linspace(-0.0175, 0.0175, 6),
        "z_pod": 0.041, "raze_corzi": [0.0007, 0.0006, 0.0005, 0.0004, 0.00035, 0.0003], "corzi": "corzi",
    })
    # bridge on two posts, and the tailpiece behind it
    m.adauga("crom", cutie((0.084, 0.01, 0.007), (0, y_pod, 0.037)))
    for x in (-0.041, 0.041):
        m.adauga("crom", cilindru(0.0045, 0.012, (x, y_pod, 0.031), axa="z", sectiuni=20))
    m.adauga("crom", placa(dreptunghi_rotunjit(0.086, 0.014, 0.006, (0, y_pod - 0.05)), 0.025, 0.036, raza=0.003))
    doze(m, [0.262, 0.372], 0.07, 0.025, 6)
    butoane(m, [(0.07, 0.112), (0.12, 0.092), (0.086, 0.168), (0.135, 0.148)], 0.025)
    # pickup switch on the upper bass side, and a strap button
    m.adauga("crom", cilindru(0.006, 0.003, (-0.1, 0.41, 0.0265), axa="z"))
    m.adauga("crom", tub((-0.1, 0.41, 0.0265), (-0.1, 0.41, 0.0465), 0.0012, 10))
    m.adauga("os", trimesh.creation.icosphere(2, 0.0035).apply_translation((-0.1, 0.41, 0.0485)))
    m.adauga("crom", cilindru(0.005, 0.01, (0, 0.021, 0), axa="y", sectiuni=20))
    return m


# file name (without .glb): the function that builds it
MODELE = {
    "chitara-electrica": chitara_electrica,
    "chitara-electrica-singlecut": chitara_electrica_singlecut,
    "chitara-acustica": chitara_acustica,
    "chitara-bas": chitara_bas,
    "pian-digital": pian_digital,
    "sintetizator": sintetizator,
    "set-tobe": set_tobe,
    "set-tobe-electronice": set_tobe_electronice,
    "toba-mica": toba_mica,
    "cinel": cinel,
    "hi-hat": hi_hat,
    "pad": pad,
}
# these also get a left-handed file, "<name>-stangaci.glb": the same model, mirrored
CU_STANGACI = ("chitara-electrica", "chitara-electrica-singlecut", "chitara-acustica", "chitara-bas")


if __name__ == "__main__":
    import sys

    DOSAR.mkdir(exist_ok=True)
    for nume, functie in MODELE.items():
        if len(sys.argv) > 1 and nume not in sys.argv[1:]:
            continue  # python date_exemplu/genereaza_modele.py cinel: only that one
        model = functie()
        model.salveaza(f"{nume}.glb")
        if nume in CU_STANGACI:
            model.salveaza(f"{nume}-stangaci.glb", oglindit=True)
