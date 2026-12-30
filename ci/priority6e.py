"""Rank full-height host experiments only. No translation to device speed."""
from statistics import median
import math
from lab6e import check, HZ


def variation(runs):
    values=[]
    for run in runs:
        row=run[2][0]
        check(row[:3]==[0,4,HZ],'comparison plan')
        if row[4]:
            check(row[12]>0,'missing conversion time')
            values.append(row[12]/row[4])
    check(len(values)>=3,'too few baselines')
    center=median(values)
    return max(abs(x/center-1) for x in values)


def screen(rows,usb):
    # Heuristic priority only. Full host frame time is not the device conversion phase.
    margins=[variation(usb[5:12]),variation(usb[12:18])]
    candidates=[]
    for item in rows:
        if (item['height'],item['pattern'])!=(2136,0):
            continue
        ratio=item['ratio']
        check(math.isfinite(ratio) and ratio>0 and 0<=item['wins']<=8 and
              1<=item['min_busy']<=4,'invalid result')
        reasons=[]
        if item['wins']<6:
            reasons.append('fewer_than_six_wins')
        if item['min_busy']!=4:
            reasons.append('idle_worker')
        if 1-ratio<=max(margins):
            reasons.append('below_historical_margin')
        candidates.append(dict(rows=item['rows'],ratio=ratio,reasons=reasons))
    check(sorted(x['rows'] for x in candidates)==[16,32,64],'missing full-frame candidate')
    order=sorted((x for x in candidates if not x['reasons']),key=lambda x:(x['ratio'],x['rows']))
    return dict(margins=margins,candidates=candidates,repeat_on_host=[x['rows'] for x in order],
                device_change=False)


def tests(usb):
    def row(n):
        return dict(height=2136,pattern=0,ratio=0.8,rows=n,min_busy=4,wins=7)
    a,b,c=map(row,(16,32,64))
    b['wins']=5
    c['min_busy']=3
    check(screen([c,b,a],usb)['repeat_on_host']==[16],'inconsistent results')
    a['ratio']=0.9999
    check(not screen([a,b,c],usb)['repeat_on_host'],'must allow no candidate')
    a['ratio']=1.01
    check(not screen([a,b,c],usb)['repeat_on_host'],'regression')
