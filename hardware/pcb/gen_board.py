#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_board.py — genera la PCB "SCS-FE1 v3" (front-end BUS SCS) con:
  - Gerber RS-274X (F.Cu, B.Cu, F.Mask, B.Mask, F.Paste, F.SilkS, Edge.Cuts)
  - Excellon drill
  - BOM + CPL per JLCPCB
  - render PNG per il controllo visivo
  - sbroglio automatico (A* su griglia, 2 strati) + piano di massa su B.Cu
  - verifiche automatiche: ingombri, orientamento CPL nella vista reale,
    connettivita' per net, isolamenti, fori, bordo
  La verifica indipendente dai soli Gerber e' in verifica_gerber.py.

I footprint sono i file ufficiali KiCad scaricati in ./footprints.
Uso:  python gen_board.py
"""
import math, re, os, glob, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FP_DIR = os.path.join(HERE, 'footprints')
OUT_DIR = os.path.join(HERE, 'gerber')
FP_DIR = os.path.join(HERE, 'footprints')
JLC_FP_DIR = os.path.join(HERE, 'libraries', 'footprints', 'JLC-MCP.pretty')

# ---------------------------------------------------------------------------
#  ROTAZIONE NEL CPL (compensazione libreria JLC vs KiCad)
#  I footprint della libreria JLC di riferimento NON hanno la stessa
#  orientazione di quelli KiCad:
#    - SOIC-8: i pin sono disegnati in 2 righe  => 270° rispetto a KiCad
#    - SOT-23: pin 1 in alto a destra           => 180° rispetto a KiCad
#  Se il CPL riportasse la rotazione "del Gerber", JLCPCB monterebbe questi
#  componenti CAPOVOLTI rispetto ai pad (pin 1 nel posto di pin 4/8!).
#  La rotazione nel CPL deve quindi compensare: rot_CPL = rot_gerber + offset.
# ---------------------------------------------------------------------------
# Valori ricavati nella vista REALE (Y in su) confrontando i footprint KiCad con
# quelli JLC (anche loro letti con Y invertita):
#   - SOIC-8 JLC: piedino 1 in basso a sinistra, piedini in 2 RIGHE  -> +270°
#   - SOT-23 JLC: piedino 1 in basso a destra                       -> +180°
# Confermati sull'anteprima JLCPCB della v2 (pallino rosa del piedino 1).
CPL_ROT_FIX = {'U': 270, 'Q': 180}

# parti con polarita' -> confronto con il footprint JLC di riferimento.
# Per AO3422 (Q1, C37130), M7 (SMA, C95872) e BAT54WS (D5, D7) il footprint JLC non e' scaricabile
# (API EasyEDA bloccata): si usano quelli JLC dello stesso package/convenzione
# (SOT-23 "-BR" del MMBT3904, diodo "-RD" SMB) -> da confermare sull'anteprima JLCPCB.
CPL_CHECK = {
    'U1': ('U', 'SOIC-8_L5.0-W4.0-P1.27-LS6.0-BL'),
    'Q1': ('Q', 'SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR'),
    'Q2': ('Q', 'SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR'),
    'D1': ('DSMA', 'SMB_L4.6-W3.6-LS5.3-RD'),
    'D2': ('DSMA', 'SMB_L4.6-W3.6-LS5.3-RD'),
    'D3': ('DSMA', 'SMB_L4.6-W3.6-LS5.3-RD'),
    'D4': ('DSMA', 'SMB_L4.6-W3.6-LS5.3-RD'),
    'D5': ('D', 'SOD-323_L1.8-W1.3-LS2.5-RD'),
    'D7': ('D', 'SOD-323_L1.8-W1.3-LS2.5-RD'),
}


# ----------------------------------------------------------------------------
# utilita' geometriche
# ----------------------------------------------------------------------------
def rot_pt(x, y, deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (x * c - y * s, x * s + y * c)

def seg_seg_dist(p1, p2, p3, p4):
    def pt_seg(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0: return math.hypot(px - ax, py - ay)
        t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
    d = min(pt_seg(p1[0], p1[1], p3[0], p3[1], p4[0], p4[1]),
            pt_seg(p2[0], p2[1], p3[0], p3[1], p4[0], p4[1]),
            pt_seg(p3[0], p3[1], p1[0], p1[1], p2[0], p2[1]),
            pt_seg(p4[0], p4[1], p1[0], p1[1], p2[0], p2[1]))
    # intersezione?
    def ccw(a, b, c): return (c[1]-a[1])*(b[0]-a[0]) > (b[1]-a[1])*(c[0]-a[0])
    if (ccw(p3, p4, p1) != ccw(p3, p4, p2)) and (ccw(p1, p2, p3) != ccw(p1, p2, p4)):
        return 0.0
    return d

# ----------------------------------------------------------------------------
# parser .kicad_mod
# ----------------------------------------------------------------------------
def parse_sexpr(text):
    toks = re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()]+', text)
    pos = 0
    def rd():
        nonlocal pos
        t = toks[pos]; pos += 1
        if t == '(':
            lst = []
            while toks[pos] != ')':
                lst.append(rd())
            pos += 1
            return lst
        return t
    while toks[pos] != '(':
        pos += 1
    return rd()

def find(item, key):
    for x in item:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None

def _stroke_width(item, default=0.12):
    wd = find(item, 'width')
    if wd:
        try: return float(wd[1])
        except (IndexError, ValueError): pass
    st = find(item, 'stroke')
    if st:
        w2 = find(st, 'width')
        if w2:
            try: return float(w2[1])
            except (IndexError, ValueError): pass
    return default

def load_fp(name):
    path = glob.glob(os.path.join(FP_DIR, name + '.kicad_mod'))[0]
    return _parse_fp(path)

def load_fp_jlc(name):
    """footprint generato dalla libreria JLC di riferimento (quello che userà JLCPCB
    per posizionare il componente)"""
    path = glob.glob(os.path.join(JLC_FP_DIR, name + '.kicad_mod'))[0]
    return _parse_fp(path)

def _parse_fp(path):
    tree = parse_sexpr(open(path, encoding='utf-8').read())
    fp = {'pads': [], 'silk': []}
    for item in tree:
        if not isinstance(item, list) or not item: continue
        if item[0] == 'pad':
            at = find(item, 'at'); size = find(item, 'size')
            drill = find(item, 'drill'); layers = find(item, 'layers')
            # I .kicad_mod hanno l'asse Y verso il BASSO, il Gerber verso l'ALTO:
            # Y va invertita (e con lei il verso delle rotazioni), altrimenti ogni
            # footprint esce SPECCHIATO (errore della v2: LM393 e transistor
            # montati con i piedini sui pad sbagliati).
            fp['pads'].append(dict(
                num=item[1].strip('"'), typ=item[2], shape=item[3],
                x=float(at[1]), y=-float(at[2]),
                rot=(-float(at[3]) if len(at) > 3 else 0.0) % 360,
                w=float(size[1]), h=float(size[2]),
                drill=(float(drill[1]) if drill else None),
                sides=[l.strip('"') for l in layers[1:]]))
        elif item[0] == 'fp_line':
            lay = find(item, 'layer')
            if lay and 'SilkS' in lay[1]:
                st = find(item, 'start'); en = find(item, 'end')
                fp['silk'].append(('line',
                    float(st[1]), -float(st[2]), float(en[1]), -float(en[2]), _stroke_width(item)))
        elif item[0] == 'fp_rect':
            lay = find(item, 'layer')
            if lay and 'SilkS' in lay[1]:
                st = find(item, 'start'); en = find(item, 'end')
                x1, y1, x2, y2 = float(st[1]), -float(st[2]), float(en[1]), -float(en[2])
                w = _stroke_width(item)
                for (a, b, c, d) in [(x1,y1,x2,y1),(x2,y1,x2,y2),(x2,y2,x1,y2),(x1,y2,x1,y1)]:
                    fp['silk'].append(('line', a, b, c, d, w))
        elif item[0] == 'fp_circle':
            lay = find(item, 'layer')
            if lay and 'SilkS' in lay[1]:
                ce = find(item, 'center'); en = find(item, 'end')
                fp['silk'].append(('circle', float(ce[1]), -float(ce[2]), float(en[1]), -float(en[2]), _stroke_width(item)))
    return fp

# ----------------------------------------------------------------------------
# BOARD  (v3)
# ----------------------------------------------------------------------------
BW, BH = 56.0, 32.0          # mm
MARGIN = 0.4                 # margine rame dal bordo
CORNER_R = 2.0               # raggio degli angoli arrotondati (profilo scheda)

PART_FP = {
    'R': 'R_0603_1608Metric', 'C': 'C_0603_1608Metric', 'R1206': 'R_1206_3216Metric',
    'D': 'D_SOD-323', 'DSMA': 'D_SMA', 'DSMB': 'D_SMB', 'Q': 'SOT-23', 'U': 'SOIC-8_3.9x4.9mm_P1.27mm',
    'J1': 'TerminalBlock_Phoenix_PT-1,5-2-3.5-H_1x02_P3.50mm_Horizontal',
    'J2': 'PinHeader_1x05_P2.54mm_Vertical',
    'J3': 'PinHeader_1x02_P2.54mm_Vertical',
}
THT_REFS = ('J1', 'J2', 'J3')

# Posizione e rotazione NEL CPL dei connettori THT, riferite al centro del
# componente e al footprint JLC (che per questi connettori ha i pad lungo X):
#   J1: centro tra i 2 pin, rot 270 -> pin 1 in alto (pad quadrato)
#   J2: centro dei 5 pin, rot 270 -> pin 1 in alto (THR)
#   J3: centro dei 2 pin, rot 270 -> pin 1 in alto
# Le coordinate di PLACE sono l'origine del footprint KiCad (pin 1), NON il
# centro: usarle nel CPL sposterebbe i connettori di mezzo corpo.
THT_CPL = {
    'J1': ('CONN-TH_P3.50_KF350-3.5-2P',        (5.0, 16.25), 270),
    'J2': ('HDR-TH_5P-P2.54-V-M',               (52.0, 21.92), 270),
    'J3': ('HDR-TH_P2.54-H-M_A2541WV-2P',       (28.5, 11.23), 270),
}

# ref, tipo-fp, x, y, rot   (coordinate e rotazioni nella vista REALE dall'alto, Y verso l'alto)
PLACE = [
    # --- ingresso BUS: morsetto, TVS bidirezionale PRIMA del ponte, ponte M7 ---
    ('J1',  'J1',   5.0, 18.0, 270),  # ingresso cavo verso il bordo sinistro
    ('D6',  'DSMB', 11.0, 16.25, 90), # SMBJ30CA tra i due fili del bus
    ('D1',  'DSMA', 17.0, 25.5, 180), # BUS_A -> VBT   (catodo a destra)
    ('D3',  'DSMA', 17.0, 21.5, 0),   # GND   -> BUS_A (catodo a sinistra)
    ('D4',  'DSMA', 17.0, 11.0, 0),   # GND   -> BUS_B
    ('D2',  'DSMA', 17.0, 7.0, 180),  # BUS_B -> VBT
    # --- TX: carico 100 ohm (+100 ohm col ponticello J3) e MOSFET, tutto in linea ---
    ('R12', 'R1206', 24.5, 12.5, 0),  # VBT -> LD
    ('R15', 'R1206', 24.5, 9.96, 0),  # VBT -> JMP
    ('J3',  'J3',  28.5, 12.5, 0),    # 1 = LD, 2 = JMP (ponticello "TX+")
    ('Q1',  'Q',   32.0, 12.5, 180),  # AO3422: D a sinistra, G e S a destra
    ('C7',  'C',   32.6, 9.2, 90),    # NA -> GATE (accoppiamento: limita la durata del carico)
    ('D7',  'D',   34.6, 8.8, 270),   # clamp Schottky: K = GATE (in alto), A = GND
    ('R21', 'R',   35.4, 11.55, 0),   # GATE -> GND
    ('R11', 'R',   36.6, 7.6, 270),   # V33 (in alto) -> NA
    ('Q2',  'Q',   40.0, 6.0, 180),   # MMBT3904 invertitore: C a sinistra
    ('R10', 'R',   43.5, 5.05, 0),    # Q2B <- TX
    ('R9',  'R',   45.6, 6.0, 90),    # TX pull-up (stato sicuro)
    # --- RX: partitore in riga, filtro soglia, comparatore, allungamento ---
    ('R1',  'R',   24.0, 21.5, 0),    # VBT -> MID
    ('R2',  'R',   26.8, 21.5, 0),    # MID -> VX
    ('R3',  'R',   29.0, 20.0, 90),   # VX -> GND
    ('C2',  'C',   30.5, 20.0, 90),   # VX -> GND
    ('R4',  'R',   32.6, 21.5, 0),    # VX -> IN1P
    ('C5',  'C',   30.0, 24.3, 90),   # IN1N -> GND (filtro PWM)
    ('R14', 'R',   31.4, 24.3, 90),   # IN1N -> GND
    ('R13', 'R',   32.8, 26.6, 270),  # THR (in alto) -> IN1N
    ('R7',  'R',   34.6, 25.135, 90), # isteresi: IN1P (basso) - OUT1 (alto); IN1N passa in mezzo
    ('U1',  'U',   39.5, 24.5, 0),    # LM393
    ('R6',  'R',   35.0, 28.3, 270),  # pull-up OUT1
    ('C4',  'C',   40.5, 28.6, 90),   # disaccoppiamento 3,3 V
    ('R19', 'R',   44.2, 26.9, 270),  # pull-up OUT2: V33 (alto) - OUT2 (basso)
    ('R20', 'R',   44.2, 24.0, 90),   # isteresi comp. 2: STR (basso) - OUT2 (alto); REF passa in mezzo
    # REF ~ 1,05 V (10k/4,7k): l'LM393 a 3,3 V garantisce il modo comune solo fino a
    # VCC-1,5 V (25 °C) / VCC-2,0 V = 1,3 V (0..70 °C). Con 1,65 V (v3 del 5/11) era fuori.
    ('R17', 'R',   47.0, 21.9, 270),  # riferimento ~1,05 V: REF (alto) - V33 (basso)  10k
    ('R18', 'R',   45.6, 21.0, 90),   # riferimento ~1,05 V: REF (alto) - GND (basso)  4,7k
    ('R16', 'R',   44.0, 19.6, 270),  # carica C6 (47k): STR (alto) - V33 (basso)
    ('C6',  'C',   42.6, 20.4, 270),  # allungamento 4,7 nF: STR (alto) - GND (basso)
    ('D5',  'D',   39.5, 20.0, 0),    # BAT54WS: K = OUT1, A = STR (scarica veloce, STR basso ~0,4 V < REF)
    ('R8',  'R',   48.4, 24.3, 270),  # OUT2 (in alto) -> RX (serie)
    ('C3',  'C',   49.8, 22.6, 90),   # RX (alto) -> GND
    # --- connettore verso la KC868-A6 ---
    ('J2',  'J2',  52.0, 27.0, 0),    # 1 THR, 2 3V3, 3 RX, 4 TX, 5 GND (dall'alto in basso)
]

# netlist: net -> [(ref, pad)]
NETS = {
    'BUS_A': [('J1','1'), ('D6','2'), ('D1','2'), ('D3','1')],
    'BUS_B': [('J1','2'), ('D6','1'), ('D2','2'), ('D4','1')],
    'VBT':   [('D1','1'), ('D2','1'), ('R12','1'), ('R15','1'), ('R1','1')],
    'LD':    [('R12','2'), ('J3','1'), ('Q1','3')],
    'JMP':   [('R15','2'), ('J3','2')],
    'GATE':  [('Q1','1'), ('C7','2'), ('R21','1'), ('D7','1')],
    'NA':    [('C7','1'), ('Q2','3'), ('R11','2')],
    'Q2B':   [('Q2','1'), ('R10','1')],
    'TX':    [('R10','2'), ('R9','1'), ('J2','4')],
    'MID':   [('R1','2'), ('R2','1')],
    'VX':    [('R2','2'), ('C2','2'), ('R3','2'), ('R4','1')],
    'IN1P':  [('R4','2'), ('R7','1'), ('U1','3')],
    'IN1N':  [('U1','2'), ('R13','2'), ('R14','2'), ('C5','2')],
    'THR':   [('R13','1'), ('J2','1')],
    'OUT1':  [('U1','1'), ('R6','2'), ('R7','2'), ('D5','1')],
    'STR':   [('U1','5'), ('D5','2'), ('R16','1'), ('C6','1'), ('R20','1')],
    'REF':   [('U1','6'), ('R17','1'), ('R18','2')],
    'OUT2':  [('U1','7'), ('R19','2'), ('R20','2'), ('R8','1')],
    'RX':    [('R8','2'), ('C3','2'), ('J2','3')],
    'V33':   [('U1','8'), ('C4','1'), ('R6','1'), ('R19','1'), ('R17','2'), ('R16','2'),
              ('R9','2'), ('R11','1'), ('J2','2')],
    'GND':   [('D3','2'), ('D4','2'), ('Q1','2'), ('R21','2'), ('D7','2'), ('Q2','2'),
              ('C2','1'), ('R3','1'), ('U1','4'), ('C4','2'), ('R18','1'), ('C6','2'),
              ('R14','1'), ('C5','1'), ('C3','1'), ('J2','5')],
}
PLANE_NET = 'GND'            # piano di massa su B.Cu

# larghezze piste (mm): potenza (fino a ~0,45 A a impulsi) piu' larghe
W_SIG = 0.25
NET_WIDTH = {'BUS_A': 0.6, 'BUS_B': 0.6, 'VBT': 0.6, 'LD': 0.6, 'JMP': 0.6}
# ordine di sbroglio: prima la potenza e il percorso analogico, poi il resto
# per alcuni net l'albero dei collegamenti e' scelto a mano (piste piu' ordinate):
# 3,3 V da J2 si divide in un ramo in alto (pull-up, disaccoppiamento) e uno in basso
CUSTOM_PAIRS = {
    'V33': [(('J2','2'), ('R19','1')), (('R19','1'), ('C4','1')), (('C4','1'), ('U1','8')),
            (('C4','1'), ('R6','1')),
            (('J2','2'), ('R17','2')), (('R17','2'), ('R16','2')), (('R16','2'), ('R9','2')),
            (('R9','2'), ('R11','1'))],
}
ROUTE_ORDER = ['BUS_A', 'BUS_B', 'VBT', 'LD', 'JMP', 'GATE', 'NA', 'Q2B', 'MID', 'VX', 'IN1P',
               'OUT1', 'STR', 'REF', 'OUT2', 'RX', 'IN1N', 'THR', 'TX', 'V33']

VIAS = []   # (x, y)  -> net assegnata con VIA_NETS
VIA_NETS = {}

ROUTES = []  # (net, layer, width, [punti...])

# helper: coordinate dei pad (riempite dopo il placement)
PADS = {}   # (ref, pad) -> dict(x,y,rot,w,h,sides,drill)

def P(ref, pad):
    d = PADS[(ref, pad)]
    return (round(d['x'], 4), round(d['y'], 4))

def wire(net, layer, pts, width=0.35):
    ROUTES.append((net, layer, width, [(round(x, 4), round(y, 4)) for (x, y) in pts]))

def via(net, x, y):
    VIAS.append((round(x, 4), round(y, 4)))
    VIA_NETS[(round(x, 4), round(y, 4))] = net

def net_of(ref, pad):
    for n, pads in NETS.items():
        if (ref, pad) in pads:
            return n
    return None

# ============================================================================
#  SBROGLIO AUTOMATICO (A* su griglia, 2 strati) + piano di massa su B.Cu
#  Le distanze sono calcolate su un raster fine (trasformata di distanza):
#  il risultato e' poi verificato in modo ESATTO da check_clearance() e
#  check_connectivity(), e in modo indipendente da verifica_gerber.py.
# ============================================================================
GRID = 0.1           # passo della griglia del router (mm)
FINE = 0.025         # risoluzione del raster delle distanze (mm)
CLR = 0.20           # isolamento minimo rame-rame (mm)
CLR_MARGIN = 0.04    # margine sulla quantizzazione della griglia
VIA_D, VIA_DRILL = 0.6, 0.3
PLANE_CLR = 0.30     # isolamento del piano di massa dal rame di altri net
PLANE_EDGE = 0.6     # distanza del piano dal bordo scheda
COST_B = 5.0         # le piste su B.Cu tagliano il piano: costano di piu'
COST_VIA = 20.0

def _raster_size():
    return int(math.ceil(BW / FINE)), int(math.ceil(BH / FINE))

def _px(x, y):
    return (x / FINE, (BH - y) / FINE)

def _copper_items(layer, skip_net=None):
    """forme di rame su un layer: ('poly', pts) / ('circle', x, y, d) / ('seg', a, b, w)"""
    items = []
    for (ref, pad), d in PADS.items():
        if not (d['typ'] == 'thru_hole' or layer in d['sides']):
            continue
        n = net_of(ref, pad)
        if skip_net is not None and n == skip_net:
            continue
        if d['shape'] == 'circle':
            items.append(('circle', d['x'], d['y'], d['w']))
        else:
            items.append(('poly', rect_points(d['x'], d['y'], d['w'], d['h'], d['rot'])))
    for (vx, vy) in VIAS:
        if skip_net is not None and VIA_NETS[(vx, vy)] == skip_net:
            continue
        items.append(('circle', vx, vy, VIA_D))
    for (net, l, wd, pts) in ROUTES:
        if l != layer or (skip_net is not None and net == skip_net):
            continue
        for i in range(len(pts) - 1):
            items.append(('seg', pts[i], pts[i + 1], wd))
    return items

def _draw_items(items, grow=0.0):
    from PIL import Image, ImageDraw
    W, H = _raster_size()
    img = Image.new('1', (W, H), 0)
    dr = ImageDraw.Draw(img)
    for it in items:
        if it[0] == 'poly':
            pts = it[1]
            if grow > 0:
                cx = sum(p[0] for p in pts) / 4.0; cy = sum(p[1] for p in pts) / 4.0
                # rettangolo allargato di 'grow' su ogni lato
                ex = []
                for (x, y) in pts:
                    dx, dy = x - cx, y - cy
                    L = math.hypot(dx, dy) or 1.0
                    ex.append((x + dx / L * grow * 1.4143, y + dy / L * grow * 1.4143))
                pts = ex
            dr.polygon([_px(x, y) for (x, y) in pts], fill=1)
        elif it[0] == 'circle':
            _, x, y, dd = it
            r = (dd / 2.0 + grow) / FINE
            cx, cy = _px(x, y)
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
        else:
            _, a, b, wd = it
            r = (wd / 2.0 + grow) / FINE
            pa, pb = _px(*a), _px(*b)
            dr.line([pa, pb], fill=1, width=max(1, int(round(2 * r))))
            for (cx, cy) in (pa, pb):
                dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
    import numpy as np
    return np.array(img, dtype=bool)

def _dist_field(mask):
    """distanza (mm) di ogni pixel dal rame della maschera"""
    import numpy as np
    from scipy import ndimage
    if not mask.any():
        return np.full(mask.shape, 1e3)
    return ndimage.distance_transform_edt(~mask) * FINE

_BOARD_INSIDE = None
def _board_inside_dist():
    """distanza (mm) di ogni pixel dal contorno scheda (0 fuori)"""
    global _BOARD_INSIDE
    if _BOARD_INSIDE is None:
        import numpy as np
        from scipy import ndimage
        from PIL import Image, ImageDraw
        W, H = _raster_size()
        img = Image.new('1', (W, H), 0)
        ImageDraw.Draw(img).polygon([_px(x, y) for (x, y) in outline_polygon(16)], fill=1)
        m = np.array(img, dtype=bool)
        _BOARD_INSIDE = ndimage.distance_transform_edt(m) * FINE
    return _BOARD_INSIDE

def _sample(field, x, y):
    W, H = _raster_size()
    i = int(x / FINE); j = int((BH - y) / FINE)
    if i < 0 or j < 0 or i >= W or j >= H:
        return -1.0
    return field[j, i]

def _seg_clear(field, a, b, need, inside_need):
    """True se il segmento a-b resta a distanza >= need dal rame (campionato ogni 0,02 mm)"""
    import numpy as np
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    n = max(2, int(L / 0.02) + 1)
    t = np.linspace(0.0, 1.0, n)
    xs = a[0] + (b[0] - a[0]) * t; ys = a[1] + (b[1] - a[1]) * t
    W, H = _raster_size()
    ii = np.clip((xs / FINE).astype(int), 0, W - 1); jj = np.clip(((BH - ys) / FINE).astype(int), 0, H - 1)
    return bool((field[jj, ii] >= need).all() and (_board_inside_dist()[jj, ii] >= inside_need).all())

class _NetFields:
    """campi di distanza dal rame degli ALTRI net (per il net in sbroglio)"""
    def __init__(self, net):
        self.net = net
        self.F = _dist_field(_draw_items(_copper_items('F.Cu', skip_net=net)))
        self.B = _dist_field(_draw_items(_copper_items('B.Cu', skip_net=net)))
        self.SMD = _smd_field()                  # niente vie nei pad SMD (nemmeno del proprio net)

_SMD_FIELD = None
def _smd_field():
    global _SMD_FIELD
    if _SMD_FIELD is None:
        items = [('poly', rect_points(d['x'], d['y'], d['w'], d['h'], d['rot']))
                 for (ref, pad), d in PADS.items() if d['typ'] == 'smd']
        _SMD_FIELD = _dist_field(_draw_items(items))
    return _SMD_FIELD

def _grid_masks(fields, w):
    import numpy as np
    NX, NY = int(BW / GRID), int(BH / GRID)
    xs = (np.arange(NX) + 0.5) * GRID; ys = (np.arange(NY) + 0.5) * GRID
    W, H = _raster_size()
    ii = np.clip((xs / FINE).astype(int), 0, W - 1)
    jj = np.clip(((BH - ys) / FINE).astype(int), 0, H - 1)
    inside = _board_inside_dist()[np.ix_(jj, ii)]
    need = CLR + w / 2.0 + CLR_MARGIN
    freeF = (fields.F[np.ix_(jj, ii)] >= need) & (inside >= 0.3 + w / 2.0 + 0.1)
    freeB = (fields.B[np.ix_(jj, ii)] >= need) & (inside >= 0.3 + w / 2.0 + 0.1)
    vneed = CLR + VIA_D / 2.0 + CLR_MARGIN
    freeV = ((fields.F[np.ix_(jj, ii)] >= vneed) & (fields.B[np.ix_(jj, ii)] >= vneed) &
             (fields.SMD[np.ix_(jj, ii)] >= 0.15 + VIA_D / 2.0) & (inside >= 0.3 + VIA_D / 2.0 + 0.1))
    return NX, NY, freeF, freeB, freeV   # indici [iy, ix]

# direzioni a passi di 45° (indice 0..7): le piste escono solo a 0/45/90°
DIRS8 = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
BEND45 = 3.0         # costo di una curva a 45° (in passi di griglia): poche curve = piste ordinate
BEND90 = 9.0         # una curva a 90° costa piu' di due a 45° -> angoli smussati
BOX_MARGIN = 60      # ricerca limitata al rettangolo start-goal + 6 mm (poi su tutta la scheda)

def _astar(NX, NY, freeF, freeB, freeV, starts, goals, box=None):
    """A* su griglia con stato = (cella, layer, direzione): penalizza le curve,
    vieta le inversioni (> 90°), passa di layer solo con una via."""
    import heapq
    fF = freeF.ravel().tolist(); fB = freeB.ravel().tolist(); fV = freeV.ravel().tolist()
    goal = set(goals)
    gx = sum(g[0] for g in goals) / float(len(goals)); gy = sum(g[1] for g in goals) / float(len(goals))
    i0, i1, j0, j1 = box if box else (0, NX - 1, 0, NY - 1)
    def h(i, j):
        dx = abs(i - gx); dy = abs(j - gy)
        return (dx + dy) - 0.5858 * min(dx, dy)
    bendc = (0.0, BEND45, BEND90)
    best = {}; came = {}; heap = []
    for (i, j, l) in starts:
        k = (i, j, l, 8); best[k] = 0.0; came[k] = None
        heapq.heappush(heap, (h(i, j), 0.0, i, j, l, 8))
    while heap:
        f, g, i, j, l, d = heapq.heappop(heap)
        k = (i, j, l, d)
        if g > best.get(k, 1e18) + 1e-9:
            continue
        if (i, j, l) in goal:
            path = [k]
            while came[path[-1]] is not None:
                path.append(came[path[-1]])
            return [(pi, pj, pl) for (pi, pj, pl, pd) in path[::-1]]
        free = fF if l == 0 else fB
        cl = 1.0 if l == 0 else COST_B
        for nd in range(8):
            if d != 8:
                diff = abs(nd - d); diff = min(diff, 8 - diff)
                if diff > 2:
                    continue
                bend = bendc[diff]
            else:
                bend = 0.0
            di, dj = DIRS8[nd]
            ni, nj = i + di, j + dj
            if ni < i0 or nj < j0 or ni > i1 or nj > j1:
                continue
            if not (free[nj * NX + ni] or (ni, nj, l) in goal):
                continue
            if di and dj and not (free[j * NX + ni] and free[nj * NX + i]):
                continue          # niente tagli d'angolo
            ng = g + (1.4142 if (di and dj) else 1.0) * cl + bend
            nk = (ni, nj, l, nd)
            if ng < best.get(nk, 1e18):
                best[nk] = ng; came[nk] = k
                heapq.heappush(heap, (ng + h(ni, nj), ng, ni, nj, l, nd))
        if fV[j * NX + i]:
            nk = (i, j, 1 - l, 8)
            ng = g + COST_VIA
            if ng < best.get(nk, 1e18):
                best[nk] = ng; came[nk] = k
                heapq.heappush(heap, (ng + h(i, j), ng, i, j, 1 - l, 8))
    return None

def _pad_cells(ref, pad, NX, NY):
    d = PADS[(ref, pad)]
    i = min(NX - 1, max(0, int(d['x'] / GRID))); j = min(NY - 1, max(0, int(d['y'] / GRID)))
    layers = [0, 1] if d['typ'] == 'thru_hole' else [0]
    return [(i, j, l) for l in layers], (d['x'], d['y'])

def _simplify(pts, field, need):
    """unisce i punti allineati e smussa a 45° gli angoli retti (se lo spazio e' libero)"""
    if len(pts) <= 2:
        return pts
    red = [pts[0]]
    for k in range(1, len(pts) - 1):
        a, b, c = red[-1], pts[k], pts[k + 1]
        if abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) > 1e-9:
            red.append(b)
    red.append(pts[-1])
    out = [red[0]]
    for k in range(1, len(red) - 1):
        a, p, c = out[-1], red[k], red[k + 1]
        u = (p[0] - a[0], p[1] - a[1]); v = (c[0] - p[0], c[1] - p[1])
        lu = math.hypot(*u); lv = math.hypot(*v)
        if lu > 0.15 and lv > 0.15 and abs(u[0] * v[0] + u[1] * v[1]) < 1e-6 * lu * lv:
            done = False
            for cm in (1.0, 0.7, 0.5, 0.3):
                cc = min(cm, 0.45 * lu, 0.45 * lv)
                p1 = (p[0] - u[0] / lu * cc, p[1] - u[1] / lu * cc)
                p2 = (p[0] + v[0] / lv * cc, p[1] + v[1] / lv * cc)
                if _seg_clear(field, p1, p2, need, 0.3 + (need - CLR)):
                    out += [p1, p2]; done = True
                    break
            if done:
                continue
        out.append(p)
    out.append(red[-1])
    return out

