#!/usr/bin/env python3
"""
gen_copertura.py - copertura stampata in 3D per il diffusore Dayton PC83-8 (8 ohm) dell'AMP504,
da montare sporgente sulla scatola da incasso BTicino 506E (3+3 moduli) del vecchio diffusore.

Due versioni, stessi pezzi e stesso montaggio, cambia solo quanto il driver entra nella scatola:
  sottile   il magnete entra nella scatola: sporge ~2 cm dal muro, meno aria (bassi meno profondi)
  profonda  il magnete resta davanti alla piastra: sporge ~6,5 cm, piu' aria (bassi migliori)

Genera (nella stessa cartella), per ogni versione <v>:
  piastra_A_<v>.stl     piastra che si avvita alle 4 linguette della scatola, con 4 colonnine
                        (gia' orientata: dorso sul piatto)
  coperchio_B_<v>.stl   coperchio con griglia esagonale e distanziale per il driver
                        (gia' orientato: faccia a vista sul piatto)
  anteprima_3d_<v>.png, anteprima_sezione_<v>.png   viste di controllo
e controlla ingombri, interferenze, volume d'aria dietro il cono e parti a sbalzo in stampa.

Uso:  python gen_copertura.py [sottile|profonda]    (senza argomenti: tutte e due)
      serve: pip install manifold3d numpy matplotlib

Sistema di riferimento (mm), copertura montata e vista di fronte:
  X = orizzontale, Y = verticale, centro = centro della scatola nel muro
  Z = sporgenza: 0 = superficie del muro, cresce verso la stanza (la scatola sta a Z < 0)

Montaggio, dal muro verso la stanza:
  muro | gommapiuma | piastra A (avvitata alle linguette della scatola) | gommapiuma | bordo di B ... frontale
Il driver si avvita da dietro sul distanziale del frontale di B. Le 4 viti svasate negli angoli del
frontale entrano nelle colonnine di A, che fanno da battuta: la gommapiuma tra A e B si schiaccia sempre
della stessa quantita'. Il volume chiuso dietro il cono e' l'interno di B piu' la scatola nel muro:
per questo i tubi che entrano nella scatola vanno sigillati.
"""
import math
import os
import sys
import struct
import numpy as np
from manifold3d import Manifold, CrossSection, FillRule, JoinType, OpType

HERE = os.path.dirname(os.path.abspath(__file__))
SEG = 72

# ----------------------------------------------------------------------------
# PARAMETRI
# ----------------------------------------------------------------------------
# scatola BTicino 506E: 108 x 118 x 51,5 esterni, 50 di profondita' interna (catalogo).
SCATOLA_EST = (108.0, 118.0)
SCATOLA = (101.0, 111.0)      # stima dell'apertura interna (pareti ~3,5 mm)
SCATOLA_PROF = 45.0           # misurata dall'utente (il catalogo dice 50): si usa la piu' prudente

# viti della scatola: 4 linguette metalliche sui fianchi, una per fila di moduli.
# Dalla foto del catalogo (scala presa sui 108 x 118 esterni) i fori stanno a circa (+-47,8, +-24,4),
# cioe' interasse ~96 mm in orizzontale e ~49 mm in verticale. DA MISURARE.
VITE_STIMA = (47.8, 24.4)
VITE_X = (45.5, 48.75)        # campo coperto dalle finestre di A: centro vite da ... a ...
VITE_Y = (21.0, 31.0)
VITE_D = 3.5                  # viti M3,5 delle scatole da incasso
RONDELLA_D, RONDELLA_H = 12.0, 1.0   # rondella larga DIN 9021 M4 (4,3 x 12 x 1)
TESTA_H = 2.6                 # testa bombata/cilindrica M3,5
LINGUETTA = (7.0, 9.0, 14.0)  # stima ingombro della linguetta nella scatola: larghezza, altezza, profondita'

LATO = (124.0, 134.0)         # esterno di A e di B (B copre la scatola 108 x 118 con margine)
R_ANGOLO = 8.0
PARETE = 3.0                  # pareti di B
T_A = 3.0                     # spessore della piastra A
FRONTE = 2.4                  # spessore del frontale di B
FORO_A_D = 79.0               # foro centrale di A: ci passa il cestello del driver

