"""Check exact distributions and compare repeated complete archive-to-JSON runs."""
import io
import json
from pathlib import Path
import random
from statistics import median
import time
from sweep6e import compiled,prepare,reports,serve
from sim6e import simulate,waits,metrics
from lab6e import check

HISTORY=Path(__file__).with_name('history.json')


def validate(fn):
    archive=json.loads(HISTORY.read_bytes())
    train=[waits(s) for s in archive['sessions'][:31] if s[1][0]]
    cases=[train,[[0]],[ [0]*31+[1001],[0]*159+[101] ],
           [[0,1,100,999,1000,3600000],[9],[1,2],[9,9,9]],
           [[17]*3,[17]*4,[17]*7],[[0,0,1,1],[1000,2000]]]
    for case in cases:
        draw=prepare(fn,case)
        for seed in (0,6041,2**40+3):
            rng=random.Random(seed)
            rows=[metrics([v for i in rng.choices(range(len(case)),k=7) for v in case[i]])
                  for _ in range(500)]
            check(json.dumps(rows)==json.dumps(draw(seed)),'draw sequence')
            columns=[sorted(col) for col in zip(*rows)]
            expected=[list(map(median,columns)),[[c[24],c[474]] for c in columns]]
            check(json.dumps(expected)==json.dumps(draw(seed,True)),'summary ranks')
    out=io.StringIO()
    serve(fn,['6041 2','6100 3'],out)
    check(out.getvalue().splitlines()==[json.dumps(simulate(archive,k),separators=(',',':'))
          for k in (6041,6042,6100,6101,6102)],'server batch boundaries')
    print('SWEEP_EXACT_PASS',len(cases)*1500,'draws')


def repeated(fn,count=100,rounds=3):
    times=[[],[]]
    seeds=range(6041,6041+count)
    expected=None
    for i in range(rounds):
        for mode in ((0,1) if i%2==0 else (1,0)):
            t=time.perf_counter()
            d=json.loads(HISTORY.read_bytes())
            rows=reports(fn,d,seeds) if mode else (
                json.dumps(simulate(d,seed),separators=(',',':')) for seed in seeds)
            data=('\n'.join(rows)+'\n').encode()
            times[mode].append(time.perf_counter()-t)
            if expected is None:
                expected=data
                check(len(data.splitlines())==count,'report count')
            check(data==expected,'repeated batch mismatch')
    a,b=map(median,times)
    print('SWEEP_WARM_PASS',count,'seeds',rounds,'rounds',len(expected),'bytes',
          round(a,6),'s reference',round(b,6),'s compiled',round(a/b,2),'x')


if __name__=='__main__':
    t=time.perf_counter()
    with compiled() as fn:
        print('SWEEP_BUILD_MS',round((time.perf_counter()-t)*1000,2))
        validate(fn)
        repeated(fn)
