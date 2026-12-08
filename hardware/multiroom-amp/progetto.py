# -*- coding: utf-8 -*-
"""
progetto.py — dati della scheda AMP504 (nodo multiroom per la scatola 504):
  XIAO ESP32-S3 -> PCM5102A (I2S) -> somma L+R -> TPA3118D2 (BTL, 1 canale) -> diffusore 22 ohm
  alimentazione 24 V DC: PTC + diodo serie + TVS, buck AP63205 (5 V), LDO 3,3 V per il DAC.
Il motore (sbroglio, controlli, Gerber, BOM/CPL) e' in gen_amp.py.

Convenzioni: coordinate in mm, origine in basso a sinistra, Y verso l'ALTO,
rotazioni antiorarie, vista dal lato componenti.
"""
import math

BOARD_NAME = 'AMP504'
PREFIX = 'amp504'
BW, BH = 44.0, 52.0          # mm: sta dietro i 2 moduli liberi della 504 (interno ~127 x 69 mm)
MARGIN = 0.4                 # margine rame dal bordo
CORNER_R = 2.0               # raggio degli angoli


# ============================================================================
#  IMPRONTE GENERATE (quelle KiCad gia' presenti sono in ../pcb/footprints)
#  Tutte in vista reale (Y in alto). Pad: dict come quelli di _parse_fp.
# ============================================================================
SMD = ['F.Cu', 'F.Paste', 'F.Mask']
THT = ['*.Cu', '*.Mask']

def _pad(num, x, y, w, h, shape='roundrect', typ='smd', drill=None, sides=None, **kw):
    d = dict(num=str(num), typ=typ, shape=shape, x=x, y=y, rot=0.0, w=w, h=h, drill=drill,
             sides=list(sides or (SMD if typ == 'smd' else THT)))
    d.update(kw)
    return d

def _line(x1, y1, x2, y2, w=0.12):
    return ('line', x1, y1, x2, y2, w)

def _rect_silk(x1, y1, x2, y2, w=0.12):
    return [_line(x1, y1, x2, y1, w), _line(x2, y1, x2, y2, w),
            _line(x2, y2, x1, y2, w), _line(x1, y2, x1, y1, w)]

def fp_two(cx, w, h, body_w, body_h, polar=None, sm=0.2):
    """2 pad lungo X (pad 1 a sinistra). polar: 'K' barra di catodo, '+' segno piu' a sinistra"""
    def make():
        silk = []
        yb = max(h / 2.0, body_h / 2.0) + sm
        xl = cx - w / 2.0 - 0.25           # silk solo fuori dai pad
        if body_w / 2.0 < cx - w / 2.0 - 0.3:
            xi = cx - w / 2.0 - 0.25
            silk += [_line(-xi, yb, xi, yb), _line(-xi, -yb, xi, -yb)]
        else:
            silk += [_line(-0.25, yb, 0.25, yb), _line(-0.25, -yb, 0.25, -yb)]
        if polar == 'K':                    # barra di catodo fuori dal pad 1
            silk += [_line(xl, -yb, xl, yb), _line(xl, yb, xl + 0.0, yb)]
        elif polar == '+':
            px = -cx - w / 2.0 - 0.6
            silk += [_line(px - 0.4, yb + 0.5, px + 0.4, yb + 0.5), _line(px, yb + 0.1, px, yb + 0.9)]
        return {'pads': [_pad(1, -cx, 0, w, h), _pad(2, cx, 0, w, h)], 'silk': silk}
    return make

def fp_cp63():
    """condensatore polimerico/elettrolitico SMD D6.3 (come KiCad CP_Elec_6.3x7.7): pad 1 = +"""
    s = 3.3; c = 1.6
    silk = [_line(-s + c, s, s, s), _line(s, s, s, 1.0), _line(s, -1.0, s, -s), _line(s, -s, -s + c, -s),
            _line(-s + c, s, -s, s - c), _line(-s, s - c, -s, 1.0),
            _line(-s, -1.0, -s, -s + c), _line(-s, -s + c, -s + c, -s),
            _line(-4.6, 2.0, -3.6, 2.0), _line(-4.1, 1.5, -4.1, 2.5)]      # "+"
    return {'pads': [_pad(1, -2.7, 0, 3.3, 1.6), _pad(2, 2.7, 0, 3.3, 1.6)], 'silk': silk}

def fp_sot23_6():
    """TSOT-23-6 / SOT-23-6 (KiCad): pin 1 in alto a sinistra, 1-3 a sinistra dall'alto, 4-6 a destra dal basso"""
    pads = []
    for k, y in enumerate((0.95, 0.0, -0.95)):
        pads.append(_pad(k + 1, -1.1375, y, 1.325, 0.6))
    for k, y in enumerate((-0.95, 0.0, 0.95)):
        pads.append(_pad(k + 4, 1.1375, y, 1.325, 0.6))
    silk = [_line(-0.45, 1.6, 0.8, 1.6), _line(-0.8, -1.6, 0.8, -1.6), _line(-1.95, 1.6, -1.5, 1.6)]
    return {'pads': pads, 'silk': silk}

