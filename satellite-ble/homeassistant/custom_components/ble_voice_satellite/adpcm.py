"""Decodifica dei pacchetti audio IMA ADPCM del satellite.

Pacchetto (notifica sulla caratteristica AUDIO):
  byte 0      numero di sequenza (0-255, cresce di 1 a pacchetto)
  byte 1-2    predittore iniziale, int16 little endian
  byte 3      indice del passo iniziale (0-88)
  byte 4...   campioni a 4 bit, prima il nibble basso, 2 campioni per byte

Ogni pacchetto porta lo stato iniziale, quindi si decodifica da solo anche se
il precedente è andato perso.
"""

from __future__ import annotations

from array import array
import sys

_INDEX_TABLE = (-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8)

_STEP_TABLE = (
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41,
    45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190,
    209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724,
    796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272,
    2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132,
    7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350,
    22385, 24623, 27086, 29794, 32767,
)

HEADER_SIZE = 4


def decode_packet(packet: bytes) -> tuple[int, bytes]:
    """Decodifica un pacchetto. Restituisce (sequenza, PCM 16 bit LE mono)."""
    if len(packet) < HEADER_SIZE:
        raise ValueError("pacchetto audio troppo corto")

    seq = packet[0]
    predictor = int.from_bytes(packet[1:3], "little", signed=True)
    index = packet[3]
    if index > 88:
        raise ValueError("indice ADPCM fuori scala")

    out = array("h")
    append = out.append
    step_table = _STEP_TABLE
    index_table = _INDEX_TABLE

    for byte in packet[HEADER_SIZE:]:
        for nibble in (byte & 0x0F, byte >> 4):
            step = step_table[index]
            diff = step >> 3
            if nibble & 4:
                diff += step
            if nibble & 2:
                diff += step >> 1
            if nibble & 1:
                diff += step >> 2
            if nibble & 8:
                predictor -= diff
                if predictor < -32768:
                    predictor = -32768
            else:
                predictor += diff
                if predictor > 32767:
                    predictor = 32767
            index += index_table[nibble]
            if index < 0:
                index = 0
            elif index > 88:
                index = 88
            append(predictor)

    if sys.byteorder != "little":
        out.byteswap()
    return seq, out.tobytes()
