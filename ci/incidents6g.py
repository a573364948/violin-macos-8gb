"""Anonymous review of later 6G boots. Never infer queue occupancy from idle counters."""
import json
from pathlib import Path
from lab6e import check,HZ
from preview6f import report
from exception6g import project,render
from replay6g import ready
from writer6f import FIELDS
from stream6e import packet

def describe(case):
    raw=render(case)
    b=ready(raw)
    a,z=b['timing']
    w=[dict(zip(['t']+FIELDS,row[2:],strict=True)) for row in case['extra'] if row[1]=='writerdiag'][-1]
    c=z['raw_counts']
    ticks=z['raw_ticks']
    gpu,=[packet(l)[3] for l in raw.splitlines() if b' event=gpuwait ' in l]
    return (c['nj'],c['nj']-a['raw_counts']['nj'],c['nc'],c['rf'],c['cp'],
            w['ct'],w['ended'],w['aborted'],gpu['budget'],ticks['ls']-ticks['mx'])

def test():
    cases=json.loads(Path(__file__).with_name('incidents6g.json').read_bytes())
    n=0
    for case in cases:
        raw=render(case)
        check(project(raw)==case,'anonymous projection')
        rows=raw.splitlines(keepends=True)
        n+=len(rows)
        for i in range(len(rows)):
            for bad in (b''.join(rows[:i]),b''.join(rows[:i]+rows[i+1:])):
                check(not any('mean_ms' in t for g in report(bad)['groups'] for t in g.get('timing',[])),
                      'partial conversion')
    late,aborted,active=map(describe,cases[:3])
    check(late==(3,0,1,1,0,1,1,0,0,0),'late signature')
    check(aborted==(6,0,2,2,0,1,0,1,1,21),'abort signature')
    check(active[:5]==(154,124,10,7,3),'active signature')
    check(describe(cases[3])[:5]==(177,112,7,3,4),'second active signature')
    raw=render(cases[1])
    for a,b in ((b'kind=3',b'kind=4'),(b'replyus=2001593',b'replyus=2001594'),
                (b'target=2 ',b'target=3 ')):
        check(a in raw,'fault target')
        try:project(raw.replace(a,b,1))
        except ValueError:continue
        raise AssertionError('altered early identity')
    print('INCIDENT6G_PASS',len(cases),'boots',n,'packets',2*n,'omissions and cuts, short failure us',21e6/HZ)

if __name__=='__main__':test()
