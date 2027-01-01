"""Winter estimates from each unit’s [time, °C, mode, outdoor] log."""

from dataclasses import dataclass, field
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
    warmups_examined: int = 0
    warmups_rejected: dict = field(default_factory=dict)
    rejected_recent: tuple = ()
    partial_warmups: int = 0
    partial_rate: float | None = None


def _runs(samples, cutoff, now):
    """Split true OFF periods, but bridge short missing/defrost interruptions.

    The climate state describes whether the Ariabox is enabled, not whether
    its compressor is continuously heating. A brief unavailable/mixed sample
    can therefore be an internal interruption (including defrost), not a new
    warmup. Bridge it only while the timestamp gap remains within 12 minutes.
    An explicit OFF state always closes the heat run.
    """
    run = []
    for row in samples:
        valid_shape = (isinstance(row, (tuple, list)) and len(row) >= 4
                       and isinstance(row[0], (int, float))
                       and isfinite(row[0]) and cutoff <= row[0] <= now)
        if not valid_shape:
            if run:
                yield run
                run = []
            continue

        mode = row[2]
        if mode == 'mixed' or mode in ('unknown', 'unavailable'):
            # record_units writes mixed when a temperature is temporarily
            # unavailable. Keep the current heat cycle pending; the next valid
            # sample decides whether the interruption was short enough.
            continue
        if mode == 'defrost':
            row = list(row)
            row[2] = 'heat'
            mode = 'heat'
        if (mode not in ('heat', 'off')
                or not isinstance(row[1], (int, float))
                or not isfinite(row[1])):
            if run:
                yield run
                run = []
            continue

        if run and (mode != run[-1][2]
                    or not 180 <= row[0] - run[-1][0] <= 720):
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


def _session_partials(samples, now, target, days):
    """Measure prolonged recovery sessions during actual working hours."""
    sessions, active = [], []
    off_end = last_heat_end = None
    previous_end = None
    used_workdays = set()

    def finish():
        if not active:
            return
        peak = max(range(len(active)), key=lambda i: active[i][1])
        value = active[peak][1]
        hours = (active[peak][0] - active[0][0]) / 3600
        confirmed = (peak + 1 < len(active) and active[peak+1][1] == value
                     and active[peak+1][0] - active[peak][0] <= 720)
        workday = active[0][4] if len(active[0]) > 4 else None
        if (value-active[0][1] >= 0.5 and hours >= 0.75 and confirmed
                and (workday is None or workday not in used_workdays)):
            ext = [r[3] for r in active[:peak+1]
                   if isinstance(r[3], (int, float)) and isfinite(r[3])]
            sessions.append(((value-active[0][1])/hours, active[peak][0],
                             mean(ext) if ext else None))
            if workday is not None:
                used_workdays.add(workday)

    for run in _runs(samples, samples[0][0] if samples else now, now):
        start, first, mode, *_ = run[0]
        end = run[-1][0]
        workday = run[0][4] if len(run[0]) > 4 else None
        if mode == 'heat' and len(run[0]) > 4 and not workday:
            continue
        if previous_end is not None and not 0 < start-previous_end <= 720:
            finish()
            active = []
            off_end = last_heat_end = None
        previous_end = end
        if mode == 'off':
            if end-start >= 3600:
                finish()
                active = []
                last_heat_end = None
                off_end = end
            continue
        if active and not 0 < start-last_heat_end <= 42*60:
            finish()
            active = []
            off_end = None
        if not active:
            if off_end is None or not 0 < start-off_end <= 720 or target-first < 0.5:
                off_end = None
                continue
            active = list(run)
            off_end = None
        else:
            active.extend(run)
        last_heat_end = end
    finish()
    return sessions