def fp_so(n, px, pw, ph, pitch, ep=None, body_x=None, body_y=None):
    """SO/TSSOP/HTSSOP stile KiCad: pin 1 in alto a sinistra, 1..n/2 sul lato sinistro dall'alto,
    n/2+1..n sul destro dal basso. ep = (mask_w, mask_h, cu_w, cu_h, paste_windows)"""
    def make():
        half = n // 2
        y0 = (half - 1) * pitch / 2.0
        pads = []
        for k in range(half):
            pads.append(_pad(k + 1, -px, y0 - k * pitch, pw, ph))
        for k in range(half):
            pads.append(_pad(half + k + 1, px, -y0 + k * pitch, pw, ph))
        if ep:
            mw, mh, cw, chh, wins = ep
            pads.append(_pad(n + 1, 0, 0, mw, mh, shape='rect', paste_win=wins))
            pads.append(_pad('%dC' % (n + 1), 0, 0, cw, chh, shape='rect', sides=['F.Cu']))
        by = (body_y or (y0 * 2 + 1.0)) / 2.0
        bx = (body_x or (2 * px - pw - 0.4)) / 2.0
        silk = [_line(-bx, by, bx, by), _line(-bx, -by, bx, -by),
                _line(-px - pw / 2.0, y0 + ph / 2.0 + 0.35, -px + pw / 2.0, y0 + ph / 2.0 + 0.35)]
        return {'pads': pads, 'silk': silk}
    return make

def fp_xiao():
    """Seeed XIAO (ESP32-S3) su pin header: 2 file da 7, passo 2,54, interasse 15,24, foro 1,0.
    Pin XIAO: 1..7 = D0..D6 (sinistra, dall'alto), 8..14 = D7, D8, D9, D10, 3V3, GND, 5V (destra, dal basso).
    USB-C in alto."""
    pads = []
    for k in range(7):
        pads.append(_pad(k + 1, -7.62, 7.62 - k * 2.54, 1.7, 1.7,
                         shape=('rect' if k == 0 else 'circle'), typ='thru_hole', drill=1.0))
    for k in range(7):
        pads.append(_pad(k + 8, 7.62, -7.62 + k * 2.54, 1.7, 1.7, shape='circle', typ='thru_hole', drill=1.0))
    W, H = 17.8 / 2.0, 21.0 / 2.0
    # solo gli angoli del profilo (sotto la XIAO ci sono componenti SMD bassi)
    silk = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            silk += [_line(sx * W, sy * H, sx * (W - 2.0), sy * H), _line(sx * W, sy * H, sx * W, sy * (H - 2.0))]
    silk += [_line(-4.5, H, -4.5, H - 1.2), _line(4.5, H, 4.5, H - 1.2), _line(-4.5, H - 1.2, 4.5, H - 1.2)]  # USB
    return {'pads': pads, 'silk': silk}


def fp_0402():
    """0402 (come KiCad C_0402_1005Metric, pad 0,56 x 0,62 a +-0,48), senza serigrafia"""
    return {'pads': [_pad(1, -0.48, 0, 0.56, 0.62), _pad(2, 0.48, 0, 0.56, 0.62)], 'silk': []}

GEN_FP = {
    'C0402': fp_0402,
    'C0805': fp_two(0.95, 1.0, 1.45, 2.0, 1.25),
    'IND6045': fp_two(2.25, 1.7, 5.7, 6.0, 6.0, sm=0.08),       # Sunlord SWPA6045: a 2,8 b 1,7 c 5,7 (datasheet)
    'IND4020': fp_two(1.5, 1.1, 3.7, 4.0, 4.0, sm=0.08),        # Sunlord SWPA4020: a 1,9 b 1,1 c 3,7
    'F1812': fp_two(2.15, 1.3, 3.4, 4.5, 3.2),
    'SOD123': fp_two(1.65, 0.9, 1.2, 2.7, 1.6, polar='K'),
    'CP63': fp_cp63,
    'TSOT26': fp_sot23_6,
    'TSSOP20': fp_so(20, 2.8625, 1.525, 0.4, 0.65, body_x=4.4, body_y=6.5),
    # TPA3118D2 DAP0032C: land TI (32x 1,5 x 0,45 a 7,5 mm), thermal pad 3,04 x 3,74 (maschera,
    # pasta in 4 finestre), rame 5,2 x 10 sotto maschera con le vie termiche
    'HTSSOP32': fp_so(32, 3.75, 1.5, 0.45, 0.65,
                      ep=(3.04, 3.74, 5.2, 10.0,
                          [(-0.78, 0.95, 1.3, 1.6), (0.78, 0.95, 1.3, 1.6),
                           (-0.78, -0.95, 1.3, 1.6), (0.78, -0.95, 1.3, 1.6)]),
                      body_x=6.1, body_y=11.0),
    'XIAO': fp_xiao,
}

