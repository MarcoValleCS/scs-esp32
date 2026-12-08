# Home Assistant

Il firmware pubblica i dispositivi con **MQTT discovery**: in Home Assistant compaiono da soli dopo
aver configurato il broker. La guida completa è in
[`docs/04-home-assistant-scs.md`](../docs/04-home-assistant-scs.md).

[`esempi_home_assistant.yaml`](esempi_home_assistant.yaml) contiene esempi di:

- una `mqtt light` pronta da copiare;
- automazioni che usano i pulsanti a muro come trigger;
- un servizio per inviare trame grezze.

Non è un pacchetto da installare: sono frammenti da adattare alla propria configurazione. I nomi dei
topic dipendono da `id` (default `scscasa`), impostabile con il comando `id <nome>`.
