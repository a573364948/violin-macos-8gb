"""Offline numeric adapter. Only validated, closed boots are eligible."""
from host6h import report,check,FIELDS,REASONS,re,HEADER
from exception6g import project as prior,render as rebuild
STACK=REASONS+['retry6','reject6']
EVENTS={b'stackstat':STACK,b'writerdiag':FIELDS}

def valid(blob):
    summary=report(blob,'6h')
    check(not summary['uncertain'] and not summary['tail'] and len(summary['groups'])==1,'structure')
    item,=summary['groups']
    check(item['closed'] and item['clock_verified'] and 'mean_ms' in item['timing'][-1],'unverified')
    return summary

def project(raw):
    ref=valid(raw)
    plain=[]
    additional=[]
    for line in raw.splitlines():
        event=line.split(b' event=')[1].split()[0]
        if event in EVENTS:
            keys=EVENTS[event]
            head,*fields=line.split()
            extra=fields[-len(keys):]
            row=[]
            for k,part in zip(keys,extra,strict=True):
                key,value=part.split(b'=')
                check(key==k.encode() and value.isdigit(),'extra key')
                row.append(int(value))
            additional.append(row)
            line=line.rsplit(b' ',len(keys))[0]
        plain.append(line)
    data={'timed':prior(b'\n'.join(plain)+b'\n'),'counts':additional}
    check(valid(render(data))==ref,'changed report')
    return data

def render(data):
    check(set(data)=={'timed','counts'} and len(data['counts'])==6,'layout')
    lines=[]
    rows=iter(data['counts'])
    for l in rebuild(data['timed']).splitlines():
        event=l.split(b' event=')[1].split()[0]
        if event in EVENTS:
            for k,v in zip(EVENTS[event],next(rows),strict=True):
                check(type(v)==int and 0<=v<2**(64 if k=='us2' else 32),'range')
                l+=f' {k}={v}'.encode()
        lines.append(l)
    check(next(rows,None) is None,'extra row')
    return b'\n'.join(lines)+b'\n'