# altezza massima dei componenti (mm), per il controllo "sotto la XIAO"
PART_H = {'R': 0.55, 'C': 0.9, 'C0402': 0.55, 'C0805': 1.45, 'R1206': 0.7, 'C1206': 1.8, 'TSSOP20': 1.2,
          'Q': 1.2, 'TSOT26': 1.1, 'SOD123': 1.35, 'DSMA': 2.4, 'DSMB': 2.4, 'F1812': 1.5,
          'CP63': 8.0, 'IND6045': 4.5, 'IND4020': 2.0, 'HTSSOP32': 1.2}
UNDER_XIAO_MAX_H = 1.5        # header maschio: distanziale 2,5 mm tra le schede

PART_FP = {
    'R': 'R_0603_1608Metric', 'C': 'C_0603_1608Metric', 'R1206': 'R_1206_3216Metric',
    'C1206': 'R_1206_3216Metric', 'C0805': 'C0805', 'C0402': 'C0402',
    'DSMA': 'D_SMA', 'DSMB': 'D_SMB', 'Q': 'SOT-23',
    'SOD123': 'SOD123', 'CP63': 'CP63', 'TSOT26': 'TSOT26', 'TSSOP20': 'TSSOP20',
    'HTSSOP32': 'HTSSOP32', 'IND6045': 'IND6045', 'IND4020': 'IND4020', 'F1812': 'F1812',
    'KF350': 'TerminalBlock_Phoenix_PT-1,5-2-3.5-H_1x02_P3.50mm_Horizontal',
    'XIAO': 'XIAO',
}

# ----------------------------------------------------------------------------
#  ROTAZIONE NEL CPL = rotazione del Gerber + offset del footprint JLC.
#  Verificati il 2026-12-08 sull'anteprima "EasyEDA Library" delle pagine JLCPCB
#  dei componenti usati (pin 1 del footprint JLC, vista dall'alto):
#    AP63205 (TSOT-23-6), PCM5102A (TSSOP-20), TPA3118D2 (HTSSOP-32): pin in RIGHE,
#        pin 1 in basso a sinistra        -> +270 rispetto a KiCad (pin in colonne)
#    XC6206 (SOT-23-3): pin 1 in basso a destra, pin 3 a sinistra -> +180
#    SS34 (SMA), SMBJ24A (SMB), B5819W (SOD-123): pad 1 = catodo a sinistra -> 0
#    polimerico 100 uF: pad 1 = + a sinistra -> 0
# ----------------------------------------------------------------------------
CPL_ROT_FIX = {'TSOT26': 270, 'TSSOP20': 270, 'HTSSOP32': 270, 'Q': 180}

def _jlc_rows(n, pitch, row_y):
    """footprint JLC 'a righe': pin 1 in basso a sinistra, 1..n/2 in basso da sinistra,
    n/2+1..n in alto da destra (cosi' appare nell'anteprima EasyEDA)"""
    def make():
        half = n // 2; x0 = (half - 1) * pitch / 2.0; pads = []
        for k in range(half):
            pads.append(_pad(k + 1, -x0 + k * pitch, -row_y, 0.4, 1.0))
        for k in range(half):
            pads.append(_pad(half + k + 1, x0 - k * pitch, row_y, 0.4, 1.0))
        return {'pads': pads, 'silk': []}
    return make

def _jlc_sot23():
    # XC6206 su JLC: pin 1 in basso a destra, pin 2 in alto a destra, pin 3 a sinistra
    return {'pads': [_pad(1, 1.0, -0.95, 1, 0.6), _pad(2, 1.0, 0.95, 1, 0.6), _pad(3, -1.0, 0, 1, 0.6)], 'silk': []}

def _jlc_two_left1():
    return {'pads': [_pad(1, -2.0, 0, 1, 1), _pad(2, 2.0, 0, 1, 1)], 'silk': []}

JLC_REF = {
    'JLC_TSOT26': _jlc_rows(6, 0.95, 1.2),
    'JLC_TSSOP20': _jlc_rows(20, 0.65, 2.9),
    'JLC_HTSSOP32': _jlc_rows(32, 0.65, 3.75),
    'JLC_SOT23_BR': _jlc_sot23,
    'JLC_K_LEFT': _jlc_two_left1,
}

# parte polarizzata -> (tipo, riferimento JLC osservato)
CPL_CHECK = {
    'U1': ('TSOT26', 'JLC_TSOT26'),
    'U2': ('Q', 'JLC_SOT23_BR'),
    'U3': ('TSSOP20', 'JLC_TSSOP20'),
    'U4': ('HTSSOP32', 'JLC_HTSSOP32'),
    'D1': ('DSMA', 'JLC_K_LEFT'),
    'D2': ('DSMB', 'JLC_K_LEFT'),
    'D3': ('SOD123', 'JLC_K_LEFT'),
    'C1': ('CP63', 'JLC_K_LEFT'),
}

