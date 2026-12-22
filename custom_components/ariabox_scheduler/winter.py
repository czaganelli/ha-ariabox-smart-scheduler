"""Winter estimates from the individual and archived group [time, °C, mode, outdoor] log."""

from dataclasses import dataclass
from math import exp, isfinite, log
from statistics import mean

MIN_RUNS = 3


@dataclass(frozen=True)
class WinterModel:
    heat_per_hour: float | None
    loss_per_hour: float | None  # exponential decay coefficient, 1/h
    warmups: int
    cooldowns: int
    intervals: int
    heat_unit_pct: int | None = None
    loss_unit_pct: int | None = None


def _mix(value, count, reference):
    """Only trust short histories with a validated department reference."""
    if reference is None:
        return (value, 100) if count >= MIN_RUNS and value is not None else (None, None)
    if value is None or count == 0:
        return reference, 0
    if count >= 4:
        return value, 100
    return (reference*(4-count) + value*count)/4, 25*count


def blend(unit, group):
    """Keep raw sample counts individual even while borrowing a group rate."""
    heat, hp = _mix(unit.heat_per_hour, unit.warmups,
                    group.heat_per_hour if group.warmups >= MIN_RUNS else None)
    loss, lp = _mix(unit.loss_per_hour, unit.cooldowns,
                    group.loss_per_hour if group.cooldowns >= MIN_RUNS else None)
    return WinterModel(heat, loss, unit.warmups, unit.cooldowns, unit.intervals, hp, lp)



def _runs(samples, cutoff, now):
    """Split at changes of mode, incomplete data and gaps in five-minute sampling."""
    run = []
    for row in samples:
        if (not isinstance(row, (tuple, list)) or len(row) < 4
                or not all(isinstance(v, (int, float)) and isfinite(v) for v in row[:2])
                or not cutoff <= row[0] <= now or row[2] not in ('heat', 'off')):
            if run:
                yield run
                run = []
            continue
        if run and (row[2] != run[-1][2] or not 180 <= row[0]-run[-1][0] <= 720):
            yield run
            run = []
        run.append(row)
    if run:
        yield run


def _median(observations, minimum):
    """Limit the influence of a single rapid rise or an unusually cold night."""
    if len(observations) < minimum:
        return None
    ordered = sorted(observations)
    half = sum(w for _, w in ordered)/2
    for value, weight in ordered:
        half -= weight
        if half <= 0:
            return value


def observations(samples, now, target, days):
    """Extract completed runs independently of the current outdoor reading."""
    heating, cooling = [], []
    intervals = 0
    last_off = None
    for run in _runs(samples, now-days*86400, now):
        start, first, mode, *_ = run[0]
        if mode == 'heat':
            # Allow for staggered starts, but never learn from just the tail
            # of a heating cycle after a restart or gap in telemetry.
            observed_start = last_off is not None and 0 < start-last_off <= 720
            last_off = None
            if not observed_start or target-first < 0.5:
                continue
            # Stop the clock at first attainment, confirmed by a second reading.
            # Count flat intervals, defrost and temporary drops, not thermostat hold.
            end = next((i for i in range(1, len(run)-1)
                        if run[i][1] >= target and run[i+1][1] >= target), None)
            if end is None or run[end][0]-start < 900:
                continue
            run = run[:end+1]
        else:
            last_off = run[-1][0]
            if run[-1][0]-start < 3600:
                continue
        hours = (run[-1][0]-start)/3600
        readings = [s[3] for s in run if isinstance(s[3], (int, float)) and isfinite(s[3])]
        external = mean(readings) if readings else None
        if mode == 'heat':
            heating.append(((target-first)/hours, run[-1][0], external))
            intervals += len(run)-1
        elif (len(readings) >= len(run)*0.8 and first-external >= 2
              and run[-1][1] > external):
            # Also keep stable or warming off periods as zero net loss.
            k = max(0, log((first-external)/(run[-1][1]-external))/hours)
            cooling.append((k, run[-1][0], external))
    return heating, cooling, intervals


def _weighted(rows, now, outdoor, minimum):
    if len(rows) < minimum:
        return None
    weighted = []
    for value, end, external in rows:
        weight = 1/(1+(now-end)/86400)
        if external is not None and outdoor is not None:
            weight /= 1+abs(external-outdoor)/5
        # A single run must not outweigh two other runs.
        weight = 1 + 0.9*weight
        weighted.append((value, weight))
    return _median(weighted, minimum)


def estimate(runs, now, outdoor, *, provisional=False):
    """Reweight existing observations when the weather changes."""
    heating, cooling, intervals = runs
    minimum = 1 if provisional else MIN_RUNS
    return WinterModel(_weighted(heating, now, outdoor, minimum),
                       _weighted(cooling, now, outdoor, minimum),
                       len(heating), len(cooling), intervals)


def learn(samples, now, target, outdoor, days, *, provisional=False):
    return estimate(observations(samples, now, target, days), now, outdoor,
                    provisional=provisional)


def plan(model, temp, target, outdoor, options, idle_minutes, floor=None):
    """Return lead, reason, start temperature and whether a cooling model was used.

    The first idle_minutes are available before the next shift. During work
    this excludes time remaining in the current shift. Never extrapolate past
    the current outdoor temperature or assume cooling while heating.
    """
    limit = options.get('max_advance', 360)
    margin = options.get('advance_margin', 20)
    fallback = options.get('fallback_advance', 120)
    delta = options.get('delta', 0.5)
    rate = model.heat_per_hour
    k = model.loss_per_hour
    project = bool(k and idle_minutes and idle_minutes > 0 and outdoor is not None and outdoor < temp)

    def at_start(lead):
        if not project:
            return temp
        hours = max(0, idle_minutes-lead)/60
        predicted = outdoor+(temp-outdoor)*exp(-k*hours)
        return max(predicted, min(temp, floor)) if floor is not None else predicted

    if target-at_start(0) <= delta:
        reason = ('Temperatura prevista entro la soglia' if project
                  else 'Temperatura attuale entro la soglia')
        return 0, reason, at_start(0), project

    def required(lead):
        return margin + (60*max(0, target-at_start(lead))/rate if rate else fallback)

    # Heat loss stops at the planned start. Solve lead = recovery + margin
    # instead of charging for cooling throughout the heating period as well.
    if project and rate:
        lo, hi = 0, limit
        for _ in range(18):
            mid = (lo+hi)/2
            if mid < required(mid):
                lo = mid
            else:
                hi = mid
        minutes = hi
    else:
        minutes = min(limit, required(0))
    reason = 'Riscaldamento appreso' if rate else 'Anticipo di riserva'
    if project:
        reason += ' con dispersione stimata'
    if required(limit) > limit:
        reason += ' (limite massimo)'
    if minutes == 0:
        reason = 'Anticipo di riserva e margine a zero'
    # A fallback or margin alone must not start a warm room. Predict the
    # crossing, then let real measurements confirm it on subsequent cycles.
    if project and target-temp <= delta and minutes > 0:
        crossing = 60*log((temp-outdoor)/(target-delta-outdoor))/k
        minutes = min(minutes, max(0, idle_minutes-crossing))
    return minutes, reason, at_start(minutes), project
