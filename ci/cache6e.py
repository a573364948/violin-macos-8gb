"""Per-path cost estimates for aggregate 6E counters. No raw telemetry or kernel symbols."""
from statistics import median
from pathlib import Path
import json
from lab6e import check, validate_projection

UNITS=('calls','objects','requested_bytes')
N=3


def model(samples):
    """Only the first three chronological observations may fit the model."""
    check(len(samples)>=N,'training requires three boots')
    for row in samples:
        check(len(row)==4 and all(type(v)==int and 0<=v<2**64 for v in row),'counter')
    train=samples[:N]
    if not all(r[0] and r[3] for r in train):
        return dict(status='insufficient_training',evaluated=0)
    coefficients=[median(r[3]/r[k] for r in train) if all(r[k] for r in train) else None
                  for k in range(3)]
    pooled=[sum(r[3] for r in train)/sum(r[k] for r in train) if c is not None else None
            for k,c in enumerate(coefficients)]
    validation=[]
    for i,r in enumerate(samples[N:],N+1):
        if not r[0] or not r[3]:
            validation.append(dict(boot=i,actual_us=None,estimate_us=None,ape=None))
            continue
        estimates=[c*r[k] if c is not None and r[k] else None for k,c in enumerate(coefficients)]
        ape=[100*abs(x/r[3]-1) if x is not None else None for x in estimates]
        validation.append(dict(boot=i,actual_us=r[3],estimate_us=estimates,ape=ape))
    paired=[v for v in validation if v['ape'] and None not in v['ape']]
    error=[median(v['ape'][k] for v in paired) for k in range(3)] if paired else None
    test=[r for r in samples[N:] if all(r)]
    def wape(rows):
        if not rows or None in pooled:
            return None
        return [100*sum(abs(r[k]*pooled[k]-r[3]) for r in rows)/sum(r[3] for r in rows)
                for k in range(3)]
    # Object count was suggested after boot 4. Include a separate comparison
    # limited to the observations after that suggestion, even if boot 4 is empty.
    late=[r for r in samples[N+1:] if all(r)]
    return dict(pooled_us_per_unit=pooled,pooled_wape=wape(test),
                from_boot5_wape=wape(late),from_boot5_n=len(late),
                status='evaluated' if paired else 'unscored',evaluated=len(paired),
                us_per_unit=coefficients,validation=validation,paired_mdape=error)


def analyze(projections):
    for p in projections:
        validate_projection(p)
    if len(projections)<N:
        return dict(boots=len(projections),status='insufficient_boots')
    return dict(boots=len(projections),units=UNITS,paths=[
        model([p[2][path] for p in projections]) for path in range(3)])


def projection_for_test(i,path):
    c=[[0,0,0,0] for _ in range(3)]
    c[path]=[i,i*2,i*16,i*4]
    return [1,0,c,[0]*9,[]]


def tests():
    rows=[[2,3,1000,10],[5,20,2000,20],[1,40,500,5],[4,8,4000,40],[1,3,700,7]]
    r=model(rows)
    check(r['paired_mdape'][2]==0 and r['paired_mdape'][0]>0,'byte control')
    check(r['pooled_us_per_unit'][0]==35/8 and r['pooled_wape'][2]==0 and
          r['from_boot5_n']==1 and r['from_boot5_wape'][0]==100*abs(35/8-7)/7,'pooled control')
    check(model(rows[:3]+[[0]*4]+rows[4:])['from_boot5_wape']==r['from_boot5_wape'],'boot order')
    check(model(rows[:3])['status']=='unscored','not held out')
    check(model([[0]*4]*5)['status']=='insufficient_training','inactive path')
    for missing in ([0]*4,[1,0,0,10],[1,2,3,0]):
        t=model(rows+[missing])
        check(t['paired_mdape']==r['paired_mdape'] and t['evaluated']==2,'missing observations')
    changed=model(rows[:3]+[[4,8,4000,90]])
    check(r['pooled_us_per_unit']==changed['pooled_us_per_unit'],'pooled leak')
    check(r['us_per_unit']==changed['us_per_unit'] and
          r['validation'][0]['estimate_us']==changed['validation'][0]['estimate_us'],'held-out leak')
    # A zero-call snapshot may straddle a counter update. Keep it out of the fit.
    check(model([[0,1,1,1]]+rows)['status']=='insufficient_training','split measurement')
    for p in (0,1,2):
        t=[projection_for_test(i,p) for i in range(1,6)]
        check(analyze(t)['paths'][p]['paired_mdape']==[0,0,0],'linear synthetic controls')
        check(analyze(t)['paths'][(p+1)%3]['status']=='insufficient_training','path isolation')
    try:
        model(rows+[[1,2,3,-1]])
    except ValueError:
        return
    raise AssertionError('signed input')


def main():
    tests()
    d=json.loads(Path(__file__).with_name('history.json').read_bytes())
    # Stage 6E is the first cohort with diagnostic arrays. A later version must
    # get its own cohort rather than silently training across firmware changes.
    projections=[r[7] for r in d['usb'][12:18]]
    report=analyze(projections)
    print('CACHE_CHECK_PASS',json.dumps(report,separators=(',',':')))
    return report


if __name__=='__main__':
    main()
