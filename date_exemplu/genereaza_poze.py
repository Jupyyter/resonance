"""Makes the product pictures in date_exemplu/poze/: every sample 3D model in every finish, drawn by
the same <model-viewer> the product page uses, in the same studio light, in a browser with no window.

You don't need this to run the site: the pictures are already there. Run it after changing the
models (genereaza_modele.py) or the lighting (genereaza_lumina.py), from the project folder:

    pip install playwright pillow
    playwright install chromium
    python date_exemplu/genereaza_poze.py                 all of them, about six minutes
    python date_exemplu/genereaza_poze.py chitara-bas     only the files whose name starts like that
    python date_exemplu/genereaza_poze.py --toate         the gallery's views for every finish too
    python date_exemplu/genereaza_poze.py --browser "C:/.../chrome.exe"    a Chrome you already have

Two kinds of picture:
- the main one, for the cards and the top of the product page: every model in every finish;
- the gallery's other views (the front, the body, the headstock, the back...): only for the
  models and finishes the sample catalogue (date.json) uses, found with the same rules as
  python manage.py modele_si_poze (instruments/modele_exemplu.py). --toate makes them for all.

The pictures are square, with a see-through background, so a page can put them on any colour.
Their names say what's in them: chitara-bas-stangaci-ocean-blue.webp is the left-handed bass in
Ocean Blue, chitara-bas-stangaci-ocean-blue--cap.webp its headstock; a model with no finishes
gets just its own name, like cinel.webp.

How it works: a small web server serves the project folder (a browser won't load a .glb from a
file:// address), Playwright opens a page with one <model-viewer>, and for every model, finish
and view it sets them, waits for the drawing, takes a screenshot and saves it as WebP.
"""
import argparse
import functools
import http.server
import io
import json
import struct
import sys
import threading
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

PROIECT = Path(__file__).resolve().parent.parent
MODELE = PROIECT / "date_exemplu" / "modele3d"
POZE = PROIECT / "date_exemplu" / "poze"
LATURA = 1000  # the pictures are squares this many pixels to a side
LUMINA = "/instruments/static/imagini/lumina-studio.hdr"

sys.path.insert(0, str(PROIECT))
from instruments.modele_exemplu import VEDERI, alege, nume_poza  # noqa: E402  (plain Python: no Django needed)

# How each model is looked at: the main picture under "", then the gallery's views by name (the
# names and their order are VEDERI, in instruments/modele_exemplu.py). In a view:
#   orbita       where the camera is: around the model (0deg: in front of it), down from straight
#                above (90deg: level with it), and how far, as a share of the distance that fits
#                the whole model in the picture;
#   orientation  the model turned first: "-42deg 0deg 0deg" leans a standing guitar to the right;
#   tinta        for a close-up: the point to look at, as shares of the model's width, height and
#                depth, and `departare`, how far from it, as a share of the model's longest side;
#   umbra        the shadow on the floor, for what stands on one.


def chitara(corp=0.21, departare_corp=1.55, departare_cap=0.74):
    """A guitar or bass: leaning in the main picture, like in a shop's catalogue, then standing
    straight from the front and the back, and close-ups of its body and headstock. corp: how
    high the middle of the body is, as a share of the instrument's length."""
    return {
        "": {"orientation": "-42deg 0deg 0deg", "orbita": "8deg 82deg 86%"},
        "fata": {"orbita": "0deg 90deg 100%"},
        "corp": {"orbita": "28deg 76deg", "tinta": (0.5, corp, 0.5), "departare": departare_corp},
        "cap": {"orbita": "-28deg 80deg", "tinta": (0.5, 0.91, 0.5), "departare": departare_cap},
        "spate": {"orbita": "180deg 90deg 100%"},
    }


def pe_podea(principala, **altele):
    """Something that stands on the floor: every view has its shadow."""
    vederi = {"": principala, **altele}
    return {nume: {"umbra": 0.9, **vedere} for nume, vedere in vederi.items()}


