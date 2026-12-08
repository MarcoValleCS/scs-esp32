# -*- coding: utf-8 -*-
"""
Schema elettrico della PCB SCS-FE1 v3 (front-end per il bus SCS BTicino).

Disegna lo schema con schemdraw e lo salva in SVG, PNG e PDF. Ogni piedino disegnato viene
annotato con la sua rete; alla fine lo script confronta queste annotazioni con la netlist
NETS di gen_board.py (la stessa da cui escono i Gerber) e si ferma se c'e' una differenza.

Uso:   pip install schemdraw matplotlib
       python gen_schematic.py
Uscita: schema_scs-fe1_v3.svg / .png / .pdf (nella stessa cartella)

Licenza: CERN-OHL-P-2.0 (come il resto dell'hardware).
"""
import ast
import os
import sys

import schemdraw
import schemdraw.elements as elm

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'schema_scs-fe1_v3')
schemdraw.use('matplotlib')

# ---------------------------------------------------------------------------
#  piedini disegnati -> rete (controllati alla fine contro NETS di gen_board.py)
# ---------------------------------------------------------------------------
DRAWN = {}          # (ref, pin) -> net


def pins(ref, **kw):
    """pins('R1', p1='VBT', p2='MID') registra i piedini disegnati."""
    for k, net in kw.items():
        DRAWN[(ref, k[1:])] = net


def load_nets():
    src = open(os.path.join(HERE, 'gen_board.py'), encoding='utf-8').read()
    start = src.index('NETS = {')
    end = src.index('\n}', start) + 2
    return ast.literal_eval(src[start + len('NETS = '):end])


# resistenze e condensatori non hanno verso: per loro il confronto ignora l'ordine dei piedini
NONPOLAR = ('R', 'C')


def check_nets():
    nets = load_nets()
    ref_net = {}
    for net, plist in nets.items():
        for ref, p in plist:
            ref_net[(ref, p)] = net

    def norm(m):
        out = {}
        for (ref, p), net in m.items():
            if ref[0] in NONPOLAR:
                out.setdefault(ref, []).append(net)
            else:
                out[(ref, p)] = net
        return {k: (sorted(v) if isinstance(v, list) else v) for k, v in out.items()}

    a, b = norm(DRAWN), norm(ref_net)
    errors = []
    for k in sorted(set(a) | set(b), key=str):
        if a.get(k) != b.get(k):
            errors.append(f'  {k}: schema={a.get(k)}  netlist={b.get(k)}')
    if errors:
        print('ERRORE: lo schema non corrisponde a NETS di gen_board.py')
        print('\n'.join(errors))
        sys.exit(1)
    print(f'ok: {len(b)} piedini/componenti uguali alla netlist ({len(nets)} reti)')


# ---------------------------------------------------------------------------
#  disegno
# ---------------------------------------------------------------------------
FS = 9.5           # testo dei componenti
d = schemdraw.Drawing(show=False)
d.config(unit=2.0, fontsize=FS, lw=1.1)


def A(e):
    return d.add(e)


def gnd(xy):
    return A(elm.Ground().at(xy))


def v33(xy):
    return A(elm.Vdd().at(xy).label('3V3', fontsize=FS - 1))


def dot(xy, open_=False):
    return A(elm.Dot(open=open_).at(xy))


def wire(*pts):
    for p, q in zip(pts[:-1], pts[1:]):
        A(elm.Line().at(p).to(q))


def text(xy, s, **kw):
    kw.setdefault('fontsize', FS)
    kw.setdefault('halign', 'left')
    return A(elm.Label().at(xy).label(s, **kw))


def tag(xy, name, direction='right'):
    t = elm.Tag(width=1.35).at(xy).label(name, fontsize=FS - 0.5)
    t = t.right() if direction == 'right' else t.left()
    return A(t)


# ===================== RIGA 1: ingresso bus + ricezione =====================
# --- J1 morsetto a vite, TVS D6, ponte D1..D4 ------------------------------
j1 = A(elm.Header(rows=2, style='screw', pinspacing=1.0, shownumber=True)
       .right().anchor('pin1').at((0.0, 7.0)).label('J1\nBUS SCS', loc='top', fontsize=FS))
pins('J1', p1='BUS_A', p2='BUS_B')
p1, p2 = j1.absanchors['pin1'], j1.absanchors['pin2']
yA, yB = p1[1] + 1.0, p2[1] - 2.2            # quote dei due fili del bus
xT = 2.4                                      # colonna della TVS
wire(p1, (1.0, p1[1]), (1.0, yA), (xT, yA))
wire(p2, (1.0, p2[1]), (1.0, yB), (xT, yB))
dot((xT, yA)); dot((xT, yB))
A(elm.DiodeTVS().at((xT, yA)).to((xT, yB))
  .label('D6\nSMBJ30CA\nbidir.', loc='bot', ofst=0.25, fontsize=FS - 0.5))
