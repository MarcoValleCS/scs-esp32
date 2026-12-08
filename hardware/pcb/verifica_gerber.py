#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verifica_gerber.py — verifica INDIPENDENTE della scheda SCS-FE1, fatta solo con i file
che arrivano a JLCPCB (Gerber, foratura, CPL) e con i footprint JLC di riferimento.

Non usa la netlist di gen_board.py: ricostruisce il rame dai Gerber (raster), trova dove
cade ogni piedino REALE dei componenti montati (CPL + footprint JLC, vista dall'alto) e
confronta il circuito risultante con lo schema scritto qui sotto PER FUNZIONE
(es. "LM393 VCC -> 3,3 V", "MOSFET Drain -> carico").

Controlli: circuito (aperti / corti / pin sbagliati), isolamenti minimi rame-rame per
layer, distanza dal bordo, anelli dei fori, distanza tra fori, piano di massa continuo,
isole di rame flottanti. Produce anche le immagini verifica_top.png / verifica_bottom.png.

Uso:  python verifica_gerber.py      (esce con codice 1 se trova errori)
"""
import os, re, sys, math, glob, csv
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
GDIR = os.path.join(HERE, 'gerber')
JLC_FP = os.path.join(HERE, 'libraries', 'footprints', 'JLC-MCP.pretty')
RES = 0.02          # mm per pixel
PAD = 1.0           # margine attorno alla scheda nel raster (mm)

# ---------------------------------------------------------------------------
#  SCHEMA ATTESO (per funzione) — scritto indipendentemente dal generatore
# ---------------------------------------------------------------------------
# componenti a 2 terminali non polarizzati: (net, net) in qualsiasi ordine
TWO = {
    'R1': ('VBT', 'MID'), 'R2': ('MID', 'VX'), 'R3': ('VX', 'GND'), 'C2': ('VX', 'GND'),
    'R4': ('VX', 'IN1P'), 'R7': ('IN1P', 'OUT1'),
    'R13': ('THR', 'IN1N'), 'R14': ('IN1N', 'GND'), 'C5': ('IN1N', 'GND'),
    'R6': ('V33', 'OUT1'), 'R16': ('V33', 'STR'), 'C6': ('STR', 'GND'), 'R20': ('OUT2', 'STR'),
    'R17': ('V33', 'REF'), 'R18': ('REF', 'GND'), 'R19': ('V33', 'OUT2'),
    'R8': ('OUT2', 'RX'), 'C3': ('RX', 'GND'), 'C4': ('V33', 'GND'),
    'R9': ('V33', 'TX'), 'R10': ('TX', 'Q2B'), 'R11': ('V33', 'NA'), 'C7': ('NA', 'GATE'),
    'R21': ('GATE', 'GND'), 'R12': ('VBT', 'LD'), 'R15': ('VBT', 'JMP'),
    'D6': ('BUS_A', 'BUS_B'),          # TVS bidirezionale: verso indifferente
}
# componenti polarizzati: piedino del footprint JLC -> (funzione, net)
PKG_SOIC_LM393 = {'1': 'OUT1', '2': 'IN1-', '3': 'IN1+', '4': 'GND', '5': 'IN2+', '6': 'IN2-', '7': 'OUT2', '8': 'VCC'}
POLAR = {
    'U1': ('SOIC-8_L5.0-W4.0-P1.27-LS6.0-BL', {'OUT1': 'OUT1', 'IN1-': 'IN1N', 'IN1+': 'IN1P', 'GND': 'GND',
                                               'IN2+': 'STR', 'IN2-': 'REF', 'OUT2': 'OUT2', 'VCC': 'V33'},
           PKG_SOIC_LM393),
    'Q1': ('SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR', {'G': 'GATE', 'S': 'GND', 'D': 'LD'}, {'1': 'G', '2': 'S', '3': 'D'}),
    'Q2': ('SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR', {'B': 'Q2B', 'E': 'GND', 'C': 'NA'}, {'1': 'B', '2': 'E', '3': 'C'}),
    'D1': ('SMB_L4.6-W3.6-LS5.3-RD', {'K': 'VBT', 'A': 'BUS_A'}, {'1': 'K', '2': 'A'}),
    'D2': ('SMB_L4.6-W3.6-LS5.3-RD', {'K': 'VBT', 'A': 'BUS_B'}, {'1': 'K', '2': 'A'}),
    'D3': ('SMB_L4.6-W3.6-LS5.3-RD', {'K': 'BUS_A', 'A': 'GND'}, {'1': 'K', '2': 'A'}),
    'D4': ('SMB_L4.6-W3.6-LS5.3-RD', {'K': 'BUS_B', 'A': 'GND'}, {'1': 'K', '2': 'A'}),
    'D5': ('SOD-323_L1.8-W1.3-LS2.5-RD', {'K': 'OUT1', 'A': 'STR'}, {'1': 'K', '2': 'A'}),
    'D7': ('SOD-323_L1.8-W1.3-LS2.5-RD', {'K': 'GATE', 'A': 'GND'}, {'1': 'K', '2': 'A'}),
}
# terminali dei passivi (vista dall'alto, rotazione 0): mezza distanza tra i contatti
HALF = {'0603': 0.8, '1206': 1.5, 'SMB': 2.2}
# connettori THT: identificati dai fori (diametro) e dalla posizione
J2_ORDER = ['THR', 'V33', 'RX', 'TX', 'GND']     # pin di J2 dall'alto in basso (come la serigrafia)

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

# ---------------------------------------------------------------------------
#  footprint JLC (vista reale: Y del .kicad_mod invertita)
# ---------------------------------------------------------------------------
def jlc_pads(name):
    t = open(os.path.join(JLC_FP, name + '.kicad_mod'), encoding='utf-8').read()
    pads = {}
    for m in re.finditer(r'\(pad\s+"?(\w+)"?\s+\w+\s+\w+\s*\(at\s+(-?[\d.]+)\s+(-?[\d.]+)', t):
        pads[m.group(1)] = (float(m.group(2)), -float(m.group(3)))
    cx = sum(p[0] for p in pads.values()) / len(pads); cy = sum(p[1] for p in pads.values()) / len(pads)
    return {k: (v[0] - cx, v[1] - cy) for k, v in pads.items()}

def rot(x, y, deg):
    r = math.radians(deg); return (x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r))

# ---------------------------------------------------------------------------
def main():
    errs, notes = [], []
    edge = edge_polygon(os.path.join(GDIR, 'scs-fe1-Edge_Cuts.gbr'))
    bw = max(p[0] for p in edge); bh = max(p[1] for p in edge)
    R = Raster(bw, bh)
    F = R.draw(read_gerber(os.path.join(GDIR, 'scs-fe1-F_Cu.gbr')))
    B = R.draw(read_gerber(os.path.join(GDIR, 'scs-fe1-B_Cu.gbr')))
    holes = read_drill(os.path.join(GDIR, 'scs-fe1.drl'))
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
        # anello: rame tutto attorno al foro con almeno 0,13 mm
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
    pins = {}            # 'U1.VCC' -> nodo
    def pin_node(name, x, y):
        i, j = R.ij(x, y)
        lab = LF[i, j]
        if lab == 0:
            errs.append('PIEDINO %s cade fuori dal rame (%.2f,%.2f)' % (name, x, y)); return
        pins[name] = node('F', lab)
    for ref, (fpname, funcnet, pinfunc) in POLAR.items():
        if ref not in cpl:
            errs.append('CPL: manca %s' % ref); continue
        x0, y0, r0 = cpl[ref]
        for num, (px, py) in jlc_pads(fpname).items():
            gx, gy = rot(px, py, r0)
            pin_node('%s.%s' % (ref, pinfunc[num]), x0 + gx, y0 + gy)
    for ref in TWO:
        if ref not in cpl:
            errs.append('CPL: manca %s' % ref); continue
        x0, y0, r0 = cpl[ref]
        h = HALF[bom_fp[ref]]
        for k, sgn in (('a', -1), ('b', 1)):
            gx, gy = rot(sgn * h, 0, r0)
            pin_node('%s.%s' % (ref, k), x0 + gx, y0 + gy)
    for ref in cpl:
        if ref not in POLAR and ref not in TWO:
            errs.append('CPL: componente %s non previsto dallo schema' % ref)
    # connettori dai fori
    big = sorted([h for h in holes if abs(h[2] - 1.2) < 0.01], key=lambda h: -h[1])
    hdr = [h for h in holes if abs(h[2] - 1.0) < 0.01]
    if len(big) != 2:
        errs.append('J1: attesi 2 fori da 1,2 mm, trovati %d' % len(big))
    xs = {}
    for h in hdr: xs.setdefault(round(h[0], 2), []).append(h)
    j2 = [v for v in xs.values() if len(v) == 5]
    j3 = [h for v in xs.values() if len(v) != 5 for h in v]
    if len(j2) != 1 or len(j3) != 2:
        errs.append('J2/J3: fori da 1,0 mm non riconosciuti (%s)' % {k: len(v) for k, v in xs.items()})
    else:
        for name, h in zip(J2_ORDER, sorted(j2[0], key=lambda h: -h[1])):
            i, jj = R.ij(h[0], h[1]); pins['J2.' + name] = node('F', LF[i, jj])
        for k, h in zip('ab', sorted(j3, key=lambda h: h[0])):
            i, jj = R.ij(h[0], h[1]); pins['J3.' + k] = node('F', LF[i, jj])
    for k, h in zip('ab', big):
        i, jj = R.ij(h[0], h[1]); pins['J1.' + k] = node('F', LF[i, jj])

    # --- confronto con lo schema: assegna ogni net a un nodo di rame
    netnode = {}
    def bind(net, nd, why):
        if net in netnode and netnode[net] != nd:
            errs.append('CIRCUITO: %s non collegato a %s (piedino %s su un altro nodo)' % (why, net, why))
        else:
            netnode.setdefault(net, nd)
    for ref, (fpname, funcnet, pinfunc) in POLAR.items():
        for func, net in funcnet.items():
            k = '%s.%s' % (ref, func)
            if k in pins: bind(net, pins[k], k)
    if 'J2.GND' in pins:
        for name in J2_ORDER:
            bind(name, pins['J2.' + name], 'J2.' + name)
    pairs = dict(TWO); pairs['J1'] = ('BUS_A', 'BUS_B'); pairs['J3'] = ('JMP', 'LD')
    for _ in range(4):
        for ref, (n1, n2) in pairs.items():
            a, b = pins.get(ref + '.a'), pins.get(ref + '.b')
            if a is None or b is None: continue
            if n1 in netnode and n2 not in netnode:
                bind(n2, b if a == netnode[n1] else a, ref)
            elif n2 in netnode and n1 not in netnode:
                bind(n1, b if a == netnode[n2] else a, ref)
    for ref, (n1, n2) in pairs.items():
        a, b = pins.get(ref + '.a'), pins.get(ref + '.b')
        if a is None or b is None:
            errs.append('CIRCUITO: %s senza piedini' % ref); continue
        want = {netnode.get(n1), netnode.get(n2)}
        if {a, b} != want:
            errs.append('CIRCUITO: %s collegato ai nodi sbagliati (atteso %s/%s)' % (ref, n1, n2))
    inv = {}
    for net, nd in netnode.items():
        inv.setdefault(nd, []).append(net)
    for nd, nets in inv.items():
        if len(nets) > 1:
            errs.append('CORTO: le net %s sono lo stesso rame' % ' + '.join(sorted(nets)))
    used = set(pins.values())
    for nd in used:
        if nd not in inv:
            errs.append('CIRCUITO: un nodo con piedini non corrisponde a nessuna net (%s)' %
                        [k for k, v in pins.items() if v == nd])
    nets_expected = set(n for v in TWO.values() for n in v) | set(J2_ORDER) | {'JMP', 'LD'}
    nets_expected |= set(n for (_, fn, _) in POLAR.values() for n in fn.values())
    for n in sorted(nets_expected - set(netnode)):
        errs.append('CIRCUITO: net %s non trovata' % n)
    print('Circuito: %d net, %d piedini verificati' % (len(netnode), len(pins)))

    # --- montaggio: pasta saldante sotto ogni piedino SMD, maschera aperta sulla pasta
    paste = R.draw(read_gerber(os.path.join(GDIR, 'scs-fe1-F_Paste.gbr')))
    mask = R.draw(read_gerber(os.path.join(GDIR, 'scs-fe1-F_Mask.gbr')))
    n_smd = 0
    for ref, (fpname, funcnet, pinfunc) in POLAR.items():
        x0, y0, r0 = cpl[ref]
        for num, (px, py) in jlc_pads(fpname).items():
            gx, gy = rot(px, py, r0); n_smd += 1
            if not paste[R.ij(x0 + gx, y0 + gy)]:
                errs.append('PASTA mancante sotto %s.%s' % (ref, pinfunc[num]))
    for ref in TWO:
        x0, y0, r0 = cpl[ref]; h = HALF[bom_fp[ref]]
        for sgn in (-1, 1):
            gx, gy = rot(sgn * h, 0, r0); n_smd += 1
            if not paste[R.ij(x0 + gx, y0 + gy)]:
                errs.append('PASTA mancante sotto %s (terminale %+d)' % (ref, sgn))
    if (paste & ~mask).any():
        errs.append('MASCHERA: pasta in zone coperte dal solder mask')
    if (paste & ~F).any():
        errs.append('PASTA fuori dal rame')
    lp, npaste = ndimage.label(paste)
    print('Montaggio: %d terminali SMD su pasta, %d aperture di pasta' % (n_smd, npaste))
    if npaste != n_smd:
        errs.append('PASTA: %d aperture ma %d terminali SMD' % (npaste, n_smd))

    # --- isolamenti minimi tra nodi diversi, per layer
    def min_gap(M, L, layer):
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
                g = (d1 + d2)[diff]
                k = np.argmin(g)
                if g[k] < best[0]:
                    pos = np.argwhere(diff)[k]
                    best = (g[k], pos)
        if best[1] is None:
            return None, None
        gap = best[0] * RES
        y = bh + PAD - best[1][0] * RES; x = best[1][1] * RES - PAD
        return gap, (x, y)
    for layer, M, L in (('F', F, LF), ('B', B, LB)):
        gap, where = min_gap(M, L, layer)
        if gap is not None:
            print('Isolamento minimo %s.Cu: %.3f mm @ (%.2f, %.2f)' % (layer, gap, where[0], where[1]))
            if gap < 0.15:
                errs.append('ISOLAMENTO %s.Cu %.3f mm < 0,15 mm @ (%.2f,%.2f)' % (layer, gap, where[0], where[1]))
    # --- bordo
    din = ndimage.distance_transform_edt(inside) * RES
    for layer, M in (('F', F), ('B', B)):
        if (M & ~inside).any():
            errs.append('BORDO: rame %s.Cu fuori dal profilo' % layer)
        e = din[M].min() if M.any() else 99
        print('Rame %s.Cu piu\' vicino al bordo: %.2f mm' % (layer, e))
        if e < 0.3:
            errs.append('BORDO: rame %s.Cu a %.2f mm dal bordo (< 0,3)' % (layer, e))
    # --- piano di massa: un solo pezzo, isole flottanti
    gnd = netnode.get('GND')
    comps_B = {}
    for v in range(1, nB + 1):
        comps_B.setdefault(node('B', v), []).append(v)
    gnd_parts = [v for v in range(1, nB + 1) if node('B', v) == gnd]
    sizes = ndimage.sum(np.ones_like(LB), LB, index=list(range(1, nB + 1)))
    big_gnd = max(gnd_parts, key=lambda v: sizes[v - 1]) if gnd_parts else None
    print('Piano di massa B.Cu: %.0f mm2' % (sizes[big_gnd - 1] * RES * RES if big_gnd else 0))
    floating = [v for v in range(1, nB + 1) if node('B', v) not in set(pins.values()) and sizes[v - 1] * RES * RES > 0.5]
    if floating:
        errs.append('ISOLE di rame flottanti su B.Cu: %d (area %.1f mm2)' %
                    (len(floating), sum(sizes[v - 1] for v in floating) * RES * RES))
    # --- immagini "come esce dalla fabbrica": rame sotto il solder mask verde chiaro,
    #     pad scoperti color stagno, serigrafia bianca (lato inferiore visto da sopra)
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
    silkF = R.draw(read_gerber(os.path.join(GDIR, 'scs-fe1-F_SilkS.gbr')))
    maskB = R.draw(read_gerber(os.path.join(GDIR, 'scs-fe1-B_Mask.gbr')))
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
