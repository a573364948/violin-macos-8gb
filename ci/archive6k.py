"""6K diagnostic replay. Validate wire order before projecting a 6J substream.
Only the frozen archive is tested here. No motion or frame-rate certification.
"""
from pathlib import Path
import json
import archive6j as j
import partial6h as partial
import phase6k
from lab6e import check
from replay6g import sequence

SIZES = (127,127,124,127,127,21,124)
JOBS = (1552,1551,1575,1544,1561,0,1586)
BAND = 'bg bt bi bf bc bs bp bh'.split()
CPU = ['pc','pm']
EXTRA = {'jobstate':['state','ready'], 'motion':['part']+['m%d'%i for i in range(15)]}

def early(blob):
    r = partial.report(blob,'6h')
    g, = r['groups']
    check(not any(r[k] for k in ('uncertain','tail','unassigned')) and
          not g['closed'] and not g.get('invalid') and g.get('early') and
          not g.get('timing') and b' event=earlydiag phase=0 t=20 ' in blob.splitlines()[-1],
          'expected pre-timing interruption')
    return r

def cpu_counts(w):
    def unpack(n):
        check(1<<60 <= n < 2<<60,'placement version')
        return [(n>>i)&32767 for i in (45,30,15,0)]
    h = unpack(w['pc'])
    moves,cross,mid,last = unpack(w['pm'])
    ok = w['ok']
    n = ok*w['workers']
    delta = h[2]-3*mid
    lower = max(delta+2*max(0,mid-n+ok-last),-delta+2*max(0,last-mid))
    upper = 2*n-max(0,h[2]+mid-2*n,last+mid-n)
    check(sum(h)==3*n and mid<=n and last<=ok and mid+last<=h[2]<=mid+last+2*n-ok
          and lower<=cross<=upper and cross<=moves<=2*n and cross<=2*(3*n-max(h)),
          'placement counts')
    if sum(bool(h[i]) for i in (0,1,3))<=1:
        check((cross-delta)%2==0 and cross<=h[2]+mid,'placement parity')

