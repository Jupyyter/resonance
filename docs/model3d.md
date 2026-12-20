# The 3D model on the product page

A product page whose instrument has a 3D model shows it first, where the picture would be. Visitors can drag to turn it, zoom with Ctrl and the mouse wheel or with two fingers, and, on a phone that supports it, place it in their room with augmented reality. Under it, a row of thumbnails chooses what's shown: the model, the instrument's picture, or one of the other pictures in its gallery (docs/aspect.md, "An instrument's page").

Every sample instrument has all three: a stand-in model in its own finish (Ocean Blue, Sunburst...), a picture of that model, and a few more views of it (the front, the body, the headstock, the back). Where they come from is in "The sample models" and "The sample pictures" below.

## How it fits together

| Piece | Where | What it does |
|---|---|---|
| The file | `media/modele3d/*.glb` | The model itself, uploaded in the admin like a picture |
| The fields | `Instrument.model_3d`, `model_3d_variant`, `model_3d_credit` in `models.py` | Where the file is, which of its finishes to show, and who made it |
| The checks | `model_glb()`, `finisaje_glb()` in `validatori.py`; `Instrument.clean()` | Refuses files that aren't real `.glb` or are over 20 MB, and a finish the file doesn't have |
| The viewer | `static/js/vendor/model-viewer.min.js` | Google's `<model-viewer>` element: loads the file and draws it |
| The page | `produs.html` | Puts `<model-viewer src="...">` where the picture was |
| The gallery | `InstrumentPicture` in `models.py` (`instrument.pictures`), filled in on the instrument's page in the admin | More pictures of the instrument, each with a caption in both languages and its place in the row |
| The light | `static/imagini/lumina-studio.hdr` | A photo studio's lamps, as a picture of everything around the model; made by `date_exemplu/genereaza_lumina.py` |
| The look | `site.css`, "the product page" and "3D model on the product page" | The stage it's on, the line that fills up while it loads, the thumbnails, the "3D" badge on the cards |
| A few extras | `static/js/model-3d.js` | The wheel scrolls the page, and zooms only with Ctrl; no turning by itself for people who asked for less motion; how much has loaded; a message if the file fails |

### glTF and .glb

glTF is the standard file format for 3D on the web, "the JPEG of 3D". A model is points in space joined into triangles, plus materials: colour, how metallic, how rough, and an optional clear varnish layer. A `.glb` packs it all into one binary file: a 12-byte header that starts with the letters `glTF`, a JSON part that describes the scene, then the numbers for the points and triangles. The upload check reads those first letters, because a file's extension proves nothing.

Units are metres, so in augmented reality a guitar shows at its real size.

### model-viewer

`<model-viewer>` is a custom HTML element, made by Google and free to use (Apache 2.0 licence, in `model-viewer-LICENSE.txt`). Once its script has loaded, the browser knows the new tag. It downloads the `.glb`, draws it with WebGL (the browser's access to the graphics card), lights it, adds a soft shadow, and handles the mouse, touch and keyboard. Its attributes in `produs.html` set the behaviour:

- `camera-controls`: drag to turn, scroll or pinch to zoom. The model takes most of the window, so a plain turn of the wheel would stop the page from scrolling there: `model-3d.js` lets the viewer see the wheel only with Ctrl (Cmd on a Mac) held down
- `auto-rotate`: turns slowly until someone touches it
- `environment-image`: the light, a studio made in code (`lumina-studio.hdr`): a soft light overhead, a strip on each side, and dark panels, because chrome only looks like chrome with something dark to reflect. The sample pictures are taken in the same light, so a picture and its model look alike
- `tone-mapping="neutral"`: the colours stay the finish's own, not washed towards white
- `shadow-intensity`, `shadow-softness`, `exposure`: the shadow under it and the brightness
- `ar`: the "view in your space" button, shown only on devices that can do it
- `loading="eager"`: the model loads at once. There's no `poster` (a picture shown while it loads): the picture appeared for a moment and was then replaced by the model. The page's head also starts downloading the viewer and the `.glb` (`modulepreload`, `preload`), so the model is the first thing that shows; while it loads, a short line in its place fills up (`slot="progress-bar"`)
- `variant-name`: which finish to show, from `model_3d_variant`, when the file holds several

The script is served by the site itself (`static/js/vendor/`), not from Google's servers: the page works without depending on them, and visitors aren't tracked by a third party. It's about 1 MB, so `produs.html` loads it only on pages that have a model.

### The Windows setting in settings.py

The viewer is a JavaScript *module* (`<script type="module">`). Browsers refuse to run a module unless the server says the file is JavaScript. The development server works out a file's type from its extension, and on Windows it asks the registry, where other programs sometimes set `.js` to `text/plain`. `settings.py` therefore sets `.js` and `.glb` itself, with `mimetypes.add_type`.

### Finishes: one file, several colours

The same guitar comes in Black, Sunburst, Ocean Blue and more. Instead of a file per colour, glTF has an extension for it, `KHR_materials_variants`: the file stores the shapes once, a few extra materials, and a list saying which part takes which material in each finish. Here a guitar file with ten finishes is the size of one with a single colour.

`model_3d_variant` names the instrument's finish, and `produs.html` passes it to the viewer as `variant-name="Ocean Blue"`. Empty means the file's first finish, which is also what viewers that don't know the extension show (the phone's own AR viewer, for one). In the admin, a finish the file doesn't have is refused, and the message lists the ones it has: `finisaje_glb()` reads them from the file's JSON part, without loading the rest.

## The sample models

