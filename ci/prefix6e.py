"""Compare complete per-line JSON reports, including file reads and serialization."""
from pathlib import Path
from statistics import median
import argparse
import hashlib
import subprocess
import sys
import json
import tempfile
import time
from fault6e import fixture
from project6e import archived
from lab6e import check
from stream6e import Incremental, replay


def reports(path,fast):
    cmd=[sys.executable,'-B',Path(__file__).with_name('stream6e.py'),'--updates',path]
    if not fast:
        cmd.append('--full')
    return subprocess.check_output(cmd,timeout=75)


def benchmark(path,rounds):
    updates=len(path.read_bytes().splitlines())
    check(updates>0,'empty stream')
    elapsed=[[],[]]
    expected=None
    for r in range(rounds):
        for mode in ((0,1) if r%2==0 else (1,0)):
            t=time.perf_counter()
            data=reports(path,mode)
            elapsed[mode].append(time.perf_counter()-t)
            if expected is None:
                expected=data
                check(len(data.splitlines())==updates,'lost updates')
            check(data==expected,'per-line output differs')
    a,b=map(median,elapsed)
    print('PREFIX_BENCH_PASS',len(expected.splitlines()),'updates',len(expected),'bytes',
          rounds,'rounds',round(a,6),'s full',round(b,6),'s incremental',round(a/b,2),'x')


def synthetic():
    for i in range(1,25):
        rows=fixture(i%2==0)
        if i==24:
            rows=rows[:11]
        for line in rows:
            yield line.replace('run=0000000000000001',f'run={i:016x}').encode()


def tests():
    lines=list(synthetic())
    sample=b''.join(lines[:49])
    for size in (1,29,1024,len(sample)):
        engine=Incremental()
        for i in range(0,len(sample),size):
            result=engine.feed(sample[i:i+size])
            if size!=1 or i%251==0:
                check(result==replay(sample[:i+size]),'partial update differs')
        check(result==replay(sample),'chunking')
    engine=Incremental()
    original=engine.feed(lines[0])
    original['boots'][0]['closed']=True
    check(engine.feed(lines[0])==replay(lines[0]),'shared result or duplicate')
    shuffled=lines[:23]
    shuffled[2],shuffled[3]=shuffled[3],shuffled[2]
    raw=b''.join(shuffled)
    check(Incremental().feed(raw)==replay(raw),'same-batch order')
    for raw in (lines[1],lines[0]+lines[2],lines[0]+lines[0].replace(b'38400000',b'24000000'),
                lines[0]+lines[22].replace(b'seq=23 ',b'seq=2 '),b''.join(lines[:23])+lines[1].replace(b'seq=2 ',b'seq=24 ')):
        for call in (replay,Incremental().feed):
            try:
                call(raw)
            except ValueError:
                continue
            raise AssertionError('malformed data')
    _,second=[i for i,l in enumerate(lines[:23]) if b'event=sync ' in l]
    engine=Incremental()
    prefix=b''.join(lines[:second]).replace(b'wait_failed=0',b'wait_failed=1')
    check(engine.feed(prefix)['boots'][0]['first_failure_s']==0,'missing first failure')
    try:
        engine.feed(lines[second])
    except ValueError:
        pass
    else:
        raise AssertionError('counter reset across chunks')
    via_crlf=sample.replace(b'\n',b'\r\n\r\n')
    engine=Incremental()
    for l in via_crlf.splitlines(keepends=True):
        result=engine.feed(l)
    check(result==replay(via_crlf)==replay(sample),'line boundaries')
    engine=Incremental()
    for chunk in [lines[1],lines[0]]:
        try:
            engine.feed(chunk)
        except ValueError:
            continue
        raise AssertionError('resumed corrupt stream')
    print('INCREMENTAL_PASS')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('path',type=Path,nargs='?')
    args=ap.parse_args()
    tests()
    if args.path:
        benchmark(args.path,4)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'generated.log'
            path.write_bytes(b''.join(archived()))
            # Digest of local full-replay numeric JSON lines with LF endings.
            digest=hashlib.sha256(reports(path,True).replace(b'\r\n',b'\n')).hexdigest()
            check(digest=='e74df7370f3863b8cec76183850eb41a5e818e10198d46c82c40863aab179251','archive parity')
            print('ARCHIVE_ALERT_PASS 531 updates')
            benchmark(path,4)
