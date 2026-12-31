# Ariabox Smart Scheduler

Integrazione Home Assistant per la gestione coordinata delle unità climate per reparto, con calendari, ottimizzazione energetica e previsione di accensione. Versione **0.4.8**.

## Diagnostica dettagliata dell’apprendimento — 0.4.8

Gli scarti del setpoint sono distinti in quattro casi: setpoint mai raggiunto, raggiunto in una sola lettura, raggiunto nell’ultima lettura senza una successiva conferma, oppure raggiunto ma mai in due letture consecutive. La pausa OFF viene conteggiata solo se i dati documentano almeno un’ora completa. Le soglie di apprendimento non vengono allentate.

## Selezione della diagnostica dalla card — 0.4.7

Non serve un pulsante di copia: espandi il gruppo e seleziona direttamente con il mouse il testo della diagnostica, quindi copialo con **Ctrl+C** (o **Cmd+C** su Mac). Sono selezionabili il riepilogo, le indicazioni, i dati di ogni Ariabox e le informazioni sull'apprendimento.

## Diagnostica apprendimento riscaldamento — 0.4.4

Nel dettaglio di ogni Ariabox sono ora visibili le salite analizzate, quelle valide e quelle scartate. I motivi di scarto sono conteggiati e vengono mostrati gli ultimi cinque casi: pausa OFF non riconosciuta, margine iniziale inferiore a 0,5 °C, setpoint non confermato da due letture consecutive oppure salita inferiore a 15 minuti. Le soglie non vengono allentate automaticamente. Lo storico e le impostazioni già presenti restano invariati.

Dopo l'aggiornamento riavviare Home Assistant e ricaricare la dashboard.

## Estate e inverno in base alla temperatura interna

In **Configura → Generale e fotovoltaico** attiva **Estate e inverno automatici per singola Ariabox**. Disattivando l’opzione tornano in uso le date salvate. Le installazioni esistenti continuano a usare le date finché non si abilita la nuova modalità.

Durante il turno ogni macchina usa la propria temperatura interna. Le soglie sono quelle generali o quelle personalizzate nel gruppo. La soglia invernale deve essere inferiore a quella estiva.

| Esempio con soglie 19 e 26 °C | Richiesta |
|---|---|
| Meno di 19 °C | Riscaldamento |
| Da 19 a 26 °C inclusi | Nessun primo avvio; se già avviata durante il turno, resta abilitata fino a fine turno |
| Oltre 26 °C | Raffrescamento |

La card distingue la richiesta termica dallo stato effettivo. Il calendario continua a definire i turni. La temperatura esterna contribuisce alla previsione dell’anticipo. La compensazione fotovoltaica può modificare il setpoint della macchina, senza cambiare la scelta tra caldo e freddo.

- Ogni macchina mantiene il proprio apprendimento. L’isteresi di avvio in automatico si applica al calcolo dell’anticipo. Durante il turno la temperatura decide il primo avvio; una volta avviata, la macchina resta abilitata fino alla fine del turno anche se entra nella zona neutra. Una macchina ancora spenta nella zona neutra non viene avviata.
- Prima di invertire il funzionamento lo Scheduler comanda lo spegnimento e attende il tempo minimo OFF configurato. Una temperatura interna mancante durante il turno sospende la regolazione di quella macchina. Il blocco energetico conserva la priorità.
- Fuori turno resta disponibile il mantenimento in riscaldamento se abilitato, anche in estate in un locale freddo. Il mantenimento non avvia il raffrescamento. Restano valide le festività e le chiusure.
- Le forzature manuali sono escluse dalla commutazione. Il servizio di avvio manuale mantiene la selezione della stagione per data.
- Per controllare le richieste senza inviare comandi si può attivare **Solo monitoraggio**.

## Apprendimento individuale — 0.3.2

Ogni Ariabox usa esclusivamente i propri campioni. L’aggiornamento conserva le misure già raccolte per ciascuna macchina e le forzature manuali. In **Solo monitoraggio** rimane disponibile la previsione corrente.

**Al primo avvio** lo Scheduler elimina definitivamente i propri archivi delle medie di reparto e delle accensioni simulate. Lo storico del Registratore di Home Assistant rimane invariato. Se una dashboard personalizzata usa il sensore `ultima_accensione_simulata`, rimuovere quel riferimento. Per vedere la previsione attuale è disponibile il sensore `prossima_accensione`.

Dopo l’aggiornamento riavviare Home Assistant e ricaricare la dashboard.

## Sbrinamento nella card — 0.3.1

