"""Anonymous 6J USB replay. Never infer physical presentation from counters."""
import cases6h,partial6h
from journal6j import extract,HZ,BINS
from test_journal6j import decode
from host6h import extended,check
from pathlib import Path
import json
def project(raw):
    check(raw.endswith(b'\n'),'partial line')
    lines=raw.splitlines()
    base,m=extract(lines)
    check(not m['bucket_review'],'unverified histogram')
    closed=b' event=end ' in lines[-1]
    module=cases6h if closed else partial6h
    prepared=module.project(b'\n'.join(base)+b'\n')
    stacks=[decode(l) for l in lines if b' event=stackstat ' in l]
    anchors=[decode(l) for l in lines if b' event=anchor ' in l]
    elapsed=anchors[0]['first']-anchors[0]['tick'] if anchors else None
    item=dict(closed=closed,base=prepared,buckets=[[s[k] for k in BINS] for s in stacks],first_delay=elapsed)
    clean,meta=extract(render(item).splitlines())
    check(meta==m and extended(clean,'6h')==extended(base,'6h'),'projection mismatch')
    return item
def render(item):
    module=cases6h if item['closed'] else partial6h
    lines=[]
    cells=iter(item['buckets'])
    for line in module.render(item['base']).splitlines():
        event=line.split()[3][6:]
        if event==b'stackstat':
            line+=b''.join(f' {k}={v}'.encode() for k,v in zip(BINS,next(cells),strict=True))
        if event in (b'anchor',b'end'):
            d=decode(line)
            elapsed=item['first_delay']
            check(type(elapsed)==int and 0<=elapsed<=22*HZ,'delay')
            frame=24*HZ
            origin=frame+28*HZ
            if event==b'anchor':
                shift=origin-d['first']
                for k in ('raw0','raw1'):d[k]+=shift
                d['upns']+=50*10**9
                fields='phase first start tick raw0 raw1 upns hz ready'
            else:fields='first start tick cancelled drops untracked reason'
            d.update(first=frame,start=origin,tick=frame-elapsed)
            line=b' '.join(line.split()[:4])+b' '+b' '.join(f'{k}={d[k]}'.encode() for k in fields.split())
        lines.append(line)
    check(next(cells,None) is None,'extra counters')
    return b'\n'.join(lines)+b'\n'

def test(data):
    import window6g
    events=data['waits']
    reference=window6g.oracle(events)
    check(reference==window6g.sweep(events) and reference,'desktop replay')
    check(tuple(reference[-1])==(6,593,0,0,0,60,2,9,223,1477),'wait signature')
    counts=[]
    means=[]
    for i,case in enumerate(data['boots']):
        blob=render(case)
        check(case==project(blob),'roundtrip')
        lines=blob.splitlines()
        counts.append(len(lines))
        base,m=extract(lines)
        g=extended(base,'6h')
        check(not m['bucket_review'] and g['closed']==case['closed'],'histogram')
        if not case['closed']:
            check(not any('mean_ms' in t for t in g.get('timing',[])),'open')
            continue
        check(g['clock_verified'] and len(m['histogram'])==3,'clock')
        windows=[decode(l) for l in lines if b' event=window ' in l]
        check([d['slot'] for d in windows]==list(range(4)),'windows')
        means.append([(d['jobs'],d['failed'],d['over30']) for d in windows])
    check(counts==[25,117,114,117,117,117,114],'packet signature')
    check([sum(d[0] for d in group) for group in means[:6]]==[1395,1421,4,4,4,3],'job signature')
    check(sum(d[2] for group in means[:2] for d in group)==2800,'slow tasks')
    check(not any(d[1] for group in means[:6] for d in group),'job failure')
    check(data['motion']==[[],[2608,2608,0,2608,2303,0,0,0,0,0],[2582,2582,0,2582,2316,0,0,0,0,0],[],[],[],[]],'file allocation')
    print('ARCHIVE6J_PASS',counts,sum(counts),reference[-1],data['motion'])
if __name__=='__main__':
    test(json.loads(Path(__file__).with_suffix('.json').read_bytes()))
