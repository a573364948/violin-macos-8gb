"""Diagnostic transfer only. All 6K threshold words in CI are synthetic.
Inputs are four validated window summaries, never raw USB data.
"""
import hashlib,json
from statistics import mean
import budget6k as b
import schedule6k as sched

def masked(n,total,peak,over60):
    # No access to over30 or individual timings. With one threshold,
    # reconstruct skewed vs level assignments inside each remaining bin.
    d=b.distribution(n,total,peak,b.EDGES[:1],[over60])
    assert over60==n and len(d.bins)==1
    a,z,k=d.bins[0]
    assert k==n-1
    q,r=divmod(d.slack,k)
    level=[a+q+(i<r) for i in range(k)]+[peak]
    skew=[a+min(z-a,max(0,d.slack-i*(z-a))) for i in range(k)]+[peak]
    vals=[]
    for x in (level,skew):
        assert sum(x)==total and max(x)==peak and min(x)>b.EDGES[0]
        v=sum(y>b.EDGES[1] for y in x)
        l,h=d.misses(b.EDGES[1])
        assert l<=v<=h
        vals.append(v)
    return vals

def metrics(w):
    return {**{k:w[k]/(38400*w['ok']) for k in ('total','flush','convert','present','lease')},
            'over30_pct':100*w['over30']/w['ok'],'jobs':w['ok']}

def compare(pred,actual):
    return {k:dict(predicted=v,actual=actual[k],absolute=abs(v-actual[k]),
                   ape=100*abs(v-actual[k])/actual[k] if actual[k] else None) for k,v in pred.items()}

def audit(groups):
    train,test=groups
    prediction=list(map(metrics,train))
    held=[compare(p,metrics(t)) for p,t in zip(prediction,test,strict=True)]
    masks=[]
    for w in train+test:
        a,z=masked(w['ok'],w['total'],w['longest'],w['over60'])
        masks.append([w['slot'],w['ok'],a,z,w['over30']])
    err=[sum(abs(r[col]-r[4]) for r in masks) for col in (2,3)]
    return dict(held=held,masks=masks,absolute_count_error=err,
                mean_ape=mean(r['total']['ape'] for r in held))

def baseline(groups):
    slots=[]
    for i in range(4):
        pair=[g[i] for g in groups]
        values=list(map(metrics,pair))
        prior={k:mean(v[k] for v in values) for k in values[0]}
        models={}
        for strategy in ('balanced','packed'):
            frames=[sched.construct(w,strategy,21+i+4*j) for j,w in enumerate(pair)]
            models[strategy]=[mean(100*sum(sum(t)>e for t in f)/len(f) for f in frames) for e in b.EDGES[2:]]
        slots.append(dict(prior=prior,models=models))
    return slots

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def validate(ws):
    b.require(type(ws)==list and len(ws)==4)
    for i,w in enumerate(ws):
        b.require(type(w)==dict and type(w.get('mode'))==int and w['mode']==(1,2,2,1)[i])
        for k in ('total','lease','flush','convert','present'):
            b.require(type(w.get(k))==int and 0<=w[k]<=w['total'])
        b.require(w['lease']+w['present']+max(w['convert'],w['flush'])<=w['total'])
    return b.decode(ws)


def score(ws,words,slots):
    coarse=validate(ws)
    refined=b.decode(ws,words)
    b.require(type(words)==list and len(words)==4 and len(slots)==4)
    rows=[]
    for w,d,ext,sl in zip(ws,coarse,refined,slots,strict=True):
        counts=[ext.misses(e)[0] for e in b.EDGES[2:]]
        observed=[100*x/w['ok'] for x in counts]
        bounds=[d.misses(e) for e in b.EDGES[2:]]
        b.require(all(lo<=n<=hi for (lo,hi),n in zip(bounds,counts,strict=True)))
        diffs={k:[abs(x-y) for x,y in zip(obs,observed,strict=True)] for k,obs in sl['models'].items()}
        rows.append(dict(metrics=compare(sl['prior'],metrics(w)),counts=counts,observed=observed,
                         absolute_pp=diffs,bounds=bounds))
    return dict(slots=rows,mean_ape=mean(x['metrics']['total']['ape'] for x in rows),
                threshold_mae_pp={k:mean(v for x in rows for v in x['absolute_pp'][k]) for k in ('balanced','packed')})


