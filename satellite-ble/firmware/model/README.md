# Modello della parola di attivazione

`hey_jarvis.tflite` e `hey_jarvis.json` vengono senza modifiche da
[esphome/micro-wake-word-models](https://github.com/esphome/micro-wake-word-models)
(modello microWakeWord "Hey Jarvis" v2, autore Kevin Ahrendt).

Licenza: **Apache License 2.0**, testo in [`LICENSE-Apache-2.0.txt`](LICENSE-Apache-2.0.txt).
Non è coperto dalla licenza MIT del resto del software.

Per un'altra parola dello stesso archivio (es. `okay_nabu`, `alexa`) basta sostituire il file
`.tflite`, aggiornare il nome in `CMakeLists.txt` e soglia/finestra in `src/wakeword.cc` con i
valori del suo `.json`, e la tabella `WAKE_WORDS` in `const.py` dell'integrazione.
