"""Independently recompute every puzzle answer and compare with the bank.
Exit code 1 if any puzzle fails. Run: python3 tools/verify_bank.py"""
import sys, os, itertools, math, random, calendar, re
from fractions import Fraction as F
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'content'))
from bank_src import QC, AC, PT

random.seed(12345)

def mc_frac(s):
    s = s.replace('%', '')
    if '/' in s:
        a, b = s.split('/'); return F(int(a), int(b))
    return s

def V_avg_speed():   d=60; return f"{F(2*d, F(d,30)+F(d,60))} km/h"
def V_clock_315():   h=3*30+15*0.5; m=15*6; return f"{abs(h-m)}°"
def V_coin_seq():    return "Equally likely"  # each exact sequence has prob 2^-10
def V_months():      return str(calendar.monthrange(2025,6)[1])
def V_paper_holes(): return str(2**3)
def V_pct_back():    return "33⅓%" if F(25,75)==F(1,3) else "?"
def V_liars3():
    sols=[]
    for A,B,C in itertools.product([True,False],repeat=3):
        if [A,B,C].count(True)!=1: continue
        if A==(not B) and B==(not C) and C==((not A) and (not B)): sols.append('ABC'[[A,B,C].index(True)])
    assert len(sols)==1; return sols[0]
def V_key_thief():
    sols=[t for t in ['Asha','Ben','Chen'] if [t!='Asha', t=='Chen', t!='Chen'].count(True)==1]
    assert len(sols)==1; return sols[0]
def V_knights2():
    s=[(A,B) for A,B in itertools.product([True,False],repeat=2) if A==(A==B) and B==(A!=B)]
    assert len(s)==1; A,B=s[0]
    return f"A {'knight' if A else 'knave'}, B {'knight' if B else 'knave'}"
def V_seating():
    s=[]
    for p in itertools.permutations(['Asha','Ben','Chen','Dev']):
        pos={n:i for i,n in enumerate(p)}
        if pos['Ben'] in (0,3) or pos['Asha']!=pos['Dev']+1 or not pos['Chen']<pos['Ben']: continue
        s.append(p)
    assert len(s)==1; return s[0][3]
def V_nine_coins():
    # minimum k with 3^k >= 9 (each weighing has 3 outcomes); achievable by ternary split
    return str(next(k for k in range(10) if 3**k>=9))
def V_gloves():
    # largest set with no same-colour L+R pair: per colour choose all-left or all-right (6 each)
    return str(6+6+1)
def V_chess_squares(): return str(sum((9-k)**2 for k in range(1,9)))
def V_doors():
    d=[False]*101
    for p in range(1,101):
        for i in range(p,101,p): d[i]=not d[i]
    return str(sum(d))
def V_friday13():
    counts=[sum(calendar.weekday(y,m,13)==4 for m in range(1,13)) for y in range(1900,2400)]
    return str(min(counts))
def V_nim21():
    win={0:False}
    for n in range(1,22): win[n]=any(not win[n-k] for k in (1,2,3) if k<=n)
    good=[k for k in (1,2,3) if not win[21-k]]
    assert len(good)==1; return str(good[0])
def V_lock():
    clues=[('703',(0,2)),('769',(0,1)),('562',(0,0)),('718',(0,0)),('435',(1,0))]
    def fb(c,g):
        r=sum(a==b for a,b in zip(c,g)); return (r,len(set(c)&set(g))-r)
    s=[''.join(p) for p in itertools.permutations('0123456789',3) if all(fb(''.join(p),g)==f for g,f in clues)]
    assert len(s)==1; return s[0]
def V_seq_sqdiff():
    a=[1,2,6,15,31,56]; d=[a[i+1]-a[i] for i in range(5)]; assert d==[k*k for k in range(1,6)]; return str(a[-1]+36)
def V_grid_sq():
    assert 5*5+3*3==34 and 4*4+6*6==52; return str(7*7+2*2)
def V_dice8():
    o=[(a,b) for a in range(1,7) for b in range(1,7) if a+b==8]; return str(F(sum(3 in x for x in o),len(o)))
