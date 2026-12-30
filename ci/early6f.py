"""Validate experimental early reports. No early values are hardware evidence here."""
from collections import defaultdict
import json,re
from pathlib import Path
from lab6e import check
from read6f import HEADER
from replay6f import render
from stream6e import packet
import writer6f
import order6f

KEYS='phase t rejected budget fatal count kind target poll reply startus replyus'.split()

def emit(d):
    return b'earlydiag '+b' '.join(f'{k}={d[k]}'.encode() for k in KEYS)

def decode(payload):
    d={k.decode():int(v) for k,v in re.findall(rb'(\w+)=(\d+)',payload)}
    check(list(d)==KEYS and emit(d)==payload,'early fields')
    check(all(v<2**(32 if k in KEYS[:3] else 64) for k,v in d.items()),'width')
    check(d['count']<=4 and d['kind']<=4,'limits')
    check(d['count'] or not any(d[k] for k in KEYS[6:]),'empty')
    return d

class CounterRegression(ValueError):
    def __init__(self,seq):
        super().__init__('rejected counter decreased')
        self.seq=seq

def inspect(raw):
    groups=defaultdict(dict)
    for line in raw.rpartition(b'\n')[0].splitlines():
        m=re.match(HEADER,line)
        check(m and len(line)+1<416,'capacity')
        key,seq=m.groups()
        i=int(seq)
        check(int(key,16) and 0<i<=128,'identity')
        check(groups[key].setdefault(i,line)==line,'conflict')
    results=[]
    for g in groups.values():
        check(sorted(g)==list(range(1,len(g)+1)),'sequence')
        ordinary=[]
        early=[]
        due=None
        previous=None
        final=None
        fences=[]
        rejected=0
        for i in sorted(g):
            line=g[i]
            payload=line.split(b' event=',1)[1]
            check(payload.strip(),'empty event')
            tag=payload.split()[0]
            # One cumulative uint32 source across both events, even on a cut stream.
            if tag==b'stackstat':
                m=re.fullmatch(rb'stackstat t=\d+ rejected=(\d+)',payload)
                check(m and int(m[1])<2**32,'stack counter width')
                if int(m[1])<rejected:raise CounterRegression(i)
                rejected=int(m[1])
            if tag==b'earlydiag':
                check(previous in (b'sample',b'writerdiag'),'unexpected early position')
                d=decode(payload)
                if d['rejected']<rejected:raise CounterRegression(i)
                rejected=d['rejected']
                check(d['phase']==len(early)<3 and d['t']==due,'early placement')
                if early:
                    old=early[-1]
                    check(d['t']>=old['t']+5,'sampling interval')
                    check(all(old[k]<=d[k] for k in KEYS[1:6]),'decreasing')
                    if old['count']==d['count']:
                        check(all(old[k]==d[k] for k in KEYS[6:]),'published sample changed')
                due=None
                early.append(d)
                previous=tag
                continue
            check(due is None or tag in (b'stackstat',b'readwait',b'writerdiag'),'missing early')
            if tag in (b'sample',b'gpuwait',b'fence',b'fencetime'):
                _,_,name,d=packet(line)
                if name=='sample' and len(early)<3 and d['t']>=20+5*len(early):
                    due=d['t']
                if name=='gpuwait':final=d
                if name=='fence':fences.append(d)
                if name=='fencetime':
                    check(fences and fences[-1]['id']==d['id'],'time pair')
                    fences[-1].update(d)
            previous=tag
            ordinary.append(re.sub(rb' seq=\d+ ',b' seq=%d '%(len(ordinary)+1),line,count=1))
        boot=writer6f.inspect(b'\n'.join(ordinary)+b'\n')[0][0]
        if boot['base']['closed']:
            check(len(early)==3 and final,'incomplete')
            for d in early:
                check(all(d[k]<=final[k] for k in ('count','budget','fatal')),'final count')
            check(order6f.sequence(early,fences),'final publication order')
        results.append((boot,early,due))
    return results

def synthetic(raw):
    indices=defaultdict(int)
    phases=defaultdict(int)
    pending={}
    rejected=defaultdict(int)
    for line in writer6f.inject(raw):
        key=re.match(HEADER,line)[1]
        def wrap(payload):
            indices[key]+=1
            return b'[VIOLIN_S6C_RUN] run='+key+b' seq=%d event='%indices[key]+payload
        payload=line.split(b' event=',1)[1]
        yield wrap(payload)
        if payload.startswith(b'stackstat '):
            rejected[key]=int(payload.split(b'rejected=')[1])
        if payload.startswith(b'sample t='):
            age=packet(line.rstrip())[3]['t']
            if phases[key]<3 and age>=20+5*phases[key]:
                pending[key]=age
        if key in pending and (payload.startswith(b'writerdiag ') or pending[key]<45 and phases[key]>0):
            d=dict.fromkeys(KEYS,0)
            d.update(t=pending.pop(key),phase=phases[key],rejected=rejected[key])
            phases[key]+=1
            yield wrap(emit(d)+b'\n')

def tests():
    src=render(json.loads(Path(__file__).with_name('history6f.json').read_bytes())['boots'])
    data=b''.join(synthetic(src))
    rows=inspect(data)
    check([len(q) for _,q,_ in rows]==[3]*4+[2,3,3],'early coverage')
    check(not rows[4][0]['base']['closed'],'interrupted')
    prefix=data[:data.index(b'event=earlydiag phase=1')]
    check(inspect(prefix)[0][-1]==25,'awaiting early')
    bad=[data.replace(b'phase=1 t=25',b'phase=1 t=26',1),
         data.replace(b'count=0 kind=0',b'count=0 kind=1',1),
         data.replace(b'phase=1 t=25',b'phase=2 t=25',1)]
    # Insert a synthetic early observation of the sixth run's normalized timeout.
    lines=data.splitlines(keepends=True)
    pos=[i for i,l in enumerate(lines) if b'event=earlydiag ' in l][15:17]
    check(len(pos)==2 and b'phase=1 ' in lines[pos[0]] and b'phase=2 ' in lines[pos[1]],'phase index')
    for i in pos:
        q=decode(lines[i].split(b' event=')[1].rstrip())
        q.update(budget=1,count=1,kind=3,target=2,poll=1,reply=1,startus=1,replyus=2001371)
        lines[i]=lines[i].split(b' event=')[0]+b' event='+emit(q)+b'\n'
    injected=b''.join(lines)
    check(inspect(injected)[5][1][-1]['count']==1,'synthetic sample')
    bad.extend([injected.replace(b'kind=3 target=2',b'kind=0 target=2',n) for n in (1,2)])
    for x in bad:
        try:inspect(x)
        except ValueError:continue
        raise AssertionError('corrupt early accepted')
    print('EARLY_PASS',len(data.splitlines()),'synthetic packets, interrupted after phase 1')

if __name__=='__main__':tests()
