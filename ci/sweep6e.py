"""Batch 500-draw reports with a fixed archive and independent CPython seeds."""
from array import array
from bisect import bisect_left, bisect_right
from contextlib import contextmanager
import ctypes as ct
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
import tempfile
from lab6e import check
from sim6e import waits,simulate


@contextmanager
def compiled():
    with tempfile.TemporaryDirectory() as tmp:
        windows=os.name=='nt'
        path=Path(tmp)/('sweep.dll' if windows else 'sweep.so')
        flags=['-nostdlib','-fuse-ld=lld','-Wl,/noentry'] if windows else ['-fPIC']
        subprocess.run([os.getenv('CC','clang' if windows else 'cc'),'-O3','-shared',*flags,
                        Path(__file__).with_suffix('.c'),'-o',path],check=True,timeout=45)
        lib=ct.CDLL(str(path))
        fn=lib.batch
        u,p=ct.c_uint,ct.c_void_p
        fn.argtypes=[u,u,p,p,p,u,u,p]
        fn.restype=ct.c_int
        try:
            fn.summary=lib.summary
            fn.summary.argtypes=[p,p,p]
            fn.summary.restype=None
            yield fn
        finally:
            if windows:
                import _ctypes
                _ctypes.FreeLibrary(lib._handle)


def prepare(fn,train):
    check(sys.implementation.name=='cpython' and sys.byteorder=='little' and
          array('I').itemsize==ct.sizeof(ct.c_uint)==4,'requires little-endian CPython')
    check(0<len(train)<=256 and all(0<len(s)<=65536 for s in train),'sessions')
    ticks=sorted(set(t for s in train for t in s))
    check(0<=ticks[0]<=ticks[-1]<=3600000 and len(ticks)<=262144 and
          len(ticks)*len(train)<=8000000,'distribution')
    axis=array('I',ticks)
    cdf=array('I')
    for sample in train:
        row=sorted(sample)
        cdf.extend(bisect_right(row,t) for t in ticks)
    low,high=bisect_left(ticks,100),bisect_left(ticks,1000)

    def draw(seed,compact=False):
        words=array('I')
        words.frombytes(Random(seed).getrandbits(32*7000).to_bytes(28000,'little'))
        out=array('I',[0])*2500
        check(fn(len(train),len(axis),axis.buffer_info()[0],cdf.buffer_info()[0],
                 words.buffer_info()[0],low,high,out.buffer_info()[0])==0,'kernel')
        if compact:
            for col in (2,3):
                if max(out[col::5])>10000:
                    for i in range(col,2500,5):
                        if out[i]>10000:
                            out[i]=round(100*round(100*(out[i]-10001)/out[i-col+4],2))
            scratch=array('I',[0])*500
            summary=array('I',[0])*18
            fn.summary(out.buffer_info()[0],scratch.buffer_info()[0],summary.buffer_info()[0])
            a,odd,b,c,e,odd2=summary[:6]
            lows=[a//2 if odd else a/2]
            highs=[e//2 if odd2 else e/2]
            mid=[(b/2+c/2)/2]
            for j in (6,10,14):
                a,b,c,e=summary[j:j+4]
                if j!=6:
                    a,b,c,e=a/100,b/100,c/100,e/100
                lows.append(a)
                highs.append(e)
                mid.append((b+c)/2)
            return mid,list(map(list,zip(lows,highs)))
        return [[twice//2 if n%2 else twice/2,p,
                 a/100 if a<=10000 else round(100*(a-10001)/n,2),
                 b/100 if b<=10000 else round(100*(b-10001)/n,2)]
                for twice,p,a,b,n in zip(*[iter(out)]*5)]
    return draw


def reports(fn,d,seeds):
    train=[waits(s) for s in d['sessions'][:31] if s[1][0]]
    draw=prepare(fn,train)
    template=None
    for seed in seeds:
        if template is None:
            # Keep the standard history checks and invariant observations.
            template=simulate(d,seed,lambda train,draws:draw(seed))
            report=template
        else:
            middle,ranges=draw(seed,True)
            report=dict(template,seed=seed,simulated=middle,range90=ranges,
                        outside=[not a<=v<=b for (a,b),v in zip(ranges,template['observed'])])
        yield json.dumps(report,separators=(',',':'))


def serve(fn,source,destination):
    for line in source:
        first,count=map(int,line.split())
        check(0<=first<=2**32 and 1<=count<=1000,'seed request')
        d=json.loads(Path(__file__).with_name('history.json').read_bytes())
        output='\n'.join(reports(fn,d,range(first,first+count)))+'\n'
        destination.write(output)
        destination.flush()


def main():
    if sys.argv[1:]==['--serve']:
        with compiled() as fn:
            serve(fn,sys.stdin,sys.stdout)
        return
    check(len(sys.argv)<=2,'usage: sweep6e.py [count|--serve]')
    count=int(sys.argv[1]) if len(sys.argv)==2 else 100
    check(1<=count<=1000,'seed count')
    d=json.loads(Path(__file__).with_name('history.json').read_bytes())
    with compiled() as fn:
        for report in reports(fn,d,range(6041,6041+count)):
            print(report)


if __name__=='__main__':
    main()
