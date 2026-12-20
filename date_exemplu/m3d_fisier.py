"""The materials of the sample 3D models, and how a model is written to a .glb file.

Used by genereaza_modele.py and the m3d_* files next to it.
"""
import json
import struct
from collections import defaultdict
from pathlib import Path

import numpy as np

from m3d_forme import uneste
from m3d_texturi import PAS, PICTURI, TEXTURI, jpeg

DOSAR = Path(__file__).resolve().parent / "modele3d"


def mat(culoare, asperitate=0.5, metal=0.0, lac=0.0, lumina=0.0, textura=None, pictura=None, transparent=False):
    """A material. A metal reflects its surroundings; `asperitate` (roughness, 0-1) blurs the
    reflection; `lac` (clearcoat, 0-1) is a glossy varnish on top, as on a lacquered body; `lumina`
    makes it glow by itself (lights, screens).

    textura: a picture from m3d_texturi.TEXTURI that repeats across the piece (wood grain), tinted
    by the colour. pictura: one from PICTURI, painted for the piece's own outline (a sunburst)."""
    return {"culoare": culoare, "asperitate": asperitate, "metal": metal, "lac": lac, "lumina": lumina,
            "textura": textura, "pictura": pictura, "transparent": transparent}


MATERIALE = {
    # woods
    "artar": mat("#e2bd85", 0.42, lac=0.5, textura="fibra_fina"),  # maple, under a satin varnish
    "artar_copt": mat("#a9733d", 0.45, lac=0.4, textura="fibra_fina"),  # roasted maple
    "mahon": mat("#7a3a22", 0.45, lac=0.7, textura="fibra_pori"),  # mahogany
    "molid": mat("#ecc98f", 0.4, lac=0.8, textura="fibra_molid"),  # spruce
    "cedru": mat("#b9733f", 0.42, lac=0.7, textura="fibra_molid"),  # cedar
    "palisandru": mat("#ffffff", 0.62, textura="palisandru"),  # rosewood: the colour is in its picture
    "abanos": mat("#ffffff", 0.45, textura="abanos"),  # ebony
    "nuc": mat("#5a3a26", 0.5, lac=0.5, textura="fibra_pori"),  # walnut
    # plastics
    "alb": mat("#f1efe6", 0.35),  # pickguards, pickup covers, knobs
    "crem": mat("#e9dcba", 0.35),  # binding, pickup rings
    "menta": mat("#dfe6d2", 0.35),  # an aged "mint" pickguard
    "negru_lucios": mat("#0d0d0e", 0.22, lac=1.0),
    "negru_mat": mat("#161617", 0.55),
    "plastic_negru": mat("#111112", 0.32),
    "carapace": mat("#ffffff", 0.22, lac=1.0, textura="carapace"),  # tortoiseshell
    "perlat": mat("#ffffff", 0.25, lac=0.6, textura="perlat"),  # pearloid
    "chihlimbar": mat("#b5701c", 0.25, lac=1.0),  # amber knobs
    "os": mat("#ece3cc", 0.45),  # bone: nuts and saddles
    "sidef": mat("#f3efe6", 0.25, lac=0.5),  # mother of pearl: inlays
    "nailon": mat("#f4f1e8", 0.3),  # nylon strings
    # metals
    "crom": mat("#eceef0", 0.12, metal=1.0),
    "nichel": mat("#d2cdbf", 0.26, metal=1.0),
    "otel": mat("#c9cccf", 0.3, metal=1.0),
    "aur": mat("#d2a24c", 0.24, metal=1.0),
    "alama": mat("#b88d3e", 0.3, metal=1.0),  # brass saddles
    "corzi": mat("#d0d0ce", 0.32, metal=1.0),
    "corzi_infasurate": mat("#b4b2aa", 0.45, metal=1.0),  # wound strings: a little darker and duller
    "corzi_bronz": mat("#b98d55", 0.38, metal=1.0),
    "bronz": mat("#c8a04f", 0.3, metal=1.0, textura="santuri"),  # cymbals
    "metal_negru": mat("#1b1b1d", 0.38, metal=0.8),
    "rack": mat("#26272a", 0.4, metal=0.6),
    # the rest
    "gaura": mat("#050404", 1.0),  # the dark inside of a sound hole
    "interior": mat("#1c120b", 0.9),  # the bare wood seen at the bottom of it
    "rozeta": mat("#2a1a12", 0.5),
    "pian": mat("#151516", 0.38, lac=0.4),
    "clapa_alba": mat("#f4f1e9", 0.3, lac=0.4),
    "clapa_neagra": mat("#0e0e0f", 0.3, lac=0.5),
    "pasla": mat("#7d1420", 0.95),  # the red felt strip behind a piano's keys
    "grila": mat("#232426", 0.85),
    "buton": mat("#3d3e42", 0.5),
    "led": mat("#5fd38a", 0.3, lumina=1.0),
    "led_rosu": mat("#ff5a3c", 0.3, lumina=1.0),
    "ecran": mat("#9fc7d8", 0.2, lumina=0.85),
    "sticla": mat("#0b1013", 0.1, lac=1.0),
    "fata_toba": mat("#eeeadf", 0.7),
    "fata_neagra": mat("#141414", 0.5),
    "plasa": mat("#e9e8e4", 0.9),  # a mesh drum head
    "cauciuc": mat("#19191b", 0.8),
    "lac_tobe": mat("#4a1026", 0.4, lac=0.6),
    # the soft shade around a part (m3d_forme.umbra): black, as see-through as each of its points says
    "umbra": mat("#000000", 1.0, transparent=True),
}