THT_REFS = ('J1', 'J2')          # montati da JLCPCB (servizio THT)
NOT_ASSEMBLED = ('U5',)          # XIAO: la salda l'utente (pin header)
# connettori THT nel CPL: (footprint JLC, centro, rotazione); calcolati in tht_cpl()
J1_XY = (39.3, 2.4)
J2_XY = (39.3, 15.0)
THT_CPL = {
    'J1': ('CONN-TH_P3.50_KF350-3.5-2P', (J1_XY[0], J1_XY[1] + 1.75), 90),
    'J2': ('CONN-TH_P3.50_KF350-3.5-2P', (J2_XY[0], J2_XY[1] + 1.75), 90),
}

# ============================================================================
#  PIAZZAMENTO   (ref, tipo, x, y, rot)
# ============================================================================
XIAO_XY = (9.5, 41.3)
U3_XY = (9.5, 40.6)
U4_XY = (17.5, 16.0)

PLACE = [
    # --- ingresso 24 V e protezioni (in alto a destra) ---
    # --- ingresso 24 V e protezioni (in basso a destra, vicino allo stadio di potenza) ---
    ('J1',  'KF350',   J1_XY[0], J1_XY[1], 90),   # 1 = +24 V (sotto), 2 = GND (sopra); cavo da destra
    ('F1',  'F1812',   30.5, 2.6, 0),             # PTC 0,5 A: 1 = VF (sinistra), 2 = VRAW (destra)
    ('D1',  'DSMA',    23.8, 2.4, 0),             # SS34 serie: K a sinistra (VIN), A a destra (VF)
    ('D2',  'DSMB',    27.0, 26.9, 0),            # SMBJ24A sul bus VIN che sale al buck: K a sinistra
    ('C1',  'CP63',    8.0, 3.8, 180),            # 100 uF 35 V polimerico (bulk): + a DESTRA, VIN lungo il bordo basso
    # --- buck 24 -> 5 V ---
    ('U1',  'TSOT26',  23.0, 44.0, 90),           # in basso FB EN VIN, in alto BST SW GND
    ('C2',  'C1206',   25.8, 44.0, 90),           # Cin 10 uF 50 V: 1 VIN (basso), 2 GND (alto)
    ('C3',  'C',       22.6, 46.7, 0),            # bootstrap 100 nF: 1 BST, 2 SW
    ('L1',  'IND4020', 24.5, 49.7, 0),            # 4,7 uH: 1 SW, 2 V5
    ('C4',  'C0805',   27.9, 49.6, 90),           # 22 uF: 1 GND (basso), 2 V5 (alto)
    ('C5',  'C0805',   30.0, 49.6, 90),
    ('D3',  'SOD123',  20.0, 50.8, 0),            # B5819W: K (sinistra) -> 5V XIAO, A <- V5
    # --- LDO 3,3 V per il DAC (sotto la XIAO, in alto) ---
    ('R1',  'R',       14.2, 50.6, 0),            # 10 ohm V5 -> V5F
    ('C7',  'C',       14.6, 44.9, 0),            # 10 uF ingresso LDO
    ('U2',  'Q',       13.8, 47.5, 0),            # XC6206: 1 GND, 2 VOUT (a sinistra), 3 VIN (destra)
    ('C8',  'C',       11.3, 46.4, 90),           # 1 uF uscita LDO
    # --- DAC PCM5102A (sotto la XIAO): pin 11-20 in alto (digitali), 1-10 in basso (analogici) ---
    ('U3',  'TSSOP20', U3_XY[0], U3_XY[1], 90),
    ('C15', 'C',       6.2, 46.0, 90),            # DVDD 100 nF
    ('C16', 'C',       7.9, 46.0, 90),            # LDOO 100 nF
    ('R5',  'R',       9.6, 46.0, 90),            # XSMT pull-down 10k
    ('C9',  'C',       5.55, 35.4, 90),            # CPVDD 100 nF
    ('C10', 'C',       4.15, 35.4, 90),            # CPVDD 10 uF
    ('C11', 'C',       7.9, 34.6, 0),             # flying cap 2,2 uF CAPP-CAPM
    ('C12', 'C',       10.0, 34.6, 90),           # VNEG 2,2 uF
    ('C13', 'C',       12.4, 35.4, 90),           # AVDD 100 nF
    ('C14', 'C',       13.9, 35.4, 90),           # AVDD 10 uF
    ('R6',  'R',       9.0, 31.6, 90),            # 470 ohm OUTL
    ('R7',  'R',       11.0, 31.6, 90),           # 470 ohm OUTR
    ('C17', 'C',       7.2, 29.6, 90),            # 2,2 nF NL
    ('C18', 'C',       12.8, 29.6, 90),           # 2,2 nF NR
    ('R8',  'R',       9.0, 28.2, 90),            # 22k NL -> NSUM
    ('R9',  'R',       11.0, 28.2, 90),           # 22k NR -> NSUM
    ('R10', 'R',       10.0, 25.4, 0),            # NSUM -> GND: fissa il tetto di potenza (vedi DIFFUSORE_OHM)
    # --- ingresso e controlli del TPA3118 (a sinistra del chip) ---
    # colonna A allineata ai pin (pad di segnale verso il chip, massa verso l'esterno)
    ('C21', 'C',       10.8, 18.65, 0),            # RINP+RINN (uniti) -> 1 uF -> GND (canale destro non usato)
    ('C24', 'C',       10.8, 17.35, 0),            # GVDD (+ PLIMIT, uniti) -> 1 uF -> GND
    ('R19', 'R',       10.8, 16.1, 0),            # GAIN 5,6k -> GND (20 dB, master)
    ('C19', 'C',       10.5, 14.8, 0),            # 1 uF NSUM -> LINP
    ('C20', 'C',       7.6, 14.1, 0),             # 1 uF NREF -> LINN
    ('R11', 'R',       4.8, 14.1, 0),             # NREF -> GND: stessa impedenza vista da LINP
    ('R15', 'R',       7.6, 12.2, 0),             # MUTE pull-down 100k
    ('R13', 'R',       14.6, 23.2, 180),          # SDZ pull-down 4,7k (GPIO44 ha il pull-up al reset)
    # --- amplificatore ---
    ('U4',  'HTSSOP32', U4_XY[0], U4_XY[1], 0),
    ('R20', 'R',       20.4, 8.2, 90),            # AVCC 10 ohm: 1 VIN (basso), 2 AVCC (alto)
    ('C25', 'C0805',   18.6, 8.6, 90),            # AVCC 1 uF 50 V: 1 GND (basso), 2 AVCC (alto)
    ('C26', 'C',       16.7, 8.6, 90),            # AVCC 100 nF
    ('C27', 'C',       23.6, 11.3, 180),          # PVCC (18/19) 100 nF: 2 = VIN (sinistra)
    ('C28', 'C',       23.6, 9.75, 180),          # PVCC (18/19) 1 nF
    ('C29', 'C1206',   23.3, 7.3, 0),             # PVCC 10 uF 50 V: 1 VIN (sinistra)
    ('C30', 'C',       23.2, 22.3, 0),            # PVCC (31/32) 100 nF: 1 VIN (sinistra)
    ('C31', 'C',       23.2, 23.65, 0),            # PVCC (31/32) 1 nF
    # bootstrap 0402 in un'unica colonna, ognuno davanti alla sua coppia di pin
    ('C32', 'C0402',   22.75, 13.4, 90),          # BSNL (basso) - OUTNL (alto)
    ('C33', 'C0402',   22.75, 15.35, 90),         # OUTPL (basso) - BSPL (alto)
    ('C34', 'C0402',   22.75, 17.3, 90),          # BSNR (basso) - OUTNR (alto)
    ('C35', 'C0402',   22.75, 19.25, 90),         # OUTPR (basso) - BSPR (alto)
    ('L2',  'IND6045', 29.2, 20.5, 0),            # 22 uH OUTPL -> SPKP
    ('L3',  'IND6045', 29.2, 13.5, 0),            # 22 uH OUTNL -> SPKN
    ('C36', 'C0805',   34.2, 21.8, 90),           # 470 nF SPKP -> GND
    ('C37', 'C0805',   34.2, 12.2, 90),           # 470 nF SPKN -> GND
    ('J2',  'KF350',   J2_XY[0], J2_XY[1], 90),   # 1 = SPK- (sotto), 2 = SPK+ (sopra)
    # --- modulo ---
    ('U5',  'XIAO',    XIAO_XY[0], XIAO_XY[1], 0),
]

