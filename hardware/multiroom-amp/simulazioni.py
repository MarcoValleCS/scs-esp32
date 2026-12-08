#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
simulazioni.py — verifiche di calcolo del circuito AMP504 (nessuna misura reale).

Per ognuna delle due varianti (R10/R11 in progetto.py, DIFFUSORE_OHM):
  8  -> Dayton Audio PC83-8 (3", 8 ohm) nella copertura stampata
  22 -> diffusori BTicino originali da 22 ohm
1. rete di somma L+R e potenza massima sul diffusore (tetto fissato in hardware dal guadagno)
2. passa-alto d'ingresso e impedenze viste da LINP / LINN (protezione DC del TPA3118)
3. filtro LC d'uscita: risposta 20 Hz-1 MHz, nominale e con i 470 nF degradati
4. correnti negli induttori (ripple a 400 kHz in modulazione BD) contro Isat / Irms
5. bilancio di alimentazione: corrente a 24 V, PTC, diodo serie, buck, LDO, dissipazione TPA
6. (solo 8 ohm) PC83-8 in cassa chiusa: frequenza di taglio e escursione del cono a volume massimo
Uso:  python simulazioni.py     (scrive simulazioni_filtro.png ed esce con 1 se un limite e' superato)
"""
import math, sys, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
errs = []
def chk(cond, msg):
    print(('  OK   ' if cond else '  NO   ') + msg)
    if not cond: errs.append(msg)
par = lambda *r: 1.0 / sum(1.0 / x for x in r)

# ----------------------------------------------------------------------------
# dati comuni (datasheet)
VFS = 2.1            # PCM5102A: uscita a fondo scala 2,1 Vrms per canale (DAC a 3,3 V)
R_SER, C_RC = 470.0, 2.2e-9          # R6/R7 + C17/C18
R_SUM = 22e3                         # R8/R9 verso NSUM
ZI = 60e3            # TPA3118D2: impedenza d'ingresso a 20 dB (tabella del guadagno)
GAIN_DB = 20.0       # R19 5,6k a GND -> 20 dB, master
C_IN = 1e-6          # C19 / C20
PVCC = 24.0
L_OUT, C_OUT = 22e-6, 470e-9          # per lato (BTL): SWPA6045S220MT, 470 nF X7R 0805 50 V
ISAT, IRMS_L, DCR = 2.05, 1.80, 0.116 # Sunlord SWPA6045S220MT (max. Isat, Irms; DCR max)
FSW = 400e3          # AM2..AM0 = 000 -> 400 kHz
ICC_IDLE, ICC_SD = 0.032, 50e-6       # TPA3118 a 24 V: a vuoto (SDZ alto) / in shutdown
I_HOLD_PTC = 0.5     # BSMD1812-050-30V

# varianti: R10, R11, carico, potenza nominale del diffusore
VARIANTI = {
    8:  dict(R10=4.7e3, R11=3.3e3, RL=8.0, P_SPK=30.0,
             nome='Dayton Audio PC83-8, 8 ohm, 30 W RMS'),
    22: dict(R10=10e3, R11=5.1e3, RL=22.0, P_SPK=6.0,
             nome='diffusore BTicino originale, 22 ohm, 6 W'),
}

# Dayton Audio PC83-8 (Parts Express 295-156: parametri Thiele-Small)
PC83 = dict(Fs=82.1, Re=6.8, Qms=3.68, Qes=0.76, Qts=0.63, Vas=1.70e-3, Cms=1.4e-3,
            Bl=3.5, Mms=2.7e-3, Xmax=2.0e-3, Sd=30.2e-4, SPL=83.8)


def potenza(R10, RL):
    r_br = R_SER + R_SUM                  # ramo L (o R) fino a NSUM
    g_node = 2 / r_br + 1 / R10 + 1 / ZI  # Zi del TPA vista in alternata attraverso C19
    k_ch = (1 / r_br) / g_node            # contributo di un canale
    v_out = 2 * k_ch * VFS * 10 ** (GAIN_DB / 20)
    return k_ch, v_out, v_out ** 2 / RL


def ripple_pp(m):
    """ripple per lato (A p-p) con duty 0,5 +- m/2 (BD), induttanza a -20 %"""
    d = 0.5 + m / 2
    return PVCC * d * (1 - d) / (FSW * L_OUT * 0.8)


f = np.logspace(1, 6, 600)
def resp(L, C, R):
    s = 2j * math.pi * f
    Ld, Cd = 2 * L, C / 2
    return 1 / (s * s * Ld * Cd + s * Ld / R + 1)


curve = {}
for ohm, V in VARIANTI.items():
    RL, R10, R11 = V['RL'], V['R10'], V['R11']
    print('\n######## variante %d ohm: R10 %.1fk, R11 %.1fk  (%s) ########' % (ohm, R10 / 1e3, R11 / 1e3, V['nome']))

    print('=== 1. Rete di somma e potenza massima ===')
    k_ch, v_out, p_max = potenza(R10, RL)
    v_in = v_out / 10 ** (GAIN_DB / 20)
    print('  guadagno per canale %.3f, mono L=R %.3f -> %.2f Vrms all\'ingresso del TPA' % (k_ch, 2 * k_ch, v_in))
    print('  uscita %.2f Vrms (picco %.1f V) su %g ohm -> %.2f W' % (v_out, v_out * math.sqrt(2), RL, p_max))
    chk(p_max <= V['P_SPK'], 'potenza a fondo scala %.2f W <= %.0f W del diffusore (tetto in hardware)' % (p_max, V['P_SPK']))
    chk(v_out * math.sqrt(2) < 0.9 * PVCC, 'picco %.1f V lontano dal clipping a %.0f V' % (v_out * math.sqrt(2), PVCC))
    print('  (un solo canale a fondo scala, l\'altro muto: %.2f W)' % ((k_ch * VFS * 10) ** 2 / RL))
    altro = 22.0 if RL == 8.0 else 8.0
    print('  (questa variante con un diffusore da %g ohm: %.1f W)' % (altro, potenza(R10, altro)[2]))
    print('  filtro RC dopo il DAC: %.0f kHz' % (1 / (2 * math.pi * R_SER * C_RC) / 1e3))

    print('=== 2. Ingresso del TPA3118 ===')
    r_br = R_SER + R_SUM
    z_src_p = par(r_br, r_br, R10)        # Thevenin di NSUM visto da C19
    f_hp = 1 / (2 * math.pi * (z_src_p + ZI) * C_IN)
    print('  impedenza vista da LINP %.2f kohm, da LINN %.2f kohm' % (z_src_p / 1e3, R11 / 1e3))
    chk(abs(z_src_p - R11) / R11 < 0.1, 'impedenze LINP/LINN uguali entro il 10% (niente falsi "DC detect")')
    chk(f_hp < 10, 'passa-alto d\'ingresso %.1f Hz' % f_hp)

    print('=== 3. Filtro LC d\'uscita (BTL, differenziale: 2L e C/2) ===')
    for nome, cv in (('nominale 470 nF', C_OUT), ('470 nF degradato a 330 nF (polarizzazione DC)', 330e-9)):
        H = resp(L_OUT, cv, RL)
        f0 = 1 / (2 * math.pi * math.sqrt(2 * L_OUT * cv / 2)); Q = RL * math.sqrt((cv / 2) / (2 * L_OUT))
        db20 = 20 * np.log10(abs(H[np.argmin(abs(f - 20e3))]))
        pk = 20 * np.log10(abs(H).max())
        att = 20 * np.log10(abs(H[np.argmin(abs(f - 2 * FSW))]))
        if cv == C_OUT:
            curve['%g ohm' % RL] = H
        print('  %s: f0 %.1f kHz, Q %.2f, a 20 kHz %+.2f dB, picco %+.1f dB, a 800 kHz %.0f dB' % (nome, f0 / 1e3, Q, db20, pk, att))
        chk(abs(db20) < 1.5, '%s: risposta a 20 kHz entro +-1,5 dB' % nome)
        chk(f0 > 25e3, '%s: risonanza fuori banda audio' % nome)

    print('=== 4. Correnti negli induttori ===')
    # BD: ogni lato e' un buck da 24 V su C verso massa, duty 0,5 +- m/2; si cerca il massimo
    # di (corrente audio + meta' ripple) lungo un quarto di periodo del segnale
    i_pk_audio = v_out * math.sqrt(2) / RL
    m_pk = v_out * math.sqrt(2) / PVCC
    th = np.linspace(0, math.pi / 2, 200)
    i_pk = max(i_pk_audio * math.sin(t) + ripple_pp(m_pk * math.sin(t)) / 2 for t in th)
    rp0 = ripple_pp(0)
    i_rms = math.sqrt((v_out / RL) ** 2 + (rp0 / math.sqrt(12)) ** 2)
    print('  ripple a riposo %.2f A p-p (L -20%%), picco audio %.2f A -> picco totale %.2f A, rms %.2f A' % (rp0, i_pk_audio, i_pk, i_rms))
    chk(i_pk < 0.7 * ISAT, 'picco %.2f A sotto il 70%% di Isat %.2f A' % (i_pk, ISAT))
    chk(i_rms < 0.7 * IRMS_L, 'rms %.2f A sotto il 70%% di Irms %.2f A' % (i_rms, IRMS_L))
    print('  perdite nel rame dei 2 induttori a fondo scala: %.0f mW' % (2 * i_rms ** 2 * DCR * 1e3))

    print('=== 5. Alimentazione e dissipazione ===')
    eta_amp = 0.85                         # stima prudente a pochi W (TI: >90 % a potenza piena)
    p_esp, p_dac = 5.0 * 0.12, 5.0 * 0.02  # XIAO ESP32-S3 in Wi-Fi + Sendspin (media), DAC + LDO
    eta_buck = 0.82                        # AP63205 a 24 -> 5 V, 0,15 A
    p_logic = (p_esp + p_dac) / eta_buck
    cases = {
        'pausa (SDZ basso)': ICC_SD * PVCC + p_logic,
        'acceso, silenzio': ICC_IDLE * PVCC + p_logic,
        'musica (1/8 della potenza max)': ICC_IDLE * PVCC + p_max / 8 / eta_amp + p_logic,
        'sinusoide a fondo scala': ICC_IDLE * PVCC + p_max / eta_amp + p_logic,
    }
    for k, p in cases.items():
        print('  %-32s %5.2f W dall\'alimentatore, %3.0f mA a 24 V' % (k, p, p / PVCC * 1e3))
    i_max = cases['sinusoide a fondo scala'] / PVCC
    chk(i_max < 0.75 * I_HOLD_PTC, 'corrente massima %.0f mA sotto il 75%% del PTC (%.1f A a 25 C, ~0,38 A a 60 C)' % (i_max * 1e3, I_HOLD_PTC))
    print('  diodo serie SS34: %.0f mW' % (0.5 * i_max * 1e3))
    p_tpa = ICC_IDLE * PVCC + p_max / eta_amp * (1 - eta_amp)
    for rth in (35.0, 50.0):
        print('  TPA3118 a fondo scala: %.2f W -> +%.0f C con RthJA %.0f C/W' % (p_tpa, p_tpa * rth, rth))
    chk(40 + p_tpa * 50 < 125, 'TPA3118 sotto 125 C anche con 40 C nella scatola e RthJA 50 C/W')
    print('  LDO XC6206: %.0f mW (da 4,8 V a 3,3 V, 20 mA), R1 10 ohm: caduta %.2f V' % ((4.8 - 3.3) * 0.02 * 1e3, 10 * 0.02))
    p6 = 6 * cases['musica (1/8 della potenza max)']; p6max = 6 * cases['sinusoide a fondo scala']
    print('  6 nodi: %.0f W con musica, %.0f W tutti a fondo scala (%.1f A a 24 V)' % (p6, p6max, p6max / PVCC))

    if RL != 8.0:
        continue
    print('=== 6. Dayton PC83-8 in cassa chiusa (copertura stampata + scatola BTicino 506E) ===')
    D = PC83
    ks = 1 / D['Cms']
    rms_mech = 2 * math.pi * D['Fs'] * D['Mms'] / D['Qms']
    r_el = D['Bl'] ** 2 / D['Re']
    F = D['Bl'] * v_out * math.sqrt(2) / D['Re']            # forza di picco a fondo scala (bobina fredda)
    fx = np.linspace(20, 300, 600); w = 2 * math.pi * fx
    print('  sensibilita\' %.1f dB/2,83 V -> a %.1f W circa %.0f dB a 1 m' % (D['SPL'], p_max, D['SPL'] + 10 * math.log10(p_max)))
    # volumi calcolati da copertura/gen_copertura.py (aria dietro il cono, driver stimato)
    for nome, vb in (('copertura profonda + scatola 506E 1,26 L', 1.26e-3), ('copertura sottile + scatola 506E 0,57 L', 0.57e-3),
                     ('scatola che perde (solo sospensione)', None)):
        k = ks * (1 + D['Vas'] / vb) if vb else ks
        x = F / np.abs(k - w ** 2 * D['Mms'] + 1j * w * (rms_mech + r_el))
        if vb:
            a = D['Vas'] / vb; qtc = D['Qts'] * math.sqrt(1 + a); fc = D['Fs'] * math.sqrt(1 + a)
            q = 1 / (2 * qtc ** 2) - 1; f3 = fc * math.sqrt(q + math.sqrt(q * q + 1))
            extra = ', Qtc %.2f, Fc %.0f Hz, -3 dB a %.0f Hz' % (qtc, fc, f3)
        else:
            extra = ''
        print('  %s%s: escursione massima a volume 100%% %.1f mm (Xmax %.0f mm) a %.0f Hz'
              % (nome, extra, x.max() * 1e3, D['Xmax'] * 1e3, fx[np.argmax(x)]))
    print('  -> scatola chiusa: oltre Xmax solo a volume 100% con bassi forti vicino a Fc (piu\' distorsione;')
    print('     il limite meccanico non e\' dichiarato; l\'ovatta abbassa Qtc e il picco). Se l\'aria passa dai tubi l\'escursione sotto')
    print('     80 Hz cresce molto: chiudere i tubi e, se serve, passa-alto a ~80 Hz in Music Assistant')

try:
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for nome, H in curve.items():
        ax.semilogx(f, 20 * np.log10(abs(H)), label='carico ' + nome)
    ax.axvspan(20, 20e3, color='0.92'); ax.axvline(FSW, ls=':', c='0.5')
    ax.set_xlabel('Hz'); ax.set_ylabel('dB'); ax.set_ylim(-60, 8); ax.grid(True, which='both', alpha=0.3)
    ax.set_title('Filtro d\'uscita 22 uH + 470 nF per lato'); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(HERE, 'simulazioni_filtro.png'), dpi=110)
    print('\ngrafico: simulazioni_filtro.png')
except ImportError:
    print('\n(matplotlib non installato: niente grafico)')

print('=== ESITO ===')
if errs:
    print('*** %d limiti superati ***' % len(errs)); sys.exit(1)
print('OK: tutti i limiti di calcolo rispettati (varianti 8 e 22 ohm)')
