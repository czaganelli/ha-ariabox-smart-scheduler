const assert = require('node:assert/strict');
const test = require('node:test');
let Card;
global.window = {};
global.HTMLElement = class {
  attachShadow() { this.shadowRoot = {querySelectorAll: () => []}; }
};
global.customElements = {get() {}, define(name, cls) { Card = cls; }};
require('../custom_components/ariabox_scheduler/ariabox_scheduler_card.js');

const a='climate.ariabox_01', b='climate.ariabox_02';
const first='sensor.ariabox_01_sbrinamento', second='sensor.ariabox_02_sbrinamento';
const label='Riscaldamento normale · Sbrinamento';
function state(entity_id,state,attributes={}) {return {entity_id,state,attributes};}
function setup(layout,units=[a,b],config={}) {
  const card = new Card();
  const root='sensor.ariabox_scheduler_test_riepilogo';
  const diag='sensor.ariabox_scheduler_officina_diagnostica';
  const plans=Object.fromEntries(units.map(id=>[id,{fase:'normale'}]));
  const states={
    [root]:state(root,'attivo',{stagione:'heat',gruppi:{Officina:{units}}}),
    [diag]:state(diag,'lavoro',{gruppo:'Officina',anticipi_unita:plans}),
    [a]:state(a,'heat',{friendly_name:'Ariabox 01'}),
    [b]:state(b,'heat',{friendly_name:'Ariabox 02'}),
    [first]:state(first,'0'), [second]:state(second,'0'),
    'sensor.ariabox_01_ultimo_sbrinamento':state('sensor.ariabox_01_ultimo_sbrinamento','2026-12-23T09:00:00Z')
  };
  card.setConfig({entity:root,layout,...config});
  const hass={states};
  function render(){card.hass=hass;return card.shadowRoot.innerHTML;}
  return {states,plans,card,hass,render};
}
for(const layout of ['compact','mini','extended'])for(const units of [[a],[a,b]]){
  test(layout+' · '+units.length+' UTA · live 0 → 1 → 0',()=>{
    const {states,render,card}=setup(layout,units);
    assert.ok(!render().includes(label));
    states[first].state='1';
    const html=render();
    assert.equal(html.split(label).length-1,layout==='extended'?2:1);
    if(units.length>1)assert.ok(html.includes('Ariabox 02</b><b>Riscaldamento normale</b>'));
    card.open.add('Officina');
    assert.equal(render().split(label).length-1,2);
    for(const value of ['0','unavailable','unknown','2','']){
      states[first].state=value;
      assert.ok(!render().includes(label));
    }
    delete states[first];
    assert.ok(!render().includes(label));
  });
}
test('Only normal heating shows defrost',()=>{
  const {states,plans,render}=setup('extended',[a]);
  states[first].state='1';
  for(const mode of ['unavailable','unknown','off','cool','fan_only']){
    states[a].state=mode;
    assert.ok(!render().includes('Sbrinamento'));
  }
  states[a].state='heat';
  for(const phase of ['anticipo','mantenimento','manuale','errore']){
    plans[a].fase=phase;
    assert.ok(!render().includes('Sbrinamento'));
  }
});
test('Use renamed sensor by device, ignore missing Legacy register and do not fetch on every render',async()=>{
  const {states,hass,render}=setup('extended');
  const renamed='sensor.rinomina';
  states[renamed]=state(renamed,'1');
  states[second].state='1';
  let reads=0;
  hass.callWS=async()=>{
    reads++;
    return [[a,'a_climate','a'],[b,'b_climate','b'],[renamed,'a_32018','a']].map(
      ([entity_id,unique_id,device_id])=>({platform:'ariabox',entity_id,unique_id,device_id}));
  };
  render();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(render().includes('Ariabox 01</b><b>'+label));
  assert.ok(!render().includes('Ariabox 02</b><b>'+label));
  states[renamed].state='0';
  assert.ok(!render().includes(label));
  assert.equal(reads,1);
});
test('Explicit mapping and fallback for limited accounts',async()=>{
  const id='binary_sensor.defrost';
  const {states,hass,render}=setup('compact',[a,b],{entities:{[a]:{defrost:id}}});
  states[id]=state(id,'on');
  states[second].state='1';
  hass.callWS=async()=>{throw new Error('registry not accessible');};
  render();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(render().split(label).length-1,2);
  hass.entities={[b]:{device_id:'b'},[second]:{device_id:'other'}};
  assert.equal(render().split(label).length-1,1);
});

