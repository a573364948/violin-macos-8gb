"""Retrospective timing search and incremental read-wait alerts. Never stop a trial."""
import json
from pathlib import Path
from lab6e import check


def first_alert(rows):
    previous=None
    alert=None
    for row in rows:
        check(len(row)==7 and all(type(v)==int and v>=0 for v in row),'snapshot values')
        t=row[0]
        if previous is None:
            check(t==0,'missing origin')
        else:
            check(t>previous[0] and all(a<=b for a,b in zip(previous,row)),'counter reset')
        if row[5] and alert is None:
            alert=t
        previous=row
    return alert


def window(rows,a,b):
    start,stop=rows[a//5],rows[b//5]
    check((start[0],stop[0])==(a,b),'sampling grid')
    return stop[3]-start[3],stop[5]-start[5]


def totals(data,a,b):
    cells=[window(rows,a,b) for rows in data]
    waits=sum(x for x,y in cells)
    failed=sum(y for x,y in cells)
    return dict(waits=waits,failed=failed,affected=sum(y>0 for x,y in cells),
                fraction=failed/waits if waits else None)


def fit(data):
    # Find the shortest contiguous band meeting each coverage target on 6D.
    # In ties prefer the one ending earliest. Count failures against the full run.
    total=sum(rows[-1][5] for rows in data)
    check(total>0,'no historical failures')
    trials=[]
    for end in range(5,101,5):
        for start in range(0,end,5):
            failures=totals(data,start,end)['failed']
            trials.append((end-start,end,start,failures))
    picks=[]
    for target in (50,75,90,95,100):
        options=[x for x in trials if 100*x[3]>=target*total]
        if options:
            _,end,start,count=min(options)
            picks.append(dict(target=target,start=start,end=end,train=count,denominator=total))
    return picks


def evaluate(train,test):
    for rows in train+test:
        first_alert(rows)
        check([r[0] for r in rows[:-1]]==list(range(0,101,5)) and rows[-1][0]>100,'incomplete series')
    selected=fit(train)
    for item in selected:
        item['test']=totals(test,item['start'],item['end'])
        item['test_denominator']=sum(r[-1][5] for r in test)
    return dict(candidates=210,selected=selected,
                train_first=[first_alert(r) for r in train],test_first=[first_alert(r) for r in test],
                test_terminal=[r[-1][0] for r in test])


def tests(train,test):
    zero=[ [t,0,0,0,0,0,0] for t in range(0,101,5) ]+[[102,0,0,0,0,0,0]]
    check(first_alert(zero) is None and totals([zero],0,20)['fraction'] is None,'false alarm')
    changed=evaluate(train,[zero])
    check(all(v['test']['failed']==0 for v in changed['selected']),'false failures')
    check([{k:v[k] for k in ('target','start','end','train','denominator')}
           for v in changed['selected']]==fit(train),'leak')
    for rows in test:
        for i in range(1,len(rows)+1):
            alarm=first_alert(rows[:i])
            check((alarm is not None)==bool(rows[i-1][5]),'prefix leak')
    for bad in (test[0][1:],test[0][:4]+test[0][5:],test[0][:-1],
                test[0][:6]+zero[6:],test[0][:5]+test[0][4:]):
        try:
            evaluate(train,[bad])
        except ValueError:
            continue
        raise AssertionError('malformed grid')


def main():
    usb=json.loads(Path(__file__).with_name('history.json').read_bytes())['usb']
    train=[r[4] for r in usb[5:12]]
    test=[r[4] for r in usb[12:18]]
    tests(train,test)
    result=evaluate(train,test)
    print('WINDOW_SEARCH_PASS',json.dumps(result,separators=(',',':')))
    return result


if __name__=='__main__':
    main()
