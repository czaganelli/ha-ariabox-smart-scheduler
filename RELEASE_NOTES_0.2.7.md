# Ariabox Smart Scheduler 0.2.7 — Gruppi disabilitati senza comandi

## Modifica richiesta
- **Disabilitare un gruppo esclude completamente i comandi automatici**: lo Scheduler non invia accensioni, spegnimenti, modifiche del setpoint o modalità al gruppo.
- In particolare **non forza più OFF** ogni 30 secondi come nella precedente versione 0.2.5/0.2.6.
- Il gruppo resta visibile in diagnostica; puoi comandare manualmente le unità e lasciarle nello stato desiderato.
- Il calendario e l'Adaptive Start del gruppo sono ignorati quando questo è disabilitato.
- Disabilitare un gruppo **non spegne le macchine già accese**: per spegnerle bisogna intervenire manualmente o con un sistema separato.
- I gruppi già configurati mantengono lo stato abilitato/disabilitato.

## Altro
- Nuova voce **❔ Guida alle opzioni** nello Scheduler, con spiegazioni delle precedenze e dei principali parametri.
- Non vengono modificati i nomi delle entità, i dati storici né il controllo degli altri gruppi.

Dopo l'aggiornamento riavviare Home Assistant e collaudare un gruppo disabilitato sia con calendario ON che OFF.
