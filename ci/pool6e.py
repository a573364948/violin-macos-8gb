"""Blocked comparison with persistent workers. Host observations only."""
import json
import math
import priority6e
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile
from lab6e import check


def evaluate(text):
    rows={}
    for line in text.splitlines():
        parts=line.split()
        h,p,r,c,pos,block,busy=map(int,parts[:7])
        launch,span,tail,longest,total=map(float,parts[7:])
        key=h,p,r,c,pos
        check(key not in rows and 1<=busy<=4 and (block or busy==4),'worker result')
        check(block==(c if ((pos in (1,2)) != bool(r%2)) else 0),'pair order')
        check(all(math.isfinite(v) and v>=0 for v in (launch,span,tail,longest,total))
              and span>=longest>0 and abs(launch+span+tail-total)<0.01,'clock decomposition')
        rows[key]=(block,busy,launch,span,tail,longest,total)
    check(len(rows)==144,'coverage')
    result=[]
    for h,p in [(256,1),(256,0),(2136,0)]:
        for c in (16,32,64):
            ratios=[]
            samples=[]
            for r in range(1,5):
                group=[rows[h,p,r,c,i] for i in range(4)]
                for a,b in [group[:2],group[2:]]:
                    base,test=sorted((a,b))
                    ratios.append(test[-1]/base[-1])
                    samples.append(test)
            mid=lambda i:round(median(v[i] for v in samples),2)
            result.append(dict(height=h,pattern=p,rows=c,tiles=(h+c-1)//c,
                wins=sum(x<1 for x in ratios),ratio=round(median(ratios),4),
                min_busy=min(v[1] for v in samples),dispatch_us=mid(2),span_us=mid(3),
                tail_us=mid(4),longest_worker_us=mid(5),total_us=mid(6)))
    return result


def run():
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/('pool.exe' if os.name=='nt' else 'pool')
        subprocess.run([os.getenv('CXX','c++'),'-O2','-pthread','-std=c++20',
                        Path(__file__).with_suffix('.cpp'),'-o',exe],timeout=90,check=True)
        text=subprocess.check_output([exe],text=True,timeout=100)
    result=evaluate(text)
    first=text.splitlines()[0]
    for invalid in (text+first+'\n',text.partition('\n')[2],text.replace(first, first.rsplit(' ',1)[0]+' nan',1)):
        try:
            evaluate(invalid)
        except ValueError:
            continue
        raise AssertionError('invalid timings accepted')
    usb=json.loads(Path(__file__).with_name('history.json').read_bytes())['usb']
    priority6e.tests(usb)
    priority=priority6e.screen(result,usb)
    print('PRIORITY_PASS',json.dumps(priority,separators=(',',':')))
    print('POOL_PASS 180 exact frames including warmup, 72 pairs, host only')
    print('POOL_RESULTS',json.dumps(result,separators=(',',':')))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:
            print('Full-height rows for another host comparison:',priority['repeat_on_host'] or 'none',
                  '· no automatic driver change\n',file=f)
            print('### Four persistent workers · paired host observations\n',file=f)
            print('|Height|Input|Rows|Tiles|Min busy|Wins|Median paired ratio|',file=f)
            print('|--:|:--|--:|--:|--:|--:|--:|',file=f)
            for v in result:
                print('|{height}|{kind}|{rows}|{tiles}|{min_busy}|{wins}/8|{ratio}|'.format(
                    kind='red-blue' if v['pattern'] else 'random',**v),file=f)


if __name__=='__main__':
    run()
