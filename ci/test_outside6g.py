"""Synthetic notice counters over anonymous 6G fixtures. No hardware claims."""
import json,re
from pathlib import Path
from exception6g import render
from outside6g import report,FIELDS,NOTICE,check

def build(lines,late):
    out=[]
    for l in lines:
        if b' event=writerdiag ' in l:
            l+=b' x2=1 to2=1 sw2=0 tr2=%d no2=1 us2=120000'%(1+late)
        if late and b' event=stackstat ' in l:
            l+=b' badthread=0 baddest='+l.split(b'rejected=')[1]+b' badend=0 armed2=1 done2=1 intm2=1 stop2=0 take2=1 miss2=0 skip2=0'
        out.append(l)
    return b'\n'.join(out)+b'\n'

def variants(blob,late):
    yield 'intact',blob,True
    yield 'torn',blob[:-1],False
    yield 'retry',re.sub(rb' tr2=\d+ ',b' tr2=3 ' if late else b' tr2=2 ',blob),False
    if late:
        for k in (b'miss2',b'skip2'):
            yield k.decode(),blob.replace(b' tr2=2 ',b' tr2=1 ').replace(b'take2=1',b'take2=0').replace(k+b'=0',k+b'=1'),True
        yield 'skew',re.sub(rb'baddest=\d+',b'baddest=0',blob),True
    for k in FIELDS+(NOTICE if late else []):
        pattern=rb' '+k.encode()+rb'=\d+'
        for i,m in enumerate(re.finditer(pattern,blob)):
            for name,value in [('missing',b''),('overflow',b' '+k.encode()+b'='+str(2**(64 if k=='us2' else 32)).encode())]:
                yield f'{name}-{k}-{i}',blob[:m.start()]+value+blob[m.end():],False
    for i,l in enumerate(blob.splitlines(keepends=True)):
        if b' event=writerdiag ' in l or b' event=stackstat ' in l:
            yield 'gap-'+str(i),blob.replace(l,b''),False
            yield 'prefix-'+str(i),blob.split(l)[0]+l,False

def run():
    def read(name):return json.loads(Path(__file__).with_name(name+'6g.json').read_bytes())
    cases=[read('history')]+read('holdout')+read('incidents')
    counts=[0,0]
    check(len(cases)==7,'fixture coverage')
    for case in cases:
        lines=render(case).splitlines()
        for late in (False,True):
            for name,data,expected in variants(build(lines,late),late):
                a=report(data)
                g,=a['groups']
                converted=any('mean_ms' in t for t in g.get('timing',[]))
                check(converted==expected,name)
                if expected:
                    check(g['closed'] and not a['uncertain'] and not a['tail'],name)
                    if late and name!='skew':
                        check(all(n['stable'] for n in g['notices']),'reason skew')
                counts[int(converted)]+=1
    check(counts==[1120,35],'matrix size')
    print('OUTSIDE6G_PASS',len(cases),'boots',counts[0],'suppressed',counts[1],'accepted, synthetic counters')
if __name__=='__main__':run()
