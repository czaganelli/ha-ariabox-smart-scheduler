# 0.2.0 — versione sperimentale

- Adaptive Start di gruppo con campioni ogni 5 minuti e storico persistente.
- Protezione vacanze opzionale, setpoint fisico 17 °C, isteresi ±1 °C.
- Comandi coordinati per reparto e configurazione grafica.
- Calendario festività opzionale.

[Manuale in italiano](docs/MANUALE_IT_0.2.0.md) (bozza delle specifiche).

Limitazioni: non collaudato su Home Assistant reale; apprendimento dai nuovi campioni, nessuna importazione Recorder, nessuna dashboard diagnostica o previsione meteo. Modello basato sulle velocità osservate, non ancora sulla dispersione notturna. Verificare su un gruppo prima di abilitare l'intero impianto. Protezione non sostitutiva di un antigelo indipendente.
