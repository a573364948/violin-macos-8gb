"""Optimistic exclusion only. The original mix, thread starts, and all
non-target costs stay fixed. No positive recommendation from a bound."""
import budget6k as b
from itertools import combinations_with_replacement,product

def needed(d,target,k):
    """Minimum ticks saved to hit target except for k largest jobs.
    Assume savings transferable across jobs, even across unrelated slow tasks."""
    b.require(0<=k<=d.count and target>=0)
    bins=(*d.bins,(d.peak,d.peak,1))
    total=d.peak+d.slack+sum(a*n for a,z,n in d.bins)
    floor=free=0
    for a,z,n in reversed(bins):
        skip=min(n,k)
        k-=skip
        free+=skip*z+(n-skip)*min(z,target)
        floor+=(n-skip)*max(0,a-target)
    return max(floor,total-free)

def minimum_misses(d,target,available):
    left=-1
    right=d.count
    while right-left>1:
        k=(left+right)//2
        if needed(d,target,k)>available:left=k
        else:right=k
    return right

def bound(row,flush,convert,band=None):
    # Speed factors in per mille, applied to each band's own duration.
    # The new last band may change. The current last band still has to finish.
    b.require(min(flush,convert)>=1000)
    f,c=row['flush'],row['convert']
    scaled=lambda value,speed:value*1000//speed
    if band is None:
        # Without band clocks, saving on either phase cannot exceed its maximum.
        return f-scaled(f,flush)+c-scaled(c,convert)
    bf,bc,skew,join=[band[k] for k in ('bf','bc','bs','bp')]
    span=bf+bc+skew
    b.require(0<=bf<=f<=span and 0<=bc<=c<=span and min(join,skew)>=0)
    b.require(span+join+row['lease']+row['present']<=row['total'])
    new=max(skew+scaled(bf,flush)+scaled(bc,convert),scaled(f,flush),scaled(c,convert))
    return span-new

def verify():
    count=0
    edges=(2,4,7)
    cases={}
    for n in range(1,6):
        for cells in combinations_with_replacement(range(10),n):
            if not cells[-1]:continue
            counts=tuple(sum(t>e for t in cells) for e in edges)
            d=b.distribution(n,sum(cells),cells[-1],edges,counts)
            for target in (1,4,5,8):
                for k in range(n+1):
                    cost=sum(max(0,x-target) for x in cells[:n-k])
                    key=(d,target,k)
                    cases[key]=min(cases.get(key,cost),cost)
    for key,cost in cases.items():
        assert needed(*key)==cost
    for pairs in product(product(range(3),range(1,4),range(1,4)),repeat=2):
        end=lambda x:sum(x)
        skew,bf,bc=max(pairs,key=end)
        span=skew+bf+bc
        r=dict(flush=max(x[1] for x in pairs),convert=max(x[2] for x in pairs),total=span,lease=0,present=0)
        m=dict(bf=bf,bc=bc,bs=skew,bp=0)
        for f,c in product((1000,1500,2000),repeat=2):
            # Compare as exact rational values, not truncated time stamps.
            new=max(s*f*c+u*1000*c+v*1000*f for s,u,v in pairs)
            for band in (None,m):
                assert bound(r,f,c,band)*f*c>=span*f*c-new
            count+=1
    print('PHASE6K_PASS',len(cases),count)

SPEEDS=(1000,1100,1200,1250,1500,1750,2000)

def screen(windows,bands=None):
    """Input: timing summaries already admitted by the source reader.
    Output: numerical exclusions only. Never certify a workload, latch or FPS.
    """
    b.require(len(windows)==4 and (bands is None or len(bands)==4))
    for i,w in enumerate(windows):
        b.require(all(type(w.get(k))==int and 0<=w[k]<2**64
                      for k in ('flush','convert','lease','present','mode')))
        b.require(w['mode']==(1,2,2,1)[i] and
                  w['lease']+w['present']+max(w['flush'],w['convert'])<=w['total'])
        if bands is None:continue
        r=bands[i]
        b.require(all(type(r.get(k))==int and 0<=r[k]<2**64
                      for k in ('slot','bg','bt','bi','bf','bc','bs','bp','bh')))
        b.require(r['slot']==i and r['bg']==w['ok'] and max(r['bt'],r['bi'])<=r['bg'])
        b.require(w['workers']==2 or r['bi']==0)
        bound(w,1000,1000,r)
    ds=b.decode(windows,None if bands is None else [x['bh'] for x in bands])
    return [(ds[i],windows[i],None if bands is None else bands[i]) for i in (0,3)]

def evaluate(groups):
    b.require(groups)
    n=sum(d.count for d,_,_ in groups)
    grid=[]
    for f,c in product(SPEEDS,repeat=2):
        misses=sum(max(minimum_misses(d,1280000,bound(w,f,c,r)),
                       d.misses(1280*max(f,c))[0]) for d,w,r in groups)
        grid.append([f,c,misses])
    return dict(jobs=n,max_misses=n//20,grid=grid)

def regression():
    import json,hashlib
    a,z=b.archived()
    result=evaluate(screen(a)+screen(z))
    signature=hashlib.sha256(json.dumps(result['grid'],separators=(',',':')).encode()).hexdigest()
    assert signature=='33329d19c0736b5a556d2e84d7b087a84589995a49c21c2088be8ad80d86227a'
    assert result['jobs']==1769 and result['max_misses']==88
    assert sum(x[2]>88 for x in result['grid'])==13
    print('GRID6K_MEASURED_INPUT_6J',signature,'13/49 excluded under fixed-cost model')
    # Artificial split clocks and histogram words, no hardware claim.
    words=[1350120010001,1257257257240,1258258258240,1310130010001]
    bands=[dict(slot=i,bg=w['ok'],bt=0,bi=int(i in (1,2)),bf=w['flush']//2,
                bc=w['convert'],bs=100,bp=90,bh=words[i]) for i,w in enumerate(a)]
    mock=evaluate(screen(a,bands))
    assert mock['jobs']==876 and sum(x[2]>43 for x in mock['grid'])==23
    assert all(w[2]>=v[2] for w,v in zip(mock['grid'],evaluate(screen(a))['grid'],strict=True))
    faults=0
    def reject(rows,aux):
        try:screen(rows,aux)
        except ValueError:return 1
        raise AssertionError('impossible phase data accepted')
    for i,w in enumerate(a):
        r=bands[i]
        for key,value in [('bg',w['ok']-1),('slot',True),('bt',w['ok']+1),
                          ('bi',w['ok']+1),('bf',w['flush']+1),('bc',w['convert']+1),
                          ('bc',w['convert']//2),('bs',-1),('bp',w['total']),
                          ('bs',2**64),('bh',0),('bh',True)]:
            aux=bands.copy()
            aux[i]=dict(r,**{key:value})
            faults+=reject(a,aux)
        for key in r:
            aux=bands.copy()
            aux[i]={k:v for k,v in r.items() if k!=key}
            faults+=reject(a,aux)
        for key,value in [('mode',0),('hz',24000000),('lease',w['total']),
                          ('present',w['total']),('flush',-1),('convert',True)]:
            rows=a.copy()
            rows[i]=dict(w,**{key:value})
            faults+=reject(rows,bands)
    faults+=reject(a,bands[:-1])
    faults+=reject(a,bands[::-1])
    assert faults==110
    print('GRID6K_SYNTHETIC_PASS',faults,'negative tests, 23/49 model exclusions')
    return result
if __name__=='__main__':
    assert __debug__
    verify()
    regression()
