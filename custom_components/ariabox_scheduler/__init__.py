import asyncio
import logging
import math
from datetime import timedelta
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util
DOMAIN='ariabox_scheduler'
_LOG=logging.getLogger(__name__)
async def async_setup_entry(hass,entry):
    engine=Engine(hass,entry)
    hass.data.setdefault(DOMAIN,{})[entry.entry_id]=engine
    entry.async_on_unload(async_track_time_interval(hass,engine.tick,timedelta(seconds=30)))
    entry.async_on_unload(entry.add_update_listener(reload))
    return True
async def reload(hass,entry):
    # Keep runtime timers across configuration changes.
    return None
async def async_unload_entry(hass,entry):
    engine=hass.data[DOMAIN].pop(entry.entry_id)
    engine.stopped=True
    async with engine.lock:pass
    return True
class Engine:
    def __init__(self,hass,entry):
        self.h=hass;self.entry=entry;self.lock=asyncio.Lock();self.stopped=False
        self.off={};self.last_start=0;self.mismatch={};self.offset={};self.last_eco=0;self.high_since=None;self.low_since=None;self.last_level=None
    def state(self,e):return self.h.states.get(e) if e else None
    def val(self,e):
        s=self.state(e);return s.state if s else None
    async def call(self,e,service,**kw):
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
        if not o.get('enabled',False):return
        now=dt_util.now();date=(now.month,now.day);w=(int(o.get('winter_month',10)),int(o.get('winter_day',15)));s=(int(o.get('summer_month',4)),int(o.get('summer_day',15)))
        winter=(date>=w or date<s) if w>s else w<=date<s
        mode='heat' if winter else 'cool'
        closure=o.get('closure');block=o.get('block')
        blocked=(bool(closure) and self.val(closure)!='off') or (bool(block) and self.val(block)!='off')
        groups=sorted(o.get('groups',{}).values(),key=lambda g:g.get('priority',1))
        rows=[(e,g) for g in groups for e in g['units']]
        eligible=[e for e,g in rows if not blocked and self.val(g['calendar'])=='on' and g.get('eco',True)]
        self.offset={e:v for e,v in self.offset.items() if e in eligible}
        export=None
        if o.get('fv') and o.get('power'):
            try:
                export=float(self.val(o['power']))*(1 if o.get('export_positive',True) else -1)/(1 if o.get('power_kw') else 1000)
                if not math.isfinite(export):export=None
            except (TypeError,ValueError):pass
        if export is None:self.offset.clear();self.high_since=self.low_since=None
        else:
            high=export>=o.get('reserve',5)+o.get('surplus_step',10)
            low=export<0
            self.high_since=(self.high_since if self.high_since is not None else t) if high else None
            self.low_since=(self.low_since if self.low_since is not None else t) if low else None
            if self.low_since is not None and t-self.low_since>=120 and t-self.last_eco>=60:
                for e in reversed(eligible):
                    if self.offset.get(e,0)>0:
                        self.offset[e]=max(0,self.offset[e]-.5);self.last_eco=t;break
            elif self.high_since is not None and t-self.high_since>=300 and t-self.last_eco>=600:
                for e in eligible:
                    if self.offset.get(e,0)+.5<=o.get('max_offset',2):
                        self.offset[e]=self.offset.get(e,0)+.5;self.last_eco=t;break
        for e,g in rows:
            st=self.state(e)
            if not st or st.state in ('unknown','unavailable'):continue
            if blocked or self.val(g['calendar'])!='on':
                self.mismatch.pop(e,None)
                if st.state!='off' and await self.call(e,'set_hvac_mode',hvac_mode='off'):self.off[e]=t
                continue
            base=float((o if g.get('inherit',True) else g).get('winter' if winter else 'summer',20 if winter else 26))
            target=base+(1 if winter else -1)*self.offset.get(e,0)
            a=st.attributes;target=max(float(a.get('min_temp',10)),min(float(a.get('max_temp',30)),target))
            if mode not in a.get('hvac_modes',[]):continue
            if st.state=='off':
                self.mismatch.pop(e,None);self.off.setdefault(e,t)
                try:temp=float(a['current_temperature'])
                except (KeyError,ValueError,TypeError):continue
                if not math.isfinite(temp):continue
                need=temp<=target-o.get('delta',.5) if winter else temp>=target+o.get('delta',.5)
                if need and t-self.off[e]>=o.get('min_off',600) and t-self.last_start>=o.get('start_gap',60):
                    # Set target before enabling; no start if target write fails.
                    if await self.call(e,'set_temperature',temperature=target):
                        self.last_start=t
                        await self.call(e,'set_hvac_mode',hvac_mode=mode)
                continue
            self.off.pop(e,None)
            if st.state!=mode:
                if not await self.call(e,'set_hvac_mode',hvac_mode='off'):continue
                self.off[e]=t;continue
            actual=a.get('temperature')
            if actual is None:continue
            if abs(float(actual)-target)>.05 and (o.get('lock',True) or self.offset.get(e,0)>0):
                self.mismatch.setdefault(e,t)
                if t-self.mismatch[e]>=o.get('lock_delay',30):
                    if await self.call(e,'set_temperature',temperature=target):_LOG.info('%s: setpoint %s -> %s',e,actual,target)
                    self.mismatch[e]=t
            else:self.mismatch.pop(e,None)