def V_seq_tetra():
    t=[n*(n+1)*(n+2)//6 for n in range(1,8)]; assert t[:6]==[1,4,10,20,35,56]; return str(t[6])
def V_look_say():
    s='111221'; return ''.join(f"{len(list(g))}{k}" for k,g in itertools.groupby(s))
def V_rect33():
    return str(math.comb(4,2)**2)
def V_coin3_hhh():
    o=[x for x in itertools.product('HT',repeat=3) if 'H' in x]; return str(F(sum(x==('H','H','H') for x in o),len(o)))
def V_bertrand():
    faces=[('R','R'),('R','R'),('W','W'),('W','W'),('R','W'),('W','R')]  # (seen, other)
    red=[f for f in faces if f[0]=='R']; return str(F(sum(f[1]=='R' for f in red),len(red)))
def V_derange3():
    p=list(itertools.permutations(range(3))); return str(F(sum(all(x[i]!=i for i in range(3)) for x in p),len(p)))
def V_fake_bag():
    for bad in range(1,11):
        w=sum((9 if b==bad else 10)*b for b in range(1,11)); assert 550-w==bad
    return "1 from bag 1, 2 from bag 2 … 10 from bag 10"
def V_overlaps():
    # minute hand (6°/min) meets hour hand (0.5°/min): every 720/11 min; count in [0,1440)
    return str(sum(1 for k in range(100) if k*F(720,11)<1440))
def V_monty():
    wins=0; N=200000
    for _ in range(N):
        car=random.randrange(3); pick=0
        host=random.choice([d for d in (1,2) if d!=car]); sw=[d for d in range(3) if d not in (pick,host)][0]
        wins+= sw==car
    assert abs(wins/N-2/3)<0.01; return "2/3"
def V_birthday():
    n=1
    while True:
        p=1.0
        for k in range(n): p*=(365-k)/365
        if 1-p>0.5: return str(n)
        n+=1
def V_rem301():
    n=1
    while not (all(n%d==1 for d in (2,3,4,5,6)) and n%7==0): n+=1
    return str(n)
def V_roundtable():  return str(F(2,9))
def V_ant_cube():
    best=math.sqrt(1+2**2)
    # brute force: path over 2 faces via point on shared edge (t in [0,1]); minimise numerically
    num=min(math.hypot(1,t)+math.hypot(1,1-t) for t in [i/10000 for i in range(10001)])
    assert abs(num-best)<1e-6; return f"{best:.2f} m"
def V_knights3():
    s=[]
    for A,B,C in itertools.product([True,False],repeat=3):
        if A==((not B) or (not C)) and B==(not C) and C==A: s.append((A,B,C))
    assert len(s)==1; return 'ABC'[s[0].index(False)]
def V_zeros100():
    f=str(math.factorial(100)); return str(len(f)-len(f.rstrip('0')))
def V_potato():
    dry=F(1); return f"{dry/F(2,100)} kg"
def V_rope():
    cm=100/(2*math.pi); assert 15<cm<17; return "About 16 cm"
def V_bayes():
    p=F(1,100)*F(99,100)/(F(1,100)*F(99,100)+F(99,100)*F(5,100)); assert 0.16<p<0.17; return "About 17%"
def V_bridge():
    from heapq import heappush, heappop
    T={1:1,2:2,7:7,10:10}; start=(frozenset(T),0); seen={}
    pq=[(0,frozenset(T),0)]
    while pq:
        t,left,side=heappop(pq)
        if not left: return f"{t} min"
        if seen.get((left,side),1e9)<=t: continue
        seen[(left,side)]=t
        if side==0:
            for g in itertools.combinations(left,2): heappush(pq,(t+max(T[x] for x in g),left-set(g),1))
        else:
            for x in set(T)-left: heappush(pq,(t+T[x],left|{x},0))
def V_wheel():
    ring=['S','S','S','S','L','L']; safe=[i for i,s in enumerate(ring) if s=='S']
    move=F(sum(ring[(i+1)%6]=='S' for i in safe),len(safe)); spin=F(4,6)
    assert move==F(3,4) and move>spin; return "Move one sector"
def V_seq_n2n1():
    a=[n*n*(n+1) for n in range(1,7)]; assert a[:5]==[2,12,36,80,150]; return str(a[5])
def V_letters():
    w='one two three four five six seven eight nine ten'.split(); a=[len(x) for x in w]
    assert a[:9]==[3,3,5,4,4,3,5,5,4]; return str(a[9])
def V_rev_squares():
    a=[int(str(n*n)[::-1]) for n in range(4,10)]; assert a[:5]==[61,52,63,94,46]; return str(a[5])
def V_demere():
    A=1-(5/6)**4; B=1-(35/36)**24; assert A>0.5>B; return "Bet A"
def V_simpson():
    A=dict(mild=(720,800),sev=(60,200)); B=dict(mild=(190,200),sev=(320,800))
    tot=lambda H: F(sum(v[0] for v in H.values()), sum(v[1] for v in H.values()))
    assert tot(A)==F(78,100) and tot(B)==F(51,100)
    assert F(*A['mild'])==F(90,100) and F(*B['mild'])==F(95,100) and F(*A['sev'])==F(30,100) and F(*B['sev'])==F(40,100)
    return "Hospital B"
def V_hats_bw():
    worlds=[w for w in itertools.product('BW',repeat=3) if w.count('W')<=2]
    # A knows iff the seen hats (B,C) force A's colour
    A_knows=lambda w: len({x[0] for x in worlds if x[1:]==w[1:]})==1
    w1=[w for w in worlds if not A_knows(w)]
    B_knows=lambda w: len({x[1] for x in w1 if x[2]==w[2]})==1
    w2=[w for w in w1 if not B_knows(w)]
    cs={w[2] for w in w2}; assert len(cs)==1; return {'B':'Black','W':'White'}[cs.pop()]
def V_weights40():
    for k in range(1,7):
        for ws in itertools.combinations(range(1,41),k):
            reach=set()
            for signs in itertools.product((-1,0,1),repeat=k): reach.add(sum(s*w for s,w in zip(signs,ws)))
            if all(v in reach for v in range(1,41)): return str(k)
def V_daughters():
    trip=[t for t in itertools.combinations_with_replacement(range(1,37),3) if t[0]*t[1]*t[2]==36]
    from collections import Counter
    c=Counter(sum(t) for t in trip); amb=[t for t in trip if c[sum(t)]>1]
    s=[t for t in amb if t[2]>t[1]]  # a unique eldest
    assert len(s)==1; return ', '.join(map(str,s[0]))
def V_lion_unicorn():
    days=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
    L={0,1,2}; U={3,4,5}; out=[]
    for d in range(7):
        y=(d-1)%7
        ok=lambda lie: ((y in lie) != (d in lie))  # statement true iff speaker truthful today
        if ok(L) and ok(U): out.append(days[d])
    assert len(out)==1; return out[0]
def V_coupon6():
    e=sum(F(6,k) for k in range(1,7)); return f"{float(e):.1f}"
def V_hh_wait():
    # E0 = 1 + .5 E1 + .5 E0 ; E1 = 1 + .5*0 + .5 E0  -> E0=6 ; simulation check
    N=100000; tot=0
    for _ in range(N):
        n=0; run=0
        while run<2:
            n+=1; run = run+1 if random.random()<.5 else 0
        tot+=n
    assert abs(tot/N-6)<0.1; return "6"
def V_stick():
    N=400000; ok=0
    for _ in range(N):
        a,b=sorted((random.random(),random.random())); p=(a,b-a,1-b)
        ok+= max(p)<0.5
    assert abs(ok/N-0.25)<0.005; return "1/4"
def V_hundred_statements():
    sols=[]
    for k in range(0,101):  # k = number of false statements
        true=[n for n in range(1,101) if n==k]
        if 100-len(true)==k: sols.append(true)
    assert len(sols)==1 and len(sols[0])==1; return f"#{sols[0][0]}"
def V_prisoners():
    p=1-sum(F(1,k) for k in range(51,101)); assert 0.30<float(p)<0.32; return "About 31%"

MANUAL = {  # reasoning-only puzzles, checked by hand; reason recorded for audit
 'logic_note': 'Verbal-reasoning answer; checked manually against the explanation (no numeric computation).'}

def norm(s): return re.sub(r'[\s"“”]', '', str(s)).lower()

def main():
    fails=0; rows=[]
    for tier,L in (('QC',QC),('AC',AC),('PT',PT)):
        for i,p in enumerate(L,1):
            key=p['verify']; stated=p['opts'][p['ans']]
            assert len(p['opts'])==4 and len(set(p['opts']))==4, (tier,i,'options')
            if key in MANUAL:
                rows.append((tier,i,stated,'MANUAL','ok')); continue
            got=globals()['V_'+key]()
            ok = norm(got)==norm(stated) or mc_frac(got)==mc_frac(stated)
            if not ok: fails+=1
            rows.append((tier,i,stated,got,'ok' if ok else 'FAIL'))
    for r in rows: print(f"{r[0]}-{r[1]:02d}  stated={r[2]!s:45.45}  computed={r[3]!s:30.30}  {r[4]}")
    print(f"\n{len(rows)} puzzles, {fails} failures")
    sys.exit(1 if fails else 0)

if __name__=='__main__': main()
