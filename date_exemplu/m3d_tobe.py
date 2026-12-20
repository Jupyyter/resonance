"""The sample drums, cymbals and electronic percussion.

These stand on the floor: y is up. A kit is looked at from +z; its drummer sits at -z, so the
drummer's left hand (the hi-hat's side on a right-handed kit) is at +x. Units are metres.
"""
import numpy as np
from trimesh.transformations import rotation_matrix, translation_matrix

from m3d_fisier import Model, finisaje
from m3d_forme import (
    Plasa, cerc, cilindru, cupola, cutie, dreptunghi_rotunjit, inel, placa, sfera, strung, tub, tub_curb, umbra,
)
from m3d_texturi import PAS

IN_PICIOARE = rotation_matrix(np.radians(-90), [1, 0, 0])  # shapes are turned around z; this stands them up along y

# a drum's shell takes the finish; the first is the one a viewer shows by default
TOBE = finisaje("Wine Red", "Black", "Ocean Blue", "Natural", "Olympic White")


def _inclinat(grade, axa=(1, 0, 0)):
    return rotation_matrix(np.radians(grade), axa)


def _invelis(raza, inaltime, sectiuni=48):
    """The side of a cylinder around z, with places on a picture that wraps around it: a shell's
    wood grain runs around the drum, not up it."""
    u = np.linspace(0, 2 * np.pi, sectiuni + 1)
    c = np.column_stack([np.cos(u), np.sin(u)])
    jos, sus = -inaltime / 2, inaltime / 2
    v = np.vstack([np.column_stack([c * raza, np.full(len(u), z)]) for z in (jos, sus)])
    n = np.vstack([np.column_stack([c, np.zeros(len(u))])] * 2)
    k, rand = np.arange(sectiuni), sectiuni + 1
    fete = np.vstack([np.column_stack([k, k + 1, rand + k + 1]), np.column_stack([k, rand + k + 1, rand + k])])
    uv = np.vstack([np.column_stack([np.full(len(u), z / PAS), u * raza / PAS]) for z in (jos, sus)])
    return Plasa(v, fete, n, uv=uv)


def toba(m, raza, adancime, centru, axa="y", inclinare=0.0, sus="fata_toba", jos="fata_toba", urechi=8, cercuri_lemn=None,
         rotire=0.0):
    """A drum: a shell (the part "corp", which takes the finish), two heads, two hoops, and the
    lugs and tension rods that pull the hoops down. Built around z with the head that's played at
    +z; axa "y" stands it up, and inclinare then leans it towards the drummer. cercuri_lemn: the
    material of wide wooden hoops, as on a bass drum, held by claws instead of flanges."""
    piese = [("corp", _invelis(raza, adancime - 0.014))]
    latime_cerc = 0.036 if cercuri_lemn else 0.014
    for semn, material in ((1, sus), (-1, jos)):
        fata = cupola([(raza - 0.002, 0), (0, 0)], sectiuni=40)
        if semn < 0:
            fata.roteste(180, [1, 0, 0])
        piese.append((material, fata.muta((0, 0, semn * (adancime / 2 - 0.008)))))
        z_cerc = semn * (adancime / 2 - latime_cerc / 2 + 0.004)
        if cercuri_lemn:
            piese.append((cercuri_lemn, inel(raza - 0.004, raza + 0.011, latime_cerc, (0, 0, z_cerc), axa="z", sectiuni=48)))
        else:
            piese.append(("crom", inel(raza - 0.003, raza + 0.0055, latime_cerc, (0, 0, z_cerc), axa="z", sectiuni=48)))
            piese.append(("crom", inel(raza + 0.0055, raza + 0.0095, 0.003, (0, 0, z_cerc - semn * 0.004), axa="z", sectiuni=48)))
    # lugs: one row of long ones on a shallow drum, a row near each head on a deep one
    randuri = [0.0] if adancime < 0.26 else [adancime / 2 - 0.075, -(adancime / 2 - 0.075)]
    lungime = min(0.07, adancime * 0.42) if len(randuri) == 1 else 0.05
    for k in range(urechi):
        u = 2 * np.pi * (k + 0.5) / urechi
        radial, tangent = np.array([np.cos(u), np.sin(u), 0]), np.array([-np.sin(u), np.cos(u), 0])
        asezare = np.eye(4)
        asezare[:3, 0], asezare[:3, 1], asezare[:3, 2] = tangent, (0, 0, 1), radial
        for z in randuri:
            ureche = placa(dreptunghi_rotunjit(0.016, lungime, 0.005, pe_colt=3), 0, 0.012, raza=0.005, trepte=2, fara_fund=True)
            asezare[:3, 3] = radial * raza + (0, 0, z)
            piese.append(("crom", ureche.transforma(asezare)))
        for semn in (1, -1):  # the rods, from the hoop to the nearest lug
            z_ureche = (randuri[0] if semn > 0 else randuri[-1]) + semn * lungime / 2
            z_cerc = semn * (adancime / 2 - (0.012 if cercuri_lemn else 0.008))
            p = radial * (raza + 0.0075)
            piese.append(("crom", tub(p + (0, 0, z_ureche - semn * 0.004), p + (0, 0, z_cerc), 0.0022, 6)))
            if cercuri_lemn:  # the claw that hooks over a wooden hoop
                gheara = cutie((0.014, 0.012, 0.03), radial * (raza + 0.011) + (0, 0, semn * (adancime / 2 - 0.006)))
                piese.append(("crom", gheara.roteste(np.degrees(u), [0, 0, 1], gheara.v.mean(axis=0))))
    matrice = translation_matrix(centru) @ _inclinat(inclinare)
    if axa == "y":
        matrice = matrice @ IN_PICIOARE
    matrice = matrice @ _inclinat(rotire, (0, 0, 1))
    for material, plasa in piese:
        m.adauga(material, plasa.transforma(matrice))
    return matrice


