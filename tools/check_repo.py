#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_repo.py - controlli veloci prima di un commit o di una pull request.

Verifica:
  1. tutti i link relativi dei file Markdown (documenti e immagini);
  2. che il firmware PlatformIO e lo sketch Arduino IDE siano identici;
  3. che la versione del firmware sia la stessa in config.h, nello sketch,
     nel CHANGELOG e nel badge del README;
  4. che i file essenziali del repository ci siano;
  5. che non siano presenti file di configurazione con credenziali.

Uso:  python tools/check_repo.py
Esce con codice 1 se trova almeno un errore.
"""
from __future__ import annotations

import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Coppie di file che devono restare identici: PlatformIO -> sketch Arduino IDE.
FIRMWARE_PAIRS = [
    ("firmware/src/main.cpp", "firmware_arduino_ide/SCS_ESP32/SCS_ESP32.ino"),
    ("firmware/src/scs.cpp", "firmware_arduino_ide/SCS_ESP32/scs.cpp"),
    ("firmware/src/scs.h", "firmware_arduino_ide/SCS_ESP32/scs.h"),
    ("firmware/src/devices.cpp", "firmware_arduino_ide/SCS_ESP32/devices.cpp"),
    ("firmware/src/devices.h", "firmware_arduino_ide/SCS_ESP32/devices.h"),
    ("firmware/src/hue.cpp", "firmware_arduino_ide/SCS_ESP32/hue.cpp"),
    ("firmware/src/hue.h", "firmware_arduino_ide/SCS_ESP32/hue.h"),
    ("firmware/src/ble_uart.cpp", "firmware_arduino_ide/SCS_ESP32/ble_uart.cpp"),
    ("firmware/src/ble_uart.h", "firmware_arduino_ide/SCS_ESP32/ble_uart.h"),
    ("firmware/include/config.h", "firmware_arduino_ide/SCS_ESP32/config.h"),
]

REQUIRED_FILES = [
    "README.md",
    "README.en.md",
    "CHANGELOG.md",
    "LICENSE",
    "NOTICE.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
    "ROADMAP.md",
    "docs/README.md",
    "docs/01-hardware.md",
    "docs/13-prove-effettuate.md",
    "docs/15-pubblicazione-github.md",
    "hardware/README.md",
    "hardware/BOM.md",
    "hardware/pcb/README_JLCPCB.md",
    "firmware/README.md",
    "firmware/platformio.ini",
    "tools/README.md",
    ".github/workflows/ci.yml",
]

# File che contengono credenziali e non devono mai finire nel repository.
SECRET_FILES = [
    "secrets.h",
    "firmware/include/secrets.h",
    "firmware/secrets.h",
    "hardware/multiroom-amp/esphome/secrets.yaml",
    ".env",
]

SKIP_DIRS = {".git", ".pio", "build", "__pycache__", ".venv", "venv", "node_modules"}

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
HTML_SRC_RE = re.compile(r"""(?:src|href)=["']([^"']+)["']""")
FENCE_RE = re.compile(r"```.*?```", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
FW_VERSION_RE = re.compile(r'#define\s+FW_VERSION\s+"([0-9]+\.[0-9]+\.[0-9]+)"')
CHANGELOG_VERSION_RE = re.compile(r"^\|\s*\*\*([0-9]+\.[0-9]+\.[0-9]+)\*\*\s*\|", re.M)
README_BADGE_RE = re.compile(r"firmware-([0-9]+\.[0-9]+\.[0-9]+)-")

errors: list[str] = []
checks = 0


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def error(message: str) -> None:
    errors.append(message)


def iter_files(suffix: str):
    for path in ROOT.rglob(f"*{suffix}"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        yield path


def exists_exact(path: Path) -> bool:
    """True se il percorso esiste con esattamente le maiuscole/minuscole indicate.

    Su Windows il filesystem non distingue maiuscole e minuscole: un link
    `Docs/01.md` funzionerebbe in locale ma fallirebbe su Linux (CI e GitHub).
    """
    try:
        rel = path.resolve().relative_to(ROOT.resolve())
    except ValueError:
        return path.exists()
    current = ROOT
    for part in rel.parts:
        try:
            names = {p.name for p in current.iterdir()}
        except OSError:
            return False
        if part not in names:
            return False
        current = current / part
    return True


def check_links() -> None:
    global checks
    for md in iter_files(".md"):
        text = md.read_text(encoding="utf-8")
        text = FENCE_RE.sub("", text)
        text = INLINE_CODE_RE.sub("", text)
        links = [m.group(1) for m in LINK_RE.finditer(text)]
        links += [m.group(1) for m in HTML_SRC_RE.finditer(text)]
        for raw in links:
            link = raw.strip().strip("<>").split()[0]
            if not link or link.startswith(("#", "http://", "https://", "mailto:", "tel:")):
                continue
            target_part = urllib.parse.unquote(link.split("#", 1)[0])
            if not target_part:
                continue
            checks += 1
            target = (md.parent / target_part).resolve()
            if not exists_exact(target):
                error(f"{rel(md)}: link non trovato (controlla anche le maiuscole) -> {link}")


def check_firmware_sync() -> None:
    global checks
    for source, sketch in FIRMWARE_PAIRS:
        a, b = ROOT / source, ROOT / sketch
        checks += 1
        if not a.exists():
            error(f"file mancante: {source}")
        elif not b.exists():
            error(f"file mancante: {sketch}")
        elif a.read_bytes() != b.read_bytes():
            error(
                f"{source} e {sketch} sono diversi: "
                "esegui firmware_arduino_ide/aggiorna.ps1"
            )


def check_version() -> None:
    global checks
    paths = [
        ROOT / "firmware/include/config.h",
        ROOT / "firmware_arduino_ide/SCS_ESP32/config.h",
    ]
    versions = []
    for path in paths:
        checks += 1
        match = FW_VERSION_RE.search(path.read_text(encoding="utf-8"))
        if not match:
            error(f"{rel(path)}: FW_VERSION non trovato")
            return
        versions.append(match.group(1))

    if len(set(versions)) != 1:
        error("FW_VERSION diverso tra PlatformIO e sketch Arduino IDE: " + ", ".join(versions))
        return

    version = versions[0]
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = CHANGELOG_VERSION_RE.search(changelog)
    checks += 1
    if not match:
        error("CHANGELOG.md: nessuna versione nel formato | **x.y.z** |")
    elif match.group(1) != version:
        error(f"CHANGELOG.md riporta {match.group(1)}, config.h riporta {version}")

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    match = README_BADGE_RE.search(readme)
    checks += 1
    if match and match.group(1) != version:
        error(f"README.md: badge firmware {match.group(1)}, config.h riporta {version}")


def check_required_files() -> None:
    global checks
    for name in REQUIRED_FILES:
        checks += 1
        if not (ROOT / name).is_file():
            error(f"file essenziale mancante: {name}")


def check_secrets() -> None:
    global checks
    for name in SECRET_FILES:
        checks += 1
        if (ROOT / name).exists():
            error(
                f"{name} contiene credenziali e non deve stare nel repository "
                "(controlla .gitignore)"
            )


def main() -> int:
    check_links()
    check_firmware_sync()
    check_version()
    check_required_files()
    check_secrets()

    if errors:
        print(f"Controlli: {checks} - errori: {len(errors)}\n")
        for item in errors:
            print(f"  ERRORE  {item}")
        print()
        return 1

    print(f"Tutto ok: {checks} controlli superati.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
