"""Bound successful CPU lease durations using only measured counts, totals and peak.
A threshold is a classification of past durations, not a prediction of changed scheduling.
"""
from itertools import product
from pathlib import Path
import json
from lab6e import HZ, check
from replay6g import project, ready, render, report
from writer6f import FIELDS

TICKS=HZ//1000
CAPS=(8,16,24,32,40,50,60,80,100,120)

def bounds(copies,other,total,peak,cap,peak_seen):
    """Exact range over integer durations in [0,peak] given optional peak attainment."""
    check(all(type(x)==int and x>=0 for x in (copies,other,total,peak,cap)),'counts')
    check(total<=(copies+other)*peak and (not peak_seen or total>=peak),'infeasible')
    if peak<=cap:return (0,0)
    free=other*peak+copies*cap
    lo=max(0,(total-free+peak-cap-1)//(peak-cap))
    if peak_seen and not other:lo=max(lo,1)
    # For k>0 the cheapest way to attain the peak is on one of the k copies.
    hi=min(copies,max(0,(total-(peak-cap-1 if peak_seen else 0))//(cap+1)))
    check(lo<=hi,'empty range')
    return lo,hi

def split(boot):
    a,b=boot['timing']
    for start,end in ((None,a),(a,b)):
        def delta(area,k):
            return end[area][k]-(start[area][k] if start else 0)
        n=delta('raw_counts','nc')
        copied=delta('raw_counts','cp')
        peak=end['raw_ticks']['mx']
        seen=peak>(start['raw_ticks']['mx'] if start else 0)
        yield copied,n-copied,delta('raw_ticks','ls'),peak,seen

def measure(case):
    boot=ready(render(case))
    a,b=boot['timing']
    c=b['raw_counts']
    t=b['raw_ticks']
    w=[dict(zip(['t']+FIELDS,r[2:],strict=True)) for r in case['extra'] if r[1]=='writerdiag'][-1]
    check(c['nc']==c['rf']+c['cp'] and c['nc']==w['cpu']==w['again'] and
          w['againexpired']==w['ct']==c['rf'] and c['nb']==c['nc'],'unmatched fallback')
    check(c['nj']>0 and c['nc']>0,'no work')
    ranges={}
    for cap in CAPS:
        pairs=[bounds(ok,other,total,mx,cap*TICKS,seen) for ok,other,total,mx,seen in split(boot)]
        ranges[cap]=[sum(v) for v in zip(*pairs)]
    return dict(jobs=c['nj'],cpu=c['nc'],failed=c['rf'],copied=c['cp'],
                lease=t['ls']/TICKS,gate=t['gt']/TICKS,worker=t['wk']/TICKS,
                peak=t['mx']/TICKS,ranges=ranges)

def verify():
    count=0
    for n in range(1,6):
        for copies,cap,seen in product(range(n+1),range(5),(False,True)):
            records={}
            for v in product(range(5),repeat=n):
                if seen and max(v)!=4:continue
                records.setdefault(sum(v),set()).add(sum(x>cap for x in v[:copies]))
            for total,values in records.items():
                check(bounds(copies,n-copies,total,4,cap,seen)==(min(values),max(values)),'bounds')
                count+=1
    return count


def calibrate(rows):
    # Freeze the first boot. Later observations supply event counts only.
    a=rows[0]
    result=[]
    for r in rows[1:]:
        cpu=r['cpu']*a['lease']/a['cpu']
        scale=r['jobs']/a['jobs']
        result.append(dict(lease=cpu,gate=cpu+(a['gate']-a['lease'])*scale,
                           flat_gate=a['gate']*scale,worker=a['worker']*scale))
    totals={}
    for k in ('lease','gate','flat_gate','worker'):
        actual=[r[k.removeprefix('flat_')] for r in rows[1:]]
        denom=sum(actual)
        totals[k]=100*sum(abs(v-p[k]) for v,p in zip(actual,result))/denom if denom else None
    return result,totals

def summary(cases):
    rows=[measure(case) for case in cases]
    forecast,wape=calibrate(rows)
    ranges={cap:[sum(v) for v in zip(*(r['ranges'][cap] for r in rows))] for cap in CAPS}
    return dict(boots=rows,forecast=forecast,wape=wape,ranges=ranges,
                copied=sum(r['copied'] for r in rows),cpu=sum(r['cpu'] for r in rows))

def tests():
    check(verify()==2600,'exhaustive')
    cases=json.loads(Path(__file__).with_name('holdout6g.json').read_bytes())
    first=json.loads(Path(__file__).with_name('history6g.json').read_bytes())
    for case in cases:
        check(project(render(case))==case,'round trip')
        lines=render(case).splitlines(keepends=True)
        for i in range(len(lines)):
            for raw in (b''.join(lines[:i]),b''.join(lines[:i]+lines[i+1:])):
                check(not any('mean_ms' in t for g in report(raw)['groups'] for t in g.get('timing',[])),
                      'incomplete conversion')
    result=summary([first]+cases)
    rows=result['boots']
    check(rows[0]['ranges'][24]==[2,4] and rows[2]['ranges'][50][0]>=1,'duration range')
    check([r['cpu'] for r in rows[:3]]==[8,13,6],'source')
    altered=[rows[0]]+[dict(r,lease=1,gate=2,worker=3) for r in rows[1:]]
    check(calibrate(altered)[0]==result['forecast'],'held-out timings leaked')
    print('LIMITS6G_PASS',len(rows),'boots',result['cpu'],'leases',result['copied'],'copies',
          result['ranges'][32],'above 32ms','WAPE',result['wape'])

if __name__=='__main__':tests()
