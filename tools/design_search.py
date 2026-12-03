import itertools, random
# ---- Lock: 3 different digits
codes=[''.join(p) for p in itertools.permutations('0123456789',3)]
def fb(code,g):
    right=sum(a==b for a,b in zip(code,g)); common=len(set(code)&set(g)); return right, common-right
random.seed(7)
best=None
for trial in range(20000):
    code=random.choice(codes)
    guesses=random.sample(codes,5)
    clues=[(g,fb(code,g)) for g in guesses]
    # want variety: each clue at most 2 digits correct, include one 'nothing correct'
    kinds=[c[1] for c in clues]
    if (0,0) not in kinds or sum(1 for k in kinds if k==(1,0))<1 or sum(1 for k in kinds if k==(0,1))<1 or sum(1 for k in kinds if k==(0,2))<1: continue
    sols=[c for c in codes if all(fb(c,g)==f for g,f in clues)]
    if len(sols)==1:
        # require every clue necessary
        nec=all(len([c for c in codes if all(fb(c,g)==f for g,f in clues if g!=gg)])>1 for gg,_ in clues)
        if nec: best=(code,clues); break
print('LOCK',best)
# ---- Seating
names='ABCD' # Asha Ben Chen Dev
sols=[]
for p in itertools.permutations(names):
    pos={n:i for i,n in enumerate(p)}
    if pos['B'] in (0,3): continue
    if pos['A']!=pos['D']+1: continue
    if abs(pos['C']-pos['B'])==1: continue
    sols.append(''.join(p))
print('SEAT',sols)
# ---- Knights: A,B,C ; True=knight
def kn():
    res=[]
    for A,B,C in itertools.product([True,False],repeat=3):
        knaves=[A,B,C].count(False)
        sA = (knaves==1)          # A: "Exactly one of us is a knave."
        sB = (not C)              # B: "C is a knave."
        sC = (A==B)               # C: "A and B are the same type."
        if sA==A and sB==B and sC==C: res.append((A,B,C))
    return res
print('KNIGHTS',kn())
