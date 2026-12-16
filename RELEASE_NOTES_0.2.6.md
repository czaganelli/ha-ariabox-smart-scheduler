# Ariabox Smart Scheduler 0.2.6 — Solo monitoraggio per gruppo

- Aggiunto **Solo monitoraggio per questo gruppo** in Crea / Modifica gruppo.
- L'opzione generale **Solo monitoraggio** resta prioritaria: se attiva, non vengono inviati comandi ad alcun gruppo.
- Se il monitoraggio generale è disattivato, i gruppi possono essere in gestione automatica o solo monitoraggio indipendentemente.
- I gruppi in monitoraggio non ricevono né comandi di accensione/spegnimento, né correzioni di setpoint o modalità; restano attivi calcoli, previsione e diagnostica.
- Anche un gruppo disabilitato non riceve comandi OFF se è in Solo monitoraggio: spegnere manualmente gli impianti, se necessario.
- La card Scheduler mostra lo stato del monitoraggio per ogni gruppo.
- I gruppi esistenti rimangono in gestione automatica (se già abilitata) perché il nuovo valore predefinito è **No**.

Collaudare prima su un solo gruppo e verificare che altri gruppi attivi continuino a ricevere comandi regolarmente.
