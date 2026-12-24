"""Calendar associations in the Scheduler options flow."""
from importlib import import_module
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch


class FlowStub:
    def __init_subclass__(cls, **kwargs):
        pass

    def async_create_entry(self, **kwargs):
        return kwargs

    def async_show_form(self, **kwargs):
        return kwargs


class TestCalendarOptions(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        names = ('voluptuous', 'homeassistant', 'homeassistant.helpers', 'homeassistant.helpers.storage',
                 'homeassistant.components.frontend', 'homeassistant.components.http',
                 'homeassistant.loader', 'homeassistant.helpers.event', 'homeassistant.util')
        modules = {name: MagicMock() for name in names}
        ha = modules['homeassistant']
        ha.config_entries.ConfigFlow = ha.config_entries.OptionsFlow = FlowStub
        self.optional = ha.data_entry_flow.Optional
        self.optional.side_effect = lambda name, **kwargs: name
        modules['voluptuous'].Schema.side_effect = lambda fields: fields
        registry = patch.dict(sys.modules, modules)
        registry.start()
        self.addCleanup(registry.stop)
        self.flow = import_module('custom_components.ariabox_scheduler.config_flow').Options()
        self.other = {'groups': {'Officina': {'calendar': 'calendar.work'}},
                      'power': 'sensor.power', 'outdoor': 'sensor.outdoor',
                      'block': 'input_boolean.lock', 'enabled': True}
        self.calendars = {'holiday': 'calendar.holidays', 'closure': 'calendar.closed'}
        self.flow.config_entry = SimpleNamespace(options={**self.other, **self.calendars})

    async def suggestions(self, user_input=None):
        self.optional.reset_mock()
        result = await self.flow.async_step_sources(user_input)
        self.assertIn('data_schema', result)
        values = {}
        for call in self.optional.call_args_list:
            self.assertNotIn('default', call.kwargs)
            key = call.args[0]
            self.assertEqual(call.kwargs['visible'], {'field': 'create_'+key, 'value': False})
            values[key] = call.kwargs['description'].get('suggested_value')
        return values

    async def test_clear_either_both_or_neither_and_reopen(self):
        self.assertEqual(await self.suggestions(), self.calendars)
        for kept in (['holiday'], ['closure'], [], ['holiday', 'closure']):
            with self.subTest(kept=kept):
                self.flow.config_entry.options = {**self.other, **self.calendars}
                submitted = {k: self.calendars[k] for k in kept}
                result = await self.flow.async_step_sources(dict(submitted, create_closure=False, create_holiday=False))
                self.assertEqual(result['data'], {**self.other, **submitted})
                self.flow.config_entry.options = result['data']
                self.assertEqual(await self.suggestions(), {k: submitted.get(k) for k in self.calendars})

    async def test_blank_or_replaced(self):
        for blank in ('', None, '  '):
            result = await self.flow.async_step_sources({'closure': blank, 'holiday': 'calendar.new'})
            self.assertEqual(result['data'], dict(self.other, holiday='calendar.new'))

    async def test_create_and_clear_are_independent(self):
        self.flow.create_local_calendar = AsyncMock(return_value='calendar.new')
        result = await self.flow.async_step_sources({'create_closure': True, 'new_closure_name': 'New'})
        self.flow.create_local_calendar.assert_awaited_once_with('New')
        self.assertEqual(result['data'], dict(self.other, closure='calendar.new'))

    async def test_error_preserves_edits_without_saving(self):
        values = await self.suggestions({'create_holiday': True, 'new_holiday_name': ''})
        self.assertIsNone(values['closure'])
        self.assertEqual(self.flow.config_entry.options, {**self.other, **self.calendars})

    async def test_indoor_thresholds_and_stored_dates(self):
        self.flow.config_entry.options['winter_month']=11
        result=await self.flow.async_step_general({'indoor_auto':True,'winter':19,'summer':26})
        self.assertEqual(result['data']['winter_month'],11)
        for winter in (26,27):
            result=await self.flow.async_step_general({'indoor_auto':True,'winter':winter,'summer':26})
            self.assertEqual(result['errors'],{'winter':'invalid_thresholds'})
        self.other['groups']['Officina'].update(inherit=False,winter=25,summer=24,units=['climate.pdc3'])
        result=await self.flow.async_step_general({'indoor_auto':True,'winter':19,'summer':26})
        self.assertEqual(result['errors'],{'base':'invalid_group_thresholds'})
        self.flow.config_entry.options['indoor_auto']=True
        self.flow.name='Officina'
        self.flow.hass=SimpleNamespace(states={})
        result=await self.flow.async_step_members({'winter':24})
        self.assertEqual(result['errors'],{'winter':'invalid_thresholds'})
