# Changelog

## 0.5.6

- Precisata la condizione di raccolta: il turno in corso è valido solo quando il calendario di lavoro è `on` e non è attiva alcuna chiusura o festività. In alternativa è sufficiente un avviamento futuro effettivamente individuato nel calendario.
- Se non esiste un turno corrente valido né un avviamento futuro, la raccolta resta sospesa e lo storico persistente non viene modificato.
- Confermate la raccolta indipendente per gruppo e la distinzione diagnostica tra anticipo appreso e anticipo di riserva introdotte nella 0.5.5.

## 0.5.5

- La raccolta dei campioni è limitata ai gruppi con un turno già in corso (calendario attivo e nessuna chiusura) oppure con un avviamento futuro effettivamente presente nel calendario. Se non esiste né un turno corrente né uno futuro, non vengono aggiunti campioni e lo storico esistente resta invariato.
- La raccolta è eseguita separatamente per gruppo, così il calendario di un reparto non abilita campioni per gli altri.
- La diagnostica distingue esplicitamente la fonte dell'anticipo (`Appreso`, `Riserva`, `Stima` o `Nessuno`) e indica i minuti attribuiti alla riserva senza presentarli come velocità di riscaldamento appresa.
- Aggiunti test per assenza di turni, turno già in corso e identificazione dell'anticipo di riserva.
- Nessuna modifica ai comandi HVAC, ai setpoint, alle regole di accensione/spegnimento o allo storico già memorizzato.

## 0.5.4

- L'apprendimento del riscaldamento considera soltanto sessioni prolungate iniziate durante il lavoro: una sessione deve durare almeno 30 minuti. Le brevi riaccensioni tipiche del mantenimento (20–25 minuti) sono escluse.
- Viene considerata al massimo una sessione valida per giorno lavorativo e per Ariabox; una prima sessione breve o non valida non impedisce di utilizzare una successiva sessione prolungata nello stesso turno.
- I campioni registrano il giorno lavorativo effettivo del calendario del gruppo. La finestra conserva gli ultimi 10 giorni lavorativi, non gli ultimi 10 giorni solari: weekend, festività e chiusure prolungate non consumano la finestra.
- Le pause OFF precedenti alla sessione restano disponibili per riconoscere una vera ripartenza. Lo storico precedente alla marcatura viene escluso dall'apprendimento, perché non consente di distinguere in modo affidabile mantenimento e avviamento.
- Aggiunti test per esclusione dei cicli brevi, una sola sessione utile al giorno, conservazione della finestra durante le chiusure e indipendenza dell'apprendimento della dispersione.
- Nessuna modifica ai comandi HVAC, ai setpoint o alle regole di accensione e spegnimento.

## 0.5.2

- Accettate salite parziali con almeno 15 minuti di riscaldamento effettivo fino al massimo confermato, per valorizzare cicli brevi con campionamento ogni 5 minuti.
- Restano obbligatori un aumento di almeno 0,5 °C, la conferma del massimo con una lettura successiva e tre sessioni indipendenti.
- Restano invariati il riconoscimento delle pause, il raggruppamento delle brevi interruzioni OFF, la priorità delle salite complete e il riutilizzo dello storico.
- Aggiunti test per salite confermate di 15–25 minuti e per picchi brevi non confermati.
- Nessuna modifica ai comandi HVAC, ai setpoint, ai calendari o allo storico persistente.

## 0.5.1

- Apprendimento del riscaldamento per sessioni: unisce brevi interruzioni OFF fino a 42 minuti tra campioni di riscaldamento.
- Stima parziale basata sull'aumento confermato e sul tempo trascorso, comprese le pause; richiede tre sessioni indipendenti.
- Mantiene la priorità dei cicli completi e il riutilizzo dello storico esistente.
- Test di regressione per sessioni con pause brevi e interruzioni dello storico.

## 0.5.0 — Apprendimento delle salite parziali e sensori Legacy

