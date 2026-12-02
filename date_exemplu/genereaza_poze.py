"""Makes the product pictures in date_exemplu/poze/: one picture of every sample 3D model in every
finish, drawn by the same <model-viewer> the product page uses, in a browser with no window.

You don't need this to run the site: the pictures are already there. Run it after changing the
models (genereaza_modele.py), from the project folder:

    pip install playwright pillow
    playwright install chromium
    python date_exemplu/genereaza_poze.py                 all of them, a few minutes
    python date_exemplu/genereaza_poze.py chitara-bas     only the files whose name starts like that

How it works: a small web server serves the project folder (a browser won't load a .glb from a
file:// address), Playwright opens a page with one <model-viewer>, and for every model and finish
it sets src and variant-name, waits for the drawing, takes a screenshot and saves it as WebP.

The names say what's in them: chitara-bas-stangaci-ocean-blue.webp is the left-handed bass in
Ocean Blue; a model with no finishes gets just its own name, like cinel.webp.
"""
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
LATIME, INALTIME = 1200, 900  # 4:3, like the cards and the product page
FUNDAL = "#fbfcfb"  # --sidef in site.css: the product page's picture frame

# How to look at each model (model-viewer's own settings; the left-handed files use the same ones,
# mirrored). orientation turns the model ("roll pitch yaw"): the guitars lie on their backs, the
# neck pointing up and to the right. camera-orbit is where the camera is: around (0deg: in front),
# down from straight above (90deg: level with the floor), and how far, as a share of the distance
# that would fit the whole model in the frame.
def chitara(departare):
    return {"orientation": "0deg -90deg -54deg", "camera-orbit": f"0deg 42deg {departare}"}


CAMERE = {
    "chitara-electrica": chitara("74%"),
    "chitara-electrica-singlecut": chitara("74%"),
    "chitara-acustica": chitara("76%"),
    "chitara-bas": chitara("70%"),
    "pian-digital": {"camera-orbit": "-18deg 58deg 78%"},
    "sintetizator": {"camera-orbit": "-18deg 55deg 80%"},
    "set-tobe": {"camera-orbit": "16deg 66deg 72%"},
    "set-tobe-electronice": {"camera-orbit": "200deg 56deg 82%"},
    "toba-mica": {"camera-orbit": "18deg 50deg 122%"},
    "cinel": {"camera-orbit": "10deg 38deg 116%"},
    "hi-hat": {"camera-orbit": "10deg 62deg 104%"},
    "pad": {"camera-orbit": "-12deg 42deg 98%"},
}

PAGINA = f"""<!doctype html>
<html><head><meta charset="utf-8">
<script type="module" src="/instruments/static/js/vendor/model-viewer.min.js"></script>
<style>
  body {{ margin: 0; background: {FUNDAL}; }}
  model-viewer {{ width: {LATIME}px; height: {INALTIME}px; display: block; --poster-color: transparent; }}
  model-viewer::part(default-progress-bar) {{ display: none; }}
</style></head>
<body><model-viewer interaction-prompt="none" field-of-view="20deg" min-camera-orbit="auto auto 1%"
  shadow-intensity="0.9" shadow-softness="0.5" exposure="1.05"></model-viewer></body></html>
"""


def finisaje(fisier):
    """The finishes stored in a .glb (its KHR_materials_variants list), read from its JSON part."""
    date = fisier.read_bytes()
    lungime = struct.unpack_from("<I", date, 12)[0]
    gltf = json.loads(date[20 : 20 + lungime])
    return [v["name"] for v in gltf.get("extensions", {}).get("KHR_materials_variants", {}).get("variants", [])]


def nume_poza(model, finisaj):
    """chitara-bas-stangaci + Ocean Blue -> chitara-bas-stangaci-ocean-blue.webp"""
    return f"{model}-{finisaj.lower().replace(' ', '-')}.webp" if finisaj else f"{model}.webp"


def porneste_serverul():
    """A web server for the project folder, on a free port, in the background. Returns its address."""
    class Linistit(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):  # no line printed for every file served
            pass

    handler = functools.partial(Linistit, directory=str(PROIECT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"


# Loads one model in the page's <model-viewer> and waits until it's drawn; an error stops the script.
INCARCA = """([src, setari]) => new Promise((gata, eroare) => {
    const v = document.querySelector('model-viewer');
    for (const [a, valoare] of Object.entries(setari)) v.setAttribute(a, valoare);
    v.addEventListener('load', () => gata(), {once: true});
    v.addEventListener('error', e => eroare(new Error(e.detail.type + ': ' + src)), {once: true});
    v.src = src;
})"""

# Switches to another finish and waits until it's applied.
FINISAJ = """nume => new Promise(gata => {
    const v = document.querySelector('model-viewer');
    v.addEventListener('variant-applied', () => gata(), {once: true});
    v.variantName = nume;
})"""


def main():
    filtre = sys.argv[1:]
    fisiere = [f for f in sorted(MODELE.glob("*.glb")) if not filtre or f.stem.startswith(tuple(filtre))]
    POZE.mkdir(exist_ok=True)
    adresa = porneste_serverul()
    # model-viewer needs WebGL; with no graphics card, Chromium draws it in software (SwiftShader)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader", "--ignore-gpu-blocklist"])
        pagina = browser.new_page(viewport={"width": LATIME, "height": INALTIME})
        pagina.set_default_timeout(60_000)
        pagina.route(adresa + "/pagina", lambda ruta: ruta.fulfill(body=PAGINA, content_type="text/html"))

        for fisier in fisiere:
            # a fresh page for every model: nothing from the previous one (its finish, its camera) carries over
            pagina.goto(adresa + "/pagina")
            pagina.wait_for_function("customElements.get('model-viewer') !== undefined")
            setari = CAMERE[fisier.stem.removesuffix("-stangaci")]
            pagina.evaluate(INCARCA, [f"{adresa}/date_exemplu/modele3d/{fisier.name}", setari])
            for finisaj in finisaje(fisier) or [None]:
                if finisaj:
                    pagina.evaluate(FINISAJ, finisaj)
                pagina.wait_for_timeout(1500)  # the shadow and a few frames, drawn in software
                png = pagina.locator("model-viewer").screenshot()
                destinatie = POZE / nume_poza(fisier.stem, finisaj)
                Image.open(io.BytesIO(png)).convert("RGB").save(destinatie, "WEBP", quality=82, method=6)
                print(f"{destinatie.name}: {destinatie.stat().st_size // 1024} KB")
        browser.close()


if __name__ == "__main__":
    main()