def _route_connection(net, fields, masks, a, b, w):
    NX, NY, freeF, freeB, freeV = masks
    starts, pa = _pad_cells(a[0], a[1], NX, NY)
    goals, pb = _pad_cells(b[0], b[1], NX, NY)
    ia, ja = starts[0][0], starts[0][1]; ib, jb = goals[0][0], goals[0][1]
    box = (max(0, min(ia, ib) - BOX_MARGIN), min(NX - 1, max(ia, ib) + BOX_MARGIN),
           max(0, min(ja, jb) - BOX_MARGIN), min(NY - 1, max(ja, jb) + BOX_MARGIN))
    path = _astar(NX, NY, freeF, freeB, freeV, starts, goals, box)
    if path is None:
        path = _astar(NX, NY, freeF, freeB, freeV, starts, goals)
    if path is None:
        return False
    # spezza per layer; i cambi di layer sono vie
    runs = []; cur = [path[0]]
    for k in path[1:]:
        if k[2] != cur[-1][2]:
            runs.append(cur); cur = [k]
        else:
            cur.append(k)
    runs.append(cur)
    need = CLR + w / 2.0 + 0.01
    # elimina i "salti" inutili: via -> tratto corto sull'altro layer -> via.
    # Se il tratto diretto sul layer di partenza e' libero, resta su quel layer.
    def _run_pts(run):
        return [((i + 0.5) * GRID, (j + 0.5) * GRID) for (i, j, l) in run]
    changed = True
    while changed:
        changed = False
        for k in range(1, len(runs) - 1):
            mid = runs[k]
            L = sum(math.hypot(mid[n + 1][0] - mid[n][0], mid[n + 1][1] - mid[n][1]) for n in range(len(mid) - 1)) * GRID
            if L > 1.2:
                continue
            outer = runs[k - 1][-1][2]
            a = _run_pts(runs[k - 1])[-1]; b = _run_pts(runs[k + 1])[0]
            fld = fields.F if outer == 0 else fields.B
            dxa, dya = abs(b[0] - a[0]), abs(b[1] - a[1])
            octo = dxa < 1e-6 or dya < 1e-6 or abs(dxa - dya) < 1e-6
            if octo and _seg_clear(fld, a, b, need, 0.3 + w / 2.0):
                runs[k - 1:k + 2] = [runs[k - 1] + runs[k + 1]]
                changed = True
                break
    for r_i, run in enumerate(runs):
        pts = [((i + 0.5) * GRID, (j + 0.5) * GRID) for (i, j, l) in run]
        # il centro del pad si raggiunge con un tratto cortissimo DENTRO il pad:
        # cosi' la pista vera resta esattamente a 0/45/90°
        if r_i == 0 and math.hypot(pts[0][0] - pa[0], pts[0][1] - pa[1]) > 1e-6:
            pts = [pa] + pts
        if r_i == len(runs) - 1 and math.hypot(pts[-1][0] - pb[0], pts[-1][1] - pb[1]) > 1e-6:
            pts = pts + [pb]
        layer = 'F.Cu' if run[0][2] == 0 else 'B.Cu'
        fld = fields.F if layer == 'F.Cu' else fields.B
        pts = _simplify(pts, fld, need)
        if len(pts) >= 2 and math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]) > 1e-6:
            wire(net, layer, pts, w)
        if r_i < len(runs) - 1:
            vx, vy = pts[-1]
            via(net, vx, vy)                      # la run successiva parte dallo stesso punto
    return True