pins('D6', p1='BUS_B', p2='BUS_A')           # bidirezionale: il verso non conta

s = 2.0 / 2 ** 0.5                             # semidiagonale del rombo
cx, cy = xT + 3.6, yA
L, T, R_, B = (cx - s, cy), (cx, cy + s), (cx + s, cy), (cx, cy - s)
wire((xT, yA), L)
A(elm.Diode().at(L).to(T)); A(elm.Diode().at(R_).to(T))
A(elm.Diode().at(B).to(L)); A(elm.Diode().at(B).to(R_))
for (px, py), nm, ha in ((((L[0] + T[0]) / 2 - 0.45, (L[1] + T[1]) / 2 + 0.45), 'D1', 'right'),
                         (((R_[0] + T[0]) / 2 + 0.45, (R_[1] + T[1]) / 2 + 0.45), 'D2', 'left'),
                         (((L[0] + B[0]) / 2 - 0.45, (L[1] + B[1]) / 2 - 0.45), 'D3', 'right'),
                         (((R_[0] + B[0]) / 2 + 0.45, (R_[1] + B[1]) / 2 - 0.45), 'D4', 'left')):
    text((px, py), nm, halign=ha, valign='center')
text((cx + 1.1, B[1] - 0.55), 'D1..D4: M7 (1 A)', fontsize=FS - 1.5, valign='center')
pins('D1', p1='VBT', p2='BUS_A'); pins('D2', p1='VBT', p2='BUS_B')     # 1 = catodo
pins('D3', p1='BUS_A', p2='GND'); pins('D4', p1='BUS_B', p2='GND')
dot(L); dot(R_); dot(T); dot(B)
gnd(B)
wire((xT, yB), (R_[0] + 0.9, yB), (R_[0] + 0.9, cy), R_)

# --- binario VBT ---------------------------------------------------------------
yV = T[1] + 1.6
xD = cx + 4.2                                  # colonna del partitore
wire(T, (cx, yV), (xD, yV))
text((cx + 0.25, yV + 0.35), 'VBT (bus raddrizzato, 22-28 V)', fontsize=FS - 1)
text((0.0, yB - 1.6), 'bus non polarizzato,\n~27 V, 9600 bit/s', fontsize=FS - 1.5, halign='left')

# --- partitore RX ----------------------------------------------------------------
dot((xD, yV))
r1 = A(elm.Resistor().at((xD, yV)).down().label('R1\n47k', loc='bot'))
r2 = A(elm.Resistor().at(r1.end).down().label('R2\n47k', loc='bot'))
pins('R1', p1='VBT', p2='MID'); pins('R2', p1='MID', p2='VX')
yX = r2.end[1]
dot((xD, yX))
r3 = A(elm.Resistor().at((xD, yX)).down().label('R3\n4,7k', loc='bot'))
gnd(r3.end)
pins('R3', p1='VX', p2='GND')
xC2 = xD + 1.6
wire((xD, yX), (xC2, yX)); dot((xC2, yX))
c2 = A(elm.Capacitor().at((xC2, yX)).down().length(1.6).label('C2\n100p', loc='bot'))
gnd(c2.end)
pins('C2', p1='GND', p2='VX')
text((xD + 0.12, yX + 0.28), 'VX', fontsize=FS - 1.5)
# tensione del bus in uscita al ponte: niente condensatori su VBT (vedi docs/01 §0)

# --- comparatore 1 (U1A) --------------------------------------------------------
xc1 = xC2 + 4.4
u1a = A(elm.Opamp(leads=True).right().flip().anchor('in2').at((xc1, yX))
        .label('U1A\nLM393', loc='center', ofst=(-0.35, 0), fontsize=FS - 0.5))
A(elm.Resistor().at((xC2, yX)).to(u1a.in2).label('R4  100k', loc='top'))
pins('R4', p1='VX', p2='IN1P')
pins('U1', p3='IN1P', p2='IN1N', p1='OUT1')
for anc, n, dy in (('in2', '3', 0.12), ('in1', '2', 0.12), ('out', '1', 0.12)):
    xy = u1a.absanchors[anc]
    text((xy[0] + (0.1 if anc != 'out' else -0.45), xy[1] + dy), n, fontsize=FS - 2)