# The finishes, named as in the instruments' names ("Fender Player Mustang, Ocean Blue") and in
# genereaza_inserturi.py. They're materials too. A model lists the ones it comes in.
FINISAJE = {
    "Black": mat("#0d0d0e", 0.25, lac=1.0),
    "Sunburst": mat("#ffffff", 0.45, lac=1.0, pictura="sunburst"),  # white: the colours are painted on
    "Olympic White": mat("#e9e6da", 0.35, lac=1.0),
    "Natural": mat("#d9ad6c", 0.5, lac=0.8, textura="fibra_frasin"),
    "Cherry": mat("#a3181f", 0.4, lac=1.0, textura="fibra_pori"),
    "Sea Foam Green": mat("#9fd6bf", 0.4, lac=1.0),
    "Candy Apple Red": mat("#b0101c", 0.35, metal=0.35, lac=1.0),
    "Vintage White": mat("#e6d9b6", 0.4, lac=1.0),
    "Ocean Blue": mat("#1d4e7c", 0.4, metal=0.3, lac=1.0),
    "Walnut": mat("#4b2a17", 0.5, lac=0.7, textura="fibra_pori"),
    "Butterscotch": mat("#dcab4e", 0.4, lac=1.0, textura="fibra_frasin_stearsa"),
    "Gold Top": mat("#c79a3c", 0.38, metal=0.75, lac=1.0),
    "Wine Red": MATERIALE["lac_tobe"],
    "Steel": MATERIALE["otel"],
    "White": mat("#eeede8", 0.38, lac=0.5),  # a keyboard's plain white and red, not a guitar's lacquer
    "Red": mat("#b3151b", 0.4, lac=0.5),
}
MATERIALE.update(FINISAJE)
# finishes that are one more look of the same paint job, used through a model's `altfel`
MATERIALE.update({
    "Sunburst tutun": mat("#ffffff", 0.42, lac=1.0, pictura="sunburst_tutun"),
    "Sunburst flacari": mat("#ffffff", 0.4, lac=1.0, pictura="sunburst_flacari"),
    "Flacari miere": mat("#ffffff", 0.4, lac=1.0, pictura="flacari_miere"),
})


def finisaje(*nume, piese=("corp",), restul=None, altfel=None):
    """The variants of a model: {finish: {part: material}}. The first one is the default: it's the
    one shown by viewers that know nothing of variants.

    piese: the parts that take the finish's own colour. restul: other parts whose material changes
    with some finishes, and what they're usually made of, like {"garda": "alb"} for a pickguard.
    altfel: what's different in a finish, like a black pickguard on a white guitar, or a body in
    another material than the finish's name: {finish: {part: material}}."""
    return {f: {**{p: f for p in piese}, **(restul or {}), **(altfel or {}).get(f, {})} for f in nume}