Quando una macchina in riscaldamento normale segnala lo sbrinamento in corso, la card mostra **Riscaldamento normale · Sbrinamento** nel riepilogo e nei dettagli. La dicitura scompare alla prima lettura inattiva o non disponibile. La data dell’ultimo sbrinamento non viene usata per determinare lo stato corrente.

La card cerca il sensore del registro 32018 della stessa macchina. Se manca l’accesso al registro delle entità, usa il nome standard, ad esempio `sensor.ariabox_01_sbrinamento`. Le Legacy prive di questo segnale mantengono la dicitura abituale. Per un sensore personalizzato si può indicare il relativo identificativo nella configurazione della card, mantenendo le altre voci già presenti.

```yaml
type: custom:ariabox-scheduler-card
entities:
  climate.ariabox_01:
    defrost: sensor.ariabox_01_sbrinamento
```

## Avvii per reparto e ripristino del setpoint — 0.3.0

Il ritardo tra avvii si applica **all’interno di ciascun reparto**. Se quattro reparti richiedono calore nello stesso momento, la prima unità di ciascuno può partire nello stesso ciclo. Con 30 secondi di intervallo e quattro macchine nello stesso reparto, i primi orari possibili sono 0, 30, 60 e 90 secondi. I tempi effettivi dipendono anche dalle conferme dei dispositivi. A ogni scadenza lo Scheduler ricontrolla le condizioni.

In **Generale e fotovoltaico**, il ritardo di ripristino decorre dal primo scostamento rilevato con la protezione del setpoint attiva. Il ripristino avviene al primo controllo utile dopo il ritardo. Imposta 0 per il ripristino al primo controllo. L’avvio, il passaggio da Stby al lavoro e l’inizio dell’anticipo mantengono la regolazione immediata.

Le variazioni della temperatura esterna aggiornano il peso dei cicli termici, senza richiedere ogni volta l’analisi completa dei campioni. Dopo l’aggiornamento riavvia Home Assistant e ricarica la dashboard.

## Calendari di chiusure e festività

In **Configura → Chiusure, festività e sensori**, svuota il campo **Calendario chiusure** o **Calendario festività** e salva. Puoi scollegare anche entrambi insieme. I calendari e i loro eventi restano in Home Assistant. Il calendario di lavoro di ciascun reparto rimane invariato.

## Festività e chiusure nella previsione

Lo Scheduler confronta i turni di ogni reparto con gli eventi dei calendari di festività e chiusure configurati per i prossimi 14 giorni. La scheda mostra il primo turno utile e segnala eventuali errori di lettura. Le date degli eventi di giornata intera seguono il fuso orario di Home Assistant. La data di fine è esclusa.

- Se il 23 dicembre è festivo e ci sono turni il 23 e il 24 alle 07:00, la sera del 22 la scheda indica il 24 alle 07:00. Anche un turno festivo all’01:00 viene escluso prima che possa partire il preriscaldamento della sera precedente.
- Se la chiusura termina alle 09:00 e il turno va dalle 07:00 alle 16:00, il primo orario utile è alle 09:00. L’anticipo non può precedere la riapertura.
- Se non ci sono turni utili, la scheda lascia vuoto l’orario. Se la lettura di un calendario necessario fallisce, lo Scheduler sospende l’anticipo e la scheda segnala il problema.

Durante una chiusura attiva la scheda può mostrare il prossimo turno utile, ma nasconde la previsione di accensione. Il mantenimento Stby continua a funzionare per singola macchina se abilitato e consentito. Gli eventi sono riletti a intervalli di circa un minuto. Dopo l’aggiornamento riavvia Home Assistant e ricarica la pagina. Restano valide le associazioni dei calendari già salvate.

## Mantenimento individuale — 0.2.18

Imposta **temperatura di mantenimento e isteresi una sola volta per reparto**. In inverno, fuori turno e durante le chiusure, lo Scheduler usa la temperatura ambiente e lo stato di ciascuna Ariabox per decidere quando accenderla e spegnerla.

Con una soglia di **15 °C** e un’isteresi di **±1 °C**, ogni macchina segue queste regole.

- A **14 °C o meno** può accendersi, rispettando il tempo minimo di spegnimento e il distanziamento degli avvii.
- Tra **14 °C e 16 °C** conserva il proprio stato. Se è spenta resta in Stby, se è accesa continua il mantenimento.
- A **16 °C o più** si spegne una volta trascorso il tempo minimo di funzionamento, anche se un’altra macchina del reparto è ancora fredda.

Per esempio, con tre Ariabox spente a 13,0 °C, 15,5 °C e 18,0 °C, solo la prima entra in **Mantenimento**. Le altre due restano in **Stby · spenta**. Il setpoint inviato alla macchina durante il mantenimento rispetta il minimo operativo di 16 °C per le Current e 17 °C per le Legacy.