# guarnizioni: gommapiuma adesiva a celle chiuse 9 x 3 mm
GUARN_W = 9.0
G_MURO = 1.5                  # spessore schiacciato tra muro e A (dipende da quanto si stringe)
G_COPERCHIO = 2.0             # spessore schiacciato tra A e bordo di B (fissato dalle colonnine)
GUARN_MURO_IN = (SCATOLA[0] + 3.0, SCATOLA[1] + 3.0)   # appoggia sul bordo della scatola e sull'intonaco

# driver Dayton PC83-8 (Parts Express 295-156). "stima" = da misurare sul pezzo vero.
DRV_TELAIO = 83.1             # telaio quadrato (3,27")
DRV_TELAIO_R = 6.0            # stima: raggio degli angoli del telaio
DRV_PROF = 50.0               # profondita' dichiarata (1,97")
DRV_FLANGIA = 2.0             # stima: spessore flangia, aggiunto per prudenza alla profondita'
DRV_FORI = 92.5 / 2 / math.sqrt(2)   # 32,7: 4 fori su circonferenza 92,5 mm (3,64")
DRV_CESTELLO_D = 78.0         # cestello alla flangia (foro di incasso 77,5)
DRV_MAGNETE_D = 62.0          # stima prudente
DRV_MOTORE_H = 20.0           # stima: magnete + piastre
DRV_CONO_D = 70.0             # stima: diametro esterno della sospensione
DRV_CONO_PROF = 18.0          # stima: profondita' del cono dietro la flangia
DRV_SOSP_H = 2.5              # stima: la sospensione sporge davanti alla flangia
DRV_XMAX = 2.0
GIOCO = 1.5                   # aria minima tra driver e viti/piastra
FS, QTS, VAS_L = 82.1, 0.63, 1.70    # Thiele-Small dichiarati (Vas 0,06 ft3)

DISTANZIALE = 5.0             # tra flangia e frontale: spazio per sospensione + escursione
DIST_LATO = 86.0
DIST_FORO = 78.0
PILOTA = 2.5                  # fori per viti autofilettanti 2,9-3 mm
GRIGLIA_D = 74.0
ESAGONO = 4.0                 # fori esagonali, misura tra i lati
PONTE = 1.2                   # plastica tra due fori

COLONNA = (46.5, 51.5)
COLONNA_D = 9.0
COLONNA_BASE_D = 12.0
COLONNA_BASE_H = 4.0
PAD_D, PAD_H = 11.0, 2.0      # rinforzo sotto le viti svasate del frontale
VITE_FORO, VITE_SVASO = 3.4, 6.6

ZA0 = G_MURO                  # dorso di A
ZA1 = ZA0 + T_A               # faccia di A
Z_TESTE = ZA1 + RONDELLA_H + TESTA_H

VERSIONI = {
    # posizione del retro della flangia (Z_FL0)
    'sottile': Z_TESTE + GIOCO,                       # flangia appena sopra teste e rondelle
    'profonda': ZA1 + GIOCO + DRV_PROF,               # magnete appena davanti alla piastra
}

QUAD = [(1, 1), (-1, 1), (-1, -1), (1, -1)]


def imposta(versione):
    """quote lungo Z che dipendono dalla versione"""
    global VERSIONE, Z_FL0, Z_FL1, Z_MAG, Z_FI, Z_FE, Z_B0, Z_COL, FORO_COL
    VERSIONE = versione
    Z_FL0 = VERSIONI[versione]            # retro della flangia
    Z_FL1 = Z_FL0 + DRV_FLANGIA           # fronte della flangia = appoggio sul distanziale
    Z_MAG = Z_FL0 - DRV_PROF              # fondo del magnete
    Z_FI = Z_FL1 + DISTANZIALE            # faccia interna del frontale
    Z_FE = Z_FI + FRONTE                  # faccia a vista: sporgenza dal muro
    Z_B0 = ZA1 + G_COPERCHIO              # bordo posteriore di B
    Z_COL = Z_FI - PAD_H                  # testa delle colonnine
    FORO_COL = min(14.0, Z_COL - ZA0 - 1.0)   # foro pilota nelle colonnine, 1 mm sopra il dorso di A


