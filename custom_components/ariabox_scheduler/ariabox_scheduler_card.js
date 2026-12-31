class AriaboxSchedulerCard extends HTMLElement {
 constructor(){super();this.attachShadow({mode:'open'});this.open=new Set()}
 setConfig(c){this.config=c;this.render()}
 set hass(h){this._hass=h;this.resolveDefrost(h);this.render()}
 async resolveDefrost(h){
  // Resolve renamed Current sensors once per connection, never per state update.
  const connection=h.connection||h.callWS;
  if(!h.callWS||this.defrostConnection===connection)return;
  this.defrostConnection=connection;
  this.defrostIds=null;
  try{
   const rows=await h.callWS({type:'config/entity_registry/list'});
   if(this.defrostConnection!==connection)return;
   const byKey=new Map();
   for(const r of rows){
    if(r.platform==='ariabox'&&r.entity_id.startsWith('sensor.')&&
       r.unique_id?.endsWith('_32018')&&!r.disabled_by)byKey.set(r.unique_id,r);
   }
   const ids=new Map();
   for(const r of rows){
    if(r.platform!=='ariabox'||!r.entity_id.startsWith('climate.')||!r.unique_id?.endsWith('_climate'))continue;
    const sensor=byKey.get(r.unique_id.replace(/_climate$/,'_32018'));
    ids.set(r.entity_id,sensor&&sensor.device_id===r.device_id?sensor.entity_id:null);
   }
   this.defrostIds=ids;
  }catch{
   // Without registry access, use the configured or standard entity name.
   return;
  }
  this.render();
 }
 isDefrosting(entity){
  const id=this.config.entities?.[entity]?.defrost??(this.defrostIds?.has(entity)?
   this.defrostIds.get(entity):'sensor.'+entity.split('.')[1]+'_sbrinamento');
  if(!id)return false;
  const h=this._hass,device=h.entities?.[entity]?.device_id,source=h.entities?.[id]?.device_id;
  if(device&&source&&source!==device)return false;
  const value=h.states[id]?.state;
  return value==='1'||value==='on';
 }
 getCardSize(){return 5}
 render(){
  if(!this.config||!this._hass)return;
  const states=this._hass.states;
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const numeric=v=>v!==null&&v!==undefined&&v!==''&&Number.isFinite(Number(v));
  const num=(v,d=1)=>numeric(v)?Number(v).toLocaleString('it-IT',{maximumFractionDigits:d,minimumFractionDigits:d}):'—';
  const date=v=>v&&!isNaN(Date.parse(v))?new Date(v).toLocaleString('it-IT',{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}):'—';
  const show=(label,value)=>'<div class="metric"><small>'+esc(label)+'</small><b>'+esc(value)+'</b></div>';
  const flag=(message,bad=false)=>'<div class="'+(bad?'issue':'info')+'">'+esc(message)+'</div>';
  let all; const root=states[this.config.entity]||(all??=Object.values(states)).find(s=>/^sensor\.ariabox_scheduler_.*_riepilogo$/.test(s.entity_id));
  const a=root?.attributes||{},groups=a.gruppi||{},mini=this.config.layout==='mini',extended=this.config.layout==='extended';
  const indoor=a.stagione==='auto';
  const demandNames={heat:'Caldo',cool:'Freddo',off:'Zona neutra'};
  const manualState=root?states[root.entity_id.replace(/_riepilogo$/,'_manuale')]:null;
  const overrides=manualState?.attributes?.forzature||{},maintenance=a.mantenimento_dettaglio||{};
  const units=[...new Set(Object.values(groups).flatMap(g=>g.units||[]))];
  const running=u=>!!states[u]&&!['off','unknown','unavailable'].includes(states[u].state);
  const meter=(u,k)=>{
   const suffix=u.split('.')[1],power=k==='power';
   const defaults=power?['consumo_istantaneo_'+suffix,'potenza_'+suffix,'modbus_'+suffix+'_potenza']:
                         ['consumo_'+suffix,'modbus_'+suffix+'_energia'];
   const candidates=defaults.map(name=>'sensor.'+name);
   const id=this.config.entities?.[u]?.[k]||candidates.find(id=>states[id])||candidates[0];
   const s=states[id],unit=s?.attributes?.unit_of_measurement?.trim()||'';
   const error=!s?'assente':!numeric(s.state)||!String(s.state).trim()?'lettura non disponibile':
      unit&&!(power?['W','kW']:['Wh','kWh']).includes(unit)?'unità inattesa ('+unit+')':null;
   const value=error?null:Number(s.state)/(['W','Wh'].includes(unit)?1000:1);
   return {id,value,error};
  };
  const meters=new Map(units.map(u=>[u,{power:meter(u,'power'),energy:meter(u,'energy')}]));
  const total=k=>{
   const values=units.map(u=>meters.get(u)[k].value).filter(v=>v!==null);
   const partial=values.length<units.length,power=k==='power';
   const label=power?'Potenza':partial?'Energia':'Energia totale';
   const value=values.length?num(values.reduce((acc,b)=>acc+b,0),power?2:0)+(power?' kW':' kWh'):'—';
   const note=partial?' · '+(values.length?'parziale ':'')+values.length+'/'+units.length:'';
   return show(label,value+note);
  };
  const diagnostics=key=>(all??=Object.values(states)).find(s=>s.entity_id.startsWith('sensor.ariabox_scheduler_')&&
   s.entity_id.endsWith('_diagnostica')&&(s.attributes.gruppo===key||s.attributes.friendly_name==='Ariabox '+key+' diagnostica'));
  const cardStyles='<style>'+
    'ha-card{padding:14px;color:var(--primary-text-color)}header,.row{display:flex;align-items:center;justify-content:space-between;gap:8px}header{font-weight:700;flex-wrap:wrap}'+
    'small{display:block;color:var(--secondary-text-color);font-size:12px}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:12px 0}'+
    '.metric{min-width:0;overflow-wrap:anywhere}.metric b{display:block;margin-top:3px;font-size:13px;font-weight:600}.group{border-top:1px solid var(--divider-color);padding:10px 0}'+
    'button{background:none;border:0;color:inherit;cursor:pointer;font:inherit;text-align:left;width:100%;padding:0}.copy-diagnostics{display:inline-flex;align-items:center;width:auto;padding:6px 10px;margin:0 0 10px;border:1px solid var(--divider-color);border-radius:6px;color:var(--primary-text-color);font-size:12px}.on{color:var(--success-color,#27934b)}'+
    '.warn{color:var(--warning-color,#c78a00)}.details{margin-top:10px}.unit{padding:9px 0;border-top:1px dashed var(--divider-color);font-size:13px}'+
    '.unit .row{align-items:flex-start;flex-wrap:wrap}.unit .row b{overflow-wrap:anywhere}.unit small{margin-top:4px}.notes{margin:10px 0}.issue,.info{padding:6px 9px;margin:5px 0;border-left:3px solid var(--warning-color,#c78a00);background:var(--secondary-background-color,transparent);font-size:12px}'+
    '.info{border-left-color:var(--divider-color)}.unit-link{font:inherit;text-align:left;width:auto;text-decoration:underline;text-decoration-style:dotted}.subtitle{font-size:13px;font-weight:700;margin:12px 0 5px}'+
    '.plan{padding-top:7px}.plan .row{flex-wrap:wrap;gap:3px}.plan b{font-size:12px;overflow-wrap:anywhere}'+
    '</style>';
  let body='<header><span>ARIABOX <small>Smart Scheduler</small></span><span class="'+(root?.state==='attivo'?'on':'warn')+'">'+esc(root?.state||'In attesa di dati')+'</span></header>';
  if(!root){
   body+='<p>Riepilogo Scheduler non trovato. Controllare che l’integrazione sia configurata e che abbia eseguito il primo ciclo.</p>';
  }else{
   body+='<div class="grid">'+
      show('Stagione',indoor?'Auto · temperatura interna':a.stagione==='heat'?'Inverno':a.stagione==='cool'?'Estate':'—')+
      show('Esterna',num(a.temperatura_esterna)+' °C')+
      show('UTA ON',units.filter(running).length+' / '+units.length)+
      show('Forzature manuali',Object.keys(overrides).length)+
      total('power')+
      (mini?'':total('energy')+show('Surplus FV',num(a.surplus_kw)+' kW'))+
      '</div>';
   if(a.blocco)body+=flag('Blocco energetico attivo',true);
   if(a.monitoraggio_generale)body+=flag('Scheduler in Solo monitoraggio: nessun comando automatico alle macchine.',true);
   for(const [key,g] of Object.entries(groups)){
    const dg=diagnostics(key),d=dg?.attributes||{},ds=dg?.state||'non disponibile';
    const us=g.units||[],open=extended||this.open.has(key),on=us.filter(running).length;
    const cal=g.calendar?states[g.calendar]:null,calState=cal?.state||'non disponibile';
    const isCalValid=['on','off'].includes(calState);
    const unavailable=us.filter(u=>!states[u]||['unknown','unavailable'].includes(states[u].state));
    const missingTemp=us.filter(u=>!numeric(states[u]?.attributes?.current_temperature));
    const manual=us.filter(u=>overrides[u]);
    const stbyActive=us.filter(u=>maintenance[u]?.attivo);
    const allTemps=us.map(u=>states[u]?.attributes?.current_temperature).filter(numeric).map(Number);
    const range=allTemps.length?num(Math.min(...allTemps))+'–'+num(Math.max(...allTemps))+' °C':'—';
    const reasons=[];
    if(d.errore_calendario)reasons.push(d.errore_calendario);
    if(g.enabled===false)reasons.push('Gruppo disabilitato: abilitarlo nelle Opzioni per riprendere la gestione.');
    if(a.monitoraggio_generale||g.monitor_only===true)reasons.push('Solo monitoraggio: vengono calcolate le previsioni, ma non inviati comandi.');
    if(a.blocco)reasons.push('Blocco energetico attivo: controllare il sensore di blocco.');
    if(!isCalValid)reasons.push('Calendario lavoro non disponibile o in stato non valido: controllare '+(g.calendar||'il calendario configurato')+'.');
    if(unavailable.length)reasons.push('UTA non disponibili: '+unavailable.join(', ')+'. Verificare driver e Modbus.');
    if(missingTemp.length)reasons.push('Temperatura ambiente mancante: '+missingTemp.join(', ')+'.');
    if(!us.length)reasons.push('Gruppo senza macchine associate.');
    if(!dg)reasons.push('Sensore diagnostico del gruppo non trovato: controllare il primo ciclo Scheduler.');
    if(dg?.last_updated&&Date.now()-Date.parse(dg.last_updated)>180000)reasons.push('Diagnostica non aggiornata da oltre tre minuti: controllare registro eventi e Scheduler.');
    if(manual.length)reasons.push('Forzature manuali attive su '+manual.length+' unità: quelle macchine sono escluse dal controllo automatico.');
    const allManual=us.length>0&&manual.length===us.length;
    const estimate=allManual?null:d.anticipo_minuti;
    const why=allManual?'Tutte le unità sono in modalità manuale':d.motivo_anticipo;
    const duration=numeric(estimate)?num(estimate,Number(estimate)>0&&Number(estimate)<1?1:0)+' min':'—';
    const rate=numeric(d.velocita_appresa_ora)?num(d.velocita_appresa_ora,2)+' °C/h':'—';
    const rateLabel=item=>(item?.modalita_richiesta??a.stagione)==='cool'?'Raffrescamento appreso':'Riscaldamento stimato';
    const target=indoor?num(d.soglia_inverno)+'–'+num(d.soglia_estate)+' °C':num(d.temperatura_obiettivo)+' °C';
    const forecast=allManual||a.chiusura||a.blocco?null:d.prossima_accensione;
    const nextShift=allManual?null:d.prossimo_turno;
    const winter=(d.modalita_richiesta??a.stagione)==='heat'&&numeric(d.riscaldamenti_validi);
    const startTemp=d.dispersione_applicata&&numeric(d.temperatura_avvio_stimata)?num(d.temperatura_avvio_stimata)+' °C':'—';
    const heatDetails=winter?
       show('Riscaldamenti validi',d.riscaldamenti_validi)+
       show('Raffreddamenti validi',d.raffreddamenti_validi)+
       show('Temperatura stimata alla partenza',startTemp)+
       show('Dispersione termica',d.dispersione_applicata?'Inclusa nella stima':'Non applicata'):'';
    const plans=d.anticipi_unita;
    const multi=plans&&us.length>1;
    const extendedMetrics=!open?'':'<div class="grid">'+
       show('Stato del gruppo',ds)+
       show('Calendario lavoro',g.calendar||'Non configurato')+
       show('Stato calendario',calState)+
       show('Ultimo aggiornamento',date(dg?.last_updated))+
       show('Temperatura minima/massima',range)+
       show(indoor?'Soglie inverno / estate':'Setpoint lavoro',target)+
       show('Mantenimento Stby',g.vacation_protection?'Abilitato':'Disabilitato')+
       show('Soglia mantenimento',num(g.vacation_temp??10)+' °C')+
       show('Isteresi mantenimento','± '+num(g.vacation_hysteresis??1)+' °C')+
       show('UTA in Stby',stbyActive.length+' / '+us.length)+
       show('Solo monitoraggio',(a.monitoraggio_generale||g.monitor_only===true)?'Sì':'No')+
       show('Blocco energetico',a.blocco?'Attivo':'Non attivo')+
       show('Offset FV',num(d.offset_fv)+' °C')+
       show('Anticipo automatico',d.anticipo_automatico===false?'Disabilitato':'Abilitato')+
       show('Mantenimento setpoint',d.mantenimento_setpoint?'Attivo':'Non attivo')+
       show('Calcolo anticipo',multi?'Per singola Ariabox':why||'—')+
       heatDetails+
       (multi?show('In anticipo',us.filter(e=>plans[e]?.anticipo_in_corso).length):show('Intervalli validi',d.intervalli_validi??'—'))+
       show('Disponibilità gruppo',d.disponibile===true?'OK':d.disponibile===false?'Controllare UTA':'—')+
       '</div>';
    const phaseText=(entity,phase,override)=>{
     const mode=states[entity]?.state;
     if(!mode||['unknown','unavailable'].includes(mode))return 'Non disponibile';
     if(mode==='off')return maintenance[entity]?.attivo?'Stby · spenta':'Spenta';
     if(override)return 'Manuale';
     if(root.state!=='attivo'||g.monitor_only||g.enabled===false)return 'Fuori gestione';
     const type=mode==='heat'?'Riscaldamento':mode==='cool'?'Raffrescamento':mode;
     const normal=type+' normale'+(phase==='normale'&&mode==='heat'&&this.isDefrosting(entity)?' · Sbrinamento':'');
     return ({mantenimento:'Mantenimento',normale:normal,anticipo:type+' in anticipo',
        arresto:'Spegnimento in corso',errore:'Comando non confermato',manuale:'Manuale'})[phase]||type;
    };
    const winterInfo=item=>{
     if(!numeric(item.riscaldamenti_validi))return '';
     const drop=numeric(item.calo_stimato_un_ora)?num(item.calo_stimato_un_ora,2)+' °C':'—';
     return '<small>Calo stimato in un’ora a macchina spenta: '+drop+'</small>'+
      (numeric(item.temperatura_avvio_stimata)&&!item.dispersione_applicata?
       '<small>Partenza calcolata sulla temperatura attuale di '+num(item.temperatura_avvio_stimata)+' °C</small>':'');
    };
    let unitDetails='',schedule='';

    for(const entity of us){
     const st=states[entity],p=st?.attributes||{},override=overrides[entity],m=maintenance[entity];
     const state=st?.state||'non disponibile';
     const label=p.friendly_name||entity;
     const item=plans?.[entity];
     const phase=phaseText(entity,m?.fase||item?.fase,override);
     const neutral=indoor&&item?.modalita_richiesta==='off';
     const demand=indoor&&item&&!override?demandNames[item.modalita_richiesta]:null;
     const choice=demand?'<small>'+num(item.temperatura)+' °C · '+demand+'</small>':
       indoor&&item&&!override?'<small>'+esc(item.motivo_anticipo)+'</small>':'';
     const preview=!!item?.anteprima_prossima_accensione;
      const prestart=!override&&!a.blocco&&root.state!=='disattivato'&&(preview||(!a.chiusura&&numeric(item?.anticipo_minuti)));
     const lead=prestart?num(preview?item.anteprima_anticipo_minuti:item.anticipo_minuti,0)+' min':'—';
     const when=prestart?date(preview?item.anteprima_prossima_accensione:item.prossima_accensione):'—';
     if(item){
      schedule+='<div class="plan"><div class="row"><b>'+esc(label)+'</b><b>'+esc(phase)+'</b></div>'+choice+
        (indoor&&(!demand||neutral)?'':'<small>'+(preview?'Prevista (stima)':item.anticipo_in_corso?'Inizio anticipo':'Prevista')+': '+when+' · '+lead+
        (prestart&&!item.anticipo_in_corso&&item.fonte_riscaldamento?' · '+
         (Number(item.anticipo_minuti)>0?esc(item.fonte_riscaldamento):esc(item.motivo_anticipo)):'')+'</small>')+'</div>';
     }
     if(!open)continue;
     const unitPlan=indoor&&(!demand||neutral)?'':item?'<small>Anticipo: '+lead+' · '+when+'</small>'+
      '<small>'+esc(override?'Forzatura manuale':item.motivo_anticipo)+'</small>'+
      '<small>'+rateLabel(item)+': '+(numeric(item.velocita_appresa_ora)?num(item.velocita_appresa_ora,2)+' °C/h':'—')+
      ' · Campioni: '+num(item.campioni,0)+'</small>'+
      (numeric(item.riscaldamenti_validi)?'<small>Salite valide: '+num(item.riscaldamenti_validi,0)+
       ' · Pause valide: '+num(item.raffreddamenti_validi,0)+'</small>':'')+
      (numeric(item.riscaldamenti_esaminati)?'<small>Salite analizzate: '+num(item.riscaldamenti_esaminati,0)+
       ' · Scartate: '+num(item.riscaldamenti_scartati,0)+'</small>':'')+
      (item.motivi_scarto_riscaldamento&&Object.keys(item.motivi_scarto_riscaldamento).length?
       '<small>Motivi di scarto: '+esc(Object.entries(item.motivi_scarto_riscaldamento).map(([reason,count])=>reason+' ('+count+')').join(' · '))+'</small>':'')+
      (Array.isArray(item.ultime_salita_scartate)&&item.ultime_salita_scartate.length?
       '<small>Ultimi scarti: '+esc(item.ultime_salita_scartate.map(x=>date(new Date(Number(x.timestamp)*1000).toISOString())+' — '+x.motivo).join(' · '))+'</small>':'')+
      winterInfo(item)+
      (item.dispersione_applicata&&numeric(item.temperatura_avvio_stimata)?'<small>Temperatura stimata alla partenza: '+
       num(item.temperatura_avvio_stimata)+' °C</small>':''):'';
     const minTemp=Math.max(16,Number(p.min_temp??17));
     const {power,energy}=meters.get(entity);
     const reading=(m,digits,unit)=>m.error?'— ('+esc(m.id)+' · '+esc(m.error)+')':num(m.value,digits)+unit;
     unitDetails+='<div class="unit"><div class="row"><button class="unit-link" data-entity="'+esc(entity)+'">'+esc(label)+'</button><b class="'+(running(entity)?'on':'')+'">'+esc(item?phase:state)+'</b></div>'+choice+unitPlan+
       '<small>'+esc(entity)+'</small>'+
       '<small>Ambiente: '+num(p.current_temperature)+' °C · Setpoint: '+num(p.temperature)+' °C · Minimo operativo: '+(numeric(minTemp)?num(minTemp)+' °C':'—')+'</small>'+
       '<small>Azione HVAC: '+esc(p.hvac_action||'—')+' · Ventola: '+esc(p.fan_mode||'—')+'</small>'+
       '<small>Potenza: '+reading(power,2,' kW')+' · Energia: '+reading(energy,0,' kWh')+'</small>'+
       '<small>Ultima variazione: '+date(st?.last_updated)+'</small>'+
       '<small>Stby: '+esc(m?m.attivo?'attivo':m.motivo:'nessun dato diagnostico')+
       (override?' · Forzatura fino a '+esc(override.expires_at?date(override.expires_at):'termine manuale'):'')+'</small></div>';
    }
    const groupSummary='<section class="group"><button data-group="'+esc(key)+'"><span class="row"><b>'+esc(key)+
       (g.enabled===false?' · DISABILITATO':(a.monitoraggio_generale||g.monitor_only===true)?' · SOLO MONITORAGGIO':'')+
       '</b><span class="'+(on?'on':'')+'">'+on+'/'+us.length+' ON '+(open?'▾':'▸')+'</span></span></button>'+
       '<div class="row"><b>'+num(d.temperatura_media)+' °C / '+target+'</b>'+
       (multi?'<small>Anticipi individuali</small>':'<small>Anticipo stimato: '+duration+'</small>')+'</div>'+
       '<small>Prossimo turno: '+date(nextShift)+'</small>'+
       (d.errore_calendario?'<small class="warn">'+esc(d.errore_calendario)+'</small>':'')+
       (plans&&!multi&&us.length?'<b>'+esc(phaseText(us[0],maintenance[us[0]]?.fase||plans[us[0]]?.fase,overrides[us[0]]))+'</b>':'')+
       (!multi&&indoor?'<small>'+esc(demandNames[d.modalita_richiesta]||why||'—')+'</small>':'')+
       (multi?schedule:indoor&&!['heat','cool'].includes(d.modalita_richiesta)?'':'<small>'+(winter&&ds==='anticipo'?'Inizio anticipo: ':'Accensione prevista: ')+date(forecast)+'</small>'+
       (winter&&d.dispersione_applicata&&forecast&&ds!=='anticipo'?'<small>Temperatura stimata alla partenza: '+startTemp+'</small>':'')+
       '<small>'+rateLabel(d)+': '+rate+(d.fonte_riscaldamento&&forecast&&Number(estimate)>0&&!d.anticipo_in_corso?' · '+esc(d.fonte_riscaldamento):'')+'</small>'+
       (why&&(!numeric(estimate)||Number(estimate)===0)?'<small>'+esc(why)+'</small>':''))+
       (stbyActive.length?'<small class="on">Stby attivo su '+stbyActive.length+' UTA</small>':'')+
       (reasons.length?'<small class="warn">'+reasons.length+(reasons.length===1?' segnalazione':' segnalazioni')+' · espandi il gruppo per i dettagli</small>':'');
    if(open){
     let notes=reasons.map(x=>flag(x,true)).join('');
     if(!reasons.length)notes=flag('Nessuna anomalia evidente nei dati disponibili.');
     if(!d.prossimo_turno&&!d.errore_calendario)notes+=flag('Nessun turno utile nei prossimi 14 giorni. Controllare i calendari di lavoro, festività e chiusure.');
     const models=(plans?Object.values(plans):[d]).filter(p=>indoor?p.modalita_richiesta==='heat':a.stagione==='heat');
     if(models.length&&d.anticipo_automatico!==false){
      if(models.some(p=>!numeric(p.velocita_appresa_ora)))notes+=flag('Dove manca una velocità affidabile, in caso di bisogno si usa la riserva. Servono tre salite valide per ciascuna Ariabox.');
      if(!numeric(a.temperatura_esterna))notes+=flag('Temperatura esterna assente. La stima usa la temperatura interna attuale.');
      else if(models.some(p=>!numeric(p.dispersione_appresa_ora)))notes+=flag('Per stimare la dispersione servono tre pause valide per ciascuna Ariabox, di almeno un’ora con dati esterni.');
      else if(models.some(p=>p.dispersione_applicata))notes+=flag('La stima usa la temperatura esterna attuale e si aggiorna durante la pausa.');
      else if(ds==='lavoro'&&d.prossimo_turno&&models.some(p=>!numeric(p.pausa_prevista_minuti)))notes+=flag('Fine del turno in corso non disponibile. La stima usa la temperatura interna attuale.');
     }
     if((d.modalita_richiesta??a.stagione)==='cool'&&numeric(d.intervalli_validi)&&Number(d.intervalli_validi)<6&&d.anticipo_automatico!==false)notes+=flag('Velocità in apprendimento. Servono almeno 6 intervalli validi per sostituire l’anticipo iniziale.',false);

     body+=groupSummary+'<div class="details">'+
       '<button type="button" class="copy-diagnostics" data-copy-diagnostics>⧉ Copia diagnostica del gruppo</button>'+
       '<div class="subtitle">Diagnostica del gruppo</div>'+extendedMetrics+
       '<div class="subtitle">Indicazioni e controlli</div><div class="notes">'+notes+'</div>'+
       '<div class="subtitle">Dettaglio macchine ('+us.length+')</div>'+unitDetails+
       '</div></section>';
    }else{
     body+=groupSummary+'</section>';
    }
   }
  }
  const markup=cardStyles+'<ha-card>'+body+'</ha-card>';
  if(markup===this.lastMarkup)return;
  this.shadowRoot.innerHTML=markup;
  this.lastMarkup=markup;
  this.shadowRoot.querySelectorAll('[data-group]').forEach(button=>button.onclick=()=>{
   const key=button.dataset.group;this.open.has(key)?this.open.delete(key):this.open.add(key);this.render();
  });
  this.shadowRoot.querySelectorAll('[data-copy-diagnostics]').forEach(button=>button.onclick=async()=>{
   const details=button.closest('.details');
   const text=(details?.innerText||'').replace(/^⧉ Copia diagnostica del gruppo\\s*/,'').trim();
   if(!text)return;
   try{
    if(navigator.clipboard?.writeText){
     await navigator.clipboard.writeText(text);
    }else{
     const area=document.createElement('textarea');
     area.value=text;area.setAttribute('readonly','');
     area.style.position='fixed';area.style.opacity='0';
     this.shadowRoot.appendChild(area);area.select();
     const copied=document.execCommand('copy');area.remove();
     if(!copied)throw new Error('copy failed');
    }
    button.textContent='✓ Diagnostica copiata';
    clearTimeout(this.copyReset);
    this.copyReset=setTimeout(()=>{if(button.isConnected)button.textContent='⧉ Copia diagnostica del gruppo'},1800);
   }catch{
    button.textContent='Copia non riuscita: seleziona il testo';
   }
  });
  this.shadowRoot.querySelectorAll('[data-entity]').forEach(button=>button.onclick=()=>{
   this.dispatchEvent(new CustomEvent('hass-more-info',{
    detail:{entityId:button.dataset.entity},bubbles:true,composed:true
   }));
  });
 }
}
if(!customElements.get('ariabox-scheduler-card')){
 customElements.define('ariabox-scheduler-card',AriaboxSchedulerCard);
}
window.customCards=window.customCards||[];
if(!window.customCards.some(c=>c.type==='ariabox-scheduler-card')){
 window.customCards.push({type:'ariabox-scheduler-card',name:'Ariabox Smart Scheduler',description:'Riepilogo e diagnostica gruppi HVAC'});
}
