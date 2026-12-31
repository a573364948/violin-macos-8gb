"""Same scheduling grid and results on both paths. No compiler time in process runs."""
from pathlib import Path
import sys, json, statistics, subprocess, time
here=Path(__file__).resolve().parent
ci=here
sys.path.insert(0,str(ci))
import cadence6k as c
import os, tempfile
exe=Path(os.environ.get("CAD_ENGINE",here/"cadengine6k.exe"))
pin='1e1acef2c2bee2debab09388f33177eadc260f6fadfd9463f7b174acd5e85acf'
modes=('serial','staged','triple')
def load():
    rows=json.loads((ci/'stock6k.json').read_bytes())
    c.validate(rows)
    return rows,list(c.schedule6k.varied())

def reference(rows,work):
    out=[]
    for key,groups in work:
        for w,seq in enumerate(rows):
            n=len(seq)
            for phase in range(4):
                offset=phase*n//4
                for mode in modes:
                    elapsed=late=0
                    for tasks in groups:
                        i=offset
                        edge=now=release=0
                        for prep,copy in tasks:
                            ready=now+prep*10
                            if mode!='triple':ready=max(ready,release)
                            submit=max(ready+copy*10,release)
                            while edge<=submit:
                                edge+=seq[i]
                                i+=1
                                if i==n:i=0
                            late+=(edge-now)*30>1000000
                            release=(edge+seq[i]+9)//10*10
                            now=release if mode=='serial' else submit
                        elapsed+=release
                    out.append([*key,w,phase,mode,elapsed,late])
    return out

def encode(rows,work):
    nums=[]
    for seq in rows:nums.extend([len(seq),*seq])
    for key,groups in work:
        assert len(groups)==4
        for g in groups:
            nums.append(len(g))
            for a,b in g:nums.extend((a,b))
    return ' '.join(map(str,nums))+'\n'

def decode(data,work):
    timing,*values=map(int,data.split())
    assert len(values)==2304
    it=iter(values)
    return [[*key,w,p,m,next(it),next(it)] for key,g in work for w in range(4)
            for p in range(4) for m in modes],timing/1e6

def native(rows,work):
    data=subprocess.check_output([exe],input=encode(rows,work)+'4\n',text=True,timeout=10)
    return decode(data,work)[0]

def check(out):
    assert c.digest(out)==pin
    return [c.ranking(out,w) for w in ([0],[1,2,3])]


class Engine:
    def __enter__(self):
        self.p=subprocess.Popen([exe],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        self.work=None
        return self

    def __exit__(self,kind,value,tb):
        self.p.stdin.close()
        if kind:self.p.kill()
        rc=self.p.wait(timeout=10)
        self.p.stdout.close()
        if not kind:assert rc==0

    def set(self,rows,work):
        assert len(rows)==4 and len(work)==24
        if self.work is not None:self.p.stdin.write('0\n')
        self.p.stdin.write(encode(rows,work))
        self.work=work
        self.rows=rows

    def run(self,n=4):
        self.p.stdin.write(str(n)+'\n')
        self.p.stdin.flush()
        return decode(self.p.stdout.readline(),self.work)[0]


def sweep(engine,rows):
    # No monotonicity assumption. Find the first tested speed with <=5% misses
    # under every allocation, order and phase in the four original windows.
    assert engine.rows==rows
    speeds=range(1000,4101,50)
    grid=[]
    batches={}
    raw=list(c.schedule6k.raw_orders())
    engine.p.stdin.write('-1\n'+encode([],raw))
    for i in range(0,len(speeds),3):
        triple=tuple(speeds[i:i+3])
        for s in triple:batches[s]=triple
        engine.p.stdin.write('-2 '+' '.join(map(str,triple))+'\n')
        engine.work=[((*key,s),None) for key,g in raw for s in triple]
        grid.extend(engine.run())
    assert len(grid)==24192
    selected={}
    for mode in modes:
        for speed in speeds:
            group=[r for r in grid if r[5]==mode and r[2]==speed]
            assert len(group)==128
            worst=max(r[7] for r in group)
            if worst<=1769//20:
                selected[mode]=[speed,worst]
                break
    # The unpolled, independent ten-swipe trace is only used after selection.
    lean=json.loads((here/'lean6k.json').read_bytes())
    assert len(lean)==1126 and c.digest(lean)=='b1650fb0203d147d2f50a5adc11e09fa49a71c5aab344c80b25cc05fd9933af2'
    tested={}
    for mode,item in selected.items():
        speed=item[0]
        if speed not in tested:
            engine.set(rows[:3]+[lean],list(c.schedule6k.varied(batches[speed])))
            tested[speed]=engine.run()
        out=tested[speed]
        assert [r for r in out if r[3]<3 and r[2]==speed]==[r for r in grid if r[3]<3 and r[2]==speed]
        test=[r[7] for r in out if r[5]==mode and r[2]==speed and r[3]==3]
        assert len(test)==32
        item.append(max(test))
    return c.digest(grid),selected


def bench():
    rows,work=load()
    with Engine() as engine:
        for invalid in ('','0\n','4097\n','2 6928 0\n',encode(rows,work)+'-2 1000 2000 3000\n',
                        encode(rows,work)+'-1\n'+encode([],list(c.schedule6k.raw_orders()))+'-2 0 2000 3000\n'):
            assert subprocess.run([exe],input=invalid,text=True,timeout=10).returncode==1
        engine.set(rows,work)
        expected=check(engine.run())
        for mode,methods in [('resident',dict(python=lambda:reference(rows,work),single=lambda:engine.run(1),native=engine.run)),
                             ('process',{k:lambda k=k:json.loads(subprocess.check_output([sys.executable,'-B',__file__,k],timeout=30)) for k in ('python','native')})]:
            samples={k:[] for k in methods}
            for i in range(5):
                for k in list(methods)[::1 if i%2==0 else -1]:
                    start=time.perf_counter()
                    out=methods[k]()
                    if mode=='resident':out=check(out)
                    elapsed=(time.perf_counter()-start)*1000
                    assert json.dumps(out)==json.dumps(expected)
                    samples[k].append(elapsed)
            med={k:round(statistics.median(v),4) for k,v in samples.items()}
            print('NATIVE6K',mode,med,round(med['python']/med['native'],2),flush=True)
        start=time.perf_counter()
        sig,chosen=sweep(engine,rows)
        assert sig=='51b4099339a05ee564f622a778c5b2153feb414ad9564daaa1e76c15a9ae5f6f'
        assert chosen=={'serial':[3100,82,77],'staged':[3100,85,68],'triple':[3100,84,73]}
        print('NATIVE6K_SWEEP',sig,chosen,round(time.perf_counter()-start,3),flush=True)
        engine.set(rows,work)
        assert check(engine.run())==expected


if __name__=='__main__':
    assert __debug__
    if len(sys.argv)>1:
        print(json.dumps(check({'native':native,'python':reference}[sys.argv[1]](*load()))))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/('engine.exe' if os.name=='nt' else 'engine')
            os.environ['CAD_ENGINE']=str(exe)
            cmd=[os.environ.get('CXX','c++'),'-O3','-std=c++17','-Wall','-Wextra','-Werror']
            if os.name!='nt':cmd.append('-pthread')
            subprocess.run([*cmd,here/'cadengine6k.cpp','-o',exe],cwd=tmp,check=True,timeout=40)
            bench()
