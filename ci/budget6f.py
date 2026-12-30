"""Find combinations of required cost reductions, not hardware settings."""
import json,statistics,sys,time
from pathlib import Path
from lab6e import check,HZ

def data(groups,slot):
    rows=[]
    for w in groups:
        r=w[slot]
        index,workers,hz,jobs,n,failed,slow60,slow30,total,peak,lease,*_=r
        check(index==slot and workers==(4,2,2,4)[slot] and hz==HZ and jobs==n+failed and 0<=lease<=total,'input')
        if n:rows.append((lease,total-lease,n*hz))
    check(rows,'empty slot')
    return rows

def full(rows,fps):
    # Smallest whole percentage cut in non-lease time that meets every group mean.
    return [next((b for b in range(101)
                  if all(fps*((100-a)*lease+(100-b)*other)<=100*budget
                         for lease,other,budget in rows)),101) for a in range(101)]

def direct(rows,fps):
    curve=[0]*101
    for lease,other,budget in rows:
        left=fps*100*(lease+other)-100*budget
        step=fps*lease
        unit=fps*other
        for a in range(101):
            if left<=0:break
            b=min(101,(left+unit-1)//unit) if unit else 101
            if b>curve[a]:curve[a]=b
            left-=step
    return curve

def run(fn,groups):
    report=[]
    for slot in (0,1):
        rows=data(groups,slot)
        for fps in (30,60):
            curve=fn(rows,fps)
            report.append([slot,fps,len(rows),curve])
    return json.dumps(report,separators=(',',':'))

def bench(groups):
    for case in [[(1,0,1)],[(0,1,1)],[(3,1,241)],[(3,7,300),(10,3,99)],[(0,0,1)]]:
        check(full(case,30)==direct(case,30),'endpoint')
    times={full:[],direct:[]}
    for n in range(7):
        for fn in ([full,direct] if n%2 else [direct,full]):
            start=time.perf_counter_ns()
            out=run(fn,groups)
            times[fn].append(time.perf_counter_ns()-start)
            if fn is direct:fast=out
            else:slow=out
        check(fast==slow,'outputs')
    a,b=[statistics.median(times[fn]) for fn in (full,direct)]
    print('BUDGET_PASS',len(fast),'bytes',a/1e6,b/1e6,'ms',round(a/b,2),'x')
    for slot,fps,n,curve in json.loads(fast):
        print(slot,fps,n,curve[::25])

if __name__=='__main__':
    base=json.loads((Path(__file__).with_name('history.json')).read_bytes())['usb'][12:18]
    bench([r[2] for r in base])
