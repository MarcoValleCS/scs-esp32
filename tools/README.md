# Strumenti

Utility per il bus SCS e per il repository. Non servono per il funzionamento della scheda: sono comode
per collaudo, diagnosi e manutenzione.

| File | Cosa fa |
|---|---|
| [`scs_tool.py`](scs_tool.py) | costruisce, decodifica e invia trame SCS; analizza i log del monitor seriale; ascolta il bus con un adattatore USB-UART |
| [`console_seriale.ps1`](console_seriale.ps1) | monitor seriale minimo che non tocca DTR/RTS (la XIAO non si riavvia aprendo la porta) |
| [`decodifica_backtrace.ps1`](decodifica_backtrace.ps1) | decodifica i backtrace degli crash ESP32 |
| [`check_repo.py`](check_repo.py) | controlla link, versioni, sincronia dei sorgenti e file essenziali prima di un commit |

## Esempi

```bash
python tools/scs_tool.py decode "A8 25 00 12 00 37 A3"
python tools/scs_tool.py build light 2 5 on
python tools/scs_tool.py log monitor.txt
python tools/scs_tool.py sniff COM7
python tools/check_repo.py
```

```powershell
.\tools\console_seriale.ps1 -Port COM9
```

`scs_tool.py` richiede solo la libreria standard di Python; per `sniff`/`send` serve `pyserial`
(`pip install pyserial`).
