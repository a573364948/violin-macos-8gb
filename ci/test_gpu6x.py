"""Synthetic protocol controls only. No device access or hardware speed claims."""
from gpu6x import decode, FIELDS, PHASES, N

assert __debug__
def line(seq,event):
    return f'[VIOLIN_S6C_RUN] run=0000000000000001 seq={seq} event={event}\n'.encode()

def row(p,status=1):
    v=[1,p,status,*PHASES[p]]+[0]*13
    if status in (1,7):
        # Equal inputs at 5..8. A linear drift of 10 us per phase cancels in ABBA.
        cb=1000+p*10+(120 if p in (6,7) else 0)
        v[5:14]=[p,0,9,8,cb,300,250,4,40]
        if status==7:v[14:]=[0,1,1,N]
    return line(p+2,'gpu6x '+' '.join(f'{k}={x}' for k,x in zip(FIELDS,v)))

def end(seq):
    return line(seq,'end cancelled=0 drops=0 reason=0 untracked=0')

def read(b):
    return decode(b)['runs'][0]

def no_speed(b):
    try:r=decode(b)
    except ValueError:return
    assert all('comparison' not in v and 'callback_deltas_us' not in v for v in r['runs'])

start=line(1,'start hz=38400000')
rows=[row(0,0)]+[row(i) for i in range(1,9)]+[row(9,2)]
raw=b''.join(rows)
full=start+raw+end(12)
r=read(full+raw)
assert r['duplicates']==10 and not r['hardware_proven'] and not r['physical_scanout_confirmed']
assert r['comparison']['gcb']['post_minus_dual_us']==120
assert r['callback_deltas_us']==[130,110]
for j in range(len(full)):no_speed(full[:j])
no_speed(raw+end(12))
no_speed(full+rows[2].replace(b'gi=0',b'gi=1'))
for i in range(10):
    no_speed(start+b''.join(rows[:i]+rows[i+1:])+end(12))
    if i:
        no_speed(start+b''.join(rows[:i-1]+[rows[i],rows[i-1]]+rows[i+1:])+end(12))
for before,after in [(b'gv=1',b'gv=01'),(b'gr=1',b'gr=2'),(b'gn=3',b'gn=2'),
                     (b'gi=0',b'gi=1'),(b'drops=0',b'drops=1'),(b'gwall=300',b'gwall=3000')]:
    assert before in full
    no_speed(full.replace(before,after,1))
count=0
for i in range(1,9):
    for s in range(3 if i==1 else 4,10):
        b=start+b''.join(rows[:i])+row(i,s)+end(i+3)
        r=read(b)
        assert r['state']=='failed' and r['at']==i and 'comparison' not in r
        if s==7:assert r['first_xy']==[3199,2135] and r['output_only']==1
        count+=1
assert count==49
print('GPU6X_SYNTHETIC_PASS',count,'terminal cases',len(full),'prefixes hardware=0')
