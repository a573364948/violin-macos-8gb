"""Decode the experimental cumulative timing samples. Never sum overlapping paths."""
import re
from lab6e import check,HZ

COUNTS='nj wf ng nc nr nb rf cp lo bz'.split()
TICKS='ds wk bk qu gt ls mx'.split()
KEYS=['phase','t']+COUNTS+TICKS


def encode(d):
    return b'timediag '+b' '.join(f'{k}={d[k]}'.encode() for k in KEYS)


def decode(payload):
    d={k.decode():int(v) for k,v in re.findall(rb'(\w+)=(\d+)',payload)}
    check(list(d)==KEYS and payload==encode(d),'timing schema')
    check(all(v<2**(64 if k in TICKS else 32) for k,v in d.items()),'timing width')
    check(d['phase']<=1 and d['bz']<=1,'timing state')
    if d['bz']:
        check(not any(d[k] for k in COUNTS[:-1]+TICKS),'busy with data')
    return d


def validate(d,prev=None):
    if prev:
        check(all(d[k]>=prev[k] for k in COUNTS+TICKS),'timing counter regression')
    diff={k:d[k]-(prev[k] if prev else 0) for k in COUNTS+TICKS}
    check(diff['wf']<=diff['nj'] and diff['ng']<=diff['nj'],'job classification')
    check(diff['nr']+diff['nb']==diff['nc'] and diff['rf']+diff['cp']<=diff['nc'],'cpu classification')
    check(diff['nj'] or not (diff['ds'] or diff['wk'] or diff['bk']),'job time')
    check(diff['nj']>diff['ng'] or not (diff['qu'] or diff['gt']),'gate time')
    check(diff['ls']<=diff['nc']*d['mx'] and
          (not diff['mx'] or diff['ls']>=d['mx']),'cpu peak')
    return diff


def metrics(d):
    def mean(key,n):
        return round(d[key]*1000/(HZ*n),4) if n else None
    jobs=d['nj']
    gated=jobs-d['ng']
    return dict(jobs=jobs,gated=gated,cpu=d['nc'],failed=d['wf'],copied=d['cp'],
                dispatch=mean('ds',jobs),worker=mean('wk',jobs),back=mean('bk',jobs),
                queue=mean('qu',gated),gate=mean('gt',gated),lease=mean('ls',d['nc']))


def unpack(lines):
    normal=[]
    samples=[]
    prev=None
    positions=[]
    for index,line in enumerate(lines):
        payload=line.split(b' event=',1)[1]
        if not payload.startswith(b'timediag '):
            normal.append(re.sub(rb' seq=\d+ ',b' seq=%d '%(len(normal)+1),line,count=1))
            positions.append(index+1)
            continue
        d=decode(payload)
        check(index and d['phase']==len(samples)<2,'timing order')
        prior=lines[index-1].split(b' event=',1)[1]
        if not samples:
            check(prior.startswith(b'earlydiag phase=1 t=%d '%d['t']),'timing phase zero')
        else:
            m=re.match(rb'writerdiag t=(\d+) ',prior)
            check(m and 85<=int(m[1])<=d['t'] and d['t']>=samples[0]['t'],'timing final')
        sample=dict(raw_counts={k:d[k] for k in COUNTS},raw_ticks={k:d[k] for k in TICKS},
                    t=d['t'],busy=bool(d['bz']),lost=d['lo'],nogate=d['ng'])
        if not d['bz']:
            validate(d)
            if not (d['lo'] or d['ng']):
                sample['mean_ms']=metrics(d)
                sample['max_cpu_lease_ms']=round(d['mx']*1000/HZ,4) if d['nc'] else None
            if prev:
                delta=validate(d,prev)
                if not (d['lo'] or d['ng']):
                    sample['interval_ms']=metrics(delta)
            prev=d
        samples.append(sample)
    check(len(samples)==2 or not any(b' event=caches ' in l or b' event=end ' in l for l in normal),
          'missing final timing')
    return normal,samples,positions