`date_exemplu/modele3d/` has 20 files. Sixteen instruments: four electric guitars (two cutaways and three single-coil pickups; a slab body with one cutaway; a carved top with two humbuckers; a thin body with two pointed horns), a dreadnought and a classical guitar, two basses (a split pickup and four tuners in a row; a modern one with two bar pickups), a digital piano, a 61-key synthesizer, a drum kit, an electronic kit, a snare drum, a cymbal, a pair of hi-hats and a sampling pad. Four of the guitars also come as a mirrored, left-handed file ending in `-stangaci`. The guitars, basses and keyboards hold every finish of `date_exemplu/genereaza_inserturi.py`; the drums have their own few.

They are made in code by `date_exemplu/genereaza_modele.py` and the `m3d_` files next to it (the shapes, the painted textures, the materials, then one file each for the guitars, the keyboards and the drums). They have what the real ones have: frets and strings, tuners, pickups with their pole pieces, knobs and switches, a bridge, strap buttons; keys that are separate pieces, a music stand, a screen; shells with lugs and hoops, stands with their legs, pedals. The measures are a real instrument's, in metres. They are shapes "in the style of" the usual ones, with no maker's name or logo, not models of the real Fender or Yamaha, and the page says so in the credit line. The wood grain, the sunburst and the tortoiseshell are pictures painted by the script: in a sunburst, the colour of each point depends on how far it is from the body's edge, so the dark band follows the outline like a sprayed one.

### Who gets which: `python manage.py modele_si_poze`

The command gives every instrument without a model or picture of its own a sample one, copied into `media/exemplu/`. `incarca_date` runs it at its end; run it yourself after adding instruments another way, like the SQL inserts.

- **The model**: by words in the name (a snare, a ride, a Les Paul, a Telecaster, an SPD pad, a TD- electronic kit...), otherwise by the category. The rules are the `REGULI` table of `instruments/modele_exemplu.py`. Left-handed instruments get the `-stangaci` file, where there is one.
- **The finish**: the first of the file's finishes named in the instrument's name or description (`Gibson SG Standard`: "Cherry finish with light play wear"). If none is, the file's first one; drum kits and snares get one picked from their name, so they don't all look the same.
- **The pictures**: the main one is the same model in the same finish. Where the samples have more views of it, they become the instrument's gallery (`InstrumentPicture`), each with its caption: Front, Body, Headstock, Back, From the side, From above, Close-up.
- **Your own files stay**: a model counts as a sample only while its credit is the sample credit, a picture only while it's in `media/exemplu/`. Upload your own in the admin and the command leaves it alone.

It can be run any number of times. Copies that are already there are reused, or replaced when the sample has changed. `python manage.py modele_si_poze --scoate` takes every sample model and picture away again, for when the shop has real ones.

To change the models:

```
pip install numpy pillow trimesh shapely mapbox-earcut scipy networkx
python date_exemplu/genereaza_modele.py
python date_exemplu/genereaza_poze.py
python manage.py modele_si_poze
```

`python date_exemplu/genereaza_modele.py chitara-bas cinel` remakes only those. `python date_exemplu/genereaza_lumina.py` remakes the studio's light; remake the pictures after it.

## The sample pictures

`date_exemplu/poze/` has 270 WebP files, squares of 1000 pixels with a see-through background, so a page can put them on any colour (the cards and the product page put them on parchment). There are two kinds:

- **the main picture** of every model in every finish (163 of them), for the cards and the product page: `chitara-bas-stangaci-ocean-blue.webp`;
- **the other views** (107), only for the models and finishes the sample catalogue uses: the front, the body, the headstock and the back of a guitar; the keys or the panel of a keyboard; a kit from the side and from above. Their names end in the view: `chitara-bas-ocean-blue--cap.webp` is that bass's headstock.

`date_exemplu/genereaza_poze.py` makes them with the same `<model-viewer>` the product page uses, in the same light. It starts a small web server for the project folder, opens a browser with no window (Playwright's Chromium, drawing WebGL in software), and for every model, finish and view sets them, waits until it's drawn and takes a screenshot. How each model is looked at in each view is in its `CAMERE` table: in the main picture a guitar leans with its neck towards the top right, which fills a square better than a guitar standing up. It needs `pip install playwright pillow` and `playwright install chromium`, and takes about six minutes. `--toate` makes the other views for every finish too, not only the catalogue's.

## Adding a real model

1. Find or make a `.glb` of the instrument. Places with free models: Sketchfab (filter by "Downloadable"; it offers each one as glTF), Poly Pizza, and the brand's own site. Read each model's licence: most free ones ask to be credited (CC BY), some forbid commercial use (CC BY-NC), which rules them out for a shop.
2. If it's in another format (`.fbx`, `.obj`, `.blend`), open it in Blender (free) and use File → Export → glTF 2.0, format "glTF Binary (.glb)".
3. Keep it light: a few MB at most. The site refuses files over 20 MB. gltf.report, a free web page, shows what takes the space and can shrink the textures.
4. In the admin, open the instrument, then the "3D model" section: upload the file and, if the licence asks for it, fill in the credit, like `Ana Pop, CC BY 4.0`. If the file holds several finishes, type the instrument's in "3D model finish". Replace the sample picture in "Details" too, with a photo of the real instrument, and add more photos of it at the bottom of the page, under "Pictures".

## Augmented reality

The AR button appears only on phones and tablets that support it:

- Android phones: Google's Scene Viewer, or WebXR in Chrome
- iPhones and iPads: Apple's Quick Look; model-viewer converts the model for it

It needs the site on HTTPS. On `localhost` on a computer, the button doesn't show.
