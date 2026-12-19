# Ariabox Smart Scheduler 0.2.9 — Forzatura manuale singola Ariabox

La forzatura manuale funziona dalla **Ariabox Card 1.2.20** con durata 1/2/4/**8 ore** o fino alla disattivazione manuale.

- Lo Scheduler gestisce servizi `ariabox_scheduler.manual_start` e `ariabox_scheduler.manual_stop`.
- Solo il climate selezionato viene escluso dal controllo automatico: le altre macchine seguono calendario, setpoint e anticipi.
- Le forzature sono salvate e ripristinate dopo il riavvio, con scadenza assoluta.
- Alla scadenza o alla pressione di **Termina**, il climate torna al controllo Scheduler al ciclo successivo (circa 30 secondi).
- Nessun comando se Solo monitoraggio generale o di gruppo è attivo; blocchi energetici/chiusure impediscono nuove forzature.
- La card Scheduler mostra le forzature attive e la loro scadenza.

**Installazione:** aggiornare prima Smart Scheduler 0.2.9 e poi Ariabox Card 1.2.20; riavviare Home Assistant e ricaricare la dashboard. Testare su una sola Ariabox. Controllare che la modalità stagionale sia supportata.
