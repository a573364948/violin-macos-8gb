"""Host-only 6J reconstructed costs against stock Android DSI intervals (us).
Four independent cyclic windows: six swipes, ten swipes, sustained first
and second sections. Keep the two slow startup edges in window 2.
Phases reset per workload. No physical macOS frame or GPU claims.
"""
from bisect import bisect_right
from itertools import accumulate
from pathlib import Path
import hashlib
import json
import schedule6k

DIGEST = '87d66049cea651d557109c6e29b1dd67c5e29f02ee6f66a8bf1ef60d7c0ebdaf'


def digest(obj):
    return hashlib.sha256((json.dumps(obj, separators=(',', ':'))+'\n').encode()).hexdigest()


def validate(rows):
    if (type(rows) != list or len(rows) != 4 or
            any(type(a) != list or len(a) != n or
                any(type(x) != int or not 6500 <= x <= 21000 for x in a)
                for a, n in zip(rows, (690, 1133, 1059, 1106))) or digest(rows) != DIGEST):
        raise ValueError('invalid stock pacing fixture')


def indexed(seq):
    edges = list(accumulate(seq))
    cycle = edges[-1]
    edges.append(cycle + seq[0])

    def after(t):
        turns, rem = divmod(t, cycle)
        i = bisect_right(edges, rem)
        return turns*cycle + edges[i], turns*cycle + edges[i+1]
    return after


def cursor(seq):
    # Independent advancing reference. Queries are nondecreasing.
    i = edge = 0

    def after(t):
        nonlocal i, edge
        while edge <= t:
            edge += seq[i]
            i = (i+1) % len(seq)
        return edge, edge+seq[i]
    return after


def replay(tasks, after, mode):
    now = release = 0
    for prep, copy in tasks:
        ready = now + prep*10
        if mode != 'triple':
            ready = max(ready, release)
        submit = max(ready+copy*10, release)
        latch, drain = after(submit)
        release = (drain+9)//10*10
        yield submit, latch, release, latch-now
        now = release if mode == 'serial' else submit


def check(rows):
    validate(rows)
    for bad in [rows[:-1], rows[::-1], [rows[0][1:]]+rows[1:]] + [
            [[x]+rows[0][1:]]+rows[1:] for x in (None, True, 0, -1, 6928.0, 38400, 6999)]:
        try:
            validate(bad)
        except ValueError:
            continue
        raise AssertionError('mutant admitted')
    for seq in rows:
        a, b = indexed(seq), cursor(seq)
        for t in accumulate(seq*2):
            for delta in (-1, 0, 1):
                assert a(t+delta) == b(t+delta)
    # Inject a missing interrupt, keeping all subsequent timestamps unchanged.
    for seq in rows:
        t = seq[0]
        gap = [sum(seq[:2])]+seq[2:]
        assert indexed(gap)(0)[0] == indexed(seq)(0)[1]
        assert indexed(gap)(t) == indexed(seq)(t)


def search(rows):
    results = []
    for (style, order, speed), groups in schedule6k.varied():
        for window, periods in enumerate(rows):
            for phase in range(4):
                i = phase*len(periods)//4
                seq = periods[i:]+periods[:i]
                fast = indexed(seq)
                for mode in ('serial', 'staged', 'triple'):
                    elapsed = late = count = 0
                    for tasks in groups:
                        ticks = list(replay(tasks, fast, mode))
                        assert ticks == list(replay(tasks, cursor(seq), mode))
                        assert all(s < l < r for s, l, r, _ in ticks)
                        elapsed += ticks[-1][2]
                        late += sum(d*30 > 1000000 for _, _, _, d in ticks)
                        count += len(ticks)
                    assert count == 1769
                    results.append([style, order, speed, window, phase, mode, elapsed, late])
    return results


def ranking(results, windows):
    scores = []
    for speed in (1000, 1500, 2000):
        for mode in ('serial', 'staged', 'triple'):
            cases = [r for r in results if r[2] == speed and r[5] == mode and r[3] in windows]
            assert len(cases) == 32*len(windows)
            scores.append((max(r[7] for r in cases), max(r[6] for r in cases), speed, mode))
    return sorted(scores)


if __name__ == '__main__':
    assert __debug__
    stock = json.loads(Path(__file__).with_name('stock6k.json').read_bytes())
    check(stock)
    grid = search(stock)
    assert len(grid) == 1152
    assert digest(grid) == '1e1acef2c2bee2debab09388f33177eadc260f6fadfd9463f7b174acd5e85acf'
    print('CADENCE6K', len(grid), digest(grid))
    for windows in ([0], [1, 2, 3]):
        print('CADENCE6K_WORST', windows, ranking(grid, windows))
