"""Count setup completions across arrival jitter. No prediction of screen success.
Hold the 135 s bound, 85 s trial and >=22 s first-frame allowance fixed.
Synthetic arrivals vary by -25 to +6 s around the five recorded observations.
"""
from window6j import NS,MS,STEP,setup
from itertools import product
from pathlib import Path
from time import perf_counter
from statistics import median
import json,sys
GRID=tuple(product(range(22,29),range(200,351,10)))
LAGS=(0,121,250,500,800,900,1000)
POLL=4*STEP

def inputs():
    rows=json.loads(Path(__file__).with_name('window6j.json').read_bytes())
    return [(a,p) for (a,p,_),_ in rows]

def reference(rows):
    # Advance each clock separately. An anchor on the final sleep is too late.
    scores=[]
    for delay,tries in GRID:
        count=0
        for a,p in rows:
            for jitter in range(-25,7):
                start=a+jitter*NS
                if start<0:continue
                t=start-delay*NS
                n=0
                while t<p and n<tries:
                    t+=POLL
                    n+=1
                if n>=tries:continue
                for lag in LAGS:
                    now=t+120*MS
                    good=0
                    for _ in range(32):
                        if now>=950*MS:break
                        good=good+1 if now-t>=lag*MS else 0
                        if good==2:
                            count+=1
                            break
                        now+=STEP
        scores.append(count)
    return scores

def sweep(rows):
    # Reuse readiness across all polling limits and delays. Delay and jitter
    # are whole seconds, preserving the 100 ms polling phase for early starts.
    scores=[0]*len(GRID)
    for a,p in rows:
        early=p+(a-p)%POLL
        def weight(t):
            return sum(setup(t,p,lag*MS,0,1) is not None for lag in LAGS)
        common=weight(early)
        late=weight(a%NS) if a%NS>=p else 0
        for i,(delay,tries) in enumerate(GRID):
            # Count integer jitters with nonnegative start and reachable anchor.
            low=max(-25,(max(0,delay*NS+p-(tries-1)*POLL)-a+NS-1)//NS)
            end=min(7,(delay*NS+p-a+NS-1)//NS)
            scores[i]+=common*max(0,end-low)
            if -25<=delay-a//NS<=6:scores[i]+=late
    return scores

def best(scores):
    return max(zip(scores,GRID),key=lambda x:(x[0],-x[1][0],-x[1][1]))

def main():
    assert __debug__
    rows=inputs()
    if sys.argv[1:]:
        print(json.dumps({'reference':reference,'sweep':sweep}[sys.argv[1]](rows)))
        return
    assert len(rows)==5 and all(0<=p<NS for _,p in rows)
    for r in rows+[(0,0),(28*NS,0),(28*NS+950*MS,1),(27*NS,999*MS)]:
        assert sweep([r])==reference([r]),r
    # Leave an entire boot out. Perturbations of the same boot stay together.
    folds=[]
    for i in range(len(rows)):
        _,key=best(sweep(rows[:i]+rows[i+1:]))
        held=sweep(rows[i:i+1])
        folds.append((key,held[GRID.index(key)],held[GRID.index((28,250))]))
    assert all(k==(28,280) and n>old for k,n,old in folds)
    assert sum(len(LAGS) for a,_ in rows for j in range(-25,7) if a+j*NS>=0)==1036
    print('SETUP6J_FOLDS synthetic only, 1036 per setting',folds)
    slow=[];fast=[]
    for _ in range(5):
        t=perf_counter()
        ref=reference(rows)
        u=perf_counter()
        scores=sweep(rows)
        v=perf_counter()
        assert scores==ref
        slow.append(u-t)
        fast.append(v-u)
    import subprocess
    cold={'reference':[],'sweep':[]}
    for i in range(3):
        for name in (list(cold) if i%2==0 else list(cold)[::-1]):
            t=perf_counter()
            output=subprocess.check_output([sys.executable,'-B',__file__,name],timeout=8)
            assert json.loads(output)==ref
            cold[name].append(perf_counter()-t)
    a,b=map(median,cold.values())
    print('SETUP6J_PROCESS ms',round(a*1000,3),round(b*1000,3),'ratio',round(a/b,2))
    assert best(scores)==(596,(28,280)) and scores[GRID.index((28,250))]==537
    print('SETUP6J_PASS',len(scores),'settings',best(scores),'current',scores[GRID.index((28,250))],
          'in_process_ms',round(median(slow)*1000,3),round(median(fast)*1000,3),
          'ratio',round(median(slow)/median(fast),2))

if __name__=='__main__':main()
