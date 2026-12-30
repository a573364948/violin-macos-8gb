"""Read-only incident preview. Keep interrupted, corrupt and complete boots separate."""
from pathlib import Path
import json,re,sys
from lab6e import check,clock
from read6f import HEADER
from stream6e import packet
from stream6f import Feed
from early6f import CounterRegression,inspect
from timing6f import unpack
from repeat6f import repeat

def boot_report(lines):
    if any(b' event=timediag ' in l for l in lines):
        normal,samples,positions=unpack(lines)
        try:
            item=boot_report(normal)
        except CounterRegression as exc:
            raise CounterRegression(positions[exc.seq-1]) from exc
        check(item['profile']=='early','timing needs early diagnostics')
        stable=clock([packet(l)[3] for l in normal if b' event=anchor ' in l])
        if item['closed']:
            usb,sync,end=[packet(l) for l in lines[-3:]]
            check((usb[2],sync[2],end[2])==('usb','sync','end'),'timing terminal order')
            check(samples[-1]['t']<=sync[3]['t']==usb[3]['t'],'timing terminal bounds')
        review=any(d['busy'] or d['lost'] or d['nogate'] for d in samples)
        if not item['closed'] or not stable or review or item['writer_review']:
            for sample in samples:
                for key in ('mean_ms','interval_ms','max_cpu_lease_ms'):
                    sample.pop(key,None)
        return dict(item,profile='timed',timing=samples,clock_verified=stable,
                    timing_review=(item['closed'] and not stable) or review)
    repeated=[]
    block=b''.join(line+b'\n' for line in lines)
    if any(b' event=earlydiag ' in l or b' event=writerdiag ' in l for l in lines):
        b,events,due=inspect(block)[0]
        base=b['base']
        review=[f for _,f in b['writer'] if f]
        if not review:
            repeated=[repeat(d) for d,_ in b['writer']]
        gpu=None
        for line in lines:
            if b' event=sync ' in line:
                d=packet(line)[3]
                if d['gpu_failed'] and gpu is None:gpu=d['t']
        profile='early'
        pending=b['pending']
    else:
        stream=Feed()
        stream.update(block)
        base=stream.report()['boots'][0]
        gpu=base['first_gpu_failure_s']
        events=[]
        due=None
        review=[]
        pending=False
        profile='6F-compatible'
    return dict(profile=profile,closed=base['closed'],first_display=base['first_failure_s'],
                first_gpu_write=gpu,pending_gate=base['pending_gate_s'],pending_writer=pending,
                pending_early=due,wait_samples=len(base['readwait']),writer_review=review,repeats=repeated,
                early=[[d[k] for k in ('t','budget','fatal','count','kind')] for d in events])

def report(raw):
    groups={}
    bad=set()
    rejected=0
    body,_,tail=raw.rpartition(b'\n')
    for line in body.split(b'\n') if body else ():
        line=line.removesuffix(b'\r')
        match=re.match(HEADER,line)
        if not match:
            rejected+=1
            continue
        key,num=match.groups()
        rows=groups.setdefault(key,{})
        if len(line)+1>=416 or len(num)>3 or not int(key,16) or not 1<=int(num)<=128:
            bad.add(key)
            continue
        i=int(num)
        if rows.setdefault(i,line)!=line:bad.add(key)
    out=[]
    for j,(k,g) in enumerate(groups.items(),1):
        try:
            check(k not in bad and g and len(g)==max(g),'invalid group')
            check(all(re.fullmatch(rb'[ -~]+',l) for l in g.values()),'text')
            lines=[g[i] for i in sorted(g)]
            try:
                item=boot_report(lines)
            except CounterRegression as exc:
                item=dict(closed=False,invalid=True,counter_drop_seq=exc.seq)
                # Independently validate only the prefix. Never promote it to a result.
                prefix=lines[:exc.seq-1]
                if any(b' event=earlydiag ' in l for l in prefix):
                    prior=boot_report(prefix)
                    if not prior['closed'] and not prior['writer_review']:
                        item['prior_early']=prior['early']
        except (ValueError,IndexError,KeyError):
            item=dict(closed=False,invalid=True)
        out.append(dict(item,group=j))
    return dict(profile='preview',groups=out,tail=len(tail),unassigned=rejected,
                uncertain=bool(rejected or any(r.get('invalid') or r.get('writer_review') or r.get('timing_review') for r in out)))

if __name__=='__main__':
    print(json.dumps(report(Path(sys.argv[1]).read_bytes()),separators=(',',':')))
