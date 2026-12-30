"""Predict 6E successful job time from matching 6D slots, never across slots."""
import json
from pathlib import Path
from statistics import median
from copy import deepcopy
from lab6e import HZ, PLAN, check, check_times
from history import replay_window


def score(train, test, slot, kind):
    def values(runs):
        rows = [r[kind][slot] for r in runs if r[kind]]
        index = 8 if kind == 2 else 6
        times = [row[index]*1000/HZ/row[4] for row in rows if row[4]]
        return times, sum(row[4] for row in rows), sum(row[5] for row in rows)
    old, _, _ = values(train)
    new, ok, failed = values(test)
    result = dict(slot=slot, workers=PLAN[slot], train_n=len(old), test_n=len(new),
                  ok=ok, failed=failed, predicted_ms=median(old) if old else None,
                  observed_ms=median(new) if new else None, mdape=None, worst_ape=None)
    if kind == 2:
        # Worker maxima can come from different bands. Do not sum them.
        def phases(runs):
            rows = [run[2][slot] for run in runs if run[2][slot][4]]
            return {key:median(row[i]*1000/HZ/row[4] for row in rows) if rows else None
                    for i,key in enumerate(('lease','max_flush','max_convert','present'),10)}
        result.update(train_phase_ms=phases(train), test_phase_ms=phases(test))
    if old and new:
        errors = [100*abs(median(old)/v-1) for v in new]
        result.update(mdape=median(errors), worst_ape=max(errors))
    return result


def compare(train, test):
    check(len(train)==7 and len(test)<=6, 'cohort size')
    for cohort, width in ((train,7),(test,8)):
        for run in cohort:
            replay_window(run)
            check(len(run)==width and run[6]==HZ and (width==7 or run[7][0]==1), 'cohort clock')
            for kind, index in ((2,8),(3,6)):
                for row in run[kind]:
                    check(row[4]==0 or row[index]>0, 'zero duration')
    return {name:[score(train,test,i,k) for i in range(4)]
            for name,k in [('display',2),('memory',3)]}


def tests(train):
    # Exact boundary ticks at 60 and 30 Hz are on time. Keep the measured peak.
    for durations in ([1,640000],[640001,1280000],[640000,1280000,2000000],[2000000]*2):
        check_times(len(durations),sum(v>640000 for v in durations),
                    sum(v>1280000 for v in durations),sum(durations),max(durations))
    for bad in (2000000+640001,2000000+640000+1280000+1):
        try:
            check_times(3,2,1,bad,2000000)
        except ValueError:
            continue
        raise AssertionError('impossible sum accepted')
    # Copy a populated slot. Simulated holdouts never enter the published scores.
    run=deepcopy(next(r for r in train if r[2][0][4] and r[3]))
    run.append([1,0,[[0]*4 for _ in range(3)],[0]*9,[]])
    baseline=compare(train,[run])
    changed=deepcopy(run)
    changed[2][0][8]*=2
    changed[2][0][9]*=2
    diff=compare(train,[changed])
    a,b=baseline['display'][0],diff['display'][0]
    check(a['predicted_ms']==b['predicted_ms'] and b['observed_ms']==2*a['observed_ms'],'leak')
    check(diff['memory']==baseline['memory'] and diff['display'][1:]==baseline['display'][1:], 'isolation')
    empty=deepcopy(run)
    empty[2][0][3:]=[1,0,1]+[0]*8
    missing=compare(train,[empty])['display'][0]
    check(missing['test_n']==0 and missing['failed']==1 and missing['mdape'] is None,'no jobs')
    for k in (6,7):
        bad=deepcopy(run)
        if k==6:
            bad[k]=24000000
        else:
            bad[k][0]=0
        try:
            compare(train,[bad])
        except ValueError:
            continue
        raise AssertionError('accepted clock drift')


def main():
    usb=json.loads(Path(__file__).with_name('history.json').read_bytes())['usb']
    train=usb[5:12]
    tests(train)
    report=compare(train,usb[12:18])
    print('DISPLAY_TRANSFER_PASS',json.dumps(report,separators=(',',':')))
    return report


if __name__=='__main__':
    main()
