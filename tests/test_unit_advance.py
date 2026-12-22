"""Integration checks with a simulated HA clock, state registry and service bus."""
from datetime import datetime, timedelta, timezone
from importlib import import_module
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import MagicMock, patch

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

    def history(self, intervals):
        rows = []
        for days in (3, 2, 1):
            t = (self.now-timedelta(days=days)).timestamp()
            rows.append([t-300, 18, 'off', 5])
            rows.extend([t+i*300, 18, 'heat', 5] for i in range(intervals))
            rows.extend([t+i*300, 19, 'heat', 5] for i in (intervals, intervals+1))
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
        self.engine.unit_history[B]=self.history(3)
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
        self.assertEqual([r['unita'] for r in self.engine.sim_history['Officina']],[A])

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

    async def test_standby_to_work_without_continuous_lock(self):
        self.options['lock']=False
        self.shift=self.now+timedelta(hours=12)
        self.climate(A,13)
        await self.tick()
        self.assertIn((A,16),self.calls)
        self.assertIn((B,17),self.calls)
        self.states.async_set(CAL,'on',{})
        await self.tick()
        self.assertIn((A,19),self.calls)
        self.assertIn((B,19),self.calls)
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
