#!/usr/bin/env python3
"""
gen_enclosure.py - scatola da guida DIN, 1 modulo, per SCS-FE1 v3 + Seeed XIAO ESP32S3.

Genera (nella stessa cartella):
  scatola_base.stl        corpo con aggancio DIN, da stampare appoggiato sul fianco (gia' orientato)
  scatola_coperchio.stl   coperchio laterale, da stampare con la faccia esterna sul piatto (gia' orientato)
  anteprima_*.png         viste di controllo (con PCB e XIAO in trasparenza)
e controlla che PCB, componenti alti e XIAO non tocchino la scatola.

Uso:  python gen_enclosure.py        (serve: pip install manifold3d numpy matplotlib)

Sistema di riferimento (mm), scatola montata sulla guida e vista di fronte:
  X = larghezza del modulo (lungo la guida), 0 = fianco della base, W = fuori del coperchio
  Y = altezza (0 = sotto, 90 = sopra), la guida e' centrata a Y = 45
  Z = profondita' (0 = dorso appoggiato alla guida, D = frontale che esce dal coperchio del quadro)
Dentro manifold il profilo 2D e' (Z, Y) e l'estrusione va lungo X: cosi' la base esce gia' coricata
sul fianco, con tutti i profili (ganci DIN, molla) nel piano degli strati = robusti.
"""
import os
import struct
import numpy as np
from manifold3d import Manifold, CrossSection, FillRule, JoinType, OpType

HERE = os.path.dirname(os.path.abspath(__file__))
SEG = 48

# ----------------------------------------------------------------------------
# PARAMETRI
# ----------------------------------------------------------------------------
W = 17.8            # larghezza modulo (DIN 43880: max 18)
LID = 2.0           # spessore coperchio (ospita la svasatura delle viti M2)
XB = W - LID        # 15.8: bordo della base = faccia interna del coperchio
SIDE = 1.6          # spessore fianco della base
WALL = 1.6          # spessore pareti perimetrali
H = 90.0            # altezza totale
ZS = 44.0           # spalla (deve stare sotto il coperchio del quadro)
D = 56.0            # profondita' totale (frontale: sporge ~12 mm dalla spalla, ci va l'antenna)
NY0, NY1 = 22.7, 67.3   # frontale alto 44,6 mm (finestra del quadro 45)
YC = 45.0           # asse guida; bordi delle ali: YC -/+ 17.5

# PCB SCS-FE1 v3 (56 x 32), in piedi parallela ai fianchi, componenti verso il coperchio
PCB_L, PCB_W, PT = 56.0, 32.0, 1.6
PX0 = SIDE + 2.0                # 3.6: retro PCB (2 mm per i pin THT sotto)
PX1 = PX0 + PT                  # 5.2: faccia componenti
PCB_YTOP = 87.6                 # bordo x=0 della PCB (lato morsetto J1) in alto
PCB_Z0 = 8.0                    # bordo y=32 della PCB verso il dorso


def pcb2box(x, y):
    """coordinate PCB (vista componenti, come gen_board.py) -> (Z, Y) della scatola"""
    return (PCB_Z0 + PCB_W - y, PCB_YTOP - x)


# XIAO ESP32S3 (21 x 17,8), in piedi in basso, USB-C rivolta verso il fondo della scatola.
# Quote dal datasheet Seeed v1.0 (03/11/2026) e dal modello 3D ufficiale:
#   scheda 21,0 x 17,8 x 1,25; ingombro massimo 5,0 +/- 0,20 sopra il fondo scheda;
#   presa USB-C mid-mount 8,98 x 7,30, sporge 1,80 +/- 0,10 dal bordo.
XIAO_L, XIAO_W, XIAO_T = 21.0, 17.8, 1.25
XIAO_H = 5.0                    # ingombro ufficiale dal fondo scheda (datasheet)
X_ZC = 33.3                     # centro in Z: scheda da 24,4 a 42,2 (pareti a 24,0 e 42,4)
XIAO_Y0 = WALL                  # 1.6: bordo con la USB-C appoggiato sul fondo
XIAO_Y1 = XIAO_Y0 + XIAO_L      # 22.6: bordo opposto (connettore antenna), verso l'alto
XIAO_XB = 6.1                   # faccia inferiore della scheda (USB-C centrata nella larghezza)
USB_W, USB_L, USB_T = 8.98, 7.30, 3.26
USB_PROT = 1.8                  # sporgenza dal bordo scheda (datasheet)
USB_MOUNT = 0.25                # mid-mount: il guscio scende sotto la faccia superiore

