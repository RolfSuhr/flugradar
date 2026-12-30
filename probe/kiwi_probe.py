from pathlib import Path
import sys,json,collections,random,time
sys.path.insert(0,'.')
from datetime import date,datetime,timedelta,timezone
from radar import routes,plan,kiwi,config as C
from radar.store import State
st=State(Path('store')); hubs=routes.hubs(routes.load(Path('store'))); sub=routes.load(Path('store'))
_,need=plan.sam_groups(plan.groups(hubs,sub),hubs)
now=datetime.now(timezone.utc).replace(tzinfo=None); today=date.today()
age=lambda t:(now-datetime.strptime(t,"%Y-%m-%dT%H:%MZ")).total_seconds()/86400
print('Paare',len(need))
for lo,hi in((1,60),(61,180)):
    c=collections.Counter(); n=0
    for a,b in need:
        for k in range(lo,hi+1):
            n+=1; e=st.px.get(f"{a}-{b}|{(today+timedelta(days=k)).isoformat()}",{})
            g=e.get('g')
            if g: c['Google je geprueft']+=1; c['Google <=3 T.']+=age(g[0])<=3; c['Google <=10 T.']+=age(g[0])<=10
            for s,nm in(('a','Aviasales Preis'),('r','Ryanair geprueft')):
                if e.get(s): c[nm]+=1
            fr=[s for s in('g','r','a','s','b') if e.get(s) and age(e[s][0])<=3]; c['irgendeine Quelle <=3 T.']+=bool(fr)
            c['nur andere Quelle <=3 T.']+=bool(fr) and 'g' not in fr
    print(lo,hi,{k:f'{v/n:.0%}' for k,v in c.items()})
# Kiwi-Test: 12 Teilstrecken, naechste 31 Tage, gegen frische Google-Seiten (<=2 Tage)
random.seed(4); P=[p for p in sorted(need) if sum(1 for k in range(1,32) if (e:=st.px.get(f"{p[0]}-{p[1]}|{(today+timedelta(days=k)).isoformat()}",{}).get('g')) and e[1] and age(e[0])<=2)>=3]
print('Paare mit frischen Google-Preisen',len(P)); D=[];miss=extra=0
for o,d in random.sample(P,min(30,len(P))):
    try: g=kiwi._graph(o,d,(today+timedelta(days=1)).isoformat(),(today+timedelta(days=31)).isoformat(),True)
    except BaseException as x: print(o,d,type(x).__name__,str(x)[:100]); break
    dd=[]
    for k in range(1,32):
        day=(today+timedelta(days=k)).isoformat(); e=st.px.get(f"{o}-{d}|{day}",{}).get('g')
        if not e or age(e[0])>2: continue
        if e[1] and day in g: dd.append((g[day]-e[1][0][0],g[day]/e[1][0][0]-1))
        elif e[1]: miss+=1
        elif day in g: extra+=1
    D+=dd; print(o,d,'Kiwi-Tage',len(g),'verglichen',len(dd),'Median EUR',round(sorted(x for x,_ in dd)[len(dd)//2]) if dd else None); time.sleep(1.2)
if D:
    a=sorted(x for x,_ in D);r=sorted(abs(y) for _,y in D);print('gesamt',len(D),'Median EUR',a[len(a)//2],'| in ±10%',round(sum(x<=.1 for x in r)/len(r),2),'±20%',round(sum(x<=.2 for x in r)/len(r),2),'| fehlt bei Kiwi',miss,'nur Kiwi',extra)
