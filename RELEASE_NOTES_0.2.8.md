# Ariabox Smart Scheduler 0.2.8 — Creazione calendari e campi condizionali

## Calendari
- **➕ Crea nuovo calendario locale** nei gruppi, nel calendario chiusure e nel calendario festività: creazione tramite integrazione Home Assistant `local_calendar`, con nome personalizzato. Sono sempre disponibili anche i calendari già esistenti.
- Una voce di menu dedicata permette di creare calendari non ancora associati ai reparti.
- I nomi e le associazioni dei calendari già configurati non cambiano.
- Se Home Assistant non rende subito disponibile l'entità del nuovo calendario, lo Scheduler mostra un avviso e consente di selezionarlo dopo la registrazione.

## Campi collegati
- **Eredita temperature generali**: nasconde Inverno ed Estate del gruppo quando selezionato.
- **Protezione vacanze**: nasconde Temperatura di mantenimento e Isteresi quando disattivata.
- **Anticipo automatico accensione**: nasconde i nuovi parametri di gruppo Anticipo massimo, Anticipo di riserva e Margine quando disattivato.
- La visibilità condizionale richiede **Home Assistant Core 2026.11+**; i campi vengono nascosti anziché lasciati disabilitati in grigio.
- Le impostazioni persistenti non vengono cancellate dai controlli nascosti.

## Compatibilità
- Non modifica gli ID delle entità, gli storici, i calendari o i gruppi già configurati.
- Nessuna modifica al driver Ariabox Modbus o alle altre card.
- Necessario collaudo nella propria installazione Home Assistant, soprattutto per il nuovo calendario creato direttamente dal config flow.
