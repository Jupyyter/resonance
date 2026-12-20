"""Makes the sample 3D models in date_exemplu/modele3d/: stand-ins for the sample instruments, built
in code, so the 3D viewer and the product pictures have something to show.

You don't need this to run the site: the .glb files are already there. Run it only to change or
remake them, from the project folder:

    pip install numpy pillow trimesh shapely mapbox-earcut scipy networkx
    python date_exemplu/genereaza_modele.py                     all of them, about a minute
    python date_exemplu/genereaza_modele.py chitara-bas cinel   only these
    python date_exemplu/genereaza_poze.py                       then the product pictures, from the new models

The work is in the files next to this one:

    m3d_forme.py     the shapes: boxes, tubes, lathe-turned shapes, pieces cut to an outline with
                     rounded edges, carved tops
    m3d_texturi.py   the pictures painted on them: wood grain, sunbursts, tortoiseshell
    m3d_fisier.py    the materials and finishes, and the writing of a .glb file
    m3d_chitare.py   the guitars and basses
    m3d_clape.py     the keyboards
    m3d_tobe.py      the drums, cymbals and electronic percussion

They're instruments "in the style of" the usual shapes (an S-type, a single-cut, a dreadnought),
measured like real ones, with no maker's name or logo: not copies of any brand's instrument. For
a real shop, replace them with models of the real instruments (docs/model3d.md says where to
find some).

One file holds every finish of its instrument (Black, Ocean Blue, Sunburst...) as glTF "material
variants": the shapes are stored once, the finishes are a few extra materials. Four of the guitars
also get a left-handed file (-stangaci), a mirror image of the right-handed one.

Units are metres, like in every glTF file, so the viewer can show them at their real size in
augmented reality. Y points up and the front faces +Z: glTF's convention.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the m3d_ files sit next to this one

import m3d_chitare  # noqa: E402
import m3d_clape  # noqa: E402
import m3d_tobe  # noqa: E402

# file name: the function that builds it. The names are the ones manage.py modele_si_poze gives out.
MODELE = {
    "chitara-electrica": m3d_chitare.chitara_s,  # two cutaways, three single-coil pickups
    "chitara-electrica-t": m3d_chitare.chitara_t,  # a slab body with one cutaway, two single-coils
    "chitara-electrica-singlecut": m3d_chitare.chitara_lp,  # a carved top, two humbuckers
    "chitara-electrica-sg": m3d_chitare.chitara_sg,  # a thin bevelled body with two pointed horns
    "chitara-acustica": m3d_chitare.chitara_acustica,  # a dreadnought
    "chitara-clasica": m3d_chitare.chitara_clasica,  # nylon strings, a slotted headstock
    "chitara-bas": m3d_chitare.bas_p,  # a split pickup, four tuners in a row
    "chitara-bas-modern": m3d_chitare.bas_modern,  # two bar pickups, 24 frets, black hardware
    "pian-digital": m3d_clape.pian_digital,
    "sintetizator": m3d_clape.sintetizator,
    "set-tobe": m3d_tobe.set_tobe,
    "set-tobe-electronice": m3d_tobe.set_tobe_electronice,
    "toba-mica": m3d_tobe.toba_mica,
    "cinel": m3d_tobe.un_cinel,
    "hi-hat": m3d_tobe.hi_hat,
    "pad": m3d_tobe.pad_percutie,
}
# these also get a mirrored, left-handed file
CU_STANGACI = ("chitara-electrica", "chitara-electrica-singlecut", "chitara-acustica", "chitara-bas")


def main():
    cerute = sys.argv[1:]
    necunoscute = [nume for nume in cerute if nume not in MODELE]
    if necunoscute:
        sys.exit(f"No model named {', '.join(necunoscute)}. The models: {', '.join(MODELE)}.")
    for nume, construieste in MODELE.items():
        if cerute and nume not in cerute:
            continue
        model = construieste()
        model.salveaza(f"{nume}.glb")
        if nume in CU_STANGACI:
            model.salveaza(f"{nume}-stangaci.glb", oglindit=True)


if __name__ == "__main__":
    main()