# viti coperchio M2 x 10 svasate: (Z, Y) delle torrette
BOSSES = [(13.2, 17.4), (4.2, 85.8), (D - 4.2, 63.1), (D - 4.2, 26.9)]
BOSS_R, PILOT_R = 2.8, 0.85

# appoggi / pressori PCB, in coordinate PCB (punti senza componenti sopra ne' pin sotto)
PCB_SUPPORTS = [(2.5, 2.5), (2.5, 29.5), (53.5, 2.5), (54.2, 30.2), (28.0, 2.0), (28.0, 30.0)]


# ----------------------------------------------------------------------------
# helper
# ----------------------------------------------------------------------------
def R(z0, z1, y0, y1):
    return CrossSection.square([z1 - z0, y1 - y0]).translate([z0, y0])


def P(pts):
    return CrossSection([[list(p) for p in pts]], FillRule.NonZero)


def CI(z, y, r):
    return CrossSection.circle(r, SEG).translate([z, y])


def EX(cs, x0, x1):
    return Manifold.extrude(cs, x1 - x0).translate([0, 0, x0])


def BOX(z0, z1, y0, y1, x0, x1):
    return Manifold.cube([z1 - z0, y1 - y0, x1 - x0]).translate([z0, y0, x0])


def CYL_X(z, y, r, x0, x1, r2=None):
    return Manifold.cylinder(x1 - x0, r, r if r2 is None else r2, SEG).translate([z, y, x0])


def CYL_Y(z, x, r, y0, y1):
    return Manifold.cylinder(y1 - y0, r, r, SEG).rotate([-90, 0, 0]).translate([z, y0, x])


def union(items):
    return Manifold.batch_boolean(list(items), OpType.Add)


# ----------------------------------------------------------------------------
# profilo
# ----------------------------------------------------------------------------
outer = R(0, ZS, 0, H) + R(ZS - 0.01, D, NY0, NY1)
inner = R(WALL, ZS - WALL, WALL, H - WALL) + R(ZS - WALL - 0.01, D - WALL, NY0 + WALL, NY1 - WALL)

# zona dell'aggancio a molla (in basso, sul dorso): fuori dall'interno chiuso
LZ = R(-1, 9.0, -1, 21.6) + R(-1, 22.4, 21.6, 28.2)
LZd = R(-1, 9.0 + WALL, -1, 21.6 + WALL) + R(-1, 22.4 + WALL, 21.6 - WALL, 28.2 + WALL)
interior = inner - LZd
body2d = outer - LZ
walls2d = body2d - interior

# gancio fisso in alto: il labbro va dietro l'ala superiore della guida (Y 58.5..62.5),
# fessura larga 1,6 mm per l'ala da 1 mm, cosi' la scatola si inclina per agganciarla
HOOK2D = P([(0.01, 62.6), (0.01, 64.6), (-3.2, 64.6), (-3.2, 60.9),
            (-2.8, 60.5), (-1.6, 60.5), (-1.6, 62.6)])

