import asyncio
import logging
import math
import voluptuous as vol
from homeassistant.helpers import config_validation as cv
from datetime import timedelta
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util
from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.loader import async_get_integration
from pathlib import Path

from .winter import learn as learn_winter, plan as plan_winter

DOMAIN='ariabox_scheduler'
CARD_PATH='/ariabox_scheduler_card.js'
CARD_URL_KEY=f'{DOMAIN}_card_url'
MANUAL_DURATIONS=(0,60,120,240,480)
MANUAL_START_SCHEMA=vol.Schema({
    vol.Required('entity_id'):cv.entity_id,
    vol.Required('duration_minutes'):vol.In(MANUAL_DURATIONS),
    vol.Required('temperature'):vol.All(vol.Coerce(float),vol.Range(min=10,max=35)),
})
MANUAL_STOP_SCHEMA=vol.Schema({vol.Required('entity_id'):cv.entity_id})

async def manual_command(hass,call,start):
    engines=list(hass.data.get(DOMAIN,{}).values())
    target=call.data['entity_id']
    owners=[engine for engine in engines if any(target in group.get('units',[]) for group in engine.entry.options.get('groups',{}).values())]
    if len(owners)!=1:
        raise ValueError(f'Ariabox {target}: associarla a un unico gruppo Scheduler')
    engine=owners[0]
    if start:
        await engine.manual_start(target,call.data['duration_minutes'],call.data['temperature'])
    else:
        await engine.manual_stop(target)
_LOG=logging.getLogger(__name__)