# ----------------------------------------------------------------------------
# helper
# ----------------------------------------------------------------------------
def RQ(lx, ly, r):
    """rettangolo centrato con angoli arrotondati"""
    hx, hy = lx / 2 - r, ly / 2 - r
    return CrossSection.batch_hull([CrossSection.circle(r, SEG).translate([sx * hx, sy * hy]) for sx, sy in QUAD])


def RECT(x0, x1, y0, y1):
    return CrossSection.square([x1 - x0, y1 - y0]).translate([x0, y0])


def EZ(cs, z0, z1):
    return Manifold.extrude(cs, z1 - z0).translate([0, 0, z0])


def CYL(x, y, r, z0, z1, r1=None):
    return Manifold.cylinder(z1 - z0, r, r if r1 is None else r1, SEG).translate([x, y, z0])


def union(items):
    items = list(items)
    return items[0] if len(items) == 1 else Manifold.batch_boolean(items, OpType.Add)


def union2d(items):
    items = list(items)
    return items[0] if len(items) == 1 else CrossSection.batch_boolean(items, OpType.Add)


def quattro(cs):
    """copia una forma del quadrante +x +y negli altri tre"""
    return union2d([cs, cs.mirror([1, 0]), cs.mirror([0, 1]), cs.mirror([1, 0]).mirror([0, 1])])


# ----------------------------------------------------------------------------
# pezzi
# ----------------------------------------------------------------------------
def finestre_2d():
    """finestre per le viti della scatola: tutto il campo VITE_X x VITE_Y piu' il raggio della vite"""
    r = VITE_D / 2
    f = RECT(VITE_X[0] - r, VITE_X[1] + r, VITE_Y[0] - r, VITE_Y[1] + r)
    return quattro(f.offset(-0.5, JoinType.Round).offset(0.5, JoinType.Round, circular_segments=SEG))


def piastra_2d():
    aria = union2d([CrossSection.circle(FORO_A_D / 2, SEG),
                    RECT(-28, 28, 43, 52), RECT(-28, 28, -52, -43),      # sopra e sotto il foro
                    RECT(42, 49, -13, 13), RECT(-49, -42, -13, 13)])     # ai lati, tra le linguette
    return RQ(LATO[0], LATO[1], R_ANGOLO) - aria - finestre_2d()


def make_A():
    piastra = EZ(piastra_2d(), ZA0, ZA1)
    colonne, fori = [], []
    for sx, sy in QUAD:
        x, y = sx * COLONNA[0], sy * COLONNA[1]
        colonne.append(CYL(x, y, COLONNA_D / 2, ZA1 - 0.01, Z_COL))
        colonne.append(CYL(x, y, COLONNA_BASE_D / 2, ZA1 - 0.01, ZA1 + COLONNA_BASE_H, COLONNA_D / 2))
        fori.append(CYL(x, y, PILOTA / 2, Z_COL - FORO_COL, Z_COL + 1))
    return union([piastra] + colonne) - union(fori)


def griglia_2d():
    p = ESAGONO + PONTE
    rc = ESAGONO / math.sqrt(3)               # raggio circoscritto
    esa = CrossSection.circle(rc, 6).rotate(30)
    n = int(GRIGLIA_D / p) + 2
    fori = []
    for j in range(-n, n + 1):
        for i in range(-n, n + 1):
            x, y = p * (i + j / 2), p * j * math.sqrt(3) / 2
            if math.hypot(x, y) + rc <= GRIGLIA_D / 2:
                fori.append(esa.translate([x, y]))
    return union2d(fori), len(fori)


def make_B():
    griglia, _ = griglia_2d()
    est = RQ(LATO[0], LATO[1], R_ANGOLO)
    pareti = EZ(est - RQ(LATO[0] - 2 * PARETE, LATO[1] - 2 * PARETE, R_ANGOLO - PARETE), Z_B0, Z_FI + 0.01)
    fronte = EZ(est - griglia, Z_FI, Z_FE)
    dist = EZ(RQ(DIST_LATO, DIST_LATO, 6.0) - CrossSection.circle(DIST_FORO / 2, SEG), Z_FL1, Z_FI + 0.01)
    pads = [CYL(sx * COLONNA[0], sy * COLONNA[1], PAD_D / 2, Z_COL, Z_FI + 0.01) for sx, sy in QUAD]
    corpo = union([pareti, fronte, dist] + pads)
    fori = []
    hs = (VITE_SVASO - VITE_FORO) / 2
    for sx, sy in QUAD:
        # viti del driver: cieche, lasciano 1 mm di frontale
        fori.append(CYL(sx * DRV_FORI, sy * DRV_FORI, PILOTA / 2, Z_FL1 - 1, Z_FE - 1.0))
        # viti svasate verso le colonnine
        x, y = sx * COLONNA[0], sy * COLONNA[1]
        fori.append(CYL(x, y, VITE_FORO / 2, Z_COL - 1, Z_FE + 1))
        fori.append(CYL(x, y, VITE_FORO / 2, Z_FE - hs, Z_FE + 0.01, VITE_SVASO / 2 + 0.01))
    return corpo - union(fori)


