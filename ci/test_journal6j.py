"""Build synthetic journals only from already-public, anonymous 6I counters.
The chosen histogram is one feasible allocation, never an observation.
"""
from pathlib import Path
import json,re
from journal6j import extract,HZ,BINS,feasible,check
from cases6h import render
from host6h import extended

def intervals(n,t):
    # Integer microseconds. For a frozen total, each closed interval admits
    # every intermediate sum. An open upper bucket absorbs all remaining time.
    for a in range(n+1):
        for b in range(n-a+1):
            for c in range(n-a-b+1):
                row=(a,b,c,n-a-b-c,0)
                if feasible(n,t,row):yield row

def decode(line):
    return {k:int(v) for k,v in (s.split('=') for s in line.decode().split()[4:])}

def number(rows):
    return [re.sub(rb' seq=\d+ ',f' seq={i} '.encode(),l) for i,l in enumerate(rows,1)]

def fixture(case):
    data=render(case).splitlines()
    anchors=[]
    rows=[]
    prior=total=0
    values=[0]*5
    frame=20*HZ
    start=frame+28*HZ
    epoch=frame-17*HZ
    for i,line in enumerate(data):
        event=line.split()[3][6:]
        d=decode(line)
        if event==b'anchor':
            delta=start-d['first']
            d.update(first=frame,start=start,tick=epoch,raw0=d['raw0']+delta,raw1=d['raw1']+delta,
                     upns=d['upns']+28*10**9)
            fields='phase first start tick raw0 raw1 upns hz ready'.split()
            anchors.append((d['raw1']-epoch,b' '.join(line.split()[:4])+b' '+b' '.join(f'{k}={d[k]}'.encode() for k in fields)))
            continue
        if event==b'stackstat':
            writer=decode(data[i+2])
            count=writer['ended']+writer['aborted']
            x=next(intervals(count-prior,writer['tailus']-total))
            prior,total=count,writer['tailus']
            values=[s+t for s,t in zip(values,x)]
            line+=b''.join(f' {k}={v}'.encode() for k,v in zip(BINS,values))
        if event==b'end':
            line=line.replace(b' cancelled=',f' first={frame} start={start} tick={epoch} cancelled='.encode())
        rows.append(line)
    split=next(i for i,l in enumerate(rows) if b' event=window ' in l)
    front=rows[:split]
    triplet=front[-3:]
    check([l.split()[3] for l in triplet]==[b'event=usb',b'event=sync',b'event=sample'],'sample')
    end=anchors[-1][0]//HZ
    for age in range(decode(triplet[-1])['t']+5,end+1,5):
        front.extend(re.sub(rb' t=\d+',f' t={age}'.encode(),l) for l in triplet)
    for tick,line in anchors:
        idx=next((i for i,l in enumerate(front) if b' event=usb ' in l and decode(l)['t']*HZ>=tick),len(front))
        front.insert(idx,line)
    for line in rows[split:]:
        age=end+1+int(line.split()[3] in (b'event=usb',b'event=sync'))
        front.append(re.sub(rb' t=\d+',f' t={age}'.encode(),line))
    return number(front)

def accepted(lines):
    if not lines or b' event=end ' not in lines[-1]:return False
    try:
        base,meta=extract(lines)
        result=extended(base,'6h')
        return result['closed'] and result['clock_verified'] and not meta['bucket_review']
    except (ValueError,KeyError,IndexError,TypeError):
        return False

def main():
    data=json.loads(Path(__file__).with_name('archive6i.json').read_bytes())
    count=0
    for i in [0,3,4,5,6]:
        rows=fixture(data['boots'][i])
        check(len(rows)==117 and accepted(rows),'control')
        for j in range(len(rows)):
            check(not accepted(rows[:j]+rows[j+1:]),'missing')
            count+=1
        def edit(tag,field,new):
            out=rows.copy()
            index=max(j for j,l in enumerate(rows) if b' event='+tag+b' ' in l)
            out[index]=re.sub(rb' '+field+rb'=\d+',b' '+field+b'='+str(new).encode(),rows[index])
            check(out!=rows and not accepted(out),'corruption')
            return out
        for tag,field,value in [(b'anchor',b'hz',24000000),(b'anchor',b'tick',0),
             (b'end',b'first',1),(b'end',b'start',0),(b'stackstat',b'rev',1),
             (b'writerdiag',b't',129),(b'sync',b't',133)]:
            edit(tag,field,value)
        early=number([l.replace(b' t=131 ',b' t=129 ') for l in rows if b' t=130 ' not in l])
        check(len(early)==114 and not accepted(early),'early terminal')
        impossible=rows.copy()
        for j,line in enumerate(rows):
            if b' event=stackstat ' in line:
                w=decode(rows[j+2])
                n=w['ended']+w['aborted']
                impossible[j]=line.split(b' u120=')[0]+f' u120={n} u500=0 u1s=0 over1=0 rev=0'.encode()
        base,info=extract(impossible)
        check(extended(base,'6h')['clock_verified'] and info['bucket_review'] and
              all(delta is None for _,delta in info['histogram']),'isolate bad histogram')
    check(count==585,'coverage')
    print('JOURNAL6J_PASS synthetic 5 aligned, 585 omissions, 40 mutations, 15 impossible histograms isolated')
if __name__=='__main__':main()