async def async_setup(hass, config):
    """Serve the bundled Lovelace card once and version its frontend URL."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(
            CARD_PATH,
            str(Path(__file__).with_name('ariabox_scheduler_card.js')),
            False,
        )
    ])
    integration = await async_get_integration(hass, DOMAIN)
    hass.data[CARD_URL_KEY] = f'{CARD_PATH}?v={integration.version}'
    return True


async def async_setup_entry(hass,entry):
    engine=Engine(hass,entry)
    await engine.load()
    hass.data.setdefault(DOMAIN,{})[entry.entry_id]=engine
    if not hass.services.has_service(DOMAIN,'manual_start'):
        async def start_manual(call):
            await manual_command(hass,call,True)
        async def stop_manual(call):
            await manual_command(hass,call,False)
        hass.services.async_register(DOMAIN,'manual_start',start_manual,schema=MANUAL_START_SCHEMA)
        hass.services.async_register(DOMAIN,'manual_stop',stop_manual,schema=MANUAL_STOP_SCHEMA)
    entry.async_on_unload(async_track_time_interval(hass,engine.tick,timedelta(seconds=30)))
    entry.async_on_unload(entry.add_update_listener(reload))
    # The card is available in the dashboard picker without users manually
    # adding a Lovelace resource. Installing it never adds it to a dashboard.
    add_extra_js_url(hass, hass.data[CARD_URL_KEY])
    return True
async def reload(hass,entry):
    # Keep runtime timers across configuration changes.
    return None
async def async_unload_entry(hass,entry):
    engine=hass.data[DOMAIN].pop(entry.entry_id)
    engine.stopped=True
    async with engine.lock:
        await engine.store.async_save(engine.history)
        await engine.sim_store.async_save(engine.sim_history)
        await engine.manual_store.async_save(engine.manual)
    if not hass.data.get(DOMAIN):
        hass.services.async_remove(DOMAIN,'manual_start')
        hass.services.async_remove(DOMAIN,'manual_stop')
        # Single config entry today; safe also if several entries are added.
        remove_extra_js_url(hass, hass.data[CARD_URL_KEY])
    return True
class Engine:
    def __init__(self,hass,entry):
        self.h=hass;self.entry=entry;self.lock=asyncio.Lock();self.stopped=False
        self.off={};self.last_start=0;self.mismatch={};self.offset={};self.last_eco=0;self.high_since=None;self.low_since=None;self.last_level=None
        self.store=Store(hass,1,f"{DOMAIN}.{entry.entry_id}.learning")
        self.sim_store=Store(hass,1,f"{DOMAIN}.{entry.entry_id}.simulation")
        self.manual_store=Store(hass,1,f"{DOMAIN}.{entry.entry_id}.manual")
        self.manual={}
        self.sim_history={}
        self.history={};self.last_sample={};self.group_on={};self.group_off={}
        self.events={};self.event_checked={};self.preheat={}
        self.winter_starts={}
        self.winter_models={}
    async def load(self):
        self.history=await self.store.async_load() or {}
        self.sim_history=await self.sim_store.async_load() or {}
        saved=await self.manual_store.async_load() or {}
        self.manual={key:value for key,value in saved.items()
                     if isinstance(value,dict) and (value.get('expires_at') is None or
                     (dt_util.parse_datetime(value.get('expires_at')) is not None and
                     dt_util.parse_datetime(value['expires_at'])>dt_util.utcnow()))}
        self.publish_manual()
    def manual_group(self,entity_id):
        return next((g for g in self.entry.options.get('groups',{}).values()
                     if entity_id in g.get('units',[])),None)

    async def manual_start(self,entity_id,minutes,temperature):
        async with self.lock:
            o=self.entry.options
            group=self.manual_group(entity_id)
            if group is None:
                raise ValueError('Ariabox non associata allo Scheduler')
            if not o.get('enabled',False) or o.get('monitor_only',True) or group.get('monitor_only',False):
                raise ValueError('Disattivare Solo monitoraggio e abilitare lo Scheduler')
            if o.get('block') and self.val(o['block'])!='off':
                raise ValueError('Comando non consentito: blocco energetico attivo')
            if any(name and self.val(name)!='off' for name in (o.get('closure'),o.get('holiday'))):
                raise ValueError('Comando non consentito: chiusura o festività attiva')
            state=self.state(entity_id)
            if state is None or state.state in ('unknown','unavailable'):
                raise ValueError('Ariabox non disponibile')
            temp=max(float(state.attributes.get('min_temp',10)),
                     min(float(state.attributes.get('max_temp',35)),float(temperature)))
            now=dt_util.now()
            day=(now.month,now.day);winter_start=(int(o.get('winter_month',10)),int(o.get('winter_day',15)))
            summer_start=(int(o.get('summer_month',4)),int(o.get('summer_day',15)))
            winter=(day>=winter_start or day<summer_start) if winter_start>summer_start else winter_start<=day<summer_start
            mode='heat' if winter else 'cool'
            if mode not in state.attributes.get('hvac_modes',[]):
                raise ValueError(f'Modalità {mode} non supportata da {entity_id}')
            # Set the temperature before switching HVAC, then hand the device
            # to the override. No retries of potentially unsafe writes.
            if not await self.call(entity_id,'set_temperature',temperature=temp):
                raise ValueError('Impossibile impostare la temperatura')
            if not await self.call(entity_id,'set_hvac_mode',hvac_mode=mode):
                raise ValueError('Accensione manuale non confermata')
            self.manual[entity_id]={
                'started_at':now.isoformat(),
                'expires_at':(now+timedelta(minutes=minutes)).isoformat() if minutes else None,
                'temperature':temp,'hvac_mode':mode
            }
            await self.manual_store.async_save(self.manual)
            self.publish_manual()

    async def manual_stop(self,entity_id):
        async with self.lock:
            if entity_id not in self.manual:
                return
            self.manual.pop(entity_id)
            await self.manual_store.async_save(self.manual)
            self.publish_manual()
            # Resume the normal schedule on the next 30s cycle.

    def publish_manual(self):
        # Exposed separately from the summary so the Card can obtain fresh
        # override state as soon as a service command succeeds.
        self.h.states.async_set(
            f'sensor.ariabox_scheduler_{self.entry.entry_id}_manuale',
            str(len(self.manual)),
            {'friendly_name':'Ariabox Scheduler forzature manuali',
             'forzature':dict(self.manual)}
        )

    def temperature(self,e):
        try:
            v=float(self.state(e).attributes['current_temperature'])
            return v if math.isfinite(v) else None
        except (AttributeError,KeyError,TypeError,ValueError):return None
    async def upcoming(self,calendar,now):
        stamp=now.timestamp()
        if stamp-self.event_checked.get(calendar,0)>=60:
            self.event_checked[calendar]=stamp
            try:
                result=await self.h.services.async_call('calendar','get_events',{'entity_id':calendar,'start_date_time':now.isoformat(),'end_date_time':(now+timedelta(days=14)).isoformat()},blocking=True,return_response=True)
                self.events[calendar]=result.get(calendar,{}).get('events',[])
            except Exception:
                self.events[calendar]=[]
                _LOG.warning('Calendario %s: lettura eventi fallita',calendar)
        starts=[]
        for event in self.events.get(calendar,[]):
            try:
                raw=event['start']
                if len(raw)==10:raw+='T00:00:00'
                start=dt_util.parse_datetime(raw)
                if start is None:continue
                if start.tzinfo is None:start=start.replace(tzinfo=now.tzinfo)
                if start>now:starts.append(start)
            except (KeyError,TypeError,ValueError):continue
        return min(starts,default=None)
    def winter_model(self,key,now,target,outdoor,days):
        """Recompute on new measurements or a change in conditions, not every tick."""
        samples=self.history.get(key,[])
        signature=(len(samples),samples[-1][0] if samples else None,target,
                   round(outdoor,1) if outdoor is not None else None,days,int(now.timestamp()//300))
        previous=self.winter_models.get(key)
        if previous is None or previous[0]!=signature:
            self.winter_models[key]=(signature,learn_winter(samples,now.timestamp(),target,outdoor,days))
        return self.winter_models[key][1]

    def idle_minutes(self,calendar,now,next_start,active):
        """Cooling starts after the current shift, never during working hours."""
        stamp=now.timestamp()
        if active:
            ends=[]
            for event in self.events.get(calendar,[]):
                try:
                    start=dt_util.parse_datetime(event['start'])
                    end=dt_util.parse_datetime(event['end'])
                    if start is None or end is None:continue
                    if start.tzinfo is None:start=start.replace(tzinfo=now.tzinfo)
                    if end.tzinfo is None:end=end.replace(tzinfo=now.tzinfo)
                    if start.timestamp()<=stamp<end.timestamp():ends.append(end.timestamp())
                except (KeyError,TypeError,ValueError):
                    continue
            if not ends:
                return None
            stamp=max(ends)
        return max(0,(next_start.timestamp()-stamp)/60)

    def learned_rate(self,key,mode,outdoor,now):
        """Return the weighted rate in °C/min and number of usable intervals."""
        rates=[]
        samples=self.history.get(key,[])
        for a,b in zip(samples,samples[1:]):
            minutes=(b[0]-a[0])/60
            if not 3<=minutes<=12 or a[2]!=mode or b[2]!=mode:continue
            rate=(b[1]-a[1])*(1 if mode=='heat' else -1)/minutes
            if not .003<=rate<=.5:continue
            age=max(0,(now.timestamp()-b[0])/86400)
            weight=1/(1+age)
            if outdoor is not None and a[3] is not None:weight/=1+abs(outdoor-a[3])/5
            rates.append((rate,weight))
        if len(rates)<6:
            return None,len(rates)
        return sum(r*w for r,w in rates)/sum(w for r,w in rates),len(rates)

    @staticmethod
    def forecast(mode,temp,target,rate,options):
        """Estimate the next shift from current conditions, without commanding it."""
        gap=max(0,(target-temp) if mode=='heat' else (temp-target))
        if gap<=options.get('delta',.5):
            return 0,'Temperatura già entro la soglia di intervento'
        estimate=gap/rate if rate is not None else options.get('fallback_advance',120)
        limit=options.get('max_advance',360)
        total=estimate+options.get('advance_margin',20)
        if total<=0:
            return 0,'Anticipo iniziale e margine impostati a zero'
        source='Velocità appresa' if rate is not None else 'Anticipo iniziale in fase di apprendimento'
        return min(limit,total),source+(' (limite massimo)' if total>limit else '')

    def state(self,e):return self.h.states.get(e) if e else None
    def val(self,e):
        s=self.state(e);return s.state if s else None
    async def call(self,e,service,**kw):
        if self.entry.options.get('monitor_only',True) or not self.entry.options.get('enabled',False):return False
        try:
            await self.h.services.async_call('climate',service,{'entity_id':e,**kw},blocking=True)
            return True
        except Exception:
            _LOG.exception('Comando %s fallito per %s',service,e);return False
    async def tick(self,now):
        if self.stopped or self.lock.locked():return
        async with self.lock:
            try:await self.run()
            except Exception:_LOG.exception('Errore ciclo scheduler')
    async def run(self):
        import time
        o=self.entry.options;t=time.monotonic()
        disabled=not o.get('enabled',False) and not o.get('monitor_only',True)
        now=dt_util.now();date=(now.month,now.day);w=(int(o.get('winter_month',10)),int(o.get('winter_day',15)));s=(int(o.get('summer_month',4)),int(o.get('summer_day',15)))
        winter=(date>=w or date<s) if w>s else w<=date<s
        mode='heat' if winter else 'cool'
        closure=o.get('closure');block=o.get('block');holiday=o.get('holiday')
        closed=any(e and self.val(e)!='off' for e in (closure,holiday))
        hard_block=bool(block) and self.val(block)!='off'
        outdoor=None
        try:
            outdoor=float(self.val(o.get('outdoor','sensor.pdc_temperatura_esterna')))
            if not math.isfinite(outdoor):outdoor=None
        except (ValueError,TypeError):pass
        export=None
        if o.get('fv') and o.get('power'):
            try:
                export=float(self.val(o['power']))*(1 if o.get('export_positive',True) else -1)/(1 if o.get('power_kw') else 1000)
                if not math.isfinite(export):export=None
            except (TypeError,ValueError):pass
        groups=o.get('groups',{})
        # Expired reservations must release only their own climate entity,
        # not other devices in the same group.
        expired=[entity for entity,record in self.manual.items()
                 if record.get('expires_at') and
                 (stamp:=dt_util.parse_datetime(record['expires_at'])) is not None
                 and stamp<=now]
        if expired:
            for entity in expired:self.manual.pop(entity,None)
            self.manual_store.async_delay_save(lambda:self.manual,1)
        self.publish_manual()
        # Explicit per-climate vacation protection state: independent of the
        # Ariabox driver/model, and excluding individual manual overrides.
        # Use the same closure validation used by the control loop below.
        # Winter standby applies outside each group's working calendar
        # (nights/weekends), as well as during planned closures/holidays.
        # Missing calendar states must not silently authorize heating.
        maintenance_window = (
            o.get('enabled', False)
            and not o.get('monitor_only', True)
            and winter and not hard_block
            and all(not e or self.val(e) in ('on', 'off') for e in (closure, holiday))
        )
        # Publish one status per configured climate so the Card can diagnose
        # why a Legacy or Current unit does not show the standby indicator.
        maintenance_detail = {}
        for group_name, group in groups.items():
            for entity in group.get('units', []):
                if entity in self.manual:
                    reason = 'forzatura manuale'
                elif not o.get('enabled', False):
                    reason = 'scheduler disabilitato'
                elif o.get('monitor_only', True) or group.get('monitor_only', False):
                    reason = 'solo monitoraggio'
                elif not group.get('enabled', True):
                    reason = 'gruppo disabilitato'
                elif not group.get('vacation_protection', False):
                    reason = 'protezione vacanze disabilitata'
                elif not winter:
                    reason = 'fuori stagione invernale'
                elif hard_block:
                    reason = 'blocco energetico'
                elif not maintenance_window:
                    reason = 'calendario chiusure non valido'
                elif not closed and self.val(group.get('calendar')) not in ('on', 'off'):
                    reason = 'calendario di lavoro non disponibile'
                elif not closed and self.val(group.get('calendar')) == 'on':
                    reason = 'orario lavorativo'
                else:
                    reason = 'attivo'
                maintenance_detail[entity] = {
                    'gruppo': group_name, 'attivo': reason == 'attivo',
                    'motivo': reason,
                }
        def publish_summary():
            active_units = [
                entity for entity, item in maintenance_detail.items()
                if item['attivo']
            ]
            self.h.states.async_set(
                f'sensor.ariabox_scheduler_{self.entry.entry_id}_riepilogo',
                'disattivato' if disabled else 'monitoraggio' if o.get('monitor_only', True) else 'attivo',
                {'friendly_name': 'Ariabox Scheduler riepilogo', 'stagione': mode,
                 'temperatura_esterna': outdoor, 'surplus_kw': export,
                 'chiusura': closed, 'blocco': hard_block, 'gruppi': groups,
                 'learning_days': o.get('learning_days', 10),
                 'monitoraggio_generale': bool(o.get('monitor_only', True)),
                 'mantenimento_unita': active_units,
                 'mantenimento_dettaglio': maintenance_detail}
            )
        publish_summary()
        if disabled:return
        for key,g in sorted(groups.items(),key=lambda item:item[1].get('priority',1)):
            # An individual override is fully excluded from automatic
            # switching, setpoint protection, and group running decisions.
            units=[unit for unit in g['units'] if unit not in self.manual]
            if not units:continue
            states=[self.state(e) for e in units]
            valid=[v for e in units if (v:=self.temperature(e)) is not None]
            ready=all(st and st.state not in ('unknown','unavailable') for st in states)
            running=any(st and st.state not in ('off','unknown','unavailable') for st in states)
            all_mode=ready and all(st.state==mode for st in states)
            avg=sum(valid)/len(valid) if valid else None
            if avg is not None and len(valid)==len(units) and t-self.last_sample.get(key,-1e9)>=300:
                self.last_sample[key]=t
                samples=self.history.setdefault(key,[])
                sample_mode=mode if all_mode else 'off' if not running else 'mixed'
                if winter and (not ready or len(units)!=len(g['units'])):
                    sample_mode='mixed'
                samples.append([now.timestamp(),avg,sample_mode,outdoor])
                cutoff=now.timestamp()-86400*o.get('learning_days',10)
                self.history[key]=[x for x in samples if x[0]>=cutoff]
                self.store.async_delay_save(lambda:self.history,10)
            if running:self.group_on.setdefault(key,t);self.group_off.pop(key,None)
            else:self.group_off.setdefault(key,t);self.group_on.pop(key,None)
            base=float((o if g.get('inherit',True) else g).get('winter' if winter else 'summer',20 if winter else 26))
            group_enabled=g.get('enabled',True)
            group_monitor=o.get('monitor_only',True) or g.get('monitor_only',False)
            active=group_enabled and self.val(g['calendar'])=='on'
            advance=False
            next_start=None
            minutes=None
            winter_attrs={}
            if winter:
                model=self.winter_model(key,now,base,outdoor,o.get('learning_days',10))
                rate=model.heat_per_hour/60 if model.heat_per_hour is not None else None
                intervals=model.intervals
                winter_attrs={'riscaldamenti_validi':model.warmups,
                              'raffreddamenti_validi':model.cooldowns,
                              'dispersione_appresa_ora':model.loss_per_hour}
            else:
                rate,intervals=self.learned_rate(key,mode,outdoor,now)
            adaptive=group_enabled and o.get('adaptive',True) and g.get('adaptive',True)
            if not group_enabled:
                reason='Gruppo disabilitato'
            elif self.val(g['calendar']) not in ('on','off'):
                reason='Calendario di lavoro non disponibile'
            else:
                next_start=await self.upcoming(g['calendar'],now)
                if not next_start:
                    reason='Nessun turno disponibile nei prossimi 14 giorni'
                elif hard_block:
                    minutes,reason=0,'Blocco energetico attivo o sensore non disponibile'
                elif closed:
                    minutes,reason=0,'Chiusura o festività attiva oppure calendario non disponibile'
                elif not adaptive:
                    minutes,reason=0,'Anticipo automatico disabilitato'
                elif avg is None:
                    reason='Temperatura ambiente non disponibile'
                else:
                    options={**o,**{k:g[k] for k in ('max_advance','fallback_advance','advance_margin') if k in g}}
                    if winter:
                        idle=self.idle_minutes(g['calendar'],now,next_start,active)
                        floor=None
                        if g.get('vacation_protection',False):
                            floor=g.get('vacation_temp',10)-g.get('vacation_hysteresis',1)
                        # During work the target is maintained until closing.
                        # If cooling cannot be estimated, keep the measured temperature.
                        anchor=avg
                        if active and idle and model.loss_per_hour and outdoor is not None and outdoor<base:
                            anchor=max(avg,base)
                        minutes,reason,start_temp,projected=plan_winter(
                            model,anchor,base,outdoor,options,idle,floor)
                        if active and idle is not None and minutes>idle:
                            minutes=idle
                            reason='Intervallo fra turni insufficiente'
                        winter_attrs.update({
                            'temperatura_avvio_stimata':round(start_temp,2),
                            'dispersione_applicata':projected,
                            'pausa_prevista_minuti':round(idle,1) if idle is not None else None,
                        })
                    else:
                        minutes,reason=self.forecast(mode,avg,base,rate,options)
                    # During work this is only a forecast for the following shift.
                    # Never latch preheat or record a simulated start from that estimate.
                    if not active:
                        if winter:
                            # Never latch from projected cooling alone. Recheck the
                            # actual gap, then retain this shift's original decision.
                            remaining=(next_start.timestamp()-now.timestamp())/60
                            latched=self.preheat.get(key)==next_start.isoformat()
                            advance=latched or (base-avg>o.get('delta',.5) and remaining<=minutes)
                            if advance:
                                if not latched:self.winter_starts[key]=now.timestamp()
                                minutes=(next_start.timestamp()-self.winter_starts.get(key,now.timestamp()))/60
                                reason='Anticipo in corso'
                                winter_attrs['temperatura_avvio_stimata']=None
                        else:
                            advance=self.preheat.get(key)==next_start.isoformat() or (next_start-now).total_seconds()<=60*minutes
                        if advance:self.preheat[key]=next_start.isoformat()
            # Preheat takes precedence over night-time maintenance. A closure
            # continues to take precedence even during calendar working hours.
            if advance and not closed:
                for entity in g['units']:
                    detail = maintenance_detail.get(entity)
                    if detail and detail['attivo']:
                        detail['attivo'] = False
                        detail['motivo'] = 'anticipo automatico'
            if active or closed or hard_block or not adaptive or (winter and next_start and
                    self.preheat.get(key)!=next_start.isoformat()):
                self.preheat.pop(key,None)
                self.winter_starts.pop(key,None)
            from homeassistant.util import slugify
            predicted=(next_start-timedelta(minutes=minutes)) if next_start is not None and minutes is not None else None
            if winter and predicted is not None:
                # Subtract elapsed minutes across daylight-saving transitions.
                predicted=next_start.fromtimestamp(next_start.timestamp()-60*minutes,next_start.tzinfo)
            forecast_attrs={
                **winter_attrs,
                'anticipo_minuti':round(minutes,1) if minutes is not None else None,
                'motivo_anticipo':reason,
                'velocita_appresa_ora':round(rate*60,3) if rate is not None else None,
                'intervalli_validi':intervals,
            }
            self.h.states.async_set(
                f'sensor.ariabox_scheduler_{slugify(key)}_diagnostica',
                'disabilitato' if not group_enabled else 'lavoro' if active else 'anticipo' if advance else 'attesa',
                {**forecast_attrs,'friendly_name':f'Ariabox {key} diagnostica','gruppo':key,
                 'temperatura_media':avg,'temperatura_obiettivo':base,
                 'prossima_accensione':predicted.isoformat() if predicted else None,
                 'prossimo_turno':next_start.isoformat() if next_start else None,
                 'campioni':len(self.history.get(key,[])),'offset_fv':self.offset.get(key,0),
                 'disponibile':ready,'calendario':g['calendar'],'unita':units,
                 'protezione_abilitata':g.get('vacation_protection',False),'gruppo_abilitato':group_enabled,
                 'solo_monitoraggio':group_monitor,'anticipo_automatico':bool(adaptive),
                 'mantenimento_setpoint':bool(not group_monitor and o.get('enabled',False) and o.get('lock',True) and (active or advance) and not closed and not hard_block)}
            )
            if not group_enabled:
                # Disabling a group removes all automation authority over its
                # climates. Preserve their current state, including manually
                # commanded ON; keep telemetry/diagnostics above available.
                self.offset.pop(key,None)
                continue
            if group_monitor:
                from homeassistant.util import slugify
                entity_id=f'sensor.ariabox_scheduler_{slugify(key)}_prossima_accensione'
                self.h.states.async_set(entity_id,predicted.isoformat() if predicted else 'unknown',{**forecast_attrs,'friendly_name':f'Ariabox {key} prossima accensione','device_class':'timestamp','temperatura_media':avg,'temperatura_esterna':outdoor,'temperatura_obiettivo':base,'inizio_lavoro':next_start.isoformat() if next_start else None,'campioni':len(self.history.get(key,[])),'modalita':'simulazione','chiusura':closed})
                records=self.sim_history.setdefault(key,[])
                if advance and next_start and minutes is not None and ready and len(valid)==len(units) and not any(r['inizio_lavoro']==next_start.isoformat() for r in records):
                    records.append({'accensione_simulata':now.isoformat(),'inizio_lavoro':next_start.isoformat(),'anticipo_minuti':round((next_start-now).total_seconds()/60,1),'temperatura_media':avg,'temperatura_esterna':outdoor,'temperatura_obiettivo':base})
                    del records[:-90]
                    self.sim_store.async_delay_save(lambda:self.sim_history,5)
                last=records[-1] if records else {}
                self.h.states.async_set(f'sensor.ariabox_scheduler_{slugify(key)}_ultima_accensione_simulata',last.get('accensione_simulata','unknown'),{'friendly_name':f'Ariabox {key} ultima accensione simulata','device_class':'timestamp',**last,'storico':records[-30:]})
                continue
            # The same winter maintenance threshold is used during night and
            # weekend off-hours and during closures/holidays. It must not
            # interfere with scheduled work or adaptive preheating.
            protection = (
                maintenance_window
                and group_enabled and not group_monitor
                and g.get('vacation_protection', False)
                and (closed or (self.val(g['calendar']) == 'off' and not advance))
            )
            want=False;target=base
            if protection:
                # Working target is the lowest generally supported value; each
                # individual unit is clamped to its reported climate min_temp.
                target=16
                if valid:
                    low=min(valid);hold=g.get('vacation_temp',10);h=g.get('vacation_hysteresis',1)
                    want=(low<hold+h if running else low<=hold-h)
                    if running and t-self.group_on.get(key,t)<o.get('min_on',900):want=True
            elif not closed and not hard_block and (active or advance):
                want=running or (avg is not None and (avg<=base-o.get('delta',.5) if winter else avg>=base+o.get('delta',.5)))
                if advance:want=True
                offset=self.offset.get(key,0)
                if not g.get('eco',True) or export is None:offset=0
                elif export>=o.get('reserve',5)+o.get('surplus_step',10):
                    since=self.mismatch.setdefault(('surplus',key),t)
                    if t-since>=300 and t-self.mismatch.get(('eco',key),-1e9)>=600:
                        offset=min(o.get('max_offset',2),offset+.5);self.mismatch[('eco',key)]=t
                else:
                    self.mismatch.pop(('surplus',key),None)
                    if export<0:
                        since=self.mismatch.setdefault(('import',key),t)
                        if t-since>=120 and t-self.mismatch.get(('eco',key),-1e9)>=60:
                            offset=max(0,offset-.5);self.mismatch[('eco',key)]=t
                if export is None or export>=0:self.mismatch.pop(('import',key),None)
                self.offset[key]=offset
                target=base+(offset if winter else -offset)
            else:self.offset.pop(key,None)
            # Keep the scheduled setpoint even if a unit is currently OFF.
            # Protection applies on regular working days as well as holidays;
            # never issue climate commands during monitor-only/closed/blocked
            # periods (monitor-only already exits above).
            if ready and len(valid)==len(units) and (active or advance) and not closed and not hard_block and o.get('lock',True):
                commands=[]
                for e,st in zip(units,states):
                    a=st.attributes
                    value=max(16,float(a.get('min_temp',17)),min(float(a.get('max_temp',30)),target))
                    actual=a.get('temperature')
                    if actual is None or abs(float(actual)-value)>.05:
                        commands.append(self.call(e,'set_temperature',temperature=value))
                if commands and not all(await asyncio.gather(*commands)):
                    _LOG.warning('Gruppo %s: mantenimento setpoint fallito',key)
            if not want:
                for e,st in zip(units,states):
                    if st and st.state not in ('off','unknown','unavailable'):await self.call(e,'set_hvac_mode',hvac_mode='off')
                continue
            if not ready or len(valid)!=len(units):
                _LOG.warning('Gruppo %s: sensori o macchine non disponibili',key)
                continue
            if not running and t-self.group_off.get(key,t)<o.get('min_off',600):continue
            if any(st.state not in ('off',mode) for st in states):
                for e,st in zip(units,states):
                    if st.state!='off':await self.call(e,'set_hvac_mode',hvac_mode='off')
                continue
            if any(mode not in st.attributes.get('hvac_modes',[]) for st in states):continue
            commands=[]
            for e,st in zip(units,states):
                a=st.attributes
                value=max(16,float(a.get('min_temp',17)),min(float(a.get('max_temp',30)),target))
                actual=a.get('temperature')
                if st.state=='off' or protection or self.offset.get(key,0):
                    if actual is None or abs(float(actual)-value)>.05:commands.append(self.call(e,'set_temperature',temperature=value))
            if commands and not all(await asyncio.gather(*commands)):continue
            starts=[e for e,st in zip(units,states) if st.state=='off']
            delay=g.get('start_gap',0)
            if delay:
                for i,e in enumerate(starts):
                    if i:await asyncio.sleep(delay)
                    await self.call(e,'set_hvac_mode',hvac_mode=mode)
            else:await asyncio.gather(*(self.call(e,'set_hvac_mode',hvac_mode=mode) for e in starts))
        # Refresh the summary after adaptive-start decisions so the per-unit
        # Stby indicator cannot incorrectly remain active during preheating.
        publish_summary()