# aggancio a molla in basso: trave lungo Z (radice nella parete a Z 22.4), gancio con rampa
# a 45 gradi dietro l'ala inferiore (Y 27.5..31.5), tirante verso il basso con asola per il cacciavite.
# Abbassando il gancio di 2,7 mm la scatola si sgancia. Trave da 1,6 mm (8/12/2026, prima 1,4):
# deformazione ~1,8% (PETG/ASA ok), forza di sgancio ~1,5 volte quella di prima.
MOLLA_T = 1.6       # spessore della trave della molla; si ispessisce verso il basso, il gancio non si sposta
MOLLA_Y0 = 27.0 - MOLLA_T
LATCH2D = (R(0.0, 22.5, MOLLA_Y0, 27.0)                                 # trave
           + P([(20.5, 27.0), (22.5, 27.0), (22.5, 27.6)])              # raccordi alla radice
           + P([(20.5, MOLLA_Y0), (22.5, MOLLA_Y0 - 0.8), (22.5, MOLLA_Y0)])
           + R(-4.4, 0.6, 25.4, 27.3)                                   # gancio
           + P([(-1.5, 27.3), (-1.2, 30.0), (-1.6, 30.0), (-4.4, 27.3)])  # labbro con rampa
           + R(0.0, 2.6, -4.0, 26.0)                                    # tirante
           + (R(0.0, 6.5, -4.0, 0.0) - R(2.5, 6.6, -2.7, -1.3)))        # linguetta con asola


def make_base():
    parts = [EX(body2d, 0, SIDE), EX(walls2d, SIDE - 0.01, XB)]

    parts.append(EX(HOOK2D, 0, XB))

    # torrette viti
    clip = EX(outer, 0, XB)
    for (z, y) in BOSSES:
        parts.append(CYL_X(z, y, BOSS_R, SIDE - 0.01, XB) ^ clip)

    # appoggi PCB (sotto la PCB) e battute laterali
    for (px, py) in PCB_SUPPORTS:
        z, y = pcb2box(px, py)
        parts.append(CYL_X(z, y, 1.6, SIDE - 0.01, PX0))
    FX = PX1 + 1.0
    zb, zf = PCB_Z0, PCB_Z0 + PCB_W            # bordi lunghi della PCB (dorso / fronte)
    yb, yt = PCB_YTOP - PCB_L, PCB_YTOP        # bordi corti (basso / alto)
    fences = [
        (zb - 1.4, zb - 0.25, 40.0, 44.0), (zb - 1.4, zb - 0.25, 70.0, 74.0),
        (zf + 0.25, zf + 1.6, 50.0, 54.0), (zf + 0.25, ZS - WALL + 0.01, 74.0, 78.0),
        (12.0, 16.0, 29.8 - 0.01, yb - 0.25), (30.0, 34.0, yb - 1.4, yb - 0.25),
        (11.0, 14.0, yt + 0.25, H - WALL + 0.01), (33.0, 36.0, yt + 0.25, H - WALL + 0.01),
    ]
    for (z0, z1, y0, y1) in fences:
        parts.append(BOX(z0, z1, y0, y1, SIDE - 0.01, FX))

    # culla XIAO: piano d'appoggio al centro (lascia liberi i bordi con le piazzole), la scheda
    # poggia sul fondo con il bordo della USB-C; sopra, una battuta che regge la spinta della spina.
    # Il ripiano arriva fino al bordo inferiore: la presa e' mid-mount e la finestra toglie la
    # parete sotto la scheda, quindi serve l'appoggio posteriore fino in fondo.
    parts.append(BOX(X_ZC - 5.2, X_ZC + 5.2, XIAO_Y0, XIAO_Y1 - 1.0, SIDE - 0.01, XIAO_XB))
    # 0,4 mm di gioco: la scheda e' 21,0 +/- 0,10 e la stampa ha le sue tolleranze
    parts.append(BOX(X_ZC - 5.0, X_ZC + 5.0, XIAO_Y1 + 0.4, XIAO_Y1 + 2.9, SIDE - 0.01,
                     XIAO_XB + XIAO_T + 0.5))

    base = union(parts)

    # fori
    cuts = []
    for (z, y) in BOSSES:
        cuts.append(CYL_X(z, y, PILOT_R, 3.0, XB + 0.1))
    zj, _ = pcb2box(5.0, 16.25)                 # centro dei 2 morsetti di J1
    cuts.append(CYL_Y(zj, PX1 + 3.5, 2.7, H - WALL - 0.5, H + 0.5))     # cavo bus (sopra)
    # finestra USB-C nel fondo (aperta verso il coperchio: la XIAO si appoggia dall'alto) + svaso per la spina.
    # La finestra parte dalla faccia posteriore della scheda: la presa e' mid-mount e il suo guscio
    # scende sotto la faccia superiore, quindi la parete non puo' arrivare fino a X=7,0.
    # Larghezza 11 mm (raccomandata Seeed): fa anche da guida laterale al connettore.
    cuts.append(BOX(X_ZC - 5.5, X_ZC + 5.5, -0.1, WALL + 0.1, XIAO_XB, XB + 0.1))
    cuts.append(BOX(X_ZC - 6.4, X_ZC + 6.4, -0.1, 1.0, 5.0, XB + 0.1))
    # asole di scarico per lo stagno sui bordi lunghi della XIAO (piazzole castellated):
    # davanti la parete inferiore e' a Z=42,4, dietro la parete della zona latch e' a Z=24,0.
    # Aprono solo la fascia X della scheda e restano sotto la battuta (Y 23,0) e sotto il latch (Y 25,6).
    cuts.append(BOX(42.3, ZS + 0.1, XIAO_Y0 - 0.1, XIAO_Y1 + 0.1,
                    XIAO_XB - 0.05, XIAO_XB + XIAO_T + 0.15))
    cuts.append(BOX(22.3, 24.1, XIAO_Y0 - 0.1, XIAO_Y1 + 0.1,
                    XIAO_XB - 0.05, XIAO_XB + XIAO_T + 0.15))
    base = base - union(cuts)

    # aggancio a molla: separato dal fianco (la zona e' scavata), tocca il corpo solo alla radice
    base = base + EX(LATCH2D, 0, XB - 0.4)
    return base


