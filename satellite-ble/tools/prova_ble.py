"""Prova del satellite vocale BLE dal PC, senza Home Assistant.

Si collega al satellite, stampa gli eventi e salva in WAV l'audio di ogni
frase (dopo "hey jarvis", oppure a comando con --ptt).

Uso:
  python prova_ble.py                 # aspetta "hey jarvis", salva frase_N.wav
  python prova_ble.py --ptt 4         # registra 4 secondi senza parola di attivazione
  python prova_ble.py --address AA:BB:CC:DD:EE:FF

Serve: pip install bleak
Attenzione: se il satellite è già collegato a Home Assistant, questa prova
usa la seconda connessione che il firmware permette.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
from pathlib import Path
import time
import wave

from bleak import BleakClient, BleakScanner

_ADPCM = (
    Path(__file__).resolve().parent.parent
    / "homeassistant/custom_components/ble_voice_satellite/adpcm.py"
)
_spec = importlib.util.spec_from_file_location("adpcm", _ADPCM)
adpcm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(adpcm)

SERVICE_UUID = "7a1e0001-5c3b-4d6e-9f10-6a7b8c9d0e1f"
AUDIO_UUID = "7a1e0002-5c3b-4d6e-9f10-6a7b8c9d0e1f"
CTRL_UUID = "7a1e0003-5c3b-4d6e-9f10-6a7b8c9d0e1f"

EVT_WAKE, EVT_AUDIO_END, EVT_HELLO = 0x01, 0x02, 0x03
CMD_STOP, CMD_START, CMD_STATE = 0x10, 0x11, 0x12


class Recorder:
    def __init__(self, outdir: Path) -> None:
        self.outdir = outdir
        self.pcm = bytearray()
        self.active = False
        self.count = 0
        self.packets = 0
        self.lost = 0
        self.last_seq: int | None = None
        self.t0 = 0.0
        self.done = asyncio.Event()

    def start(self) -> None:
        self.pcm.clear()
        self.active = True
        self.packets = self.lost = 0
        self.last_seq = None
        self.t0 = time.monotonic()

    def audio(self, data: bytes) -> None:
        seq, pcm = adpcm.decode_packet(data)
        if self.last_seq is not None:
            self.lost += (seq - self.last_seq - 1) & 0xFF
        self.last_seq = seq
        self.packets += 1
        if self.active:
            self.pcm += pcm

    def stop(self, reason: str) -> None:
        if not self.active:
            return
        self.active = False
        self.count += 1
        dt = time.monotonic() - self.t0
        path = self.outdir / f"frase_{self.count}.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(bytes(self.pcm))
        samples = len(self.pcm) // 2
        peak = max((abs(int.from_bytes(self.pcm[i:i + 2], "little", signed=True))
                    for i in range(0, len(self.pcm), 2)), default=0)
        print(
            f"  fine audio ({reason}): {samples / 16000:.2f} s di audio in {dt:.2f} s, "
            f"{self.packets} pacchetti, persi {self.lost}, picco {peak} -> {path.name}"
        )
        self.done.set()


async def find_address(timeout: float) -> str:
    print(f"Cerco il satellite per {timeout:.0f} s...")
    dev = await BleakScanner.find_device_by_filter(
        lambda d, adv: SERVICE_UUID in [u.lower() for u in adv.service_uuids],
        timeout=timeout,
    )
    if dev is None:
        raise SystemExit("Satellite non trovato")
    print(f"Trovato {dev.name} {dev.address}")
    return dev.address


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--address")
    ap.add_argument("--ptt", type=float, help="secondi di registrazione a comando")
    ap.add_argument("--minutes", type=float, default=10, help="durata della prova")
    ap.add_argument("--out", default=".", help="cartella dei WAV")
    args = ap.parse_args()

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    rec = Recorder(outdir)
    address = args.address or await find_address(15)

    async with BleakClient(address, timeout=20) as client:
        print(f"Collegato, MTU {client.mtu_size}")

        def on_ctrl(_c, data: bytearray) -> None:
            d = bytes(data)
            stamp = time.strftime("%H:%M:%S")
            if d[0] == EVT_WAKE:
                print(f"{stamp} HEY JARVIS (parola {d[1]}, probabilità {d[2]}/255)")
                rec.start()
            elif d[0] == EVT_AUDIO_END:
                rec.stop(f"motivo {d[1] if len(d) > 1 else '?'}")
            elif d[0] == EVT_HELLO:
                print(f"{stamp} firmware {d[2]}.{d[3]}.{d[4]}, protocollo {d[1]}")
            else:
                print(f"{stamp} evento {d.hex()}")

        await client.start_notify(CTRL_UUID, on_ctrl)
        await client.start_notify(AUDIO_UUID, lambda _c, d: rec.audio(bytes(d)))

        if args.ptt:
            print(f"Registro {args.ptt} s: parla adesso")
            rec.start()
            await client.write_gatt_char(CTRL_UUID, bytes([CMD_START]), response=True)
            await asyncio.sleep(args.ptt)
            await client.write_gatt_char(CTRL_UUID, bytes([CMD_STOP]), response=True)
            await asyncio.sleep(0.5)
            rec.stop("ptt")
            return

        print(f"Di' \"hey jarvis\" e poi un comando (prova di {args.minutes:.0f} minuti)")
        end = time.monotonic() + args.minutes * 60
        while time.monotonic() < end and client.is_connected:
            rec.done.clear()
            try:
                await asyncio.wait_for(rec.done.wait(), timeout=1)
            except TimeoutError:
                # Senza Home Assistant nessuno chiude lo streaming: dopo 4 s lo fermo io
                if rec.active and time.monotonic() - rec.t0 > 4:
                    await client.write_gatt_char(CTRL_UUID, bytes([CMD_STOP]), response=True)


if __name__ == "__main__":
    asyncio.run(main())
