"""The sample keyboards: a digital piano and a synthesizer.

They lie on the floor: y is up, the player sits at +z. Units are metres.
"""
import numpy as np
from trimesh.transformations import rotation_matrix

from m3d_fisier import Model, finisaje
from m3d_forme import cilindru, cupola, cutie, dreptunghi_rotunjit, placa, strung
from m3d_texturi import PAS

# every finish but the sunburst: a keyboard's case is one colour
CLAVIATURI = finisaje("Black", "White", "Red", "Olympic White", "Natural", "Cherry", "Sea Foam Green", "Candy Apple Red",
                      "Vintage White", "Ocean Blue", "Walnut", altfel={"Black": {"corp": "pian"}})

IN_PICIOARE = rotation_matrix(np.radians(-90), [1, 0, 0])  # placa() builds along z; this lays its outline on the floor


def bloc(m, material, latime, adancime, inaltime, x, z, y0, raza, fara_fund=False):
    """A box with rounded corners and edges, standing on y0: a keyboard's case. x, z: its middle
    seen from above."""
    p = placa(dreptunghi_rotunjit(latime, adancime, min(0.02, adancime / 3), (x, -z)), y0, y0 + inaltime, raza=raza,
              fara_fund=fara_fund)
    p.uv = p.v[:, [1, 0]] / PAS  # a wooden case has its grain along the keyboard
    m.adauga(material, p.transforma(IN_PICIOARE))


def pe_panou(plasa):
    """A flat piece drawn as seen from above (its outline's +y towards the back), laid down."""
    return plasa.transforma(IN_PICIOARE)


def clape(m, prima, ultima, x0, pas, y_sus=0.094, z_fata=0.1425):
    """The keys from note `prima` to `ultima` (MIDI numbers: 21 is the lowest A of a piano, 108 its
    top C), the white ones `pas` wide, starting at x0. Returns where the last white key ends."""
    albe = (0, 2, 4, 5, 7, 9, 11)  # the white notes of an octave, counted from C
    index_alba = 0
    z_spate = z_fata - 0.145
    for nota in range(prima, ultima + 1):
        if nota % 12 in albe:
            x = x0 + pas * (index_alba + 0.5)
            m.adauga("clapa_alba", cutie((pas - 0.0009, 0.022, 0.145), (x, y_sus - 0.011, z_fata - 0.0725)))
            index_alba += 1
        else:
            x = x0 + pas * index_alba
            contur = dreptunghi_rotunjit(pas * 0.5, 0.094, 0.0012, (x, -(z_spate + 0.047)), pe_colt=2)
            m.adauga("clapa_neagra", pe_panou(placa(contur, y_sus - 0.002, y_sus + 0.0125, raza=0.0016, trepte=1, fara_fund=True)))
    capat = x0 + pas * index_alba
    m.adauga("pasla", cutie((capat - x0, 0.003, 0.004), ((x0 + capat) / 2, y_sus + 0.0005, z_spate + 0.001)))  # the felt behind the keys
    return capat


def buton_rotativ(m, x, z, y, raza=0.011, material="buton"):
    """A knob on a panel, with its pointer line."""
    m.adauga(material, strung([(0, 0), (raza, 0), (raza * 0.86, raza * 1.6), (0, raza * 1.6)], (x, y, z), 20))
    m.adauga("clapa_alba", cutie((0.0012, 0.0006, raza * 0.7), (x, y + raza * 1.6, z - raza * 0.45)))