def make_lid():
    parts = [EX(outer, XB, W)]
    # bordino di centraggio dentro le pareti
    lip2d = interior.offset(-0.25, JoinType.Miter) - interior.offset(-1.35, JoinType.Miter)
    for (z, y) in BOSSES:
        lip2d = lip2d - CI(z, y, BOSS_R + 0.35)
    zj, yj = pcb2box(4.3, 16.25)
    lip2d = lip2d - R(zj - 5.0, zj + 5.0, yj - 9.0, H)  # zona del morsetto J1 e dei fili
    parts.append(EX(lip2d, XB - 1.5, XB + 0.01))
    # pressori PCB
    for (px, py) in PCB_SUPPORTS:
        z, y = pcb2box(px, py)
        parts.append(CYL_X(z, y, 1.5, PX1 + 0.1, XB + 0.01))
    # XIAO: lingua che chiude la finestra sopra la USB-C e la tiene giu', dito sull'altra estremita'.
    # La lingua usa l'ingombro massimo ufficiale (5,0 mm), non solo l'altezza nominale della presa;
    # 0,3 mm di gioco sopra l'ingombro. La spalla del fondo lascia 8,0 mm di apertura esterna.
    usb_top = XIAO_XB + XIAO_H
    parts.append(BOX(X_ZC - 5.45, X_ZC + 5.45, WALL - 0.6, WALL + 1.0, usb_top + 0.3, XB + 0.01))
    parts.append(BOX(X_ZC - 5.45, X_ZC + 5.45, 0.0, WALL - 0.6, 13.0, XB + 0.01))
    parts.append(CYL_X(X_ZC, XIAO_Y1 - 5.6, 1.5, usb_top, XB + 0.01))
    lid = union(parts)
    cuts = []
    for (z, y) in BOSSES:
        cuts.append(CYL_X(z, y, 1.15, XB - 2.0, W + 0.1))
        cuts.append(CYL_X(z, y, 1.15, W - 1.05, W + 0.001, 2.2))   # svasatura 90 gradi
    return lid - union(cuts)


# ----------------------------------------------------------------------------
# ingombri per il controllo (PCB, componenti alti, XIAO)
# ----------------------------------------------------------------------------
def pcb_box(x0, x1, y0, y1, hx0, hx1):
    za, ya = pcb2box(x0, y0)
    zb_, yb_ = pcb2box(x1, y1)
    return BOX(min(za, zb_), max(za, zb_), min(ya, yb_), max(ya, yb_), hx0, hx1)