o1 = u1a.out
yO = o1[1]
xO1 = o1[0] + 0.6                              # nodo OUT1 (retroazione)
wire(o1, (xO1, yO)); dot((xO1, yO))
dot(u1a.in2)
yF1 = yX + 1.9
wire(u1a.in2, (xc1, yF1))
A(elm.Resistor().at((xc1, yF1)).right().tox(xO1).label('R7  4,7M  (isteresi)', loc='top'))
wire((xO1, yF1), (xO1, yO))
pins('R7', p1='IN1P', p2='OUT1')
xR6 = xO1 + 1.0
wire((xO1, yO), (xR6, yO)); dot((xR6, yO))
r6 = A(elm.Resistor().at((xR6, yO)).up().length(1.6).label('R6\n10k', loc='bot'))
v33(r6.end)
pins('R6', p1='V33', p2='OUT1')

# rete della soglia sul piedino 2
in1 = u1a.in1
xN = xc1 - 0.6
yN = in1[1] - 1.6
wire(in1, (xN, in1[1]), (xN, yN)); dot((xN, yN))
r14 = A(elm.Resistor().at((xN, yN)).down().length(1.6).label('R14\n10k', loc='bot'))
gnd(r14.end)
xC5 = xN + 1.3
wire((xN, yN), (xC5, yN)); dot((xC5, yN))
c5 = A(elm.Capacitor().at((xC5, yN)).down().length(1.6).label('C5\n1µ', loc='bot'))
gnd(c5.end)
r13 = A(elm.Resistor().at((xN, yN)).left().label('R13  10k', loc='bot'))
tag(r13.end, 'THR', direction='left')
pins('R14', p1='GND', p2='IN1N'); pins('C5', p1='GND', p2='IN1N'); pins('R13', p1='THR', p2='IN1N')
text((r13.end[0] - 1.4, yN - 0.5), 'soglia 0..1,65 V\n(PWM dall\'ESP32)', fontsize=FS - 2, valign='top')

# --- allungamento dell'impulso + comparatore 2 (U1B) ---------------------------
xS = xR6 + 3.0                                 # nodo STR
A(elm.Schottky().at((xR6, yO)).right().tox(xS).reverse()
  .label('D5\nBAT54WS', loc='bot', ofst=0.15))
pins('D5', p1='OUT1', p2='STR')               # catodo verso OUT1
dot((xS, yO))
r16 = A(elm.Resistor().at((xS, yO)).up().length(1.6).label('R16\n47k', loc='bot'))
v33(r16.end)
c6 = A(elm.Capacitor().at((xS, yO)).down().length(1.6).label('C6\n4,7n', loc='bot'))
gnd(c6.end)
pins('R16', p1='STR', p2='V33'); pins('C6', p1='STR', p2='GND')
xc2 = xS + 2.6
u1b = A(elm.Opamp(leads=True).right().flip().anchor('in2').at((xc2, yO))
        .label('U1B\nLM393', loc='center', ofst=(-0.35, 0), fontsize=FS - 0.5))
pins('U1', p5='STR', p6='REF', p7='OUT2')
for anc, n in (('in2', '5'), ('in1', '6'), ('out', '7')):
    xy = u1b.absanchors[anc]
    text((xy[0] + (0.1 if anc != 'out' else -0.45), xy[1] + 0.12), n, fontsize=FS - 2)
xS2 = xS + 1.0                                  # presa della retroazione R20
wire((xS, yO), u1b.in2); dot((xS2, yO))
# riferimento REF ~1,05 V sul piedino 6
in6 = u1b.in1
xRf = xc2 - 0.6
yRf = in6[1] - 1.6
wire(in6, (xRf, in6[1]), (xRf, yRf)); dot((xRf, yRf))
r18 = A(elm.Resistor().at((xRf, yRf)).down().length(1.6).label('R18\n4,7k', loc='bot'))
gnd(r18.end)
r17 = A(elm.Resistor().at((xRf, yRf)).right().length(2.2).label('R17  10k', loc='top'))
v33(r17.end)
pins('R17', p1='REF', p2='V33'); pins('R18', p1='GND', p2='REF')
text((xRf - 0.2, yRf + 0.05), 'REF\n≈ 1,05 V', fontsize=FS - 2, halign='right', valign='center')

