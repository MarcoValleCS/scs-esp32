#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
simula_frontend.py — simulazione transitoria indipendente del front-end SCS-FE1 v3.

Non e' un simulatore SPICE: e' un modello a costanti concentrate con Eulero a
passo fisso, scritto per verificare i punti critici del progetto:
  RX  : impulso SCS da 34 us -> allungamento con D5/C6 -> UART 9600 8N1
  TX  : TX basso 34 us -> Q2/C7 -> gate di Q1 -> carico 100 ohm sul bus
  GUASTO: TX bloccato basso -> il carico si deve spegnere da solo

Uso:  python simula_frontend.py
Esce con codice 1 se una delle verifiche fallisce.
"""
import math
import sys

BIT = 1.0 / 9600.0          # 104,1667 us
PULSE = 34e-6               # impulso SCS (bit "0")
DT_RX = 20e-9               # passo di simulazione RX (20 ns)
DT_TX = 50e-9               # passo di simulazione TX (50 ns)


def bytes_to_bus_intervals(data, idle=27.0, low=22.0):
    """Intervalli [t0,t1] in cui il bus e' basso, per una sequenza di byte 8N1
    contigui. Start=0, 8 dati LSB-first, stop=1."""
    out = []
    t0 = 0.0
    for b in data:
        bits = [0] + [(b >> n) & 1 for n in range(8)] + [1]
        for n, bit in enumerate(bits):
            if bit == 0:
                a = t0 + n * BIT
                out.append((a, a + PULSE))
        t0 += 10 * BIT
    return out, t0 + 2 * BIT


def bus_at(t, intervals, idle=27.0, low=22.0):
    for (a, b) in intervals:
        if a <= t < b:
            return low
    return idle


class Delay:
    """Ritardo puro su un segnale campionato a passo fisso."""
    def __init__(self, steps):
        self.steps = max(1, int(round(steps)))
        self.buf = [0] * self.steps
        self.i = 0
    def push(self, v):
        self.buf[self.i] = v
        self.i = (self.i + 1) % self.steps
        return self.buf[self.i]


# Riferimento del comparatore 2: R17 10k (verso 3,3 V) / R18 4,7k (verso GND)
R17, R18 = 10e3, 4.7e3
VREF_NOM = 3.3 * R18 / (R17 + R18)        # ~1,055 V
# Modo comune garantito dell'LM393 (onsemi): VCC-1,5 V a 25 °C, VCC-2,0 V su 0..70 °C.
# Almeno un ingresso di ogni comparatore deve restarci dentro (nota 8 del datasheet).
VICR_MAX = 3.3 - 2.0


def run_rx(name, idle=27.0, low=22.0, tau_bt=6e-6, r_scale=1.0,
           c_scale=1.0, r7=4.7e6, thr_pct=70.0, ibias=25e-9,
           data=(0xA8, 0x12, 0x34, 0x00, 0xFF, 0xA3), verbose=False, str_low=0.35):
    R1 = 47e3 * r_scale
    R2 = 47e3 * r_scale
    R3 = 4.7e3 * r_scale
    R4 = 100e3 * r_scale
    R16 = 47e3 * r_scale
    R20 = 470e3 * r_scale
    C2 = 100e-12 * c_scale
    C6 = 4.7e-9 * c_scale
    C3 = 100e-12 * c_scale
    Cin = 5e-12
    VTH = 0.5 * 3.3 * (thr_pct / 100.0)
    VREF = VREF_NOM
    # str_low = livello di STR a fine scarica = Vol LM393 + Vf di D5 (BAT54WS).
    # A fine scarica D5 porta ~60 uA (R16) e l'uscita ~0,4 mA: Vol ~0,03 V,
    # Vf BAT54 <= 0,24 V a 0,1 mA (25 °C), ~0,3 V a freddo -> reale 0,2..0,33 V.
    # Nominale 0,35 V (prudente); i casi "STR basso" esplorano 0,20 e 0,60 V.
    # Il modello tiene l'uscita bassa a 0,2 V: Vf equivalente = str_low - 0,2.
    VF5 = str_low - 0.2
    RON5 = 5.0
    TH = 1.65                     # soglia UART (0,5 x 3,3 V)
    intervals, t_end = bytes_to_bus_intervals(data, idle, low)
    n = int(math.ceil(t_end / DT_RX))
    vbt = idle - 1.4
    vx = vbt * R3 / (R1 + R2 + R3)
    vin = vx * (r7 / (R4 + r7)) if r7 else vx
    vstr = 3.3
    vrx = 3.3
    vbus_lag = idle
    d1 = Delay(1.3e-6 / DT_RX)
    d2 = Delay(1.3e-6 / DT_RX)
    c1_hist = [0] * n
    c2_hist = [0] * n
    # UART
    state = 'idle'
    bit_start = 0.0
    bit_idx = 0
    byte_val = 0
    got = []
    uart_err = []
    prev_rx = vrx
    low_fall = None
    low_times = []
    c2_prev = 1
    for i in range(n):
        t = i * DT_RX
        target = bus_at(t, intervals, idle, low)
        vbus_lag += DT_RX * (target - vbus_lag) / 1e-6
        vbt += DT_RX * ((vbus_lag - 1.4) - vbt) / tau_bt
        # partitore + C2
        dvx = ((vbt - vx) / (R1 + R2) - vx / R3 - (vx - vin) / R4) / C2
        vx += DT_RX * dvx
        # IN1+ con R4, retroazione R7, corrente di bias
        c1_now = 1 if vin > VTH else 0
        c1 = c1_hist[i - d1.steps] if i >= d1.steps else c1_now
        c1_hist[i] = c1_now
        vout1 = 3.3 if c1 else 0.2
        dvin = ((vx - vin) / R4 + (vout1 - vin) / r7 + ibias) / Cin
        vin += DT_RX * dvin
        # one-shot: D5 scarica C6, R16 ricarica, R20 isteresi
        id5 = (vstr - (vout1 + VF5)) / RON5 if vstr > vout1 + VF5 else 0.0
        c2_now = 1 if vstr > VREF else 0
        c2 = c2_hist[i - d2.steps] if i >= d2.steps else c2_now
        c2_hist[i] = c2_now
        vout2 = 3.3 if c2 else 0.2
        dstr = ((3.3 - vstr) / R16 - id5 + (vout2 - vstr) / R20) / C6
        vstr += DT_RX * dstr
        # uscita RX verso la A6 (R8 100 + 100 ohm serie A6, pull-up 4,7k)
        dvrx = ((vout2 - vrx) / 200.0 - vrx / 4700.0) / C3
        vrx += DT_RX * dvrx
        # misura durata del basso di OUT2
        if c2_prev == 1 and c2 == 0:
            low_fall = t
        elif c2_prev == 0 and c2 == 1 and low_fall is not None:
            low_times.append(t - low_fall)
            low_fall = None
        c2_prev = c2
        # ricevitore UART
        if state == 'idle':
            if prev_rx > TH and vrx <= TH:
                state = 'rx'; bit_start = t; bit_idx = 0; byte_val = 0
        elif state == 'rx':
            if t >= bit_start + (bit_idx + 0.5) * BIT:
                lvl = 1 if vrx > TH else 0
                if bit_idx == 0:
                    if lvl != 0:
                        uart_err.append('falso start a %.1f us' % (t * 1e6))
                        state = 'idle'
                    else:
                        bit_idx = 1
                elif 1 <= bit_idx <= 8:
                    if lvl:
                        byte_val |= (1 << (bit_idx - 1))
                    bit_idx += 1
                elif bit_idx == 9:
                    if lvl != 1:
                        uart_err.append('stop bit basso a %.1f us' % (t * 1e6))
                    else:
                        got.append(byte_val)
                    state = 'idle'
        prev_rx = vrx
    ok = (got == list(data)) and not uart_err
    if verbose or not ok:
        print('  RX %-34s decoded=%s err=%s' % (name, ['%02X' % b for b in got], uart_err[:3]))
    low_us = [x * 1e6 for x in low_times]
    return dict(name=name, ok=ok, got=got, want=list(data), errs=uart_err,
                low_min=min(low_us) if low_us else None,
                low_max=max(low_us) if low_us else None,
                vth=VTH)


def tx_bits_for(data):
    """sequenza di bit TX (1=riposo, 0=impulso) per byte 8N1 contigui"""
    bits = []
    for b in data:
        bits += [0] + [(b >> n) & 1 for n in range(8)] + [1]
    return bits


def run_tx(name, data=(0xA8, 0x12, 0x34, 0xA3), stuck=False, vf=0.7,
           vgate_initial=0.0):
    """Simula Q2/C7/R21/D7 + gate di Q1. vf=0.7 (1N4148WS) o 0.3 (BAT54WS)."""
    C7, CISS, R21 = 4.7e-9, 300e-12, 220e3
    R12 = 100.0
    VBT = 26.0
    VTH_ON = 1.0
    bits = tx_bits_for(data)
    if stuck:
        t_end = 3e-3
    else:
        t_end = len(bits) * BIT + 4 * BIT
    n = int(math.ceil(t_end / DT_TX))
    vna = 0.2
    vg = vgate_initial
    id_max = 0.0
    vg_min = 99.0
    vg_max = -99.0
    on_time = 0.0
    energy = 0.0
    last_on = None
    off_after = None
    pulse_stats = []      # (min Vg nella seconda meta', max Id)
    pulse_min = 99.0
    pulse_maxid = 0.0
    bit_n = 0
    for i in range(n):
        t = i * DT_TX
        if stuck:
            tx_low = True
        else:
            b = int(t / BIT)
            if b >= len(bits):
                tx_low = False
            else:
                tx_low = (bits[b] == 0) and ((t - b * BIT) < PULSE)
        target_na = 3.3 if tx_low else 0.2
        dna = (target_na - vna) / 0.6e-6
        vna += DT_TX * dna
        id7 = max(0.0, -(vg + vf)) / 5.0
        dvg = (C7 * dna - vg / R21 - id7) / (C7 + CISS)
        vg += DT_TX * dvg
        # clamp ideale del diodo (evita il runaway numerico del modello a diodo)
        if vg < -vf:
            vg = -vf
        elif vg > 3.6:
            vg = 3.6
        # Q1: Rds cresce sotto 2,5 V; sotto 1 V e' spento
        if vg <= VTH_ON:
            idd = 0.0
        else:
            rds = 0.2 + 2.0 * max(0.0, 2.5 - vg)
            idd = VBT / (R12 + rds)
        id_max = max(id_max, idd)
        vg_min = min(vg_min, vg)
        vg_max = max(vg_max, vg)
        energy += idd * idd * R12 * DT_TX
        if idd > 0.01:
            if last_on is None:
                last_on = t
            on_time += DT_TX
        else:
            if last_on is not None and off_after is None:
                off_after = t
                last_on = None
        # statistiche per impulso (seconda meta' del pulse)
        if not stuck:
            b = int(t / BIT)
            ph = t - b * BIT
            if b < len(bits) and bits[b] == 0 and PULSE * 0.5 <= ph < PULSE:
                pulse_min = min(pulse_min, vg)
                pulse_maxid = max(pulse_maxid, idd)
            if b != bit_n:
                if bit_n < len(bits) and bits[bit_n] == 0:
                    pulse_stats.append((pulse_min, pulse_maxid))
                pulse_min, pulse_maxid = 99.0, 0.0
                bit_n = b
    if not stuck and bit_n < len(bits) and bits[bit_n] == 0:
        pulse_stats.append((pulse_min, pulse_maxid))
    return dict(name=name, stuck=stuck, vg_min=vg_min, vg_max=vg_max,
                id_max=id_max, on_time=on_time, energy=energy,
                off_after=off_after, pulse_stats=pulse_stats)


def main():
    print('=== SIMULAZIONE FRONT-END SCS-FE1 v3 ===')
    print('RX: impulsi bus 34 us, UART 9600 8N1, allungamento D5/C6')
    tests = []
    tests.append(run_rx('nominale 27/22 V, tau VBT 6 us', 27, 22, 6e-6, 1.0, 1.0, 4.7e6, 70, 25e-9, verbose=True))
    tests.append(run_rx('tolleranze +10% R e C', 27, 22, 6e-6, 1.10, 1.10, 4.7e6, 70, 25e-9, verbose=True))
    tests.append(run_rx('tolleranze -10% R e C', 27, 22, 6e-6, 0.90, 0.90, 4.7e6, 70, 25e-9, verbose=True))
    tests.append(run_rx('VBT lento 20 us', 27, 22, 20e-6, 1.0, 1.0, 4.7e6, 70, 25e-9, verbose=True))
    tests.append(run_rx('bus 28/23 V', 28, 23, 6e-6, 1.0, 1.0, 4.7e6, 70, 25e-9, verbose=True))
    tests.append(run_rx('R7=10M (alternativa basic)', 27, 22, 6e-6, 1.0, 1.0, 10e6, 70, 25e-9, verbose=True))
    tests.append(run_rx('bias 250 nA (peggiore)', 27, 22, 6e-6, 1.0, 1.0, 4.7e6, 70, 250e-9, verbose=True))
    # 74% non e' valido con idle 27 V: la soglia (1,221 V) supera VX a riposo
    # (1,219 V) e il comparatore resta basso anche senza impulsi. 69% e' il
    # punto centrale tra idle e bit 0 a 24 V.
    tests.append(run_rx('bit 0 a 24 V, thr 69%', 27, 24, 6e-6, 1.0, 1.0, 4.7e6, 69, 25e-9, verbose=True))
    # livello di STR a fine scarica (Vol + Vf di D5) agli estremi
    tests.append(run_rx('STR basso 0,20 V, +10%, VBT 20 us', 27, 22, 20e-6, 1.10, 1.10, 4.7e6, 70, 25e-9,
                        verbose=True, str_low=0.20))
    tests.append(run_rx('STR basso 0,60 V (pessimistico)', 27, 22, 6e-6, 1.0, 1.0, 4.7e6, 70, 25e-9,
                        verbose=True, str_low=0.60))
    tests.append(run_rx('STR basso 0,60 V, -10% R e C', 27, 22, 6e-6, 0.90, 0.90, 4.7e6, 70, 25e-9,
                        verbose=True, str_low=0.60))
    tests.append(run_rx('STR basso 0,60 V, bit 0 24 V, thr 69%', 27, 24, 6e-6, 1.0, 1.0, 4.7e6, 69, 25e-9,
                        verbose=True, str_low=0.60))
    okay = True
    # finestra del basso per un bit "0" ISOLATO (0x55: tutti gli 0 sono isolati):
    # deve coprire il campionamento UART a meta' bit (52 us, con margine) e finire
    # prima del campionamento del bit "1" successivo (104 + ~45 us).
    print('  bit "0" isolati (0x55), finestra ammessa 56..145 us:')
    for nm, kw in (('nominale', {}),
                   ('lungo: STR 0,20 V, +10%, VBT 20 us', dict(str_low=0.20, r_scale=1.1, c_scale=1.1, tau_bt=20e-6)),
                   ('corto: STR 0,60 V, -10%', dict(str_low=0.60, r_scale=0.9, c_scale=0.9))):
        r = run_rx('0x55 ' + nm, data=(0x55, 0x55, 0x55), **kw)
        good = r['ok'] and r['low_min'] >= 56.0 and r['low_max'] <= 145.0
        print('    %s %-36s basso %.1f..%.1f us' % ('OK ' if good else 'FAIL', nm, r['low_min'], r['low_max']))
        if not good:
            okay = False
    # modo comune LM393: comparatore 1 -> soglia IN1- (thr di default 70 %), comparatore 2 -> REF
    vth70 = 0.5 * 3.3 * 0.70
    print('  modo comune LM393 (max %.2f V su 0..70 C): REF %.3f V, soglia thr 70 %.3f V'
          % (VICR_MAX, VREF_NOM, vth70))
    if VREF_NOM > VICR_MAX or vth70 > VICR_MAX:
        print('  FAIL: un riferimento del comparatore e\' fuori dal modo comune garantito')
        okay = False
    for r in tests:
        flag = 'OK ' if r['ok'] else 'FAIL'
        print('  %s %-34s basso OUT2 %.1f..%.1f us' %
              (flag, r['name'], r['low_min'] or 0, r['low_max'] or 0))
        if not r['ok']:
            okay = False
            print('       decoded:', ['%02X' % b for b in r['got']], 'errs:', r['errs'][:4])
    print('  (con piu\' bit "0" di fila il basso di OUT2 puo\' restare continuo, es. byte 00:'
          ' per la UART e\' corretto)')

    print('\nTX: impulsi 34 us, gate Q1, carico 100 ohm')
    # Progetto adottato: D7 = BAT54WS (Vf ~ 0,3 V a bassa corrente).
    tx1 = run_tx('trama normale, clamp BAT54WS', data=(0xA8, 0x12, 0x34, 0xA3), vf=0.3)
    tx2 = run_tx('9 bit 0 di fila, clamp BAT54WS', data=(0x00, 0x00), vf=0.3)
    # Solo confronto: alternative piu' economiche, NON adottate.
    tx3 = run_tx('confronto 1N4148WS (non adottato)', data=(0x00, 0x00), vf=0.7)
    tx4 = run_tx('confronto 1N5819WS vf 0,35 (non adottato)', data=(0x00, 0x00), vf=0.35)
    for r in (tx1, tx2, tx3, tx4):
        mins = [p[0] for p in r['pulse_stats']]
        ids = [p[1] for p in r['pulse_stats']]
        print('  %-40s Vg min impulso %.2f V, Id max %.0f mA, Vg min/max %.2f/%.2f V' %
              (r['name'], min(mins) if mins else 0, 1000 * (max(ids) if ids else 0),
               r['vg_min'], r['vg_max']))
    for r in (tx1, tx2):
        mins = [p[0] for p in r['pulse_stats']]
        if mins and min(mins) < 2.5:
            print('       ATTENZIONE: gate sotto 2,5 V durante un impulso')
            okay = False
        if r['vg_max'] > 3.6 or r['vg_min'] < -0.9:
            print('       ATTENZIONE: gate fuori dai limiti')
            okay = False
    print('  (le righe "confronto" sono informative: il progetto usa BAT54WS)')

    print('\nGUASTO: TX bloccato basso')
    f = run_tx('TX bloccato basso', stuck=True, vf=0.3)
    print('  carico spento dopo %.2f ms, energia in R12 %.1f mJ, Vg min %.2f V' %
          (1000 * (f['off_after'] or 0), 1000 * f['energy'], f['vg_min']))
    if f['off_after'] is None or f['off_after'] > 1.8e-3:
        print('  FAIL: il carico non si spegne entro 1,8 ms')
        okay = False
    if f['energy'] > 9e-3:
        print('  ATTENZIONE: energia > 9 mJ')
        okay = False

    print('\n=== ESITO ===')
    if okay:
        print('OK: RX decodifica tutte le trame; TX pilota il gate; guasto TX si autoestingue.')
        return 0
    print('*** ERRORI DI SIMULAZIONE ***')
    return 1


if __name__ == '__main__':
    sys.exit(main())