def make_parts():
    pcb2d = (CrossSection.square([PCB_W - 4, PCB_L - 4]).translate([2, 2]).offset(2.0, JoinType.Round, 2.0, SEG)
             .translate([PCB_Z0, PCB_YTOP - PCB_L]))
    pcb = EX(pcb2d, PX0, PX1)
    comps = {
        'J1 morsetto (h 10)': pcb_box(0.5, 8.1, 12.75, 19.75, PX1, PX1 + 10.0),
        'J2 header (h 8,5)': pcb_box(50.73, 53.27, 15.57, 28.27, PX1, PX1 + 8.5),
        'J3 + ponticello (h 9)': pcb_box(27.23, 29.77, 8.69, 13.77, PX1, PX1 + 9.0),
        'U1 LM393': pcb_box(37.5, 41.5, 22.0, 27.0, PX1, PX1 + 1.8),
        'pin THT sotto (1,9 mm, da tagliare)': (pcb_box(4.0, 6.0, 13.5, 19.0, PX0 - 1.9, PX0)
                                 + pcb_box(51.0, 53.0, 15.8, 28.0, PX0 - 1.9, PX0)
                                 + pcb_box(27.5, 29.5, 9.0, 13.5, PX0 - 1.9, PX0)),
    }
    top = XIAO_XB + XIAO_T
    # 0,05 mm di distacco da ripiano, fondo e spalle: il controllo usa un volume
    # leggermente piu' piccolo del reale, cosi' le facce a contatto non creano falsi volumi
    eps = 0.05
    xiao = BOX(X_ZC - XIAO_W / 2 + eps, X_ZC + XIAO_W / 2 - eps, XIAO_Y0 + eps, XIAO_Y1,
               XIAO_XB + eps, top)
    # presa USB-C: mid-mount (il guscio scende sotto la faccia superiore) + inviluppo 5,0 mm
    usb = BOX(X_ZC - USB_W / 2, X_ZC + USB_W / 2, XIAO_Y0 - USB_PROT, XIAO_Y0 - USB_PROT + USB_L,
              XIAO_XB + USB_MOUNT, XIAO_XB + XIAO_H)
    shield = BOX(X_ZC - 7.0, X_ZC + 7.0, XIAO_Y0 + 8.0, XIAO_Y1 - 1.0, top, top + 2.5)
    # U.FL: 3,0 x 3,1 mm, 1,25 mm sopra la scheda, a ~19,4 mm dal bordo USB-C
    ufl = BOX(X_ZC - 6.29, X_ZC - 3.19, XIAO_Y0 + 17.78, XIAO_Y0 + 20.78, top, top + 1.25)
    # spina USB-C infilata da sotto: corpo 12,4 x 6,6 mm (ingombro tipico), deve stare fuori dalla scatola
    plug = BOX(X_ZC - 6.2, X_ZC + 6.2, -25.0, 0.0, top + USB_T / 2 - 3.3, top + USB_T / 2 + 3.3)
    return pcb, comps, {'XIAO scheda': xiao, 'XIAO USB-C': usb, 'XIAO schermo (h 2,5 stimata)': shield,
                        'XIAO U.FL': ufl, 'spina USB-C': plug}


# ----------------------------------------------------------------------------
# uscita
# ----------------------------------------------------------------------------
def write_stl(man, path):
    m = man.to_mesh()
    v = np.asarray(m.vert_properties)[:, :3].astype(np.float64)
    t = np.asarray(m.tri_verts).astype(np.int64)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    n = np.cross(b - a, c - a)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    with open(path, 'wb') as f:
        f.write(b'SCS-FE1 + XIAO ESP32S3 - scatola DIN 1 modulo'.ljust(80, b' '))
        f.write(struct.pack('<I', len(t)))
        rec = np.zeros(len(t), dtype=[('n', '<f4', 3), ('a', '<f4', 3), ('b', '<f4', 3),
                                      ('c', '<f4', 3), ('x', '<u2')])
        rec['n'], rec['a'], rec['b'], rec['c'] = n, a, b, c
        f.write(rec.tobytes())
    return len(t)