o2 = u1b.out
yO2 = o2[1]
xO2 = o2[0] + 0.6
wire(o2, (xO2, yO2)); dot((xO2, yO2))
yF2 = yO + 1.9 + 0.62
wire((xS2, yO), (xS2, yF2))
A(elm.Resistor().at((xS2, yF2)).right().tox(xO2).label('R20  470k  (isteresi)', loc='top'))
wire((xO2, yF2), (xO2, yO2))
pins('R20', p1='STR', p2='OUT2')
xR19 = xO2 + 1.0
wire((xO2, yO2), (xR19, yO2)); dot((xR19, yO2))
r19 = A(elm.Resistor().at((xR19, yO2)).up().length(1.6).label('R19\n10k', loc='bot'))
v33(r19.end)
pins('R19', p1='V33', p2='OUT2')
r8 = A(elm.Resistor().at((xR19, yO2)).right().label('R8  100', loc='bot'))
pins('R8', p1='OUT2', p2='RX')
xRX = r8.end[0] + 0.5
wire(r8.end, (xRX, yO2)); dot((xRX, yO2))
c3 = A(elm.Capacitor().at((xRX, yO2)).down().length(1.6).label('C3\n100p', loc='bot'))
gnd(c3.end)
pins('C3', p1='GND', p2='RX')

# --- J2 verso la scheda ESP32 ------------------------------------------------------
xJ = xRX + 3.6
j2 = A(elm.Header(rows=5, pinspacing=1.0, shownumber=False,
                  pinsright=['1  THR', '2  3V3', '3  RX', '4  TX', '5  GND'], pinfontsizeright=FS - 0.5)
       .right().anchor('pin3').at((xJ, yO2)).label('J2\nverso ESP32', loc='top', fontsize=FS))
pins('J2', p1='THR', p2='V33', p3='RX', p4='TX', p5='GND')
wire((xRX, yO2), j2.absanchors['pin3'])
jp = {i: j2.absanchors[f'pin{i}'] for i in range(1, 6)}
xJl = xJ - 0.7
for i, name in ((1, 'THR'), (2, '3V3'), (4, 'TX')):
    wire(jp[i], (xJl, jp[i][1])); tag((xJl, jp[i][1]), name, direction='left')
wire(jp[5], (xJ - 0.4, jp[5][1]), (xJ - 0.4, jp[5][1] - 0.4)); gnd((xJ - 0.4, jp[5][1] - 0.4))

# ===================== RIGA 2: trasmissione ===================================
y2 = yB - 3.4                                   # quota del binario VBT della riga 2
x2 = 3.0
tag((x2, y2), 'VBT', direction='left')
xP15, xP12 = x2 + 0.8, x2 + 3.2
wire((x2, y2), (xP12, y2)); dot((xP15, y2))
r12 = A(elm.Resistor().at((xP12, y2)).down().length(2.4).label('R12\n100\n1206', loc='bot'))
r15 = A(elm.Resistor().at((xP15, y2)).down().length(1.6).label('R15\n100\n1206', loc='top'))
pins('R12', p1='VBT', p2='LD'); pins('R15', p1='VBT', p2='JMP')
yJ3a = r15.end[1] - 0.35
wire(r15.end, (xP15, yJ3a)); dot((xP15, yJ3a), open_=True)
yJ3b = yJ3a - 0.45
dot((xP15, yJ3b), open_=True)
yLD = r12.end[1]
wire((xP15, yJ3b), (xP15, yLD), (xP12, yLD)); dot((xP12, yLD))
text((xP15 - 2.75, (yJ3a + yJ3b) / 2), 'J3 «TX+»\naperto', fontsize=FS - 1.5, valign='center')
pins('J3', p1='LD', p2='JMP')
q1 = A(elm.AnalogNFet().right().anchor('drain').at((xP12, yLD))
       .label('Q1\nAO3422', loc='left', ofst=(0.0, 0.0), fontsize=FS))
pins('Q1', p1='GATE', p2='GND', p3='LD')
gnd(q1.source)
text((q1.gate[0] - 0.05, q1.gate[1] + 0.2), 'G', fontsize=FS - 2.5)
text((xP12 + 0.15, yLD - 0.05), 'D', fontsize=FS - 2.5, valign='top')
text((xP12 + 0.15, q1.source[1] + 0.05), 'S', fontsize=FS - 2.5, valign='bottom')