- L’apprendimento invernale considera anche cicli di riscaldamento che non hanno ancora raggiunto il setpoint, purché siano preceduti da una pausa OFF valida di almeno 60 minuti e da una riaccensione riconosciuta entro 12 minuti.
- Le salite parziali richiedono un aumento misurabile di almeno 0,5 °C, una durata di almeno 30 minuti e una lettura massima confermata da una lettura successiva. Le letture piatte non vengono interpretate come riscaldamento.
- Le finestre di apprendimento possono durare anche diverse ore: questo consente di gestire le Ariabox Legacy, i cui sensori riportano soltanto gradi interi e possono restare sullo stesso valore per molti campioni prima di avanzare di 1 °C.
- La velocità parziale viene calcolata sull’intero tempo trascorso fino al primo massimo confermato. È utilizzata come riserva soltanto quando non sono disponibili almeno tre salite complete indipendenti.
- Le salite complete mantengono la precedenza e tutti i criteri precedenti: pausa OFF di almeno 60 minuti, margine iniziale di 0,5 °C, almeno 15 minuti di salita e due letture consecutive al setpoint; sono sempre necessarie tre salite complete per confermare il modello completo.
- La diagnostica individuale espone il numero di salite parziali, la relativa velocità in °C/ora e il tipo di stima attualmente utilizzato (completa, parziale o riserva).
- Aggiunti test per sensori a gradi interi, salite lente, cicli parziali insufficienti, picchi non confermati e priorità delle salite complete.
- Nessuna modifica ai comandi HVAC, ai setpoint, ai calendari, alle impostazioni salvate o allo storico persistente.

## 0.4.9 — Ricomposizione delle interruzioni brevi durante l’apprendimento


- L’apprendimento invernale non interrompe più automaticamente una salita per un campione temporaneamente non disponibile o marcato `mixed`: il campione viene saltato e i dati successivi vengono ricongiunti solo se il distacco temporale resta entro 12 minuti.
- Una modalità esplicita `defrost`, se fornita come stato, viene trattata come parte dello stesso ciclo termico.
- Un passaggio esplicito a `off` continua invece a separare i cicli: le pause OFF reali restano necessarie per riconoscere una nuova accensione indipendente.
- I gap superiori a 12 minuti non vengono ricostruiti; restano valide le verifiche di pausa OFF di almeno 60 minuti, margine iniziale di 0,5 °C, salita minima di 15 minuti, due letture consecutive al setpoint e almeno tre salite valide.
- Aggiunti test per interruzioni brevi ricomposte e intervalli mancanti troppo lunghi.
- Nessuna modifica ai comandi HVAC, alle impostazioni salvate o allo storico persistente.
- Il controllo automatico include anche il caso di interruzione lunga, che non deve essere ricongiunta.

## 0.4.8 — Diagnostica dettagliata dell’apprendimento

- Suddivisi gli scarti per setpoint: mai raggiunto, raggiunto in una sola lettura, raggiunto solo nell’ultima lettura senza conferma successiva, oppure raggiunto senza due letture consecutive.
- Corretta la verifica della pausa OFF: viene riconosciuta solo se sono disponibili almeno 60 minuti di OFF; una pausa breve o incompleta non può autorizzare una salita.
- Mantenuti invariati il requisito delle due letture consecutive, il margine iniziale di 0,5 °C, la durata minima di salita, le tre salite valide e i dati storici.
- Aggiornati i test automatici per simulare pause OFF complete e distinguere correttamente i cicli di riscaldamento da quelli di dispersione.
- Corretti i fixture di test per distinguere lo storico completo di una macchina dallo storico parziale di una macchina in apprendimento.
- Verificati anche i casi con una sola lettura al setpoint e con letture al setpoint non consecutive.
- La diagnostica individuale di ogni Ariabox riporta, per gli ultimi cinque scarti, temperatura iniziale, setpoint, massima raggiunta, distanza dal setpoint, numero di letture al setpoint e coppie consecutive, durata della salita e durata/intervallo della pausa OFF precedente.
- Le informazioni sono associate alla singola macchina e non vengono aggregate tra Ariabox differenti.
- Nessuna modifica ai comandi HVAC, alle soglie di apprendimento o alle impostazioni salvate; lo storico esistente viene mantenuto.


Storico cumulativo delle release pubblicate, dalla più recente. Le funzionalità pianificate non sono considerate pubblicate. Aggiornare questo stesso file a ogni release.

## 0.4.7 — Selezione diretta della diagnostica

- Rimosso il pulsante di copia: nei dettagli espansi il testo diagnostico è direttamente selezionabile e copiabile con le normali funzioni del browser.
- Abilitata esplicitamente la selezione del testo nell'area dei dettagli, senza modificare la diagnostica mostrata.
- Nessuna modifica alla logica HVAC, all'apprendimento o ai dati storici.

## 0.4.6 — Diagnostica della card