def pian_digital():
    """A portable 88-key digital piano with its music rest."""
    m = Model(CLAVIATURI)
    latime, adancime = 1.326, 0.29
    bloc(m, "corp", latime, adancime, 0.072, 0, 0, 0, 0.012)  # the base
    bloc(m, "corp", latime, 0.13, 0.128, 0, -0.08, 0, 0.012)  # the panel behind the keys
    for x in (-latime / 2 + 0.017, latime / 2 - 0.017):  # the blocks at the two ends
        bloc(m, "corp", 0.034, adancime, 0.104, x, 0, 0, 0.008)
    # notes 21 (A0) to 108 (C8): 52 white keys between the end blocks
    clape(m, 21, 108, -latime / 2 + 0.034, (latime - 0.068) / 52)

    # on the panel (its top is at 0.128): speaker grilles, a row of buttons, a volume knob, a light
    y = 0.128
    for x in (-0.46, 0.46):
        m.adauga("grila", pe_panou(placa(dreptunghi_rotunjit(0.3, 0.062, 0.008, (x, 0.085)), y, y + 0.0008, fara_fund=True)))
    for x in np.linspace(-0.105, 0.2, 8):
        m.adauga("buton", pe_panou(placa(dreptunghi_rotunjit(0.024, 0.011, 0.002, (x, 0.062)), y, y + 0.0028, raza=0.0008, fara_fund=True)))
    buton_rotativ(m, -0.2, -0.066, y, 0.012)
    m.adauga("led", cupola([(0.0022, 0), (0.0018, 0.0008), (0, 0.0009)], (0, 0, 0), 8).transforma(IN_PICIOARE).muta((-0.155, y, -0.062)))
    # the music rest: a thin plate leaning back, standing in a slot at the back of the panel
    m.adauga("gaura", cutie((0.42, 0.0006, 0.006), (0, y + 0.0003, -0.118)))
    rest = pe_panou(placa(dreptunghi_rotunjit(0.44, 0.004, 0.0015, (0, 0)), 0, 0.2, raza=0.0015))
    m.adauga("negru_mat", rest.roteste(-14, [1, 0, 0]).muta((0, y - 0.004, -0.118)))
    return m


def sintetizator():
    """A 61-key synthesizer: pitch and modulation wheels, a screen, knobs, sliders and lit buttons."""
    m = Model(CLAVIATURI)
    latime, adancime, pas = 0.99, 0.33, 0.0236
    x_clape = -latime / 2 + 0.025 + 0.09  # a strip on the left for the two wheels
    bloc(m, "corp", latime, adancime, 0.072, 0, -0.02, 0, 0.01)  # the base
    bloc(m, "corp", latime, 0.17, 0.11, 0, -0.1, 0, 0.01)  # the panel behind the keys
    for x in (-latime / 2 + 0.0125, latime / 2 - 0.0125):  # the blocks at the two ends
        bloc(m, "corp", 0.025, adancime, 0.09, x, -0.02, 0, 0.006)
    clape(m, 36, 96, x_clape, pas)  # C2 to C7: 36 white keys

    # pitch and modulation wheels, half sunk into the case
    m.adauga("negru_mat", pe_panou(placa(dreptunghi_rotunjit(0.075, 0.1, 0.006, (-0.43, -0.07)), 0.072, 0.0728, fara_fund=True)))
    for x in (-0.445, -0.415):
        m.adauga("cauciuc", cilindru(0.026, 0.014, (x, 0.06, 0.07), axa="x", sectiuni=28))
    # on the panel (its top is at 0.11): a screen behind glass, sliders, knobs and buttons
    y = 0.11
    m.adauga("sticla", pe_panou(placa(dreptunghi_rotunjit(0.17, 0.07, 0.005, (-0.02, 0.1)), y, y + 0.0015, fara_fund=True)))
    m.adauga("ecran", pe_panou(placa(dreptunghi_rotunjit(0.148, 0.05, 0.002, (-0.02, 0.1)), y + 0.0015, y + 0.002, fara_fund=True)))
    for k, x in enumerate(np.linspace(-0.4, -0.25, 4)):
        m.adauga("gaura", cutie((0.004, 0.0008, 0.08), (x, y + 0.0004, -0.1)))
        m.adauga("buton", cutie((0.014, 0.011, 0.009), (x, y + 0.0055, -0.1 + (0.028, -0.01, 0.012, -0.026)[k])))
    for x in np.linspace(0.12, 0.42, 6):
        for z in (-0.13, -0.075):
            buton_rotativ(m, x, z, y)
    for i, x in enumerate(np.linspace(-0.2, 0.07, 10)):
        material = "led" if i in (2, 7) else "led_rosu" if i == 9 else "buton"
        m.adauga(material, pe_panou(placa(dreptunghi_rotunjit(0.017, 0.01, 0.002, (x, 0.035)), y, y + 0.003, raza=0.0008, fara_fund=True)))
    return m