L’anticipo ha precedenza sul mantenimento della singola macchina. Durante il turno resta attivo il normale controllo del reparto. Dopo l’aggiornamento riavvia Home Assistant. Le impostazioni e i campioni individuali rimangono disponibili.

## Apprendimento individuale e motivi di accensione

Ogni Ariabox calcola il proprio anticipo di riscaldamento o raffrescamento. Per esempio, per un turno alle 07:00 una macchina che richiede 90 minuti può partire alle 05:30 e una che richiede 30 minuti alle 06:30. Durante il turno rimane la gestione ordinaria di reparto. Calendario, setpoint di lavoro, soglia Stby, riserva, margine e limite massimo restano condivisi. Restano validi i tempi minimi di spegnimento e il distanziamento degli avvii.

I campioni sono salvati per singola entità `climate`. Lo Scheduler continua a usare le misure già raccolte anche quando la macchina cambia reparto. Quando serve riscaldare e mancano dati sufficienti, usa la riserva e il margine configurati, entro il limite massimo di anticipo.

Nella scheda ogni riga riporta il motivo di funzionamento, l’orario e i minuti di anticipo della macchina. Il dettaglio mostra temperatura, campioni, velocità e motivo del calcolo. In Solo monitoraggio la scheda mostra la previsione attuale e il prossimo turno. Le forzature manuali sono escluse e una lettura mancante non impedisce il calcolo delle altre.

- **Stby · spenta** indica una macchina ferma con protezione abilitata.
- **Mantenimento** indica una macchina accesa per la soglia ridotta. La logica di mantenimento conserva la soglia e l’isteresi del reparto tra le unità ancora in attesa.
- **Riscaldamento in anticipo** indica il preriscaldamento al setpoint di lavoro prima del turno.
- **Riscaldamento normale** indica il funzionamento durante il turno.
- **Manuale** indica una forzatura individuale dello Scheduler.

La dicitura descrive la funzione assegnata alla macchina accesa. L’attività istantanea del compressore è un dato distinto.

Per le automazioni il sensore diagnostico contiene `anticipi_unita`, indicizzato per entità climate. I campi di reparto `prima_unita`, `prossima_accensione` e `anticipo_minuti` riassumono la prima previsione utile. Il riepilogo espone `mantenimento_dettaglio[entity_id].fase` per la Ariabox Card.

## Anticipo invernale

Lo Scheduler valuta due grandezze per ogni Ariabox.

- **Riscaldamento**. Misura il tempo dall’avvio osservato fino alla prima di due letture consecutive che raggiungono il setpoint di lavoro. Conta anche i minuti con temperatura stabile o in calo. Per esempio, un aumento di 1 °C in un’ora vale 1 °C/h anche se il sensore cambia valore soltanto all’ultima lettura.
- **Dispersione**. Quando la macchina è spenta, stima quanto velocemente si riduce la differenza tra temperatura interna ed esterna. Per il periodo futuro assume costante la temperatura esterna attuale. Se il mantenimento è abilitato, limita il calo previsto alla soglia di intervento Stby (temperatura impostata meno isteresi), senza alzare una temperatura già inferiore.

Servono almeno tre periodi validi per ciascuna stima. La mediana ponderata privilegia dati recenti e condizioni esterne simili. Una salita deve iniziare dopo uno spegnimento osservato, partire almeno 0,5 °C sotto il setpoint e durare almeno 15 minuti. Una pausa richiede almeno un’ora, letture esterne per almeno l’80% dei campioni e una differenza iniziale interno-esterno di almeno 2 °C. Le interruzioni superiori a 12 minuti separano le misure.

Durante il lavoro il raffreddamento previsto comincia alla fine del turno. Il calcolo cerca l’ora in cui avviare la macchina considerando la dispersione solo fino alla partenza e aggiunge il margine una sola volta. Se mancano dati sulla dispersione, la temperatura esterna o l’orario di fine lavoro, usa la temperatura interna misurata. Se manca la velocità di riscaldamento, usa l’anticipo di riserva quando serve. Rimane valido il limite massimo del gruppo.

La scheda mostra la temperatura prevista alla partenza quando applica la dispersione. Espandere il reparto per vedere il numero di salite e pause valide. La previsione durante il lavoro è informativa. Fuori orario il preavvio richiede anche che la temperatura misurata sia scesa sotto la soglia configurata. Una volta iniziato, l’anticipo conserva la propria ora di inizio per il turno. In **Solo monitoraggio** si può confrontare la stima con i dati reali senza inviare comandi.

## Previsione del prossimo turno