def cinel_plasa(raza, sectiuni=56):
    """A cymbal around z, its bell up and its edge at z = 0: a thin shell, with the fine grooves
    its lathe left painted around it."""
    clopot, coborare = 0.25 * raza, 0.1 * raza  # the bell's radius; how far the bow falls from the bell to the edge

    def profil(r):  # height, and how steeply it falls, at radius r
        if r <= clopot:
            unghi = np.pi * r / (2 * clopot)
            return coborare + 0.1 * raza * np.cos(unghi), -0.1 * raza * np.pi / (2 * clopot) * np.sin(unghi)
        t = (r - clopot) / (raza - clopot)
        return coborare * (1 - t**1.4), -coborare * 1.4 * t**0.4 / (raza - clopot)

    raze = np.concatenate([np.linspace(0.005, clopot, 5), np.linspace(clopot, raza, 6)[1:]])
    u = np.linspace(0, 2 * np.pi, sectiuni + 1)
    c = np.column_stack([np.cos(u), np.sin(u)])
    v, n, uv = [], [], []
    for fata, grosime in ((1, 0.0), (-1, 0.0012)):  # the top, then the underside
        for r in raze:
            z, panta = profil(r)
            v.append(np.column_stack([c * r, np.full(len(u), z - grosime)]))
            normala = np.column_stack([-panta * c, np.ones(len(u))]) * fata
            n.append(normala / np.linalg.norm(normala, axis=1, keepdims=True))
            uv.append(np.column_stack([u / (2 * np.pi), np.full(len(u), r / raza)]))
    rand, cate = sectiuni + 1, len(raze)
    k = np.arange(sectiuni)
    fete = []
    for i in range(cate - 1):
        a, b = i * rand, (i + 1) * rand
        fete += [np.column_stack([a + k, b + k, b + k + 1]), np.column_stack([a + k, b + k + 1, a + k + 1])]
        a, b = (cate + i) * rand, (cate + i + 1) * rand
        fete += [np.column_stack([a + k, b + k + 1, b + k]), np.column_stack([a + k, a + k + 1, b + k + 1])]
    # the edge joins the two faces
    a, b = (cate - 1) * rand, (2 * cate - 1) * rand
    fete += [np.column_stack([a + k, b + k, b + k + 1]), np.column_stack([a + k, b + k + 1, a + k + 1])]
    return Plasa(np.vstack(v), np.vstack(fete), np.vstack(n), uv=np.vstack(uv))


def cinel(m, raza, centru, inclinare=0.0, rasturnat=False, material="bronz", axa_inclinare=(1, 0, 0)):
    """A cymbal put in place: lying level around y, leaned by `inclinare`."""
    plasa = cinel_plasa(raza)
    if rasturnat:
        plasa.roteste(180, [1, 0, 0])
    m.adauga(material, plasa.transforma(translation_matrix(centru) @ _inclinat(inclinare, axa_inclinare) @ IN_PICIOARE))


