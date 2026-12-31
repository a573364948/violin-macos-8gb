"""Isolate incomplete sessions. Never synthesize a closing record."""
from cases6h import EVENTS,report,check,HEADER,re
from replay6g import sequence,early6f,writer6f,timing6f,replay6f
FORMATS={b'earlydiag':(early6f.KEYS,early6f.decode,early6f.emit),
         b'writerdiag':(['t']+writer6f.FIELDS,writer6f.parse,writer6f.encode),
         b'timediag':(timing6f.KEYS,timing6f.decode,timing6f.encode)}
def partial(raw):
    r=report(raw,'6h')
    g,=r['groups']
    check(not r['uncertain'] and not r['tail'] and not g['closed'] and g.get('timing'),'not timed partial')
    check(all('mean_ms' not in d for d in g['timing']),'partial converted')
    return r
def project(raw, validate=partial):
    original=validate(raw)
    base=[]
    adds=[]
    for i,l in enumerate(raw.splitlines(),1):
        check(int(re.match(HEADER,l)[2])==i,'order')
        payload=l.split(b' event=')[1]
        name=payload.split()[0]
        more=[]
        if name in EVENTS:
            keys=EVENTS[name]
            payload,*suffix=payload.rsplit(b' ',len(keys))
            more=[int(v.split(b'=')[1]) for v in suffix]
            l=l.rsplit(b' ',len(keys))[0]
        if name in FORMATS:
            d=FORMATS[name][1](payload)
            if name==b'earlydiag':check(not any(d[k] for k in ('count','kind','target','poll','reply','startus','replyus')),'unknown early')
            adds.append([i,list(FORMATS).index(name),*d.values(),*more])
        else:
            if more:adds.append([i,3,*more])
            base.append(l)
    rows,=replay6f.project(sequence(base),True)
    data=[rows,adds]
    check(validate(render(data))==original,'changed projection')
    return data
def render(data):
    rows,adds=data
    lines=replay6f.render([rows]).splitlines()
    last=0
    for i,code,*values in adds:
        check(last<i<=len(lines)+1 and 0<=code<=3 and all(type(v)==int and 0<=v<2**64 for v in values),'structure')
        last=i
        if code==3:
            name=b'stackstat'
            check(b' event=stackstat ' in lines[i-1],'stack position')
        else:
            name=list(FORMATS)[code]
            keys,_,emit=FORMATS[name]
            d=dict(zip(keys,values[:len(keys)],strict=True))
            values=values[len(keys):]
            lines.insert(i-1,b'[VIOLIN_S6C_RUN] run=0000000000000001 seq=1 event='+emit(d))
        for k,v in zip(EVENTS.get(name,[]),values,strict=True):
            lines[i-1]+=f' {k}={v}'.encode()
    return sequence(lines)
