"""Integration checks with a simulated HA clock, state registry and service bus."""
from datetime import datetime, timedelta, timezone
from importlib import import_module
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

A, B = 'climate.ariabox_01', 'climate.ariabox_02'
CAL = 'calendar.work'


class Registry(dict):
    def async_set(self, entity, state, attrs):
        self[entity] = SimpleNamespace(entity_id=entity, state=state, attributes=attrs)


class TestUnitAdvance(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        names = ('voluptuous', 'homeassistant', 'homeassistant.helpers', 'homeassistant.helpers.storage',
                 'homeassistant.components.frontend', 'homeassistant.components.http',
                 'homeassistant.loader', 'homeassistant.helpers.event', 'homeassistant.util')
        modules = {name: MagicMock() for name in names}
        modules['homeassistant.util'].slugify = str.lower
        registry = patch.dict(sys.modules, modules)
        registry.start()
        self.addCleanup(registry.stop)
        self.now = datetime(2026, 12, 22, 5, 0, tzinfo=timezone.utc)
        self.shift = self.now + timedelta(hours=2)
        self.group = {'units':[A, B], 'calendar':CAL, 'vacation_protection':True, 'vacation_temp':15}
        self.options = {'groups':{'Officina':self.group}, 'winter':19, 'summer':26, 'enabled':True,
                        'monitor_only':False, 'advance_margin':0, 'min_off':0, 'block':'sensor.lock'}
        self.states = Registry()
        self.states.async_set(CAL, 'off', {})
        self.states.async_set('sensor.lock', 'off', {})
        self.climate(A, 17)
        self.climate(B, 17)
        self.calls = []
        module = import_module('custom_components.ariabox_scheduler')
        module.dt_util.now.side_effect = lambda:self.now
        module.dt_util.parse_datetime.side_effect = datetime.fromisoformat
        hass = SimpleNamespace(states=self.states, services=self)
        self.engine = module.Engine(hass, SimpleNamespace(options=self.options,entry_id='test'))
        self.engine.unit_history = {A:self.history(12), B:self.history(6)}

    def history(self, intervals, initial=18):
        rows = []
        for days in (3, 2, 1):
            day = (self.now-timedelta(days=days)).date().isoformat()
            t = (self.now-timedelta(days=days)).timestamp()
            # Keep pre-start OFF samples neutral for cooling-loss learning.
            rows.extend([t-3900+i*300, initial, 'off', initial, day, day] for i in range(13))
            rows.extend([t+i*300, initial, 'heat', 5, day, day] for i in range(intervals))
            rows.extend([t+i*300, 19, 'heat', 5, day, day] for i in (intervals, intervals+1))
        return rows

    def climate(self, entity, temp, state='off', setpoint=19):
        self.states.async_set(entity, state, {'current_temperature':temp, 'temperature':setpoint,
            'min_temp':16 if entity==A else 17, 'max_temp':30, 'hvac_modes':['heat','cool','off'],
            'friendly_name':entity.split('.')[1]})

    async def async_call(self,domain,service,data,**kwargs):
        if domain=='calendar':
            return {CAL:{'events':[{'start':self.shift.isoformat()}]}}
        self.calls.append((data['entity_id'],data.get('hvac_mode',data.get('temperature'))))
        st=self.states[data['entity_id']]
        if service=='set_temperature':
            st.attributes['temperature']=data['temperature']
        else:
            st.state=data['hvac_mode']

    async def tick(self):
        self.calls.clear()
        await self.engine.run()
        self.phase=self.states['sensor.ariabox_scheduler_test_riepilogo'].attributes['mantenimento_dettaglio']
        return self.states['sensor.ariabox_scheduler_officina_diagnostica'].attributes['anticipi_unita']

    async def test_different_rates_and_latched_starts(self):
        plans=await self.tick()
        self.assertEqual(self.calls, [(A,'heat')])
        self.assertEqual([plans[e]['anticipo_minuti'] for e in (A,B)],[120,60])
        self.assertEqual(self.phase[A]['fase'],'anticipo')
        self.assertTrue(self.phase[B]['attivo'])
        self.climate(A,19,'heat')
        self.now+=timedelta(hours=1)
        after=await self.tick()
        self.assertEqual(self.calls,[(B,'heat')])
        self.assertEqual(plans[A]['prossima_accensione'],after[A]['prossima_accensione'])
        self.states.async_set(CAL,'on',{})
        await self.tick()
        self.assertEqual(self.phase[A]['fase'],'normale')
        self.assertEqual(self.phase[B]['fase'],'normale')

    async def test_manual_unavailable_and_blocks(self):
        self.engine.manual[B]={'expires_at':None}
        self.assertIsNone((await self.tick())[B]['anticipo_minuti'])
        self.assertEqual(self.calls,[(A,'heat')])
        self.assertEqual(self.phase[B]['fase'],'manuale')
        self.engine.manual.clear()
        self.climate(B,None,'unavailable')
        self.climate(A,17)
        await self.tick()
        self.assertEqual(self.calls,[(A,'heat')])
        self.states.async_set('sensor.lock','on',{})
        await self.tick()
        self.assertEqual(self.calls,[(A,'off')])
        self.assertFalse(self.engine.preheat)

    async def test_standby_and_advance_in_parallel(self):
        self.climate(A,16)
        self.climate(B,14)
        self.engine.unit_history[B]=self.history(6, initial=17)
        self.now+=timedelta(minutes=20)
        # 3 K at 1 K/h starts A, 5 K at 4 K/h leaves B on standby.
        await self.tick()
        self.assertEqual(self.phase[A]['fase'],'anticipo')
        self.assertEqual(self.phase[B]['fase'],'mantenimento')
        self.assertIn((B,17),self.calls)
        self.assertIn((B,'heat'),self.calls)
        self.assertNotIn((A,16),self.calls)

    async def test_simulation_and_fallback(self):
        self.options['monitor_only']=True
        self.engine.unit_history.clear()
        self.climate(B,20)
        plans=await self.tick()
        self.assertEqual(plans[B]['anticipo_minuti'],0)
        self.assertEqual(plans[A]['anticipo_minuti'],120)
        self.assertFalse(self.calls)
        await self.tick()
        forecast=self.states['sensor.ariabox_scheduler_officina_prossima_accensione']
        self.assertEqual(forecast.state,plans[A]['prossima_accensione'])
        self.assertEqual(forecast.attributes['modalita'],'simulazione')
        self.assertNotIn('storico',forecast.attributes)
        self.assertNotIn('sensor.ariabox_scheduler_officina_ultima_accensione_simulata',self.states)
        self.assertNotIn('sim_history',vars(self.engine))
        self.assertFalse(self.calls)

    async def test_upgrade_removes_only_obsolete_stores_for_this_entry_once(self):
        module=import_module('custom_components.ariabox_scheduler')
        entry=self.engine.entry
        entry.version,entry.minor_version=1,1
        self.engine.h.config_entries=MagicMock()
        update=self.engine.h.config_entries.async_update_entry
        update.side_effect=lambda item,minor_version:setattr(item,'minor_version',minor_version)
        files={'ariabox_scheduler.test.'+key:key for key in
               ['learning','simulation','learning_units','manual']}
        files['ariabox_scheduler.other.learning']='other'
        def make_store(hass, version, name):
            return SimpleNamespace(async_remove=AsyncMock(side_effect=lambda:files.pop(name,None)))
        with patch.object(module, 'Store', side_effect=make_store) as stores:
            self.assertTrue(await module.async_migrate_entry(self.engine.h,entry))
            self.assertTrue(await module.async_migrate_entry(self.engine.h,entry))
            self.assertEqual(stores.call_count,2)
            self.assertEqual(entry.minor_version,2)
            update.assert_called_once_with(entry,minor_version=2)
            self.assertEqual(files,{'ariabox_scheduler.test.learning_units':'learning_units',
                                    'ariabox_scheduler.test.manual':'manual',
                                    'ariabox_scheduler.other.learning':'other'})

    async def test_upgrade_accepts_absent_archives(self):
        module=import_module('custom_components.ariabox_scheduler')
        entry=self.engine.entry
        entry.version,entry.minor_version=1,1
        self.engine.h.config_entries=MagicMock()
        with patch.object(module,'Store',return_value=SimpleNamespace(async_remove=AsyncMock())):
            self.assertTrue(await module.async_migrate_entry(self.engine.h,entry))
        self.engine.h.config_entries.async_update_entry.assert_called_once_with(entry,minor_version=2)

    async def test_cleanup_io_error_does_not_disable_controller(self):
        module=import_module('custom_components.ariabox_scheduler')
        entry=self.engine.entry
        entry.version,entry.minor_version=1,1
        self.engine.h.config_entries=MagicMock()
        remove=AsyncMock(side_effect=[None,PermissionError('test'),None,None])
        with patch.object(module,'Store',return_value=SimpleNamespace(async_remove=remove)):
            with self.assertLogs(module._LOG,level='WARNING'):
                self.assertTrue(await module.async_migrate_entry(self.engine.h,entry))
            self.engine.h.config_entries.async_update_entry.assert_not_called()
            self.assertTrue(await module.async_migrate_entry(self.engine.h,entry))
        self.engine.h.config_entries.async_update_entry.assert_called_once_with(entry,minor_version=2)

    async def test_summer_and_min_off(self):
        self.now=self.now.replace(month=7)
        self.shift=self.now+timedelta(minutes=90)
        self.climate(A,29)
        self.climate(B,25)
        self.options['min_off']=600
        await self.tick()
        self.assertFalse(self.calls)
        self.engine.unit_off[A]-=601
        await self.tick()
        self.assertEqual(self.calls,[(A,26.0),(A,'cool')])

    async def test_storage_and_learning_separate(self):
        await self.tick()
        self.assertEqual(self.engine.unit_history[A][-1][1],17)
        self.assertIsNot(self.engine.unit_history[A],self.engine.unit_history[B])
        self.climate(B,20)
        self.engine.last_unit_sample[B]-=301
        await self.tick()
        self.assertEqual(self.engine.unit_history[B][-1][1],20)
        self.assertEqual(self.engine.unit_history[A][-1][1],17)

    async def test_no_samples_without_current_or_future_calendar_start(self):
        before={entity:[row[:] for row in rows]
                for entity,rows in self.engine.unit_history.items()}
        async def no_events(calendar,now):
            return []
        self.engine.calendar_events=no_events
        self.states.async_set(CAL,'off',{})
        await self.tick()
        self.assertEqual(self.engine.unit_history,before)
        self.assertFalse(self.engine.last_unit_sample)

    async def test_samples_continue_during_current_scheduled_shift(self):
        async def no_future_events(calendar,now):
            return []
        self.engine.calendar_events=no_future_events
        self.states.async_set(CAL,'on',{})
        await self.tick()
        self.assertEqual(self.engine.unit_history[A][-1][1],17)
        self.assertEqual(self.engine.unit_history[B][-1][1],17)
        self.assertEqual(self.engine.unit_history[A][-1][4],self.now.date().isoformat())

    async def test_standby_to_work_without_continuous_lock(self):
        self.options['lock']=False
        self.shift=self.now+timedelta(hours=12)
        self.climate(A,13)
        await self.tick()
        self.assertIn((A,16),self.calls)
        self.assertNotIn((B,17),self.calls)
        self.assertTrue(all(call[0]!=B for call in self.calls))
        self.states.async_set(CAL,'on',{})
        await self.tick()
        self.assertIn((A,19),self.calls)
        self.assertIn((B,'heat'),self.calls)
        self.assertEqual(self.phase[A]['fase'],'normale')

    async def test_failed_write_does_not_start_wrong_unit(self):
        self.climate(A,17,'off',16)
        self.climate(B,15,'off',17)
        send=self.engine.call
        async def fail_one(entity,service,**kw):
            if entity==A and service=='set_temperature':
                return False
            return await send(entity,service,**kw)
        self.engine.call=fail_one
        await self.tick()
        self.assertEqual(self.phase[A]['fase'],'errore')
        self.assertNotIn((A,'heat'),self.calls)
        self.assertIn((B,'heat'),self.calls)

    async def test_load_skips_group_archive_and_keeps_individual_measurements(self):
        module=import_module('custom_components.ariabox_scheduler')
        self.shift=self.now+timedelta(hours=8)
        self.options['advance_margin']=20
        self.climate(A,18)
        self.climate(B,18)
        with patch.object(module, 'Store', side_effect=lambda *args: MagicMock()) as stores:
            self.engine=module.Engine(self.engine.h,self.engine.entry)
            self.assertCountEqual([call.args[2] for call in stores.call_args_list],
                                  ['ariabox_scheduler.test.learning_units','ariabox_scheduler.test.manual'])
        self.engine.unit_store.async_load=AsyncMock(return_value={A:self.history(6),B:self.history(6)[:21]})
        self.engine.manual_store.async_load=AsyncMock(return_value={})
        await self.engine.load()
        plans=await self.tick()
        self.assertEqual([plans[e]['anticipo_minuti'] for e in (A,B)],[50,140])
        self.assertEqual([plans[e]['fonte_riscaldamento'] for e in (A,B)],['Individuale','Riserva'])
        self.assertNotIn('percentuale_individuale_riscaldamento',plans[A])
        self.assertEqual(plans[B]['riscaldamenti_validi'],1)
        self.assertEqual(set(self.engine.winter_models),{A,B})
        for item in plans.values():
            self.assertNotIn('riscaldamenti_reparto',item)
            self.assertNotIn('raffreddamenti_reparto',item)
        self.assertFalse(self.calls)
        self.now=self.shift-timedelta(minutes=140)
        await self.tick()
        self.assertEqual(self.calls,[(B,'heat')])

    async def test_expired_history_uses_reserve_only_if_cold(self):
        self.shift=self.now+timedelta(hours=8)
        self.options.update(advance_margin=20,learning_days=1)
        self.climate(A,18)
        self.climate(B,19)
        plans=await self.tick()
        self.assertEqual(plans[A]['fonte_riscaldamento'],'Riserva')
        self.assertEqual(plans[A]['anticipo_minuti'],140)
        self.assertEqual(plans[A]['fonte_anticipo'],'Riserva')
        self.assertEqual(plans[A]['anticipo_riserva_minuti'],140)
        self.assertEqual(plans[A]['tipo_stima_riscaldamento'],'riserva')
        self.assertEqual(plans[B]['anticipo_minuti'],0)
        self.assertEqual(plans[B]['fonte_anticipo'],'Nessuno')
        self.assertNotIn('percentuale_individuale_dispersione',plans[A])

    async def test_only_unit_with_own_cooling_history_projects_loss(self):
        self.shift=self.now+timedelta(hours=8)
        self.states.async_set('sensor.pdc_temperatura_esterna','5',{})
        self.climate(A,19)
        self.climate(B,19)
        rows=self.history(12)
        for days in (3,2,1):
            day=(self.now-timedelta(days=days)).date().isoformat()
            t=(self.now-timedelta(days=days)).timestamp()+5000
            rows.extend([t+i*300,19-i/24,'off',5,day,day] for i in range(13))
        rows.sort(key=lambda row:row[0])
        self.engine.unit_history[A]=rows
        plans=await self.tick()
        self.assertEqual(plans[A]['fonte_riscaldamento'],'Individuale')
        self.assertEqual(plans[A]['fonte_dispersione'],'Individuale')
        self.assertEqual(plans[A]['calo_stimato_un_ora'],.5)
        self.assertTrue(plans[A]['dispersione_applicata'])
        self.assertLess(plans[A]['temperatura_avvio_stimata'],19)
        self.assertGreater(plans[A]['anticipo_minuti'],0)
        self.assertEqual(plans[B]['fonte_dispersione'],'Non disponibile')
        self.assertFalse(plans[B]['dispersione_applicata'])
        self.assertEqual(plans[B]['anticipo_minuti'],0)
        self.assertFalse(self.calls)

    async def test_standby_threshold_is_shared_but_start_is_individual(self):
        # Common group threshold 15 +/- 1: only A is <= 14, not B.
        self.shift=self.now+timedelta(hours=12)
        self.climate(A,13)
        self.climate(B,18)
        await self.tick()
        self.assertEqual(self.calls,[(A,16),(A,'heat')])
        self.assertEqual(self.phase[A]['fase'],'mantenimento')
        self.assertEqual(self.phase[B]['fase'],'stby')
        self.assertTrue(self.phase[B]['attivo'])

    async def test_standby_hysteresis_is_individual_on_and_off(self):
        self.shift=self.now+timedelta(hours=12)
        self.options['min_on']=0
        # A is running and below 16; B is off and below 14.
        self.climate(A,15.5,'heat',16)
        self.climate(B,13)
        await self.tick()
        self.assertTrue(all(call[0]!=A for call in self.calls))
        self.assertIn((B,17),self.calls)
        self.assertIn((B,'heat'),self.calls)
        # When A reaches 16, only A stops; B at 15.5 stays on.
        self.climate(A,16,'heat',16)
        self.climate(B,15.5,'heat',17)
        await self.tick()
        self.assertEqual(self.calls,[(A,'off')])
        self.assertEqual(self.phase[B]['fase'],'mantenimento')

    async def test_standby_respects_minimum_on_time_individually(self):
        import time
        self.shift=self.now+timedelta(hours=12)
        self.options['min_on']=900
        self.climate(A,16.5,'heat',16)
        self.climate(B,18,'off',17)
        await self.tick()
        # A would normally stop at 16, but a recent start holds it on.
        self.assertFalse(self.calls)
        self.engine.unit_on[A]=time.monotonic()-1000
        await self.tick()
        self.assertEqual(self.calls,[(A,'off')])
        self.assertTrue(all(call[0]!=B for call in self.calls))

    def calendar_fixture(self,events,local_hour=20):
        from zoneinfo import ZoneInfo
        self.now=datetime(2026,12,22,local_hour,30,tzinfo=ZoneInfo('Europe/Rome'))
        self.options.update(holiday='calendar.feste',closure='calendar.ferie')
        self.states.async_set('calendar.feste','off',{})
        self.states.async_set('calendar.ferie','off',{})
        self.engine.unit_history.clear()
        self.reads=[]
        async def service(domain,service,data,**kwargs):
            if domain!='calendar':
                return await self.async_call(domain,service,data,**kwargs)
            entity=data['entity_id']
            self.reads.append(entity)
            rows=events.get(entity,[])
            return {entity:{'events':rows}} if rows is not None else {}
        self.engine.h.services=SimpleNamespace(async_call=service)

    async def test_future_holiday_and_overlapping_closures(self):
        self.calendar_fixture({
            CAL:[{'start':f'2026-12-{day}T06:00:00Z','end':f'2026-12-{day}T15:00:00Z'}
                 for day in (26,24,23,25)],
            'calendar.feste':[{'start':'2026-12-23','end':'2026-12-25'}],
            'calendar.ferie':[{'start':'2026-12-24','end':'2026-12-26'}]})
        for _ in range(2):
            plans=await self.tick()
            d=self.states['sensor.ariabox_scheduler_officina_diagnostica'].attributes
            self.assertEqual(d['turni_esclusi'],3)
            self.assertEqual(d['prossimo_turno'],'2026-12-26T07:00:00+01:00')
            self.assertEqual(plans[A]['prossima_accensione'],'2026-12-26T05:00:00+01:00')
            self.assertFalse(self.calls)
        self.assertEqual(len(self.reads),3)

    async def test_preheat_before_midnight_canceled_when_holiday_added(self):
        events={CAL:[{'start':'2026-12-23T01:00:00','end':'2026-12-23T07:00:00'}]}
        self.options['min_on']=0
        self.calendar_fixture(events,23)
        self.assertTrue((await self.tick())[A]['anticipo_in_corso'])
        events['calendar.feste']=[{'start':'2026-12-23','end':'2026-12-24'}]
        self.now+=timedelta(seconds=61)
        plans=await self.tick()
        self.assertIsNone(plans[A]['prossima_accensione'])
        self.assertFalse(self.engine.preheat)
        self.assertEqual(self.calls,[(A,'off'),(B,'off')])

    async def test_partial_closure_resumes_at_end(self):
        self.calendar_fixture({
            CAL:[{'start':'2026-12-23T07:00:00','end':'2026-12-23T16:00:00'}],
            'calendar.ferie':[{'start':'2026-12-23T06:00:00','end':'2026-12-23T09:00:00'}]})
        plan=(await self.tick())[A]
        self.assertEqual(plan['prossima_accensione'],'2026-12-23T09:00:00+01:00')
        self.assertEqual(plan['anticipo_minuti'],0)
        self.assertFalse(self.calls)

    async def test_preheat_cannot_cross_preceding_holiday(self):
        self.calendar_fixture({
            CAL:[{'start':'2026-12-24T01:00:00','end':'2026-12-24T10:00:00'}],
            'calendar.feste':[{'start':'2026-12-23','end':'2026-12-24'}]})
        plan=(await self.tick())[A]
        self.assertEqual(plan['prossima_accensione'],'2026-12-24T00:00:00+01:00')
        self.assertEqual(plan['anticipo_minuti'],60)

    async def test_holiday_preserves_individual_standby(self):
        self.calendar_fixture({CAL:[{'start':'2026-12-22T18:00:00','end':'2026-12-22T22:00:00'}],
                               'calendar.feste':[{'start':'2026-12-22','end':'2026-12-23'}]})
        self.states.async_set('calendar.feste','on',{})
        self.states.async_set(CAL,'on',{})
        self.climate(A,13)
        await self.tick()
        self.assertEqual(self.calls,[(A,16),(A,'heat')])
        self.assertEqual(self.phase[A]['fase'],'mantenimento')
        self.assertEqual(self.phase[B]['fase'],'stby')
        self.assertNotEqual(self.states['sensor.ariabox_scheduler_officina_diagnostica'].state,'lavoro')

    async def test_failed_or_invalid_holiday_disables_advance(self):
        events={CAL:[{'start':'2026-12-22T21:00:00','end':'2026-12-22T22:00:00'}]}
        self.calendar_fixture(events)
        for bad in (None,[{'start':'2026-12-22','end':'bad'}]):
            events['calendar.feste']=bad
            self.now+=timedelta(seconds=61)
            with self.assertLogs('custom_components.ariabox_scheduler',level='WARNING') if bad is None else self.subTest(bad=bad):
                plan=(await self.tick())[A]
            self.assertIsNone(plan['prossima_accensione'])
            self.assertIn('calendar.feste',plan['motivo_anticipo'])
            self.assertFalse(self.calls)

    async def test_shift_already_started_during_closure(self):
        self.calendar_fixture({
            CAL:[{'start':'2026-12-22T20:00:00','end':'2026-12-22T23:00:00'}],
            'calendar.ferie':[{'start':'2026-12-22T19:00:00','end':'2026-12-22T21:00:00'}]})
        self.states.async_set(CAL,'on',{})
        self.states.async_set('calendar.ferie','on',{})
        plans=await self.tick()
        d=self.states['sensor.ariabox_scheduler_officina_diagnostica'].attributes
        self.assertEqual(d['prossimo_turno'],'2026-12-22T21:00:00+01:00')
        self.assertIsNone(plans[A]['prossima_accensione'])
        self.assertFalse(self.calls)

    async def test_no_early_start_before_holiday_midnight(self):
        self.calendar_fixture({
            CAL:[{'start':'2026-12-23T01:00:00','end':'2026-12-23T09:00:00'}],
            'calendar.feste':[{'start':'2026-12-23','end':'2026-12-24'}]},23)
        plans=await self.tick()
        self.assertFalse(self.calls)
        self.assertFalse(self.engine.preheat)
        self.assertIsNone(plans[A]['prossima_accensione'])
        self.assertIsNone(plans[B]['prossima_accensione'])

    async def test_gap_is_local_and_block_is_rechecked(self):
        import time
        third='climate.other'
        self.climate(third,16)
        self.group['start_gap']=30
        self.options['groups']['Other']=dict(self.group,units=[third])
        self.states.async_set(CAL,'on',{})
        self.addCleanup(self.engine.cancel_wakeup)
        await self.tick()
        self.assertEqual(self.calls,[(A,'heat'),(third,'heat')])
        self.assertIsNotNone(self.engine.wakeup)
        self.engine.last_start['Officina']=time.monotonic()-31
        self.states.async_set('sensor.lock','on',{})
        await self.tick()
        self.assertNotIn((B,'heat'),self.calls)
        self.assertIsNone(self.engine.wakeup)

    async def test_wakeup_runs_and_respects_gap(self):
        import asyncio
        import time
        self.group['start_gap']=0.05
        self.states.async_set(CAL,'on',{})
        self.engine.h.async_create_task=asyncio.create_task
        self.addCleanup(self.engine.cancel_wakeup)
        await self.engine.tick(None)
        self.assertEqual(self.calls,[(A,'heat')])
        first=self.engine.last_start['Officina']
        async with asyncio.timeout(2):
            while (B,'heat') not in self.calls:
                await asyncio.sleep(.01)
        self.assertGreaterEqual(self.engine.last_start['Officina']-first,.05)
        self.assertIsNone(self.engine.wakeup)
        self.assertEqual(self.calls,[(A,'heat'),(B,'heat')])

    async def test_gap_rechecks_manual_and_holiday(self):
        self.group['start_gap']=10
        self.states.async_set(CAL,'on',{})
        async def events(calendar, now):
            return []
        self.engine.calendar_events=events
        self.options['holiday']='calendar.closed'
        self.states.async_set('calendar.closed','off',{})
        self.addCleanup(self.engine.cancel_wakeup)
        await self.tick()
        self.assertEqual(self.calls,[(A,'heat')])
        self.engine.last_start['Officina']-=20
        self.engine.manual[B]={'expires_at':None}
        await self.tick()
        self.assertNotIn((B,'heat'),self.calls)
        self.engine.manual.clear()
        self.states.async_set('calendar.closed','on',{})
        await self.tick()
        self.assertNotIn((B,'heat'),self.calls)

    async def test_delay_only_for_continuous_setpoint_mismatch(self):
        self.options.update(lock_delay=120,lock=True)
        self.states.async_set(CAL,'on',{})
        self.climate(A,18,'heat',21)
        self.climate(B,17,'off',17)
        await self.tick()
        self.assertEqual(self.calls,[(B,19),(B,'heat')])
        since=self.engine.restore_since[A][1]
        self.engine.restore_since[A]=(19,since-119)
        await self.tick()
        self.assertFalse(self.calls)
        self.climate(A,18,'heat',19)
        await self.tick()
        self.assertNotIn(A,self.engine.restore_since)
        self.climate(A,18,'heat',21)
        await self.tick()
        self.assertFalse(self.calls)
        self.engine.restore_since[A]=(19,since-121)
        await self.tick()
        self.assertEqual(self.calls,[(A,19)])
        self.options['lock_delay']=0
        self.climate(A,18,'heat',21)
        await self.tick()
        self.assertEqual(self.calls,[(A,19)])

    async def test_weather_reweights_without_reparsing_history(self):
        module=sys.modules[self.engine.__class__.__module__]
        with patch.object(module,'observations',wraps=module.observations) as collect:
            for outdoor in (5,6,7,None):
                self.engine.winter_model(A,self.now,19,outdoor,10)
            self.assertEqual(collect.call_count,1)
            self.engine.winter_model(A,self.now,20,7,10)
            self.engine.winter_model(A,self.now+timedelta(minutes=5),20,7,10)
            self.assertEqual(collect.call_count,3)

    async def test_preheat_transition_ignores_restore_delay(self):
        self.options.update(lock_delay=600,lock=True)
        self.climate(A,16,'heat',16)
        await self.tick()
        self.assertEqual(self.calls,[(A,19)])
        self.assertEqual(self.phase[A]['fase'],'anticipo')
        self.climate(A,17,'heat',21)
        await self.tick()
        self.assertFalse(self.calls)

    async def test_indoor_mixed_shift_and_exact_boundaries(self):
        c='climate.pdc3'
        self.options.update(indoor_auto=True)
        self.group['units'].append(c)
        self.states.async_set(CAL,'on',{})
        self.climate(A,18.9)
        self.climate(B,26.1)
        self.climate(c,22,'heat')
        plans=await self.tick()
        self.assertEqual(self.calls,[(B,26),(A,'heat'),(B,'cool')])
        self.assertEqual(self.states[c].state,'heat')
        self.assertEqual([plans[e]['modalita_richiesta'] for e in (A,B,c)],['heat','cool','off'])
        self.assertIsNone(plans[c]['prossima_accensione'])
        self.assertEqual(self.states['sensor.ariabox_scheduler_test_riepilogo'].attributes['stagione'],'auto')
        self.climate(A,19,'heat')
        self.climate(B,26,'cool',26)
        await self.tick()
        self.assertFalse(self.calls)
        self.assertEqual(self.states[A].state,'heat')
        self.assertEqual(self.states[B].state,'cool')
        await self.tick()
        self.assertFalse(self.calls)

    async def test_indoor_advance_uses_both_modes_and_clears_neutral(self):
        self.options.update(indoor_auto=True)
        self.climate(B,29)
        plans=await self.tick()
        self.assertEqual(self.calls,[(B,26),(A,'heat'),(B,'cool')])
        self.assertTrue(all(p['anticipo_in_corso'] for p in plans.values()))
        self.climate(A,19,'heat')
        plans=await self.tick()
        self.assertEqual(self.calls,[(A,'off')])
        self.assertNotIn(A,self.engine.preheat)
        self.assertTrue(plans[B]['anticipo_in_corso'])
        self.assertIsNone(plans[A]['anticipo_minuti'])

    async def test_indoor_july_standby_and_hard_block(self):
        self.now=self.now.replace(month=7)
        self.shift=self.now+timedelta(hours=12)
        self.options.update(indoor_auto=True,adaptive=False)
        self.climate(A,13)
        self.climate(B,29)
        await self.tick()
        self.assertEqual(self.calls,[(A,16),(A,'heat')])
        self.assertEqual(self.phase[A]['fase'],'mantenimento')
        self.assertFalse(self.phase[B]['attivo'])
        self.states.async_set('sensor.lock','on',{})
        await self.tick()
        self.assertEqual(self.calls,[(A,'off')])

    async def test_indoor_overrides_missing_and_monitor(self):
        self.options.update(indoor_auto=True)
        self.states.async_set(CAL,'on',{})
        self.group.update(inherit=False,winter=16,summer=23)
        self.climate(A,17,'heat')
        self.climate(B,24)
        self.options['monitor_only']=True
        plans=await self.tick()
        self.assertFalse(self.calls)
        self.assertEqual([plans[e]['modalita_richiesta'] for e in (A,B)],['off','cool'])
        self.options['monitor_only']=False
        self.climate(A,float('nan'),'heat')
        await self.tick()
        self.assertEqual(self.calls,[(B,23),(B,'cool')])
        self.assertEqual(self.phase[A]['fase'],'non_gestito')
        self.climate(B,13,'cool',23)
        self.engine.manual[B]={'expires_at':None}
        await self.tick()
        self.assertFalse(self.calls)

    async def test_indoor_inversion_requires_off_and_restart_delay(self):
        self.options.update(indoor_auto=True,min_off=60)
        self.states.async_set(CAL,'on',{})
        self.climate(A,28,'heat')
        self.climate(B,21)
        await self.tick()
        self.assertEqual(self.calls,[(A,'off')])
        await self.tick()
        self.assertNotIn((A,'cool'),self.calls)
        self.engine.unit_off[A]-=61
        await self.tick()
        self.assertEqual(self.calls,[(A,26),(A,'cool')])

    async def test_indoor_start_rechecks_demand_after_target_write(self):
        self.options.update(indoor_auto=True)
        self.states.async_set(CAL,'on',{})
        self.climate(A,19)
        self.climate(B,27)
        async def change(*args,**kwargs):
            result=await self.async_call(*args,**kwargs)
            if args[1]=='set_temperature':
                self.climate(B,25)
            return result
        self.engine.h.services=SimpleNamespace(async_call=change)
        await self.tick()
        self.assertEqual(self.calls,[(B,26)])

    async def test_upgrade_preserves_date_selection_until_explicitly_enabled(self):
        self.assertNotIn('indoor_auto',self.options)
        self.states.async_set(CAL,'on',{})
        self.climate(A,18)
        self.climate(B,28)
        for month, expected in [(12,'heat'),(7,'cool')]:
            self.now=self.now.replace(month=month)
            self.shift=self.now+timedelta(hours=2)
            plans=await self.tick()
            self.assertEqual(self.states['sensor.ariabox_scheduler_test_riepilogo'].attributes['stagione'],expected)
            self.assertEqual({p['modalita_richiesta'] for p in plans.values()},{expected})

    async def test_manual_holiday_only_requested_unit_and_expiry(self):
        self.calendar_fixture({})
        self.options.update(min_on=0)
        self.states.async_set('calendar.feste','on',{})
        self.engine.manual_store.async_save=AsyncMock()
        await self.tick()
        self.assertTrue(self.phase[A]['avvio_manuale_in_chiusura'])
        self.assertFalse(self.calls)
        with self.assertRaisesRegex(ValueError,'chiusura'):
            await self.engine.manual_start(A,60,19)
        self.assertFalse(self.calls)
        module=sys.modules[self.engine.__class__.__module__]
        self.engine.h.data={module.DOMAIN:{'test':self.engine}}
        call=SimpleNamespace(data=dict(entity_id=A,duration_minutes=60,temperature=19,from_standby=True))
        await module.manual_command(self.engine.h,call,True)
        self.assertEqual(self.calls,[(A,19),(A,'heat')])
        await self.tick()
        self.assertFalse(self.calls)
        self.assertEqual(self.phase[A]['fase'],'manuale')
        self.assertEqual(self.phase[B]['fase'],'stby')
        self.assertEqual(self.states[B].state,'off')
        self.now+=timedelta(minutes=61)
        await self.tick()
        self.assertFalse(self.engine.manual)
        self.assertEqual(self.calls,[(A,'off')])
        self.assertTrue(self.phase[A]['attivo'])

    async def test_manual_closure_running_standby_and_stop(self):
        self.calendar_fixture({})
        self.states.async_set('calendar.ferie','on',{})
        self.options.update(indoor_auto=True)
        self.engine.manual_store.async_save=AsyncMock()
        self.climate(B,13)
        await self.tick()
        self.assertEqual(self.phase[B]['fase'],'mantenimento')
        self.assertTrue(self.phase[B]['avvio_manuale_in_chiusura'])
        await self.engine.manual_start(B,120,21,from_standby=True)
        await self.tick()
        self.assertEqual(self.states[B].attributes['temperature'],21)
        self.assertFalse(self.phase[B]['attivo'])
        await self.engine.manual_stop(B)
        await self.tick()
        self.assertEqual(self.calls,[(B,17)])
        self.assertEqual(self.phase[B]['fase'],'mantenimento')

    async def test_manual_holiday_respects_live_interlocks(self):
        self.calendar_fixture({})
        self.states.async_set('calendar.feste','on',{})
        self.engine.manual_store.async_save=AsyncMock()
        await self.tick()
        self.assertTrue(self.phase[A]['avvio_manuale_in_chiusura'])
        for source,key,bad in [(self.options,'monitor_only',True),(self.options,'enabled',False),
                (self.group,'enabled',False),(self.group,'monitor_only',True),
                (self.group,'vacation_protection',False)]:
            with patch.dict(source,{key:bad}),self.assertRaises(ValueError):
                await self.engine.manual_start(A,120,21,from_standby=True)
        for key,bad in [('calendar.ferie','unknown'),('calendar.ferie','unavailable'),
                        ('sensor.lock','on'),('sensor.lock','unknown'),(A,'unavailable')]:
            with patch.object(self.states[key],'state',bad),self.assertRaises(ValueError):
                await self.engine.manual_start(A,120,21,from_standby=True)
        self.options['indoor_auto']=True
        self.climate(A,23)
        with self.assertRaises(ValueError):
            await self.engine.manual_start(A,120,21,from_standby=True)
        self.assertFalse(self.calls)
        self.assertFalse(self.engine.manual)

    async def test_manual_block_after_setpoint_prevents_start(self):
        self.calendar_fixture({})
        self.states.async_set('calendar.feste','on',{})
        async def service(*args,**kwargs):
            await self.async_call(*args,**kwargs)
            self.states.async_set('sensor.lock','on',{})
        self.engine.h.services.async_call=service
        with self.assertRaisesRegex(ValueError,'blocco energetico'):
            await self.engine.manual_start(A,60,20,from_standby=True)
        self.assertEqual(self.calls,[(A,20)])
        self.assertFalse(self.engine.manual)

    async def test_future_forecast_visible_during_closure_without_start(self):
        self.calendar_fixture({
            CAL:[{'start':'2026-12-24T07:30:00','end':'2026-12-24T16:00:00'}],
            'calendar.ferie':[{'start':'2026-12-22','end':'2026-12-24'}]})
        self.states.async_set('calendar.ferie','on',{})
        plans=await self.tick()
        self.assertIsNone(plans[A]['prossima_accensione'])
        self.assertIsNotNone(plans[A]['anteprima_prossima_accensione'])
        self.assertEqual(plans[A]['anteprima_anticipo_minuti'],120)
        self.assertEqual(plans[A]['anteprima_prossima_accensione'],'2026-12-24T05:30:00+01:00')
        self.assertFalse(self.calls)
        self.assertFalse(self.engine.preheat)
        self.states.async_set('sensor.lock','on',{})
        plans=await self.tick()
        self.assertNotIn('anteprima_prossima_accensione',plans[A])
        self.assertFalse(self.calls)
