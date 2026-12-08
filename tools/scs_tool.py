#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scs_tool.py — utility per il BUS SCS (BTicino / Legrand MyHOME)

Comandi:
  build light   <A> <PL> on|off          costruisce la trama comando luce
  build dim     <A> <PL> <10..100>       costruisce la trama dimmer (passo 10%)
  build shutter <A> <PL> up|down|stop    costruisce la trama serranda
  build raw "A8 xx ... A3" [--fix]       verifica/corregge una trama grezza
  decode "A8 xx ... A3"                  decodifica e spiega una trama
  log <file>                             analizza un log del monitor seriale
  sniff <COMx> [--baud 9600]             ascolto dal bus via adattatore USB-UART
                                         (riceve i BYTE grezzi, assembla le trame)
  send <COMx> "A8 ... A3" [--repeat N]   invia una trama via adattatore USB-UART
                                         (per prove del front-end senza ESP32)
  listen <COMx> [--baud 115200]          ascolto live dal monitor dell'ESP32 (pyserial)

Struttura trame SCS (da reverse engineering pubblico, vedi README):
  standard:  0xA8 B1 B2 B3 B4 CK 0xA3         CK = XOR(B1..B4)
  estesa:    0xA8 B1 .. B8 CK 0xA3             CK = XOR(B1..B8)
  comando attuatore:  A8 <(A<<4)|PL> 00 12 <stato> CK A3
    stato: 00=ON 01=OFF 0D..9D=dim 10..100% 08=serranda su 09=giu' 0A=stop
  stato attuatore:    A8 B8 <addr> 12 <stato> CK A3
