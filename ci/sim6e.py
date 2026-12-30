"""Distribution model, never a physical FPS estimator."""
import json
import random
from pathlib import Path
from statistics import median
from lab6e import check, HZ


def waits(session):
    pending={}
    result=[]
    for t,k in session[0]:
        if k>0:
            check(k not in pending,'overlapping wait')
            pending[k]=t
        if k<0:
            result.append(t-pending.pop(-k))
    check(len(result)==session[1][0] and all(x>=0 for x in result),'wait mismatch')
    return result


def metrics(xs):
    xs=sorted(xs)
    return [median(xs),xs[(len(xs)*95-1)//100],round(100*sum(t>=100 for t in xs)/len(xs),2),
            round(100*sum(t>=1000 for t in xs)/len(xs),2)]


def simulate(d,seed=6041,engine=None):
    # Resample whole sessions, not individual frames. Isolate the 6D suffix.
    train=[waits(s) for s in d['sessions'][:31] if s[1][0]]
    test=[waits(s) for s in d['sessions'][31:38]]
    check(sum(map(len,train))==2030 and sum(map(len,test))==737,'baseline changed')
    rng=random.Random(seed)
    draws=[rng.choices(range(len(train)),k=7) for _ in range(500)]
    sims=(engine(train,draws) if engine else
          [metrics([t for i in ids for t in train[i]]) for ids in draws])
    columns=[sorted(v) for v in zip(*sims)]
    middle=[median(x) for x in columns]
    observed=metrics(sum(test,[]))
    out=dict(seed=seed,unit='ms,ms,percent,percent',fields=['median','p95','ge100','ge1000'],
             simulated=middle,observed=observed,range90=[[x[24],x[474]] for x in columns],
             outside=[not (x[24]<=y<=x[474]) for x,y in zip(columns,observed)])
    # Last two groups held out from a five-group training set. Equal size 3200x256 only.
    groups=[r[3] for r in d['usb'][5:12]]
    check(len(groups)==7,'memory history')
    def avg(g,n):
        selected=[r for r in g if r[1]==n]
        check(len(selected)==2 and all(r[2]==HZ and r[3]==r[4]==6 and r[5]==0 and
                                        r[8]==3276800 for r in selected),'memory trial')
        return sum(r[6] for r in selected)*1000/(12*HZ)
    out['memory_ms']={}
    for n in (2,4):
        estimate=median(avg(g,n) for g in groups[:5])
        actual=[avg(g,n) for g in groups[5:]]
        out['memory_ms'][str(n)]=dict(median_train=round(estimate,4),
            held_out=[round(x,4) for x in actual],
            absolute_pct_error=[round(abs(estimate/x-1)*100,2) for x in actual])
    if len(d['sessions'])>38:
        future=[t for s in d['sessions'][38:] for t in waits(s)]
        if future:
            out['later_observed']=metrics(future)
    return out


def main():
    d=json.loads(Path(__file__).with_name('history.json').read_bytes())
    output=simulate(d)
    # A held-out edit may affect observed values but not model inputs.
    for events,_ in d['sessions'][31:38]:
        for event in events:
            event[0]*=2
    for g in d['usb'][10:12]:
        for row in g[3]:
            row[6]*=2
    other=simulate(d)
    check(output['observed']!=other['observed'] and output['simulated']==other['simulated'] and output['range90']==other['range90'] and
          all(v['median_train']==other['memory_ms'][n]['median_train']
              for n,v in output['memory_ms'].items()),'holdout leakage')
    print('SIM_PASS',json.dumps(output,separators=(',',':')))


if __name__=='__main__':
    main()
