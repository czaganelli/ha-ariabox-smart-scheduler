# Ariabox Smart Scheduler 0.1.0 — prototipo
Home Assistant: installare custom_components/ariabox_scheduler, riavviare, aggiungere integrazione. Configurare da Impostazioni > Dispositivi e servizi > Ariabox Smart Scheduler > Configura. Per Marketplace pubblicare i file estratti in un repository pubblico e creare release v0.1.0. Compatibilità Marketplace non verificata.

1. Generale: lasciare disabilitato durante configurazione.
2. Sorgenti: scegliere calendario chiusure (eventi giornalieri), sensore scambio rete, eventuale input_boolean blocco energetico. Verificare segno e W/kW. Un calendario non disponibile blocca il gruppo; un blocco o calendario chiusure non disponibile blocca tutti. Se non selezionati non hanno effetto.
3. Gruppo: inserire nome, calendario e climate. Ripetere stesso nome per modificare. Una macchina per gruppo. Rimuovere da un gruppo prima di spostarla. Eliminare un gruppo non spegne le macchine.
4. Disabilitare automazioni concorrenti o collegarle al consenso energetico. Abilitare solo dopo verifica, inizialmente con una macchina. Disabilitare scheduler interrompe i comandi ma non spegne le macchine.

Ciclo 30 s; avvio su soglia, resta acceso fino a fine calendario, blocco o cambio stagione. Attesa OFF conservativa dopo riavvio. Eco FV incrementale 0,5 °C per macchina, surplus stabile 5 min, incremento ogni 10 min, riduzione su importazione stabile 2 min ogni 60 s. Perdita sensore azzera compensazione. Protezione setpoint consigliata attiva (necessaria per ripristino ordinario anche dopo Eco FV). I valori di calendario dipendono dagli aggiornamenti HA. Festività inseribili nel calendario chiusure. Non sostituisce protezioni hardware.

Limiti: prototipo non provato su HA reale. Nessun pannello laterale, anticipo, festività automatiche, override individuali, notifiche, peak shaving autonomo o storico persistente. Configurazione tramite form nativi. Offset e timer volatili. Nessuna garanzia di evitare importazione: il carico cambia dopo i comandi. Nessuna verifica di feedback immediato. Nessuna autorizzazione speciale oltre ai permessi HA. Il comando manuale OFF durante orario può essere seguito da riavvio su soglia. Rimozione gruppo/disabilitazione non spegne. Protezione modalità sempre attiva durante orario. Testare il comportamento di set_temperature a macchina spenta prima dell'uso.


## v0.1.1
Creazione e modifica separate, elenco gruppi esistenti, selezione con calendario e numero di macchine, controllo nomi duplicati. Configurazioni precedenti mantenute.

## v0.1.2
Elenco sempre espanso dei componenti dei gruppi in creazione e modifica. Le entità assegnate ad altri gruppi sono escluse dal selettore. Per spostare una macchina, rimuoverla prima dal gruppo originale. Nessun cambiamento ai dati salvati. Test su HA reale non eseguiti.