- Introdotta la copia della diagnostica completa del gruppo e delle singole Ariabox, inclusi motivi e ultimi scarti dell'apprendimento (funzione sostituita in 0.4.7 dalla selezione diretta del testo).

## 0.4.5 — Correzione inizializzazione turno

- Corretto l'ordine di inizializzazione dello stato del turno.
- Durante l'orario lavorativo la temperatura decide il primo avvio: le unità spente in fascia neutra non vengono avviate; una macchina già avviata resta invece abilitata fino alla fine del turno anche quando raggiunge la fascia neutra. Il termostato locale continua a gestire il compressore.
- Aggiornati i test statici che facevano riferimento a nomi e blocchi di una precedente implementazione.
- Mantiene la diagnostica individuale delle salite introdotta nella 0.4.4, senza cambiare i criteri di apprendimento o cancellare lo storico.

## 0.4.4 — Diagnostica delle salite di riscaldamento

- L'apprendimento individuale distingue le salite analizzate, valide e scartate per ogni Ariabox.
- Per le salite scartate sono conteggiati i motivi: pausa OFF non riconosciuta, margine iniziale insufficiente, setpoint non confermato in due letture consecutive, salita inferiore a 15 minuti.
- La card mostra i conteggi, i motivi aggregati e gli ultimi cinque casi scartati per singola macchina.
- Nessuna modifica alle soglie di apprendimento (tre salite valide e tre pause valide), ai campioni persistenti, alle impostazioni o alla logica di comando HVAC.
- Lo storico esistente viene riutilizzato: non viene cancellato né reimpostato.

## 0.4.3

- Durante il turno di lavoro, nella fascia neutra della regolazione interna, mantiene la macchina abilitata nella modalità stagionale con il relativo setpoint. Il termostato locale gestisce il compressore.
- Rimangono attivi blocchi energetici, chiusure, mantenimento e forzature manuali.
- Semplificata la visualizzazione della card: rimossi i messaggi ordinari di chiusura/festività; rimangono le segnalazioni di blocco e gli errori diagnostici.
- Differenza rispetto a 0.4.2: gestione della fascia neutra durante il lavoro e visualizzazione delle chiusure.

## 0.4.2

- Mostra la previsione individuale del prossimo turno anche durante ferie e chiusure, come stima separata dai comandi effettivi. Restano validi i limiti delle chiusure e i blocchi.
- Nessuna accensione viene comandata dalla sola anteprima.

## 0.4.1 — 2026-12-24

- Con **Ariabox Card 1.3.3** puoi usare **Man. → Accendi** per la sola macchina in Stby anche durante una chiusura o festività attiva. Le altre macchine seguono la programmazione.
- Lo Scheduler controlla le condizioni prima di impostare la temperatura e prima di avviare la macchina. Restano validi il blocco energetico e Solo monitoraggio. Un calendario di chiusura o festività non disponibile impedisce la forzatura.
- La chiamata ordinaria a `manual_start` resta bloccata in chiusura. La nuova card richiede esplicitamente l’avvio da Stby. **Termina** o la scadenza restituiscono la macchina allo Scheduler al ciclo successivo.
- Aggiorna anche la card, riavvia Home Assistant e ricarica la dashboard. L’avvio manuale mantiene il setpoint attuale e la modalità stagionale per data.

## 0.4.0 — 2026-12-24

- In **Configura → Generale e fotovoltaico** è disponibile **Estate e inverno automatici per singola Ariabox**. L’opzione è disattivata per impostazione predefinita. Le installazioni esistenti continuano a usare le date salvate.
- Durante il turno ogni Ariabox usa la propria temperatura interna. Riscalda sotto la soglia invernale, raffresca sopra quella estiva e si spegne nella zona neutra, soglie incluse. Macchine dello stesso reparto possono lavorare in modalità diverse.
- Al rientro nella zona neutra termina anche l’anticipo. Prima di invertire il funzionamento si applica il tempo minimo OFF. In automatico lo Stby, se abilitato, può riscaldare fuori turno anche in estate. L’avvio manuale mantiene la selezione per data.
- La card integrata mostra la richiesta di ogni macchina, riconosce i sensori Modbus con nomi come `sensor.modbus_pdc3_potenza` e `sensor.modbus_pdc3_energia` e converte W e Wh in kW e kWh. Le associazioni YAML esplicite hanno la precedenza.
- Se mancano letture, la card mostra le somme parziali e il numero di macchine incluse. **Dettaglio macchine** indica quali sensori controllare.
- Dopo l’aggiornamento riavviare Home Assistant e ricaricare la dashboard. Per verificare le richieste senza inviare comandi, usare **Solo monitoraggio**.