La card mostra il prossimo turno e l’anticipo previsto per ciascuna macchina. Espandere il gruppo per vedere le letture individuali, il numero di cicli validi e il motivo del calcolo. In estate servono almeno sei intervalli validi di raffrescamento per stimare la velocità. In inverno riscaldamento e dispersione richiedono ciascuno tre cicli validi.

## Card installata automaticamente e diagnostica — 0.2.13

La card `ariabox-scheduler-card` è fornita all'interno dell'integrazione e
registrata automaticamente nel frontend dopo il riavvio Home Assistant.
Non occorre più aggiungere `/ariabox_scheduler_card.js` come risorsa
Lovelace. La card compare fra le schede personalizzate da scegliere in una
dashboard: l'installazione non aggiunge una scheda nelle dashboard esistenti.

**Aggiornamento da precedenti versioni:** se era già stata aggiunta
manualmente una risorsa `/ariabox_scheduler_card.js` in Impostazioni →
Dashboard → Risorse, rimuoverla per evitare un doppio caricamento. Ricaricare
la pagina dopo il riavvio; l'URL automatico include il numero di versione
per invalidare la cache.

La diagnostica espandibile mostra per gruppo stato calendario, anomalie,
blocco energetico, monitoraggio, forzature manuali, mantenimento Stby,
soglia e isteresi, prossima accensione e turno nominale, campioni raccolti,
stato e aggiornamento di ciascuna unità, temperature, setpoint, limite minimo,
azione HVAC, ventola e consumi disponibili. Cliccando sul nome della macchina
si apre il relativo pannello di Home Assistant.

**Temperature minime:** 16 °C per Ariabox Current e 17 °C per Legacy.
Lo Scheduler rispetta questo minimo nei comandi di mantenimento; il driver
Ariabox 0.5.25 pubblica il minimo Current corretto nel climate.
Non cambia la temperatura soglia di mantenimento configurata.

## Etichetta dell'anticipo — 0.2.13

Nella card riepilogativa, accanto alla temperatura media e al setpoint
del gruppo, il tempo calcolato prima dell'accensione viene presentato come
**Anticipo: 120 min** invece di **120 min**. La dicitura è una modifica soltanto visiva: il calcolo dell'anticipo
rimane invariato.

## Mantenimento notturno e vacanze — 0.2.12

La stessa temperatura configurata finora come temperatura vacanze viene
usata anche di notte e nei weekend: quando il calendario lavorativo
del gruppo è `off`, in inverno, lo Scheduler attiva il mantenimento
minimo usando `vacation_temp` e `vacation_hysteresis` del gruppo.
Restano validi i casi di chiusure programmate e festività.

Il mantenimento non viene applicato se sono attivi Solo monitoraggio,
blocco energetico, disabilitazione del gruppo, forzatura manuale della
singola unità oppure se i calendari richiesti non sono disponibili.
L'anticipo automatico esclude il mantenimento e prepara la macchina
alla normale temperatura di lavoro. Lo stato **Stby** viene pubblicato
per ogni singola unità Current o Legacy in `mantenimento_dettaglio`,
anche quando la macchina è fisicamente spenta per isteresi.

L'impostazione nell'interfaccia si chiama «Mantenimento notturno,
weekend e vacanze». Le chiavi esistenti rimangono invariate per
compatibilità. Nella 0.2.13 il setpoint minimo di mantenimento è 16 °C per
le Current e 17 °C per le Legacy. La soglia configurata continua a decidere
quando accendere e spegnere; verificare il comportamento sull'impianto reale.

## Prossima accensione e stato Stby — 0.2.11

