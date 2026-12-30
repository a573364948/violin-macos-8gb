"""Test interleaved runs, missing packets, changed clocks and partial writes."""
import json
from pathlib import Path
from early6f import synthetic
from lab6e import check
from preview6f import report
from replay6f import render

def tests():
    runs=json.loads(Path(__file__).with_name('history6f.json').read_bytes())['boots']
    raw=render(runs)
    old=report(raw)
    check(old['groups'][4]['first_gpu_write']==25 and not old['groups'][4]['closed'],'old cut')
    lines=list(synthetic(raw))
    fifth=[l for l in lines if b'run=0000000000000005 ' in l]
    sixth=[l for l in lines if b'run=0000000000000006 ' in l]
    a,b=map(b''.join,(fifth,sixth))
    expected=report(a+b)
    short,complete=expected['groups']
    check(not expected['uncertain'] and not short['closed'] and complete['closed'],'separate')
    check(short['first_gpu_write']==complete['first_gpu_write']==25,'gpu alerts')
    check(len(short['early'])==2 and len(complete['early'])==3,'early cut')
    check(report(a+b+a)==expected,'duplicate')
    interleaved=b''.join(x for pair in zip(fifth,sixth) for x in pair)+b''.join(sixth[len(fifth):])
    check(report(interleaved)==expected,'interleaved')
    check(report(a+b.replace(b'38400000',b'24000000',1))['groups'][0]==short,'wrong clock')
    for n in range(1,len(fifth[-1])+1):
        t=report(a[:-n])
        row=t['groups'][0]
        check(t['tail']==len(fifth[-1])-n and row['early']==short['early'][:1]
              and row['pending_early']==25 and not row['closed'],'tail')
    for i in range(len(fifth)-1):
        corrupted=b''.join(fifth[:i]+fifth[i+1:])+b
        x=report(corrupted)
        check(x['uncertain'] and x['groups'][0]['invalid'] and x['groups'][1]==complete,'gap')
    conflict=report(a+b+fifth[-1].replace(b't=25',b't=26'))
    check(conflict['groups'][0]['invalid'] and conflict['groups'][1]==complete,'conflict')
    check(report(a+b'unknown\n'+b)['unassigned']==1,'unknown')
    # Delay the entire second sample triplet and diagnostic, keeping alignment.
    delayed=a.replace(b't=25 ',b't=27 ')
    check(report(delayed)['groups'][0]['early'][-1][0]==27,'late sample')
    check(report(a.replace(b't=25 ',b't=23 '))['uncertain'],'too early')
    check(report(a.replace(b'phase=1 t=25',b'phase=1 t=27'))['uncertain'],'unpaired')
    print('PREVIEW_PASS',len(fifth[-1]),'torn tails',len(fifth)-1,'gaps, delayed and mixed streams')
if __name__=='__main__':tests()