test('individual winter history without department counts or weights',()=>{
  const {plans,render,states}=setup('extended');
  const stale='sensor.ariabox_scheduler_officina_ultima_accensione_simulata';
  states[stale]=state(stale,'2026-12-22T06:00:00Z',{gruppo:'Officina',
    storico:[{unita:a,anticipo_minuti:999,accensione_simulata:'2026-12-22T06:00:00Z'}]});
  Object.assign(plans[a],{anticipo_minuti:60,fonte_riscaldamento:'Individuale',
    fonte_dispersione:'Non disponibile',
    riscaldamenti_validi:4,raffreddamenti_validi:1});
  Object.assign(plans[b],{anticipo_minuti:140,fonte_riscaldamento:'Riserva'});
  const html=render();
  assert.match(html,/60 min · Individuale/);
  assert.match(html,/140 min · Riserva/);
  assert.match(html,/Salite valide: 4 · Pause valide: 1/);
  assert.doesNotMatch(html,/Reparto · Salite|% individuale|Misto|999 min|del reparto o della macchina|Ultime simulazioni|Storico riscaldamento|Storico dispersione/);
});

const pdc='climate.pdc3', watts='sensor.modbus_pdc3_potenza', wh='sensor.modbus_pdc3_energia';
function meterState(id,value,unit){
  return state(id,value,{unit_of_measurement:unit});
}
for(const layout of ['compact','mini','extended'])test(layout+' · Current PDC3 Modbus, missing peer, zero and recovery',()=>{
  const {states,render}=setup(layout,[pdc,a,pdc]);
  states[pdc]=state(pdc,'heat');
  states[watts]=meterState(watts,'3740','W');
  states[wh]=meterState(wh,'7584000','Wh');
  let html=render();
  assert.ok(html.includes('3,74 kW · parziale 1/2'));
  if(layout==='mini')assert.doesNotMatch(html,/kWh/);
  else assert.ok(html.includes('7584 kWh · parziale 1/2'));
  if(layout==='extended')assert.ok(html.includes('sensor.consumo_istantaneo_ariabox_01 · assente'));
  states['sensor.consumo_istantaneo_ariabox_01']=meterState('sensor.consumo_istantaneo_ariabox_01','0','kW');
  states['sensor.consumo_ariabox_01']=meterState('sensor.consumo_ariabox_01','unavailable','kWh');
  html=render();
  assert.ok(html.includes('3,74 kW</b>'));
  if(layout!=='mini')assert.ok(html.includes('7584 kWh · parziale 1/2'));
  states['sensor.consumo_ariabox_01'].state='2';
  html=render();
  assert.doesNotMatch(html,/parziale/);
  if(layout!=='mini')assert.ok(html.includes('Energia totale</small><b>7586 kWh</b>'));
});
test('PDC3 explicit mapping wins over defaults, including an invalid reading',()=>{
  const {states,render}=setup('extended',[pdc],{entities:{[pdc]:{power:watts,energy:wh}}});
  states[pdc]=state(pdc,'off');
  states['sensor.consumo_istantaneo_pdc3']=meterState('sensor.consumo_istantaneo_pdc3','900','kW');
  states[watts]=meterState(watts,'2.5','kW');
  states[wh]=meterState(wh,'387','kWh');
  assert.match(render(),/Potenza: 2,50 kW · Energia: 387 kWh/);
  states[watts].state='unknown';
  states[wh].attributes.unit_of_measurement='W';
  const html=render();
  assert.match(html,/Potenza<\/small><b>— · 0\/1/);
  assert.match(html,/sensor.modbus_pdc3_potenza · lettura non disponibile/);
  assert.match(html,/sensor.modbus_pdc3_energia · unità inattesa/);
  assert.doesNotMatch(html,/900,00 kW/);
});

test('Indoor auto · separate requests and forecasts in one group',()=>{
  const {render,states,plans}=setup('extended',[a,b,pdc]);
  states['sensor.ariabox_scheduler_test_riepilogo'].attributes.stagione='auto';
  const d=states['sensor.ariabox_scheduler_officina_diagnostica'].attributes;
  Object.assign(d,{soglia_inverno:19,soglia_estate:26});
  Object.assign(plans[a],{modalita_richiesta:'heat',temperatura:18,velocita_appresa_ora:2});
  states[b].state='cool';
  Object.assign(plans[b],{modalita_richiesta:'cool',temperatura:27,velocita_appresa_ora:3});
  states[pdc]=state(pdc,'off');
  Object.assign(plans[pdc],{modalita_richiesta:'off',temperatura:22,fase:'neutra'});
  const html=render();
  for (const label of ['Auto · temperatura interna','19,0–26,0 °C','18,0 °C · Caldo',
      '27,0 °C · Freddo','22,0 °C · Zona neutra','Raffrescamento appreso: 3,00 °C/h',
      'Riscaldamento stimato: 2,00 °C/h'])assert.ok(html.includes(label),label);
  assert.doesNotMatch(html,/Zona neutra<\/small><small>Prevista/);
});
