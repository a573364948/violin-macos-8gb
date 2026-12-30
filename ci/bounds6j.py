"""Exact marginal bounds from counts and elapsed microseconds, not an empirical CDF.
Every worker completion is a nonnegative integer. No invented per-task cap.
"""
import json,statistics,sys,time,subprocess
from pathlib import Path
from test_journal6j import render,decode,intervals,check

def span(n,t,lo,hi):
    if not n:
        if t:raise ValueError('positive sum without observations')
        return (0,0)
    if hi is None:return (int(t>n*(lo-1)),min(n,t//lo))
    # At most one observation needs to absorb arbitrary excess above hi.
    upper=min(n,t//lo) if lo else n
    if t>n*hi:upper=min(upper,n-1)
    if lo==0:lower=max(0,n-t//(hi+1))
    else:
        # For an interior bucket use zeros plus a single large value, or
        # distribute below lo. If neither works one observation is forced.
        lower=int(n*(lo-1)<t<=hi)
    return lower,upper

def analytic(n,t,edges):
    return tuple(span(n,t,lo,hi) for lo,hi in zip((0,edges[0]+1,edges[1]+1,edges[2]+1),(*edges,None)))

def brute(n,t,edges):
    # Direct enumeration of every four-way partition, independent of span.
    x,y,z=edges
    low=[n]*4
    high=[0]*4
    for a in range(n+1):
        for b in range(n-a+1):
            for c in range(n-a-b+1):
                d=n-a-b-c
                if t<b*(x+1)+c*(y+1)+d*(z+1):continue
                if not d and t>a*x+b*y+c*z:continue
                for i,v in enumerate((a,b,c,d)):
                    if v<low[i]:low[i]=v
                    if v>high[i]:high[i]=v
    return tuple(zip(low,high))

def inputs():
    data=[]
    for suffix in 'hi':
        boots=json.loads(Path(__file__).with_name('archive6'+suffix+'.json').read_bytes())['boots']
        for case in boots:
            if not isinstance(case,dict):continue
            n=t=0
            seq=[]
            for line in render(case).splitlines():
                if b' event=writerdiag ' not in line:continue
                d=decode(line)
                m=d['ended']+d['aborted']
                u=d['tailus']
                check(n<=m and t<=u,'regression')
                seq.append((m-n,u-t))
                n,t=m,u
            check(len(seq)==3,'missing')
            data.append(seq)
    check(len(data)==11,'complete archives including persistent boot')
    return data

def search(rows,fn):
    # Keep the deployed cutoffs among the alternatives. Minimize ambiguity
    # subject to broad middle bands. This does not tune any driver deadline.
    # Adjacent cutoffs alone determine each marginal. Reuse the sum for
    # other grids sharing these two boundaries, only within this invocation.
    from functools import lru_cache
    @lru_cache(maxsize=None)
    def width(lo,hi):
        total=0
        for boot in rows:
            for n,t in boot:
                a,b=span(n,t,lo,hi)
                total+=b-a
        return total
    out=[]
    for x in range(60,181,10):
        for y in range(300,701,25):
            for z in range(800,1201,50):
                edges=(x*1000,y*1000,z*1000)
                if fn is analytic:
                    u,v,w=edges
                    out.append([x,y,z,width(0,u),width(u+1,v),width(v+1,w),width(w+1,None)])
                    continue
                widths=[0]*4
                for boot in rows:
                    for n,t in boot:
                        for i,(a,b) in enumerate(fn(n,t,edges)):
                            widths[i]+=b-a
                out.append([x,y,z,*widths])
    return out

def main():
    rows=inputs()
    if sys.argv[1:]:
        print(json.dumps(search(rows,{'brute':brute,'analytic':analytic}[sys.argv[1]])))
        return
    for n in range(1,9):
        for t in range(n*13+2):
            check(brute(n,t,(2,6,12))==analytic(n,t,(2,6,12)),'integer boundary')
    for boot in rows:
        for n,t in boot:
            actual=tuple((min(col),max(col)) for col in zip(*intervals(n,t)))[:4]
            check(actual==analytic(n,t,(120000,500000,1000000)),'live bounds')
    results=[]
    times={name:[] for name in ('brute','analytic')}
    for i in range(3):
        for name in (list(times) if i%2==0 else reversed(times)):
            start=time.perf_counter()
            raw=subprocess.check_output([sys.executable,'-B',__file__,name],timeout=12)
            scores=json.loads(raw)
            times[name].append(time.perf_counter()-start)
            if not results:results=scores
            check(scores==results and len(scores)==1989,'full search')
    a,b=[statistics.median(v) for v in times.values()]
    print('BOUNDS6J_PASS 33 intervals 1989 grids all equal, new process ms',round(1000*a,3),round(1000*b,3),'ratio',round(a/b,2))
if __name__=='__main__':main()
