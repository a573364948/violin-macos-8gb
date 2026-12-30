"""Host-only candidate schedules. All times in us since the end of outside wait.
A tick is NOT a kick. Timers here represent hypothetical explicit gated triggers.
"""
import itertools

def validate(tail,second):
    if not (type(tail)==type(second)==int and 0<second<=120000<tail<2**32):
        raise ValueError('invalid single write timing')
    return tail-second

def schedules():
    yield ('ordinary',0,0)
    for period in (0,16000,33000,64000,96000,128000,160000,200000,250000,300000,400000,500000,600000,750000,1000000,1050000):
        for count in ([0] if not period else (1,2,3,4,6,8)):
            if period*count>2000000:continue
            for mode in ('notify','timer'):
                if period or mode=='notify':yield mode,period,count

def simulate(policy,due,finish,delivery,jitter):
    # finish 0 aborted, 1 original writer, 2 overwritten before delivery.
    # An equal timestamp is conservatively ordered before completion.
    mode,period,count=policy
    events=[i*period+jitter for i in range(1,count+1)]
    if mode=='notify' and delivery and finish!=0:events.append(due+delivery)
    calls=[]
    for t in sorted(set(events)):
        calls.append(t)
        if finish==1 and t>due:return calls,t-due
    return calls,None

def evaluate(policy,delays,deliveries=(0,1,8000,33000),jitters=(0,16000)):
    stats=dict(cases=0,success_input=0,recovered=0,attempts=0,worst_calls=0,worst_us=None,delivered_us=None)
    for due,finish,delivery,jitter in itertools.product(delays,range(3),deliveries,jitters):
        calls,lag=simulate(policy,due,finish,delivery,jitter)
        stats['cases']+=1
        stats['success_input']+=finish==1
        stats['attempts']+=len(calls)
        stats['worst_calls']=max(stats['worst_calls'],len(calls))
        if lag is not None:
            assert finish==1 and lag>0
            stats['recovered']+=1
            stats['worst_us']=max(stats['worst_us'] or 0,lag)
            if delivery:stats['delivered_us']=max(stats['delivered_us'] or 0,lag)
    return dict(policy=policy,**stats)

def search(delay):
    # Fit only on one measured delay plus synthetic boundaries. Hold out
    # sub-frame offsets, long tails and a separately perturbed delivery grid.
    train=sorted(set([1,16667,120000,300000,delay,700000,950000]))
    hold=[d for d in range(777,1000001,7331) if d not in train]+[1000000]
    rows=[evaluate(p,train) for p in schedules()]
    out={}
    for mode in ('ordinary','timer','notify'):
        for budget in (1,3,5,9):
            valid=[r for r in rows if r['policy'][0]==mode and r['worst_calls']<=budget and (not r['policy'][2] or r['policy'][1]*r['policy'][2]>1000000)]
            best=min(valid,key=lambda r:(-r['recovered'],r['worst_us'] or 10**9,r['delivered_us'] or 10**9,r['attempts']))
            test=evaluate(best['policy'],hold,(0,1,9000,45000),(0,24000))
            out[mode+str(budget)]=dict(train=best,hold=test)
    return dict(delay=delay,policies=len(rows),train=train,hold_count=len(hold),results=out)

def check_search(s):
    assert __debug__ and s['policies']>50
    assert s['results']['ordinary1']['hold']['recovered']==0
    for name,d in s['results'].items():
        for row in d.values():
            assert row['worst_calls']<=int(name[-1])
            assert row['cases']==3*row['success_input']
            assert row['recovered']<=row['success_input']
    assert simulate(('notify',250000,4),1000000,1,0,0)[1] is None
    assert simulate(('timer',10,1),10,1,1,0)==([10],None)
    assert simulate(('notify',10,2),9,1,1,0)==([10],1)
    assert simulate(('notify',10,2),9,2,1,0)==([10,20],None)
    assert simulate(('notify',10,2),9,0,1,0)==([10,20],None)
    assert s['results']['notify5']['hold']['delivered_us']<=45000
    assert s['results']['notify5']['hold']['recovered']==s['results']['notify5']['hold']['success_input']

if __name__=='__main__':
    import sys
    s=search(validate(*map(int,sys.argv[1:])))
    check_search(s)
    print('SEARCH6H_PASS',s['policies'],s['hold_count'])
    for k,d in s['results'].items():
        r=d['hold']
        print(k,r['policy'],r['recovered'],r['success_input'],r['worst_us'],r['delivered_us'],r['worst_calls'])