def reconstruct(w,d,style):
    # Reserve one true maximum last so all prior starts fit the validated slot.
    # Allocate slack only within its bin. Recheck all six nested counts.
    b.require(style in ('balanced','packed') and d.count<=50000)
    cells=[(a,z) for a,z,n in d.bins for _ in range(n)]
    ticks=[a for a,z in cells]
    rest=d.slack
    while rest:
        live=[i for i,(_,z) in enumerate(cells) if ticks[i]<z]
        b.require(live)
        step=rest if style=='packed' else max(1,rest//len(live))
        for i in live:
            delta=min(cells[i][1]-ticks[i],step,rest)
            ticks[i]+=delta
            rest-=delta
            if not rest:break
    ticks.append(d.peak)
    b.require(len(ticks)==w['ok'] and sum(ticks)==w['total'] and max(ticks)==w['longest'])
    b.require(all(d.misses(e)==(sum(x>e for x in ticks),)*2 for e in b.EDGES))
    return ticks


def predict(ws,words):
    validate(ws)
    refined=b.decode(ws,words)
    rows=[]
    for style in ('balanced','packed'):
        for i,(w,d) in enumerate(zip(ws,refined,strict=True)):
            ticks=reconstruct(w,d,style)
            rows.append([style,i,[sum(t*30*1000>b.HZ*k for t in ticks) for k in (1000,1250,1500,1750,2000)]])
    return rows


def encode(ticks):
    counts=[sum(x>e for x in ticks) for e in b.EDGES[2:]]
    b.require(max(counts)<1000)
    return 10**12+sum(n*10**k for n,k in zip(counts,(9,6,3,0)))


def test():
    assert __debug__
    groups=b.archived()
    for ws in groups:validate(ws)
    model=baseline(groups)
    audit6j=audit(groups)
    assert audit6j['absolute_count_error']==[16,1361]
    assert sum(x[1]-x[4] for x in audit6j['masks'])==16
    assert abs(audit6j['mean_ape']-0.5581310805160388)<1e-10
    signatures=[]
    faults=0
    for ws in groups:
        for style in ('balanced','packed'):
            samples=[[sum(t) for t in sched.construct(w,style,i+21)] for i,w in enumerate(ws)]
            words=list(map(encode,samples))
            result=score(ws,words,model)
            rebuilt=predict(ws,words)
            signatures.append([result,rebuilt])
            for i,slot in enumerate(result['slots']):
                assert slot['counts']==[sum(t>e for t in samples[i]) for e in b.EDGES[2:]]
                assert rebuilt[i][2][0]==rebuilt[i+4][2][0]==ws[i]['over30']
                assert rebuilt[i][2][2]==rebuilt[i+4][2][2]==slot['counts'][2]
                for k,v in [('hz',24000000),('workers',3),('mode',True),('failed',1),
                            ('lease',-1),('convert',ws[i]['total']),('present',None)]:
                    bad=ws.copy()
                    bad[i]=dict(ws[i],**{k:v})
                    try:score(bad,words,model)
                    except ValueError:faults+=1
                    else:raise AssertionError(k)
                for v in (0,True,10**12,1999999999999):
                    bad=words.copy()
                    bad[i]=v
                    try:score(ws,bad,model)
                    except ValueError:faults+=1
                    else:raise AssertionError('bad threshold')
    assert faults==176
    assert digest(model)=='4162994fe932b68f40f7f4dd7009518bf798ae1bd385e841df92d89757bd7705'
    assert digest(signatures)=='010ae4766ba1f35811453b191d6b3f9cffd81d2d3c661edb74afeb9564b1418d'
    print('CALIBRATE6K',faults,digest(model),digest(signatures))


if __name__=='__main__':test()
