"""Anonymous 6G fixtures with synthetic 6H fields and bounded trigger experiments."""
import json,re
from pathlib import Path
from test_outside6g import build
from host6h import report,REASONS,FIELDS,CB,check
from cases6h import project,render
from exception6g import render as original
from search6h import search,check_search,validate
def fixture(lines,mode):
    blob=build(lines,True)
    if mode=='6h':
        return re.sub(rb' armed2=.*',b' retry6=1 reject6=0',blob).replace(b'tr2=2',b'tr2=1')
    return blob.replace(b' skip2=0',b' skip2=0 offer6=2 exit6=2 enter6=2 gate6=2 return6=2 fail6=0 veto6=0')

def variants(blob,mode):
    yield 'valid',blob,True
    yield 'skew',re.sub(rb'baddest=\d+',b'baddest=0',blob),True
    yield 'cut',blob[:-1],False
    if mode=='6h':
        yield 'bad_retry',blob.replace(b'reject6=0',b'reject6=2'),False
        yield 'retry',blob.replace(b'tr2=1',b'tr2=2'),False
        yield 'downgrade',re.sub(rb' badthread=.*',b'',blob),False
    else:
        for name in (b'offer6',b'exit6',b'enter6',b'gate6',b'return6',b'fail6',b'veto6'):
            yield 'pending',re.sub(b' '+name+rb'=\d+',b' '+name+b'=3',blob),True
    for key in REASONS+FIELDS+(['retry6','reject6'] if mode=='6h' else CB):
        for m in re.finditer(rb' '+key.encode()+rb'=\d+',blob):
            for v in (b'',b' '+key.encode()+b'='+str(1<<(64 if key=='us2' else 32)).encode()):
                yield key,blob[:m.start()]+v+blob[m.end():],False


def main():
    assert __debug__
    def read(name):return json.loads(Path(__file__).with_name(name+'6g.json').read_bytes())
    cases=[read('history')]+read('holdout')+read('incidents')
    counts=[0,0]
    for case in cases:
        for mode in ('6h','callback'):
            blob=fixture(original(case).splitlines(),mode)
            if mode=='6h':
                data=project(blob)
                check(project(render(data))==data,'round trip')
            for key,raw,expected in variants(blob,mode):
                result=report(raw,mode)
                g,=result['groups']
                converted=any('mean_ms' in t for t in g.get('timing',[]))
                check(converted==expected,key)
                counts[int(expected)]+=1
    check(sum(counts)==1246,'coverage')
    budget=read('incidents')[1]
    for onset in (1,2):
        # Move the first nonzero snapshot while retaining the same fence.
        data=json.loads(json.dumps(budget))
        data['onset']=onset
        for row in data['extra']:
            if row[1]=='earlydiag' and row[2]<onset:row[5]=0
        blob=fixture(original(data).splitlines(),'6h')
        check(project(blob)['timed']==data,'delayed exception')
        for field in (b'target=2 ',b'replyus=2001593'):
            check(field in blob,'mutation')
            try:project(blob.replace(field,field.replace(b'2',b'3',1),1))
            except ValueError:continue
            raise AssertionError('identity mismatch')
    s=search(validate(679422,120000))
    check_search(s)
    print('HOST6H_PASS',counts,'synthetic fields, 2 delayed exception profiles')
    print('SEARCH6H_PASS',s['policies'],'policies',s['hold_count'],'synthetic offsets, no device claim')
if __name__=='__main__':main()
