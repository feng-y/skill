"""Executable benign controls for five shift-left mechanisms. No dependencies."""
import json
import random
import statistics
import time
import tracemalloc


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def formal(lose=False):
    # Complete reachable states within a finite queue model; no infinite proof.
    initial = (2, 0, 0)
    pending, handled = [initial], set()
    while pending:
        queued, running, done = state = pending.pop()
        if state in handled:
            continue
        handled.add(state)
        require(min(state) >= 0 and sum(state) == 2, 'conservation')
        if queued:
            pending.append((queued - 1, running + (not lose), done))
        if running:
            pending.extend(((queued + 1, running - 1, done),
                            (queued, running - 1, done + 1)))
        if not queued and not running:
            require(done == 2, 'terminal result')
    require((0, 0, 2) in handled, 'unreachable result')
    return len(handled)


def mutation(rounding):
    # Adjacent valid values around every page boundary, including empty input.
    for n in range(41):
        expected = len(range(0, n, 10))
        require(rounding(n) == expected, 'pagination at n=%s' % n)
    return 41


def replay(seed, stale=False):
    # Three concurrent deliveries of the same identifier (including retry).
    rng = random.Random(seed)
    pending = [[0, 1, 2], [0, 1, 2], [0, 1, 2]]
    observed, applied, seen, trace = {}, 0, False, []
    while any(pending):
        job = rng.choice([i for i, steps in enumerate(pending) if steps])
        step = pending[job].pop(0)
        trace.append((job, step))
        if step == 0:
            observed[job] = seen
        elif step == 1:
            # Atomic check-and-mark, against the mutation's stale observation.
            if not (observed[job] if stale else seen):
                seen = True
                applied += 1
    return (applied, tuple(trace))


def concurrency(stale=False):
    for seed in range(64):
        first = replay(seed, stale)
        require(first == replay(seed, stale), 'not replayable seed=%d' % seed)
        require(first[0] == 1, 'duplicated apply seed=%d trace=%s' % (seed, first[1]))
    return 64


N = 20_000
EXPECTED = N * (N - 1) // 2


def work(mode):
    total, completed = 0, 0
    count = 0 if mode == 'skip' else N
    retained = []
    for i in range(count):
        total += i
        completed += 1
        if mode == 'memory':
            retained.append(i)
        if mode == 'extra':
            completed += 1
        if mode == 'slow':
            # Same logical result and work count, deliberately inefficient math.
            for j in range(64):
                total += j
                total -= j
    require(total == EXPECTED and completed == N, 'wrong result or work count')
    return total, completed


def benchmark(candidate):
    # Same interpreter, input, process; warmup excluded; A B B A repeated.
    for mode in ('normal', candidate):
        work(mode)
    timings = {'A': [], 'B': []}
    peaks = {'A': [], 'B': []}
    for label in 'ABBA' * 8:
        mode = 'normal' if label == 'A' else candidate
        start = time.perf_counter_ns()
        work(mode)
        timings[label].append(time.perf_counter_ns() - start)
    # Measure peak separately; tracing must not perturb latency samples.
    for label in 'ABBA' * 2:
        mode = 'normal' if label == 'A' else candidate
        tracemalloc.start()
        try:
            work(mode)
            peaks[label].append(tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
    # Fixture-specific budget, not a generic project or platform threshold.
    require(max(peaks['B']) <= max(peaks['A']) + 65536, 'peak memory regression')
    # Detect the deliberately large regression only if every sample separates.
    # Ordinary performance adoption needs its own noise/variance calibration.
    if min(timings['B']) > 4 * max(timings['A']):
        raise ValueError('large latency regression: min B=%s ns max A=%s ns'
                         % (min(timings['B']), max(timings['A'])))
    return {'samples_ns': timings, 'peaks_bytes': peaks,
            'median_ratio': statistics.median(timings['B']) / statistics.median(timings['A']),
            'work_per_run': N, 'latency_gate': 'fixture-only >4x separation; no product threshold'}


def gate(required, sha, receipts):
    # Illustrative check-receipt policy; platform enforcement is separate.
    require(bool(required), 'no required checks configured')
    for name in required:
        matches = [r for r in receipts if r.get('name') == name and r.get('sha') == sha]
        require(len(matches) == 1, '%s missing, ambiguous, or stale' % name)
        row = matches[0]
        require(row.get('status') == 'success' and type(row.get('work')) is int
                and row['work'] > 0, '%s failed, skipped, or zero-work' % name)
    return len(required)


def expected_failure(func, reason):
    try:
        func()
    except ValueError as error:
        require(reason in str(error), 'wrong blocking reason: %s' % error)
        return str(error)
    raise ValueError('negative control was not rejected: ' + reason)


def main():
    report = {}
    report['bounded_formal'] = {
        'states': formal(), 'fault': expected_failure(lambda: formal(True), 'conservation')}
    positive = mutation(lambda n: (n + 9) // 10)
    equivalent = mutation(lambda n: -(-n // 10))
    report['mutation'] = {
        'valid_cases': positive, 'equivalent_cases': equivalent,
        'mutants': [expected_failure(lambda: mutation(lambda n: n // 10), 'pagination'),
                    expected_failure(lambda: mutation(lambda n: (n + 8) // 10), 'pagination')]}
    report['concurrency'] = {'seeds': concurrency(),
                             'fault': expected_failure(lambda: concurrency(True), 'duplicated')}
    report['benchmark'] = benchmark('normal')
    report['benchmark']['faults'] = [
        expected_failure(lambda: benchmark('skip'), 'work count'),
        expected_failure(lambda: benchmark('extra'), 'work count'),
        expected_failure(lambda: benchmark('memory'), 'memory regression'),
        expected_failure(lambda: benchmark('slow'), 'latency regression')]
    names = ['linux', 'macos', 'windows']
    good = [{'name': name, 'sha': 'new', 'status': 'success', 'work': 5} for name in names]
    report['synthetic_gate'] = {'pass': gate(names, 'new', good), 'faults': {}}
    for name, rows, reason in (
        ('missing', good[:2], 'missing'), ('skipped', good[:2] + [dict(good[2], status='skipped')], 'skipped'),
        ('stale', good[:2] + [dict(good[2], sha='old')], 'stale'),
        ('zero_work', good[:2] + [dict(good[2], work=0)], 'zero-work'),
        ('failed', good[:2] + [dict(good[2], status='failure')], 'failed'),
        ('duplicate', good + [good[2]], 'ambiguous')):
        report['synthetic_gate']['faults'][name] = expected_failure(
            lambda: gate(names, 'new', rows), reason)
    report['synthetic_gate']['faults']['empty_required'] = expected_failure(
        lambda: gate([], 'new', []), 'no required checks')
    print(json.dumps(report, indent=2))
    print('SHIFT_LEFT_CONTROLS_PASS')


if __name__ == '__main__':
    main()