def make_driver():
    """ingombro (per i controlli), sospensione in movimento, spiazzamento (per il volume)"""
    flangia = EZ(RQ(DRV_TELAIO, DRV_TELAIO, DRV_TELAIO_R), Z_FL0, Z_FL1)
    z_m1 = Z_MAG + DRV_MOTORE_H
    cestello = CYL(0, 0, DRV_MAGNETE_D / 2, z_m1 - 0.01, Z_FL0 + 0.01, DRV_CESTELLO_D / 2)
    motore = CYL(0, 0, DRV_MAGNETE_D / 2, Z_MAG, z_m1)
    ingombro = union([flangia, cestello, motore])
    sosp = CYL(0, 0, DRV_CONO_D / 2, Z_FL1 - 0.01, Z_FL1 + DRV_SOSP_H + DRV_XMAX / 2)
    cono = CYL(0, 0, 12.5, Z_FL1 - DRV_CONO_PROF, Z_FL1 + 0.01, DRV_CONO_D / 2)   # aria davanti al cono
    spiazz = union([flangia, motore, cono])
    return ingombro, sosp, spiazz


def make_guarnizioni():
    gx, gy = GUARN_MURO_IN
    muro = EZ(RQ(gx + 2 * GUARN_W, gy + 2 * GUARN_W, 4.0) - RQ(gx, gy, 1.0), 0, ZA0)
    cop = EZ(RQ(LATO[0], LATO[1], R_ANGOLO) - RQ(LATO[0] - 2 * GUARN_W, LATO[1] - 2 * GUARN_W, 1.0), ZA1, Z_B0)
    return muro, cop


def make_scatola():
    """muro e fondo intorno alla cavita', linguette (stimate) e viti in tutte le posizioni coperte"""
    cav = RECT(-SCATOLA[0] / 2, SCATOLA[0] / 2, -SCATOLA[1] / 2, SCATOLA[1] / 2)
    muro = EZ(RECT(-80, 80, -80, 80), -SCATOLA_PROF - 5, 0) - EZ(cav, -SCATOLA_PROF, 0.01)
    lw, lh, lp = LINGUETTA
    ling = quattro(RECT(VITE_X[0] - lw / 2, SCATOLA[0] / 2 + 0.01, VITE_Y[0] - lh / 2, VITE_Y[1] + lh / 2))
    linguette = EZ(ling, -lp - 1.5, -1.5)
    viti = EZ(finestre_2d(), -lp - 3, ZA1)
    teste = EZ(finestre_2d().offset(RONDELLA_D / 2 - VITE_D / 2, JoinType.Round, circular_segments=SEG),
               ZA1, Z_TESTE)
    return muro, linguette, viti, teste


# ----------------------------------------------------------------------------
# controlli
# ----------------------------------------------------------------------------
def chiusa(vb_l):
    a = VAS_L / vb_l
    q = QTS * math.sqrt(1 + a)
    fc = FS * math.sqrt(1 + a)
    k = 1 / q ** 2 - 2
    return q, fc, fc * math.sqrt((k + math.sqrt(k * k + 4)) / 2)


def sbalzi(man, soglia=-0.75):
    """area (mm2) delle facce rivolte verso il basso, piu' ripide di ~49 gradi, non sul piatto"""
    m = man.to_mesh()
    v = np.asarray(m.vert_properties)[:, :3]
    tr = v[np.asarray(m.tri_verts)]
    n = np.cross(tr[:, 1] - tr[:, 0], tr[:, 2] - tr[:, 0])
    a = np.linalg.norm(n, axis=1)
    nz = n[:, 2] / np.maximum(a, 1e-12)
    mask = (nz < soglia) & (tr[:, :, 2].min(axis=1) > 0.3)
    return 0.5 * a[mask].sum()