# ============================================================================
#  NETLIST
# ============================================================================
def _u4_gnd():
    return [('U4', p) for p in ('1', '9', '13', '14', '15', '22', '25', '28', '33', '33C')]

NETS = {
    # alimentazione
    'VRAW':  [('J1', '1'), ('F1', '2')],
    'VF':    [('F1', '1'), ('D1', '2')],
    'VIN':   [('D1', '1'), ('D2', '1'), ('C1', '1'), ('C2', '1'), ('U1', '2'), ('U1', '3'),
              ('R20', '1'), ('C27', '2'), ('C28', '2'), ('C29', '1'), ('C30', '1'), ('C31', '1'),
              ('U4', '18'), ('U4', '19'), ('U4', '31'), ('U4', '32')],
    'SW':    [('U1', '5'), ('C3', '2'), ('L1', '1')],
    'BST':   [('U1', '6'), ('C3', '1')],
    'V5':    [('L1', '2'), ('C4', '2'), ('C5', '2'), ('U1', '1'), ('D3', '2'), ('R1', '1')],
    'V5X':   [('D3', '1'), ('U5', '14')],
    'V5F':   [('R1', '2'), ('C7', '1'), ('U2', '3')],
    'V33A':  [('U2', '2'), ('C8', '2'), ('U3', '1'), ('U3', '8'), ('U3', '20'),
              ('C9', '2'), ('C10', '2'), ('C13', '2'), ('C14', '2'), ('C15', '1')],
    # DAC
    'BCK':   [('U5', '10'), ('U3', '13')],
    'LRCK':  [('U5', '4'), ('U3', '15')],
    'DIN':   [('U5', '11'), ('U3', '14')],
    'XSMT':  [('U5', '3'), ('U3', '17'), ('R5', '1')],
    'LDOO':  [('U3', '18'), ('C16', '1')],
    'CAPP':  [('U3', '2'), ('C11', '1')],
    'CAPM':  [('U3', '4'), ('C11', '2')],
    'VNEG':  [('U3', '5'), ('C12', '2')],
    'OUTL':  [('U3', '6'), ('R6', '2')],
    'OUTR':  [('U3', '7'), ('R7', '2')],
    'NL':    [('R6', '1'), ('C17', '2'), ('R8', '2')],
    'NR':    [('R7', '1'), ('C18', '2'), ('R9', '2')],
    'NSUM':  [('R8', '1'), ('R9', '1'), ('R10', '2'), ('C19', '1')],
    'LINP':  [('C19', '2'), ('U4', '10')],
    'LINN':  [('U4', '11'), ('C20', '2')],
    'NREF':  [('C20', '1'), ('R11', '2')],
    # controlli TPA (GPIO diretti, pull-down sulla scheda)
    'SDZ':   [('U5', '8'), ('R13', '2'), ('U4', '2')],
    'FAULTZ': [('U5', '9'), ('U4', '3')],
    'MUTE':  [('U5', '5'), ('R15', '2'), ('U4', '12')],
    'RIN':   [('U4', '4'), ('U4', '5'), ('C21', '2')],
    'GVDD':  [('U4', '6'), ('U4', '7'), ('C24', '2')],
    'GAIN':  [('U4', '8'), ('R19', '2')],
    'AVCC':  [('U4', '17'), ('R20', '2'), ('C25', '2'), ('C26', '2')],
    # stadio di uscita
    'BSNL':  [('U4', '20'), ('C32', '1')],
    'OUTNL': [('U4', '21'), ('C32', '2'), ('L3', '1')],
    'OUTPL': [('U4', '23'), ('C33', '1'), ('L2', '1')],
    'BSPL':  [('U4', '24'), ('C33', '2')],
    'BSNR':  [('U4', '26'), ('C34', '1')],
    'OUTNR': [('U4', '27'), ('C34', '2')],
    'OUTPR': [('U4', '29'), ('C35', '1')],
    'BSPR':  [('U4', '30'), ('C35', '2')],
    'SPKP':  [('L2', '2'), ('C36', '2'), ('J2', '2')],
    'SPKN':  [('L3', '2'), ('C37', '2'), ('J2', '1')],
    'GND':   [('J1', '2'), ('D2', '2'), ('C1', '2'), ('C2', '2'), ('U1', '4'), ('C4', '1'), ('C5', '1'),
              ('C7', '2'), ('U2', '1'), ('C8', '1'), ('U5', '13'),
              ('U3', '3'), ('U3', '9'), ('U3', '10'), ('U3', '11'), ('U3', '12'), ('U3', '16'), ('U3', '19'),
              ('C9', '1'), ('C10', '1'), ('C12', '1'), ('C13', '1'), ('C14', '1'), ('C15', '2'), ('C16', '2'),
              ('R5', '2'), ('C17', '1'), ('C18', '1'), ('R10', '1'), ('R11', '1'),
              ('R13', '1'), ('R15', '1'), ('C21', '1'), ('C24', '1'), ('R19', '1'), ('C25', '1'), ('C26', '1'), ('C27', '1'), ('C28', '1'),
              ('C29', '2'), ('C30', '2'), ('C31', '2'), ('C36', '1'), ('C37', '1')] + _u4_gnd(),
}
PLANE_NET = 'GND'