def _mst_pairs(pads):
    """coppie da collegare (albero di copertura minimo sui centri dei pad)"""
    pts = [P(r, p) for (r, p) in pads]
    done = [0]; pairs = []
    while len(done) < len(pads):
        best = None
        for i in done:
            for j in range(len(pads)):
                if j in done:
                    continue
                d = math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])
                if best is None or d < best[0]:
                    best = (d, i, j)
        done.append(best[2]); pairs.append((pads[best[1]], pads[best[2]]))
    return pairs

GND_HEAVY = {('D3', '2'), ('D4', '2'), ('Q1', '2')}

def _gnd_via_drops():
    """ogni pad SMD di massa: breve pista su F.Cu fino a una via verso il piano (B.Cu)"""
    errs = []
    fields = _NetFields(PLANE_NET)
    for (ref, pad) in NETS[PLANE_NET]:
        d = PADS[(ref, pad)]
        if d['typ'] == 'thru_hole':
            continue                                  # i THT toccano gia' il piano
        # direzione "verso l'esterno" del componente: prima scelta
        cx = sum(PADS[k]['x'] for k in PADS if k[0] == ref) / len([k for k in PADS if k[0] == ref])
        cy = sum(PADS[k]['y'] for k in PADS if k[0] == ref) / len([k for k in PADS if k[0] == ref])
        out = math.atan2(d['y'] - cy, d['x'] - cx) if (abs(d['x'] - cx) + abs(d['y'] - cy)) > 1e-6 else 0.0
        w = 0.6 if (ref, pad) in GND_HEAVY else 0.4
        best = None
        half = max(d['w'], d['h']) / 2.0
        for k in range(24):
            ang = out + math.radians(15 * ((k + 1) // 2) * (1 if k % 2 else -1))
            for rr in [half + 0.35 + 0.1 * s for s in range(16)]:
                vx = d['x'] + rr * math.cos(ang); vy = d['y'] + rr * math.sin(ang)
                vneed = CLR + VIA_D / 2.0 + CLR_MARGIN
                if _sample(fields.F, vx, vy) < vneed or _sample(fields.B, vx, vy) < vneed:
                    continue
                if _sample(fields.SMD, vx, vy) < 0.15 + VIA_D / 2.0:
                    continue
                if _sample(_board_inside_dist(), vx, vy) < 0.3 + VIA_D / 2.0 + 0.1:
                    continue
                if not _seg_clear(fields.F, (d['x'], d['y']), (vx, vy), CLR + w / 2.0 + 0.01, 0.4 + w / 2.0):
                    continue
                if any(math.hypot(vx - ox, vy - oy) < 0.9 for (ox, oy) in VIAS):
                    continue                          # fori troppo vicini
                cost = rr + 0.15 * abs(((ang - out + math.pi) % (2 * math.pi)) - math.pi)
                if best is None or cost < best[0]:
                    best = (cost, vx, vy)
                break
        if best is None:
            errs.append('GND: nessuna via possibile per %s.%s' % (ref, pad))
            continue
        _, vx, vy = best
        wire(PLANE_NET, 'F.Cu', [(d['x'], d['y']), (vx, vy)], w)
        via(PLANE_NET, vx, vy)
    return errs

def _block_vias_near_holes(freeV):
    """niente vie a meno di 0,9 mm da un'altra via (qualunque net) o vicino ai fori THT"""
    import numpy as np
    NY, NX = freeV.shape
    holes = [(vx, vy, 0.9) for (vx, vy) in VIAS]
    holes += [(d['x'], d['y'], (VIA_DRILL + d['drill']) / 2.0 + 0.55) for d in PADS.values() if d['drill']]
    for (hx, hy, r) in holes:
        i0, i1 = max(0, int((hx - r) / GRID) - 1), min(NX, int((hx + r) / GRID) + 2)
        j0, j1 = max(0, int((hy - r) / GRID) - 1), min(NY, int((hy + r) / GRID) + 2)
        for j in range(j0, j1):
            for i in range(i0, i1):
                if math.hypot((i + 0.5) * GRID - hx, (j + 0.5) * GRID - hy) < r:
                    freeV[j, i] = False

def autoroute():
    errs = _gnd_via_drops()
    for net in ROUTE_ORDER:
        pads = NETS[net]
        w = NET_WIDTH.get(net, W_SIG)
        fields = _NetFields(net)
        masks = _grid_masks(fields, w)
        pairs = CUSTOM_PAIRS.get(net) or _mst_pairs(pads)
        assert set(p for ab in pairs for p in ab) == set(pads), 'CUSTOM_PAIRS %s incompleto' % net
        connected = [pairs[0][0]]
        for (a, b) in pairs:
            _block_vias_near_holes(masks[4])
            ok = _route_connection(net, fields, masks, a, b, w)
            if not ok:
                # alternativa: collega b a un altro pad gia' collegato (dal piu' vicino)
                pb = P(*b)
                for c in sorted(connected, key=lambda k: math.hypot(P(*k)[0] - pb[0], P(*k)[1] - pb[1])):
                    if c == a:
                        continue
                    _block_vias_near_holes(masks[4])
                    if _route_connection(net, fields, masks, c, b, w):
                        ok = True
                        break
            if not ok:
                errs.append('SBROGLIO: %s non collegato tra %s.%s e %s.%s' % (net, a[0], a[1], b[0], b[1]))
            connected.append(b)
    return errs

# ============================================================================
#  PLACEMENT + offset
# ============================================================================
def place():
    for (ref, t, x, y, rot) in PLACE:
        fp = load_fp(PART_FP[t])
        for p in fp['pads']:
            gx, gy = rot_pt(p['x'], p['y'], rot)
            PADS[(ref, p['num'])] = dict(
                x=x + gx, y=y + gy, rot=(p['rot'] + rot) % 360,
                w=p['w'], h=p['h'], shape=p['shape'], typ=p['typ'],
                drill=p['drill'], sides=p['sides'], ref=ref, fp=t)

# ============================================================================
#  CHECKS
# ============================================================================
def net_pads(net):
    return [(r, p) for (r, p) in NETS[net]]

def check_connectivity():
    # grafo su "punti notevoli" — due passate: prima crea tutti i POI, poi unisce
    nodes = {}
    def nid(x, y, l):
        k = (round(x, 3), round(y, 3), l)
        if k not in nodes: nodes[k] = len(nodes)
        return nodes[k]
    parent = {}
    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb: parent[ra] = rb

    # PASS 1 — crea i POI
    for (ref, pad), d in PADS.items():
        if d['typ'] == 'thru_hole':
            nid(d['x'], d['y'], 'F'); nid(d['x'], d['y'], 'B')
        elif 'F.Cu' in d['sides']:
            nid(d['x'], d['y'], 'F')
        elif 'B.Cu' in d['sides']:
            nid(d['x'], d['y'], 'B')
    for (vx, vy) in VIAS:
        nid(vx, vy, 'F'); nid(vx, vy, 'B')
    for (net, layer, wdt, pts) in ROUTES:
        l = 'F' if layer == 'F.Cu' else 'B'
        for (x, y) in pts:
            nid(x, y, l)

    # PASS 2 — unioni
    for (ref, pad), d in PADS.items():
        if d['typ'] == 'thru_hole':
            union(nid(d['x'], d['y'], 'F'), nid(d['x'], d['y'], 'B'))
    for (vx, vy) in VIAS:
        union(nid(vx, vy, 'F'), nid(vx, vy, 'B'))
    # piano di massa su B.Cu: unisce vie e pad THT del suo net (che il piano sia
    # davvero continuo lo verifica check_plane() sul raster e verifica_gerber.py)
    plane_nodes = [nid(vx, vy, 'B') for (vx, vy) in VIAS if VIA_NETS[(vx, vy)] == PLANE_NET]
    plane_nodes += [nid(PADS[k]['x'], PADS[k]['y'], 'B') for k in NETS[PLANE_NET]
                    if PADS[k]['typ'] == 'thru_hole']
    for n in plane_nodes[1:]:
        union(plane_nodes[0], n)
    for (net, layer, wdt, pts) in ROUTES:
        l = 'F' if layer == 'F.Cu' else 'B'
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            on = []
            for (x, y, nl) in list(nodes.keys()):
                if nl != l: continue
                d = seg_seg_dist(a, b, (x, y), (x, y))
                if d < 0.01:
                    on.append(((x - a[0]) ** 2 + (y - a[1]) ** 2, x, y))
            on.sort()
            prev = nid(a[0], a[1], l)
            for (_, x, y) in on:
                cur = nid(x, y, l); union(prev, cur); prev = cur
            union(prev, nid(b[0], b[1], l))

    # verifica
    errors = []
    for net, pads in NETS.items():
        roots = set(); missing = []
        for (ref, pad) in pads:
            d = PADS[(ref, pad)]
            l = 'F' if ('F.Cu' in d['sides'] or d['typ'] == 'thru_hole') else 'B'
            key = (round(d['x'], 3), round(d['y'], 3), l)
            if key not in nodes:
                missing.append((ref, pad)); continue
            roots.add(find(nodes[key]))
        if missing:
            errors.append('NET %s: pad non raggiunti dai fili: %s' % (net, missing))
        elif len(roots) > 1:
            errors.append('NET %s: gruppo disconnesso (%d gruppi) - pad %s' % (net, len(roots), pads))
    return errors

def rect_points(cx, cy, w, h, rot):
    pts = []
    for (dx, dy) in [(-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)]:
        gx, gy = rot_pt(dx, dy, rot)
        pts.append((cx + gx, cy + gy))
    return pts

def seg_pad_dist(a, b, d):
    """distanza esatta segmento-pad (i pad 'circle' sono cerchi, non quadrati)"""
    if d.get('shape') == 'circle':
        return max(0.0, seg_seg_dist(a, b, (d['x'], d['y']), (d['x'], d['y'])) - d['w'] / 2.0)
    return seg_rect_dist(a, b, d['x'], d['y'], d['w'], d['h'], d['rot'])

def seg_rect_dist(a, b, cx, cy, w, h, rot):
    c, s = math.cos(math.radians(-rot)), math.sin(math.radians(-rot))
    def tr(p):
        dx, dy = p[0]-cx, p[1]-cy
        return (dx*c - dy*s, dx*s + dy*c)
    a2, b2 = tr(a), tr(b)
    hw, hh = w/2, h/2
    # dentro?
    def inside(p): return -hw <= p[0] <= hw and -hh <= p[1] <= hh
    if inside(a2) or inside(b2): return 0.0
    rect = [(-hw,-hh),(hw,-hh),(hw,hh),(-hw,hh)]
    d = 1e9
    for i in range(4):
        d = min(d, seg_seg_dist(a2, b2, rect[i], rect[(i+1)%4]))
    return d

def check_clearance(min_seg=0.2, min_pad=0.15):
    errors = []
    # segmenti vs segmenti (stessa faccia, net diversi)
    seglist = []
    for (net, layer, wdt, pts) in ROUTES:
        for i in range(len(pts)-1):
            seglist.append((net, layer, pts[i], pts[i+1], wdt))
    for i in range(len(seglist)):
        for j in range(i+1, len(seglist)):
            n1,l1,p1,p2,w1 = seglist[i]
            n2,l2,p3,p4,w2 = seglist[j]
            if n1 == n2 or l1 != l2: continue
            d = seg_seg_dist(p1,p2,p3,p4) - (w1/2 + w2/2)
            if d < min_seg:
                errors.append('CLEAR seg-seg %s/%s %.3fmm @ (%.1f,%.1f)-(%.1f,%.1f) vs (%.1f,%.1f)-(%.1f,%.1f)'
                              % (n1,n2,d,p1[0],p1[1],p2[0],p2[1],p3[0],p3[1],p4[0],p4[1]))
    # segmenti vs pad (net diverso, faccia comune)
    for (net, layer, wdt, pts) in ROUTES:
        for i in range(len(pts)-1):
            a, b = pts[i], pts[i+1]
            for (ref, pad), d in PADS.items():
                if (ref, pad) in [(r,p) for (r,p) in NETS.get(net, [])]: continue
                faccia = 'F.Cu' if d['typ'] != 'thru_hole' else 'BOTH'
                if layer not in d['sides'] and d['typ'] != 'thru_hole': continue
                if d['typ'] == 'thru_hole' and layer not in ('F.Cu','B.Cu'): continue
                dd = seg_pad_dist(a, b, d) - wdt/2
                if dd < min_pad:
                    errors.append('CLEAR seg-pad %s vs %s.%s %.3fmm' % (net, ref, pad, dd))
    # pad vs pad (net diverso, faccia comune)
    pad_items = list(PADS.items())
    for i in range(len(pad_items)):
        (r1,p1), d1 = pad_items[i]
        for j in range(i+1, len(pad_items)):
            (r2,p2), d2 = pad_items[j]
            n1 = [n for n, pads in NETS.items() if (r1,p1) in pads]
            n2 = [n for n, pads in NETS.items() if (r2,p2) in pads]
            n1 = n1[0] if n1 else '?' ; n2 = n2[0] if n2 else '?'
            if n1 == n2: continue
            f1 = set(s for s in d1['sides'] if s in ('F.Cu','B.Cu'))
            f2 = set(s for s in d2['sides'] if s in ('F.Cu','B.Cu'))
            if d1['typ'] == 'thru_hole': f1 = {'F.Cu','B.Cu'}
            if d2['typ'] == 'thru_hole': f2 = {'F.Cu','B.Cu'}
            if not (f1 & f2): continue
            if d1.get('shape') == 'circle' or d2.get('shape') == 'circle':
                c, o = (d1, d2) if d1.get('shape') == 'circle' else (d2, d1)
                dd = seg_pad_dist((c['x'], c['y']), (c['x'], c['y']), o) - c['w'] / 2.0
                if dd < 0.12:
                    errors.append('CLEAR pad-pad %s(%s.%s) vs %s(%s.%s) %.3fmm' % (n1,r1,p1,n2,r2,p2,dd))
                continue
            # distanza approssimata: vertici di uno verso l'altro (rect-rect)
            dd = min(seg_rect_dist(rect_points(d1['x'],d1['y'],d1['w'],d1['h'],d1['rot'])[k],
                                   rect_points(d1['x'],d1['y'],d1['w'],d1['h'],d1['rot'])[(k+1)%4],
                                   d2['x'],d2['y'],d2['w'],d2['h'],d2['rot']) for k in range(4))
            dd = min(dd, min(seg_rect_dist(rect_points(d2['x'],d2['y'],d2['w'],d2['h'],d2['rot'])[k],
                                   rect_points(d2['x'],d2['y'],d2['w'],d2['h'],d2['rot'])[(k+1)%4],
                                   d1['x'],d1['y'],d1['w'],d1['h'],d1['rot']) for k in range(4)))
            if dd < 0.12:
                errors.append('CLEAR pad-pad %s(%s.%s) vs %s(%s.%s) %.3fmm' % (n1,r1,p1,n2,r2,p2,dd))
    # vie: via-seg, via-pad, via-via
    for (vx, vy) in VIAS:
        vnet = VIA_NETS[(vx, vy)]
        for (net, layer, wdt, pts) in ROUTES:
            if net == vnet: continue
            for i in range(len(pts) - 1):
                d = seg_seg_dist((vx, vy), (vx, vy), pts[i], pts[i + 1]) - (0.3 + wdt / 2)
                if d < 0.15:
                    errors.append('CLEAR via-seg %.3f @ (%.1f,%.1f) %s/%s' % (d, vx, vy, vnet, net))
        for (ref, pad), d in PADS.items():
            if (ref, pad) in [(r, p) for (r, p) in NETS.get(vnet, [])]: continue
            dd = seg_pad_dist((vx, vy), (vx, vy), d) - 0.3
            if dd < 0.15:
                errors.append('CLEAR via-pad %.3f @ (%.1f,%.1f) %s vs %s.%s' % (dd, vx, vy, vnet, ref, pad))
    for i in range(len(VIAS)):
        for j in range(i + 1, len(VIAS)):
            d = math.hypot(VIAS[i][0] - VIAS[j][0], VIAS[i][1] - VIAS[j][1]) - 0.6
            if VIA_NETS[VIAS[i]] == VIA_NETS[VIAS[j]]:
                # stesso net: i FORI devono restare separati (bordo-bordo >= 0,5 mm)
                if d + 0.6 - VIA_DRILL < 0.5:
                    errors.append('FORI via troppo vicini (%s) %.3f mm @ %s/%s' %
                                  (VIA_NETS[VIAS[i]], d + 0.6 - VIA_DRILL, VIAS[i], VIAS[j]))
                continue
            if d < 0.2:
                errors.append('CLEAR via-via %.3f @ %s/%s' % (d, VIAS[i], VIAS[j]))
    # fori: via vs fori dei THT (distanza bordo-bordo >= 0,5 mm)
    for (vx, vy) in VIAS:
        for (ref, pad), d in PADS.items():
            if d['drill']:
                gap = math.hypot(vx - d['x'], vy - d['y']) - (VIA_DRILL + d['drill']) / 2.0
                if gap < 0.5:
                    errors.append('FORI via %s troppo vicina al foro di %s.%s (%.3f mm)' % ((vx, vy), ref, pad, gap))
    # bordo
    for (net, layer, wdt, pts) in ROUTES:
        for (x, y) in pts:
            if not (MARGIN <= x <= BW-MARGIN and MARGIN <= y <= BH-MARGIN):
                errors.append('BORDO %s punto (%.1f,%.1f) fuori margine' % (net, x, y))
    for (vx, vy) in VIAS:
        if not (MARGIN <= vx <= BW-MARGIN and MARGIN <= vy <= BH-MARGIN):
            errors.append('BORDO via (%.1f,%.1f) fuori margine' % (vx, vy))
    return errors

# ============================================================================
#  GERBER WRITER
# ============================================================================
class Gerber:
    def __init__(self, fname, function, file_function=''):
        self.f = open(os.path.join(OUT_DIR, fname), 'w')
        self.ap = {}
        self.next_d = 10
        self.f.write('G04 SCS-FE1 %s*\n' % function)
        if file_function:
            self.f.write('%%TF.FileFunction,%s*%%\n' % file_function)
        self.f.write('%TF.Part,Single*%\n%TF.FilePolarity,Positive*%\n')
        self.f.write('%FSLAX46Y46*%\n%MOMM*%\n%LPD*%\n')
        self.f.write('G01*\n')
    def _c(self, v):
        return str(int(round(v * 1e6)))
    def ap_circle(self, d):
        key = ('C', round(d,3))
        if key not in self.ap:
            self.ap[key] = self.next_d; self.f.write('%%ADD%dC,%.6f*%%\n' % (self.next_d, d)); self.next_d += 1
        return self.ap[key]
    def ap_rect(self, w, h):
        key = ('R', round(w,3), round(h,3))
        if key not in self.ap:
            self.ap[key] = self.next_d; self.f.write('%%ADD%dR,%.6fX%.6f*%%\n' % (self.next_d, w, h)); self.next_d += 1
        return self.ap[key]
    def ap_obround(self, w, h):
        key = ('O', round(w,3), round(h,3))
        if key not in self.ap:
            self.ap[key] = self.next_d; self.f.write('%%ADD%dO,%.6fX%.6f*%%\n' % (self.next_d, w, h)); self.next_d += 1
        return self.ap[key]
    def flash(self, dcode, x, y):
        self.f.write('D%d*\nX%sY%sD03*\n' % (dcode, self._c(x), self._c(y)))
    def line(self, dcode, x1, y1, x2, y2):
        self.f.write('D%d*\nX%sY%sD02*\nX%sY%sD01*\n' % (dcode, self._c(x1), self._c(y1), self._c(x2), self._c(y2)))
    def region(self, pts):
        self.f.write('G36*\nX%sY%sD02*\n' % (self._c(pts[0][0]), self._c(pts[0][1])))
        for (x, y) in pts[1:]:
            self.f.write('X%sY%sD01*\n' % (self._c(x), self._c(y)))
        self.f.write('X%sY%sD01*\nG37*\n' % (self._c(pts[0][0]), self._c(pts[0][1])))
    def arc(self, dcode, x1, y1, x2, y2, cx, cy):
        # direzione: sceglie sempre l'arco MINORE (quello del contorno reale).
        # Con G03 (antiorario) un angolo arrotondato diventerebbe un arco da 270°
        # e il profilo della scheda risulterebbe geometricamente sbagliato.
        a1 = math.atan2(y1 - cy, x1 - cx)
        a2 = math.atan2(y2 - cy, x2 - cx)
        sweep_ccw = (a2 - a1) % (2 * math.pi)
        if sweep_ccw <= math.pi:
            g03 = True          # senso antiorario = arco minore
        else:
            g03 = False         # senso orario = arco minore
        self.f.write('G75*\nD%d*\nX%sY%sD02*\nG%02dX%sY%sI%sJ%sD01*\nG01*\n' % (
            dcode, self._c(x1), self._c(y1), 3 if g03 else 2, self._c(x2), self._c(y2),
            self._c(cx - x1), self._c(cy - y1)))
    def close(self):
        self.f.write('M02*\n'); self.f.close()

def plane_outline():
    """contorno del piano di massa: profilo scheda rientrato di PLANE_EDGE"""
    r = CORNER_R; e = PLANE_EDGE; pts = []
    for (cx, cy, a1, a2) in ((BW - r, r, -90, 0), (BW - r, BH - r, 0, 90),
                             (r, BH - r, 90, 180), (r, r, 180, 270)):
        for k in range(9):
            a = math.radians(a1 + (a2 - a1) * k / 8.0)
            pts.append((cx + (r - e) * math.cos(a), cy + (r - e) * math.sin(a)))
    return pts

def write_plane(g):
    """piano di massa su B.Cu: area piena (LPD), poi si "scava" (LPC) l'isolamento
    attorno al rame degli altri net; i pad THT di massa hanno 4 razze (thermal)."""
    g.f.write('%LPD*%\n')
    g.region(plane_outline())
    # thermal dei THT di massa: anello scavato + 4 razze da 0,5 mm (prima degli
    # isolamenti degli altri net, cosi' una pista vicina taglia la razza e non la tocca)
    gnd_tht = [d for (ref, pad), d in PADS.items()
               if d['typ'] == 'thru_hole' and net_of(ref, pad) == PLANE_NET]
    g.f.write('%LPC*%\n')
    for d in gnd_tht:
        g.flash(g.ap_circle(max(d['w'], d['h']) + 2 * PLANE_CLR), d['x'], d['y'])
    g.f.write('%LPD*%\n')
    for d in gnd_tht:
        rr = max(d['w'], d['h']) / 2.0 + PLANE_CLR + 0.15
        dcode = g.ap_circle(0.5)
        for (dx, dy) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            g.line(dcode, d['x'], d['y'], d['x'] + dx * rr, d['y'] + dy * rr)
    g.f.write('%LPC*%\n')
    for (ref, pad), d in PADS.items():
        if d['typ'] != 'thru_hole' or net_of(ref, pad) == PLANE_NET:
            continue
        size = max(d['w'], d['h'])
        if d['shape'] == 'circle':
            g.flash(g.ap_circle(size + 2 * PLANE_CLR), d['x'], d['y'])
        else:
            g.flash(g.ap_rect(d['w'] + 2 * PLANE_CLR, d['h'] + 2 * PLANE_CLR), d['x'], d['y'])
    for (vx, vy) in VIAS:
        if VIA_NETS[(vx, vy)] != PLANE_NET:
            g.flash(g.ap_circle(VIA_D + 2 * PLANE_CLR), vx, vy)
    for (net, l, wd, pts) in ROUTES:
        if l != 'B.Cu' or net == PLANE_NET:
            continue
        dcode = g.ap_circle(wd + 2 * PLANE_CLR)
        for i in range(len(pts) - 1):
            g.line(dcode, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
    g.f.write('%LPD*%\n')

def write_copper(layer):
    ff = 'Copper,L1,Top' if layer == 'F.Cu' else 'Copper,L2,Bot'
    g = Gerber('scs-fe1-%s.gbr' % ('F_Cu' if layer == 'F.Cu' else 'B_Cu'), layer, ff)
    if layer == 'B.Cu':
        write_plane(g)
    # pads
    for (ref, pad), d in PADS.items():
        if layer not in d['sides'] and d['typ'] != 'thru_hole': continue
        rot = d['rot'] % 360
        w, h = d['w'], d['h']
        if int(rot) % 180 == 90: w, h = h, w
        if d['shape'] in ('circle',):
            g.flash(g.ap_circle(w), d['x'], d['y'])
        elif abs(rot % 90) < 0.01:
            g.flash(g.ap_rect(w, h), d['x'], d['y'])
        else:
            g.region(rect_points(d['x'], d['y'], d['w'], d['h'], d['rot']))
    # vias (pad 0.6)
    for (vx, vy) in VIAS:
        g.flash(g.ap_circle(0.6), vx, vy)
    # routes
    for (net, l, wd, pts) in ROUTES:
        if l != layer: continue
        dcode = g.ap_circle(wd)
        for i in range(len(pts)-1):
            g.line(dcode, pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1])
    g.close()

def write_mask(layer, fname):
    ff = 'Soldermask,Top' if layer == 'F.Cu' else 'Soldermask,Bot'
    g = Gerber(fname, 'solder mask ' + layer, ff)
    for (ref, pad), d in PADS.items():
        if layer not in d['sides'] and d['typ'] != 'thru_hole': continue
        rot = d['rot'] % 360
        w, h = d['w'] + 0.1, d['h'] + 0.1
        if int(rot) % 180 == 90: w, h = h, w
        if d['shape'] == 'circle':
            g.flash(g.ap_circle(w), d['x'], d['y'])
        elif abs(rot % 90) < 0.01:
            g.flash(g.ap_rect(w, h), d['x'], d['y'])
        else:
            g.region(rect_points(d['x'], d['y'], w, h, d['rot']))
    g.close()

def write_paste():
    g = Gerber('scs-fe1-F_Paste.gbr', 'paste top', 'Paste,Top')
    for (ref, pad), d in PADS.items():
        if d['typ'] != 'smd' or 'F.Cu' not in d['sides']: continue
        rot = d['rot'] % 360
        w, h = d['w'], d['h']
        if int(rot) % 180 == 90: w, h = h, w
        if d['shape'] == 'circle':
            g.flash(g.ap_circle(w), d['x'], d['y'])
        elif abs(rot % 90) < 0.01:
            g.flash(g.ap_rect(w, h), d['x'], d['y'])
        else:
            g.region(rect_points(d['x'], d['y'], d['w'], d['h'], d['rot']))
    g.close()

def write_edge():
    g = Gerber('scs-fe1-Edge_Cuts.gbr', 'outline', 'Profile,NP')
    d = g.ap_circle(0.15)
    r = CORNER_R
    # bordi dritti
    g.line(d, r, 0, BW-r, 0)
    g.line(d, BW, r, BW, BH-r)
    g.line(d, BW-r, BH, r, BH)
    g.line(d, 0, BH-r, 0, r)
    # angoli (arco minore: il verso lo calcola arc())
    g.arc(d, r, 0, 0, r, r, r)
    g.arc(d, BW, r, BW-r, 0, BW-r, r)
    g.arc(d, BW-r, BH, BW, BH-r, BW-r, BH-r)
    g.arc(d, 0, BH-r, r, BH, r, BH-r)
    g.close()

# ----------------------------------------------------------------------------
#  PROFILO SCHEDA: geometria reale + controlli
# ----------------------------------------------------------------------------
def outline_polygon(n=32):
    """poligono del contorno (rettangolo con angoli arrotondati), percorso in senso
    antiorario: arco basso-destra -> alto-destra -> alto-sinistra -> basso-sinistra,
    con i tratti rettilinei chiusi tra un arco e il successivo."""
    r = CORNER_R
    pts = []
    for (cx, cy, a1, a2) in ((BW-r, r, -90, 0),      # basso-destra: (BW-r,0) -> (BW,r)
                              (BW-r, BH-r, 0, 90),     # alto-destra:  (BW,BH-r) -> (BW-r,BH)
                              (r, BH-r, 90, 180),      # alto-sinistra: (r,BH) -> (0,BH-r)
                              (r, r, 180, 270)):       # basso-sinistra: (0,r) -> (r,0)
        for k in range(n+1):
            a = math.radians(a1 + (a2-a1)*k/n)
            pts.append((cx + r*math.cos(a), cy + r*math.sin(a)))
    return pts

def poly_area(pts):
    s = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[(i+1) % len(pts)]
        s += x1*y2 - x2*y1
    return abs(s) / 2.0

def dist_to_poly(p, poly):
    """distanza (positiva) dal punto al bordo del poligono"""
    best = 1e9
    for i in range(len(poly)):
        a = poly[i]; b = poly[(i+1) % len(poly)]
        best = min(best, seg_seg_dist(p, p, a, b))
    return best

def check_outline(min_copper_edge=0.30):
    """verifica che il rame stia dentro il contorno reale (non solo bbox)"""
    errs = []
    poly = outline_polygon()
    area = poly_area(poly)
    expected = BW*BH - (4 - math.pi)*CORNER_R**2
    if abs(area - expected) > 0.5:
        errs.append('PROFILO area %.1f mm2 (attesa %.1f) - geometria sbagliata' % (area, expected))
    # pad
    for (ref, pad), d in PADS.items():
        rad = math.hypot(d['w'], d['h']) / 2.0
        dd = dist_to_poly((d['x'], d['y']), poly) - rad
        if dd < min_copper_edge:
            errs.append('BORDO pad %s.%s a %.3f mm dal contorno (min %.2f)' % (ref, pad, dd, min_copper_edge))
    # piste (campionamento)
    for (net, layer, wdt, pts) in ROUTES:
        for i in range(len(pts)-1):
            a, b = pts[i], pts[i+1]
            L = math.hypot(b[0]-a[0], b[1]-a[1])
            n = max(2, int(L/0.25)+1)
            for k in range(n+1):
                t = k/float(n)
                p = (a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t)
                dd = dist_to_poly(p, poly) - wdt/2.0
                if dd < min_copper_edge:
                    errs.append('BORDO pista %s su %s a %.3f mm dal contorno (min %.2f) @ (%.2f,%.2f)'
                                % (net, layer, dd, min_copper_edge, p[0], p[1]))
                    break
    # vie
    for (vx, vy) in VIAS:
        dd = dist_to_poly((vx, vy), poly) - 0.3
        if dd < min_copper_edge:
            errs.append('BORDO via a %.3f mm dal contorno (min %.2f) @ (%.2f,%.2f)' % (dd, min_copper_edge, vx, vy))
    return errs

def self_test_edge():
    """rilettura del Edge_Cuts generato: conta gli archi, verifica il verso e l'area"""
    errs = []
    path = os.path.join(OUT_DIR, 'scs-fe1-Edge_Cuts.gbr')
    if not os.path.exists(path):
        return ['SELFTEST: Edge_Cuts non generato']
    txt = open(path).read()
    n_ccw = txt.count('G03'); n_cw = txt.count('G02')
    if n_ccw + n_cw != 4:
        errs.append('SELFTEST: attesi 4 archi, trovati %d (G02=%d G03=%d)' % (n_ccw+n_cw, n_cw, n_ccw))
    # ricostruisci il poligono dal file
    prims = []   # (start, end, punti campionati)
    cur = None
    toks = txt.replace('*', '\n').split('\n')
    import re as _re
    for t in toks:
        t = t.strip()
        if not t:
            continue
        m = _re.match(r'^G0([23])X(-?\d+)Y(-?\d+)I(-?\d+)J(-?\d+)D01$', t)
        if m and cur is not None:
            dir_ccw = (m.group(1) == '3')
            x2 = int(m.group(2))/1e6; y2 = int(m.group(3))/1e6
            ii = int(m.group(4))/1e6; jj = int(m.group(5))/1e6
            cx = cur[0]+ii; cy = cur[1]+jj
            r = math.hypot(cur[0]-cx, cur[1]-cy)
            a1 = math.atan2(cur[1]-cy, cur[0]-cx)
            a2 = math.atan2(y2-cy, x2-cx)
            sweep = (a2-a1) % (2*math.pi)
            if not dir_ccw:
                sweep = 2*math.pi - sweep
            n = 24
            pts = []
            for k in range(n+1):
                a = a1 + (sweep if dir_ccw else -sweep)*k/float(n)
                pts.append((cx + r*math.cos(a), cy + r*math.sin(a)))
            prims.append((cur, (x2, y2), pts))
            cur = (x2, y2)
            continue
        m2 = _re.match(r'^X(-?\d+)Y(-?\d+)D0([12])$', t)
        if m2:
            x = int(m2.group(1))/1e6; y = int(m2.group(2))/1e6
            if m2.group(3) == '1' and cur is not None:
                prims.append((cur, (x, y), [cur, (x, y)]))
            cur = (x, y)
    # ricostruisci il contorno chiuso concatenando le primitive per estremi
    poly = []
    if prims:
        chain = [prims.pop(0)]
        guard = 0
        while prims and guard < 50:
            guard += 1
            end = chain[-1][1]
            for i, p in enumerate(prims):
                if math.hypot(end[0]-p[0][0], end[1]-p[0][1]) < 1e-6:
                    chain.append(prims.pop(i)); break
                if math.hypot(end[0]-p[1][0], end[1]-p[1][1]) < 1e-6:
                    # il tratto e' al contrario: lo percorro al rovescio
                    chain.append((p[1], p[0], list(reversed(p[2]))))
                    prims.pop(i); break
            else:
                break
        for c in chain:
            poly.extend(c[2][:-1])   # evita duplicati tra primitive adiacenti
        if len(prims) > 0:
            errs.append('SELFTEST: il profilo non si chiude (%d tratti non collegati)' % len(prims))
    if len(poly) < 8:
        errs.append('SELFTEST: poligono del profilo incompleto (%d punti)' % len(poly))
    else:
        area = poly_area(poly)
        expected = BW*BH - (4 - math.pi)*CORNER_R**2
        if abs(area - expected) > 0.5:
            errs.append('SELFTEST: area del profilo letta %.1f mm2 (attesa %.1f) - archi nel verso sbagliato?' % (area, expected))
    return errs

# ----------------------------------------------------------------------------
#  FONT (mini vettoriale) per serigrafia
# ----------------------------------------------------------------------------
FONT = {
 # cifre squadrate (tipo display): leggibili anche a 0,8 mm
 # cifre con curve spezzate: a 0,8 mm le cifre "a segmenti" (soprattutto 3,
 # 4 e 8) sembravano lettere specchiate (3 -> Ʒ, 4 -> H, 8 -> B).
 '0': [(1,0),(0,1),(0,5),(1,6),(3,6),(4,5),(4,1),(3,0),(1,0)],
 '1': [(1,5),(2,6),(2,0),(1,0),(3,0)],     # (nella v2 era capovolto e sembrava una "I")
 '2': [(0,6),(4,6),(4,3),(0,3),(0,0),(4,0)],
 '3': [(0,5),(1,6),(3,6),(4,5),(4,4),(3,3),(1,3),(3,3),(4,2),(4,1),(3,0),(1,0),(0,1)],
 '4': [(3,0),(3,6),(0,2),(4,2)],
 '5': [(4,6),(0,6),(0,3),(3,3),(4,2),(4,1),(3,0),(1,0),(0,1)],
 '6': [(4,5),(3,6),(1,6),(0,5),(0,1),(1,0),(3,0),(4,1),(4,2),(3,3),(0,3)],
 '7': [(0,6),(4,6),(1,0)],
 '8': [(1,6),(3,6),(4,5),(4,4),(3,3),(1,3),(0,4),(0,5),(1,6),
       (1,3),(3,3),(4,2),(4,1),(3,0),(1,0),(0,1),(0,2),(1,3)],
 '9': [(0,1),(1,0),(3,0),(4,1),(4,5),(3,6),(1,6),(0,5),(0,4),(1,3),(4,3)],
 'A': [(0,0,2,6),(2,6,4,0),(1,2,3,2)],
 'B': [(0,0,0,6),(0,6,3,6),(3,6,4,5),(4,5,4,4),(4,4,3,3),(3,3,0,3),(3,3,4,2),(4,2,4,1),(4,1,3,0),(3,0,0,0)],
 'C': [(4,5,2,6),(2,6,0,4),(0,4,0,2),(0,2,2,0),(2,0,4,1)],
 'D': [(0,0,0,6),(0,6,3,6),(3,6,4,4),(4,4,4,2),(4,2,3,0),(3,0,0,0)],
 'E': [(4,6,0,6),(0,6,0,0),(0,0,4,0),(0,3,3,3)],
 'F': [(4,6,0,6),(0,6,0,0),(0,3,3,3)],
 'G': [(4,5,2,6),(2,6,0,4),(0,4,0,2),(0,2,2,0),(2,0,4,1),(4,1,4,3),(4,3,2,3)],
 'J': [(4,6,4,2),(4,2,2,0),(2,0,0,2)],
 'N': [(0,0,0,6),(0,6,4,0),(4,0,4,6)],
 'P': [(0,0,0,6),(0,6,3,6),(3,6,4,5),(4,5,4,4),(4,4,3,3),(3,3,0,3)],
 'Q': [(2,0,0,2),(0,2,0,4),(0,4,2,6),(2,6,4,4),(4,4,4,2),(4,2,2,0),(2,4,4,0)],
 'R': [(0,0,0,6),(0,6,3,6),(3,6,4,5),(4,5,4,4),(4,4,3,3),(3,3,0,3),(2,3,4,0)],
 'S': [(4,5,2,6),(2,6,0,5),(0,5,0,4),(0,4,2,3),(2,3,4,2),(4,2,4,1),(4,1,2,0),(2,0,0,1)],
 'T': [(0,6,4,6),(2,6,2,0)],
 'U': [(0,6,0,0),(0,0,4,0),(4,0,4,6)],
 'V': [(0,6,2,0),(2,0,4,6)],
 'X': [(0,0,4,6),(0,6,4,0)],
 '-': [(0,3,4,3)],
 # v3: lettere mancanti (nella v2 "THR" usciva come "T R")
 'H': [(0,0,0,6),(4,0,4,6),(0,3,4,3)],
 'I': [(1,0,3,0),(2,0,2,6),(1,6,3,6)],
 'K': [(0,0,0,6),(4,6,0,2),(1,3,4,0)],
 'L': [(0,6,0,0),(0,0,4,0)],
 'M': [(0,0,0,6),(0,6,2,3),(2,3,4,6),(4,6,4,0)],
 'O': [(0,0,4,0),(4,0,4,6),(4,6,0,6),(0,6,0,0)],
 'W': [(0,6,1,0),(1,0,2,3),(2,3,3,0),(3,0,4,6)],
 'Y': [(0,6,2,3),(4,6,2,3),(2,3,2,0)],
 'Z': [(0,6,4,6),(4,6,0,0),(0,0,4,0)],
 '+': [(0,3,4,3),(2,1,2,5)],
 '.': [(2,0,2,0.7)],
 '/': [(0,0,4,6)],
}

def text_strokes(text, x, y, size=0.9, rot=0):
    # strokes in mm, origine al centro-basso del testo
    out = []
    w = 5 * size          # larghezza carattere (4 unita' + 1 spazio)
    total = len(text) * w
    sx = x - total / 2
    for ch in text:
        if ch in FONT:
            strokes = FONT[ch]
            if strokes and len(strokes[0]) == 2:
                # polilinea di punti (cifre nuove): disegna i segmenti consecutivi
                pts = [(sx + px * size, y + py * size) for (px, py) in strokes]
                pairs = list(zip(pts, pts[1:]))
            else:
                # segmenti indipendenti (lettere): (x1,y1,x2,y2)
                pairs = [((sx + x1 * size, y + y1 * size), (sx + x2 * size, y + y2 * size))
                         for (x1, y1, x2, y2) in strokes]
            for a, b in pairs:
                ta = rot_pt(a[0] - x, a[1] - y, rot)
                tb = rot_pt(b[0] - x, b[1] - y, rot)
                out.append((x + ta[0], y + ta[1], x + tb[0], y + tb[1]))
        sx += w
    return out

# etichette fisse: (testo, x, y-base, rotazione, altezza)
J2_LABELS = ['THR', '3V3', 'RX', 'TX', 'GND']     # dall'alto in basso, come i pin di J2
def fixed_labels():
    lab = [('SCS-FE1 V3', 12.5, 29.6, 0, 1.2), ('BUS', 5.0, 23.2, 0, 1.0)]
    for k, t in enumerate(J2_LABELS):
        x, y = P('J2', str(k + 1))
        lab.append((t, x + 2.3, y - 0.4, 0, 0.8))
    x1, y1 = P('J3', '1'); x2, y2 = P('J3', '2')
    lab.append(('TX+', (x1 + x2) / 2.0, y1 + 1.55, 0, 0.8))
    return lab

def _text_box(txt, x, y, h):
    w = len(txt) * 5 * h / 6.0 - h / 6.0
    return (x - w / 2.0, y, x + w / 2.0, y + h)

def _boxes_overlap(a, b, m=0.0):
    return not (a[2] + m <= b[0] or b[2] + m <= a[0] or a[3] + m <= b[1] or b[3] + m <= a[1])

def _pad_box(d, grow=0.0):
    pts = rect_points(d['x'], d['y'], d['w'], d['h'], d['rot'])
    return (min(p[0] for p in pts) - grow, min(p[1] for p in pts) - grow,
            max(p[0] for p in pts) + grow, max(p[1] for p in pts) + grow)

def place_refdes(h=0.8):
    """sigle dei componenti: prima posizione libera tra sopra/sotto/destra/sinistra"""
    placed = [_text_box(t, x, y, hh) for (t, x, y, r, hh) in fixed_labels()]
    keep = [_pad_box(d, 0.15) for d in PADS.values()]
    keep += [(vx - 0.45, vy - 0.45, vx + 0.45, vy + 0.45) for (vx, vy) in VIAS]
    out, miss = [], []
    for (ref, t, x, y, rot) in PLACE:
        boxes = [_pad_box(PADS[k]) for k in PADS if k[0] == ref]
        bx0 = min(b[0] for b in boxes); by0 = min(b[1] for b in boxes)
        bx1 = max(b[2] for b in boxes); by1 = max(b[3] for b in boxes)
        tw = len(ref) * 5 * h / 6.0 - h / 6.0
        cands = []
        for gap in (0.25, 0.55, 0.9, 1.3):
            cands += [((bx0 + bx1) / 2, by1 + gap), ((bx0 + bx1) / 2, by0 - gap - h),
                      (bx1 + gap + tw / 2, (by0 + by1) / 2 - h / 2), (bx0 - gap - tw / 2, (by0 + by1) / 2 - h / 2),
                      (bx1 + gap + tw / 2, by1 + gap), (bx0 - gap - tw / 2, by1 + gap),
                      (bx1 + gap + tw / 2, by0 - gap - h), (bx0 - gap - tw / 2, by0 - gap - h)]
        for (cx, cy) in cands:
            box = _text_box(ref, cx, cy, h)
            if box[0] < 0.6 or box[1] < 0.6 or box[2] > BW - 0.6 or box[3] > BH - 0.6:
                continue
            if any(_boxes_overlap(box, k) for k in keep) or any(_boxes_overlap(box, k, 0.15) for k in placed):
                continue
            placed.append(box); out.append((ref, cx, cy, 0, h)); break
        else:
            miss.append(ref)
    return out, miss

SILK_LABELS = []     # riempita in main(): etichette fisse + sigle

def write_silk():
    g = Gerber('scs-fe1-F_SilkS.gbr', 'silkscreen top', 'Legend,Top')
    d = g.ap_circle(0.15)
    # silk dai footprint
    for (ref, t, x, y, rot) in PLACE:
        fp = load_fp(PART_FP[t])
        for item in fp['silk']:
            if item[0] == 'line':
                _, x1, y1, x2, y2, wd = item
                a = rot_pt(x1, y1, rot); b = rot_pt(x2, y2, rot)
                g.line(d, x+a[0], y+a[1], x+b[0], y+b[1])
            elif item[0] == 'circle':
                _, cx, cy, ex, ey, wd = item
                c = rot_pt(cx, cy, rot)
                # cerchio approssimato con 16 segmenti
                r = math.hypot(ex-cx, ey-cy)
                import math as _m
                prev = None
                for k in range(17):
                    ang = 2*_m.pi*k/16
                    p = rot_pt(cx + r*_m.cos(ang), cy + r*_m.sin(ang), rot)
                    if prev: g.line(d, x+prev[0], y+prev[1], x+p[0], y+p[1])
                    prev = p
    # etichette (altezza carattere ~0,8-1,2 mm: standard di fabbrica)
    for (txt, lx, ly, lrot, h) in SILK_LABELS:
        for (x1, y1, x2, y2) in text_strokes(txt, lx, ly, size=h / 6.0, rot=lrot):
            g.line(d, x1, y1, x2, y2)
    g.close()

# ----------------------------------------------------------------------------
#  DRILL (Excellon)
# ----------------------------------------------------------------------------
def write_drill():
    tools = {}
    for (ref, pad), d in PADS.items():
        if d['drill']:
            tools.setdefault(d['drill'], []).append((d['x'], d['y']))
    for (vx, vy) in VIAS:
        tools.setdefault(0.3, []).append((vx, vy))
    lines = ['M48',
             ';DRILL file {SCS-FE1}',
             ';FORMAT={-:-/ absolute / metric / decimal}',
             'FMAT,2',
             'METRIC']
    tmap = {}
    for i, dia in enumerate(sorted(tools), start=1):
        tmap[dia] = i
        lines.append('T%dC%.3f' % (i, dia))
    lines += ['%', 'G90', 'G05']
    for dia in sorted(tools):
        lines.append('T%d' % tmap[dia])
        for (x, y) in tools[dia]:
            lines.append('X%.3fY%.3f' % (x, y))
    lines.append('M30')
    open(os.path.join(OUT_DIR, 'scs-fe1.drl'), 'w').write('\n'.join(lines) + '\n')

# ----------------------------------------------------------------------------
#  BOM + CPL
# ----------------------------------------------------------------------------
BOM = [
    # commento, designatori, footprint, LCSC
    ('LM393DR2G',   'U1',             'SOIC-8',  'C7955', True),
    ('AO3422',      'Q1',             'SOT-23',  'C37130', True),   # AOS: Rds(on) <= 200 mOhm garantiti a Vgs = 2,5 V
    ('MMBT3904',    'Q2',             'SOT-23',  'C20526', True),
    ('M7',          'D1,D2,D3,D4',    'SMA',     'C95872', True),
    # D5 e D7 = BAT54WS. D7: clamp del gate a -0,3 V (con 1N4148 il gate scende a ~2,2 V).
    # D5: STR scende a ~0,4 V, ben sotto REF ~1,05 V (con 1N4148 ~0,8-1,0 V: margine nullo).
    ('BAT54WS',     'D5,D7',          'SOD-323', 'C168799', True),
    ('SMBJ30CA',    'D6',             'SMB',     'C78418', True),   # 48 V di clamp < 55 V dell'AO3422
    ('47k',         'R1,R2,R16',      '0603',    'C25819', True),
    ('100k',        'R4',             '0603',    'C25803', True),
    ('10k',         'R6,R9,R13,R14,R17,R19', '0603', 'C25804', True),
    ('4.7M',        'R7',             '0603',    'C23163', True),   # 4,7 M in stock (C123423 era esaurito); alternativa 10M C7250 basic
    ('100R',        'R8',             '0603',    'C22775', True),
    ('4.7k',        'R3,R10,R18',     '0603',    'C23162', True),
    ('2.2k',        'R11',            '0603',    'C4190', True),
    ('100R 1206',   'R12,R15',        '1206',    'C17901', True),
    ('470k',        'R20',            '0603',    'C23178', True),
    ('220k',        'R21',            '0603',    'C22961', True),
    ('100pF',       'C2,C3',          '0603',    'C14858', True),
    ('100nF',       'C4',             '0603',    'C14663', True),
    ('1uF 50V',     'C5',             '0603',    'C15849', True),   # basic, 50 V X5R (C26413 era extended)
    ('4.7nF',       'C6,C7',          '0603',    'C53987', True),
]

# Parti THT (through-hole). NON vanno nel BOM SMD: nel flusso SMT JLCPCB segnala
# "parti senza posizione" se trova righe non presenti nel CPL. Vanno invece nel file
# separato jlc_bom_tht.csv, usato per il servizio di montaggio THT ("hand soldering"):
# cosi' la scheda arriva COMPLETA e senza saldature.
THT_BOM = [
    # commento, designatori, footprint JLC, LCSC, quantita
    ('Terminal block 3.5mm 2P screw', 'J1', 'CONN-TH_P3.50_KF350-3.5-2P', 'C474892', 1),
    ('Pin header 1x5 P2.54mm vertical', 'J2', 'HDR-TH_5P-P2.54-V-M', 'C225480', 1),
    ('Pin header 1x2 P2.54mm vertical', 'J3', 'HDR-TH_P2.54-H-M_A2541WV-2P', 'C225477', 1),
]

def write_bom_cpl():
    # --- controllo coerenza BOM <-> CPL <-> THT (errore bloccante per JLCPCB) ---
    smd_refs = set(r for (r, t, x, y, rot) in PLACE if r not in THT_REFS)
    all_refs = set(r for (r, t, x, y, rot) in PLACE)
    tht_refs = set()
    for (comment, des, fp, lcsc, qty) in THT_BOM:
        for d in des.split(','):
            tht_refs.add(d.strip())
    bom_refs = set()
    for (comment, des, fp, lcsc, asm) in BOM:
        for d in des.split(','):
            bom_refs.add(d.strip())
    errs = []
    for d in sorted(bom_refs - smd_refs):
        errs.append('designator in BOM ma non nel CPL: %s' % d)
    for d in sorted(smd_refs - bom_refs):
        errs.append('designator nel CPL ma non in BOM: %s' % d)
    for d in sorted(tht_refs - all_refs):
        errs.append('designator THT non presente sulla PCB: %s' % d)
    if errs:
        print('=== ERRORE BOM/CPL ===')
        for e in errs:
            print('  ', e)
        raise SystemExit('BOM e CPL non coerenti: correggi la tabella BOM/PLACE.')

    # BOM (solo SMD: file da caricare nel flusso SMT)
    with open(os.path.join(HERE, 'jlc_bom.csv'), 'w', newline='') as f:
        f.write('Comment,Designator,Footprint,LCSC Part #\n')
        for (comment, des, fp, lcsc, asm) in BOM:
            f.write('"%s","%s","%s","%s"\n' % (comment, des, fp, lcsc))
    # BOM THT (servizio hand soldering: montaggio senza saldatore)
    with open(os.path.join(HERE, 'jlc_bom_tht.csv'), 'w', newline='') as f:
        f.write('Comment,Designator,Footprint,LCSC Part #,Quantity\n')
        for (comment, des, fp, lcsc, qty) in THT_BOM:
            f.write('"%s","%s","%s","%s","%d"\n' % (comment, des, fp, lcsc, qty))
    # CPL (solo SMD assemblati)
    with open(os.path.join(HERE, 'jlc_cpl.csv'), 'w', newline='') as f:
        f.write('Designator,Mid X,Mid Y,Layer,Rotation\n')
        for (ref, t, x, y, rot) in PLACE:
            if ref in THT_REFS: continue       # THT: vedi jlc_cpl_tht.csv
            rot_cpl = (int(rot) + CPL_ROT_FIX.get(t, 0)) % 360
            f.write('%s,%.4f,%.4f,Top,%d\n' % (ref, x, y, rot_cpl))
    # CPL THT (per il servizio hand soldering JLCPCB: centro reale + rotazione
    # verificata sul footprint JLC, NON l'origine del footprint KiCad)
    with open(os.path.join(HERE, 'jlc_cpl_tht.csv'), 'w', newline='') as f:
        f.write('Designator,Mid X,Mid Y,Layer,Rotation\n')
        for ref in THT_REFS:
            fpname, (cx, cy), rot = THT_CPL[ref]
            f.write('%s,%.4f,%.4f,Top,%d\n' % (ref, cx, cy, rot))
    # File "full": BOM+CPL con SMD e THT insieme, per un solo ordine PCBA
    # (JLCPCB gestisce SMD in reflow e THT a mano/onda nello stesso ordine).
    with open(os.path.join(HERE, 'jlc_bom_full.csv'), 'w', newline='') as f:
        f.write('Comment,Designator,Footprint,LCSC Part #\n')
        for (comment, des, fp, lcsc, asm) in BOM:
            f.write('"%s","%s","%s","%s"\n' % (comment, des, fp, lcsc))
        for (comment, des, fp, lcsc, qty) in THT_BOM:
            f.write('"%s","%s","%s","%s"\n' % (comment, des, fp, lcsc))
    with open(os.path.join(HERE, 'jlc_cpl_full.csv'), 'w', newline='') as f:
        f.write('Designator,Mid X,Mid Y,Layer,Rotation\n')
        for (ref, t, x, y, rot) in PLACE:
            if ref in THT_REFS: continue
            rot_cpl = (int(rot) + CPL_ROT_FIX.get(t, 0)) % 360
            f.write('%s,%.4f,%.4f,Top,%d\n' % (ref, x, y, rot_cpl))
        for ref in THT_REFS:
            fpname, (cx, cy), rot = THT_CPL[ref]
            f.write('%s,%.4f,%.4f,Top,%d\n' % (ref, cx, cy, rot))

def check_cpl_rotations(tol_deg=5.0):
    """Verifica che il componente montato da JLCPCB (footprint JLC ruotato come
    indicato nel CPL) cada esattamente sui pad del Gerber, per tutte le parti
    con polarita' (se il pin 1 finisce su un altro pad, il chip e' capovolto)."""
    errs = []
    for ref, (t, jlc_name) in CPL_CHECK.items():
        try:
            jlc = load_fp_jlc(jlc_name)
        except Exception as e:
            errs.append('CPL %s: footprint JLC non trovato (%s)' % (ref, e)); continue
        # rotazione del Gerber (dal PLACE) e rotazione del CPL per questa parte
        rot_place = 0
        for (r, tt, x, y, rot) in PLACE:
            if r == ref:
                rot_place = int(rot)
        rot_cpl = (rot_place + CPL_ROT_FIX.get(t, 0)) % 360
        # angoli dei pad rispetto al centro, nei due sistemi
        def angoli(fp, rot):
            cx = sum(p['x'] for p in fp['pads'])/len(fp['pads'])
            cy = sum(p['y'] for p in fp['pads'])/len(fp['pads'])
            out = {}
            for p in fp['pads']:
                dx, dy = p['x']-cx, p['y']-cy
                if abs(dx) < 1e-9 and abs(dy) < 1e-9: continue
                a = math.degrees(math.atan2(dy, dx)) + rot
                out[p['num']] = (a % 360, math.hypot(dx, dy))
            return out
        mio = angoli(load_fp(PART_FP[t]), rot_place)   # Gerber: footprint ruotato dal PLACE
        rif = angoli(jlc, rot_cpl)                      # JLC: footprint JLC ruotato come da CPL
        if set(mio.keys()) != set(rif.keys()):
            errs.append('CPL %s: set di pad diverso (mio %s, JLC %s)' % (ref, sorted(mio), sorted(rif))); continue
        for num in sorted(mio, key=lambda n: int(n)):
            a1, r1 = mio[num]; a2, r2 = rif[num]
            d = abs((a2-a1+180) % 360 - 180)
            if d > tol_deg:
                errs.append('CPL %s: pin %s NON coincide (mio %.0f deg, JLC %.0f deg, delta %.1f deg) '
                            '-> componente montato capovolto' % (ref, num, a1, a2, d))
    return errs

def check_tht_cpl(tol=0.02):
    """Verifica i connettori THT: il footprint JLC, messo al centro e ruotato
    come nel CPL, deve avere i fori esattamente sui pad del Gerber.
    Serve a non sbagliare pin 1 (J2: THR in alto) e a non spostare il
    connettore di mezzo corpo usando l'origine del footprint KiCad."""
    errs = []
    for ref, (fpname, (cx, cy), rot) in THT_CPL.items():
        try:
            jlc = load_fp_jlc(fpname)
        except Exception as e:
            errs.append('THT %s: footprint JLC non trovato (%s)' % (ref, e)); continue
        for p in jlc['pads']:
            gx, gy = rot_pt(p['x'], p['y'], rot)
            gx, gy = cx + gx, cy + gy
            key = (ref, p['num'])
            if key not in PADS:
                errs.append('THT %s: pad %s assente nel Gerber' % (ref, p['num'])); continue
            bx, by = PADS[key]['x'], PADS[key]['y']
            d = math.hypot(gx - bx, gy - by)
            if d > tol:
                errs.append('THT %s: pad %s a %.3f mm dal foro (CPL errato)' % (ref, p['num'], d))
    return errs

# ----------------------------------------------------------------------------
#  RENDER PNG
# ----------------------------------------------------------------------------
def render():
    from PIL import Image, ImageDraw
    S = 16  # px/mm
    for layer in ('F.Cu', 'B.Cu'):
        img = Image.new('RGB', (int(BW*S)+20, int(BH*S)+20), 'white')
        dr = ImageDraw.Draw(img)
        def XY(x, y):
            return (10 + x*S, 10 + (BH - y)*S)
        # outline reale (rettangolo con angoli arrotondati, come nel Edge.Cuts)
        poly = outline_polygon(24)
        dr.line([XY(px, py) for (px, py) in poly] + [XY(poly[0][0], poly[0][1])],
                fill=(200, 0, 0), width=2)
        # pads
        for (ref, pad), d in PADS.items():
            if layer not in d['sides'] and d['typ'] != 'thru_hole': continue
            pts = [XY(px, py) for (px, py) in rect_points(d['x'], d['y'], max(d['w'],0.2), max(d['h'],0.2), d['rot'])]
            if d['typ'] == 'thru_hole':
                dr.ellipse([XY(d['x']-d['w']/2, d['y']+d['h']/2), XY(d['x']+d['w']/2, d['y']-d['h']/2)], fill=(180,120,0))
            else:
                col = (185,185,185) if layer=='B.Cu' else (200,60,60)
                dr.polygon(pts, fill=col)
        # routes
        for (net, l, wd, pts) in ROUTES:
            if l != layer: continue
            for i in range(len(pts)-1):
                dr.line([XY(*pts[i]), XY(*pts[i+1])], fill=(0,120,0) if layer=='F.Cu' else (0,80,200), width=max(2,int(wd*S)))
        # vias
        for (vx, vy) in VIAS:
            dr.ellipse([XY(vx-0.4, vy+0.4), XY(vx+0.4, vy-0.4)], fill=(120,0,120))
        # silk (solo top)
        if layer == 'F.Cu':
            for (ref, t, x, y, rot) in PLACE:
                fp = load_fp(PART_FP[t])
                for item in fp['silk']:
                    if item[0] == 'line':
                        _, x1, y1, x2, y2, wd = item
                        a = rot_pt(x1, y1, rot); b = rot_pt(x2, y2, rot)
                        dr.line([XY(x+a[0], y+a[1]), XY(x+b[0], y+b[1])], fill=(0,0,0), width=1)
            for (txt, lx, ly, lrot, h) in SILK_LABELS:
                for (x1, y1, x2, y2) in text_strokes(txt, lx, ly, size=h / 6.0, rot=lrot):
                    dr.line([XY(x1, y1), XY(x2, y2)], fill=(120, 120, 120), width=1)
        # refdes al centro dei componenti (utile al check)
        for (ref, t, x, y, rot) in PLACE:
            dr.text(XY(x, y), ref, fill=(0,0,0), anchor='mm')
        img.save(os.path.join(HERE, 'preview_%s.png' % ('top' if layer=='F.Cu' else 'bottom')))

# ----------------------------------------------------------------------------
#  MAIN
# ----------------------------------------------------------------------------
def part_box(ref, rot_extra=0):
    """ingombro del componente: pad + serigrafia del footprint (corpo dei THT)"""
    t, x0, y0, rot = [(t, x, y, r) for (r_, t, x, y, r) in PLACE if r_ == ref][0]
    xs, ys = [], []
    for k, d in PADS.items():
        if k[0] == ref:
            b = _pad_box(d); xs += [b[0], b[2]]; ys += [b[1], b[3]]
    for item in load_fp(PART_FP[t])['silk']:
        if item[0] == 'line':
            for (px, py) in ((item[1], item[2]), (item[3], item[4])):
                gx, gy = rot_pt(px, py, rot); xs.append(x0 + gx); ys.append(y0 + gy)
    return (min(xs), min(ys), max(xs), max(ys))

def check_courtyard(margin=0.2):
    """nessun componente sovrapposto a un altro (ingombro pad + corpo)"""
    errs = []
    refs = [r for (r, t, x, y, rot) in PLACE]
    boxes = {r: part_box(r) for r in refs}
    for i in range(len(refs)):
        for j in range(i + 1, len(refs)):
            if _boxes_overlap(boxes[refs[i]], boxes[refs[j]], margin):
                errs.append('INGOMBRO %s si sovrappone a %s' % (refs[i], refs[j]))
    for r, b in boxes.items():
        if b[0] < 0 or b[1] < 0 or b[2] > BW or b[3] > BH:
            errs.append('INGOMBRO %s esce dal profilo scheda (%.2f,%.2f)-(%.2f,%.2f)' % ((r,) + b))
    return errs

def main():
    global SILK_LABELS
    os.makedirs(OUT_DIR, exist_ok=True)
    place()
    tutti = []
    def report(title, errs, ok):
        print('=== %s ===' % title)
        print('\n'.join('  ' + e for e in errs[:80]) if errs else 'OK: ' + ok)
        tutti.extend(errs)
    report('INGOMBRI (componenti sovrapposti)', check_courtyard(), 'nessuna sovrapposizione')
    report("ORIENTAMENTO CPL (piedino reale sul pad giusto, vista dall'alto)", check_cpl_rotations(),
           'tutte le parti polarizzate allineate con il Gerber')
    report("POSIZIONE CPL THT (centro e pin 1 dei connettori)", check_tht_cpl(),
           'J1/J2/J3 allineati ai fori del Gerber')
    report('SBROGLIO AUTOMATICO', autoroute(), 'tutte le connessioni sbrogliate')
    report('CONNETTIVITA', check_connectivity(), 'tutte le net connesse')
    report('CLEARANCE', check_clearance(), 'nessuna violazione')
    refd, miss = place_refdes()
    # J1: l'algoritmo lo mette dentro il corpo del morsetto (evita i pad, non
    # la serigrafia del footprint). Spostalo sopra il connettore, sotto "BUS".
    refd = [('J1', 5.0, 21.0, 0, 0.8) if r[0] == 'J1' else r for r in refd]
    SILK_LABELS = fixed_labels() + refd
    if miss:
        print('  (sigle non posizionate: %s)' % ', '.join(miss))
    write_copper('F.Cu'); write_copper('B.Cu')
    write_mask('F.Cu', 'scs-fe1-F_Mask.gbr')
    write_mask('B.Cu', 'scs-fe1-B_Mask.gbr')
    write_paste(); write_edge(); write_silk(); write_drill()
    report('PROFILO SCHEDA (rame dentro il contorno reale)', check_outline(), 'tutto il rame entro 0.30 mm dal contorno')
    write_bom_cpl(); render()
    zpath = os.path.join(HERE, 'SCS-FE1_jlcpcb_gerbers.zip')
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for fn in sorted(os.listdir(OUT_DIR)):
            z.write(os.path.join(OUT_DIR, fn), fn)
    report('SELFTEST Edge.Cuts (rilettura del file generato)', self_test_edge(),
           'profilo riletto dal file, 4 archi minori, area corretta')
    print('Vie: %d   Piste: %d segmenti' % (len(VIAS), sum(len(p) - 1 for (_, _, _, p) in ROUTES)))
    print('File generati in', OUT_DIR)
    print('Zip:', zpath)
    if tutti:
        print('\n*** %d ERRORI: NON ORDINARE questa scheda ***' % len(tutti))
        sys.exit(1)
    print('\nTutti i controlli del generatore superati. Esegui anche: python verifica_gerber.py')

if __name__ == '__main__':
    main()