## 0.3.2 — 2026-12-23

- Ogni Ariabox calcola l’anticipo usando solo i propri campioni. Se i dati di riscaldamento sono insufficienti, lo Scheduler usa la riserva configurata quando serve.
- In Solo monitoraggio resta la previsione corrente. Vengono rimossi il sensore `ultima_accensione_simulata`, le statistiche aggregate delle accensioni e i riferimenti ai vecchi calcoli nella card e nella documentazione.
- **Al primo avvio dopo l’aggiornamento lo Scheduler elimina definitivamente i propri archivi delle medie di reparto e delle accensioni simulate.** Restano i campioni individuali, le forzature manuali, i calendari e lo storico del Registratore di Home Assistant.
- La selezione estate/inverno per data resta invariata. Dopo l’aggiornamento riavviare Home Assistant e ricaricare la dashboard.

## 0.3.1 — 2026-12-23

- Nel riepilogo e nei dettagli della card integrata compare **Riscaldamento normale · Sbrinamento** solo per l’Ariabox che segnala uno sbrinamento attivo. Funziona nei tre layout, per i gruppi con una o più unità.
- La card usa il sensore del registro 32018. Nel README è indicato come associare un sensore personalizzato. Se manca il segnale o il ciclo è terminato resta la dicitura abituale.
- Calendari, anticipi e comandi restano invariati. Riavviare Home Assistant e ricaricare la dashboard per caricare la nuova card.

## 0.3.0 — 2026-12-22

- L’intervallo tra avvii di un reparto lascia liberi gli altri reparti e i comandi manuali durante l’attesa. Prima di ogni avvio rinviato vengono rivalutati calendari, temperature, forzature e blocchi.
- Il ritardo di ripristino del setpoint viene rispettato dal primo scostamento rilevato. Restano immediati il setpoint di avvio, l’ingresso in anticipo e le transizioni dal mantenimento.
- Quando cambia la temperatura esterna lo Scheduler riutilizza gli intervalli termici già estratti. La scheda evita di preparare i dettagli dei reparti chiusi e di aggiornare la pagina a dati invariati.
- Restano validi i calendari, lo storico e le impostazioni. Riavviare Home Assistant e ricaricare la dashboard.

## 0.2.20 — 2026-12-22

- La scheda mostra il prossimo turno utile senza il conteggio dei turni esclusi. Restano attivi il filtro per festività e chiusure e gli avvisi di errore dei calendari.
- In **Configura → Chiusure, festività e sensori** ora puoi svuotare e salvare uno o entrambi i campi dei calendari. La 0.2.19 ripristinava la selezione precedente. Lo scollegamento conserva gli eventi in Home Assistant e i calendari di lavoro dei reparti.
- Dopo l’aggiornamento riavvia Home Assistant e ricarica la pagina della dashboard.

## 0.2.19 — 2026-12-22

- Corretta la previsione della 0.2.18 che poteva mostrare un turno festivo e avviare il preriscaldamento la sera precedente. Lo Scheduler verifica i calendari di festività e chiusure nei prossimi 14 giorni.
- I turni interamente coperti vengono esclusi. Per una chiusura parziale all’inizio del turno, la prima accensione utile è alla riapertura. L’anticipo del turno successivo rispetta la fine della chiusura.
- La scheda mostra il prossimo turno utile, il numero di turni esclusi e gli eventuali errori di lettura. Se un calendario necessario non è leggibile, l’anticipo viene sospeso.
- Restano invariati il mantenimento Stby individuale, le impostazioni e lo storico. Dopo l’aggiornamento riavviare Home Assistant e ricaricare la pagina.

## 0.2.18 — 2026-12-22

- Corretto il mantenimento invernale della 0.2.17. Prima il sensore più freddo poteva far accendere tutte le Ariabox in Stby. Ora ogni macchina si accende e si spegne in base alla propria temperatura ambiente e al proprio stato.
- Soglia e isteresi restano configurate per reparto. Con 15 °C e isteresi ±1 °C, ogni unità può partire a 14 °C o meno e si ferma a 16 °C o più, nel rispetto dei tempi minimi di accensione e spegnimento.
- Restano invariati l’anticipo individuale, i calendari, i setpoint minimi Current e Legacy e lo storico.
- Dopo l’aggiornamento riavviare Home Assistant. Nessuna riconfigurazione richiesta. Verificare il primo ciclo di mantenimento sull’impianto.