def trepied(m, x, z, guler, raza, material="crom", rotire=0.0, grosime=0.0065):
    """The three legs of a stand: from a collar at height `guler` out to the floor, each with a
    brace back to the tube, and a rubber foot."""
    for k in range(3):
        u = 2 * np.pi * k / 3 + np.radians(rotire)
        picior = np.array([x + np.cos(u) * raza, 0.012, z + np.sin(u) * raza])
        sus = np.array([x, guler, z])
        m.adauga(material, tub(sus, picior, grosime, 8))
        m.adauga(material, tub(sus + (picior - sus) * 0.55, (x, guler * 0.3, z), grosime * 0.75, 6))
        m.adauga("cauciuc", sfera(0.013, picior, 1))


def stativ_cinel(m, x, z, inaltime, raza_cinel, inclinare=-12.0, rotire=30.0, material="crom"):
    """A cymbal on its stand: three legs, a tube in two sections, the tilter, and the cymbal held
    between two felts under a wing nut."""
    trepied(m, x, z, 0.36, 0.3, material, rotire)
    m.adauga(material, tub((x, 0.08, z), (x, inaltime * 0.6, z), 0.011, 10))
    m.adauga(material, tub((x, inaltime * 0.55, z), (x, inaltime - 0.03, z), 0.008, 8))
    m.adauga(material, cilindru(0.015, 0.03, (x, inaltime * 0.6, z), axa="y", sectiuni=10))
    m.adauga(material, sfera(0.014, (x, inaltime - 0.03, z), 1))
    varf = np.array([x, inaltime - 0.03, z])
    sus = (_inclinat(inclinare) @ np.array([0, 1, 0, 0]))[:3]
    m.adauga(material, tub(varf, varf + sus * 0.07, 0.003, 6))
    cinel(m, raza_cinel, varf + sus * (0.035 - 0.1 * raza_cinel * 2), inclinare)
    m.adauga("pasla_gri", cilindru(0.016, 0.012, varf + sus * 0.055, axa="y", sectiuni=10).roteste(inclinare, [1, 0, 0], varf + sus * 0.055))


def pedala(m, x, z, lungime=0.28, material="crom"):
    """A foot pedal pointing towards the drummer (-z): a base plate and the footboard hinged at its
    heel, rising towards the drum."""
    m.adauga("metal_negru", cutie((0.1, 0.005, lungime), (x, 0.0025, z - lungime / 2)))
    talpa = cutie((0.082, 0.006, lungime * 0.92), (0, 0, 0))
    m.adauga(material, talpa.roteste(-13, [1, 0, 0]).muta((x, 0.045, z - lungime / 2)))


# ---------- The instruments ----------


