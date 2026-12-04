# Ariabox Smart Scheduler — Manuale utente

**Versione sperimentale: 0.2.1 — Bozza di sviluppo, non ancora operativa.** Le funzioni e i parametri descritti sono specifiche concordate; le schermate e le procedure definitive saranno verificate prima della release.

## 1. Scopo
Gestire gruppi di climatizzatori Ariabox tramite Home Assistant, coordinando calendari, comfort, anticipo di accensione e consumi.

## 2. Prerequisiti e installazione
Home Assistant, entità climate funzionanti, calendari di reparto e sensore esterno. Per l'ottimizzazione fotovoltaica serve un sensore di potenza di scambio con la rete. Dopo la pubblicazione, installare o aggiornare il repository tramite Marketplace/HACS, riavviare Home Assistant e configurare l'integrazione. Verificare le istruzioni della release effettiva.

## 3. Configurazione dei gruppi
Ogni gruppo rappresenta un ambiente termico comune. Selezionare le entità climate e il calendario corrispondente. Non assegnare una macchina a più gruppi.

Esempio impianto:

| Reparto | Macchine | Calendario |
|---|---|---|
| Montaggio | 01–04 | calendar.clima_montaggio |
| Saldatore | 05 | calendar.clima_saldatore |
| Officina | 06–08 | calendar.clima_officina |
| Magazzino | 09–10 | calendar.clima_magazzino |

Tutte le macchine di un gruppo ricevono il comando di accensione insieme. Ritardo opzionale fra comandi: 0–60 secondi, predefinito 0. La partenza fisica dei compressori dipende dalle protezioni interne.

## 4. Calendari e stagioni
Gli eventi dei calendari di reparto indicano le fasce di occupazione, non l'orario anticipato di accensione. Selezionare un calendario generale di chiusure, ad esempio calendar.clima_vacanze, e facoltativamente un calendario delle festività. Le chiusure prevalgono sugli orari lavorativi e sull'ottimizzazione FV, salvo protezione termica abilitata. Gli eventi di intera giornata sono interpretati nel fuso locale; la data finale dei calendari è normalmente esclusiva.

Valori iniziali proposti: riscaldamento dal 15 ottobre a 20 °C, raffreddamento dal 15 aprile a 26 °C. Modificabili. Durante l'occupazione le macchine avviate rimangono accese fino alla fine della fascia, salvo protezioni, e modulano autonomamente.

## 5. Adaptive Start
Il modello apprende la velocità di variazione della temperatura media del reparto, la dispersione a macchine spente e l'influenza della temperatura esterna. Un solo orario di accensione per gruppo. Le misure individuali servono anche alla diagnostica.
Parametri iniziali: storico 10 giorni, campionamento 5 minuti, anticipo massimo 360 minuti, margine 20 minuti, anticipo di riserva 120 minuti. Importazione iniziale nei limiti del Recorder (10 giorni nell'impianto di esempio); memoria persistente separata prevista. In assenza di dati sufficienti utilizzare il valore di riserva. Le previsioni non garantiscono il raggiungimento del comfort.

Esempio: ingresso ore 08:00, anticipo stimato 90 minuti e margine 10 minuti: comando alle 06:20, salvo chiusure e limiti. Dopo una lunga chiusura il modello considera le temperature reali; se il blocco termina troppo tardi, il comfort potrebbe essere raggiunto dopo l'ingresso.

## 6. Vacanze e protezione termica
La protezione è opzionale e configurabile per reparto. In inverno, sotto il minimo fisico Ariabox di 17 °C, lo Scheduler agisce da termostato esterno. Non invia setpoint inferiori a 17 °C. Riferimento: temperatura minima valida del gruppo.
Con mantenimento 10 °C e isteresi ±1 °C:
- a 9 °C o meno: accendere il gruppo in riscaldamento con setpoint 17 °C;
- a 11 °C o più: spegnere il gruppo;
- fra le soglie: mantenere lo stato precedente.
Tempi minimi proposti: ON 15 minuti, OFF 10 minuti. Possono causare superamento delle soglie. Verificare che il limite superiore sia raggiungibile con il setpoint fisico. La protezione non sostituisce un sistema antigelo indipendente: guasti, assenza di alimentazione o sensori indisponibili possono impedirne il funzionamento.

## 7. Fotovoltaico
Selezionare il sensore di scambio rete (esempio sensor.solaredge_m1_ac_power) e verificare unità e segno importazione/esportazione. L'ottimizzazione varia gradualmente i setpoint entro limiti configurabili, aumentando in inverno e diminuendo in estate quando c'è surplus. Non forza accensioni durante chiusure. Parametri proposti: surplus stabile 5 minuti, incrementi ogni 10 minuti, riduzione dopo 2 minuti di importazione. In caso di perdita del sensore, annullare la compensazione. Rispettare sempre i limiti delle macchine.

## 8. Dashboard e diagnostica previste
Visualizzare per gruppo: stato, temperatura media e minima, calendario, prossima accensione, anticipo, affidabilità della previsione, errore rispetto all'obiettivo e compensazione FV. Prevedere reset dell'apprendimento e protezione setpoint. Le entità e le schermate definitive saranno documentate dopo l'implementazione.

## 9. Collaudo e risoluzione problemi
Prima di attivare il controllo automatico verificare modalità, limiti di temperatura, calendari, fuso orario, disponibilità dei sensori e segno del misuratore FV. Disattivare automazioni concorrenti che modificano le stesse entità. Provare inizialmente un solo gruppo. Verificare accensione, spegnimento, riavvio di Home Assistant, chiusura e recupero dei dati. Non considerare una temperatura non disponibile come zero. Segnalare guasti e comandi non confermati.

## 10. Stato della documentazione
Questa bozza descrive le specifiche della futura 0.2.0, non certifica funzioni già implementate. Prima della release completare con schermate reali, nomi effettivi delle opzioni, procedure di migrazione e risultati dei test. Nessuna pubblicazione della release è autorizzata dalla sola modifica di questo documento.

## Modalità Solo monitoraggio (0.2.1)
Attiva per default. Non invia comandi climate, anche se il controllo è abilitato. Configurare gruppi e calendari, lasciare Solo monitoraggio attivo. Cercare negli strumenti sviluppatore il sensore sensor.ariabox_scheduler_<reparto>_prossima_accensione. Le previsioni sono disponibili fuori orario e fuori chiusura per eventi entro 24 ore. I dati iniziano ad accumularsi dopo l'installazione; nessuna importazione Recorder. Verificare le opzioni già salvate, che non vengono sovrascritte.