# larghezze piste (mm)
W_SIG = 0.25
NET_WIDTH = {'VRAW': 1.0, 'VF': 1.0, 'VIN': 0.8, 'SW': 0.6, 'V5': 0.6, 'V5X': 0.5,
             'OUTPL': 0.6, 'OUTNL': 0.6, 'SPKP': 0.8, 'SPKN': 0.8, 'AVCC': 0.4,
             'V5F': 0.4, 'V33A': 0.35, 'BST': 0.4}
# larghezza massima delle piste che partono dai pad a passo fine
PAD_WMAX = {'U4': 0.3, 'U3': 0.25}

# pad di massa che NON ricevono una via automatica (collegati a mano al thermal pad)
NO_DROP = set(_u4_gnd())
GND_HEAVY = {('D2', '2'), ('C1', '2'), ('C29', '2'), ('C36', '1'), ('C37', '1'), ('C4', '1'), ('C5', '1'),
             ('C2', '2'), ('U1', '4')}

# VIN: due gruppi (sotto: D1, C1, C27-C29, R20, PVCC 18/19; sopra: PVCC 31/32, C30, C31, TVS, buck)
# uniti dal tratto fatto a mano in manual_routes() che passa sotto le uscite su B.Cu
CUSTOM_PAIRS = {
    'VIN': [(('D1', '1'), ('C1', '1')), (('D1', '1'), ('C29', '1')), (('C29', '1'), ('R20', '1')),
            (('C29', '1'), ('C28', '2')), (('C28', '2'), ('C27', '2')), (('C27', '2'), ('U4', '18')),
            (('U4', '18'), ('U4', '19')),
            (('C30', '1'), ('U4', '32')), (('U4', '32'), ('U4', '31')), (('C30', '1'), ('C31', '1')),
            (('C31', '1'), ('D2', '1')), (('D2', '1'), ('C2', '1')), (('C2', '1'), ('U1', '3')),
            (('U1', '3'), ('U1', '2'))],
    'MUTE': [(('R15', '2'), ('U5', '5'))],          # U4.12 -> R15 fatto a mano
}
ROUTE_ORDER = ['VRAW', 'VF', 'VIN', 'SW', 'BST', 'V5', 'V5X', 'SPKP', 'SPKN', 'AVCC',
               'RIN', 'GVDD', 'GAIN', 'LINP', 'NREF',
               'BCK', 'LRCK', 'DIN', 'XSMT', 'LDOO', 'CAPP', 'CAPM', 'VNEG', 'OUTL', 'OUTR',
               'NL', 'NR', 'NSUM', 'SDZ', 'FAULTZ', 'MUTE', 'V5F', 'V33A']
