"""Identical historical sampling and output, measured including marshaling and decoding."""
from pathlib import Path
import ctypes as ct
from array import array
from itertools import chain
import argparse,json,os,random,subprocess,tempfile,time
from statistics import median
from sim6e import waits,metrics
from lab6e import check


def reference(train,draws):
    return [metrics([t for i in ids for t in train[i]]) for ids in draws]


def bind(path):
    lib=ct.CDLL(str(path))
    fn=lib.replay
    fn.argtypes=[ct.c_uint,ct.c_uint,ct.c_void_p,ct.c_void_p,ct.c_size_t,ct.c_char_p,ct.c_void_p]
    fn.restype=ct.c_int
    return fn


def native(fn,train,draws):
    check(0<len(train)<=256 and 0<len(draws)<=100000 and all(len(row)==7 for row in draws),'shape')
    ids=bytes(chain.from_iterable(draws))
    lengths=array('I',map(len,train))
    data=array('I',chain.from_iterable(train))
    out=array('I',[0])*(len(draws)*5)
    check(out.itemsize==ct.sizeof(ct.c_uint) and len(ids)==len(draws)*7,'layout')
    check(fn(len(train),len(draws),lengths.buffer_info()[0],data.buffer_info()[0],len(data),
             ids,out.buffer_info()[0])==0,'native rejection')
    return [[twice//2 if n%2 else twice/2,p,a/100 if a<=10000 else round(100*(a-10001)/n,2),
             b/100 if b<=10000 else round(100*(b-10001)/n,2)]
            for twice,p,a,b,n in zip(*[iter(out)]*5)]


def benchmark(exe,train,count=500,rounds=5):
    rng=random.Random(6041)
    inputs=[rng.choices(range(len(train)),k=7) for _ in range(count)]
    # Include startup, serialization, validation and result decoding for native.
    elapsed=[[],[]]
    out=[None,None]
    for i in range(rounds):
        for which in ((0,1) if i%2==0 else (1,0)):
            t=time.perf_counter()
            out[which]=native(exe,train,inputs) if which else reference(train,inputs)
            elapsed[which].append(1000*(time.perf_counter()-t))
        check(out[0]==out[1],'native algorithm mismatch')
    a,b=map(median,elapsed)
    print('CDF_PASS',count,'draws',rounds,'rounds',round(a,3),'ms reference',
          round(b,3),'ms native',round(a/b,2),'x')


def build(exe):
    subprocess.run([os.environ.get('CXX','c++'),'-std=c++20','-O3','-fPIC','-shared',Path(__file__).with_suffix('.cpp'),
                    '-o',exe],check=True,timeout=90)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seeds',type=int,default=0,help='run N full models in one process')
    parser.add_argument('--reference',action='store_true')
    args=parser.parse_args()
    check(0<=args.seeds<=1000,'seed count')
    from sim6e import simulate
    d=json.loads(Path(__file__).with_name('history.json').read_bytes())
    train=[waits(s) for s in d['sessions'][:31] if s[1][0]]
    with tempfile.TemporaryDirectory() as tmp:
        if args.seeds and args.reference:
            for i in range(args.seeds):
                print(json.dumps(simulate(d,6041+i),separators=(',',':')))
            return
        path=Path(tmp)/'cdf.so'
        t=time.perf_counter()
        build(path)
        exe=bind(path)
        build_ms=round((time.perf_counter()-t)*1000,2)
        if args.seeds:
            for i in range(args.seeds):
                print(json.dumps(simulate(d,6041+i,lambda train,draws:native(exe,train,draws)),separators=(',',':')))
            return
        for seed in (6041,6042,6043):
            fast=simulate(d,seed,lambda train,draws:native(exe,train,draws))
            check(json.dumps(fast)==json.dumps(simulate(d,seed)),'full model mismatch')
        print('CDF_BUILD_MS',build_ms)
        edge=[[0],[99,100,101],[999,1000,1001],[0,0,0,0],[2,3],[1000],[3600000]]
        draws=[[i]*7 for i in range(7)]+[list(range(7))]
        check(reference(edge,draws)==native(exe,edge,draws),'thresholds')
        ties=[[0]*31+[1001],[0]*159+[101]]
        check(reference(ties,draws[:2])==native(exe,ties,draws[:2]),'half-centipercent')
        benchmark(exe,train)
        benchmark(exe,train,5000,5)


if __name__=='__main__':
    main()