## 0.2.17 — 2026-12-22

- Rispetto alla 0.2.16, lo Scheduler usa subito lo storico recente del reparto se contiene almeno tre cicli validi per la stima interessata. L’archivio rimane in sola lettura.
- Il peso della macchina cresce dallo 0% al 100% a passi del 25% per ciclo valido, separatamente per riscaldamento e dispersione. Le partenze restano individuali.
- Se il reparto non ha dati sufficienti, restano le regole della 0.2.16, inclusa la riserva quando serve calore e manca una velocità attendibile.
- La scheda inclusa mostra fonti, percentuali, cicli validi, velocità, calo stimato in un’ora e temperatura di partenza per ogni Ariabox.
- Dopo l’aggiornamento riavviare Home Assistant e ricaricare la pagina. Nessuna modifica richiesta ai driver o alle altre card.

## 0.2.16 — 2026-12-22

- Anticipo, storico e simulazione separati per ogni Ariabox, in inverno e in estate. Calendario e setpoint restano comuni al reparto.
- La scheda mostra orario e durata del preavvio per macchina e distingue Stby, mantenimento, anticipo, turno normale e manuale.
- Conservato lo storico delle medie precedenti. L’apprendimento individuale inizia con nuovi campioni e utilizza la riserva configurata quando necessario.
- Riavviare Home Assistant dopo l’aggiornamento e ricaricare la pagina. Per vedere il motivo di accensione anche sulla card della singola macchina, aggiornare [Ariabox Card alla 1.2.27](https://github.com/czaganelli/ha-ariabox-card/releases/tag/1.2.27).

## 0.2.15 — 2026-12-22

- Anticipo invernale per reparto basato sui tempi di salita fino al setpoint, incluse le fasi stabili e i cali temporanei.
- Stima del raffreddamento durante la pausa in base ai periodi a impianto spento e alla temperatura esterna attuale. Restano disponibili la riserva, il margine e il limite massimo configurati.
- La scheda mostra la temperatura prevista alla partenza, il numero di periodi validi e l’inizio dell’anticipo in corso. Riutilizzo dello storico esistente e calcolo estivo invariato.
- L’apprendimento richiede almeno tre salite per la velocità di riscaldamento e tre pause valide per la dispersione. Prima del preavvio lo Scheduler controlla la temperatura reale.
- Dopo l’aggiornamento riavviare Home Assistant e ricaricare la pagina web. Non serve azzerare lo storico.

## 0.2.14 — 2026-12-22

- Lo Scheduler calcola l’anticipo del prossimo turno anche durante l’orario di lavoro. La previsione usa la temperatura attuale e viene aggiornata a ogni ciclo.
- La card mostra in Mini, Compact ed Esteso il prossimo turno, l’accensione stimata, la velocità appresa in °C/h e il motivo di un anticipo nullo o non disponibile.
- La diagnostica distingue gli intervalli validi dai campioni raccolti. La velocità viene mostrata a partire da sei intervalli validi.
- La stima a calendario acceso non avvia le macchine e non registra false accensioni simulate. Restano invariati i comandi e lo storico di apprendimento.
- Dopo l’aggiornamento riavviare Home Assistant e ricaricare la pagina web.

## 0.2.13 — 2026-12-22

- Card riepilogativa Smart Scheduler: la durata dell'anticipo automatico ora è preceduta dall'etichetta **Anticipo:** (ad es. `Anticipo: 120 min`).
- Se la stima non è disponibile, viene mostrato `Anticipo: —` senza minuti.
- **Caricamento automatico della Smart Scheduler Card:** il componente registra da sé il file JavaScript nel frontend e rimane disponibile fra le schede personalizzate senza inserire una risorsa manuale. URL versionato e rimozione alla disinstallazione.
- **Diagnostica autonoma per gruppo:** stato calendario, ultimo aggiornamento, anomalie di disponibilità e letture, blocchi, solo monitoraggio, forzature, mantenimento, campioni apprendimento, soglie, temperatura minima/massima, previsione e turno successivo.
- **Dettaglio singole Ariabox:** modalità, azione HVAC, ventola, temperatura ambiente, setpoint, minimo operativo, stato Stby e ragione di esclusione, consumo se disponibile, ultima variazione; selezionando la macchina si apre la relativa finestra Home Assistant.
- **Mantenimento Current/Legacy:** durante il mantenimento invernale il setpoint operativo minimo è 16 °C per una Current e 17 °C per una Legacy, rispettando il minimo dell'entità `climate` e senza cambiare la soglia configurabile di riavvio.
- Compatibile con driver Ariabox 0.5.25 che espone esplicitamente il minimo Current di 16 °C. Restano invariati i registri Modbus e i parametri di calendario, previsione ed energia.
- **Validare in Home Assistant:** il caricamento automatico del frontend va verificato nell'installazione reale. In presenza di una precedente risorsa Lovelace `/ariabox_scheduler_card.js` aggiunta manualmente, rimuoverla per evitare un doppio caricamento.

## 0.2.12 — 2026-12-19

- La temperatura di mantenimento, finora usata soltanto durante chiusure e festività, diventa valida anche quando il calendario del gruppo è `off` (notte, weekend e periodi senza lavoro).
- In stagione invernale la stessa soglia `vacation_temp` e la stessa isteresi `vacation_hysteresis` governano notte e chiusure; nessuna modifica alle temperature salvate.
- **Anticipo automatico prioritario:** quando parte il preriscaldamento la protezione Stby si interrompe e il gruppo torna al setpoint lavorativo; nessun avvio fuori orario in presenza di calendario indisponibile, blocco energetico o Solo monitoraggio.
- Aggiornati `mantenimento_unita` e `mantenimento_dettaglio` per segnalare Stby sia alle Current sia alle Legacy anche quando il calendario lavorativo è spento. Diagnostica specifica per orario lavorativo, anticipo e calendario non disponibile.
- La configurazione ora descrive l'opzione come **Mantenimento notturno, weekend e vacanze**; nella card riepilogativa dello Scheduler il campo «Antigelo» diventa «Mantenimento».
- Il setpoint operativo minimo di 17 °C, le soglie/isteresi esistenti, i tempi minimi di ON/OFF e l'esclusione delle forzature manuali sono conservati.
- Modifica a logica di comando HVAC **da collaudare su un gruppo prima della pubblicazione generale**.

## 0.2.11 — 2026-12-19

- **Prossima accensione oltre il giorno corrente:** il calendario viene interrogato per i **14 giorni** successivi (in precedenza solo 24 ore); disponibile anche per turni dopo weekend o chiusure.
- La previsione viene calcolata per i gruppi abilitati anche durante chiusure, blocchi o un evento di calendario attualmente attivo, ma non autorizza nuovi comandi durante quei periodi. In assenza di stima adaptive viene mostrato l'orario programmato.
- Esposto l'attributo `prossimo_turno` oltre a `prossima_accensione`; il sensore diagnostico espone anche `gruppo` per il riconoscimento affidabile nella card riepilogativa.
- Card Scheduler: data e ora in formato italiano, visualizzate anche nel layout Mini.
- **Diagnostica Stby per unità:** nuovo attributo `mantenimento_dettaglio` con `attivo`, `gruppo` e `motivo`, per individuare perché l'indicatore vacanze non appare su Current/Legacy. Rimane disponibile l'elenco `mantenimento_unita` della 0.2.10.
- Nessun cambiamento intenzionale agli intervalli dei comandi climate, all'isteresi, alle temperature e agli entity_id. Collaudo sulle macchine reali ancora necessario.

## 0.2.10 — 2026-12-19

- **Mantenimento per unità:** aggiunto al sensore `sensor.ariabox_scheduler_*_riepilogo` l'attributo `mantenimento_unita`, elenco dei climate con protezione vacanze effettivamente applicabile.
- Stato calcolato direttamente dallo Scheduler indipendentemente dal modello Current/Legacy, tenendo conto di stagione, chiusure, blocchi, abilitazione e monitoraggio del gruppo, e forzature manuali individuali.
- La Card 1.2.23 può leggere il dato senza dedurre il mantenimento dalle impostazioni. Nessun cambiamento ai comandi Modbus, alle temperature e ai setpoint delle macchine.
- La nuova indicazione segnala la modalità di protezione, non necessariamente il funzionamento del compressore.
- Collaudo sulle macchine reali ancora da eseguire.

## 0.2.9 — 2026-12-19

- **Forzatura manuale individuale** dalla Ariabox Card 1.2.20: servizi Home Assistant `ariabox_scheduler.manual_start` e `ariabox_scheduler.manual_stop`, con durate 1, 2, 4, **8 ore** o senza scadenza.
- Lo Scheduler esclude la singola unità in forzatura dal controllo automatico e continua a gestire le altre macchine del gruppo.
- Memorizzazione persistente delle forzature e ripristino dopo il riavvio solo per le forzature ancora valide; alla scadenza torna il controllo automatico entro il normale ciclo di 30 secondi.
- Blocco dei nuovi comandi manuali quando è attivo Solo monitoraggio generale/di gruppo, Scheduler disabilitato, blocco energetico o chiusura.
- Stato `sensor.ariabox_scheduler_*_manuale` con attributo `forzature`; riepilogo delle forzature attive nella Scheduler Card.
- Nessun cambiamento ai nomi di sensori e climate, alla configurazione dei calendari o alla cronologia dei consumi.
- Richiede collaudo operativo sulle Ariabox reali prima di estendere l'uso.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.9)

## 0.2.8 — 2026-12-16

- Aggiunta creazione guidata di **Calendari locali** per gruppi, chiusure e festività attraverso il config flow ufficiale Home Assistant. Possibilità anche di crearli dal menu dello Scheduler, senza assegnazione immediata.
- Campi condizionali (Home Assistant Core 2026.11+): temperature inverno/estate del gruppo nascoste quando **Eredita temperature generali** è attivo; temperatura di mantenimento e isteresi nascoste quando **Protezione vacanze** è disattivata.
- **Anticipo automatico**: aggiunti parametri per gruppo Anticipo massimo / Anticipo di riserva / Margine; compaiono solo quando abilitato. Inizialmente assumono i valori generali.
- I parametri già salvati rimangono memorizzati quando vengono nascosti; non vengono modificati ID delle entità, calendari esistenti o storici.
- Funzionalità condizionale nativa: campi nascosti, non disabilitati visivamente in grigio. Necessario collaudo su Home Assistant reale.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.8)

