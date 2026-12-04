# 0.2.2

- Logo Ariabox locale (82 × 100 PNG).
- Storico persistente delle accensioni simulate, una registrazione per evento, massimo 90 per reparto; ultime 30 negli attributi.
- Sensore ultima_accensione_simulata e [scheda Lovelace YAML](docs/dashboard_monitoraggio.yaml) da aggiungere manualmente.
- Ulteriore controllo di sicurezza sui comandi climate in monitoraggio.

La previsione resta limitata agli eventi entro 24 ore fuori orario e fuori chiusura. Nessun recupero retroattivo. Non collaudato su HA reale; logo ad alta risoluzione non incluso.
