"""Offline replay of numeric projections only. No driver calls or device access."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys
from test_windows import RAW, PLAN, assess
from test_replay import budget


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pair(events):
    pending, intervals, errors = {}, [], []
    for t, key in events:
        if key == 0:
            errors.append(t)
        elif key > 0:
            require(key not in pending, "ambiguous input")
            pending[key] = t
        else:
            begin = pending.pop(-key, None)
            require(begin is not None and begin <= t, "orphan or reversed wait")
            intervals.append((begin, t))
    spans = [b-a for a, b in intervals]
    near = [(b-a, b-t) for t in errors for a, b in intervals if a <= t <= b]
    return [len(spans), median(spans) if spans else None, max(spans, default=None),
            len(pending), len(errors)], near, spans


def replay_window(run):
    require(len(run) in (7,8), "USB layout")
    raw, packets, screen, memory, snapshots, reason, configured = run[:7]
    if len(run)==8:
        from lab6e import validate_projection
        validate_projection(run[7])
    require(len(screen) == 4 and packets >= 6 and raw == RAW, "clock or coverage")
    inputs = []
    for i, (slot, n, hz, jobs, ok, failed, slow60, slow30, ticks, longest, *phases) in enumerate(screen):
        require(slot == i and n == PLAN[i] and hz == raw, "slot or timebase")
        require(0 <= slow30 <= slow60 <= ok and ok+failed == jobs, "counter mismatch")
        require(longest <= ticks <= longest*ok and max(phases) <= ticks, "tick totals")
        require((longest*60 > raw) == bool(slow60) and (longest*30 > raw) == bool(slow30),
                "deadline inconsistent with longest")
        inputs.append((n, hz, jobs, ok, failed))
    # Zero is an optimistic first-frame delay. This checks eligibility only.
    eligible = assess(configured, 0, inputs)
    if configured != raw:
        require(not eligible and not any(r[3] for r in screen) and not memory and reason == 1,
                "disabled sampler produced data")
    if memory:
        require(len(memory) == 4, "partial memory series")
        for i, (slot, n, hz, jobs, ok, fail, ticks, longest, size) in enumerate(memory):
            require(slot == i and n == PLAN[i] and hz == raw and jobs == ok+fail and
                    size == 3200*256*4 and longest <= ticks <= longest*ok, "memory control")
    require(bool(snapshots), "missing sync")
    for prev, curr in zip(snapshots, snapshots[1:]):
        require(all(x <= y for x, y in zip(prev, curr, strict=True)), "counter reversal")
    return eligible and (len(run)==7 or bool(run[7][1]))


def validate_trial(trial):
    kind, mask, slot_known, fbe_known, rows = trial
    require(mask == 15 and (slot_known or fbe_known), "insufficient final evidence")
    require(all(a[0] <= b[0] for a,b in zip(rows, rows[1:])), "timeline reversal")
    tags = [v for _, v in rows]
    if kind == 1:
        require(not tags, "no event journal expected")
    elif kind == 2:
        require(tags[0] == 7 and 1 not in tags, "restore-only path")
    else:
        require(tags[0] == 1 and tags.count(1) == 1, "duplicate or missing launch")
    if 4 in tags:
        require(2 in tags and tags.index(4) < tags.index(2), "timeout is not a return")


def rejected(fn, obj):
    try:
        fn(obj)
    except ValueError:
        return
    raise AssertionError("corrupt fixture accepted")


def main(path):
    d = json.loads(path.read_text())
    require(len(d["trials"]) >= 24 and len(d["guards"]) >= 58 and
            len(d["sessions"]) >= 38 and len(d["usb"]) >= 12, "lost history")
    for trial in d["trials"]:
        validate_trial(trial)
        for bit in range(4):
            rejected(validate_trial, [trial[0], 15 ^ (1 << bit), *trial[2:]])
        if trial[0] in (0, 3):
            rejected(validate_trial, trial[:4]+[trial[4]+[trial[4][-1][:1]+[1]]])
    require(len(d["controls"]) >= 6 and all(d["controls"]), "early controls")
    for count, intent, ack, restored in d["guards"]:
        require(count >= intent+ack and intent == ack and restored in (0,1), "receipt imbalance")
    results, overlap = Counter(), []
    segments = [[], [], []]
    for i, (events, expected) in enumerate(d["sessions"]):
        observed, near, spans = pair(events)
        segments[0 if i < 31 else 1 if i < 38 else 2].extend(spans)
        require(observed == expected, "session differs from independent offline parser")
        results.update(pairs=observed[0], opened=observed[3], errors=observed[4])
        overlap.extend(near)
    require(results["pairs"] >= 2767 and results["opened"] >= 1 and
            {(1996,1),(1999,1),(1995,1)} <= set(overlap), "lost tail cases")
    for label, waits in zip(("before_6d","held_out_6d","later"), segments):
        if waits:
            waits.sort()
            print(label, "n median p95 max >=100ms >=1s", len(waits), median(waits),
                  waits[(len(waits)*95-1)//100], max(waits), sum(t>=100 for t in waits),
                  sum(t>=1000 for t in waits))
    require([len(s) for s in segments[:2]] == [2030,737], "holdout shifted")
    rejected(pair, [[2,1],[1,-1]])
    rejected(pair, [[0,1],[0,1]])
    rejected(pair, [[1,-1]])
    for run in d["usb"]:
        eligible = replay_window(run)
        results.update(eligible=int(eligible), packets=run[1], memory=sum(r[4] for r in run[3]),
                       wrong_clock=int(run[6] != run[0]), diagnostics=int(len(run)==8))
        for row in run[2]:
            results.update(ok=row[4], failed=row[5], over60=row[6], over30=row[7])
        for i in range(4):
            rejected(replay_window, run[:2]+[run[2][:i]+run[2][i+1:]]+run[3:])
    require(results["wrong_clock"] >= 5 and results["memory"] >= 168 and
            results["ok"] >= 638 and results["over30"] >= 617, "lost device cases")
    for workers, hz, lease, mapping, flush, convert, present, total, cumulative in d["frames"]:
        require(hz == RAW and workers in PLAN and max(lease,mapping,flush,convert,present) <= total,
                "frame timing")
        require(budget([total])[2] == (int(total*60 > hz), int(total*30 > hz)), "budget")
    require(len(d["frames"]) >= 13 and len(d["markers"]) >= 26 and
            any(panic and reset for _,_,panic,reset,_,_ in d["markers"]), "console coverage")
    require(len(d["ips"]) >= 61 and sum(p == 2 for p,_,_ in d["ips"]) >= 33, "IPS coverage")
    for proc, exc, term in d["ips"]:
        require((proc == 0 and not exc and not term) or
                (proc in (1,2) and exc in (1,2,3) and term in (1,2,3)), "unknown report")
    print("HISTORY_PASS", {k:len(v) for k,v in d.items()}, dict(results), "overlap_ms", overlap)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name("history.json"))