def controlla(A, B, drv, sc, gu):
    ingombro, sosp, _ = drv
    muro, linguette, viti, teste = sc
    guarn_muro, guarn_cop = gu
    ok = True
    print('\nInterferenze (volume in comune, mm3):')
    coppie = [('piastra A', A, 'coperchio B', B), ('driver', ingombro, 'piastra A', A),
              ('driver', ingombro, 'coperchio B', B), ('driver', ingombro, 'muro e scatola', muro),
              ('driver', ingombro, 'linguette', linguette), ('driver', ingombro, 'viti scatola', viti),
              ('driver', ingombro, 'teste e rondelle', teste), ('sospensione + Xmax', sosp, 'coperchio B', B),
              ('teste e rondelle', teste, 'coperchio B', B), ('gommapiuma A-B', guarn_cop, 'piastra A', A),
              ('gommapiuma A-B', guarn_cop, 'coperchio B', B), ('gommapiuma muro', guarn_muro, 'piastra A', A)]
    for n1, m1, n2, m2 in coppie:
        v = (m1 ^ m2).volume()
        ok &= v < 0.5
        print('  %-20s / %-16s %8.2f  %s' % (n1, n2, v, 'ok' if v < 0.5 else 'ERRORE'))

    colonne = A - EZ(RECT(-80, 80, -80, 80), ZA0 - 1, ZA1 + 0.001)
    est = RQ(LATO[0], LATO[1], R_ANGOLO)
    pareti_B = B ^ EZ(est - RQ(LATO[0] - 2 * PARETE - 0.2, LATO[1] - 2 * PARETE - 0.2, R_ANGOLO - PARETE),
                      Z_B0 - 1, Z_FI)
    print('\nDistanze minime (mm):')
    for nome, a, b, minimo in (('driver - teste e rondelle', ingombro, teste, GIOCO - 0.05),
                               ('driver - piastra A', ingombro, A - colonne, 1.0),
                               ('driver - colonnine', ingombro, colonne, 2.0),
                               ('driver - pareti di B', ingombro, pareti_B, 5.0),
                               ('driver - scatola (pareti e fondo)', ingombro, muro, 2.0),
                               ('driver - linguette', ingombro, linguette, 2.0),
                               ('sospensione - frontale', sosp, B, 1.0)):
        g = a.min_gap(b, 30.0)
        ok &= g >= minimo
        print('  %-34s %5.2f  %s' % (nome, g, 'ok' if g >= minimo else 'ERRORE (min %.1f)' % minimo))
    return ok


def volume_aria(A, B, spiazz, guarn_cop, linguette):
    davanti = CYL(0, 0, DIST_FORO / 2, Z_FL1, Z_FI + 0.01)      # aria davanti al cono, non conta
    interno_B = EZ(RQ(LATO[0] - 2 * PARETE, LATO[1] - 2 * PARETE, R_ANGOLO - PARETE), ZA1, Z_FI)
    dietro_A = EZ(RQ(GUARN_MURO_IN[0], GUARN_MURO_IN[1], 1.0), 0, ZA1 + 0.01)
    scatola = EZ(RECT(-SCATOLA[0] / 2, SCATOLA[0] / 2, -SCATOLA[1] / 2, SCATOLA[1] / 2), -SCATOLA_PROF, 0.01)
    togli = union([A, B, spiazz, davanti, guarn_cop, linguette])
    v_tot = (union([interno_B, dietro_A, scatola]) - togli).volume() / 1e6
    return v_tot


# ----------------------------------------------------------------------------
# uscita
# ----------------------------------------------------------------------------
def write_stl(man, path, titolo):
    m = man.to_mesh()
    v = np.asarray(m.vert_properties)[:, :3].astype(np.float64)
    t = np.asarray(m.tri_verts).astype(np.int64)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    n = np.cross(b - a, c - a)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    with open(path, 'wb') as f:
        f.write(titolo.encode('ascii')[:80].ljust(80, b' '))
        f.write(struct.pack('<I', len(t)))
        rec = np.zeros(len(t), dtype=[('n', '<f4', 3), ('a', '<f4', 3), ('b', '<f4', 3),
                                      ('c', '<f4', 3), ('x', '<u2')])
        rec['n'], rec['a'], rec['b'], rec['c'] = n, a, b, c
        f.write(rec.tobytes())
    return len(t)