def set_tobe():
    """A five-piece drum kit with its hardware: bass drum and pedal, two toms on it, a floor tom,
    a snare on its stand, hi-hat, crash and ride cymbals, and a stool."""
    m = Model(TOBE, roluri={"pasla_gri": "fata_toba"})
    # the bass drum lies on its side; wooden hoops in the shell's finish, a dark front head
    r_mare, a_mare = 0.279, 0.42
    y_mare = r_mare + 0.012
    toba(m, r_mare, a_mare, (0, y_mare, 0), axa="z", sus="fata_neagra", urechi=8, cercuri_lemn="corp", rotire=22.5)
    for semn in (-1, 1):  # its two spurs
        sus_ = np.array([semn * 0.2, y_mare - 0.2, 0.1])
        jos_ = np.array([semn * 0.4, 0.012, 0.3])
        m.adauga("crom", tub(sus_, jos_, 0.0065, 8), cutie((0.03, 0.035, 0.04), sus_))
        m.adauga("cauciuc", sfera(0.014, jos_, 1))
    # the pedal and its beater, on the drummer's side
    z_fata = -a_mare / 2
    pedala(m, 0, z_fata - 0.01)
    for x in (-0.05, 0.05):
        m.adauga("crom", tub((x, 0.0, z_fata - 0.03), (x, 0.2, z_fata - 0.03), 0.006, 8))
    m.adauga("crom", tub((-0.055, 0.2, z_fata - 0.03), (0.055, 0.2, z_fata - 0.03), 0.005, 8))
    m.adauga("crom", tub((0, 0.2, z_fata - 0.03), (0, 0.33, z_fata - 0.022), 0.003, 6))
    m.adauga("fata_toba", cilindru(0.024, 0.036, (0, 0.33, z_fata - 0.02), axa="z", sectiuni=14))

    # two toms on a holder that stands on the bass drum
    sus_mare = y_mare + r_mare
    m.adauga("crom", cutie((0.08, 0.016, 0.07), (0, sus_mare + 0.006, -0.02)), tub((0, sus_mare, -0.02), (0, sus_mare + 0.2, -0.02), 0.011, 10))
    for semn, raza, adancime in ((1, 0.127, 0.19), (-1, 0.152, 0.215)):
        centru = np.array([semn * 0.185, sus_mare + 0.255, -0.05])
        toba(m, raza, adancime, centru, inclinare=-16, urechi=6)
        brat = [(0, sus_mare + 0.17, -0.02), (semn * 0.03, sus_mare + 0.2, -0.02), (semn * (0.185 - raza - 0.02), sus_mare + 0.21, -0.03),
                (semn * (0.185 - raza - 0.004), sus_mare + 0.235, -0.04)]
        m.adauga("crom", tub_curb(brat, 0.008, 8))

    # the floor tom on its three legs
    r_podea, a_podea = 0.203, 0.37
    c_podea = np.array([-0.58, 0.49, -0.3])
    toba(m, r_podea, a_podea, c_podea, urechi=8)
    for u in np.radians([80, 200, 320]):
        dx, dz = np.cos(u), np.sin(u)
        puncte = [c_podea + (dx * (r_podea + 0.022), 0.12, dz * (r_podea + 0.022)), c_podea + (dx * (r_podea + 0.022), -0.26, dz * (r_podea + 0.022)),
                  c_podea + (dx * (r_podea + 0.04), -0.38, dz * (r_podea + 0.04)), (c_podea[0] + dx * (r_podea + 0.085), 0.014, c_podea[2] + dz * (r_podea + 0.085))]
        m.adauga("crom", tub_curb(puncte, 0.005, 8))
        m.adauga("crom", cutie((0.028, 0.045, 0.028), c_podea + (dx * (r_podea + 0.016), 0.0, dz * (r_podea + 0.016))))
        m.adauga("cauciuc", sfera(0.014, puncte[-1], 1))

    # the snare on its stand, by the drummer's left knee
    c_mica = np.array([0.44, 0.6, -0.4])
    toba(m, 0.178, 0.14, c_mica, inclinare=-5, urechi=10)
    trepied(m, c_mica[0], c_mica[2], 0.26, 0.24, rotire=15)
    m.adauga("crom", tub((c_mica[0], 0.06, c_mica[2]), (c_mica[0], 0.47, c_mica[2]), 0.011, 10))
    for u in np.radians([90, 210, 330]):
        dx, dz = np.cos(u), np.sin(u)
        m.adauga("crom", tub((c_mica[0], 0.46, c_mica[2]), (c_mica[0] + dx * 0.17, 0.5, c_mica[2] + dz * 0.17), 0.006, 6))
        m.adauga("cauciuc", sfera(0.012, (c_mica[0] + dx * 0.17, 0.505, c_mica[2] + dz * 0.17), 1))

    # the hi-hat: two cymbals facing each other on a stand with a pedal
    x_hh, z_hh = 0.8, -0.3
    trepied(m, x_hh, z_hh, 0.28, 0.25, rotire=90)
    m.adauga("crom", tub((x_hh, 0.04, z_hh), (x_hh, 0.56, z_hh), 0.012, 10), tub((x_hh, 0.5, z_hh), (x_hh, 0.84, z_hh), 0.008, 8),
             tub((x_hh, 0.8, z_hh), (x_hh, 1.0, z_hh), 0.003, 6), cilindru(0.012, 0.02, (x_hh, 0.925, z_hh), axa="y", sectiuni=10))
    pedala(m, x_hh, z_hh - 0.03, 0.27)
    cinel(m, 0.178, (x_hh, 0.875, z_hh), rasturnat=True)
    cinel(m, 0.178, (x_hh, 0.878, z_hh))

    stativ_cinel(m, 0.56, 0.0, 1.36, 0.203, inclinare=-14, rotire=40)  # crash
    stativ_cinel(m, -0.8, -0.1, 1.12, 0.254, inclinare=-16, rotire=10)  # ride

    # the stool
    x_s, z_s = 0.06, -0.78
    trepied(m, x_s, z_s, 0.3, 0.27, rotire=30, grosime=0.008)
    m.adauga("crom", tub((x_s, 0.08, z_s), (x_s, 0.47, z_s), 0.014, 10))
    m.adauga("negru_mat", strung([(0, 0), (0.16, 0), (0.168, 0.03), (0.16, 0.07), (0.12, 0.085), (0, 0.09)], (x_s, 0.46, z_s), 32))
    return m


