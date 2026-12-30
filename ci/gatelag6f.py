"""Synthetic retry scheduling. No device timings, renderer or real worker threads."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
from gategrid6f import LAGS, CALLBACK, WAIT, predict
from lab6e import check

EXPECTED = 'b2d372cc17695520b0645cbb49bc210f329a741bd101928662455dc0254452d0'
LIMITS = (130000, 160000, 180000, 240000)


def timing(active, mode, dispatch, back, lag, callback, release):
    base = predict(active, mode, lag, callback, release)
    ok, offers, sleep, stop, deferred = base[4:]
    if offers == 2:
        start = WAIT + callback + lag + dispatch
        stop = min(max(start, release), start + WAIT) + back
        # Completion after worker timeout but before callback can still allow CPU recovery.
        ok = int(release <= stop)
    return [mode, dispatch, back, lag, callback, release, ok, offers, sleep, stop, deferred]


def workload(path=None):
    rows = [[timing(k, *args) for args in product(range(2), CALLBACK, CALLBACK,
             (0,)+LAGS, CALLBACK, range(1000, 320001, 1000))] for k in (False, True)]
    data = json.dumps(rows, separators=(',', ':')).encode()
    check(sha256(data).hexdigest() == EXPECTED, 'changed scheduling model')
    if path:
        check(Path(path).read_bytes() == data, 'local host fragment results differ')
    return rows


def groups(rows):
    # Mode and dispatch delays are not available at the initial decision.
    table = {}
    for a,b in zip(*rows, strict=True):
        check(a[:6] == b[:6], 'unpaired')
        mode,d,h,lag,c,w,ok,offers,sleep,end,deferred = b
        if not lag:
            continue  # zero is a lower-bound control only
        key = mode,d,h,lag,c
        g = table.setdefault(key, [0]*10)
        g[0] += a[8]-sleep
        g[1] += bool(a[6] and ok and end > a[9])
        g[2] += ok-a[6]
        g[3] += int(offers == 2 and ok and w > 2*WAIT+c+lag+d)
        g[4] += deferred
        g[5] += 1
        for i,limit in enumerate(LIMITS,6):
            g[i] += bool(a[6] and a[9] <= limit and not (ok and end <= limit))
    check(len(table)==270 and all(v[5]==320 for v in table.values()), 'coverage')
    return table


def search(table, delays):
    # Limit only estimated time from initial request to the next refresh.
    # Estimates equal realized lags here. This is optimistic even before jitter.
    caps = sorted({0} | {WAIT+c+lag for c,lag in product(CALLBACK,LAGS)})
    result = []
    for cap in caps:
        picked = [v for (_,d,h,lag,c),v in table.items()
                  if d in delays and h in delays and WAIT+c+lag<=cap]
        totals = [sum(x) for x in zip(*picked)] if picked else [0]*10
        result.append(dict(cap=cap, sleep_saved_us=totals[0], slower=totals[1],
                           net_completed=totals[2], cpu_recovery=totals[3],
                           deferred=totals[4], missed=totals[6:]))
    return result


def analyze(rows):
    t = groups(rows)
    profiles = [search(t, delays) for delays in (CALLBACK[:1],CALLBACK[:2],CALLBACK)]
    # Each chosen policy must preserve every previously on-time case at every limit.
    winners = [max((i for i,r in enumerate(p) if not any(r['missed'])),
                   key=lambda i:p[i]['sleep_saved_us']) for p in profiles]
    check(winners[0] > 0 and winners[1:] == [0,0], 'decision change')
    check(profiles[2][winners[0]]['missed'][-1] > 0, 'held-out delay')
    check(profiles[0][-1]['slower']==636 and profiles[0][-1]['net_completed']==648,
          'legacy comparison')
    check(all(v[3]==0 for (mode,d,h,lag,c),v in t.items() if mode or not h), 'recovery')
    # Boundary releases distinguish CPU recovery from a second synchronous sleep.
    for d,h,lag,c in product(CALLBACK,CALLBACK,LAGS,CALLBACK):
        q = 2*WAIT+c+lag+d+h
        for delta in (-1,0,1):
            v = timing(True,0,d,h,lag,c,q+delta)
            check(v[6]==(delta<=0) and not v[8] and v[9]==min(q,q+delta+h),
                  'callback boundary')
    # Independent witness for every delay bin: a write finishing at 240ms.
    # A callback 2ms later loses the original 240ms deadline in all 15 bins.
    witnesses = 0
    for lag,c in product(LAGS,CALLBACK):
        a,b = [timing(k,0,0,2000,lag,c,240000) for k in (False,True)]
        check(a[6] and b[6] and a[9]==240000 and b[9]==242000, 'paired witness')
        witnesses += 1
    return dict(witnesses=witnesses, limits=LIMITS, profiles=profiles, winners=winners)


if __name__ == '__main__':
    report = analyze(workload(*sys.argv[1:]))
    picks = [p[i]['cap'] for p,i in zip(report['profiles'],report['winners'])]
    print('GATE_SEARCH_PASS 207360 rows', len(report['profiles'][0]), 'thresholds',
          picks, report['witnesses'], 'witnesses, delayed misses', report['profiles'][2][report['winners'][0]]['missed'])