def observations(samples, now, target, days):
    """Extract completed runs and explain why candidate warmups were rejected."""
    heating, cooling = [], []
    intervals = 0
    last_off = None
    rejected = {}
    recent = []
    examined = 0
    last_off_start = None
    used_workdays = set()

    def reject(reason, stamp, details=None):
        rejected[reason] = rejected.get(reason, 0) + 1
        recent.append({'timestamp': stamp, 'reason': reason, **(details or {})})
        del recent[:-5]

    for run in _runs(samples, samples[0][0] if samples else now, now):
        start, first, mode, *_ = run[0]
        if mode == 'heat':
            # New-format histories carry the actual working date in field 4.
            # Ignore all heating starts outside work and all later starts on
            # the same workday: those are thermostat maintenance cycles.
            workday = run[0][4] if len(run[0]) > 4 else None
            if len(run[0]) > 4:
                if not workday or workday in used_workdays:
                    continue
                # Short thermostat cycles are maintenance, not warmup data.
                if run[-1][0]-start < 2700:
                    continue
                used_workdays.add(workday)
            examined += 1
            # Preserve the preceding OFF interval for per-unit diagnostics.
            pause_end = last_off
            pause_start = last_off_start
            pause_seconds = (pause_end-pause_start) if pause_start is not None and pause_end is not None else None
            gap_seconds = (start-pause_end) if pause_end is not None else None
            observed_start = pause_end is not None and 0 < gap_seconds <= 720
            last_off = None
            last_off_start = None
            maximum = max((sample[1] for sample in run), default=None)
            target_hits = [i for i, sample in enumerate(run) if sample[1] >= target]
            consecutive = sum(1 for i in range(len(run)-1)
                              if run[i][1] >= target and run[i+1][1] >= target)
            details = {
                'initial_temperature': round(first, 2),
                'target_temperature': round(target, 2),
                'maximum_temperature': round(maximum, 2) if maximum is not None else None,
                'delta_to_target': round(maximum-target, 2) if maximum is not None else None,
                'target_readings': len(target_hits),
                'consecutive_target_pairs': consecutive,
                'duration_minutes': round((run[-1][0]-start)/60, 1),
                'off_start_timestamp': pause_start,
                'off_end_timestamp': pause_end,
                'off_duration_minutes': round(pause_seconds/60, 1) if pause_seconds is not None else None,
                'off_to_heat_minutes': round(gap_seconds/60, 1) if gap_seconds is not None else None,
            }
            if not observed_start:
                reject('Nessuna pausa OFF riconosciuta prima della salita', start, details)
                continue
            if target-first < 0.5:
                reject('Temperatura iniziale troppo vicina al setpoint (margine inferiore a 0,5 °C)', start, details)
                continue
            # Stop a complete cycle at the first target attainment confirmed
            # by two consecutive readings. Partial cycles remain separate.
            end = next((i for i in target_hits
                        if i > 0 and i < len(run)-1 and run[i+1][1] >= target), None)
            if end is None:
                if not target_hits:
                    reason = 'Setpoint mai raggiunto'
                elif len(target_hits) == 1 and target_hits[-1] == len(run)-1:
                    reason = 'Setpoint raggiunto nell’ultima lettura: conferma successiva assente'
                elif len(target_hits) == 1:
                    reason = 'Setpoint raggiunto in una sola lettura'
                else:
                    reason = 'Setpoint raggiunto, ma mai in due letture consecutive'
                reject(reason, start, details)
                continue
            if run[end][0]-start < 2700:
                reject('Salita non prolungata (meno di 45 minuti)', start, details)
                continue
            run = run[:end+1]
        else:
            # A pause is usable only after at least one full hour of OFF data.
            # A short/incomplete OFF segment cannot authorize a warmup.
            if run[-1][0]-start < 3600:
                last_off = None
                last_off_start = None
                continue
            last_off = run[-1][0]
            last_off_start = start
        hours = (run[-1][0]-start)/3600
        readings = [s[3] for s in run if isinstance(s[3], (int, float)) and isfinite(s[3])]
        external = mean(readings) if readings else None
        if mode == 'heat':
            heating.append(((target-first)/hours, run[-1][0], external))
            intervals += len(run)-1
        elif (len(readings) >= len(run)*0.8 and first-external >= 2
              and run[-1][1] > external):
            k = max(0, log((first-external)/(run[-1][1]-external))/hours)
            cooling.append((k, run[-1][0], external))
    diagnostics = {
        'examined': examined,
        'rejected': sum(rejected.values()),
        'reasons': rejected,
        'recent': tuple(recent),
        'partial': _session_partials(samples, now, target, days),
    }
    return heating, cooling, intervals, diagnostics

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


def estimate(runs, now, outdoor):
    """Reweight existing observations when the weather changes."""
    heating, cooling, intervals, diagnostics = runs
    complete_rate = _weighted(heating, now, outdoor, MIN_RUNS)
    partial_rate = _weighted(diagnostics.get('partial', []), now, outdoor, MIN_RUNS)
    # Complete cycles always take precedence; partial learning is a fallback.
    return WinterModel(complete_rate if complete_rate is not None else partial_rate,
                       _weighted(cooling, now, outdoor, MIN_RUNS),
                       len(heating), len(cooling), intervals,
                       diagnostics['examined'], diagnostics['reasons'],
                       diagnostics['recent'], len(diagnostics.get('partial', [])),
                       partial_rate)


def learn(samples, now, target, outdoor, days):
    return estimate(observations(samples, now, target, days), now, outdoor)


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