def to_print(man, flip):
    """da (Z, Y, X) della scatola a coordinate di stampa; il coperchio va capovolto"""
    if flip:
        man = man.mirror([0, 0, 1]).translate([0, 0, W])
    bb = man.bounding_box()
    return man.translate([-bb[0], -bb[1], -bb[2]])


def check(base, lid, pcb, comps, xiao):
    ok = True
    print('\nControllo interferenze (volume in comune, mm3):')
    things = {'PCB': pcb, **comps, **xiao}
    for name, solid in things.items():
        for pname, part in (('base', base), ('coperchio', lid)):
            vol = (solid ^ part).volume()
            if vol > 0.01:
                ok = False
                print('  ERRORE %-28s tocca %-10s %.2f' % (name, pname, vol))
    vol = (base ^ lid).volume()
    if vol > 0.01:
        ok = False
        print('  ERRORE base e coperchio si compenetrano: %.2f' % vol)
    print('  ok' if ok else '  ** da correggere **')
    return ok


def render(base, lid, pcb, comps, xiao):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    def tris(man):
        m = man.to_mesh()
        v = np.asarray(m.vert_properties)[:, :3]
        t = np.asarray(m.tri_verts)
        # (Z, Y, X) -> assi del disegno (X, Z, Y): larghezza, profondita', altezza
        v = v[:, [2, 0, 1]]
        return v[t]

    def shade(tr, rgb, light=np.array([0.4, -0.6, 0.7])):
        n = np.cross(tr[:, 1] - tr[:, 0], tr[:, 2] - tr[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        k = 0.35 + 0.65 * np.clip(np.abs(n @ (light / np.linalg.norm(light))), 0, 1)
        return np.clip(np.outer(k, rgb), 0, 1)

    def draw(ax, items, elev, azim, title):
        # una sola collezione: matplotlib ordina per profondita' le facce di tutti i pezzi insieme
        trs, cols = [], []
        for man, rgb in items:
            tr = tris(man)
            trs.append(tr)
            cols.append(shade(tr, np.array(rgb)))
        ax.add_collection3d(Poly3DCollection(np.concatenate(trs), facecolors=np.concatenate(cols),
                                             edgecolors='none'))
        ax.set_xlim(-5, 25); ax.set_ylim(-5, 65); ax.set_zlim(-5, 92)
        ax.set_box_aspect((30, 70, 97))
        ax.view_init(elev=elev, azim=azim)
        ax.set_xlabel('X larghezza'); ax.set_ylabel('Z profondita'); ax.set_zlabel('Y altezza')
        ax.set_title(title, fontsize=10)

    grey, blue, green, dark, red = (0.85, 0.85, 0.82), (0.55, 0.7, 0.95), (0.2, 0.6, 0.3), (0.25, 0.25, 0.3), (0.9, 0.4, 0.3)
    inside = [(pcb, green)] + [(c, dark) for c in comps.values()] + [(x, red) for x in xiao.values()]

    fig = plt.figure(figsize=(15, 9))
    ax = fig.add_subplot(1, 3, 1, projection='3d')
    draw(ax, [(base, grey)] + inside, 28, 25, 'Base aperta, PCB (verde) e XIAO (rosso)')
    ax = fig.add_subplot(1, 3, 2, projection='3d')
    draw(ax, [(base, grey)], 15, -150, 'Base: dorso con ganci DIN')
    ax = fig.add_subplot(1, 3, 3, projection='3d')
    draw(ax, [(base, grey), (lid, blue)], 20, 40, 'Chiusa (coperchio in azzurro)')
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, 'anteprima_3d.png'), dpi=110)
    plt.close(fig)

    # vista di fianco (proiezione lungo X) con guida DIN e ingombri
    fig, ax = plt.subplots(figsize=(8, 10))

    from matplotlib.path import Path
    from matplotlib.patches import PathPatch

    def poly(cs, **kw):
        verts, codes = [], []
        for c in cs.to_polygons():          # contorni esterni e fori in un solo tracciato
            c = np.asarray(c)
            verts += [*c, c[0]]
            codes += [Path.MOVETO] + [Path.LINETO] * (len(c) - 1) + [Path.CLOSEPOLY]
        ax.add_patch(PathPatch(Path(verts, codes), lw=0, **kw))

    poly(walls2d, fc='0.75', label='pareti')
    poly(HOOK2D, fc='0.55')
    poly(LATCH2D, fc='tab:orange', label='molla di aggancio')
    rail = (R(-1.0, 0.0, YC - 17.5, YC - 13.5) + R(-1.0, 0.0, YC + 13.5, YC + 17.5)
            + R(-7.5, 0.0, YC - 13.5, YC - 12.5) + R(-7.5, 0.0, YC + 12.5, YC + 13.5)
            + R(-7.5, -6.5, YC - 12.5, YC + 12.5))
    poly(rail, fc='tab:blue', alpha=0.5, label='guida DIN 35x7,5')
    z0, y0 = PCB_Z0, PCB_YTOP - PCB_L
    ax.add_patch(matplotlib.patches.Rectangle((z0, y0), PCB_W, PCB_L, fill=False, ec='green', lw=2, label='PCB SCS-FE1'))
    ax.add_patch(matplotlib.patches.Rectangle((X_ZC - XIAO_W / 2, XIAO_Y0), XIAO_W, XIAO_L, fill=False, ec='red', lw=2, label='XIAO'))
    for (z, y) in BOSSES:
        ax.add_patch(matplotlib.patches.Circle((z, y), BOSS_R, fc='0.5'))
    zj, yj = pcb2box(5.0, 16.25)
    ax.annotate('cavo bus', (zj, H), (zj + 8, H + 4), arrowprops=dict(arrowstyle='->'))
    ax.annotate('USB-C', (X_ZC, 0), (X_ZC + 8, -9), arrowprops=dict(arrowstyle='->'))
    ax.annotate('cacciavite qui\nper sganciare', (5, -2), (8, -12), arrowprops=dict(arrowstyle='->'))
    ax.annotate('antenna', (D - WALL, 45), (D + 2, 50), arrowprops=dict(arrowstyle='->'), fontsize=8)
    ax.set_aspect('equal'); ax.set_xlim(-12, 72); ax.set_ylim(-14, 98)
    ax.set_xlabel('Z profondita (mm, 0 = guida)'); ax.set_ylabel('Y altezza (mm)')
    ax.set_title('Profilo laterale (visto dal fianco della base)')
    ax.legend(loc='upper right', fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, 'anteprima_profilo.png'), dpi=110)
    plt.close(fig)


if __name__ == '__main__':
    import matplotlib  # noqa: F401  (serve a render)
    base = make_base()
    lid = make_lid()
    pcb, comps, xiao = make_parts()
    for name, man in (('base', base), ('coperchio', lid)):
        print('%-10s volume %.1f cm3, genus %d, status %s' % (name, man.volume() / 1000, man.genus(), man.status()))
    ok = check(base, lid, pcb, comps, xiao)
    print('\nNota: i pin THT di J1 (KF350, 4,5 mm) e J2/J3 (~3 mm) vanno tagliati a <= 1,8 mm sotto la scheda;')
    print('      il controllo usa 1,9 mm, cioe\' il caso gia\' accorciato (vedi README).')
    n1 = write_stl(to_print(base, False), os.path.join(HERE, 'scatola_base.stl'))
    n2 = write_stl(to_print(lid, True), os.path.join(HERE, 'scatola_coperchio.stl'))
    print('\nscritti scatola_base.stl (%d triangoli) e scatola_coperchio.stl (%d triangoli)' % (n1, n2))
    render(base, lid, pcb, comps, xiao)
    print('scritte anteprima_3d.png e anteprima_profilo.png')
    raise SystemExit(0 if ok else 1)