# fatte interamente a mano (manual_routes): bootstrap, uscite verso L2/L3, LINN
MANUAL_NETS = ['BSNL', 'BSPL', 'BSNR', 'BSPR', 'OUTNR', 'OUTPR', 'OUTNL', 'OUTPL', 'LINN']


# ============================================================================
#  PISTE E VIE FATTE A MANO (prima dello sbroglio automatico)
# ============================================================================
THERMAL_VIAS = ([(x, y) for x in (-1.8, -0.6, 0.6, 1.8) for y in (2.5, 3.7, -2.5, -3.7)] +
                [(x, y) for x in (-2.15, 2.15) for y in (-1.2, 0.0, 1.2)])

def manual_routes(P, wire, via):
    cx, cy = U4_XY
    # vie termiche nel rame del thermal pad (fuori dall'apertura della maschera: restano coperte)
    for (dx, dy) in THERMAL_VIAS:
        via('GND', cx + dx, cy + dy)
    # pin di massa del TPA3118 -> verso il thermal pad (piste dentro la fila dei pin)
    for p in ('1', '9', '13', '14', '15', '22', '25', '28'):
        x, y = P('U4', p)
        xin = cx - 2.0 if x < cx else cx + 2.0
        wire('GND', 'F.Cu', [(x, y), (xin, y)], 0.3)
    # lato destro: ogni pin di bootstrap/uscita dritto al suo condensatore 0402 (colonna x = 22,75)
    xc = P('C32', '1')[0]
    for net, p in (('BSNL', '20'), ('OUTNL', '21'), ('OUTPL', '23'), ('BSPL', '24'),
                   ('BSNR', '26'), ('OUTNR', '27'), ('OUTPR', '29'), ('BSPR', '30')):
        x, y = P('U4', p)
        wire(net, 'F.Cu', [(x, y), (xc, y)], 0.3)
    # OUTNL: dal bootstrap dritta a L3; OUTPL: sale nel corridoio tra bootstrap e induttori fino a L2
    (x, y) = P('C32', '2'); wire('OUTNL', 'F.Cu', [(x, y), (P('L3', '1')[0], y)], 0.6)
    (x, y) = P('C33', '1'); xl = P('L2', '1')[0]
    wire('OUTPL', 'F.Cu', [(x, y), (24.9, y), (25.4, y + 0.5), (25.4, 18.5), (xl, 18.5)], 0.6)
    # VIN tra i due gruppi PVCC: scende a destra dei bootstrap, passa SOTTO le uscite su B.Cu (3,6 mm)
    (x, y) = P('C30', '1')
    wire('VIN', 'F.Cu', [(x, y), (x, 21.1), (23.3, 21.1), (24.0, 20.4), (24.0, 16.0)], 0.8)
    via('VIN', 24.0, 16.0)
    wire('VIN', 'B.Cu', [(24.0, 16.0), (24.0, 12.8), (23.6, 12.4)], 0.8)
    via('VIN', 23.6, 12.4)
    (x, y) = P('C27', '2')
    wire('VIN', 'F.Cu', [(23.6, 12.4), (x, 12.4 - (23.6 - x)), (x, y)], 0.6)
    # LINN: esce dal pin 11 sopra MUTE, scende sotto C19 e arriva a C20
    (x, y) = P('U4', '11'); (xa, ya) = P('C20', '2')
    wire('LINN', 'F.Cu', [(x, y), (12.55, y), (12.075, 13.9), (xa, 13.9)], 0.25)
    # MUTE: esce dal pin 12 verso il basso, passa sotto C20 e arriva al pull-down R15
    (x, y) = P('U4', '12'); (xr, yr) = P('R15', '2')
    wire('MUTE', 'F.Cu', [(x, y), (12.85, y), (12.35, 13.225), (xr, 13.225), (xr, yr)], 0.25)
    # RINP+RINN e PLIMIT+GVDD: pin adiacenti uniti da un tratto verticale sul lato esterno dei pad
    for net, (pa, pb) in (('RIN', ('4', '5')), ('GVDD', ('6', '7'))):
        (xa, ya), (xb, yb) = P('U4', pa), P('U4', pb)
        wire(net, 'F.Cu', [(xa - 0.5, ya), (xb - 0.5, yb)], 0.25)


