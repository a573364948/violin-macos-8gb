"""Offline reader for the experimental writerdiag extension. No device calls."""
from collections import defaultdict
import re
from read6f import HEADER,details,analyze
from lab6e import check

FIELDS='worker cpu wt ct same changed gone multi again againexpired ended aborted tailus'.split()

def encode(d):
    return b'writerdiag '+b' '.join(f'{k}={d[k]}'.encode() for k in ['t']+FIELDS)

def parse(line):
    pairs=re.findall(rb'(\w+)=(\d+)',line)
    d={k.decode():int(v) for k,v in pairs}
    check(list(d)==['t']+FIELDS and line==encode(d),'writer schema')
    check(all(v<2**(64 if k=='tailus' else 32) for k,v in d.items()),'writer width')
    return d

def flags(d,r):
    out=[]
    n=d['wt']+d['ct']
    # Counters are sampled separately and readwait includes non-writer exits.
    if n!=sum(d[k] for k in ('same','changed','gone','multi')):out.append('split')
    if n>min(r['timeout'],r['wfail']):out.append('source')
    if d['wt']>d['worker'] or d['ct']>d['cpu']:out.append('entry')
    if d['again']>d['cpu'] or d['againexpired']>min(d['again'],d['ct'],d['same']):out.append('repeat')
    if d['ended']+d['aborted']>min(d['wt'],d['same']):out.append('retired')
    if d['againexpired']+d['ended']+d['aborted']>d['same']:out.append('overlap')
    if d['again'] and (not d['wt'] or d['same']<=d['againexpired']):out.append('missing worker mark')
    if d['tailus'] and not (d['ended'] or d['aborted']):out.append('missing retirement')
    return out

def inspect(raw):
    groups=defaultdict(dict)
    complete,_,tail=raw.rpartition(b'\n')
    for line in complete.splitlines():
        m=re.match(HEADER,line)
        check(m and len(line)+1<416,'header')
        key,seq=m.groups()
        i=int(seq)
        check(0<i<=128 and int(key,16)>0,'key')
        check(groups[key].setdefault(i,line)==line,'conflict')
    results=[]
    for g in groups.values():
        check(sorted(g)==list(range(1,len(g)+1)),'gap')
        normalized=[]
        history=[]
        pending=None
        for i in sorted(g):
            line=g[i]
            payload=line.split(b' event=',1)[1]
            if pending is not None:
                d=parse(payload)
                check(d['t']==pending['t'],'time')
                if history:
                    check(all(d[k]>=history[-1][0][k] for k in FIELDS),'decrease')
                history.append((d,flags(d,pending)))
                pending=None
                continue
            check(not payload.startswith(b'writerdiag '),'extra')
            if payload.startswith(b'readwait '):pending=details(line)
            normalized.append(re.sub(rb' seq=\d+ ',b' seq=%d '%(len(normalized)+1),line,count=1))
        base=analyze(b'\n'.join(normalized)+b'\n')['boots'][0]
        results.append(dict(base=base,writer=history,pending=pending is not None))
    return results,len(tail)

def inject(raw):
    # Hypothetical counters. No inferred fallback identities are used as observations.
    counts=defaultdict(int)
    for line in raw.splitlines():
        m=re.match(HEADER,line)
        key=m[1]
        def emit(payload):
            counts[key]+=1
            return b'[VIOLIN_S6C_RUN] run='+key+b' seq=%d event='%counts[key]+payload+b'\n'
        yield emit(line[m.end():])
        if b' event=readwait ' in line:
            r=details(line)
            n=min(r['timeout'],r['wfail'])
            d=dict.fromkeys(FIELDS,0)
            d.update(t=r['t'],worker=n,cpu=n,wt=n-n//2,ct=n//2,same=n,
                     again=n//2,againexpired=n//2,ended=n//2,tailus=8000*(n//2))
            yield emit(encode(d))

def tests(raw):
    src=analyze(raw)
    lines=list(inject(raw))
    data=b''.join(lines)
    result,tail=inspect(data)
    check(not tail and [x['base'] for x in result]==src['boots'],'base mismatch')
    check(all(not f for x in result for _,f in x['writer']),'normal')
    check(inspect(data+data)==(result,0),'mirror')
    i=next(i for i,l in enumerate(lines) if b' event=writerdiag ' in l)
    check(inspect(b''.join(lines[:i]))[0][0]['pending'],'open pair')
    row=lines[i]
    corrupt=[data.replace(row,b''),data.replace(row,row[:-1]+b' wt=0\n')]
    for k,v in [('t',0),('worker',2**32),('tailus',2**64),('again',2**32-1)]:
        corrupt.append(data.replace(row,re.sub(k.encode()+rb'=\d+',k.encode()+b'=%d'%v,row)))
    for bad in corrupt:
        try:inspect(bad)
        except ValueError:continue
        raise AssertionError('missed corruption')
    d=dict.fromkeys(FIELDS,0)
    r=dict(timeout=0,wfail=0)
    for key,flag in [('changed','split'),('wt','source'),('ct','entry'),('againexpired','repeat'),('ended','retired')]:
        check(flag in flags(dict(d,**{key:1}),r),'counter mismatch')
    check(not flags(dict(d,worker=4,wt=4,same=4,cpu=7,again=7),dict(timeout=4,wfail=4)),'multiple CPU attempts')
    for name in ('gone','changed','multi','same'):
        sample=dict(d,worker=1,wt=1,**{name:1})
        check(not flags(sample,dict(timeout=1,wfail=1)),'single exit')
    check(not flags(dict(d,worker=1,cpu=2,wt=1,ct=2,same=3,again=2,againexpired=2,
                         aborted=1,tailus=300000),dict(timeout=3,wfail=3)),'repeated CPU timeout')
    check('overlap' in flags(dict(d,worker=1,cpu=1,wt=1,ct=1,same=1,changed=1,again=1,
                                   againexpired=1,ended=1),dict(timeout=2,wfail=2)),'disjoint events')
    print('WRITER_PASS',len(lines),'synthetic packets',len(corrupt),'corruptions, 5 counter flags')
if __name__=='__main__':
    from read6f import synthetic
    # Reassign synthetic failures to the writer for nonzero repeat coverage.
    tests(re.sub(rb'rfail=(\d+) wfail=0 ',rb'rfail=0 wfail=\1 ',b''.join(synthetic())))