def project(blob):
    check(blob.endswith(b'\n'),'unfinished line')
    lines = blob.splitlines()
    check(0<len(lines)<=128,'size')
    kept,insert,windows,samples,parts = [],[],[],[],[]
    state = None
    first_anchor = None
    header = lines[0].split()
    check(len(header)>=5,'header')
    run = header[1]
    for i,line in enumerate(lines,1):
        f = line.split()
        check(len(f)>=5 and f[:3]==[b'[VIOLIN_S6C_RUN]',run,b'seq=%d'%i] and
              f[3].startswith(b'event=') and len(line)<416 and b' '.join(f)==line,'wire order')
        name = f[3][6:].decode('ascii')
        row = j.decode(line)
        check(len(row)==len(f)-4 and all(0<=v<2**64 and p==f'{k}={v}'.encode()
              for (k,v),p in zip(row.items(),f[4:],strict=True)),'numeric fields')
        if name=='anchor' and row['phase']==0:
            first_anchor=row
        if name in EXTRA:
            check(list(row)==EXTRA[name] and all(v<2**32 for v in row.values()),'extra layout')
            if name=='jobstate':
                check(state is None and i==5 and row['state']<=2 and row['ready']<=1,'jobstate')
                state = row
            else:
                check(row['part']==len(parts)<9,'motion order')
                if row['part']==0:
                    check(list(row.values())[1:]==[1]+[0]*14,'hello')
                elif row['part']==1:
                    a=first_anchor
                    check(a and a['hz']==j.HZ and row['m1']<10**9,'origin')
                    elapsed=((a['raw0']+a['raw1'])//2-a['start'])*10**9//j.HZ
                    check(row['m0']*10**9+row['m1']==a['upns']-elapsed,'anchor mismatch')
                    # The public 6J renderer normalizes the first anchor to 53s.
                    row['m0'],row['m1']=divmod(53*10**9-elapsed,10**9)
                elif row['part']<8:
                    check(row['m2']<=row['m1']<=row['m0']<=5000,'motion counts')
                else:
                    check(row['m12']==8 and row['m13']==0,'motion summary')
                parts.append(i)
            insert.append([i,int(name=='motion'),*row.values()])
            continue
        keys = []
        if name=='window':
            # Motion transport can drain after the kernel windows.
            check(not samples,'window order')
            cpu_counts(row)
            windows.append(row)
            keys = CPU
        elif name=='sample' and 'bytes' in row:
            check(len(windows)==4,'sample order')
            samples.append(row)
            keys = BAND
        check([k for k in row if k in CPU+BAND]==keys,'extension')
        if keys:
            check(list(row)[-len(keys):]==keys,'suffix')
            line = b' '.join(f[:-len(keys)])
        kept.append(line)
    check(state is not None,'missing jobstate')
    base = sequence(kept)
    if b' event=end ' in lines[-1]:
        check(len(parts)==9 and len(samples)==4,'incomplete extensions')
        phase6k.screen(windows,samples)
        core = j.project(base)
    else:
        check(not parts and not windows and not samples,'unexpected interruption')
        clean,meta = j.extract(base.splitlines())
        check(not meta['bucket_review'],'early buckets')
        cells = [[j.decode(l)[k] for k in j.BINS] for l in kept if b' event=stackstat ' in l]
        data = partial.project(b'\n'.join(clean)+b'\n',validate=early)
        core = dict(closed=False,base=data,buckets=cells,first_delay=None)
    return dict(core=core,insert=insert,cpu=[[w[k] for k in CPU] for w in windows],
                bands=[[r[k] for k in BAND] for r in samples])

def render(case):
    lines = []
    cpu,bands = iter(case['cpu']),iter(case['bands'])
    for l in j.render(case['core']).splitlines():
        for ev,keys,values in ((b'window',CPU,cpu),(b'sample',BAND,bands)):
            if l.split()[3]==b'event='+ev and (ev==b'window' or b' bytes=' in l):
                l+=b''.join(f' {k}={v}'.encode() for k,v in zip(keys,next(values),strict=True))
        lines.append(l)
    for pos,kind,*values in case['insert']:
        event = ('jobstate','motion')[kind]
        fields = ' '.join(f'{k}={v}' for k,v in zip(EXTRA[event],values,strict=True))
        lines.insert(pos-1,b' '.join(lines[0].split()[:3])+f' event={event} {fields}'.encode())
    return sequence(lines)

def signature(blob):
    lines=blob.splitlines()
    return [len(lines),sum(j.decode(l)['jobs'] for l in lines if b' event=window ' in l),
            sum(b' event=motion ' in l for l in lines),int(b' event=end ' in lines[-1])]

def test():
    boots=json.loads(Path(__file__).with_suffix('.json').read_bytes())
    missing=cut=invalid=0
    for case,size,jobs in zip(boots,SIZES,JOBS,strict=True):
        blob=render(case)
        expected=[size,jobs,9 if jobs else 0,int(bool(jobs))]
        check(signature(blob)==expected and project(blob)==case,'6K round trip')
        rows=blob.splitlines(keepends=True)
        refused=[j.decode(l)['refused'] for l in rows if b' event=sync ' in l]
        check(refused[-1]>0,'lost sync warning')
        if jobs:
            for key,value in [(b'state',b'3'),(b'part',b'1'),(b'm0',b'2'),
                              (b'pc',b'0'),(b'pm',b'0'),(b'bh',b'0'),(b'bg',b'0')]:
                token=b' '+key+b'='
                pos=blob.index(token,blob.index(b' event=jobstate ') if key==b'state' else 0)+len(token)
                end=pos+len(blob[pos:].split()[0])
                try:project(blob[:pos]+value+blob[end:])
                except ValueError:invalid+=1
                else:raise AssertionError(key)
        for i in range(size):
            for bad in (rows[:i],rows[:i]+rows[i+1:]):
                try:
                    check(project(b''.join(bad))==case,'incomplete archive')
                except (ValueError,IndexError):
                    pass
                else:raise AssertionError('lost packet')
            cut+=1
            missing+=1
    check(invalid==42,'mutation total')
    print('ARCHIVE6K_PASS',sum(SIZES),'packets',sum(JOBS),'jobs',invalid,'field faults',cut,'cuts',missing,
          'deletions, 6 closed, 1 early, diagnostics only',flush=True)

if __name__=='__main__':test()