# ============================================================================
#  SERIGRAFIA, BOM, CPL
# ============================================================================
def fixed_labels(P):
    lab = [('AMP504 V1', 36.5, 33.0, 0, 1.2)]
    x1, y1 = P('J1', '1'); x2, y2 = P('J1', '2')
    lab += [('+24V', 34.85, y1 - 1.1, 0, 0.7), ('GND', 39.8, y2 + 2.1, 0, 0.8)]
    x1, y1 = P('J2', '1'); x2, y2 = P('J2', '2')
    lab += [('SPK-', 39.3, y1 - 3.0, 0, 0.8), ('SPK+', 39.3, y2 + 2.3, 0, 0.8)]
    return lab

# Diffusore: cambiano solo R10 (tetto di potenza) e R11 (stessa impedenza vista da LINP e LINN).
#   8  -> Dayton PC83-8 o altri da 8 ohm: 4,3 W massimi su 8 ohm (sui 22 ohm originali: 1,6 W)
#   22 -> diffusori BTicino originali da 22 ohm: 3,75 W massimi (NON usarla con casse da 8 ohm:
#         10 W su 8 ohm, induttori vicini alla saturazione)
DIFFUSORE_OHM = 8
R10_R11 = {8:  (('4.7k', 'C23162'), ('3.3k', 'C22978')),
           22: (('10k', 'C25804'), ('5.1k', 'C23186'))}

_BOM_BASE = [
    # commento, designatori, footprint, LCSC
    ('AP63205WU-7',        'U1',  'TSOT-23-6',  'C2071056'),
    ('XC6206P332MR-G',     'U2',  'SOT-23',     'C5446'),
    ('PCM5102APWR',        'U3',  'TSSOP-20',   'C107671'),
    ('TPA3118D2DAPR',      'U4',  'HTSSOP-32',  'C46497'),
    ('SS34',               'D1',  'SMA',        'C8678'),
    ('SMBJ24A',            'D2',  'SMB',        'C123819'),
    ('B5819W',             'D3',  'SOD-123',    'C8598'),
    ('BSMD1812-050-30V',   'F1',  '1812',       'C883141'),
    ('100uF 35V polymer',  'C1',  'D6.3x7.7',   'C19270709'),
    ('10uF 50V X5R',       'C2,C29', '1206',    'C13585'),
    ('100nF 50V',          'C3,C9,C13,C15,C16,C26,C27,C30', '0603', 'C14663'),
    ('22uF 25V',           'C4,C5', '0805',     'C45783'),
    ('10uF 10V',           'C7,C10,C14', '0603', 'C19702'),
    ('1uF 50V X5R',        'C8,C19,C20,C21,C24', '0603', 'C15849'),
    ('2.2uF 16V',          'C11,C12', '0603',   'C23630'),
    ('2.2nF 50V',          'C17,C18', '0603',   'C1604'),
    ('1uF 50V X7R',        'C25', '0805',       'C28323'),
    ('1nF 50V',            'C28,C31', '0603',   'C1588'),
    ('220nF 25V X7R',      'C32,C33,C34,C35', '0402', 'C915854'),
    ('470nF 50V X7R',      'C36,C37', '0805',   'C13967'),
    ('4.7uH SWPA4020',     'L1',  'SMD 4x4',    'C48427'),
    ('22uH SWPA6045',      'L2,L3', 'SMD 6x6',  'C83454'),
    ('10R',                'R1,R20', '0603',    'C22859'),
    ('10k',                'R5', '0603',        'C25804'),
    ('470R',               'R6,R7', '0603',     'C23179'),
    ('22k',                'R8,R9', '0603',     'C31850'),
    ('4.7k',               'R13', '0603',       'C23162'),
    ('100k',               'R15', '0603',       'C25803'),
    ('5.6k',               'R19', '0603',       'C23189'),
]


def _bom_variante(ohm):
    """aggiunge R10/R11 della variante e unisce le righe con lo stesso codice LCSC"""
    (v10, c10), (v11, c11) = R10_R11[ohm]
    righe = [list(r) for r in _BOM_BASE] + [[v10, 'R10', '0603', c10], [v11, 'R11', '0603', c11]]
    out = []
    for r in righe:
        for o in out:
            if o[3] == r[3]:
                o[1] = ','.join(sorted(o[1].split(',') + r[1].split(','), key=lambda s: (s[0], int(s[1:]))))
                break
        else:
            out.append(r)
    return [tuple(r) for r in out]


BOM = _bom_variante(DIFFUSORE_OHM)
THT_BOM = [
    ('Terminal block 3.5mm 2P screw', 'J1,J2', 'CONN-TH_P3.50_KF350-3.5-2P', 'C474892', 2),
]
