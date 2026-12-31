"""Enumerate distinct duration sets and compare every possible integer cutoff."""
from itertools import combinations_with_replacement
import budget6k as b
from deadlines6j import solve

def exhaustive():
    checked=0
    for edges in ((2,5),(1,3,4,6,7,9)):
        outputs={}
        for n in range(1,6):
            for x in combinations_with_replacement(range(12),n):
                if not x[-1]:continue
                k=(n,sum(x),x[-1],edges,tuple(sum(t>e for t in x) for e in edges))
                cells=outputs.setdefault(k,[set() for _ in range(12)])
                for t,s in enumerate(cells):s.add(sum(v>t for v in x))
        for key,cells in outputs.items():
            d=b.distribution(*key)
            for t,s in enumerate(cells):
                assert d.misses(t)==(min(s),max(s))
                checked+=1
    return checked

def rejected(w,c):
    try:b.decode(w,c)
    except ValueError:return 1
    raise AssertionError('accepted')
def tests():
    assert __debug__
    count=exhaustive()
    a,z=b.archived()
    for rows in (a,z):
        for w,d in zip(rows,b.decode(rows),strict=True):
            for speed in range(100,361):
                assert d.misses(1280000*speed//100)==solve(w,speed)
    # Synthetic extension on the first measured 6J workload, never a 6K observation.
    words=[1350120010001,1257257257240,1258258258240,1310130010001]
    ext=b.decode(a,words)
    faults=0
    for i,d in enumerate(ext):
        for e,shift in zip(b.EDGES[2:],(9,6,3,0)):
            assert d.misses(e)==(words[i]//10**shift%1000,)*2
        for value in [0,True,10**12-1,2*10**12,1999999999999,10**12]:
            bad=words.copy()
            bad[i]=value
            faults+=rejected(a,bad)
        for field,value in [('hz',24000000),('jobs',0),('longest',1),('ok',True),('failed',1),('total',0),('slot',9)]:
            bad=a.copy()
            bad[i]=dict(a[i],**{field:value})
            faults+=rejected(bad,words)
    unit=b.HZ//10
    def full(row,delta):
        return dict(row,total=201*unit-delta,longest=2*unit,ok=101,jobs=101,over60=101,over30=101)
    pair=[full(r,0) for r in a[:2]]+a[2:]
    faults+=rejected(pair,None)
    pair[1]=full(a[1],1)
    b.decode(pair)
    for g in (ext,b.decode(a),b.decode(z)):
        n=sum(d.count for d in g)
        for fps in (24,30,60):
            for allowance in (0,n//20,n//2,n):
                for j,speed in enumerate(b.search(g,fps,allowance)):
                    def over(v):return sum(d.misses(b.HZ*v//(fps*1000))[j] for d in g)
                    assert over(speed)<=allowance and (speed==1000 or over(speed-1)>allowance)
    print('BUDGET6K_PASS',count,'cutoffs',faults,'faults, synthetic extension only')
    b.report()
if __name__=='__main__':tests()
