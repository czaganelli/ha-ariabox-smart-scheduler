import asyncio
import time
from itertools import pairwise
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

from .winter import observations, estimate, plan as plan_winter

DOMAIN='ariabox_scheduler'
CARD_PATH='/ariabox_scheduler_card.js'
CARD_URL_KEY=f'{DOMAIN}_card_url'
MANUAL_DURATIONS=(0,60,120,240,480)
MANUAL_START_SCHEMA=vol.Schema({
    vol.Required('entity_id'):cv.entity_id,
    vol.Required('duration_minutes'):vol.In(MANUAL_DURATIONS),
    vol.Optional('from_standby',default=False):cv.boolean,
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
        await engine.manual_start(target,call.data['duration_minutes'],call.data['temperature'],
                                  from_standby=call.data.get('from_standby',False))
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


async def async_migrate_entry(hass, entry):
    """Retire only this entry's two obsolete data stores on upgrade."""
    if entry.version != 1:
        return False
    if entry.minor_version < 2:
        try:
            for suffix in ("learning", "simulation"):
                await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.{suffix}").async_remove()
        except OSError as exc:
            # Keep control available and retry cleanup on the next setup.
            _LOG.warning("Pulizia dello Scheduler incompleta, nuovo tentativo al prossimo avvio (%s)", exc)
        else:
            hass.config_entries.async_update_entry(entry, minor_version=2)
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
    engine.cancel_wakeup()
    async with engine.lock:
        await engine.unit_store.async_save(engine.unit_history)
        await engine.manual_store.async_save(engine.manual)
    if not hass.data.get(DOMAIN):
        hass.services.async_remove(DOMAIN,'manual_start')
        hass.services.async_remove(DOMAIN,'manual_stop')
        # Single config entry today; safe also if several entries are added.
        remove_extra_js_url(hass, hass.data[CARD_URL_KEY])
    return True


def winter_by_date(options, now):
    day=(now.month,now.day)
    start=(int(options.get('winter_month',10)),int(options.get('winter_day',15)))
    end=(int(options.get('summer_month',4)),int(options.get('summer_day',15)))
    return (day>=start or day<end) if start>end else start<=day<end


def indoor_mode(temp, low, high):
    """Apply the two working setpoints to one indoor reading only."""
    if temp is None or not low < high:
        return None
    if temp < low:
        return 'heat'
    if temp > high:
        return 'cool'
    return 'off'


class Engine:
    def __init__(self,hass,entry):
        self.h=hass;self.entry=entry;self.lock=asyncio.Lock();self.stopped=False
        self.last_start={};self.mismatch={};self.offset={}
        self.wakeup=None
        self.restore_since={}
        self.unit_store=Store(hass,1,f"{DOMAIN}.{entry.entry_id}.learning_units")
        self.unit_history={}
        self.standby_targets=set()
        self.last_unit_sample={}
        self.manual_store=Store(hass,1,f"{DOMAIN}.{entry.entry_id}.manual")
        self.manual={}
        self.unit_on={};self.unit_off={}
        self.events={};self.event_checked={};self.preheat={}
        self.winter_models={}
    async def load(self):
        self.unit_history=await self.unit_store.async_load() or {}
        saved=await self.manual_store.async_load() or {}
        self.manual={key:value for key,value in saved.items()
                     if isinstance(value,dict) and (value.get('expires_at') is None or
                     (dt_util.parse_datetime(value.get('expires_at')) is not None and
                     dt_util.parse_datetime(value['expires_at'])>dt_util.utcnow()))}
        self.publish_manual()
    def manual_group(self,entity_id):
        return next((g for g in self.entry.options.get('groups',{}).values()
                     if entity_id in g.get('units',[])),None)

    def manual_block_reason(self,entity_id,*,from_standby=False):
        """Check live state, including after a slow temperature write."""
        o=self.entry.options
        group=self.manual_group(entity_id)
        if group is None:
            return 'Ariabox non associata allo Scheduler'
        if (self.stopped or not o.get('enabled',False) or o.get('monitor_only',True)
                or group.get('monitor_only',False)):
            return 'Disattivare Solo monitoraggio e abilitare lo Scheduler'
        if o.get('block') and self.val(o['block'])!='off':
            return 'Comando non consentito: blocco energetico attivo o non disponibile'
        if self.val(entity_id) in (None,'unknown','unavailable'):
            return 'Ariabox non disponibile'
        calendars=[self.val(name) for name in (o.get('closure'),o.get('holiday')) if name]
        if any(value not in ('on','off') for value in calendars):
            return 'Calendario chiusure o festività non disponibile'
        if 'on' not in calendars:
            return None
        # A regular service call must never override a holiday automatically.
        if not from_standby:
            return 'Comando non consentito: chiusura o festività attiva'
        if (entity_id in self.manual or not group.get('enabled',True)
                or not group.get('vacation_protection',False)):
            return 'Forzatura in chiusura disponibile solo in Stby'
        if o.get('indoor_auto',False):
            thresholds=o if group.get('inherit',True) else group
            if indoor_mode(self.temperature(entity_id),float(thresholds.get('winter',20)),
                           float(thresholds.get('summer',26)))!='heat':
                return 'Stby non attivo per questa temperatura interna'
        elif not winter_by_date(o,dt_util.now()):
            return 'Stby non attivo in questa stagione'
        return None

    async def manual_start(self,entity_id,minutes,temperature,*,from_standby=False):
        async with self.lock:
            o=self.entry.options
            reason=self.manual_block_reason(entity_id,from_standby=from_standby)
            if reason:
                raise ValueError(reason)
            state=self.state(entity_id)
            temp=max(float(state.attributes.get('min_temp',10)),
                     min(float(state.attributes.get('max_temp',35)),float(temperature)))
            now=dt_util.now()
            mode='heat' if winter_by_date(o,now) else 'cool'
            if mode not in state.attributes.get('hvac_modes',[]):
                raise ValueError(f'Modalità {mode} non supportata da {entity_id}')
            # Set the temperature before switching HVAC, then hand the device
            # to the override. No retries of potentially unsafe writes.
            if not await self.call(entity_id,'set_temperature',temperature=temp):
                raise ValueError('Impossibile impostare la temperatura')
            reason=self.manual_block_reason(entity_id,from_standby=from_standby)
            if reason:
                raise ValueError(reason)
            if not await self.call(entity_id,'set_hvac_mode',hvac_mode=mode):
                raise ValueError('Accensione manuale non confermata')
            self.preheat.pop(entity_id,None)
            self.restore_since.pop(entity_id,None)
            self.standby_targets.discard(entity_id)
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
    async def calendar_events(self,calendar,now):
        """Share a one-minute cache across groups. A failed read is not an empty calendar."""
        stamp=now.timestamp()
        if not 0<=stamp-self.event_checked.get(calendar,-1e9)<60:
            self.event_checked[calendar]=stamp
            try:
                result=await self.h.services.async_call('calendar','get_events',{
                    'entity_id':calendar,'start_date_time':now.isoformat(),
                    'end_date_time':(now+timedelta(days=14)).isoformat()},
                    blocking=True,return_response=True)
                rows=result[calendar]['events']
                if not isinstance(rows,list):
                    raise ValueError('Invalid event list')
                self.events[calendar]=rows
            except Exception:
                self.events[calendar]=None
                _LOG.warning('Calendario %s: lettura eventi fallita',calendar)
        return self.events[calendar]

    @staticmethod
    def calendar_time(raw,now):
        """HA all-day dates denote local midnight, including the exclusive end."""
        if not isinstance(raw,str):
            raise ValueError('Missing date')
        value=dt_util.parse_datetime(raw+'T00:00:00' if len(raw)==10 else raw)
        if value is None:
            raise ValueError('Invalid date')
        if value.tzinfo is None:
            value=value.replace(tzinfo=now.tzinfo)
        return value.astimezone(now.tzinfo)

    async def upcoming(self,calendar,now):
        """Find the first usable shift and the earliest allowed preheat time."""
        shifts=await self.calendar_events(calendar,now)
        if shifts is None:
            return None,None,0,'Lettura del calendario di lavoro fallita'
        exclusions=[]
        options=self.entry.options
        for source in dict.fromkeys((options.get('holiday'),options.get('closure'))):
            if not source:continue
            failure=f'Impossibile verificare festività e chiusure ({source})'
            if self.val(source) not in ('on','off'):
                return None,None,0,failure
            rows=await self.calendar_events(source,now)
            if rows is None:
                return None,None,0,failure
            try:
                for row in rows:
                    start=self.calendar_time(row['start'],now).timestamp()
                    end=self.calendar_time(row['end'],now).timestamp()
                    if end<=start:raise ValueError('Invalid interval')
                    exclusions.append((start,end))
            except (KeyError,TypeError,ValueError,OverflowError):
                return None,None,0,failure
        exclusions.sort()
        stamp=now.timestamp()
        until=(now+timedelta(days=14)).timestamp()
        candidates=[]
        skipped=0
        for event in shifts:
            try:
                start=self.calendar_time(event['start'],now).timestamp()
                end=self.calendar_time(event['end'],now).timestamp() if 'end' in event else None
            except (KeyError,TypeError,ValueError,OverflowError):
                continue
            if start>=until or (end is not None and end<=max(start,stamp)):continue
            # A shift may already be in progress on the work calendar while
            # its first usable minutes still lie after the current closure.
            if start<=stamp and end is None:continue
            allowed=max(start,stamp)
            boundary=None
            for left,right in exclusions:
                if left>allowed:break
                if right<=stamp:continue
                boundary=right if boundary is None else max(boundary,right)
                allowed=max(allowed,right)
            if (allowed>=until or (end is None and allowed!=start)
                    or (end is not None and allowed>=end)):
                skipped+=1
                continue
            if allowed>stamp:
                candidates.append((allowed,boundary))
        if not candidates:
            return None,None,skipped,None
        first,boundary=min(candidates,key=lambda pair:pair[0])
        return now.fromtimestamp(first,now.tzinfo),boundary,skipped,None

    def record_units(self,groups,now,clock,outdoor,days,closed=False,hard_block=False):
        """Record samples with their group's actual working-day marker."""
        changed=False
        local_day=now.date().isoformat()
        working_by_entity={
            entity: bool(group.get('enabled',True) and not closed and not hard_block
                         and self.val(group.get('calendar'))=='on')
            for group in groups.values() for entity in group.get('units',[])
        }
        for entity in working_by_entity:
            st=self.state(entity)
            temp=self.temperature(entity)
            working_day=local_day if working_by_entity[entity] else None
            if (entity in self.manual or temp is None or not st
                    or st.state in ('unknown','unavailable')):
                samples=self.unit_history.get(entity)
                if samples and samples[-1][2]!='mixed':
                    samples.append([now.timestamp(),None,'mixed',outdoor,working_day,local_day])
                    changed=True
                continue
            if clock-self.last_unit_sample.get(entity,-1e9)<300:
                continue
            self.last_unit_sample[entity]=clock
            samples=self.unit_history.setdefault(entity,[])
            samples.append([now.timestamp(),temp,st.state,outdoor,working_day,local_day])
            # Bound storage while retaining the latest configured number of
            # actual workdays. Calendar closures do not consume this window.
            workdays=sorted({row[4] for row in samples
                             if len(row)>4 and row[4]})
            if len(workdays)>days:
                earliest=workdays[-days]
                samples=[row for row in samples
                         if len(row)>5 and row[5]>=earliest]
            self.unit_history[entity]=samples
            changed=True
        if changed:
            self.unit_store.async_delay_save(lambda:self.unit_history,10)

    def winter_model(self,key,now,target,outdoor,days):
        """Recompute using the latest actual workdays, not calendar days."""
        history=self.unit_history.get(key,[])
        workdays=sorted({row[4] for row in history
                         if len(row)>4 and row[4]})
        if workdays:
            selected=set(workdays[-days:])
            earliest=min(selected)
            samples=[row for row in history
                     if len(row)>5 and row[5]>=earliest and
                     (row[4] in selected or row[4] is None)]
        else:
            # Do not train from pre-upgrade history: its work/maintenance
            # distinction is unknown.
            samples=[]
        stamp=now.timestamp()
        signature=(len(samples),samples[-1] if samples else None,target,days,int(stamp//300))
        weather=round(outdoor,1) if outdoor is not None else None
        previous=self.winter_models.get(key)
        if previous is None or previous[0]!=signature:
            runs=observations(samples,stamp,target,days)
        elif previous[2]==weather:
            return previous[3]
        else:
            runs=previous[1]
        model=estimate(runs,stamp,outdoor)
        self.winter_models[key]=(signature,runs,weather,model)
        return model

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
        samples=self.unit_history.get(key,[])
        for a,b in pairwise(samples):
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

    def unit_forecast(self, entity, temp, now, next_start, active, idle, mode, base,
                      outdoor, options, floor, skip, group_key, monitor, boundary=None, preview=False):
        """One forecast and start decision per entity, isolated from the group mean."""
        winter=mode=='heat'
        attrs={'temperatura':temp,'campioni':len(self.unit_history.get(entity,[]))}
        if winter:
            days=options.get('learning_days',10)
            model=self.winter_model(entity,now,base,outdoor,days)
            has_heat=model.heat_per_hour is not None
            has_loss=model.loss_per_hour is not None
            drop=None
            if has_loss and temp is not None and outdoor is not None:
                drop=max(0,temp-outdoor)*(1-math.exp(-model.loss_per_hour))
            attrs.update(fonte_riscaldamento='Individuale' if has_heat else 'Riserva',
                         fonte_dispersione='Individuale' if has_loss else 'Non disponibile',
                         calo_stimato_un_ora=round(drop,3) if drop is not None else None)
            rate=model.heat_per_hour/60 if has_heat else None
            intervals=model.intervals
            attrs.update(riscaldamenti_validi=model.warmups,raffreddamenti_validi=model.cooldowns,
                         riscaldamenti_parziali=model.partial_warmups,
                         velocita_riscaldamento_parziale_ora=round(model.partial_rate,3) if model.partial_rate is not None else None,
                         tipo_stima_riscaldamento='completa' if model.warmups >= 3 else 'parziale' if model.partial_warmups >= 3 and model.partial_rate is not None else 'riserva',
                         riscaldamenti_esaminati=model.warmups_examined,
                         riscaldamenti_scartati=sum(model.warmups_rejected.values()),
                         motivi_scarto_riscaldamento=dict(model.warmups_rejected),
                         ultime_salita_scartate=[{
                             'timestamp':item['timestamp'],
                             'motivo':item['reason'],
                             **{key:value for key,value in item.items()
                                if key not in ('timestamp','reason')}
                         } for item in model.rejected_recent],
                         dispersione_appresa_ora=model.loss_per_hour,
                         pausa_prevista_minuti=round(idle,1) if idle is not None else None)
        elif mode=='cool':
            rate,intervals=self.learned_rate(entity,mode,outdoor,now)
        else:
            rate,intervals=None,0
        minutes=None
        reason=skip
        advance=False
        if entity in self.manual:
            reason='Forzatura manuale'
        elif self.val(entity) in (None,'unknown','unavailable'):
            reason='Unità non disponibile'
        elif temp is None:
            reason='Temperatura ambiente non disponibile'
        elif mode=='off':
            reason='Zona neutra'
        elif mode is None:
            reason='Soglie non valide'
        elif not reason:
            if winter:
                anchor=temp
                if active and idle and model.loss_per_hour and outdoor is not None and outdoor<base:
                    anchor=max(temp,base)
                minutes,reason,start_temp,projected=plan_winter(
                    model,anchor,base,outdoor,options,idle,floor)
                attrs.update(temperatura_avvio_stimata=round(start_temp,2),
                             dispersione_applicata=projected)
            else:
                minutes,reason=self.forecast(mode,temp,base,rate,options)
            if active and idle is not None and minutes>idle:
                minutes=idle
                reason='Intervallo fra turni insufficiente'
            # No preheat across a closure, even when it begins later today.
            if boundary is not None:
                window=(next_start.timestamp()-boundary)/60
                if minutes>window:
                    minutes=window
                    reason='Anticipo limitato da festività o chiusura'
                    if winter and projected:
                        _,_,start_temp,_=plan_winter(model,anchor,base,outdoor,
                            {**options,'max_advance':window},idle,floor)
                        attrs['temperatura_avvio_stimata']=round(start_temp,2)
            if not active and not preview:
                token=(group_key,mode,next_start.timestamp(),monitor)
                previous=self.preheat.get(entity)
                latched=(previous is not None and previous[0]==token and
                         (boundary is None or previous[1]>=boundary))
                remaining=(next_start.timestamp()-now.timestamp())/60
                gap=(base-temp) if winter else (temp-base)
                if latched or (gap>options.get('delta',.5) and 0<remaining<=minutes):
                    if not latched:
                        self.preheat[entity]=(token,now.timestamp())
                    minutes=(next_start.timestamp()-self.preheat[entity][1])/60
                    reason='Anticipo simulato' if monitor else 'Anticipo in corso'
                    advance=True
                    attrs['temperatura_avvio_stimata']=None
        if not advance and not preview:
            self.preheat.pop(entity,None)
        predicted=None
        if next_start and minutes is not None:
            predicted=next_start.fromtimestamp(next_start.timestamp()-60*minutes,next_start.tzinfo)
        advance_source = ('Riserva' if winter and rate is None and minutes is not None and minutes > 0
                         else 'Appreso' if winter and rate is not None and minutes is not None and minutes > 0
                         else 'Stima' if not winter and rate is not None and minutes is not None and minutes > 0
                         else 'Nessuno')
        attrs.update(anticipo_minuti=round(minutes,1) if minutes is not None else None,
                     motivo_anticipo=reason,anticipo_in_corso=advance,
                     prossima_accensione=predicted.isoformat() if predicted else None,
                     velocita_appresa_ora=round(rate*60,3) if rate is not None else None,
                     intervalli_validi=intervals,fonte_anticipo=advance_source,
                     anticipo_riserva_minuti=round(minutes,1) if advance_source == 'Riserva' else None)
        return attrs

    def publish_forecast(self, key, slug, diagnostic, outdoor, closed):
        """Show the current prediction in monitor-only mode."""
        self.h.states.async_set(f'sensor.ariabox_scheduler_{slug}_prossima_accensione',
            diagnostic['prossima_accensione'] or 'unknown',
            {**diagnostic,'friendly_name':f'Ariabox {key} prossima accensione',
             'device_class':'timestamp','inizio_lavoro':diagnostic['prossimo_turno'],
             'temperatura_esterna':outdoor,'modalita':'simulazione','chiusura':closed})

    def state(self,e):return self.h.states.get(e) if e else None
    def val(self,e):
        s=self.state(e);return s.state if s else None
    async def call(self,e,service,**kw):
        if self.stopped or self.entry.options.get('monitor_only',True) or not self.entry.options.get('enabled',False):return False
        try:
            await self.h.services.async_call('climate',service,{'entity_id':e,**kw},blocking=True)
            return True
        except Exception:
            _LOG.exception('Comando %s fallito per %s',service,e);return False
    def cancel_wakeup(self):
        if self.wakeup is not None:
            self.wakeup.cancel()
            self.wakeup=None

    def schedule_wakeup(self,seconds):
        """One timer for the next eligible start. Never queue a climate command."""
        if self.stopped:return
        loop=asyncio.get_running_loop()
        when=loop.time()+seconds
        if self.wakeup is not None and self.wakeup.when()<=when:
            return
        self.cancel_wakeup()
        def wake():
            self.wakeup=None
            if self.stopped:return
            if self.lock.locked():
                self.schedule_wakeup(1)
            else:
                self.h.async_create_task(self.tick(None))
        self.wakeup=loop.call_at(when,wake)

    async def tick(self,now):
        if self.stopped or self.lock.locked():return
        async with self.lock:
            try:await self.run()
            except Exception:_LOG.exception('Errore ciclo scheduler')
    async def run(self):
        self.cancel_wakeup()
        o=self.entry.options;t=time.monotonic()
        # A continuous mismatch must be observed in successive managed cycles.
        previous_restore,self.restore_since=self.restore_since,{}
        disabled=not o.get('enabled',False) and not o.get('monitor_only',True)
        now=dt_util.now()
        winter=winter_by_date(o,now)
        indoor=o.get('indoor_auto',False)
        season='auto' if indoor else ('heat' if winter else 'cool')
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
            and (indoor or winter) and not hard_block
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
                elif not indoor and not winter:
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
            if closed:
                for entity,item in maintenance_detail.items():
                    if item['attivo'] and not self.manual_block_reason(entity,from_standby=True):
                        item['avvio_manuale_in_chiusura']=True
            active_units = [
                entity for entity, item in maintenance_detail.items()
                if item['attivo']
            ]
            self.h.states.async_set(
                f'sensor.ariabox_scheduler_{self.entry.entry_id}_riepilogo',
                'disattivato' if disabled else 'monitoraggio' if o.get('monitor_only', True) else 'attivo',
                {'friendly_name': 'Ariabox Scheduler riepilogo', 'stagione': season,
                 'temperatura_esterna': outdoor, 'surplus_kw': export,
                 'chiusura': closed, 'blocco': hard_block, 'gruppi': groups,
                 'learning_days': o.get('learning_days', 10),
                 'monitoraggio_generale': bool(o.get('monitor_only', True)),
                 'mantenimento_unita': active_units,
                 'mantenimento_dettaglio': maintenance_detail}
            )
        if disabled:
            self.preheat.clear()
            publish_summary()
            return
        from homeassistant.util import slugify
        for key,g in sorted(groups.items(),key=lambda item:item[1].get('priority',1)):
            units=[e for e in g['units'] if e not in self.manual]
            available=[e for e in units if self.val(e) not in (None,'unknown','unavailable')]
            temps={e:self.temperature(e) for e in available}
            valid=[v for v in temps.values() if v is not None]
            avg=sum(valid)/len(valid) if valid else None
            for entity in available:
                if self.val(entity)=='off':
                    self.unit_off.setdefault(entity,t)
                    self.unit_on.pop(entity,None)
                else:
                    self.unit_on.setdefault(entity,t)
                    self.unit_off.pop(entity,None)
            thresholds=o if g.get('inherit',True) else g
            low=float(thresholds.get('winter',20))
            high=float(thresholds.get('summer',26))
            base=None if indoor else (low if winter else high)
            group_enabled=g.get('enabled',True)
            monitor=o.get('monitor_only',True) or g.get('monitor_only',False)
            calendar=self.val(g['calendar'])
            active=group_enabled and calendar=='on' and not closed
            working=active and not hard_block
            adaptive=group_enabled and o.get('adaptive',True) and g.get('adaptive',True)
            next_start=boundary=calendar_error=None
            skipped=0
            skip=None
            if not group_enabled:
                skip='Gruppo disabilitato'
            elif calendar not in ('on','off'):
                skip='Calendario di lavoro non disponibile'
            else:
                next_start,boundary,skipped,calendar_error=await self.upcoming(g['calendar'],now)
                if calendar_error:
                    skip=calendar_error
                elif not next_start:
                    skip='Nessun turno disponibile nei prossimi 14 giorni'
                elif hard_block:
                    skip='Blocco energetico attivo o sensore non disponibile'
                elif closed:
                    skip='Chiusura o festività attiva oppure calendario non disponibile'
                elif not adaptive:
                    skip='Anticipo automatico disabilitato'
            # Learn only while a scheduled shift is actually in progress or a future shift exists.
            # With no current/future calendar start, leave the persisted learning history untouched.
            if group_enabled and ((calendar == 'on' and not closed) or next_start is not None):
                self.record_units({key:g},now,t,outdoor,o.get('learning_days',10),
                                  closed=closed,hard_block=hard_block)
            idle=self.idle_minutes(g['calendar'],now,next_start,active) if next_start else None
            floor=(g.get('vacation_temp',10)-g.get('vacation_hysteresis',1)
                   if g.get('vacation_protection',False) else None)
            options={**o,**{k:g[k] for k in ('max_advance','fallback_advance','advance_margin') if k in g}}
            prior_starts={e:self.preheat.get(e) for e in g['units']}
            standby_window={e for e in g['units'] if maintenance_detail[e]['attivo']}
            plans={}
            for e in g['units']:
                temp=temps.get(e)
                mode=indoor_mode(temp,low,high) if indoor else season
                target={'heat':low,'cool':high}.get(mode)
                plan=self.unit_forecast(e,temp,now,next_start,active,idle,mode,
                                        target,outdoor,options,floor,skip,key,monitor,boundary)
                plan.update(modalita_richiesta=mode,temperatura_obiettivo=target)
                # Closure blocks commands, not estimates for the next allowed shift.
                if closed and next_start and adaptive and not hard_block and not calendar_error:
                    preview=self.unit_forecast(e,temp,now,next_start,False,idle,mode,
                                               target,outdoor,options,floor,None,key,monitor,
                                               boundary,preview=True)
                    plan['anteprima_prossima_accensione']=preview.get('prossima_accensione')
                    plan['anteprima_anticipo_minuti']=preview.get('anticipo_minuti')
                    plan['anteprima_motivo']=preview.get('motivo_anticipo')
                plans[e]=plan
                detail=maintenance_detail[e]
                detail['modalita_richiesta']=mode
                if detail['attivo'] and mode!='heat':
                    detail.update(attivo=False,motivo=plan['motivo_anticipo'] if mode is None
                                  else 'zona neutra' if mode=='off' else 'richiesta di raffrescamento')
            due={e for e,p in plans.items() if p['anticipo_in_corso']}
            for entity,item in plans.items():
                detail=maintenance_detail[entity]
                if entity in self.manual:
                    phase='manuale'
                elif not group_enabled or monitor or entity not in available:
                    phase='non_gestito'
                elif entity in due:
                    phase='anticipo'
                    detail.update(attivo=False,motivo='anticipo automatico')
                elif item['modalita_richiesta'] is None:
                    phase='non_gestito'
                elif working:
                    phase='neutra' if item['modalita_richiesta']=='off' and self.val(entity)=='off' else 'normale'
                elif detail['attivo']:
                    phase='stby'
                else:
                    phase='attesa'
                detail['fase']=item['fase']=phase

            in_demand={e for e in available if plans[e]['modalita_richiesta'] in ('heat','cool')}
            work_allowed=working and (not indoor or bool(in_demand))
            # Compatibility only: the earliest estimate is never a group command.
            first=max((e for e,p in plans.items() if p['anticipo_minuti'] is not None),
                      key=lambda e:plans[e]['anticipo_minuti'],default=None)
            main=plans.get(first,{})
            diagnostic={
                'gruppo':key,'temperatura_media':avg,'temperatura_obiettivo':base,
                'soglia_inverno':low,'soglia_estate':high,
                'prossimo_turno':next_start.isoformat() if next_start else None,
                'turni_esclusi':skipped,'errore_calendario':calendar_error,
                'anticipi_unita':plans,'prima_unita':first,
                'prossima_accensione':main.get('prossima_accensione'),
                'anticipo_minuti':main.get('anticipo_minuti'),
                'motivo_anticipo':main.get('motivo_anticipo') or skip or (
                    'Zona neutra' if indoor and available and all(plans[e]['modalita_richiesta']=='off'
                    for e in available) else 'Nessuna unità disponibile'),
                'offset_fv':self.offset.get(key,0),'disponibile':bool(units) and len(valid)==len(units),
                'calendario':g['calendar'],'unita':units,
                'protezione_abilitata':g.get('vacation_protection',False),'gruppo_abilitato':group_enabled,
                'solo_monitoraggio':monitor,'anticipo_automatico':bool(adaptive),
                'mantenimento_setpoint':bool(not monitor and o.get('enabled',False)
                                            and o.get('lock',True) and (work_allowed or due))}
            if len(plans)==1:
                diagnostic.update(next(iter(plans.values())))
            slug=slugify(key)
            self.h.states.async_set(f'sensor.ariabox_scheduler_{slug}_diagnostica',
                'disabilitato' if not group_enabled else 'lavoro' if active else 'anticipo' if due else 'attesa',
                {**diagnostic,'friendly_name':f'Ariabox {key} diagnostica'})
            if not group_enabled:
                self.offset.pop(key,None)
                continue
            if monitor:
                self.publish_forecast(key,slug,diagnostic,outdoor,closed)
                continue

            # The PV correction changes the target, never the choice of season.
            offset=0
            if work_allowed or due:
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
            else:
                self.offset.pop(key,None)
            group_demand=not indoor and working and (any(self.val(e)!='off' for e in available) or
                (avg is not None and (avg<=base-o.get('delta',.5) if winter else avg>=base+o.get('delta',.5))))
            # Every unit uses the group's shared standby threshold but its
            # own measured temperature and running state. One cold Ariabox
            # must never turn on its warmer neighbours.
            standby={e for e in available if plans[e]['fase']=='stby' and temps[e] is not None}
            hold=float(g.get('vacation_temp',10))
            h=float(g.get('vacation_hysteresis',1))

            starts=[]
            for e in available:
                st=self.state(e)
                if st is None or st.state in ('unknown','unavailable'):
                    continue
                running=st.state!='off'
                protection=e in standby
                advance=e in due
                mode=plans[e]['modalita_richiesta']
                work_demand=(working and e in in_demand) if indoor else group_demand
                if (temps[e] is None or mode is None) and not hard_block and (
                        working or e in standby_window):
                    maintenance_detail[e]['fase']='non_gestito'
                    continue
                # Hysteresis is per climate: start <= (hold-h); keep running
                # below (hold+h), subject to the existing minimum ON time.
                keep=(temps[e]<hold+h if running else temps[e]<=hold-h) if protection else False
                keep_working=working and indoor and running and mode=='off'
                want=advance or work_demand or keep_working or (protection and
                     (keep or (running and t-self.unit_on[e]<o.get('min_on',900))))
                if running and (not want or (mode in ('heat','cool') and st.state!=mode)):
                    ok=await self.call(e,'set_hvac_mode',hvac_mode='off')
                    if ok:self.standby_targets.discard(e)
                    maintenance_detail[e]['fase']='arresto' if ok else 'errore'
                    continue
                if protection and want:
                    maintenance_detail[e]['fase']='mantenimento'
                can_start=want and not running and t-self.unit_off[e]>=o.get('min_off',600)
                if mode not in ('heat','cool'):
                    continue
                lock=(working or advance) and o.get('lock',True)
                if not (running or can_start or (working and lock)):
                    continue
                a=st.attributes
                if mode not in a.get('hvac_modes',[]):
                    continue
                target=16 if protection else plans[e]['temperatura_obiettivo']+(
                    offset if mode=='heat' else -offset)
                value=max(16,float(a.get('min_temp',17)),min(float(a.get('max_temp',30)),target))
                actual=a.get('temperature')
                # Transition away from the reduced target even with setpoint lock off.
                if not running or protection or self.offset.get(key,0) or lock or e in self.standby_targets:
                    if actual is None or abs(float(actual)-value)>.05:
                        # Initial starts, Stby transitions and PV corrections are immediate.
                        if (lock and not can_start and not protection and actual is not None
                                and not (advance and prior_starts[e]!=self.preheat.get(e))
                                and e not in self.standby_targets and not self.offset.get(key,0)):
                            previous=previous_restore.get(e)
                            since=previous[1] if previous and previous[0]==value else t
                            if t-since<o.get('lock_delay',30):
                                self.restore_since[e]=(value,since)
                                continue
                        if not await self.call(e,'set_temperature',temperature=value):
                            maintenance_detail[e]['fase']='errore'
                            continue
                if protection:self.standby_targets.add(e)
                else:self.standby_targets.discard(e)
                if can_start:
                    starts.append((e,mode,protection))
            delay=g.get('start_gap',0)
            for e,mode,protection in starts:
                if delay and key in self.last_start:
                    wait=delay-(time.monotonic()-self.last_start[key])
                    if wait>0:
                        # Recompute demand, manual overrides and interlocks at the deadline.
                        self.schedule_wakeup(wait)
                        break
                if self.stopped or self.entry.options!=o:
                    return
                now_closed=any(name and self.val(name)!='off' for name in (closure,holiday))
                if (e in self.manual or self.val(e)!='off' or self.temperature(e) is None
                        or (block and self.val(block)!='off')
                        or self.val(g['calendar'])!=calendar or now_closed!=closed):
                    continue
                if indoor:
                    current=self.temperature(e)
                    current_mode=indoor_mode(current,low,high)
                    neutral_work=working and current_mode=='off' and mode==('heat' if winter else 'cool')
                    if (current_mode!=mode and not neutral_work) or (protection and current>hold-h):
                        continue
                if await self.call(e,'set_hvac_mode',hvac_mode=mode):
                    self.last_start[key]=time.monotonic()
                else:
                    maintenance_detail[e]['fase']='errore'
        publish_summary()