def to_print(man, capovolgi):
    if capovolgi:
        man = man.mirror([0, 0, 1])
    bb = man.bounding_box()
    return man.translate([-bb[0], -bb[1], -bb[2]])


def render(A, B, drv, sc, gu):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch, Rectangle

    ingombro = drv[0]
    muro, linguette, viti, teste = sc
    guarn_muro, guarn_cop = gu
    v = VERSIONE

    def tris(man):
        m = man.to_mesh()
        vv = np.asarray(m.vert_properties)[:, :3][:, [0, 2, 1]]   # disegno: X, Z (sporgenza), Y (alto)
        return vv[np.asarray(m.tri_verts)]

    def shade(tr, rgb, light=np.array([-0.3, 0.8, 0.6])):
        n = np.cross(tr[:, 1] - tr[:, 0], tr[:, 2] - tr[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        k = 0.35 + 0.65 * np.clip(np.abs(n @ (light / np.linalg.norm(light))), 0, 1)
        return np.clip(np.outer(k, rgb), 0, 1)

    def draw(ax, items, elev, azim, title, z0, z1):
        trs, cols = [], []
        for man, rgb in items:
            tr = tris(man)
            trs.append(tr)
            cols.append(shade(tr, np.array(rgb)))
        ax.add_collection3d(Poly3DCollection(np.concatenate(trs), facecolors=np.concatenate(cols),
                                             edgecolors='none'))
        ax.set_xlim(-70, 70); ax.set_ylim(z0, z1); ax.set_zlim(-70, 70)
        ax.set_box_aspect((140, z1 - z0, 140))
        ax.view_init(elev=elev, azim=azim)
        ax.set_xlabel('X'); ax.set_ylabel('Z (sporgenza)'); ax.set_zlabel('Y')
        ax.set_title(title, fontsize=10)

    grey, blue, dark, foam = (0.85, 0.85, 0.82), (0.55, 0.7, 0.95), (0.25, 0.25, 0.3), (0.95, 0.75, 0.3)
    z0 = min(-5.0, Z_MAG - 5)
    z1 = Z_FE + 5
    fig = plt.figure(figsize=(16, 6))
    ax = fig.add_subplot(1, 3, 1, projection='3d')
    draw(ax, [(A, grey), (guarn_cop, foam)], 25, 115, 'Piastra A vista di fronte (con gommapiuma)', z0, z1)
    ax = fig.add_subplot(1, 3, 2, projection='3d')
    draw(ax, [(B, blue), (ingombro, dark)], 22, -60, 'Coperchio B visto da dietro, driver avvitato', z0, z1)
    ax = fig.add_subplot(1, 3, 3, projection='3d')
    draw(ax, [(A, grey), (guarn_cop, foam), (guarn_muro, foam), (B, blue)], 22, 115,
         'Montata, versione %s (sporge %.0f mm dal muro)' % (v, Z_FE), z0, z1)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, 'anteprima_3d_%s.png' % v), dpi=100)
    plt.close(fig)

    def patch(ax, cs, **kw):
        verts, codes = [], []
        for c in cs.to_polygons():
            c = np.asarray(c)
            if len(c) < 3:
                continue
            verts += [*c, c[0]]
            codes += [Path.MOVETO] + [Path.LINETO] * (len(c) - 1) + [Path.CLOSEPOLY]
        if verts:
            ax.add_patch(PathPatch(Path(verts, codes), **kw))

    def sezione(man, x0):
        """taglio verticale a X = x0, nel piano (Z, Y)"""
        cs = man.translate([-x0, 0, 0]).rotate([0, -90, 0]).slice(0.0)   # (x', y') = (-Z, Y)
        return cs.mirror([1, 0])

    fig, axs = plt.subplots(2, 2, figsize=(14, 13))
    ax = axs[0, 0]
    patch(ax, piastra_2d(), fc='0.8', ec='0.3', lw=0.6)
    for sx, sy in QUAD:
        ax.add_patch(plt.Circle((sx * COLONNA[0], sy * COLONNA[1]), COLONNA_D / 2, fc='0.55', ec='k', lw=0.6))
    ex, ey = SCATOLA_EST
    ax.add_patch(Rectangle((-ex / 2, -ey / 2), ex, ey, fill=False, ec='tab:red', ls='--',
                           label='scatola 506E, esterno 108 x 118'))
    gx, gy = GUARN_MURO_IN
    patch(ax, RQ(gx + 2 * GUARN_W, gy + 2 * GUARN_W, 4.0) - RQ(gx, gy, 1.0), fc=foam, alpha=0.35, ec='none',
          label='gommapiuma sul dorso')
    for i, (sx, sy) in enumerate(QUAD):
        ax.add_patch(plt.Circle((sx * VITE_STIMA[0], sy * VITE_STIMA[1]), VITE_D / 2, fc='tab:blue', ec='none',
                                label='viti stimate dalla foto' if i == 0 else None))
    ax.add_patch(plt.Circle((0, 0), DRV_TELAIO / 2, fill=False, ec='0.3', ls=':'))
    ax.set_title('Piastra A vista di fronte: 4 finestre per le viti delle linguette (con rondella larga)')
    ax.legend(loc='lower right', fontsize=8)

    ax = axs[0, 1]
    griglia, nfori = griglia_2d()
    patch(ax, RQ(LATO[0], LATO[1], R_ANGOLO) - griglia, fc=blue, ec='0.3', lw=0.4)
    for sx, sy in QUAD:
        ax.add_patch(plt.Circle((sx * COLONNA[0], sy * COLONNA[1]), VITE_SVASO / 2, fc='white', ec='k', lw=0.6))
    ax.add_patch(plt.Circle((0, 0), DRV_CONO_D / 2, fill=False, ec='k', ls=':', label='cono + sospensione (stima)'))
    ax.add_patch(Rectangle((-DRV_TELAIO / 2, -DRV_TELAIO / 2), DRV_TELAIO, DRV_TELAIO, fill=False, ec='0.3',
                           ls='--', label='telaio PC83-8 (dietro)'))
    ax.set_title('Coperchio B visto di fronte: %d fori esagonali, 4 viti svasate negli angoli' % nfori)
    ax.legend(loc='lower right', fontsize=8)
    for ax in axs[0]:
        ax.set_aspect('equal'); ax.set_xlim(-72, 72); ax.set_ylim(-72, 72); ax.grid(alpha=0.3)
        ax.set_xlabel('X (mm)'); ax.set_ylabel('Y (mm)')

    for ax, x0, titolo in ((axs[1, 0], 0.0, 'Sezione verticale al centro (X = 0)'),
                           (axs[1, 1], VITE_STIMA[0] - 0.8,
                            'Sezione verticale su viti e colonnine (X = %.0f)' % (VITE_STIMA[0] - 0.8))):
        patch(ax, sezione(muro, x0), fc='0.92', ec='0.6', hatch='//', label='muro / scatola')
        patch(ax, sezione(linguette, x0), fc='tab:brown', ec='none', label='linguette (stima)')
        patch(ax, sezione(teste, x0), fc='tab:cyan', ec='none', alpha=0.6, label='teste + rondelle (tutte le posizioni)')
        patch(ax, sezione(guarn_muro, x0), fc=foam, ec='none', label='gommapiuma')
        patch(ax, sezione(guarn_cop, x0), fc=foam, ec='none')
        patch(ax, sezione(A, x0), fc='0.6', ec='k', lw=0.5, label='piastra A')
        patch(ax, sezione(B, x0), fc=blue, ec='k', lw=0.5, label='coperchio B')
        patch(ax, sezione(ingombro, x0), fc=dark, ec='none', alpha=0.85, label='PC83-8 (ingombro)')
        ax.annotate('', (0, -74), (Z_FE, -74), arrowprops=dict(arrowstyle='<->'))
        ax.text(Z_FE / 2, -80, 'sporge %.1f mm' % Z_FE, ha='center')
        ax.set_aspect('equal'); ax.set_xlim(-55, max(80, Z_FE + 10)); ax.set_ylim(-86, 74); ax.grid(alpha=0.3)
        ax.set_xlabel('Z (mm, 0 = muro)'); ax.set_ylabel('Y (mm)')
        ax.set_title(titolo + ', versione ' + v)
        ax.legend(loc='upper left', fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, 'anteprima_sezione_%s.png' % v), dpi=100)
    plt.close(fig)


