"""Deterministic single-writer timing hypotheses, all times in microseconds."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

# Compact numeric rows observed by executing two local C++ fragment builds.
EXPECTED = 'd0907d4384bcaf66ba568c51a9fe202401b0d6382d65a80a811b52acbaea459e'
LAGS = (1000, 8333, 16667, 33333, 50000)
CALLBACK = (0, 2000, 12000)
DEADLINES = (130000, 145000, 160000, 180000, 240000, 252000, 302000)
WAIT = 120000
MODES = ('accepted', 'retry refused', 'lock busy', 'client gone')


def predict(candidate, mode, lag, callback, release):
    # First sleep ends on completion or timeout. Ties wake before the deadline.
    decision = min(WAIT, release) + callback
    deferred = candidate and mode < 2 and release > decision
    second = decision + (lag if deferred else 0)
    worker = deferred and mode == 0
    stop = min(max(second, release), second + WAIT)
    locked = 0 if worker else stop - second
    return [mode, lag, callback, release, int(release <= stop), 1 + int(worker),
            locked, stop, int(deferred)]


def model():
    return [[predict(k, *args) for args in product(range(4), LAGS, CALLBACK,
                                                   range(1000, 320001, 1000))]
            for k in (False, True)]


def verify(rows, path=None):
    blob = json.dumps(rows, separators=(',', ':')).encode()
    if path is not None and Path(path).read_bytes() != blob:
        raise ValueError('local fragment results differ')
    if sha256(blob).hexdigest() != EXPECTED:
        raise ValueError('frozen fragment comparison failed')


def score(rows):
    result = []
    for mode, name in enumerate(MODES):
        pairs = [(a,b) for a,b in zip(*rows, strict=True) if a[0] == mode]
        if len(pairs) != 4800 or any(a[:4] != b[:4] for a,b in pairs):
            raise ValueError('unpaired workload')
        stats = []
        for v in zip(*pairs):
            stats.append(dict(completed=sum(x[4] for x in v),
                              slept=sum(x[6] > 0 for x in v),
                              max_sleep=max(x[6] for x in v),
                              max_elapsed=max(x[7] for x in v),
                              by=[sum(x[4] and x[7] <= d for x in v) for d in DEADLINES]))
        slower = sum(a[4] and b[4] and a[7] < b[7] for a,b in pairs)
        later = sum(not a[4] and b[4] and b[7] > 2*WAIT for a,b in pairs)
        result.append(dict(mode=name, baseline=stats[0], candidate=stats[1],
                           slower=slower, extra_after_240ms=later))
    return result


def main(path=None):
    rows = model()
    verify(rows, path)
    stats = score(rows)
    a,b = stats[0]['baseline'],stats[0]['candidate']
    if (a['by'][4], b['by'][4], stats[0]['extra_after_240ms'], stats[0]['slower'],
        b['slept'],stats[1]['candidate']['slept']) != (3600,3600,324,318,0,2606):
        raise ValueError('deadline comparison changed')
    if any(item['baseline'] != item['candidate'] for item in stats[2:]):
        raise ValueError('ineligible fallback changed')
    print('GATE_GRID_PASS 38400', 'local byte comparison' if path else 'frozen numeric digest',
          '240ms', a['by'][4], b['by'][4], 'slower', stats[0]['slower'])
    print(json.dumps(dict(deadlines=DEADLINES, results=stats), separators=(',', ':')))


if __name__ == '__main__':
    main(*sys.argv[1:])
