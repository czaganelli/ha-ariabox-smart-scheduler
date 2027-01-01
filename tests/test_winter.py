"""Run with python -m unittest discover -s tests, without Home Assistant."""
import math
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "custom_components" / "ariabox_scheduler"))
from winter import WinterModel, learn, plan


def series(values, mode='heat', external=5, start=0):
    return [[start+i*300, v, mode, external] for i, v in enumerate(values)]


def combine(*runs):
    rows = []
    for i, run in enumerate(runs):
        if run[0][2]=='heat':
            # Model a complete one-hour OFF pause before each warmup.
            rows.extend([[i*86400-3900+j*300, run[0][3], 'off', run[0][3]]
                         for j in range(13)])
        rows.extend([[i*86400+t, *rest] for t, *rest in run])
    return rows


class WinterTests(unittest.TestCase):
    def setUp(self):
        self.model = WinterModel(1.0, 0.02, 3, 3, 36)
        self.now = 4*86400
        self.step = series([18]*12+[19, 19, 19])

    def test_integer_sensor_plateau_and_outlier(self):
        fast = series([17]*10+[19, 19])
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
        # A long unavailable interval must still split the candidate run.
        for index in (9, 10, 11):
            mixed[index][1] = None
            mixed[index][2] = 'mixed'
        for bad in [broken, mixed, series([18,19,19]), series([19]*12)]:
            m = learn(combine(self.step, self.step, bad), self.now, 19, 5, 10)
            self.assertIsNone(m.heat_per_hour)
        self.assertEqual(learn(self.step, self.now, 19, 5, 1).warmups, 0)

    def test_partial_learning_accepts_slow_integer_sensor_rise(self):
        # The Legacy sensor stays at 18 °C for an hour, then reports 19 °C.
        partial = series([18]*12+[19, 19, 19])
        model = learn(combine(partial, partial, partial), self.now, 20, 5, 10)
        self.assertEqual(model.warmups, 0)
        self.assertEqual(model.partial_warmups, 3)
        self.assertAlmostEqual(model.partial_rate, 1.0)
        self.assertAlmostEqual(model.heat_per_hour, 1.0)

    def test_partial_learning_requires_three_independent_cycles(self):
        partial = series([18]*12+[19, 19, 19])
        for count in (1, 2):
            model = learn(combine(*([partial]*count)), self.now, 20, 5, 10)
            self.assertEqual(model.partial_warmups, count)
            self.assertIsNone(model.heat_per_hour)

    def test_partial_learning_ignores_flat_or_unconfirmed_rises(self):
        flat = series([18]*20)
        spike = series([18]*12+[19]+[18]*3)
        for run in (flat, spike):
            model = learn(combine(run, run, run), self.now, 20, 5, 10)
            self.assertEqual(model.partial_warmups, 0)
            self.assertIsNone(model.heat_per_hour)

    def test_complete_learning_takes_precedence_over_partial(self):
        complete = self.step
        partial = series([17]*12+[18, 18, 18])
        model = learn(combine(complete, complete, complete, partial),
                      self.now, 19, 5, 10)
        self.assertEqual(model.warmups, 3)
        self.assertEqual(model.heat_per_hour, 1.0)

    def test_warmup_rejection_diagnostics(self):
        incomplete = series([18]*15)
        model = learn(combine(self.step, incomplete, self.step), self.now, 19, 5, 10)
        self.assertEqual(model.warmups, 2)
        self.assertEqual(model.warmups_examined, 3)
        self.assertEqual(sum(model.warmups_rejected.values()), 1)
        self.assertEqual(model.warmups_rejected.get(
            'Setpoint mai raggiunto'), 1)
        self.assertEqual(len(model.rejected_recent), 1)
        detail = model.rejected_recent[0]
        self.assertEqual(detail['initial_temperature'], 18)
        self.assertEqual(detail['target_temperature'], 19)
        self.assertEqual(detail['maximum_temperature'], 18)
        self.assertEqual(detail['target_readings'], 0)
        self.assertEqual(detail['consecutive_target_pairs'], 0)
        self.assertEqual(detail['off_duration_minutes'], 60)
        self.assertEqual(detail['off_to_heat_minutes'], 5)

        # A heat run without a preceding OFF segment is explicitly explained.
        isolated = learn(self.step, self.now, 19, 5, 10)
        self.assertEqual(isolated.warmups, 0)
        self.assertEqual(isolated.warmups_rejected.get(
            'Nessuna pausa OFF riconosciuta prima della salita'), 1)

    def test_brief_missing_sample_inside_heat_cycle_is_bridged(self):
        rows = combine(self.step, self.step, self.step)
        # One unavailable temperature sample during each warmup must not
        # split a real heat cycle into two candidate warmups.
        for row in rows:
            if row[2] == 'heat' and row[0] % 86400 == 1500:
                row[1] = None
                row[2] = 'mixed'
        model = learn(rows, self.now, 19, 5, 10)
        self.assertEqual(model.warmups, 3)
        self.assertEqual(model.warmups_examined, 3)
        self.assertEqual(model.heat_per_hour, 1)

    def test_long_missing_interval_is_not_bridged(self):
        rows = combine(self.step, self.step, self.step)
        for row in rows:
            if row[2] == 'heat' and row[0] % 86400 in (1500, 1800, 2100):
                row[1] = None
                row[2] = 'mixed'
        model = learn(rows, self.now, 19, 5, 10)
        self.assertLess(model.warmups, 3)
        self.assertIsNone(model.heat_per_hour)

    def test_short_off_pause_is_not_a_valid_warmup_start(self):
        rows = [[0, 18, 'off', 5], [300, 18, 'off', 5]]
        rows += [[600+i*300, value, 'heat', 5]
                 for i, value in enumerate([18]*12+[19, 19, 19])]
        model = learn(rows, self.now, 19, 5, 10)
        self.assertEqual(model.warmups, 0)
        self.assertEqual(model.warmups_rejected.get(
            'Nessuna pausa OFF riconosciuta prima della salita'), 1)

    def test_setpoint_rejection_diagnostics_are_granular(self):
        cases = [
            ([18]*15, 'Setpoint mai raggiunto'),
            ([18]*12+[19, 18, 18], 'Setpoint raggiunto in una sola lettura'),
            ([18]*14+[19], 'Setpoint raggiunto nell’ultima lettura: conferma successiva assente'),
            ([18]*12+[19, 18, 19, 18], 'Setpoint raggiunto, ma mai in due letture consecutive'),
        ]
        for values, expected in cases:
            with self.subTest(reason=expected):
                model = learn(combine(self.step, series(values), self.step),
                              self.now, 19, 5, 10)
                self.assertEqual(model.warmups_rejected.get(expected), 1)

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

    def test_independent_minimum_for_each_measurement(self):
        off = series([5+14*math.exp(-0.04*i/12) for i in range(13)], 'off')
        for n in range(5):
            for m in range(5):
                with self.subTest(warmups=n,cooldowns=m):
                    rows = combine(*([self.step]*n + [off]*m))
                    model = learn(rows, 9*86400, 19, 5, 10)
                    self.assertEqual((model.warmups,model.cooldowns),(n,m))
                    self.assertEqual(model.heat_per_hour,1 if n>=3 else None)
                    if m>=3:
                        self.assertAlmostEqual(model.loss_per_hour,.04)
                    else:
                        self.assertIsNone(model.loss_per_hour)

    def test_short_individual_history_uses_configured_reserve(self):
        model=learn(combine(self.step,self.step),self.now,19,5,10)
        self.assertIsNone(model.heat_per_hour)
        self.assertEqual(plan(model,17,19,5,{'advance_margin':7},480)[0],127)

    def test_workday_filter_excludes_maintenance_starts_and_accepts_one_start_per_day(self):
        rows = []
        for day in range(3):
            start = day * 86400
            # Long OFF pause, then the first work-start warmup.
            rows += [[start+i*300, 13, 'off', 5, None, f'2027-01-0{day+1}']
                     for i in range(13)]
            rows += [[start+3900+i*300, value, 'heat', 5, f'2027-01-0{day+1}', f'2027-01-0{day+1}']
                     for i, value in enumerate([13, 13, 13, 14, 14, 14])]
            # A second start on the same workday is maintenance and must not count.
            off_start=start+9000
            rows += [[off_start+i*300, 13, 'off', 5, None, f'2027-01-0{day+1}'] for i in range(13)]
            rows += [[off_start+3900+i*300, value, 'heat', 5, f'2027-01-0{day+1}', f'2027-01-0{day+1}']
                     for i, value in enumerate([13]*10+[15, 15, 15])]
        model = learn(rows, self.now, 19, 5, 10)
        self.assertEqual(model.partial_warmups, 3)
        self.assertAlmostEqual(model.heat_per_hour, 4.0)

    def test_partial_learning_rejects_15_to_25_minute_maintenance_cycles(self):
        rows = []
        for day in range(3):
            start = day * 86400
            rows += [[start+i*300, 13, 'off', 5] for i in range(13)]
            rows += [[start+3900+i*300, value, 'heat', 5]
                     for i, value in enumerate([13, 13, 13, 14, 14, 14])]
        model = learn(rows, self.now, 19, 5, 10)
        self.assertEqual(model.partial_warmups, 0)
        self.assertIsNone(model.heat_per_hour)

    def test_partial_learning_accepts_prolonged_45_minute_rises(self):
        rows = []
        for day in range(3):
            start = day * 86400
            rows += [[start+i*300, 13, 'off', 5] for i in range(13)]
            rows += [[start+3900+i*300, value, 'heat', 5]
                     for i, value in enumerate([13]*10+[14, 14, 14])]
        model = learn(rows, self.now, 19, 5, 10)
        self.assertEqual(model.partial_warmups, 3)
        self.assertAlmostEqual(model.partial_rate, 1.2)
        self.assertAlmostEqual(model.heat_per_hour, 1.2)

    def test_partial_learning_still_rejects_unconfirmed_short_rise(self):
        rows = []
        for day in range(3):
            start = day * 86400
            rows += [[start+i*300, 13, 'off', 5] for i in range(13)]
            rows += [[start+3900+i*300, value, 'heat', 5]
                     for i, value in enumerate([13, 13, 14, 13, 13, 13])]
        model = learn(rows, self.now, 19, 5, 10)
        self.assertEqual(model.partial_warmups, 0)
        self.assertIsNone(model.heat_per_hour)

    def test_partial_session_bridges_short_off(self):
        rows = []
        for day in range(3):
            t = day*86400
            rows += [[t+i*300, 13, 'off', 5] for i in range(13)]
            rows += [[t+3900+i*300, 13, 'heat', 5] for i in range(7)]
            rows += [[t+6000+i*300, 13, 'off', 5] for i in range(4)]
            rows += [[t+7200+i*300, 14, 'heat', 5] for i in range(4)]
        model = learn(rows, self.now, 19, 5, 10)
        self.assertEqual(model.partial_warmups, 3)
        self.assertAlmostEqual(model.heat_per_hour, 3600/3300)