## 0.2.7 — 2026-12-16

- **Gruppo disabilitato = nessun comando**: lo Scheduler ignora calendario e anticipo e non invia mai comandi `climate` al gruppo disabilitato, **nemmeno OFF**; mantiene le diagnostiche.
- Rimossa la logica della 0.2.5 che spegneva e forzava OFF ogni 30 secondi. Ora le unità possono essere controllate manualmente anche quando il gruppo è disabilitato.
- Rinominata l'opzione gruppo in **Abilita gestione automatica del gruppo**; default e configurazioni esistenti invariati.
- Inclusa la nuova voce **❔ Guida alle opzioni** preparata in main, con spiegazioni e testi contestuali aggiornati.
- Nessun cambiamento a sensori, entità, ID climate, calendari, dati storici e configurazioni salvate.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.7)

## 0.2.6 — 2026-12-16

- Aggiunta opzione **Solo monitoraggio per questo gruppo** nella creazione e modifica dei gruppi, con default `false`: configurazioni esistenti invariate.
- **Precedenza generale:** `monitor_only` globale continua a bloccare i comandi su tutti i gruppi. Se disattivo, i soli gruppi con `monitor_only: true` simulano senza comandi, gli altri operano normalmente.
- Il monitoraggio individuale prevale anche sullo spegnimento forzato dei gruppi disabilitati. Il motore mantiene le diagnostiche, i campioni e gli eventi simulati; nessuna chiamata `climate` sul gruppo monitorato.
- Stato `solo_monitoraggio` nelle diagnostiche di gruppo e `monitoraggio_generale` nel riepilogo. La card mostra **SOLO MONITORAGGIO** e l'effettivo stato di mantenimento setpoint.
- Nessun cambiamento a entità climate, nomi, setpoint preesistenti e cronologia persistente.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.6)

