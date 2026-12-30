"""Exercise numeric timing summaries with synthetic, explicitly marked test inputs."""
import json,re
from pathlib import Path
from early6f import synthetic
from replay6f import render
from timing6f import KEYS,encode
from preview6f import report
from lab6e import check


def fixture():
    boots=json.loads(Path(__file__).with_name('history6f.json').read_bytes())['boots']
    i=0
    for line in synthetic(render([boots[5]])):
        i+=1
        yield re.sub(rb' seq=\d+ ',b' seq=%d '%i,line)
        early=b' event=earlydiag phase=1 ' in line
        if not early and b' event=writerdiag ' not in line:continue
        age=int(re.search(rb' t=(\d+)',line)[1])
        if not early and age<85:continue
        n=1 if early else 3
        d=dict.fromkeys(KEYS,0)
        d.update(phase=int(not early),t=age,nj=2*n,ng=0,nc=n,nb=n,cp=n,
                 wk=76800*n,qu=76800*n,gt=230400*n,ls=76800*n,mx=76800)
        i+=1
        yield line.split(b' seq=')[0]+b' seq=%d event='%i+encode(d)+b'\n'


def tests():
    lines=list(fixture())
    data=b''.join(lines)
    i,j=[k for k,l in enumerate(lines) if b' event=timediag ' in l]
    base=report(data)
    check(not base['uncertain'] and report(b''.join(reversed(lines)))==base,'clock or order')
    b=base['groups'][0]
    check(b['closed'] and b['clock_verified'] and len(b['repeats'])==3,'timed summary')
    m=b['timing'][1]['interval_ms']
    check((m['worker'],m['queue'],m['gate'],m['lease'])==(1,1,3,2),'denominators')
    for key in (i,j):
        cut=b''.join(lines[:key+1])
        for size in range(1,len(lines[key])+1):
            row=report(cut[:-size])['groups'][0]
            check(not row['closed'] and len(row.get('timing',[]))==int(key==j),'partial')
    def change(idx,**kw):
        payload=lines[idx].split(b' event=')[1]
        d={k.decode():int(v) for k,v in re.findall(rb'(\w+)=(\d+)',payload)}
        d.update(kw)
        return report(data.replace(payload,encode(d)+b'\n'))
    for kw in (dict(nj=1),dict(wf=5),dict(ng=6),dict(nc=4),dict(rf=1),dict(cp=0),
               dict(phase=0),dict(t=400),dict(mx=100),dict(mx=2**64),dict(bz=1),
               dict(ls=2000000),dict(nc=2**32),dict(wk=0)):
        check(change(j,**kw)['groups'][0].get('invalid'),'corrupt timing accepted')
    absent=change(j,ng=1)
    check(absent['uncertain'] and 'mean_ms' not in absent['groups'][0]['timing'][1],'ungated')
    lost=change(j,lo=1)
    check(lost['uncertain'] and 'mean_ms' not in lost['groups'][0]['timing'][1],'lost')
    busy=change(i,**dict(dict.fromkeys(KEYS[2:],0),bz=1))
    check(busy['uncertain'] and 'interval_ms' not in busy['groups'][0]['timing'][1],'busy')
    check(report(data.replace(b'38400000',b'24000000',1))['uncertain'],'clock')
    check(report(data.replace(lines[i],b''))['uncertain'],'gap')
    for result in (busy,lost,absent,report(b''.join(lines[:j+1])),report(b''.join(lines[:i+1]))):
        for sample in result['groups'][0]['timing']:
            check(not any(key.endswith('_ms') for key in sample),'unqualified conversion')
            check('ls' in sample['raw_ticks'] and 'nj' in sample['raw_counts'],'raw timing')
    terminal=int(re.search(rb' t=(\d+)',lines[-2])[1])
    lower=int(re.search(rb' t=(\d+)',lines[j-1])[1])
    for second in (lower-1,lower,terminal,terminal+1):
        check(change(j,t=second)['uncertain']==(second<lower or second>terminal),'time boundary')
    for idx in (-3,-2):
        altered=re.sub(rb' t=\d+ ',b' t=%d '%(terminal+1),lines[idx])
        check(report(data.replace(lines[idx],altered))['groups'][0].get('invalid'),'terminal disagreement')
    for a,c in ((-4,-3),(-3,-2),(-2,-1)):
        rows=lines.copy()
        for dest,src in ((a,c),(c,a)):
            rows[dest]=lines[dest].split(b' event=')[0]+b' event='+lines[src].split(b' event=')[1]
        check(report(b''.join(rows))['groups'][0].get('invalid'),'terminal order')
    print('TERMINAL_PASS 4 bounds, 2 disagreements, 3 swaps, raw counters retained')
    print('TIMING_PASS',len(lines[i])+len(lines[j]),'tail cuts, 14 mutations, busy, lost, clock and gap')


if __name__=='__main__':tests()
