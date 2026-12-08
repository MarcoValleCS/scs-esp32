#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verifica_gerber.py — verifica INDIPENDENTE della scheda AMP504, fatta solo con i file che
arrivano a JLCPCB (Gerber, foratura, BOM, CPL).

Non usa la netlist di progetto.py / gen_amp.py: ricostruisce il rame dai Gerber (raster),
trova dove cade ogni piedino REALE dei componenti montati (posizione e rotazione del CPL +
geometria del footprint JLC come appare nell'anteprima EasyEDA, vista dall'alto) e confronta
il circuito risultante con lo schema scritto qui sotto PER FUNZIONE, pin per pin dai datasheet
(es. "TPA3118D2 pin 17 AVCC -> nodo AVCC", "PCM5102A pin 13 BCK -> XIAO D9").

Controlli: circuito (aperti / corti / pin sbagliati / pin NC isolati), isolamenti minimi
rame-rame per layer, distanza dal bordo, anelli dei fori, distanza tra fori, piano di massa,
isole di rame flottanti, pasta e maschera. Produce verifica_top.png / verifica_bottom.png.

Uso:  python verifica_gerber.py      (esce con codice 1 se trova errori)
"""
import os, re, sys, math, csv
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
GDIR = os.path.join(HERE, 'gerber')
PFX = 'amp504'
RES = 0.02          # mm per pixel
PAD = 1.0           # margine attorno alla scheda nel raster (mm)

# ---------------------------------------------------------------------------
#  SCHEMA ATTESO (per funzione) — scritto dai datasheet, indipendente dal generatore
# ---------------------------------------------------------------------------
# componenti a 2 terminali non polarizzati: (net, net) in qualsiasi ordine
TWO = {
    # ingresso 24 V e buck AP63205
    'F1': ('VRAW', 'VF'),                       # PTC tra morsetto +24 V e diodo serie
    'C2': ('VIN', 'GND'), 'C3': ('BST', 'SW'), 'L1': ('SW', 'V5'),
    'C4': ('V5', 'GND'), 'C5': ('V5', 'GND'),
    # LDO 3,3 V del DAC
    'R1': ('V5', 'V5F'), 'C7': ('V5F', 'GND'), 'C8': ('V33A', 'GND'),
    # PCM5102A
    'C15': ('V33A', 'GND'), 'C16': ('LDOO', 'GND'), 'R5': ('XSMT', 'GND'),
    'C9': ('V33A', 'GND'), 'C10': ('V33A', 'GND'), 'C11': ('CAPP', 'CAPM'), 'C12': ('VNEG', 'GND'),
    'C13': ('V33A', 'GND'), 'C14': ('V33A', 'GND'),
    # filtro d'uscita del DAC e somma L+R
    'R6': ('OUTL', 'NL'), 'R7': ('OUTR', 'NR'), 'C17': ('NL', 'GND'), 'C18': ('NR', 'GND'),
    'R8': ('NL', 'NSUM'), 'R9': ('NR', 'NSUM'), 'R10': ('NSUM', 'GND'),
    # ingresso e controlli del TPA3118D2
    'C19': ('NSUM', 'LINP'), 'C20': ('LINN', 'NREF'), 'R11': ('NREF', 'GND'),
    'C21': ('RIN', 'GND'), 'C24': ('GVDD', 'GND'), 'R19': ('GAIN', 'GND'),
    'R13': ('SDZ', 'GND'), 'R15': ('MUTE', 'GND'),
    'R20': ('VIN', 'AVCC'), 'C25': ('AVCC', 'GND'), 'C26': ('AVCC', 'GND'),
    'C27': ('VIN', 'GND'), 'C28': ('VIN', 'GND'), 'C29': ('VIN', 'GND'),
    'C30': ('VIN', 'GND'), 'C31': ('VIN', 'GND'),
    # bootstrap e filtro LC d'uscita
    'C32': ('BSNL', 'OUTNL'), 'C33': ('OUTPL', 'BSPL'), 'C34': ('BSNR', 'OUTNR'), 'C35': ('OUTPR', 'BSPR'),
    'L2': ('OUTPL', 'SPKP'), 'L3': ('OUTNL', 'SPKN'), 'C36': ('SPKP', 'GND'), 'C37': ('SPKN', 'GND'),
}
# mezza distanza tra i terminali, per footprint della BOM
HALF = {'0402': 0.48, '0603': 0.8, '0805': 0.95, '1206': 1.46, '1812': 2.15,
        'SMD 4x4': 1.5, 'SMD 6x6': 2.25}

# footprint JLC polarizzati come appaiono nell'anteprima EasyEDA (vista dall'alto, rotazione 0)
def rows(n, pitch, row_y):
    """pin 1 in basso a sinistra, 1..n/2 in basso verso destra, poi in alto verso sinistra"""
    half = n // 2; x0 = (half - 1) * pitch / 2.0; d = {}
    for k in range(half):
        d[str(k + 1)] = (-x0 + k * pitch, -row_y)
        d[str(half + k + 1)] = (x0 - k * pitch, row_y)
    return d
JLC_PKG = {
    'TSOT-23-6': rows(6, 0.95, 1.15),
    'TSSOP-20': rows(20, 0.65, 2.86),
    'HTSSOP-32': rows(32, 0.65, 3.75),
    'SOT-23': {'1': (0.95, -0.95), '2': (0.95, 0.95), '3': (-0.95, 0.0)},   # XC6206 su JLC
    'SMA': {'1': (-2.0, 0.0), '2': (2.0, 0.0)},                             # pad 1 = catodo a sinistra
    'SMB': {'1': (-2.15, 0.0), '2': (2.15, 0.0)},
    'SOD-123': {'1': (-1.65, 0.0), '2': (1.65, 0.0)},
    'D6.3x7.7': {'1': (-2.7, 0.0), '2': (2.7, 0.0)},                        # pad 1 = + a sinistra
}
# componenti polarizzati: piedino -> net (dal datasheet; None = non collegato, deve restare isolato)
POLAR = {
    'U1': {'1': 'V5', '2': 'VIN', '3': 'VIN', '4': 'GND', '5': 'SW', '6': 'BST'},       # AP63205: FB EN VIN GND SW BST
    'U2': {'1': 'GND', '2': 'V33A', '3': 'V5F'},                                       # XC6206: VSS VOUT VIN
    'U3': {'1': 'V33A', '2': 'CAPP', '3': 'GND', '4': 'CAPM', '5': 'VNEG',             # PCM5102A
           '6': 'OUTL', '7': 'OUTR', '8': 'V33A', '9': 'GND', '10': 'GND',            # 10 DEMP = off
           '11': 'GND', '12': 'GND', '13': 'BCK', '14': 'DIN', '15': 'LRCK',          # 11 FLT, 12 SCK a GND
           '16': 'GND', '17': 'XSMT', '18': 'LDOO', '19': 'GND', '20': 'V33A'},       # 16 FMT = I2S
    'U4': {'1': 'GND', '2': 'SDZ', '3': 'FAULTZ', '4': 'RIN', '5': 'RIN',             # TPA3118D2 (MODSEL=GND: BD)
           '6': 'GVDD', '7': 'GVDD', '8': 'GAIN', '9': 'GND', '10': 'LINP',           # 6 PLIMIT = GVDD: niente limite
           '11': 'LINN', '12': 'MUTE', '13': 'GND', '14': 'GND', '15': 'GND',         # AM2..AM0 a GND
           '16': None, '17': 'AVCC', '18': 'VIN', '19': 'VIN', '20': 'BSNL',          # 16 SYNC aperto
           '21': 'OUTNL', '22': 'GND', '23': 'OUTPL', '24': 'BSPL', '25': 'GND',
           '26': 'BSNR', '27': 'OUTNR', '28': 'GND', '29': 'OUTPR', '30': 'BSPR',
           '31': 'VIN', '32': 'VIN', 'EP': 'GND'},
    'D1': {'1': 'VIN', '2': 'VF'},          # SS34 serie: K verso il circuito, A dal PTC
    'D2': {'1': 'VIN', '2': 'GND'},         # SMBJ24A: K su VIN
    'D3': {'1': 'V5X', '2': 'V5'},          # B5819W: K verso il 5V della XIAO
    'C1': {'1': 'VIN', '2': 'GND'},         # polimerico 100 uF: + su VIN
}
# connettori THT (dai fori): pin 1 = foro piu' in basso
J1_PINS = ['VRAW', 'GND']            # morsetto alimentazione: 1 = +24 V, 2 = GND
J2_PINS = ['SPKN', 'SPKP']           # morsetto diffusore: 1 = SPK-, 2 = SPK+
# XIAO ESP32-S3 su pin header: 1..7 a sinistra dall'alto (D0..D6), 8..14 a destra dal basso
XIAO_PINS = {1: None, 2: None, 3: 'XSMT', 4: 'LRCK', 5: 'MUTE', 6: None, 7: None,
             8: 'SDZ', 9: 'FAULTZ', 10: 'BCK', 11: 'DIN', 12: None, 13: 'GND', 14: 'V5X'}

# ---------------------------------------------------------------------------
#  lettura Gerber (il sottoinsieme RS-274X usato dal generatore)
# ---------------------------------------------------------------------------
def read_gerber(path):
    txt = open(path).read()
    ap, cur_ap, pol = {}, None, 'D'
    x = y = 0.0
    prims = []           # (pol, kind, data)
    region = None
    scale = 1e6
    for blk in re.findall(r'%[^%]*%|[^%*]+\*', txt.replace('\n', '')):
        b = blk.strip('%').strip('*').strip()
        if not b:
            continue
        m = re.match(r'^ADD(\d+)([CRO]),([\d.]+)(?:X([\d.]+))?', b)
        if m:
            ap[int(m.group(1))] = (m.group(2), float(m.group(3)), float(m.group(4) or m.group(3)))
            continue
        if b.startswith('LPD'): pol = 'D'; continue
        if b.startswith('LPC'): pol = 'C'; continue
        if b.startswith('FS') or b.startswith('MO') or b.startswith('TF') or b.startswith('G04'):
            continue
        if b == 'G36': region = []; continue
        if b == 'G37':
            prims.append((pol, 'region', region)); region = None; continue
        m = re.match(r'^D(\d+)$', b)
        if m and int(m.group(1)) >= 10:
            cur_ap = int(m.group(1)); continue
        m = re.match(r'^(?:G0?1)?X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])$', b)
        if m:
            nx, ny = int(m.group(1)) / scale, int(m.group(2)) / scale
            op = m.group(5)
            if region is not None:
                region.append((nx, ny))
            elif op == '3':
                prims.append((pol, 'flash', (ap[cur_ap], nx, ny)))
            elif op == '1':
                prims.append((pol, 'line', (ap[cur_ap], x, y, nx, ny)))
            x, y = nx, ny
            continue
    return prims

def read_drill(path):
    tools, holes, cur = {}, [], None
    for line in open(path):
        line = line.strip()
        m = re.match(r'^T(\d+)C([\d.]+)$', line)
        if m: tools[int(m.group(1))] = float(m.group(2)); continue
        m = re.match(r'^T(\d+)$', line)
        if m: cur = int(m.group(1)); continue
        m = re.match(r'^X(-?[\d.]+)Y(-?[\d.]+)$', line)
        if m: holes.append((float(m.group(1)), float(m.group(2)), tools[cur]))
    return holes

def edge_polygon(path):
    """profilo scheda dal file Edge_Cuts (rette + archi G02/G03)"""
    txt = open(path).read().replace('\n', '')
    segs, x, y, mode = [], 0.0, 0.0, 1
    for blk in re.findall(r'[^%*]+\*', txt):
        b = blk.strip('*')
        if b in ('G01',): mode = 1; continue
        m = re.match(r'^G0([23])X(-?\d+)Y(-?\d+)I(-?\d+)J(-?\d+)D01$', b)
        if m:
            nx, ny = int(m.group(2)) / 1e6, int(m.group(3)) / 1e6
            cx, cy = x + int(m.group(4)) / 1e6, y + int(m.group(5)) / 1e6
            r = math.hypot(x - cx, y - cy)
            a1 = math.atan2(y - cy, x - cx); a2 = math.atan2(ny - cy, nx - cx)
            sw = (a2 - a1) % (2 * math.pi)
            if m.group(1) == '2': sw = sw - 2 * math.pi
            pts = [(cx + r * math.cos(a1 + sw * k / 16.0), cy + r * math.sin(a1 + sw * k / 16.0)) for k in range(17)]
            segs.append(pts); x, y = nx, ny; continue
        m = re.match(r'^X(-?\d+)Y(-?\d+)D0([12])$', b)
        if m:
            nx, ny = int(m.group(1)) / 1e6, int(m.group(2)) / 1e6
            if m.group(3) == '1': segs.append([(x, y), (nx, ny)])
            x, y = nx, ny
    # concatena
    chain = segs.pop(0)
    while segs:
        end = chain[-1]
        for i, s in enumerate(segs):
            if math.hypot(s[0][0] - end[0], s[0][1] - end[1]) < 1e-4:
                chain += s[1:]; segs.pop(i); break
            if math.hypot(s[-1][0] - end[0], s[-1][1] - end[1]) < 1e-4:
                chain += list(reversed(s))[1:]; segs.pop(i); break
        else:
            raise SystemExit('Edge_Cuts: profilo non chiuso')
    return chain

# ---------------------------------------------------------------------------
#  raster
# ---------------------------------------------------------------------------
class Raster:
    def __init__(self, bw, bh):
        self.bw, self.bh = bw, bh
        self.W = int((bw + 2 * PAD) / RES); self.H = int((bh + 2 * PAD) / RES)
    def px(self, x, y):
        return ((x + PAD) / RES, (self.bh + PAD - y) / RES)
    def ij(self, x, y):
        a, b = self.px(x, y); return int(b), int(a)       # riga, colonna
    def draw(self, prims):
        img = Image.new('L', (self.W, self.H), 0); dr = ImageDraw.Draw(img)
        for (pol, kind, d) in prims:
            col = 255 if pol == 'D' else 0
            if kind == 'region':
                dr.polygon([self.px(*p) for p in d], fill=col)
            elif kind == 'flash':
                (t, w, h), x, y = d
                cx, cy = self.px(x, y)
                if t == 'C':
                    r = w / 2 / RES; dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
                else:
                    dr.rectangle([cx - w / 2 / RES, cy - h / 2 / RES, cx + w / 2 / RES, cy + h / 2 / RES], fill=col)
            else:
                (t, w, h), x1, y1, x2, y2 = d
                r = w / 2 / RES
                a, b = self.px(x1, y1), self.px(x2, y2)
                dr.line([a, b], fill=col, width=max(1, int(round(w / RES))))
                for (cx, cy) in (a, b):
                    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
        return np.array(img) > 127

def rot(x, y, deg):
    r = math.radians(deg); return (x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r))

# ---------------------------------------------------------------------------
def main():
    errs = []
    g = lambda name: os.path.join(GDIR, '%s-%s' % (PFX, name))
    edge = edge_polygon(g('Edge_Cuts.gbr'))
    bw = max(p[0] for p in edge); bh = max(p[1] for p in edge)
    R = Raster(bw, bh)
    F = R.draw(read_gerber(g('F_Cu.gbr')))
    B = R.draw(read_gerber(g('B_Cu.gbr')))
    holes = read_drill(os.path.join(GDIR, PFX + '.drl'))
    inside = R.draw([('D', 'region', edge)])
    print('Scheda %.1f x %.1f mm, %d fori, raster %.0f um' % (bw, bh, len(holes), RES * 1000))

    # --- componenti connesse per layer + unione attraverso i fori metallizzati
    st = np.ones((3, 3), bool)
    LF, nF = ndimage.label(F, structure=st)
    LB, nB = ndimage.label(B, structure=st)
    parent = list(range(nF + nB + 1))
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    def node(layer, lab):
        return find(lab if layer == 'F' else nF + lab)
    for (x, y, dia) in holes:
        i, j = R.ij(x, y)
        a, b = LF[i, j], LB[i, j]
        if a == 0 or b == 0:
            errs.append('FORO (%.2f,%.2f) d=%.2f senza rame su %s' % (x, y, dia, 'F' if a == 0 else 'B'))
            continue
        ra, rb = node('F', a), node('B', b)
        if ra != rb: parent[ra] = rb
        for lay, M in (('F', F), ('B', B)):
            rr = dia / 2 + 0.13
            ok = all(M[R.ij(x + rr * math.cos(k * math.pi / 18), y + rr * math.sin(k * math.pi / 18))] for k in range(36))
            if not ok:
                errs.append('ANELLO < 0,13 mm sul foro (%.2f,%.2f) lato %s' % (x, y, lay))
    for i in range(len(holes)):
        for j in range(i + 1, len(holes)):
            (x1, y1, d1), (x2, y2, d2) = holes[i], holes[j]
            gap = math.hypot(x1 - x2, y1 - y2) - (d1 + d2) / 2
            if gap < 0.5:
                errs.append('FORI troppo vicini (%.2f,%.2f)-(%.2f,%.2f): %.2f mm' % (x1, y1, x2, y2, gap))

    # --- piedini reali dei componenti (CPL + footprint JLC)
    cpl = {r['Designator']: (float(r['Mid X']), float(r['Mid Y']), float(r['Rotation']))
           for r in csv.DictReader(open(os.path.join(HERE, 'jlc_cpl.csv')))}
    bom_fp = {}
    for r in csv.DictReader(open(os.path.join(HERE, 'jlc_bom.csv'))):
        for d in r['Designator'].split(','):
            bom_fp[d.strip()] = r['Footprint']
    pins = {}            # 'U4.17' -> nodo
    smd_pts = []         # (nome, x, y) per il controllo della pasta
    def pin_node(name, x, y):
        i, j = R.ij(x, y)
        lab = LF[i, j]
        if lab == 0:
            errs.append('PIEDINO %s cade fuori dal rame (%.2f,%.2f)' % (name, x, y)); return
        pins[name] = node('F', lab)
    for ref, pinnet in POLAR.items():
        if ref not in cpl:
            errs.append('CPL: manca %s' % ref); continue
        pkg = bom_fp.get(ref)
        if pkg not in JLC_PKG:
            errs.append('BOM: footprint di %s (%s) sconosciuto' % (ref, pkg)); continue
        x0, y0, r0 = cpl[ref]
        geo = dict(JLC_PKG[pkg])
        if 'EP' in pinnet:
            geo['EP'] = (0.0, 0.0)
        for num, (px, py) in geo.items():
            gx, gy = rot(px, py, r0)
            pin_node('%s.%s' % (ref, num), x0 + gx, y0 + gy)
            smd_pts.append(('%s.%s' % (ref, num), x0 + gx, y0 + gy))
    for ref in TWO:
        if ref not in cpl:
            errs.append('CPL: manca %s' % ref); continue
        x0, y0, r0 = cpl[ref]
        h = HALF[bom_fp[ref]]
        for k, sgn in (('a', -1), ('b', 1)):
            gx, gy = rot(sgn * h, 0, r0)
            pin_node('%s.%s' % (ref, k), x0 + gx, y0 + gy)
            smd_pts.append(('%s.%s' % (ref, k), x0 + gx, y0 + gy))
    for ref in cpl:
        if ref not in POLAR and ref not in TWO:
            errs.append('CPL: componente %s non previsto dallo schema' % ref)

    # --- connettori THT e XIAO dai fori
    tb = sorted([h for h in holes if abs(h[2] - 1.2) < 0.01], key=lambda h: h[1])
    hdr = [h for h in holes if abs(h[2] - 1.0) < 0.01]
    def hole_node(name, h):
        i, j = R.ij(h[0], h[1]); pins[name] = node('F', LF[i, j])
    if len(tb) != 4:
        errs.append('MORSETTI: attesi 4 fori da 1,2 mm, trovati %d' % len(tb))
    else:
        for k, h in enumerate(tb[:2]): hole_node('J1.%d' % (k + 1), h)
        for k, h in enumerate(tb[2:]): hole_node('J2.%d' % (k + 1), h)
        if abs(tb[0][0] - tb[1][0]) > 0.01 or abs(tb[2][0] - tb[3][0]) > 0.01:
            errs.append('MORSETTI: fori non allineati in verticale')
    if len(hdr) != 14:
        errs.append('XIAO: attesi 14 fori da 1,0 mm, trovati %d' % len(hdr))
    else:
        xs = sorted(set(round(h[0], 2) for h in hdr))
        if len(xs) != 2 or abs(xs[1] - xs[0] - 15.24) > 0.02:
            errs.append('XIAO: le due file non sono a 15,24 mm (%s)' % xs)
        else:
            left = sorted([h for h in hdr if round(h[0], 2) == xs[0]], key=lambda h: -h[1])
            right = sorted([h for h in hdr if round(h[0], 2) == xs[1]], key=lambda h: h[1])
            for k, h in enumerate(left): hole_node('U5.%d' % (k + 1), h)
            for k, h in enumerate(right): hole_node('U5.%d' % (k + 8), h)

    # --- confronto con lo schema: assegna ogni net a un nodo di rame
    netnode = {}
    def bind(net, nd, why):
        if net in netnode and netnode[net] != nd:
            errs.append('CIRCUITO: %s non collegato a %s (e\' su un altro nodo)' % (why, net))
        else:
            netnode.setdefault(net, nd)
    nc = []
    for ref, pinnet in POLAR.items():
        for num, net in pinnet.items():
            k = '%s.%s' % (ref, num)
            if k not in pins: continue
            if net is None: nc.append(k)
            else: bind(net, pins[k], k)
    for k, net in enumerate(J1_PINS):
        if 'J1.%d' % (k + 1) in pins: bind(net, pins['J1.%d' % (k + 1)], 'J1.%d' % (k + 1))
    for k, net in enumerate(J2_PINS):
        if 'J2.%d' % (k + 1) in pins: bind(net, pins['J2.%d' % (k + 1)], 'J2.%d' % (k + 1))
    for num, net in XIAO_PINS.items():
        k = 'U5.%d' % num
        if k not in pins: continue
        if net is None: nc.append(k)
        else: bind(net, pins[k], k)
    for _ in range(6):
        for ref, (n1, n2) in TWO.items():
            a, b = pins.get(ref + '.a'), pins.get(ref + '.b')
            if a is None or b is None: continue
            if n1 in netnode and n2 not in netnode:
                bind(n2, b if a == netnode[n1] else a, ref)
            elif n2 in netnode and n1 not in netnode:
                bind(n1, b if a == netnode[n2] else a, ref)
    for ref, (n1, n2) in TWO.items():
        a, b = pins.get(ref + '.a'), pins.get(ref + '.b')
        if a is None or b is None:
            errs.append('CIRCUITO: %s senza piedini' % ref); continue
        if {a, b} != {netnode.get(n1), netnode.get(n2)}:
            errs.append('CIRCUITO: %s collegato ai nodi sbagliati (atteso %s/%s)' % (ref, n1, n2))
    inv = {}
    for net, nd in netnode.items():
        inv.setdefault(nd, []).append(net)
    for nd, nets in inv.items():
        if len(nets) > 1:
            errs.append('CORTO: le net %s sono lo stesso rame' % ' + '.join(sorted(nets)))
    for k in nc:
        if pins[k] in inv:
            errs.append('PIN NON COLLEGATO %s tocca la net %s' % (k, '/'.join(inv[pins[k]])))
    for i in range(len(nc)):
        for j in range(i + 1, len(nc)):
            if pins[nc[i]] == pins[nc[j]]:
                errs.append('PIN NON COLLEGATI %s e %s uniti tra loro' % (nc[i], nc[j]))
    for nd in set(pins.values()):
        if nd not in inv and not any(pins[k] == nd for k in nc):
            errs.append('CIRCUITO: un nodo con piedini non corrisponde a nessuna net (%s)' %
                        [k for k, v in pins.items() if v == nd])
    nets_expected = set(n for v in TWO.values() for n in v) | set(J1_PINS) | set(J2_PINS)
    nets_expected |= set(n for pm in POLAR.values() for n in pm.values() if n)
    nets_expected |= set(n for n in XIAO_PINS.values() if n)
    for n in sorted(nets_expected - set(netnode)):
        errs.append('CIRCUITO: net %s non trovata' % n)
    print('Circuito: %d net, %d piedini verificati (%d pin volutamente non collegati)' % (len(netnode), len(pins), len(nc)))

    # --- montaggio: pasta saldante sotto ogni terminale SMD, maschera aperta sulla pasta
    paste = R.draw(read_gerber(g('F_Paste.gbr')))
    mask = R.draw(read_gerber(g('F_Mask.gbr')))
    n_ap = 0
    for (name, x, y) in smd_pts:
        if name.endswith('.EP'):
            i, j = R.ij(x, y); r = int(1.4 / RES)
            if not paste[i - r:i + r, j - r:j + r].any():
                errs.append('PASTA mancante sul thermal pad %s' % name)
            n_ap += 4                       # thermal pad: 4 finestre di pasta
            continue
        n_ap += 1
        if not paste[R.ij(x, y)]:
            errs.append('PASTA mancante sotto %s' % name)
    if (paste & ~mask).any():
        errs.append('MASCHERA: pasta in zone coperte dal solder mask')
    if (paste & ~F).any():
        errs.append('PASTA fuori dal rame')
    lp, npaste = ndimage.label(paste)
    print('Montaggio: %d terminali SMD, %d aperture di pasta (attese %d)' % (len(smd_pts), npaste, n_ap))
    if npaste != n_ap:
        errs.append('PASTA: %d aperture ma ne servono %d' % (npaste, n_ap))

    # --- isolamenti minimi tra nodi diversi, per layer
    def min_gap(L, layer):
        mp = np.zeros(L.max() + 1, np.int32)
        for v in range(1, L.max() + 1):
            mp[v] = node(layer, v)
        lab = mp[L]
        dist, (ii, jj) = ndimage.distance_transform_edt(lab == 0, return_indices=True)
        near = lab[ii, jj]
        best = (1e9, None)
        for (da, db) in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a = near[max(0, -da):near.shape[0] - max(0, da), max(0, -db):near.shape[1] - max(0, db)]
            b = near[max(0, da):, max(0, db):][:a.shape[0], :a.shape[1]]
            d1 = dist[max(0, -da):dist.shape[0] - max(0, da), max(0, -db):dist.shape[1] - max(0, db)]
            d2 = dist[max(0, da):, max(0, db):][:a.shape[0], :a.shape[1]]
            diff = (a != b) & (a > 0) & (b > 0)
            if diff.any():
                gg = (d1 + d2)[diff]
                k = np.argmin(gg)
                if gg[k] < best[0]:
                    best = (gg[k], np.argwhere(diff)[k])
        if best[1] is None:
            return None, None
        return best[0] * RES, (best[1][1] * RES - PAD, bh + PAD - best[1][0] * RES)
    for layer, L in (('F', LF), ('B', LB)):
        gap, where = min_gap(L, layer)
        if gap is not None:
            print('Isolamento minimo %s.Cu: %.3f mm @ (%.2f, %.2f)' % (layer, gap, where[0], where[1]))
            if gap < 0.15:
                errs.append('ISOLAMENTO %s.Cu %.3f mm < 0,15 mm @ (%.2f,%.2f)' % (layer, gap, where[0], where[1]))
    # --- bordo
    din = ndimage.distance_transform_edt(np.pad(inside, 2)) [2:-2, 2:-2] * RES
    for layer, M in (('F', F), ('B', B)):
        if (M & ~inside).any():
            errs.append('BORDO: rame %s.Cu fuori dal profilo' % layer)
        e = din[M].min() if M.any() else 99
        print('Rame %s.Cu piu\' vicino al bordo: %.2f mm' % (layer, e))
        if e < 0.3:
            errs.append('BORDO: rame %s.Cu a %.2f mm dal bordo (< 0,3)' % (layer, e))
    # --- piano di massa: pezzo principale, isole flottanti
    gnd = netnode.get('GND')
    sizes = ndimage.sum(np.ones_like(LB), LB, index=list(range(1, nB + 1)))
    gnd_parts = [v for v in range(1, nB + 1) if node('B', v) == gnd]
    big = max(gnd_parts, key=lambda v: sizes[v - 1]) if gnd_parts else None
    area_b = inside.sum() * RES * RES
    a_gnd = sizes[big - 1] * RES * RES if big else 0
    print('Piano di massa B.Cu: %.0f mm2 (%.0f%% della scheda)' % (a_gnd, 100 * a_gnd / area_b))
    if a_gnd < 0.6 * area_b:
        errs.append('PIANO DI MASSA: solo %.0f%% della scheda' % (100 * a_gnd / area_b))
    used = set(pins.values())
    floating = [v for v in range(1, nB + 1) if node('B', v) not in used and sizes[v - 1] * RES * RES > 0.5]
    if floating:
        errs.append('ISOLE di rame flottanti su B.Cu: %d (area %.1f mm2)' %
                    (len(floating), sum(sizes[v - 1] for v in floating) * RES * RES))
    # --- vie termiche del TPA3118: fori dentro il rame del thermal pad collegati a GND
    if 'U4' in cpl:
        x0, y0, _ = cpl['U4']
        tv = [h for h in holes if h[2] < 0.5 and abs(h[0] - x0) < 2.7 and abs(h[1] - y0) < 5.0]
        print('Vie termiche sotto il TPA3118: %d' % len(tv))
        if len(tv) < 12:
            errs.append('TPA3118: solo %d vie termiche sotto il chip' % len(tv))
    # --- immagini "come esce dalla fabbrica"
    def save(M, opening, silk, name):
        img = np.full(M.shape + (3,), 245, np.uint8)
        img[inside] = (18, 82, 40)
        img[M] = (40, 125, 60)
        img[M & opening] = (205, 205, 200)
        if silk is not None:
            img[silk & ~opening] = (250, 250, 250)
        for (x, y, dia) in holes:
            i, j = R.ij(x, y); r = int(dia / 2 / RES)
            yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
            m = xx * xx + yy * yy <= r * r
            img[i - r:i + r + 1, j - r:j + r + 1][m] = (20, 20, 20)
        Image.fromarray(img).resize((M.shape[1] // 2, M.shape[0] // 2), Image.LANCZOS).save(os.path.join(HERE, name))
    silkF = R.draw(read_gerber(g('F_SilkS.gbr')))
    maskB = R.draw(read_gerber(g('B_Mask.gbr')))
    save(F, mask, silkF, 'verifica_top.png')
    save(B, maskB, None, 'verifica_bottom.png')
    print('Immagini: verifica_top.png, verifica_bottom.png (ricostruite dai Gerber)')

    print('=== VERIFICA INDIPENDENTE DAI GERBER ===')
    if errs:
        for e in errs: print('  ' + e)
        print('*** %d ERRORI: NON ORDINARE ***' % len(errs))
        sys.exit(1)
    print('OK: circuito ricostruito dai Gerber IDENTICO allo schema, nessun corto, isolamenti e fori nei limiti')

if __name__ == '__main__':
    main()
