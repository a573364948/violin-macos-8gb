"""Interrupted 6H trial. No automatic return latency or physical display claims."""
import json
from pathlib import Path
import cases6h,partial6h,window6g
from host6h import report,check
from stream6e import packet
from search6h import search,validate,check_search

def main():
    data=json.loads(Path(__file__).with_suffix('.json').read_bytes())
    check(data['return_time_known'] is False,'unknown return')
    counts=[]
    sig=[]
    for i,case in enumerate(data['boots']):
        adapter=cases6h if i else partial6h
        raw=adapter.render(case)
        check(adapter.project(raw)==case,'round trip')
        rows=raw.splitlines(keepends=True)
        counts.append(len(rows))
        g,=report(raw,'6h')['groups']
        check(g['closed']==bool(i),'closure')
        if i:
            slots=[packet(l.strip())[3]['jobs'] for l in rows if b' event=window ' in l]
            gpu,=[packet(l.strip())[3] for l in rows if b' event=gpuwait ' in l]
            sig.append((g['timing'][-1]['raw_counts']['nj'],slots,gpu['budget']))
        if i==1:
            w=[dict(x.split(b'=') for x in l.split()[5:]) for l in rows if b' event=writerdiag ' in l][-1]
            check(all(int(w[k])==1 for k in b'wt ended x2 to2 no2 tr2'.split()) and int(w[b'aborted'])==0,'single')
            delay=validate(int(w[b'tailus']),int(w[b'us2']))
            check(delay==577932,'delay')
            check_search(search(delay))
        for j in range(len(rows)):
            for bad in (b''.join(rows[:j]),b''.join(rows[:j]+rows[j+1:])):
                check(not any('mean_ms' in t for v in report(bad,'6h')['groups']
                              for t in v.get('timing',[])),'incomplete conversion')
    check(counts==[27,99,99,101,99,99,99] and sum(counts[:-1])==data['usb_packets']==524 and
          counts[-1]==data['persistent_packets']==99,'sources')
    check(sig==[(4,[0,0,0,0],0),(136,[99,20,0,0],0),(129,[99,22,0,0],1),
                (135,[99,21,0,0],0),(131,[95,19,0,0],0),(158,[97,46,0,0],0)],'window signature')
    w=data['waits']
    check(len(w)==1309 and all(0<=t<=120000 and kind in range(4) and key==int(kind in (1,2))
                               for t,kind,key in w),'wait schema')
    results=window6g.sweep(w)
    check(results==window6g.oracle(w) and results[-1]==(6,651,0,0,1,51,4,3,177,2006),'wait coverage')
    print('ARCHIVE6H_PASS 524 USB + 99 persistent, 1 partial, 1246 faults, 651 waits, return time unknown')

if __name__=='__main__':main()
