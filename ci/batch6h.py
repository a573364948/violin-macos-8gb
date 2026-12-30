"""Compare every policy and outcome on the same delay grid, including packing."""
import ctypes as ct,os,subprocess,tempfile,json,hashlib,time,statistics
from contextlib import contextmanager
from pathlib import Path
from search6h import schedules,evaluate,validate

@contextmanager
def compiled():
    with tempfile.TemporaryDirectory() as tmp:
        win=os.name=='nt'
        path=Path(tmp)/('grid.dll' if win else 'grid.so')
        flags=['-ffreestanding','-nostdlib','-fuse-ld=lld','-Wl,/noentry'] if win else ['-fPIC']
        subprocess.run([os.getenv('CC','clang' if win else 'cc'),'-O3','-shared',*flags,
                        Path(__file__).with_suffix('.c'),'-o',path],check=True,timeout=45)
        lib=ct.CDLL(str(path))
        fn=lib.grid
        u=ct.c_uint
        fn.argtypes=[u,ct.POINTER(u)]*4+[ct.POINTER(u)]
        fn.restype=None
        try:yield fn
        finally:
            if win:
                import _ctypes
                _ctypes.FreeLibrary(lib._handle)

def batch(fn,delays,deliveries,jitters):
    policies=list(schedules())
    size=len(delays)*len(deliveries)*len(jitters)
    if not 0<size<=10000000:raise ValueError('size')
    def pack(values):
        if not all(type(v)==int and 0<=v<=1000000000 for v in values):raise ValueError('range')
        return (ct.c_uint*len(values))(*values)
    assert all(0<=c<=8 and (not c or 0<p<=2000000) for m,p,c in policies)
    params=pack([v for m,p,c in policies for v in (int(m=='notify'),p,c)])
    out=(ct.c_uint*(len(policies)*5))()
    fn(len(policies),params,len(delays),pack(delays),len(deliveries),pack(deliveries),len(jitters),pack(jitters),out)
    rows=[]
    for k,policy in enumerate(policies):
        a,b,c,d,e=out[k*5:k*5+5]
        rows.append(dict(policy=policy,cases=size*3,success_input=size,recovered=a,
                         attempts=b,worst_calls=c,worst_us=d or None,delivered_us=e or None))
    return rows

def select(rows):
    # Preserve coverage and the pessimistic order at the one-second boundary.
    result={}
    for mode in ('ordinary','timer','notify'):
        for budget in (1,3,5,9):
            valid=[r for r in rows if r['policy'][0]==mode and r['worst_calls']<=budget and
                   (not r['policy'][2] or r['policy'][1]*r['policy'][2]>1000000)]
            if valid:
                result[mode+str(budget)]=min(valid,key=lambda r:(-r['recovered'],r['worst_us'] or 10**9,r['delivered_us'] or 10**9,r['attempts']))
    return result

def full(delay,fn=None):
    delays=sorted(set([delay,0,1,120000,1759091,2000001,*range(777,1000001,7331),
                       *(p*c+delta for _,p,c in schedules() if c for delta in (-1,0,1))]))
    args=(delays,[0,1,9000,45000],[0,24000])
    rows=batch(fn,*args) if fn else [evaluate(p,*args) for p in schedules()]
    return dict(samples=len(delays),rows=rows,chosen=select(rows))

def benchmark(delay):
    assert __debug__
    start=time.perf_counter()
    times=[[],[]]
    expected=None
    with compiled() as fn:
        build=time.perf_counter()-start
        for order in ((0,1),(1,0),(0,1)):
            for i in order:
                start=time.perf_counter()
                result=full(delay,fn if i else None)
                blob=json.dumps(result,sort_keys=True,separators=(',',':')).encode()
                times[i].append(time.perf_counter()-start)
                if expected is None:expected=blob
                assert blob==expected
        # Exact collision, cancelled, and coincident notification checks.
        for extra in (([0,1,15999,16000],[0,1,16000],[0,1]),([delay],[0],[0])):
            assert batch(fn,*extra)==[evaluate(p,*extra) for p in schedules()]
    a,b=map(statistics.median,times)
    assert len(result['chosen'])==12
    return dict(policies=len(result['rows']),samples=result['samples'],cases=sum(r['cases'] for r in result['rows']),chosen=result['chosen'],
                digest=hashlib.sha256(expected).hexdigest(),build=build,seconds=times,
                resident=a/b,including_build=a/(b+build))

if __name__=='__main__':
    # Synthetic grid for CI. No private source or device is required.
    r=benchmark(validate(679422,120000))
    assert r['cases']==900480 and r['policies']==140
    chosen=r.pop('chosen')
    assert chosen['notify5']['recovered']<chosen['notify5']['success_input']
    print('BATCH6H_PASS',json.dumps(r))