## 0.2.5 — 2026-12-16

- **Abilita/disabilita gruppo** nella configurazione di creazione e modifica. Nuova opzione booleana `enabled`, predefinita `true` anche per i gruppi esistenti.
- Gruppo disabilitato: ignora il calendario, disabilita anticipo e setpoint maintenance e non applica Eco FV o protezione vacanze. In modalità controllo forza lo spegnimento delle unità già accese, ripetendo il controllo ogni 30 s; in Solo monitoraggio non invia alcun comando.
- Card riepilogativa: dicitura `DISABILITATO` accanto al nome e indicatore `Gruppo: Disabilitato` nel dettaglio.
- Nessuna rinomina di gruppi, entità o registri. Le precedenti configurazioni e gli storici vengono mantenuti.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.5)

## 0.2.4 — 2026-12-16

- **Mantenimento temperatura di lavoro**: durante il calendario attivo e l'eventuale anticipo, con protezione setpoint attiva e scheduler in comando, il setpoint di ogni unità viene verificato e ripristinato ad ogni ciclo (30 s) anche quando la macchina è temporaneamente spenta. Non forza l'ON per il solo ripristino, non interviene fuori orario, durante blocco, chiusura o in Solo monitoraggio.
- **Adaptive Start per singolo gruppo**: nuovo interruttore `adaptive` nella creazione/modifica del gruppo. Se spento, disabilita previsione e preaccensione per il gruppo; l'interruttore generale continua a governare tutti i gruppi. Le configurazioni esistenti mantengono il comportamento predefinito.
- Informazioni diagnostiche e card: stato dell'anticipo automatico e del mantenimento setpoint per ogni gruppo.
- Nessuna modifica ai dati storici dell'apprendimento, alle entità climate o ai nomi delle entità.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.4)

