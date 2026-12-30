"""Same in-memory counters at every record, compared against independent prefix scans.
Only anonymous regression fixtures are read. No live input.
"""
from pathlib import Path
import sys,time,json,subprocess,statistics
from archive6j import render,decode,check
ALARMS='errors refused wait_failed producer_failed begin_missing begin_other end_missing gpu_failed'.split()
def events():
    data=json.loads(Path(__file__).with_name('archive6j.json').read_bytes())
    return [(i,line) for i,d in enumerate(data['boots']) for line in render(d).splitlines()]
def direct(rows):
    out=[]
    for end in range(1,len(rows)+1):
        groups={}
        for i,line in rows[:end]:
            tag=line.split()[3][6:]
            groups.setdefault(i,[]).append((tag,decode(line)))
        snapshot=[]
        for g in groups.values():
            by={}
            for tag,d in g:by.setdefault(tag,[]).append(d)
            sync=by.get(b'sync',[])
            first=next((k for k,(tag,d) in enumerate(g) if tag==b'anchor'),None)
            last=next((k for k,(tag,d) in enumerate(g) if tag==b'anchor' and d['phase']==5),None)
            alarm=None
            if first is not None and last is not None:
                before=[d for tag,d in g[:first] if tag==b'sync']
                after=[d for tag,d in g[last+1:] if tag==b'sync']
                if before and after:alarm=[after[0][k]-before[-1][k] for k in ALARMS]
            tasks=by.get(b'window',[])
            snapshot.append([len(g),len(by.get(b'anchor',[])),bool(by.get(b'end')),sum(x['jobs'] for x in tasks),
                             sum(x['failed'] for x in tasks),sum(x['over30'] for x in tasks),
                             sync[-1]['t'] if sync else None,alarm])
        out.append(snapshot)
    return out

def incremental(rows):
    out=[]
    groups=[]
    for i,line in rows:
        tag=line.split()[3][6:]
        d=decode(line)
        if i==len(groups):
            groups.append([0,0,False,0,0,0,None,None])
            prior=None
        g=groups[i]
        g[0]+=1
        if tag==b'anchor':g[1]+=1
        if tag==b'end':g[2]=True
        if tag==b'window':
            g[3]+=d['jobs']
            g[4]+=d['failed']
            g[5]+=d['over30']
        if tag==b'sync':
            g[6]=d['t']
            if g[1]==0:prior=d
            if g[1]==6 and prior and g[7] is None:g[7]=[d[k]-prior[k] for k in ALARMS]
        out.append([s.copy() for s in groups])
    return out
def main():
    if len(sys.argv)==2:
        print(json.dumps({'direct':direct,'incremental':incremental}[sys.argv[1]](events()),separators=(',',':')))
        return
    rows=events()
    slow=[];fast=[]
    for _ in range(3):
        t=time.perf_counter()
        a=direct(rows)
        u=time.perf_counter()
        b=incremental(rows)
        v=time.perf_counter()
        check(a==b and len(a)==len(rows),'prefix mismatch')
        slow.append(u-t)
        fast.append(v-u)
    print('ROLLUP6J_IN_PROCESS',len(rows),'ms',round(statistics.median(slow)*1000,3),
          round(statistics.median(fast)*1000,3),'ratio',round(statistics.median(slow)/statistics.median(fast),2))
    cold={'direct':[],'incremental':[]}
    for i in range(3):
        for name in (list(cold) if i%2==0 else reversed(cold)):
            t=time.perf_counter()
            out=subprocess.check_output([sys.executable,'-B',__file__,name],timeout=45)
            data=json.loads(out)
            cold[name].append(time.perf_counter()-t)
            check(data==a,'cold mismatch')
    x,y=map(statistics.median,cold.values())
    print('ROLLUP6J_PROCESS',len(rows),'ms',round(x*1000,3),round(y*1000,3),'ratio',round(x/y,2))
if __name__=='__main__':main()