La ricerca del prossimo evento dei calendari di reparto viene estesa
da 24 ore a **14 giorni**, per poter mostrare data e ora della prossima
accensione anche dopo il weekend. La card riepilogativa visualizza
la previsione in tutti e tre i layout, compreso Mini. Per il sensore
diagnostico di gruppo vengono pubblicati sia `prossima_accensione`
(considera l'anticipo se calcolabile), sia `prossimo_turno`
(orario nominale del prossimo evento).

Durante chiusure e blocchi la data può essere visualizzata
come informazione sulla programmazione, ma **non** abilita l'accensione
delle macchine e può non corrispondere al primo avvio effettivo.
Se non è previsto un evento entro 14 giorni il campo rimane vuoto (—).

Il riepilogo aggiunge `mantenimento_dettaglio`, associato agli
`entity_id` climate, con campi `attivo`, `gruppo`, `motivo`.
Quando una Legacy non mostra «Stby», l'attributo identifica se
la causa è il monitoraggio, la protezione vacanze disabilitata,
una forzatura manuale, o un'altra condizione. Non viene attivata
la spia per una macchina che non sia effettivamente in protezione
vacanze. Verificare su impianti reali dopo l'aggiornamento.

## Indicatore mantenimento per unità — 0.2.10

Il sensore `sensor.ariabox_scheduler_*_riepilogo` pubblica l'attributo
`mantenimento_unita`, un elenco degli `entity_id` climate per i quali
lo Scheduler applica la protezione vacanze invernale. Il dato vale per
Ariabox Current, Legacy e altri climate supportati senza differenze
di driver. Il controllo riflette chiusura/festività valida, stagione,
abilitazione del gruppo, protezione vacanze, stato operativo dello
Scheduler e assenza di forzatura manuale sull'unità.

La Card 1.2.23+ usa questo attributo per mostrare «Mantenimento»
prima di ON/OFF. L'elenco descrive la modalità applicabile e non
garantisce che la macchina sia fisicamente in funzione: il controllo
può lasciarla spenta in base alla temperatura e all'isteresi.
Non vengono modificati i comandi Modbus o le temperature.

## Forzatura manuale per singola Ariabox — 0.2.9

La Ariabox Card **1.2.20** permette di attivare una singola unità
con durata **1, 2, 4, 8 ore o senza scadenza**. La funzione usa i
servizi `ariabox_scheduler.manual_start` e
`ariabox_scheduler.manual_stop`. La macchina interessata è esclusa
dai comandi automatici del suo gruppo, mentre le altre unità
continuano a seguire normalmente i calendari.

Le forzature sono memorizzate nella memoria persistente di Home
Assistant; al riavvio vengono ripristinate solo quelle non scadute.
Alla scadenza o con il comando Termina, la macchina rientra sotto
il normale controllo dello Scheduler (ciclo di circa 30 secondi).
Lo stato è visibile sul sensore `sensor.ariabox_scheduler_*_manuale`,
con l'attributo `forzature`, e nella card di riepilogo.

Lo Scheduler deve essere abilitato. Il blocco energetico e **Solo monitoraggio**
generale o di gruppo impediscono l’avvio. Anche i calendari di chiusura e
festività configurati devono essere disponibili.

Durante una chiusura o festività attiva, nella card della macchina in **Stby**
premi **Man.**, verifica il setpoint, scegli la durata e premi **Accendi**.
Solo la macchina selezionata passa in manuale. **Termina** o la scadenza
ripristinano la gestione automatica al ciclo successivo. Il calendario resta
invariato. Se il setpoint è ancora quello ridotto del mantenimento, dopo
l’avvio puoi impostare la temperatura desiderata sulla macchina.

Per avviare una macchina durante le chiusure servono **Smart Scheduler 0.4.1**
e **Ariabox Card 1.3.3** o versioni successive. La card invia `from_standby: true` solo se lo Scheduler
autorizza l’avvio in chiusura per quella macchina. Le chiamate ordinarie
a `manual_start` restano bloccate durante una chiusura o festività.

La modalità Manuale può essere attivata anche su un gruppo
disabilitato, purché lo Scheduler generale sia autorizzato a
comandare le unità. Nel modello attuale/Legacy si usa la modalità
stagionale heat/cool e il setpoint attuale della macchina.

**Attenzione:** la forzatura sospende il controllo automatico ma
non disabilita le protezioni proprie del climatizzatore. Non
lasciare forzature indefinite senza supervisione.

## Funzionalità
- Configurazione grafica di gruppi, calendari e macchine; elenco gruppi e controllo assegnazioni duplicate.
- Accensione coordinata per reparto e controllo modalità/setpoint durante l'orario.
- Calendario chiusure e festività opzionale, blocco energetico e protezione vacanze.
- Adaptive Start con misure individuali ogni 5 minuti, apprendimento predefinito di 10 giorni, anticipo massimo 360 minuti (fino a 720), riserva 120 e margine 20.
- Mantenimento individuale con soglia e isteresi configurabili per reparto e setpoint minimo di 16 °C per Current e 17 °C per Legacy.
- Eco FV: compensazione incrementale 0,5 °C per macchina in funzione dello scambio rete; surplus stabile 5 minuti, incremento ogni 10 minuti, riduzione su importazione stabile 2 minuti ogni 60 secondi.
- Protezione setpoint e modalità; ciclo 30 secondi. Mantenimento del setpoint anche se la macchina è temporaneamente spenta durante il normale orario del calendario o l'anticipo, se protezione setpoint attiva.
- Adaptive Start abilitabile/disabilitabile indipendentemente per ciascun gruppo, con opzione generale ancora valida.
- Solo monitoraggio attivo per default, senza comandi climate.
- Previsione della prossima accensione per ogni Ariabox e riepilogo del primo avvio previsto nel reparto.
- Card riepilogativa in sola lettura, layout mini/compact/extended, consumi tramite alias YAML o mapping esplicito.

## Calendari locali e campi condizionali (0.2.9)

Nella configurazione dello Scheduler puoi scegliere un calendario già
presente oppure spuntare **➕ Crea nuovo calendario locale** e
specificarne il nome. Questa opzione è disponibile per i calendari di
lavoro dei gruppi, chiusure e festività. La procedura utilizza il
config flow ufficiale `local_calendar` di Home Assistant; non crea
calendari fittizi o sensori di calendario simulati. È disponibile
anche la voce di menu separata **➕ Crea calendario locale** per creare
un calendario senza assegnarlo subito.

Le impostazioni del gruppo ora usano campi condizionali, compatibili
con Home Assistant Core 2026.11+:
- **Eredita temperature generali** attivo: nasconde Inverno ed Estate
  del gruppo, conservando i valori già salvati.
- **Protezione vacanze** disattivata: nasconde Temperatura mantenimento
  e Isteresi, conservando le precedenti impostazioni.
- **Anticipo automatico accensione** disattivato: nasconde i nuovi
  parametri del gruppo *Anticipo massimo*, *Anticipo di riserva*
  e *Margine*, conservandone i valori.

Quando l'anticipo del gruppo è abilitato, questi tre parametri possono
essere configurati separatamente; inizialmente ereditano i valori
generali e vengono poi conservati per il gruppo. Il comportamento di
accensione e le altre opzioni rimangono invariati.

**Nota sull'interfaccia:** Home Assistant supporta nativamente
la visibilità condizionale dei campi, non l'oscuramento in grigio
di campi ancora visibili. Le opzioni non applicabili vengono dunque
nascoste, ma i valori già registrati restano salvati nel gruppo.
Se un calendario locale è appena stato creato ma la sua entità
non è ancora pronta, selezionalo dopo il completamento della
configurazione di Home Assistant. Non usare il nome del calendario
come `entity_id` se non è stato effettivamente registrato.

## Gruppo disabilitato = nessun comando (0.2.7)

L'opzione **Abilita gestione automatica del gruppo** è disponibile
in **Configura > Modifica gruppo**. Se viene disattivata:
- Lo Scheduler non accende, non spegne e non cambia setpoint/modalità
  di nessuna macchina del gruppo (anche se il calendario è ON).
- È possibile accendere e spegnere manualmente gli impianti senza
  interventi correttivi dello Scheduler.
- Non vengono eseguiti anticipo, Eco FV, mantenimento setpoint e
  protezione vacanze per il gruppo.
- Stato e temperatura rimangono disponibili nella diagnostica e
  nella card di riepilogo.

**Importante:** disabilitare un gruppo **non lo spegne**. Gli impianti
che sono già accesi rimangono accesi finché non vengono comandati da
un'altra automazione o manualmente. Riabilitando il gruppo riprende
il controllo automatico previsto dal calendario.

La voce **❔ Guida alle opzioni** descrive le principali impostazioni.
La modifica è retrocompatibile e non cambia lo stato di abilitazione
dei gruppi già configurati.

## Solo monitoraggio per gruppo (0.2.6)

In **Configura > Crea/Modifica gruppo** è disponibile l'opzione
**Solo monitoraggio per questo gruppo**. Il valore predefinito è
**disattivato**, anche per i gruppi già configurati.

La modalità **Solo monitoraggio generale** ha sempre la precedenza:
se è attiva, nessun gruppo invia comandi. Se quella generale è
disattivata, soltanto i gruppi con `monitor_only: true` restano
in simulazione; gli altri sono controllati normalmente.

Per i gruppi in monitoraggio il motore continua a calcolare
temperature, calendario, anticipo, campioni e diagnostica, senza
inviare nessun comando `climate`, incluso lo spegnimento forzato
dei gruppi disabilitati. Quando il monitoraggio viene disattivato,
le impostazioni `enabled`, `adaptive` e la programmazione
del gruppo riprendono ad applicarsi. La card mostra chiaramente
**SOLO MONITORAGGIO** e l'effettivo stato della protezione setpoint.

Nota: né Solo monitoraggio né Disabilita gruppo spengono automaticamente
le macchine. Per tenerle spente, spegnerle manualmente oppure usare
una separata logica di comando.

## Abilitazione gruppo — comportamento precedente 0.2.5 (superato in 0.2.7)

In **Configura > Crea/Modifica gruppo**, l'opzione
**Abilita gruppo** nella 0.2.5 permetteva di sospendere
un reparto senza modificare il calendario. L'opzione è attiva
per impostazione predefinita e anche per i gruppi già configurati.

Quando un gruppo è disabilitato, lo scheduler:
- ignora l'attivazione del calendario e non avvia l'anticipo automatico;
- non applica setpoint, compensazioni FV o protezione vacanze;
- in modalità controllo automatico spegne le unità in funzione e,
  ogni 30 secondi, riporta a OFF quelle riaccese manualmente;
- in modalità Solo monitoraggio non invia comandi, nemmeno OFF.

Il riepilogo dello Scheduler indica chiaramente **DISABILITATO**.
Riabilitando un gruppo riprende la normale pianificazione: se il
calendario è attivo potrà tornare ad accendersi.
Verificare il comportamento sul primo gruppo prima di applicarlo agli altri.

## Controllo continuo setpoint e anticipo per gruppo (0.2.4)

**Mantenimento setpoint:** quando lo scheduler controlla le macchine
(`enabled: true`, `monitor_only: false`, protezione setpoint attiva),
durante l'orario lavorativo del calendario o l'anticipo, a ogni ciclo di
30 secondi controlla il setpoint di ogni `climate` e, dopo il ritardo configurato, lo ripristina
al valore programmato (inverno/estate, con eventuale offset FV).
La correzione avviene anche se la macchina è temporaneamente spenta,
**senza accenderla automaticamente per il solo ripristino**.
L'eventuale protezione vacanze rimane separata e continua a usare
la propria temperatura di protezione. Non invia correzioni durante
chiusure, blocchi energetici o fuori orario senza anticipo.

**Anticipo automatico per gruppo:** Impostazioni > Dispositivi e servizi >
Ariabox Smart Scheduler > Configura > Modifica gruppo > «Anticipo automatico
accensione». Disattivando l'opzione, il gruppo segue soltanto il calendario,
mentre gli altri gruppi possono continuare a preriscaldare/preraffrescare.
L'opzione generale Adaptive Start deve comunque essere abilitata.
I gruppi esistenti conservano la precedente impostazione predefinita
di anticipo attivo, finché non viene modificata.

La card riepilogativa espone «Anticipo automatico» e
«Mantenimento setpoint» per ogni gruppo. Per il collaudo
testare prima in Solo monitoraggio e verificare le diagnostiche.

## Installazione
Installare la cartella custom_components/ariabox_scheduler tramite repository personalizzato di tipo Integrazione oppure manualmente. Riavviare Home Assistant, aggiungere Ariabox Smart Scheduler da Impostazioni > Dispositivi e servizi.

## Configurazione
Lasciare disabilitato il controllo durante la configurazione. Selezionare le sorgenti (calendario chiusure, sensore scambio rete, eventuale blocco energetico), verificando segno e unità W/kW. Creare un gruppo per reparto con calendario e climate. Ogni macchina può appartenere a un solo gruppo. Per spostarla rimuoverla prima dal gruppo originale.

Verificare inizialmente in Solo monitoraggio e poi su un solo gruppo. Disattivare automazioni concorrenti. Disabilitare lo scheduler o eliminare un gruppo non spegne automaticamente le macchine.

## Esempio pratico: gestione di un reparto

Supponiamo di avere un reparto con tre climatizzatori `climate.reparto_a_01`, `climate.reparto_a_02` e `climate.reparto_a_03` e un calendario `calendar.turni_reparto_a`.

1. In **Impostazioni > Dispositivi e servizi**, aprire **Ariabox Smart Scheduler**.
2. Creare un gruppo chiamato **Reparto A** e associargli i tre `climate`.
3. Associare il calendario `calendar.turni_reparto_a` e configurare le temperature desiderate.
4. Lasciare abilitata la modalità **Solo monitoraggio**, predefinita: controllare gli orari previsti e la coerenza del calendario senza inviare comandi alle macchine.
5. Solo dopo il collaudo, abilitare il controllo effettivo del gruppo e verificare che non esistano automazioni concorrenti.

I nomi sopra sono esempi: usare gli ID reali dell'impianto. Un `climate` può appartenere a un solo gruppo. Anche i `climate` di altri produttori possono essere gestiti se supportano i comandi e le modalità richiesti; verificare prima la compatibilità.

## Esempi di dashboard Lovelace

Dalla 0.2.13, dopo il riavvio la card è disponibile automaticamente: **non** aggiungere una seconda risorsa JavaScript. Se la risorsa era già stata inserita in precedenza, eliminarla da Impostazioni → Dashboard → Risorse.

### Potenza ed energia delle singole macchine

Per vedere entrambe le misure scegliere Compact o Estesa. Mini mostra solo la potenza nel riepilogo. La card somma le macchine distinte di tutti i gruppi, anche quelle spente. Quando manca una lettura, mostra il subtotale con il numero di valori disponibili per quella misura. Se mancano tutte le letture, mostra un trattino. Espandere il reparto e consultare **Dettaglio macchine** per vedere quale sensore controllare.

Per `climate.pdc3` la card cerca nell’ordine `sensor.consumo_istantaneo_pdc3`, `sensor.potenza_pdc3` e `sensor.modbus_pdc3_potenza`. Per l'energia cerca `sensor.consumo_pdc3` e `sensor.modbus_pdc3_energia`. Usa il primo sensore presente per ogni misura. Accetta W o kW e Wh o kWh. In assenza di unità presume kW e kWh.

Le associazioni esplicite nella card Scheduler hanno priorità. Le impostazioni della card singola restano separate. Esempio per una macchina con sensori Modbus personalizzati

```yaml
type: custom:ariabox-scheduler-card
layout: extended
entities:
  climate.pdc3:
    power: sensor.modbus_pdc3_potenza
    energy: sensor.modbus_pdc3_energia
```

**Vista Compact:**

```yaml
type: custom:ariabox-scheduler-card
layout: compact
```

**Vista Mini:**

```yaml
type: custom:ariabox-scheduler-card
layout: mini
```

**Vista Estesa:**

```yaml
type: custom:ariabox-scheduler-card
layout: extended
```

È disponibile anche una [dashboard YAML di monitoraggio](docs/dashboard_monitoraggio.yaml). I gruppi e i calendari vanno configurati nell'integrazione: i blocchi YAML qui sopra riguardano soltanto la visualizzazione.

## Logo automatico per tema (in preparazione)

La cartella `custom_components/ariabox_scheduler/brand/` contiene i loghi utilizzati da Home Assistant **2026.3 o successivo**. Il logo normale è **nero su sfondo trasparente** per il tema chiaro; il file `dark_icon.png` (e `dark_logo.png`) è **bianco su sfondo trasparente** per il tema scuro. Home Assistant sceglie automaticamente i file secondo il tema. Il sorgente grafico originale è archiviato in `brand/source-logo.png` e il generatore riproducibile è `scripts/build_brand.py` (Pillow).

La modifica è predisposta in `main` per il prossimo tag, senza cambiare la release **0.2.3** già pubblicata.

## Limiti e sicurezza
Le funzionalità pubblicate sono state provate dall'utente su più impianti Home Assistant reali. La previsione considera i prossimi 14 giorni e tiene conto di festività e chiusure configurate. Nessuna importazione Recorder, previsione meteo o calendario multiplo per gruppo ancora pubblicati. Il modello apprende dai nuovi campioni. Nessuna garanzia di evitare importazione dalla rete. Il comando manuale OFF durante l'orario può essere seguito da riavvio su soglia. Verificare set_temperature a macchina spenta. Non sostituisce protezioni hardware o antigelo indipendenti.

## Documentazione
[Manuale italiano](docs/MANUALE_IT_0.2.1.md) · [Changelog](CHANGELOG.md) · [Ariabox Modbus](https://github.com/czaganelli/ha-ariabox) · [Ariabox Card](https://github.com/czaganelli/ha-ariabox-card)

## Collaudo continuo
Le nuove funzionalità vengono provate dall'utente su più impianti Home Assistant. Le anomalie riscontrate vengono segnalate per la correzione nelle versioni successive. Il collaudo non implica l'assenza di difetti o la compatibilità universale.

## Obiettivo del progetto
Sviluppare una soluzione riutilizzabile su impianti differenti, evitando configurazioni specifiche di un singolo sito. Privilegiare entità standard Home Assistant, parametri configurabili, compatibilità retroattiva e diagnostica. L'estensione a nuovi modelli e profili generici è un obiettivo di sviluppo, non una garanzia di compatibilità con qualsiasi dispositivo.

## Previsione durante le chiusure

La card mostra «Prevista (stima)» per ogni unità quando è disponibile un prossimo turno valido, anche durante una chiusura. La stima non autorizza l'accensione: restano attivi i blocchi e i limiti di calendario. L'orario può cambiare con le temperature e l'apprendimento. Se mancano dati o il calcolo è disabilitato, la previsione può non essere disponibile.


### Diagnostica individuale delle salite (0.4.8)
Nei dettagli di ogni Ariabox sono disponibili gli ultimi cinque scarti con temperatura iniziale, setpoint, temperatura massima, differenza dal setpoint, letture al setpoint e coppie consecutive, durata della salita e durata della pausa OFF precedente con intervallo tra pausa e avvio. Le statistiche restano individuali per macchina; i criteri di apprendimento non vengono modificati.
