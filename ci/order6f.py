"""Validate snapshots of four immutable slots, emitted in reservation order."""
from itertools import product
from lab6e import check

def possible(final,snapshots):
    # A previously visible slot cannot disappear. Duplicate values are allowed.
    last=-1
    count=0
    for n,value in snapshots:
        if not count<=n<=len(final):return False
        if n==0:
            if value is not None:return False
            continue
        if n==count:
            if last<0 or final[last]!=value:return False
        else:
            last=next((i for i in range(max(n-1,last),len(final)) if final[i]==value),-1)
            if last<0:return False
        count=n
    return True

def sequence(early,fences):
    def identity(row):
        return tuple(row[k] for k in ('kind','target','poll','reply','startus','replyus'))
    return possible([identity(row) for row in fences],
                    [(row['count'],identity(row) if row['count'] else None) for row in early])

def oracle(final):
    # Assign every slot its first observation (3 means only at completion).
    allowed=set()
    for seen in product(range(4),repeat=len(final)):
        history=[]
        for t in range(3):
            visible=[x for i,x in enumerate(final) if seen[i]<=t]
            history.append((len(visible),visible[-1] if visible else None))
        allowed.add(tuple(history))
    return allowed

def tests():
    count=valid=0
    for n in range(5):
        for final in set(product((1,2),repeat=n))|{tuple(range(1,n+1))}:
            expected=oracle(final)
            choices=[(0,None)]+list(product(range(1,n+1),set(final)))
            for trial in product(choices,repeat=3):
                check(possible(final,trial)==(trial in expected),'publication order')
                count+=1
                valid+=int(trial in expected)
    check(not possible([4,3,2,1],[(2,1),(3,2),(4,1)]),'reversal')
    check(possible([4,3,2,1],[(2,1),(3,1),(4,1)]),'late publication')
    print('ORDER_PASS',count,'histories',valid,'possible')

if __name__=='__main__':tests()
