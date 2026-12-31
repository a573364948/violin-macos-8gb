"""Find the same minimum speed on a 0.001x grid. Compare with early exit scan."""
import json,statistics,subprocess,sys,time
import budget6k as b

def scan(group,fps,allowed):
    best=None
    last=max(1000,(max(d.peak for d in group)*fps*1000+b.HZ-1)//b.HZ)
    for speed in range(1000,last+1):
        t=b.HZ*speed//(fps*1000)
        lo=hi=0
        for d in group:
            a,z=d.misses(t)
            lo+=a
            hi+=z
        if lo<=allowed and best is None:best=speed
        if hi<=allowed:return best,speed
    raise AssertionError('grid exhausted')

def load():
    runs=[b.decode(w) for w in b.archived()]
    return [[g[i] for g in runs for i in slots] for slots in ((0,3),(1,2))]

def run(groups,fn):
    return [[sum(d.count for d in g),fps,*fn(g,fps,sum(d.count for d in g)//20)]
            for g in groups for fps in (24,30,60)]

def bench():
    assert __debug__
    methods={'scan':scan,'binary':b.search}
    groups=load()
    if len(sys.argv)>1:
        print(json.dumps(run(groups,methods[sys.argv[1]])))
        return
    expected=[[1769,24,1000,1831],[1769,30,1192,2289],[1769,60,2384,4578],
              [1047,24,1710,2704],[1047,30,2138,3380],[1047,60,4275,6759]]
    for mode in ('resident','process'):
        times={k:[] for k in methods}
        for i in range(5):
            for k in (list(methods) if i%2==0 else reversed(methods)):
                start=time.perf_counter()
                if mode=='resident':out=run(groups,methods[k])
                else:out=json.loads(subprocess.check_output([sys.executable,'-B',__file__,k],timeout=20))
                times[k].append(1000*(time.perf_counter()-start))
                assert out==expected
        x,y=map(statistics.median,times.values())
        print('SEARCH6K_PASS',mode,'6 queries, median ms',round(x,4),round(y,4),'ratio',round(x/y,2))
if __name__=='__main__':bench()
