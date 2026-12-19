"""Static invariants for the per-climate manual override API."""
import ast
from pathlib import Path
import unittest

PKG=Path(__file__).resolve().parents[1]/"custom_components"/"ariabox_scheduler"

class ManualOverrideTests(unittest.TestCase):
    def setUp(self):
        self.source=(PKG/"__init__.py").read_text(encoding="utf-8")
        self.tree=ast.parse(self.source)
    def test_allowed_durations_include_eight_hours_and_indefinite(self):
        self.assertIn("MANUAL_DURATIONS=(0,60,120,240,480)",self.source)
    def test_manual_storage_persistent_and_restored(self):
        self.assertIn("self.manual_store=Store(",self.source)
        self.assertIn("await self.manual_store.async_load()",self.source)
        self.assertIn("await self.manual_store.async_save(self.manual)",self.source)
    def test_override_excludes_individual_climate_from_automatic_group(self):
        self.assertIn("units=[unit for unit in g['units'] if unit not in self.manual]",self.source)
    def test_monitoring_and_safety_guard(self):
        self.assertIn("group.get('monitor_only',False)",self.source)
        self.assertIn("o.get('monitor_only',True)",self.source)
        self.assertIn("o.get('block')",self.source)
    def test_manual_services_registered(self):
        self.assertIn("manual_start',start_manual",self.source)
        self.assertIn("manual_stop',stop_manual",self.source)