CAMERE = {
    "chitara-electrica": chitara(),
    "chitara-electrica-t": chitara(),
    "chitara-electrica-singlecut": chitara(),
    "chitara-electrica-sg": chitara(),
    "chitara-acustica": chitara(corp=0.25, departare_corp=1.8),
    "chitara-clasica": chitara(corp=0.25, departare_corp=1.8),
    "chitara-bas": chitara(corp=0.2, departare_corp=1.45),
    "chitara-bas-modern": chitara(corp=0.2, departare_corp=1.45),
    "pian-digital": pe_podea(
        {"orbita": "-20deg 58deg 100%"},
        sus={"orbita": "0deg 16deg 100%"},
        detaliu={"orbita": "32deg 56deg", "tinta": (0.2, 0.5, 0.6), "departare": 0.72},
    ),
    "sintetizator": pe_podea(
        {"orbita": "-20deg 55deg 100%"},
        sus={"orbita": "0deg 14deg 100%"},
        detaliu={"orbita": "-30deg 52deg", "tinta": (0.72, 0.6, 0.5), "departare": 0.8},
    ),
    "set-tobe": pe_podea(
        {"orbita": "20deg 72deg 88%"},
        lateral={"orbita": "-42deg 70deg 88%"},
        spate={"orbita": "196deg 62deg 90%"},  # where the drummer sits
    ),
    "set-tobe-electronice": pe_podea(
        {"orbita": "204deg 62deg 92%"},  # from the drummer's side: the pads lean towards it
        lateral={"orbita": "138deg 70deg 92%"},
        fata={"orbita": "22deg 72deg 92%"},
    ),
    "toba-mica": pe_podea(
        {"orbita": "18deg 58deg 114%"},
        lateral={"orbita": "64deg 84deg 108%"},
    ),
    "cinel": pe_podea({"orbita": "10deg 50deg 112%"}, sus={"orbita": "0deg 4deg 116%"}),
    "hi-hat": pe_podea({"orbita": "10deg 62deg 112%"}, sus={"orbita": "0deg 4deg 116%"}),
    "pad": pe_podea(
        {"orbita": "-14deg 44deg 112%"},
        sus={"orbita": "0deg 5deg 116%"},
        lateral={"orbita": "42deg 68deg 110%"},
    ),
}

PAGINA = f"""<!doctype html>
<html><head><meta charset="utf-8">
<script type="module" src="/instruments/static/js/vendor/model-viewer.min.js"></script>
<style>
  body {{ margin: 0; }}
  model-viewer {{ width: {LATURA}px; height: {LATURA}px; display: block; --poster-color: transparent; background: transparent; }}
  model-viewer::part(default-progress-bar) {{ display: none; }}
</style></head>
<body><model-viewer interaction-prompt="none" field-of-view="20deg" min-field-of-view="1deg" min-camera-orbit="auto auto 1%"
  environment-image="{LUMINA}" exposure="1.1" tone-mapping="neutral" shadow-softness="0.6"></model-viewer></body></html>
"""

# Loads one model in the page's <model-viewer> and waits until it's drawn; an error stops the script.
INCARCA = """src => new Promise((gata, eroare) => {
    const v = document.querySelector('model-viewer');
    v.addEventListener('load', () => gata(), {once: true});
    v.addEventListener('error', e => eroare(new Error(e.detail.type + ': ' + src)), {once: true});
    v.src = src;
})"""

# Switches to another finish and waits until it's applied (or two seconds, if it already was).
FINISAJ = """nume => new Promise(gata => {
    const v = document.querySelector('model-viewer');
    v.addEventListener('variant-applied', () => gata(), {once: true});
    setTimeout(gata, 2000);
    v.variantName = nume;
})"""

# Puts the camera where a view says, at once (model-viewer would glide there otherwise).
VEDERE = """async vedere => {
    const v = document.querySelector('model-viewer');
    v.orientation = vedere.orientation || '0deg 0deg 0deg';
    v.shadowIntensity = vedere.umbra || 0;
    // back to looking at the model's middle first: "how far fits the whole model" is measured from there
    v.cameraTarget = 'auto auto auto';
    await v.updateComplete;
    await v.updateFraming();
    if (vedere.tinta) {
        const c = v.getBoundingBoxCenter(), d = v.getDimensions(), [x, y, z] = vedere.tinta;
        v.cameraTarget = `${c.x + (x - 0.5) * d.x}m ${c.y + (y - 0.5) * d.y}m ${c.z + (z - 0.5) * d.z}m`;
        v.cameraOrbit = `${vedere.orbita} ${vedere.departare * Math.max(d.x, d.y, d.z)}m`;
    } else {
        v.cameraOrbit = vedere.orbita;
    }
    await v.updateComplete;
    v.jumpCameraToGoal();
}"""

