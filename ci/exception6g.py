"""Anonymous adapter limited to a single matched GPU budget exception."""
from replay6g import ready, sequence,check,early6f,render as oldrender,project as oldproject
from stream6e import packet

def render(case):
    if 'budget_event' not in case:return oldrender(case)
    check(case['budget_event']==3,'unreviewed exception')
    clean=oldrender(case)
    fence,=[packet(l)[3] for l in clean.splitlines() if b' event=fence ' in l]
    clock,=[packet(l)[3] for l in clean.splitlines() if b' event=fencetime ' in l]
    check(fence['kind']==3 and fence['id']==clock['id']==1,'template')
    rows=[]
    for l in clean.splitlines():
        if b' event=earlydiag ' in l:
            prefix,payload=l.split(b' event=')
            d=early6f.decode(payload)
            check(not d['count'] and d['budget']==1,'unexpected early row')
            for k in ('target','poll','reply'):d[k]=fence[k]
            for k in ('startus','replyus'):d[k]=clock[k]
            d.update(count=1,kind=3)
            l=prefix+b' event='+early6f.emit(d)
        rows.append(l)
    return sequence(rows)

def project(raw):
    ref=ready(raw)
    if not any(r[3] for r in ref['early']):return oldproject(raw)
    check(all(r[1:]==[1,0,1,3] for r in ref['early']),'unsupported early state')
    lines=raw.splitlines()
    fence,=[packet(l)[3] for l in lines if b' event=fence ' in l]
    clock,=[packet(l)[3] for l in lines if b' event=fencetime ' in l]
    check(fence['kind']==3 and fence['id']==clock['id'],'pair')
    sanitized=[]
    for l in lines:
        if b' event=earlydiag ' in l:
            prefix,payload=l.split(b' event=')
            d=early6f.decode(payload)
            for k in ('target','poll','reply','startus','replyus'):
                check(d[k]==(fence|clock)[k],'identity mismatch')
                d[k]=0
            d.update(count=0,kind=0)
            l=prefix+b' event='+early6f.emit(d)
        sanitized.append(l)
    data=oldproject(b'\n'.join(sanitized)+b'\n')
    data['budget_event']=3
    check(ready(render(data))==ref,'changed diagnosis')
    return data
