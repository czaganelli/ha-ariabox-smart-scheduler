# Changelog

## 0.2.1 — monitoraggio sperimentale

- Modalità Solo monitoraggio attiva per default: nessun comando climate.
- Sensore timestamp della prossima accensione per reparto, con attributi di previsione.
- Default apprendimento 10 giorni, anticipo massimo 360 minuti (configurabile fino a 720), riserva 120 minuti, margine 20 minuti. Le opzioni già salvate restano invariate.
- La previsione è disponibile fuori dalle fasce di lavoro e dalle chiusure, per eventi entro 24 ore.

Non collaudato su Home Assistant reale. Sensori di stato sperimentali, non ancora registrati come entità di piattaforma. Importazione Recorder e diagnostica avanzata non implementate.


## 0.2.0 — sperimentale
- Adaptive Start per gruppo e storico persistente.
- Protezione vacanze con isteresi configurabile e setpoint minimo 17 °C.
- Calendario festività e comandi coordinati.
- Manuale italiano in docs.
- Collaudo reale ancora necessario; importazione Recorder e diagnostica avanzata non implementate.

## 0.1.2
- Prima versione con gruppi, calendari, stagioni e ottimizzazione FV.