"""
import argparse
import re
import sys
import time

DIM_CODES = {0x0D: 10, 0x1D: 20, 0x2D: 30, 0x3D: 40, 0x4D: 50,
             0x5D: 60, 0x6D: 70, 0x7D: 80, 0x8D: 90, 0x9D: 100}
FIXED = {0x00: "ON", 0x01: "OFF", 0x08: "SERRANDA SU",
         0x09: "SERRANDA GIU'", 0x0A: "SERRANDA STOP"}


def xor_ck(data):
    x = 0
    for v in data:
        x ^= v
    return x


def stato_desc(code):
    if code in FIXED:
        return FIXED[code]
    if code in DIM_CODES:
        return "DIM %d%%" % DIM_CODES[code]
    return "sconosciuto (0x%02X)" % code


def parse_hex(text):
    toks = re.findall(r'[0-9A-Fa-f]{2}', text)
    # rifiuta input "sporco" (es. "A" singolo, o testo non-hex)
    cleaned = re.sub(r'[\s,]+', ' ', text).strip()
    if cleaned.replace(' ', '').lower() != ''.join(toks).lower():
        raise ValueError("sequenza hex non valida: %r" % text)
    return [int(t, 16) for t in toks]


def build_actuator(a, pl, stato):
    addr = ((a & 0x0F) << 4) | (pl & 0x0F)
    payload = [addr, 0x00, 0x12, stato]
    return [0xA8] + payload + [xor_ck(payload), 0xA3]


def fmt(frame):
    return ' '.join('%02X' % b for b in frame)


def decode(frame):
    """Ritorna una lista di righe descrittive; solleva ValueError se trama invalida."""
    out = []
    if len(frame) not in (7, 11):
        raise ValueError("lunghezza %d byte: attesi 7 o 11" % len(frame))
    if frame[0] != 0xA8:
        raise ValueError("manca il delimitatore 0xA8 in testa")
    if frame[-1] != 0xA3:
        raise ValueError("manca il terminatore 0xA3 in coda")
    body = frame[1:-1]
    ck = xor_ck(body[:-1])
    if ck != body[-1]:
        raise ValueError("checksum XOR errato: atteso 0x%02X, trovato 0x%02X"
                         % (ck, body[-1]))

    if len(frame) == 11:
        out.append("Trama ESTESA (11 byte)")
        out.append("  payload: %s" % fmt(body[:-1]))
        out.append("  checksum OK (0x%02X)" % ck)
        if body[0] == 0xEC:
            out.append("  probabile comando di GRUPPO (EC ...)")
        elif body[0] == 0xD2:
            out.append("  probabile trama TERMOSTATO (D2 ...)")
        return out

    b1, b2, b3, b4 = body[0], body[1], body[2], body[3]
    A, PL = (b1 >> 4) & 0x0F, b1 & 0x0F          # indirizzo in B1 (trame di comando)
    A2, PL2 = (b2 >> 4) & 0x0F, b2 & 0x0F        # indirizzo in B2 (trame di stato/eventi)

    if b2 == 0x00 and b3 == 0x12:                     # comando attuatore
        out.append("COMANDO ATTUATORE -> A=%d PL=%d : %s" % (A, PL, stato_desc(b4)))
    elif b1 == 0xB8 and b3 == 0x12:                   # stato attuatore
        out.append("STATO ATTUATORE    <- A=%d PL=%d : %s" % (A2, PL2, stato_desc(b4)))
    elif b1 == 0xB4:                                  # temperatura
        out.append("TEMPERATURA        <- A=%d PL=%d : %.1f C" % (A2, PL2, b4 / 10.0))
    elif b1 == 0x91 and b3 == 0x60 and b4 == 0x08:    # campanello
        out.append("CAMPANELLO         <- A=%d PL=%d" % (A2, PL2))
    elif b1 == 0xD2:
        out.append("TERMOSTATO (7B)    <- A=%d PL=%d : dati 0x%02X 0x%02X" % (A2, PL2, b3, b4))
    else:
        out.append("TRAMA generica: B1=0x%02X B2=0x%02X B3=0x%02X B4=0x%02X (%s)"
                   % (b1, b2, b3, b4, stato_desc(b4)))
    out.append("  checksum OK (0x%02X)" % ck)
    return out


# ---------------------------- sottocomandi ----------------------------------
def do_build(args):
    rest = args.rest
    if args.tipo == "raw":
        if len(rest) < 1:
            raise SystemExit('uso: build raw "A8 xx ... A3" [--fix]')
        frame = parse_hex(" ".join(rest))
        if args.fix and len(frame) in (7, 11):
            body = frame[1:-1]
            body[-1] = xor_ck(body[:-1])
            frame = [0xA8] + body + [0xA3]
    else:
        if len(rest) != 3:
            raise SystemExit("uso: build %s <A> <PL> <valore>" % args.tipo)
        a, pl, val = int(rest[0]), int(rest[1]), rest[2]
        if not (0 <= a <= 10 and 0 <= pl <= 15) or (a == 0 and pl == 0):
            raise SystemExit("indirizzo non valido (A 0-10, PL 0-15, non entrambi 0)")
        if args.tipo == "light":
            if val.lower() not in ("on", "off"):
                raise SystemExit("valore: on | off")
            frame = build_actuator(a, pl, 0x00 if val.lower() == "on" else 0x01)
        elif args.tipo == "dim":
            pct = max(10, min(100, int(val)))
            pct = (pct // 10) * 10
            code = [k for k, v in DIM_CODES.items() if v == pct][0]
            frame = build_actuator(a, pl, code)
        elif args.tipo == "shutter":
            if val.lower() not in ("up", "down", "stop"):
                raise SystemExit("valore: up | down | stop")
            code = {"up": 0x08, "down": 0x09, "stop": 0x0A}[val.lower()]
            frame = build_actuator(a, pl, code)

    print(fmt(frame))
    try:
        for line in decode(frame):
            print("  " + line)
    except ValueError as e:
        print("  [!] %s" % e, file=sys.stderr)


def do_decode(args):
    frame = parse_hex(args.trama)
    print("Trama: %s" % fmt(frame))
    for line in decode(frame):
        print("  " + line)


def do_log(args):
    rx_frames = 0
    addrs = {}
    with open(args.file, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            m = re.search(r'FRAME\s+((?:[0-9A-Fa-f]{2}\s*)+)', line)
            if not m:
                if "[TEMP" in line or "CAMPANELLO" in line or line.startswith("STATE"):
                    print(line)
                continue
            try:
                frame = parse_hex(m.group(1))
                desc = decode(frame)
            except ValueError as e:
                print("  [KO] %s -> %s" % (m.group(1).strip(), e))
                continue
            rx_frames += 1
            print(line)
            for d in desc:
                if "A=" in d:
                    key = re.search(r'A=\d+ PL=\d+', d).group(0)
                    reg = re.search(r'(COMANDO ATTUATORE|STATO ATTUATORE)', d)
                    if reg:
                        addrs.setdefault(key, set()).add(reg.group(1))
                    print("      " + d)

    print("\n=== RIEPILOGO ===")
    print("trame valide: %d" % rx_frames)
    for key in sorted(addrs):
        print("  %s  (osservato: %s)" % (key, ", ".join(sorted(addrs[key]))))


def do_listen(args):
    try:
        import serial  # pyserial
    except ImportError:
        raise SystemExit("serve pyserial: pip install pyserial")
    port = serial.Serial(args.port, args.baud, timeout=1)
    print("In ascolto su %s a %d baud (Ctrl+C per uscire)..." % (args.port, args.baud))
    try:
        while True:
            line = port.readline().decode("utf-8", errors="replace").strip()
            if not line:
                continue
            m = re.search(r'FRAME\s+((?:[0-9A-Fa-f]{2}\s*)+)', line)
            if m:
                try:
                    print(" > " + " | ".join(decode(parse_hex(m.group(1)))))
                except ValueError as e:
                    print(" > [KO] %s" % e)
            elif "STATE" in line or "CMD" in line or "TEMP" in line or "CAMPANELLO" in line:
                print(" > " + line)
    except KeyboardInterrupt:
        pass


class FrameAssembler:
    """Ricostruisce le trame SCS da un flusso di byte grezzi (come il firmware)."""

    def __init__(self):
        self.buf = []

    def feed(self, data):
        out = []
        for b in data:
            if not self.buf and b != 0xA8:
                continue
            self.buf.append(b)
            if len(self.buf) >= 7 and self.buf[6] == 0xA3:
                if xor_ck(self.buf[1:5]) == self.buf[5]:
                    out.append((self.buf[:7], True))
                    self.buf = []
                else:
                    self._resync()
                continue
            if len(self.buf) >= 11:
                if self.buf[10] == 0xA3 and xor_ck(self.buf[1:9]) == self.buf[9]:
                    out.append((self.buf[:11], True))
                    self.buf = []
                else:
                    self._resync()
        return out

    def _resync(self):
        try:
            i = self.buf.index(0xA8, 1)
            self.buf = self.buf[i:]
        except ValueError:
            self.buf = []


def do_sniff(args):
    """Ascolta i byte grezzi dal bus (front-end collegato a un adattatore USB-UART)."""
    try:
        import serial
    except ImportError:
        raise SystemExit("serve pyserial: pip install pyserial")
    port = serial.Serial(args.port, args.baud, timeout=1)
    print("Sniff BUS SCS su %s @ %d 8N1 - premi un pulsante a muro... (Ctrl+C per uscire)"
          % (args.port, args.baud))
    asm = FrameAssembler()
    try:
        while True:
            chunk = port.read(128)
            if not chunk:
                continue
            for frame, ok in asm.feed(chunk):
                ts = time.strftime("%H:%M:%S")
                try:
                    desc = " | ".join(decode(frame))
                except ValueError as e:
                    desc = "[KO] %s" % e
                print("[%s] %s   %s" % (ts, fmt(frame), desc))
    except KeyboardInterrupt:
        print("\nstop.")


def do_send(args):
    """Invia una trama dal PC via adattatore USB-UART (prova del front-end TX)."""
    try:
        import serial
    except ImportError:
        raise SystemExit("serve pyserial: pip install pyserial")
    frame = parse_hex(args.trama)
    if len(frame) not in (7, 11):
        raise SystemExit("trama di %d byte: attesi 7 o 11" % len(frame))
    port = serial.Serial(args.port, args.baud, timeout=1)
    time.sleep(0.5)
    for i in range(args.repeat):
        port.write(bytes(frame))
        port.flush()
        print("inviata %d/%d: %s" % (i + 1, args.repeat, fmt(frame)))
        time.sleep(args.gap)
    port.close()


def main():
    ap = argparse.ArgumentParser(description="Utility BUS SCS (BTicino MyHOME)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="costruisce una trama")
    b.add_argument("tipo", choices=["light", "dim", "shutter", "raw"])
    b.add_argument("rest", nargs="*",
                   help="<A> <PL> <valore> | per raw: la sequenza hex")
    b.add_argument("--fix", action="store_true", help="correggi il checksum (solo raw)")
    b.set_defaults(func=do_build)

    d = sub.add_parser("decode", help="decodifica una trama")
    d.add_argument("trama")
    d.set_defaults(func=do_decode)

    l = sub.add_parser("log", help="analizza un log del monitor seriale")
    l.add_argument("file")
    l.set_defaults(func=do_log)

    s = sub.add_parser("listen", help="ascolto live dal monitor dell'ESP32 (pyserial)")
    s.add_argument("port")
    s.add_argument("--baud", type=int, default=115200)
    s.set_defaults(func=do_listen)

    sn = sub.add_parser("sniff", help="ascolto byte grezzi del bus da USB-UART (9600 8N1)")
    sn.add_argument("port")
    sn.add_argument("--baud", type=int, default=9600)
    sn.set_defaults(func=do_sniff)

    sd = sub.add_parser("send", help="invia una trama da USB-UART (prova front-end TX)")
    sd.add_argument("port")
    sd.add_argument("trama")
    sd.add_argument("--baud", type=int, default=9600)
    sd.add_argument("--repeat", type=int, default=1, help="numero di invii (default 1)")
    sd.add_argument("--gap", type=float, default=0.3, help="pausa tra gli invii (s)")
    sd.set_defaults(func=do_send)

    args = ap.parse_args()
    try:
        args.func(args)
    except (ValueError, OSError) as e:
        print("[!] %s" % e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