def genera(versione):
    imposta(versione)
    print('\n' + '#' * 30 + ' versione %s ' % versione + '#' * 30)
    A, B = make_A(), make_B()
    drv = make_driver()
    sc = make_scatola()
    gu = make_guarnizioni()

    print('Quote (mm dal muro): dorso A %.1f, faccia A %.1f, teste viti fino a %.1f, fondo magnete %.1f,'
          % (ZA0, ZA1, Z_TESTE, Z_MAG))
    print('                     flangia %.1f-%.1f, bordo B %.1f, frontale %.1f-%.1f  -> SPORGE %.1f mm'
          % (Z_FL0, Z_FL1, Z_B0, Z_FI, Z_FE, Z_FE))
    for nome, man in (('piastra A', A), ('coperchio B', B)):
        bb = man.bounding_box()
        print('%-12s %5.1f x %5.1f x %5.1f mm, %5.1f cm3 (PETG pieno %3.0f g), genus %d, %s'
              % (nome, bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2], man.volume() / 1000,
                 man.volume() / 1000 * 1.27, man.genus(), man.status()))
    vite_cop = FRONTE + PAD_H + FORO_COL - 1.0
    print('Viti svasate del coperchio: lunghezza massima %.1f mm (foro nelle colonnine %.1f mm)'
          % (vite_cop, FORO_COL))

    ok = controlla(A, B, drv, sc, gu)

    _, nfori = griglia_2d()
    area_fori = nfori * (math.sqrt(3) / 2 * ESAGONO ** 2)
    print('\nGriglia: %d fori, %.0f mm2 aperti = %.0f%% della superficie del cono (Sd 30,2 cm2)'
          % (nfori, area_fori, 100 * area_fori / 30.2e2))

    v = volume_aria(A, B, drv[2], gu[1], sc[1])
    q, fc, f3 = chiusa(v)
    q2, fc2, f32 = chiusa(v * 1.15)
    print('\nAria dietro il cono (scatola con i tubi sigillati, driver stimato): %.2f L -> Qtc %.2f, Fc %3.0f Hz, '
          '-3 dB a %3.0f Hz' % (v, q, fc, f3))
    print('  con ovatta (~%.2f L equivalenti): Qtc %.2f, -3 dB a %3.0f Hz' % (v * 1.15, q2, f32))

    print('\nStampa (parti a sbalzo oltre ~49 gradi, mm2):')
    pa, pb = to_print(A, False), to_print(B, True)
    for nome, man in (('piastra A (dorso sul piatto)', pa), ('coperchio B (faccia sul piatto)', pb)):
        s = sbalzi(man)
        ok &= s < 1.0
        print('  %-34s %6.1f  %s' % (nome, s, 'ok, niente supporti' if s < 1.0 else 'SERVONO SUPPORTI'))

    na = write_stl(pa, os.path.join(HERE, 'piastra_A_%s.stl' % versione),
                   'AMP504 copertura PC83-8 506E %s - piastra A' % versione)
    nb = write_stl(pb, os.path.join(HERE, 'coperchio_B_%s.stl' % versione),
                   'AMP504 copertura PC83-8 506E %s - coperchio B' % versione)
    print('\nScritti piastra_A_%s.stl (%d triangoli), coperchio_B_%s.stl (%d triangoli)'
          % (versione, na, versione, nb))
    render(A, B, drv, sc, gu)
    print('Scritte anteprima_3d_%s.png e anteprima_sezione_%s.png' % (versione, versione))
    return ok, v


if __name__ == '__main__':
    scelte = sys.argv[1:] or list(VERSIONI)
    esiti = {}
    for ver in scelte:
        if ver not in VERSIONI:
            raise SystemExit('versione sconosciuta: %s (scegli tra %s)' % (ver, ', '.join(VERSIONI)))
        esiti[ver] = genera(ver)
    print('\n' + '=' * 70)
    for ver, (ok, v) in esiti.items():
        imposta(ver)
        print('%-9s sporge %4.1f mm, aria %.2f L, -3 dB a %3.0f Hz: %s'
              % (ver, Z_FE, v, chiusa(v)[2], 'tutti i controlli ok' if ok else 'CI SONO ERRORI'))
    raise SystemExit(0 if all(ok for ok, _ in esiti.values()) else 1)