def set_tobe_electronice():
    """An electronic drum kit: mesh pads and rubber cymbal pads on a rack, a kick pad with its
    pedal, a hi-hat pedal and the sound module."""
    m = Model()

    def pad(raza, centru, inclinare, adancime=0.055):
        matrice = translation_matrix(centru) @ _inclinat(inclinare) @ IN_PICIOARE
        for material, plasa in [
            ("negru_mat", strung([(0, 0), (raza * 0.7, 0), (raza, adancime * 0.45), (raza, adancime), (0, adancime)], sectiuni=36, axa="z")),
            ("cauciuc", inel(raza - 0.012, raza + 0.004, 0.014, (0, 0, adancime), axa="z", sectiuni=36)),
            ("plasa", cupola([(raza - 0.012, 0), (0, 0)], (0, 0, adancime + 0.003), 36)),
        ]:
            m.adauga(material, plasa.transforma(matrice))

    def bara(a, b, raza=0.019):
        m.adauga("rack", tub(a, b, raza, 14))

    def clema(punct):
        m.adauga("negru_mat", cutie((0.055, 0.05, 0.055), punct))

    # the rack: two posts on feet, a bar across, and an arm out to each side
    for x in (-0.4, 0.4):
        bara((x, 0.02, 0.06), (x, 1.02, 0.06))
        bara((x, 0.02, -0.22), (x, 0.02, 0.3), 0.017)
        m.adauga("cauciuc", cutie((0.05, 0.03, 0.06), (x, 0.015, -0.22)), cutie((0.05, 0.03, 0.06), (x, 0.015, 0.3)))
        bara((x, 0.66, 0.06), (x * 1.5, 0.66, -0.26), 0.017)
        clema((x, 0.66, 0.06))
        clema((x, 0.86, 0.06))
    bara((-0.44, 0.86, 0.06), (0.44, 0.86, 0.06))

    pad(0.14, (0.3, 0.64, -0.3), -10, 0.07)  # snare
    m.adauga("rack", tub((0.4, 0.66, 0.02), (0.31, 0.62, -0.2), 0.008, 8))
    for x in (0.15, -0.15):  # two toms on the bar
        pad(0.11, (x, 0.9, -0.07), -20)
        m.adauga("rack", tub((x, 0.86, 0.06), (x, 0.88, -0.04), 0.008, 8))
        clema((x, 0.86, 0.06))
    pad(0.11, (-0.52, 0.68, -0.3), -10)  # the third tom, low on the right-hand arm
    m.adauga("rack", tub((-0.56, 0.66, -0.2), (-0.53, 0.66, -0.27), 0.008, 8))

    # the kick pad: a small tower with its pad facing the drummer, and a pedal
    m.adauga("negru_mat", placa(dreptunghi_rotunjit(0.2, 0.3, 0.02), -0.03, 0.03, raza=0.008).roteste(8, [1, 0, 0]).muta((0, 0.17, -0.02)))
    m.adauga("metal_negru", cutie((0.26, 0.006, 0.22), (0, 0.003, -0.03)))
    m.adauga("cauciuc", cilindru(0.07, 0.03, (0, 0.2, -0.06), axa="z", sectiuni=32).roteste(8, [1, 0, 0], (0, 0.17, -0.02)))
    m.adauga("plasa", cupola([(0.058, 0), (0, 0)], sectiuni=28).roteste(180, [1, 0, 0]).muta((0, 0.2, -0.0755)).roteste(8, [1, 0, 0], (0, 0.17, -0.02)))
    pedala(m, 0, -0.1, 0.26, "metal_negru")
    m.adauga("crom", tub((0, 0.06, -0.13), (0, 0.2, -0.105), 0.003, 6))
    m.adauga("fata_toba", cilindru(0.02, 0.03, (0, 0.2, -0.1), axa="z", sectiuni=12))

    # cymbal pads on arms, and the hi-hat's own pedal on the floor
    for x, y, z, raza, inclinare, de_la in [(0.62, 0.98, -0.16, 0.15, -6, (0.4, 0.86, 0.06)), (0.5, 1.24, 0.08, 0.16, -16, (0.4, 1.0, 0.06)),
                                             (-0.6, 1.12, 0.02, 0.18, -14, (-0.4, 1.0, 0.06))]:
        m.adauga("rack", tub_curb([de_la, (de_la[0] + (x - de_la[0]) * 0.3, y - 0.1, (z + de_la[2]) / 2), (x, y - 0.06, z), (x, y + 0.02, z)], 0.008, 8))
        cinel(m, raza, (x, y - 0.1 * raza, z), inclinare, material="cauciuc")
    pedala(m, 0.62, -0.25, 0.26, "metal_negru")

    # the sound module, turned up towards the drummer
    for material, plasa in [("negru_mat", placa(dreptunghi_rotunjit(0.24, 0.15, 0.012), 0, 0.045, raza=0.006)),
                            ("sticla", placa(dreptunghi_rotunjit(0.09, 0.05, 0.004, (-0.055, 0.03)), 0.045, 0.0465)),
                            ("ecran", placa(dreptunghi_rotunjit(0.08, 0.04, 0.003, (-0.055, 0.03)), 0.0465, 0.047)),
                            ("buton", strung([(0, 0), (0.017, 0), (0.015, 0.014), (0, 0.014)], (0.06, 0.03, 0.045), 20, axa="z")),
                            ("led_rosu", cutie((0.012, 0.008, 0.003), (0.1, -0.045, 0.046)))] + [
                               ("buton", cutie((0.02, 0.011, 0.004), (x, -0.045, 0.046))) for x in np.linspace(-0.09, 0.06, 6)]:
        m.adauga(material, plasa.roteste(-60, [1, 0, 0]).roteste(180, [0, 1, 0]).muta((0.4, 1.08, 0.0)))
    return m


