"""Makes the lighting the instruments are shown in: instruments/static/imagini/lumina-studio.hdr.

A 3D model is lit by a picture of everything around it. This one is a photo studio, painted in
code: a big soft light overhead, a tall strip light on each side, a low glow behind, a weak wide
light near the camera, and a few dark panels, because polished chrome only looks like chrome
when it has something dark to reflect next to something bright. The 3D viewer on the product
page (produs.html) and the product pictures (genereaza_poze.py) both use it, so a picture and
its model look the same.

You don't need this to run the site: the file is already there. Run it to change the lighting,
from the project folder, then remake the pictures:

    pip install numpy
    python date_exemplu/genereaza_lumina.py
    python date_exemplu/genereaza_poze.py

The file is a Radiance .hdr: a picture whose pixels can be brighter than white, which is what a
lamp is. It covers the whole sphere around the model, unrolled like a map of the world: left to
right is all the way around, top to bottom is from straight up to straight down.
"""
from pathlib import Path

import numpy as np

DESTINATIE = Path(__file__).resolve().parent.parent / "instruments" / "static" / "imagini" / "lumina-studio.hdr"
LATIME, INALTIME = 512, 256

# the direction each pixel looks in: around (0: to the model's right, 90: where the camera stands,
# 180: its left, -90: behind it) and up (90: straight up)
_in_jur = (np.arange(LATIME) + 0.5) / LATIME * 360 - 180
_in_sus = 90 - (np.arange(INALTIME) + 0.5) / INALTIME * 180
IN_JUR, IN_SUS = np.meshgrid(_in_jur, _in_sus)

CALD, RECE, ALB = np.array([1.0, 0.975, 0.94]), np.array([0.95, 0.975, 1.0]), np.ones(3)


def panou(in_jur, in_sus, latime, inaltime, moale=10.0):
    """A rectangular lamp (or a dark panel) centred on a direction, its edges fading over `moale`
    degrees: 1 inside it, 0 outside."""
    d = (IN_JUR - in_jur + 180) % 360 - 180
    d = d * np.cos(np.radians(np.clip(IN_SUS, -89, 89)))  # a degree around is shorter near the poles
    pe_lat = np.clip((latime / 2 - np.abs(d)) / moale + 0.5, 0, 1)
    pe_inalt = np.clip((inaltime / 2 - np.abs(IN_SUS - in_sus)) / moale + 0.5, 0, 1)
    s = pe_lat * pe_inalt
    return s * s * (3 - 2 * s)


def studio():
    """The studio as rows of pixels, each a (red, green, blue) amount of light; 1 is paper white."""
    # the room itself: dim walls a little brighter towards the ceiling, a darker floor
    lumina = np.where(IN_SUS >= 0, 0.2 + 0.2 * np.clip(IN_SUS / 90, 0, 1), 0.16)[..., None] * np.array([1.0, 0.985, 0.96])
    tavan = np.clip((IN_SUS - 58) / 20, 0, 1)  # the overhead light: everything above 58 degrees
    lumina = lumina + (tavan * tavan * (3 - 2 * tavan))[..., None] * 3.6 * CALD
    for in_jur, in_sus, latime, inaltime, tarie, culoare in [
        (180, 24, 26, 58, 4.2, CALD),  # a strip light on the left
        (0, 24, 20, 50, 3.0, RECE),  # a weaker, cooler one on the right
        (-90, 10, 110, 12, 2.6, CALD),  # a low glow behind: it draws the model's edges
        (90, 12, 150, 70, 0.6, ALB),  # a wide weak light near the camera, so what faces it isn't dark
    ]:
        lumina = lumina + panou(in_jur, in_sus, latime, inaltime)[..., None] * tarie * culoare
    for in_jur, in_sus, latime, inaltime in [(-135, 6, 40, 18), (45, -30, 36, 16), (135, -30, 30, 14)]:  # dark panels
        lumina = lumina * (1 - 0.7 * panou(in_jur, in_sus, latime, inaltime, 8.0)[..., None])
    return lumina.astype(np.float32)


def scrie_hdr(cale, pixeli):
    """Writes the pixels as a Radiance .hdr: each pixel is three bytes of colour and one shared
    exponent (RGBE), so a pixel can be thousands of times brighter than another."""
    cel_mai_tare = pixeli.max(axis=-1)
    mantisa, exponent = np.frexp(np.maximum(cel_mai_tare, 1e-32))
    scara = np.where(cel_mai_tare > 1e-32, mantisa * 256.0 / np.maximum(cel_mai_tare, 1e-32), 0)
    rgbe = np.zeros(pixeli.shape[:2] + (4,), np.uint8)
    rgbe[..., :3] = np.clip(pixeli * scara[..., None], 0, 255).astype(np.uint8)
    rgbe[..., 3] = np.where(cel_mai_tare > 1e-32, exponent + 128, 0).astype(np.uint8)
    with open(cale, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n" + f"-Y {pixeli.shape[0]} +X {pixeli.shape[1]}\n".encode())
        f.write(rgbe.tobytes())


if __name__ == "__main__":
    scrie_hdr(DESTINATIE, studio())
    print(f"{DESTINATIE.name}: {DESTINATIE.stat().st_size // 1024} KB")
