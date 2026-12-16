"""Regression guards for disabled-group automation safety.

Only inspection-based tests; real Home Assistant runtime verification remains
necessary. Keep the guard above all climate commands in the per-group loop.
"""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=(ROOT/"custom_components"/"ariabox_scheduler"/"__init__.py")
FLOW=(ROOT/"custom_components"/"ariabox_scheduler"/"config_flow.py")

class DisabledGroupTests(unittest.TestCase):
    def test_group_disabling_has_no_climate_calls(self):
        text=ENGINE.read_text(encoding="utf-8")
        start=text.index("            if not group_enabled:")
        end=text.index("            if group_monitor:",start)
        branch=text[start:end]
        self.assertIn("continue",branch)
        self.assertNotIn("self.call(",branch)
        self.assertNotIn("set_hvac_mode",branch)
        self.assertNotIn("set_temperature",branch)

    def test_disabled_guard_is_before_all_scheduler_climate_calls(self):
        text=ENGINE.read_text(encoding="utf-8")
        run=text[text.index("    async def run(self):"):]
        start=run.index("            if not group_enabled:")
        self.assertLess(start,run.index("            if not want:"))
        self.assertFalse("await self.call(" in run[:start])
        self.assertIn("active=group_enabled and",run)
        self.assertIn("if group_enabled and not active",run)

    def test_group_defaults_stay_enabled(self):
        text=FLOW.read_text(encoding="utf-8")
        self.assertIn("('enabled',old.get('enabled',True),bool)",text)
