"""Full 6F CLI comparison including startup, file I/O and all JSON output."""
from pathlib import Path
from statistics import median
import json,sys,subprocess,tempfile,time
from lab6e import check
from replay6f import render
from stream6f import Feed,reference,reports
from read6f import synthetic

def tests(raw):
    expected=reference(raw)
    for step in (1,137,4096,len(raw)):
        feed=Feed()
        for i in range(0,len(raw),step):
            feed.update(raw[i:i+step])
        check(feed.report()==expected,'chunked feed')
        feed.report()['boots'][0]['readwait'][0]['initial'][0]=-1
        feed.update(raw)
        check(feed.report()==expected,'mirror')
    lines=raw.splitlines(keepends=True)
    feed=Feed()
    feed.update(b''.join(lines[1:3]+lines[:1]))
    check(feed.report()==reference(b''.join(lines[:3])),'reordering')
    for bad in (lines[0].replace(b'38400000',b'24000000'),lines[1],lines[0]+lines[0].replace(b'38400000',b'24000000')):
        f=Feed()
        try:f.update(bad)
        except ValueError:pass
        else:raise AssertionError('bad prefix accepted')
        try:f.update(lines[0])
        except ValueError:pass
        else:raise AssertionError('invalid instance reused')
    f=Feed()
    for i,line in enumerate(lines,1):
        f.update(line)
        if i<=30 or i%49==0:
            check(f.report()==reference(b''.join(lines[:i])),'prefix mismatch')

def bench(path,rounds):
    args=[sys.executable,'-B',Path(__file__).with_name('stream6f.py'),path]
    times=[[],[]]
    warm=[[],[]]
    expected=None
    for i in range(rounds):
        for fast in ((0,1) if i%2==0 else (1,0)):
            t=time.perf_counter()
            data=subprocess.check_output(args+([] if fast else ['--full']),timeout=90)
            times[fast].append(time.perf_counter()-t)
            if expected is None:expected=data
            check(expected==data,'reports differ')
            start=time.perf_counter()
            local=b''.join(reports(path,fast))
            warm[fast].append(time.perf_counter()-start)
            check(local==expected,'resident reports differ')
    a,b=map(median,times)
    check(len(expected.splitlines())==len(path.read_bytes().splitlines()),'coverage')
    print('STREAM6F_PASS',len(expected.splitlines()),len(expected),'bytes',rounds,'rounds',
          round(a,5),'s full',round(b,5),'s incremental',round(a/b,2),'x')

    a,b=map(median,warm)
    print('RESIDENT6F_PASS',round(a,5),'s full',round(b,5),'s incremental',round(a/b,2),'x')

if __name__=='__main__':
    tests(b''.join(synthetic()))
    if len(sys.argv)>1:
        bench(Path(sys.argv[1]),3)
    else:
        raw=render(json.loads(Path(__file__).with_name('history6f.json').read_bytes())['boots'])
        tests(raw)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'offline.log'
            p.write_bytes(raw)
            bench(p,3)