xG = q1.gate[0] + 0.9
yG = q1.gate[1]
wire(q1.gate, (xG, yG)); dot((xG, yG))
r21 = A(elm.Resistor().at((xG, yG)).down().length(1.6).label('R21\n220k', loc='bot'))
gnd(r21.end)
xD7 = xG + 1.4
wire((xG, yG), (xD7, yG)); dot((xD7, yG))
d7 = A(elm.Schottky().at((xD7, yG)).down().length(1.6).reverse().label('D7\nBAT54WS', loc='bot'))
gnd(d7.end)
pins('R21', p1='GATE', p2='GND'); pins('D7', p1='GATE', p2='GND')   # catodo sul gate
xNA = xD7 + 3.0
c7 = A(elm.Capacitor().at((xD7, yG)).right().tox(xNA).label('C7  4,7n', loc='top'))
pins('C7', p1='NA', p2='GATE')
dot((xNA, yG))
r11 = A(elm.Resistor().at((xNA, yG)).up().length(1.6).label('R11\n2,2k', loc='bot'))
v33(r11.end)
pins('R11', p1='V33', p2='NA')
q2 = A(elm.BjtNpn().right().reverse().anchor('collector').at((xNA, yG - 0.9))
       .label('Q2\nMMBT3904', loc='left', ofst=(-0.15, 0.0), fontsize=FS))
wire((xNA, yG), q2.collector)
gnd(q2.emitter)
pins('Q2', p1='Q2B', p2='GND', p3='NA')
r10 = A(elm.Resistor().at(q2.base).right().label('R10  4,7k', loc='top'))
pins('R10', p1='Q2B', p2='TX')
xTX = r10.end[0] + 0.6
wire(r10.end, (xTX, q2.base[1])); dot((xTX, q2.base[1]))
r9 = A(elm.Resistor().at((xTX, q2.base[1])).up().length(1.6).label('R9\n10k', loc='bot'))
v33(r9.end)
pins('R9', p1='TX', p2='V33')
wire((xTX, q2.base[1]), (xTX + 0.8, q2.base[1]))
tag((xTX + 0.8, q2.base[1]), 'TX', direction='right')

# --- alimentazione di U1 --------------------------------------------------------
xU = xTX + 4.6
yU = y2 - 0.8
u1c = A(elm.Ic(pins=[elm.IcPin(name='', pin='8', side='top', anchorname='VCC'),
                     elm.IcPin(name='', pin='4', side='bot', anchorname='GND')],
               size=(1.6, 1.6), pinspacing=1.0, leadlen=0.6)
        .right().at((xU, yU - 1.6)).label('U1C\nLM393', fontsize=FS - 0.5, loc='center'))
pins('U1', p8='V33', p4='GND')
pv, pg = u1c.absanchors['VCC'], u1c.absanchors['GND']
yTop = pv[1] + 0.5
wire(pv, (pv[0], yTop)); dot((pv[0], yTop))
v33((pv[0], yTop))
xC4 = pv[0] + 1.6
wire((pv[0], yTop), (xC4, yTop))
c4 = A(elm.Capacitor().at((xC4, yTop)).down().toy(pg[1] - 0.5).label('C4\n100n', loc='bot'))
wire(pg, (pg[0], pg[1] - 0.5), (xC4, pg[1] - 0.5)); dot((pg[0], pg[1] - 0.5))
gnd((pg[0], pg[1] - 0.5))
pins('C4', p1='V33', p2='GND')

# --- note e titolo ----------------------------------------------------------------
yNote = min(q1.source[1], q2.emitter[1]) - 2.2
notes = (
    'RX: il comparatore U1A confronta il bus (VX) con la soglia THR; ogni bit "0" (~34 µs, bus ~2-5 V più basso)\n'
    'scarica C6 attraverso D5 e U1B allunga l\'impulso a ~100 µs, così la UART dell\'ESP32 (9600 8N1) legge i byte.\n'
    'TX: TX basso per 34 µs → Q2 si spegne → il fronte passa da C7 → Q1 carica il bus con R12 (100 Ω, ~220 mA).\n'
    'C7 + R21 limitano il carico a ~1,2 ms anche se TX restasse basso per un guasto. J3 chiuso: carico 50 Ω.\n'
    'Su VBT nessun condensatore (il partitore deve seguire i bit). U1 è alimentato dal 3V3 dell\'ESP32.'
)
text((0.0, yNote), notes, fontsize=FS - 1, valign='top')
text((0.0, yA + 5.3),
     'SCS-FE1 v3 — front-end per il bus SCS (BTicino)  ·  schema elettrico',
     fontsize=FS + 4, valign='bottom')
text((0.0, yA + 4.75),
     'generato da hardware/pcb/gen_schematic.py e controllato contro la netlist NETS di gen_board.py '
     '(la stessa dei Gerber)  ·  CERN-OHL-P-2.0',
     fontsize=FS - 1.5, valign='top')

check_nets()
for ext, kw in (('svg', {}), ('pdf', {}), ('png', {'dpi': 160})):
    d.save(OUT + '.' + ext, transparent=False, **kw)
print('salvato', os.path.basename(OUT) + '.svg/.pdf/.png')
