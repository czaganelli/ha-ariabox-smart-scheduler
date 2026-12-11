# Ariabox Smart Scheduler

Integrazione Home Assistant per la gestione coordinata delle unità climate per reparto, con calendari, ottimizzazione energetica e previsione di accensione. Release documentata: **0.2.3**.

## Funzionalità
- Configurazione grafica di gruppi, calendari e macchine; elenco gruppi e controllo assegnazioni duplicate.
- Accensione coordinata per reparto e controllo modalità/setpoint durante l'orario.
- Calendario chiusure e festività opzionale, blocco energetico e protezione vacanze.
- Adaptive Start con campioni ogni 5 minuti e storico persistente; apprendimento predefinito 10 giorni, anticipo massimo 360 minuti (fino a 720), riserva 120 e margine 20.
- Protezione vacanze con setpoint fisico 17 °C e isteresi ±1 °C.
- Eco FV: compensazione incrementale 0,5 °C per macchina in funzione dello scambio rete; surplus stabile 5 minuti, incremento ogni 10 minuti, riduzione su importazione stabile 2 minuti ogni 60 secondi.
- Protezione setpoint e modalità; ciclo 30 secondi.
- Solo monitoraggio attivo per default, senza comandi climate.
- Previsione prossima accensione per reparto e storico simulazioni persistente (90 eventi per reparto, ultime 30 negli attributi).
- Card riepilogativa in sola lettura, layout mini/compact/extended, consumi tramite alias YAML o mapping esplicito.

## Installazione
Installare la cartella custom_components/ariabox_scheduler tramite repository personalizzato di tipo Integrazione oppure manualmente. Riavviare Home Assistant, aggiungere Ariabox Smart Scheduler da Impostazioni > Dispositivi e servizi.

## Configurazione
Lasciare disabilitato il controllo durante la configurazione. Selezionare le sorgenti (calendario chiusure, sensore scambio rete, eventuale blocco energetico), verificando segno e unità W/kW. Creare un gruppo per reparto con calendario e climate. Ogni macchina può appartenere a un solo gruppo. Per spostarla rimuoverla prima dal gruppo originale.

Verificare inizialmente in Solo monitoraggio e poi su un solo gruppo. Disattivare automazioni concorrenti. Disabilitare lo scheduler o eliminare un gruppo non spegne automaticamente le macchine.

## Dashboard
Dopo il riavvio aggiungere la risorsa Lovelace `/ariabox_scheduler_card.js` come modulo JavaScript.
```yaml
type: custom:ariabox-scheduler-card
layout: compact
```
Disponibile anche la [dashboard YAML di monitoraggio](docs/dashboard_monitoraggio.yaml).

## Limiti e sicurezza
Le funzionalità pubblicate sono state provate dall'utente su più impianti Home Assistant reali. La previsione riguarda eventi entro 24 ore fuori orario e fuori chiusura. Nessuna importazione Recorder, previsione meteo o calendario multiplo per gruppo ancora pubblicati. Il modello apprende dai nuovi campioni. Nessuna garanzia di evitare importazione dalla rete. Il comando manuale OFF durante l'orario può essere seguito da riavvio su soglia. Verificare set_temperature a macchina spenta. Non sostituisce protezioni hardware o antigelo indipendenti.

## Documentazione
[Manuale italiano](docs/MANUALE_IT_0.2.1.md) · [Changelog](CHANGELOG.md) · [Ariabox Modbus](https://github.com/czaganelli/ha-ariabox) · [Ariabox Card](https://github.com/czaganelli/ha-ariabox-card)

## Collaudo continuo
Le nuove funzionalità vengono provate dall'utente su più impianti Home Assistant. Le anomalie riscontrate vengono segnalate per la correzione nelle versioni successive. Il collaudo non implica l'assenza di difetti o la compatibilità universale.

## Obiettivo del progetto
Sviluppare una soluzione riutilizzabile su impianti differenti, evitando configurazioni specifiche di un singolo sito. Privilegiare entità standard Home Assistant, parametri configurabili, compatibilità retroattiva e diagnostica. L'estensione a nuovi modelli e profili generici è un obiettivo di sviluppo, non una garanzia di compatibilità con qualsiasi dispositivo.