# The graphics card (or the software stand-in) the browser draws with, to print once.
DESENAT_DE = """() => {
    const gl = document.createElement('canvas').getContext('webgl2');
    const info = gl && gl.getExtension('WEBGL_debug_renderer_info');
    return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : 'unknown';
}"""


def finisaje(fisier):
    """The finishes stored in a .glb (its KHR_materials_variants list), read from its JSON part."""
    date = fisier.read_bytes()
    lungime = struct.unpack_from("<I", date, 12)[0]
    gltf = json.loads(date[20 : 20 + lungime])
    return [v["name"] for v in gltf.get("extensions", {}).get("KHR_materials_variants", {}).get("variants", [])]


def din_catalog(modele):
    """The (model, finish) pairs the sample catalogue's instruments get: the ones whose gallery
    is worth making. Read from date.json, the file python manage.py incarca_date loads."""
    date = json.loads((PROIECT / "date_exemplu" / "date.json").read_text(encoding="utf-8"))
    perechi = set()
    for i in date["instruments"]:
        alegere = alege(i["name"], i["description"], i["category"], i.get("left_handed", False), modele)
        if alegere:
            perechi.add(alegere)
    return perechi


def porneste_serverul():
    """A web server for the project folder, on a free port, in the background. Returns its address."""
    class Linistit(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):  # no line printed for every file served
            pass

    handler = functools.partial(Linistit, directory=str(PROIECT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"


def main():
    parser = argparse.ArgumentParser(description="Makes the sample product pictures from the sample 3D models.")
    parser.add_argument("modele", nargs="*", help="Only the model files whose name starts like this, like chitara-bas.")
    parser.add_argument("--toate", action="store_true", help="The gallery's views for every finish, not only the catalogue's.")
    parser.add_argument("--browser", help="The path of a Chrome or Chromium to use instead of Playwright's own.")
    args = parser.parse_args()

    toate = {f.stem: finisaje(f) for f in sorted(MODELE.glob("*.glb"))}
    cu_galerie = din_catalog(toate)
    fisiere = [nume for nume in toate if not args.modele or nume.startswith(tuple(args.modele))]
    POZE.mkdir(exist_ok=True)
    adresa = porneste_serverul()
    facute = 0
    with sync_playwright() as p:
        # model-viewer needs WebGL: the graphics card draws it, or Chromium itself where there's none (SwiftShader)
        browser = p.chromium.launch(
            executable_path=args.browser,
            args=["--ignore-gpu-blocklist", "--enable-gpu", "--enable-unsafe-swiftshader"],
        )
        pagina = browser.new_page(viewport={"width": LATURA, "height": LATURA})
        pagina.set_default_timeout(60_000)
        pagina.route(adresa + "/pagina", lambda ruta: ruta.fulfill(body=PAGINA, content_type="text/html"))

        for nume in fisiere:
            # a fresh page for every model: nothing from the previous one (its finish, its camera) carries over
            pagina.goto(adresa + "/pagina")
            pagina.wait_for_function("customElements.get('model-viewer') !== undefined")
            if not facute:
                print("Drawn by:", pagina.evaluate(DESENAT_DE))
            pagina.evaluate(INCARCA, f"{adresa}/date_exemplu/modele3d/{nume}.glb")
            camere = CAMERE[nume.removesuffix("-stangaci")]
            for finisaj in toate[nume] or [None]:
                if finisaj:
                    pagina.evaluate(FINISAJ, finisaj)
                for vedere, setari in camere.items():
                    if vedere and not (args.toate or (nume, finisaj) in cu_galerie):
                        continue
                    assert not vedere or vedere in VEDERI, f"{nume}: no view named {vedere} in VEDERI"
                    pagina.evaluate(VEDERE, setari)
                    pagina.wait_for_timeout(700)  # a few frames: the new finish, the camera, the shadow
                    png = pagina.locator("model-viewer").screenshot(omit_background=True)
                    destinatie = POZE / nume_poza(nume, finisaj, vedere)
                    Image.open(io.BytesIO(png)).convert("RGBA").save(destinatie, "WEBP", quality=84, method=4)
                    facute += 1
            print(f"{nume}: {len(toate[nume]) or 1} finish(es)")
        browser.close()
    print(f"{facute} pictures in {POZE.relative_to(PROIECT)}")


if __name__ == "__main__":
    main()