def _liniar(culoare):
    """#rrggbb as the light it stands for: glTF stores linear values, screens show sRGB."""
    canale = (int(culoare[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canale]


_jpeg_texturi = {}


def _textura_jpeg(nume):
    if nume not in _jpeg_texturi:
        _jpeg_texturi[nume] = jpeg(TEXTURI[nume]())
    return _jpeg_texturi[nume]


class Model:
    """The pieces of one instrument, grouped by material: one mesh per material in the file.

    A group can also be named after its role, like "corp" (the body): its material then depends on
    the finish, as `variante` says ({finish: {part: material}}, the first finish the default)."""

    def __init__(self, variante=None, roluri=None):
        self.parti = defaultdict(list)
        self.variante = variante or {}
        self.roluri = roluri or {}  # the material of the other parts named after a role: {"butoane": "alb"}
        self.contururi = {}  # part: its outline seen from the front, for the pictures painted on it

    def adauga(self, material, *plase):
        self.parti[material].extend(plase)
        return plase[0] if len(plase) == 1 else plase

    def salveaza(self, nume, oglindit=False, dosar=DOSAR):
        """Writes the model as dosar/nume. oglindit: mirrored left to right, the left-handed one."""
        glb = _Fisier()
        implicit = next(iter(self.variante.values()), {})
        nume_variante = list(self.variante)
        for parte, plase in self.parti.items():
            plasa = uneste(plase)
            # the materials this part takes: the default finish's first, then the other finishes'
            if parte in implicit:
                pe_material = defaultdict(list)
                for k, finisaj in enumerate(nume_variante):
                    pe_material[self.variante[finisaj][parte]].append(k)
            else:
                pe_material = {self.roluri.get(parte, parte): []}
            for material in pe_material:
                if material not in MATERIALE:
                    raise KeyError(f"{nume}: no material named {material!r} (part {parte!r})")
            contur = self.contururi.get(parte)
            cu_textura = any(MATERIALE[m]["textura"] for m in pe_material)
            cu_pictura = any(MATERIALE[m]["pictura"] for m in pe_material)
            uv0 = uv1 = None
            if cu_textura:  # the repeating pictures: half a metre of wood to a picture, unless the piece says where
                uv0 = np.vstack([p.uv if p.uv is not None else p.v[:, :2] / PAS for p in plase])
            if cu_pictura:  # the painted ones cover the outline's bounding box
                if contur is None:
                    raise ValueError(f"{nume}: part {parte!r} takes a painted finish, so it needs its outline in contururi")
                (x0, y0), (x1, y1) = contur.min(axis=0), contur.max(axis=0)
                uv1 = np.column_stack([(plasa.v[:, 0] - x0) / (x1 - x0), 1 - (plasa.v[:, 1] - y0) / (y1 - y0)])
            if oglindit:
                plasa.transforma(np.diag([-1.0, 1, 1, 1]))
            indici = [glb.material(m, contur if MATERIALE[m]["pictura"] else None, cheie=parte) for m in pe_material]
            mapari = [{"material": i, "variants": v} for i, v in zip(indici, pe_material.values())]
            glb.piesa(parte, plasa, uv0, uv1, indici[0], mapari if parte in implicit else None)
        octeti = glb.scrie(nume_variante)
        dosar.mkdir(exist_ok=True)
        (dosar / nume).write_bytes(octeti)
        print(f"{nume}: {len(octeti) // 1024} KB" + (f", {len(self.variante)} finishes" if self.variante else ""))


class _Fisier:
    """A .glb being put together: a JSON part (the scene, the materials, where the data is) and a
    binary part (the points, the triangles and the pictures)."""

    def __init__(self):
        self.json = {"asset": {"version": "2.0", "generator": "Resonance date_exemplu/genereaza_modele.py"},
                     "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [],
                     "accessors": [], "bufferViews": []}
        self.bucati, self.pozitie = [], 0
        self.materiale = {}  # (name, part for a painted one): index
        self.imagini = {}  # picture's key: texture index
        self.extensii = set()

    def _vedere(self, octeti, **altele):
        self.json["bufferViews"].append({"buffer": 0, "byteOffset": self.pozitie, "byteLength": len(octeti), **altele})
        octeti += b"\0" * (-len(octeti) % 4)  # every piece starts at a multiple of 4
        self.bucati.append(octeti)
        self.pozitie += len(octeti)
        return len(self.json["bufferViews"]) - 1

    def _accesor(self, valori, tip, tinta, cu_limite=False):
        componenta = {"float32": 5126, "uint16": 5123, "uint32": 5125, "uint8": 5121}[valori.dtype.name]
        a = {"bufferView": self._vedere(valori.tobytes(), target=tinta), "componentType": componenta,
             "count": len(valori), "type": tip}
        if cu_limite:
            a["min"], a["max"] = valori.min(axis=0).tolist(), valori.max(axis=0).tolist()
        self.json["accessors"].append(a)
        return len(self.json["accessors"]) - 1

    def _textura(self, cheie, octeti_jpeg, repetata):
        if cheie not in self.imagini:
            self.json.setdefault("samplers", [
                {"magFilter": 9729, "minFilter": 9987, "wrapS": 33648, "wrapT": 33648},  # repeats, mirrored
                {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071},  # stops at its edges
            ])
            self.json.setdefault("images", []).append({"bufferView": self._vedere(octeti_jpeg), "mimeType": "image/jpeg"})
            self.json.setdefault("textures", []).append({"sampler": 0 if repetata else 1, "source": len(self.json["images"]) - 1})
            self.imagini[cheie] = len(self.json["textures"]) - 1
        return self.imagini[cheie]

    def material(self, nume, contur=None, cheie=None):
        """The index of a material from MATERIALE, added on its first use. A painted one is painted
        for `contur`, so it belongs to one part (`cheie`)."""
        m = MATERIALE[nume]
        eticheta = (nume, cheie if m["pictura"] else None)
        if eticheta in self.materiale:
            return self.materiale[eticheta]
        pbr = {"baseColorFactor": _liniar(m["culoare"]) + [1.0], "metallicFactor": m["metal"], "roughnessFactor": m["asperitate"]}
        if m["pictura"]:
            poza = jpeg(PICTURI[m["pictura"]](contur), 88)
            pbr["baseColorTexture"] = {"index": self._textura(eticheta, poza, False), "texCoord": 1}
        elif m["textura"]:
            pbr["baseColorTexture"] = {"index": self._textura(m["textura"], _textura_jpeg(m["textura"]), True)}
        j = {"name": nume, "pbrMetallicRoughness": pbr}
        if m["lac"]:
            j["extensions"] = {"KHR_materials_clearcoat": {"clearcoatFactor": m["lac"], "clearcoatRoughnessFactor": 0.05}}
            self.extensii.add("KHR_materials_clearcoat")
        if m["lumina"]:
            j["emissiveFactor"] = [c * m["lumina"] for c in _liniar(m["culoare"])]
        if m["transparent"]:
            j["alphaMode"] = "BLEND"
        self.json["materials"].append(j)
        self.materiale[eticheta] = len(self.json["materials"]) - 1
        return self.materiale[eticheta]

    def piesa(self, nume, plasa, uv0, uv1, material, mapari):
        """One mesh: its points, the way they face, their places on the pictures, its triangles."""
        atribute = {
            "POSITION": self._accesor(plasa.v.astype("<f4"), "VEC3", 34962, cu_limite=True),
            "NORMAL": self._accesor(plasa.n.astype("<f4"), "VEC3", 34962),
        }
        # a part with only a painted finish still needs a first set of places: the painted ones are the second
        if uv1 is not None and uv0 is None:
            uv0 = uv1
        if uv0 is not None:
            atribute["TEXCOORD_0"] = self._accesor(uv0.astype("<f4"), "VEC2", 34962)
        if uv1 is not None:
            atribute["TEXCOORD_1"] = self._accesor(uv1.astype("<f4"), "VEC2", 34962)
        if plasa.culori is not None:  # as bytes, 0-255: a quarter of the space
            culori = (np.clip(plasa.culori, 0, 1) * 255).round().astype("u1")
            atribute["COLOR_0"] = self._accesor(culori, "VEC4", 34962)
            self.json["accessors"][-1]["normalized"] = True
        # the triangles' corner numbers: 16-bit ones where they fit, half the space
        fete = plasa.f.astype("<u2" if len(plasa.v) < 65536 else "<u4").ravel()
        primitiva = {"attributes": atribute, "indices": self._accesor(fete, "SCALAR", 34963), "material": material}
        if mapari:
            primitiva["extensions"] = {"KHR_materials_variants": {"mappings": mapari}}
        self.json["meshes"].append({"name": nume, "primitives": [primitiva]})
        self.json["nodes"].append({"name": nume, "mesh": len(self.json["meshes"]) - 1})
        self.json["scenes"][0]["nodes"].append(len(self.json["nodes"]) - 1)

    def scrie(self, nume_variante):
        """The finished file's bytes: a 12-byte header, the JSON chunk, the binary chunk."""
        if nume_variante:
            # KHR_materials_variants: the list of finishes; each mesh says which material it takes
            # in which finish. A viewer that doesn't know the extension shows the default.
            self.json["extensions"] = {"KHR_materials_variants": {"variants": [{"name": v} for v in nume_variante]}}
            self.extensii.add("KHR_materials_variants")
        if self.extensii:
            self.json["extensionsUsed"] = sorted(self.extensii)
        binar = b"".join(self.bucati)
        self.json["buffers"] = [{"byteLength": len(binar)}]
        text = json.dumps(self.json, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)  # chunks must be a multiple of 4 bytes long
        corp = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(binar), 0x004E4942) + binar
        return struct.pack("<III", 0x46546C67, 2, 12 + len(corp)) + corp  # "glTF", version 2, length
