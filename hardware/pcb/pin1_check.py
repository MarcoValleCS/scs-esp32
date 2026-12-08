# Ricostruisce la posizione del pin 1 JLC (marcatore) per i componenti critici,
# usando i footprint JLC e le rotazioni del CPL. Serve a controllare l'anteprima di
# montaggio di JLCPCB (orientamento di U1, Q1, Q2 e dei diodi).
# Uso: python pin1_check.py   (da qualsiasi cartella)
import os, re, csv, math

base = os.path.dirname(os.path.abspath(__file__))
fpdir = os.path.join(base, 'libraries', 'footprints', 'JLC-MCP.pretty')


def pads(path):
    txt = open(path, encoding='utf-8').read()
    out = {}
    for m in re.finditer(r'\(pad\s+"?(\w+)"?\s+\w+\s+\w+\s*\(at\s+(-?[\d.]+)\s+(-?[\d.]+)', txt):
        out[m.group(1)] = (float(m.group(2)), -float(m.group(3)))
    cx = sum(x for x, y in out.values()) / len(out)
    cy = sum(y for x, y in out.values()) / len(out)
    return {k: (x - cx, y - cy) for k, (x, y) in out.items()}


def rot(x, y, d):
    r = math.radians(d)
    return (x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r))


info = {
    'U1': ('SOIC-8_L5.0-W4.0-P1.27-LS6.0-BL', '1'),
    'Q1': ('SOT-23_L2.9-W1.3-P1.90-LS2.4-BR', '1'),
    'Q2': ('SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR', '1'),
    'D1': ('SMA_L4.3-W2.6-LS5.2-RD', '1'),
    'D2': ('SMA_L4.3-W2.6-LS5.2-RD', '1'),
    'D3': ('SMA_L4.3-W2.6-LS5.2-RD', '1'),
    'D4': ('SMA_L4.3-W2.6-LS5.2-RD', '1'),
    'D5': ('SOD-323_L1.8-W1.3-LS2.5-RD', '1'),
    'D7': ('SOD-323_L1.8-W1.3-LS2.5-RD', '1'),
}
cpl = {r['Designator']: (float(r['Mid X']), float(r['Mid Y']), float(r['Rotation']))
       for r in csv.DictReader(open(os.path.join(base, 'jlc_cpl.csv')))}
for ref, (fp, pin) in info.items():
    p = os.path.join(fpdir, fp + '.kicad_mod')
    if not os.path.exists(p):
        print(f"{ref:3} footprint {fp} non presente in libraries/ (scaricalo con easyeda2kicad): saltato")
        continue
    pp = pads(p)[pin]
    x0, y0, r0 = cpl[ref]
    dx, dy = rot(pp[0], pp[1], r0)
    print(f"{ref:3} cpl=({x0:.2f},{y0:.2f}) rot={r0:5.0f}  pin1 offset=({dx:+.2f},{dy:+.2f})  "
          f"pin1 pos=({x0+dx:.2f},{y0+dy:.2f})")
