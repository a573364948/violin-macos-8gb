"""Replay diagnostic timings without asserting app movement or panel presentation."""
from pathlib import Path
import json,statistics
import replay6f,partial6h,cases6h
from host6h import report,check
from stream6e import packet

def admission(d):
    i=d['slot']
    return (i in range(4) and d['hz']==38400000 and d['workers']==(4,2,2,4)[i] and
            d['mode']==(1,2,2,1)[i] and not d['failed'] and d['jobs']==d['ok']>=3 and
            0<d['longest']<=d['total']<=d['longest']*d['ok'] and
            0<=d['over30']<=d['over60']<=d['ok'] and
            all(0<=d[k]<=d['total'] for k in ('flush','convert','lease','present')))

def main():
    data=json.loads(Path(__file__).with_suffix('.json').read_bytes())
    import window6g
    cases=data['boots']
    events=data['waits']
    prefixes=window6g.sweep(events)
    check(len(events)==1023 and prefixes==window6g.oracle(events) and prefixes[-1]==(5,509,0,0,0,41,2,4,183,1436),'WS')
    motions=data['motion']
    check(list(map(len,motions))==[4,0,0,4,4,4,4],'motion files')
    rows=[v for group in motions for v in group if v[0]]
    check(len(rows)==14 and sum(v[0] for v in rows)==8519 and
          all(a==b and not c and 0<d<=a for a,b,c,d in rows),'obscured')
    expected=[99,14,27,99,99,99,99]
    accepted={}
    faults=0
    for i,(case,n) in enumerate(zip(cases,expected,strict=True),1):
        module={2:replay6f,3:partial6h}.get(i,cases6h)
        raw=module.render(case)
        check((module.project(raw,True) if i==2 else module.project(raw))==case,'projection')
        lines=raw.splitlines(keepends=True)
        g,=report(raw,'6h')['groups']
        check(len(lines)==n and g['closed']==(n==99),'boot')
        for j in range(n):
            for bad in (b''.join(lines[:j]),b''.join(lines[:j]+lines[j+1:])):
                check(not any('mean_ms' in t for v in report(bad,'6h')['groups'] for t in v.get('timing',[])),'incomplete')
                faults+=1
        if n<99:
            check(not any('mean_ms' in t for t in g.get('timing',[])),'censored')
            continue
        check(g['clock_verified'] and g['timing'][-1]['mean_ms'],'clock')
        windows=[packet(l.strip())[3] for l in lines if b' event=window ' in l]
        check([w['slot'] for w in windows]==[0,1,2,3],'order')
        for d in windows:
            if not admission(d):continue
            for k,v in [('hz',24000000),('failed',1),('workers',0),('mode',0),('ok',0),('total',0),('convert',d['total']+1)]:
                check(not admission(dict(d,**{k:v})),'mutation '+k)
            accepted[i,d['slot']]=d['total']/38400/d['ok']
    check(faults==1072 and len(accepted)==11,'coverage')
    for slot,target in [(2,73.126),(3,40.655)]:
        prediction=statistics.mean(accepted[i,slot] for i in (1,4))
        check(abs(prediction-target)<.001,'training')
        error=max(abs(prediction/accepted[i,slot]-1) for i in (5,6,7))
        check(error<.014,'frozen regression')
    print('ARCHIVE6I_PASS 536 packets 2 partial 1072 stream faults 77 window faults, 509 waits 8519 obscured callbacks, fixed-slot timing only')
if __name__=='__main__':main()
