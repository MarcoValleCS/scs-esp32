# Roadmap

Stato al 8 dicembre 2026. Le voci sono ricavate da
[`docs/12-prove-effettuate.md`](docs/12-prove-effettuate.md) §5: quello che non è segnato come provato
lì va considerato **progettato ma non provato**.

## Firmware

- [ ] Provare il Bluetooth LE con un telefono Android (`docs/08-bluetooth-android.md`)
- [ ] Verificare il ricollegamento automatico del WiFi in un cambio di rete reale (0.17.4)
- [ ] Lasciare la scheda accesa per settimane e controllare memoria, riavvii e stabilità
- [ ] Capire se e come comandare gli attuatori F412 del controllo carichi senza A/PL (`docs/02` §7)
- [ ] Riprovare la scoperta Hue con più Echo e con nomi/gruppi personalizzati
- [ ] Aggiungere altri profili scheda solo se qualcuno li prova davvero

## Hardware

- [x] Stampare e provare la scatola DIN da 1 modulo (`hardware/enclosure/`) — stampata e provata il 12/12/2026 da Marco Capitanio ("Cap")
- [ ] Provare l'alimentazione dal bus o dai morsetti 1-2 dell'E46ADCN (`docs/11` §5)
- [ ] Provare il ponticello J3 "TX+" (carico 50 Ω) su un impianto con bus più "duro"
- [ ] Misurare il comportamento su impianti diversi dal 2003 di prova (livelli, soglia, disturbi)

## Documentazione e progetto

- [x] README in inglese (`README.en.md`)
- [x] File di comunità GitHub (contributi, sicurezza, template issue/PR)
- [x] CI che compila il firmware e controlla link, versioni e sincronia dei sorgenti
- [x] Aggiungere foto reali della PCB montata e dell'installazione
- [ ] Tradurre in inglese i documenti principali, se c'è interesse

Per proporre una voce nuova apri una issue con il template **Proposta / nuova funzione**.