## 0.2.3 — 2026-12-09

Card di riepilogo in sola lettura. Dopo riavvio aggiungere risorsa Lovelace `/ariabox_scheduler_card.js` tipo modulo JavaScript, quindi `type: custom:ariabox-scheduler-card` e `layout: compact` (mini/extended disponibili). Dati mancanti indicati con trattino. Consumi tramite alias YAML o mapping esplicito entities. Non modifica la logica dei comandi. Calendari multipli e logo adattivo Marketplace restano in backlog. Test reale non effettuato.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.3)

## 0.2.2 — 2026-12-04

- Logo Ariabox locale (82 × 100 PNG).
- Storico persistente delle accensioni simulate, una registrazione per evento, massimo 90 per reparto; ultime 30 negli attributi.
- Sensore ultima_accensione_simulata e [scheda Lovelace YAML](docs/dashboard_monitoraggio.yaml) da aggiungere manualmente.
- Ulteriore controllo di sicurezza sui comandi climate in monitoraggio.

La previsione resta limitata agli eventi entro 24 ore fuori orario e fuori chiusura. Nessun recupero retroattivo. Non collaudato su HA reale; logo ad alta risoluzione non incluso.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.2)

## 0.2.1 — 2026-12-04

- Modalità Solo monitoraggio attiva per default: nessun comando climate.
- Sensore timestamp della prossima accensione per reparto, con attributi di previsione.
- Default apprendimento 10 giorni, anticipo massimo 360 minuti (configurabile fino a 720), riserva 120 minuti, margine 20 minuti. Le opzioni già salvate restano invariate.
- La previsione è disponibile fuori dalle fasce di lavoro e dalle chiusure, per eventi entro 24 ore.

Non collaudato su Home Assistant reale. Sensori di stato sperimentali, non ancora registrati come entità di piattaforma. Importazione Recorder e diagnostica avanzata non implementate.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.1)

## 0.2.0 — 2026-12-04

- Adaptive Start di gruppo con campioni ogni 5 minuti e storico persistente.
- Protezione vacanze opzionale, setpoint fisico 17 °C, isteresi ±1 °C.
- Comandi coordinati per reparto e configurazione grafica.
- Calendario festività opzionale.

[Manuale in italiano](docs/MANUALE_IT_0.2.0.md) (bozza delle specifiche).

Limitazioni: non collaudato su Home Assistant reale; apprendimento dai nuovi campioni, nessuna importazione Recorder, nessuna dashboard diagnostica o previsione meteo. Modello basato sulle velocità osservate, non ancora sulla dispersione notturna. Verificare su un gruppo prima di abilitare l'intero impianto. Protezione non sostitutiva di un antigelo indipendente.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.2.0)

## 0.1.2 — 2026-12-01

Note di release non disponibili.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.1.2)

## 0.1.1 — 2026-11-30

Note di release non disponibili.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.1.1)

## 0.1.0 — 2026-11-30

Note di release non disponibili.

[Release](https://github.com/czaganelli/ha-ariabox-smart-scheduler/releases/tag/0.1.0)

## Storico precedente (testo originale conservato)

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
