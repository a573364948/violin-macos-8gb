"""Append-only 6F decoder. On any rejected update discard the instance."""
from pathlib import Path
import re
import json
import sys
from lab6e import check
from read6f import HEADER,analyze,summarize,describe,details,FIELDS
from stream6e import packet

class Boot:
    def __init__(self):
        self.rows={}
        self.snap=None
        self.repeat=False
        self.result=None
        self.previous=None
        self.gate=20
        self.gpu=None
        self.stack=None
        self.diag=None
        self.slot=None

    def append(self,line):
        row=self.result
        check(not row or not row['closed'],'after end')
        tag=line.split(b' event=',1)[1].split(b' ',1)[0]
        if row is None or tag in (b'start',b'end'):
            self.result=summarize(list(self.rows.values()))
            self.previous=tag
            return
        if self.previous==b'stackstat':
            check(tag==b'readwait','missing readwait')
            d=details(line)
            check(d['t']==self.stack[0],'pair')
            if self.diag:
                check(d['t']>self.diag['t'] and all(d[k]>=self.diag[k] for k in FIELDS),'regression')
            self.diag=d
            row['readwait'].append(describe(d,self.stack[1]))
            self.gate=45 if d['t']<45 else None
            row['pending_gate_s']=None
            row['packets']=len(self.rows)
            self.previous=tag
            return
        if tag==b'stackstat':
            match=re.fullmatch(HEADER+rb'stackstat t=(\d+) rejected=(\d+)',line)
            check(match,'stack schema')
            t,rejected=map(int,match.groups()[2:])
            check(max(t,rejected)<2**32 and (not self.stack or rejected>=self.stack[1]),'stack counter')
            due=row['pending_gate_s']
            check((t<85 and t==due) or (t>=85 and due is None and
                  self.previous==b'window' and self.slot==3),'stack placement')
            self.stack=t,rejected
            row['pending_gate_s']=t
            row['packets']=len(self.rows)
            self.previous=tag
            return
        check(row['pending_gate_s'] is None,'missing stack')
        check(not self.repeat,'expected end after terminal sync')
        _,_,name,d=packet(line)
        if name=='sync':
            s=[d[k] for k in ('t','write','done','waits','refused','wait_failed','gpu_failed')]
            if self.snap is not None:
                check(all(a<=b for a,b in zip(self.snap,s)),'counter reset')
                if self.snap[0]==s[0]:
                    self.repeat=True
                    self.result=summarize(list(self.rows.values()))
                    row=self.result
            else:
                check(s[0]==0,'missing origin')
            if s[5] and row['first_failure_s'] is None:row['first_failure_s']=s[0]
            if s[6] and self.gpu is None:self.gpu=s[0]
            self.snap=s
        if name=='window':self.slot=d['slot']
        if name=='sample' and self.gate and self.gate<=d['t']<85:
            check(self.previous==b'sync' and self.snap[0]==d['t'],'sample order')
            row['pending_gate_s']=d['t']
        row['packets']=len(self.rows)
        self.previous=tag

class Feed:
    def __init__(self):
        self.groups={}
        self.tail=b''
        self.valid=True

    def update(self,data):
        check(self.valid,'discard invalid decoder')
        self.valid=False
        complete,_,self.tail=(self.tail+data).rpartition(b'\n')
        changed={}
        for line in complete.splitlines():
            m=HEADER_RE.match(line)
            check(m and len(line)+1<416,'header')
            key,i=m.groups()
            i=int(i)
            check(int(key,16) and 0<i<=128,'identity')
            if key not in self.groups:self.groups[key]=Boot()
            boot=self.groups[key]
            if i in boot.rows:
                check(boot.rows[i]==line,'conflict')
                continue
            batch=changed.setdefault(key,{})
            check(batch.setdefault(i,line)==line,'conflict')
        for k,rows in changed.items():
            b=self.groups[k]
            b.serialized=None
            for i in sorted(rows):
                check(i==len(b.rows)+1,'gap')
                b.rows[i]=rows[i]
                b.append(rows[i])
        self.valid=True

    def json_line(self):
        check(self.valid,'invalid')
        for b in self.groups.values():
            if b.serialized is not None:continue
            b.serialized=json.dumps(dict(b.result,first_gpu_failure_s=b.gpu),
                                    separators=(',',':')).encode()
        return (b'{"trailing_bytes":%d,"boots":['%len(self.tail)+
                b','.join(b.serialized for b in self.groups.values())+b']}\n')

    def report(self):
        check(self.valid,'invalid')
        boots=[]
        for b in self.groups.values():
            reports=[{k:list(v) if isinstance(v,list) else v for k,v in row.items()}
                     for row in b.result['readwait']]
            boots.append(dict(b.result,first_gpu_failure_s=b.gpu,readwait=reports))
        return dict(trailing_bytes=len(self.tail),boots=boots)

HEADER_RE=re.compile(HEADER)

def reference(raw):
    return analyze(raw,with_gpu=True)

def reports(path,fast):
    feed=Feed()
    raw=b''
    with path.open('rb') as f:
        for line in f:
            if fast:
                feed.update(line)
                yield feed.json_line()
                continue
            else:
                raw+=line
                result=reference(raw)
            yield json.dumps(result,separators=(',',':')).encode()+b'\n'

if __name__=='__main__':
    check(len(sys.argv) in (2,3) and sys.argv[2:] in ([],['--full']),'stream6f.py file [--full]')
    for data in reports(Path(sys.argv[1]),len(sys.argv)==2):
        sys.stdout.buffer.write(data)
