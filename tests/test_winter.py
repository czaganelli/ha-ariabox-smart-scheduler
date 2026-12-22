"""Run with python -m unittest discover -s tests, without Home Assistant."""
import math
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "custom_components" / "ariabox_scheduler"))
from winter import WinterModel, blend, learn, plan


def series(values, mode='heat', external=5, start=0):
    return [[start+i*300, v, mode, external] for i, v in enumerate(values)]


def combine(*runs):
    rows = []
    for i, run in enumerate(runs):
        if run[0][2]=='heat':
            rows.append([i*86400-300, run[0][1], 'off', run[0][3]])
        rows.extend([[i*86400+t, *rest] for t, *rest in run])
    return rows


class WinterTests(unittest.TestCase):
    def setUp(self):
        self.model = WinterModel(1.0, 0.02, 3, 3, 36)
        self.now = 4*86400
        self.step = series([18]*12+[19, 19, 19])

    def test_integer_sensor_plateau_and_outlier(self):
        fast = series([17]*3+[19, 19])
        m = learn(combine(self.step, self.step, fast), self.now, 19, 5, 10)
        self.assertEqual(m.heat_per_hour, 1)
        self.assertEqual(m.intervals, 27)

    def test_defrost_and_unconfirmed_spike(self):
        values = [18, 18, 17.8, 18, 19, 18, 18.5, 18.7, 18.8, 18.9, 18.9, 18.9, 19, 19]
        m = learn(combine(*[series(values)]*3), self.now, 19, None, 10)
        self.assertEqual(m.heat_per_hour, 1)

    def test_reject_short_mixed_missing_and_old_runs(self):
        broken = self.step[:3]+self.step[8:]
        mixed = series([18]*12+[19, 19])
        mixed[10][2] = 'mixed'
        for bad in [broken, mixed, series([18,19,19]), series([19]*12)]:
            m = learn(combine(self.step, self.step, bad), self.now, 19, 5, 10)
            self.assertIsNone(m.heat_per_hour)
        self.assertEqual(learn(self.step, self.now, 19, 5, 1).warmups, 0)

    def test_cooling_from_off_periods_only(self):
        off = series([5+14*math.exp(-0.02*i/12) for i in range(25)], 'off')
        m = learn(combine(off, off, off), self.now, 19, 5, 10)
        self.assertAlmostEqual(m.loss_per_hour, .02)
        self.assertIsNone(m.heat_per_hour)
        for bad in [off[:10], series([19]*14, 'off', None), series([19]*14, 'mixed')]:
            self.assertIsNone(learn(combine(off, off, bad), self.now, 19, 5, 10).loss_per_hour)

    def test_solve_at_start_not_at_shift(self):
        lead, _, temp, used = plan(self.model, 19, 19, 5, {}, 840)
        self.assertTrue(used)
        self.assertAlmostEqual(lead, 20+60*(19-temp), delta=.01)
        self.assertAlmostEqual(temp, 5+14*math.exp(-.02*(840-lead)/60))
        self.assertGreater(plan(self.model, 19, 19, 0, {}, 840)[0], lead)
        self.assertLess(plan(self.model, 19, 19, 5, {}, 420)[0], lead)

    def test_missing_data_limit_standby_and_reserve(self):
        for external, duration in [(None, 840), (5, None), (21, 840), (5, 0)]:
            self.assertEqual(plan(self.model, 19, 19, external, {}, duration)[0], 0)
        empty = WinterModel(None, None, 0, 0, 0)
        self.assertEqual(plan(empty, 16, 19, 5, {}, 840)[0], 140)
        self.assertEqual(plan(empty, 18.5, 19, 5, {}, 840)[0], 0)
        self.assertEqual(plan(self.model, 16, 19, 5, {'max_advance':90}, 840)[0], 90)
        self.assertEqual(plan(self.model, 19, 19, 0, {}, 4000, 14)[2], 14)
        self.assertEqual(plan(self.model, 12, 19, 0, {}, 4000, 14)[2], 12)

    def test_no_premature_start_from_reserve(self):
        cold = WinterModel(None, .05, 0, 3, 0)
        lead, _, temp, _ = plan(cold, 19, 19, 5, {}, 90)
        self.assertLess(lead, 90)
        self.assertAlmostEqual(temp, 18.5)

    def test_progressive_rates_are_independent(self):
        for n in range(5):
            for m in range(5):
                unit = WinterModel(2 if n else None, 0 if m else None, n, m, n*6)
                result = blend(unit, self.model)
                self.assertEqual(result.heat_per_hour, 1+n/4)
                self.assertAlmostEqual(result.loss_per_hour, .02*(1-m/4))
                self.assertEqual((result.heat_unit_pct, result.loss_unit_pct), (25*n, 25*m))
                self.assertEqual((result.warmups, result.cooldowns), (n, m))

    def test_provisional_measurements_require_matching_reference(self):
        off = series([5+14*math.exp(-0.04*i/12) for i in range(13)], 'off')
        unit = learn(combine(self.step, off, off), self.now, 19, 5, 10, provisional=True)
        result = blend(unit, self.model)
        self.assertEqual(result.heat_unit_pct, 25)
        self.assertEqual(result.loss_unit_pct, 50)
        self.assertAlmostEqual(result.loss_per_hour, .03)
        partial = blend(unit, WinterModel(None, 0, 2, 3, 24))
        self.assertIsNone(partial.heat_unit_pct)
        self.assertIsNone(partial.heat_per_hour)
        self.assertAlmostEqual(partial.loss_per_hour, .02)
        empty = WinterModel(None, None, 0, 0, 0)
        self.assertIsNone(blend(unit, empty).loss_per_hour)
        self.assertEqual(blend(self.model, empty).heat_unit_pct, 100)
        self.assertEqual(blend(self.model, empty).loss_unit_pct, 100)
        self.assertEqual(blend(WinterModel(2, 0, 6, 8, 36), self.model).heat_per_hour, 2)
