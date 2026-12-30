"""Host-only, fixed 1440x900 mock. Never use to accept device evidence.
Inputs: 6I first observation, anchor lag and peak operation (ns).
Inject the peak at first movement, not a claim about its observed position.
Golden decisions and visible moves from independent draft f8aec3b8 simulation.
"""
import json, math
from pathlib import Path
from functools import lru_cache
from collections import Counter
NS=10**9
MS=10**6
STEP=25*MS
SPAN=20*NS

def scenarios(a,p,peak):
    yield a,p,0,0,peak
    for lag in (0,119,120,121,150,250,500,1000,5000):
        yield a,p,lag*MS,0,0
    for arrival in (0,3,4,32,33):
        yield arrival*NS,p,0,0,0
    for cost in (1,8,25,100,125):
        yield a,p,0,cost*MS,0

def setup(a,p,lag,delay=28,tries=250):
    t=a-delay*NS
    polls=max(0,(p-t+4*STEP-1)//(4*STEP))
    if polls>=tries:return None
    t+=polls*4*STEP
    # Initial setup takes 120 ms. Two consecutive positive samples.
    wait=max(0,(lag-120*MS+STEP-1)//STEP)
    t+=120*MS+(wait+1)*STEP
    return t if wait+1<32 and t<950*MS else None

@lru_cache(maxsize=65536)
def position(t):
    angle=0 if t>=19750*MS else math.tau*t/(19750*MS)
    return (int(848*(.5+.46*math.sin(3*angle))+.5),
            int(548*(.5+.45*math.cos(2*angle))+.5))

def slot(t,cost,stall):
    # Entry phase of first callback relative to this slot. On these profiles
    # the final requested position is stationary before the next slot.
    old=position(0)
    n=last=gap=first=0
    while t<SPAN-100*MS:
        new=position(t)
        if new!=old:
            old=new
            t+=cost+stall
            stall=0
            if not n:first=t
            gap=max(gap,t-last)
            last=t
            n+=1
        t+=STEP
    assert old==position(0) and t<SPAN+STEP
    return n,last-first>=19*NS and max(gap,SPAN-last)<=NS,t%STEP

def predict(case,run):
    a,p,lag,cost,stall=case
    t=setup(a,p,lag)
    # The mock also charges the initial positioning before orderFront.
    if t is None or t+cost>=950*MS:return [1]
    t+=cost
    phase=t%STEP
    counts=[]
    passed=True
    for _ in range(4):
        count,ok,phase=run(phase,cost,stall)
        passed &= ok
        counts.append(count)
        stall=0
    return [0 if passed else 2]+counts

def evaluate(rows,shared):
    run=lru_cache(maxsize=256)(slot) if shared else slot
    return [predict(case,run) for inputs,_ in rows for case in scenarios(*inputs)]

def main():
    assert __debug__
    rows=json.loads(Path(__file__).with_suffix('.json').read_bytes())
    expected=[v for _,batch in rows for v in batch]
    assert len(rows)==5 and all(len(b)==20 for _,b in rows)
    assert Counter(r[0] for r in expected)=={0:67,1:30,2:3}
    for shared in (False,True):
        position.cache_clear()
        actual=evaluate(rows,shared)
        for i,(a,b) in enumerate(zip(actual,expected,strict=True)):
            assert a==b,(i,a,b)
    print('WINDOW6J_PASS 100 synthetic cases, 30 setup and 3 coverage failures, 280 slot counts')

if __name__=='__main__':main()
