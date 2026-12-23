# Ariabox Smart Scheduler — Manuale utente

## 1. Scopo
Gestire gruppi di climatizzatori Ariabox tramite Home Assistant, coordinando calendari, comfort, anticipo di accensione e consumi.

## 2. Prerequisiti e installazione
Home Assistant, entità climate funzionanti, calendari di reparto e sensore esterno. Per l'ottimizzazione fotovoltaica serve un sensore di potenza di scambio con la rete. Installare o aggiornare il repository tramite Marketplace/HACS, riavviare Home Assistant e configurare l'integrazione. Verificare le istruzioni della release effettiva.

## 3. Configurazione dei gruppi
Ogni gruppo rappresenta un ambiente termico comune. Selezionare le entità climate e il calendario corrispondente. Non assegnare una macchina a più gruppi.

Esempio impianto:

| Reparto | Macchine | Calendario |
|---|---|---|
| Montaggio | 01–04 | calendar.clima_montaggio |
| Saldatore | 05 | calendar.clima_saldatore |
| Officina | 06–08 | calendar.clima_officina |
| Magazzino | 09–10 | calendar.clima_magazzino |

Ogni macchina segue il proprio orario di anticipo. Il ritardo configurato tra gli avvii vale nel singolo gruppo. La partenza fisica dei compressori dipende dalle protezioni interne.

## 4. Calendari e stagioni
Gli eventi dei calendari di reparto indicano le fasce di occupazione, non l'orario anticipato di accensione. Selezionare un calendario generale di chiusure, ad esempio calendar.clima_vacanze, e facoltativamente un calendario delle festività. Le chiusure prevalgono sugli orari lavorativi e sull'ottimizzazione FV, salvo protezione termica abilitata. Gli eventi di intera giornata sono interpretati nel fuso locale; la data finale dei calendari è normalmente esclusiva.

Valori iniziali proposti: riscaldamento dal 15 ottobre a 20 °C, raffreddamento dal 15 aprile a 26 °C. Modificabili. Durante l'occupazione le macchine avviate rimangono accese fino alla fine della fascia, salvo protezioni, e modulano autonomamente.

## 5. Adaptive Start
Ogni Ariabox apprende dai propri campioni, raccolti ogni cinque minuti. Per impostazione predefinita la finestra di apprendimento è di dieci giorni. In inverno servono tre riscaldamenti validi per stimare la velocità e tre pause valide per stimare la dispersione.

Quando la macchina ha bisogno di calore e la velocità è ancora sconosciuta, si applica la riserva configurata più il margine. Con le impostazioni iniziali sono 120 minuti più 20, con un massimo di 360 minuti. In assenza di dati sulla dispersione si usa la temperatura ambiente attuale.

Esempio: ingresso ore 08:00, anticipo stimato 90 minuti e margine 10 minuti: comando alle 06:20, salvo chiusure e limiti. Dopo una lunga chiusura il modello considera le temperature reali; se il blocco termina troppo tardi, il comfort potrebbe essere raggiunto dopo l'ingresso.

## 6. Vacanze e protezione termica
La protezione si configura per reparto. Lo Scheduler valuta la temperatura di ciascuna Ariabox. Con soglia a 10 °C e isteresi di ±1 °C accende la singola unità a 9 °C o meno e la spegne a 11 °C o più, rispettando i tempi minimi. Il setpoint di mantenimento rispetta il limite operativo di 16 °C per Current e 17 °C per Legacy.

Tempi minimi proposti: ON 15 minuti, OFF 10 minuti. Possono causare superamento delle soglie. Verificare che il limite superiore sia raggiungibile con il setpoint fisico. La protezione non sostituisce un sistema antigelo indipendente: guasti, assenza di alimentazione o sensori indisponibili possono impedirne il funzionamento.

## 7. Fotovoltaico
Selezionare il sensore di scambio rete (esempio sensor.solaredge_m1_ac_power) e verificare unità e segno importazione/esportazione. L'ottimizzazione varia gradualmente i setpoint entro limiti configurabili, aumentando in inverno e diminuendo in estate quando c'è surplus. Non forza accensioni durante chiusure. Parametri proposti: surplus stabile 5 minuti, incrementi ogni 10 minuti, riduzione dopo 2 minuti di importazione. In caso di perdita del sensore, annullare la compensazione. Rispettare sempre i limiti delle macchine.

## 8. Dashboard e diagnostica

La scheda mostra l’orario del prossimo turno e la prima accensione prevista. Espandere il reparto per vedere temperatura, anticipo, motivo di funzionamento e campioni di ciascuna Ariabox.

## 9. Collaudo e risoluzione problemi
Prima di attivare il controllo automatico verificare modalità, limiti di temperatura, calendari, fuso orario, disponibilità dei sensori e segno del misuratore FV. Disattivare automazioni concorrenti che modificano le stesse entità. Provare inizialmente un solo gruppo. Verificare accensione, spegnimento, riavvio di Home Assistant, chiusura e recupero dei dati. Non considerare una temperatura non disponibile come zero. Segnalare guasti e comandi non confermati.

## 10. Solo monitoraggio

Lasciare attiva questa opzione durante il collaudo per verificare le previsioni senza inviare comandi alle macchine. Negli strumenti per sviluppatori è disponibile il sensore `sensor.ariabox_scheduler_<reparto>_prossima_accensione`. Per un esempio vedere la [dashboard di monitoraggio](dashboard_monitoraggio.yaml).