def toba_mica():
    """A 14 x 5.5 inch snare drum lying on the floor, with its strainer: the lever that presses
    the snare wires against the bottom head."""
    m = Model({**TOBE, **finisaje("Steel")})
    raza, adancime = 0.178, 0.14
    toba(m, raza, adancime, (0, adancime / 2, 0), urechi=10)
    m.adauga("crom", cutie((0.02, 0.055, 0.032), (raza + 0.013, adancime / 2, 0)))
    m.adauga("crom", tub((raza + 0.024, adancime / 2 - 0.012, 0), (raza + 0.033, adancime / 2 + 0.034, 0.006), 0.003, 8))
    m.adauga("crom", cutie((0.014, 0.03, 0.024), (-raza - 0.01, adancime / 2, 0)))
    return m


def un_cinel():
    """An 18 inch cymbal lying on the floor."""
    m = Model()
    cinel(m, 0.229, (0, 0.0013, 0))
    return m


def hi_hat():
    """A pair of 14 inch hi-hat cymbals lying closed: the bottom one upside down."""
    m = Model()
    cinel(m, 0.178, (0, 0.037, 0), rasturnat=True)
    cinel(m, 0.178, (0, 0.04, 0))
    return m


def pad_percutie():
    """A sampling pad: nine rubber pads to hit with sticks, a screen and three knobs behind them.
    The player stands at +z."""
    m = Model()

    def culcat(plasa):  # placa() builds along z; this lays it down, its outline's +y towards the back
        return plasa.transforma(IN_PICIOARE)

    m.adauga("negru_mat", culcat(placa(dreptunghi_rotunjit(0.38, 0.33, 0.022), 0, 0.058, raza=0.008, raza_jos=0.003)))
    for z in (0.118, 0.036, -0.046):
        for x in (-0.108, 0, 0.108):
            m.adauga("cauciuc", culcat(placa(dreptunghi_rotunjit(0.098, 0.072, 0.01, (x, -z)), 0.058, 0.066, raza=0.003, fara_fund=True)))
            m.adauga("led", cutie((0.05, 0.0012, 0.003), (x, 0.0584, z - 0.041)))
    m.adauga("sticla", culcat(placa(dreptunghi_rotunjit(0.125, 0.052, 0.004, (-0.09, 0.124)), 0.058, 0.0595, fara_fund=True)))
    m.adauga("ecran", culcat(placa(dreptunghi_rotunjit(0.108, 0.036, 0.002, (-0.09, 0.124)), 0.0595, 0.06, fara_fund=True)))
    for x in (0.04, 0.09, 0.14):
        m.adauga("buton", strung([(0, 0), (0.011, 0), (0.0095, 0.016), (0, 0.016)], (x, 0.058, -0.124), 24))
        m.adauga("crom", cilindru(0.0012, 0.008, (x, 0.0742, -0.129), axa="z", sectiuni=6))
    return m
