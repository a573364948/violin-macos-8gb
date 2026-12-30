"""Exact possible number of tasks still above the 30 Hz budget assuming a
uniform whole-task speed factor >=1. Not an FPS or phase speed prediction."""
from itertools import combinations_with_replacement
def limits(n,total,peak,h,m,threshold,base=1280000):
    # h > base/2, m > base. At least one task attains peak.
    if not (base%2==0 and 0<=m<=h<=n and 0<=total<=peak*n and threshold>=base):raise ValueError('input')
    a=base//2
    if not n:
        if peak:raise ValueError('empty')
        return 0,0
    if (peak>base)!=(m>0) or (peak>a)!=(h>0):raise ValueError('peak')
    left=n-h-int(peak<=a)
    mid=h-m-int(a<peak<=base)
    slow=m-int(peak>base)
    rest=total-peak
    lo=mid*(a+1)+slow*(base+1)
    hi=left*min(a,peak)+mid*min(base,peak)+slow*peak
    if not lo<=rest<=hi:raise ValueError('sum')
    if peak<=threshold:return 0,0
    if threshold==base:return m,m
    # Replacing a slow job in [base+1,threshold] by one above threshold
    # increases the maximum sum by peak-threshold, minimum by threshold-base.
    fixed_hi=hi-slow*(peak-threshold)
    low=max(0,(rest-fixed_hi+peak-threshold-1)//(peak-threshold))
    high=min(slow,(rest-lo)//(threshold-base))
    assert 0<=low<=high<=slow
    return 1+low,1+high
def solve(row,speed):
    assert row['hz']==38400000 and row['ok']==row['jobs']>=3 and row['failed']==0
    return limits(row['ok'],row['total'],row['longest'],row['over60'],row['over30'],1280000*speed//100)
def check():
    cases={}
    for n in range(1,6):
        for cells in combinations_with_replacement(range(11),n):
            for threshold in range(4,11):
                k=n,sum(cells),max(cells),sum(v>2 for v in cells),sum(v>4 for v in cells),threshold
                cases.setdefault(k,set()).add(sum(v>threshold for v in cells))
    for k,s in cases.items():
        low,high=limits(*k,base=4)
        assert s==set(range(low,high+1)),(k,s,low,high)
    return len(cases)
def profile(rows):
    for workers in [2,4]:
        group=[d for d in rows if d['workers']==workers]
        assert group
        result=[]
        for speed in [100,120,125,150,175,200,225,250,300,350]:
            low,high=map(sum,zip(*(solve(w,speed) for w in group)))
            result.append((speed,low,high))
        print(workers,sum(w['ok'] for w in group),max(w['longest'] for w in group)/1280000,result)
if __name__=='__main__':
    from archive6j import render,decode
    import json
    from pathlib import Path
    assert __debug__ and check()==10780
    data=json.loads(Path(__file__).with_name('archive6j.json').read_bytes())
    rows=[decode(l) for i in (1,2) for l in render(data['boots'][i]).splitlines() if b' event=window ' in l]
    assert len(rows)==8
    for workers,expected in [(2,[(504,1042),(426,1042),(168,1042)]),(4,[(10,1680),(4,855),(3,329)])]:
        for speed,pair in zip([125,150,200],expected):
            assert tuple(map(sum,zip(*(solve(w,speed) for w in rows if w['workers']==workers))))==pair
    print('DEADLINE6J_PASS 10780 exhaustive cases and 8 windows, uniform speed assumptions only')
