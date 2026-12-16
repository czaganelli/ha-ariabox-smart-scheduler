# Ariabox Smart Scheduler 0.2.5 — Attivazione gruppi

- **Abilita gruppo** nella schermata Crea / Modifica gruppo, predefinito **Sì** anche per i gruppi esistenti.
- Se il gruppo è disabilitato lo Scheduler non esegue calendario, accensione anticipata, mantenimento setpoint, Eco FV o protezione vacanze.
- In modalità di controllo reale, se qualche Ariabox del gruppo è accesa, lo scheduler invia OFF e lo ribadisce al ciclo successivo (30 s) se necessario. In **Solo monitoraggio** non invia comandi OFF.
- La card Scheduler identifica i gruppi disabilitati e il loro stato.
- Le configurazioni dei calendari e lo storico dell'apprendimento non vengono modificati.

**Collaudo**: disabilitare un gruppo durante una fascia attiva, verificare gli OFF, poi riabilitare e verificare la normale gestione. Le prove hardware restano necessarie.
