// Google-Flights-Suchseiten direkt abrufen – ohne Tab, ohne Fenster.
// Die Suchseite enthält die Flüge schon (AF_initDataCallback 'ds:1'), wie bei der fli-Bibliothek.
// Prüft Google auf Roboter oder drosselt, hört der Lauf auf und pausiert – nichts wird umgangen.
const GF='https://www.google.com/travel/flights', SITE='https://rolfsuhr.github.io/flugradar/';
const vint=n=>{const o=[];while(n>127){o.push((n&127)|128);n=Math.floor(n/128)}o.push(n);return o};
const ld=(f,b)=>[...vint(f<<3|2),...vint(b.length),...b], vf=(f,v)=>[...vint(f<<3),...vint(v)];
const enc=s=>[...new TextEncoder().encode(s)], apt=(f,c)=>ld(f,[...vf(1,1),...ld(2,enc(c))]);
// tfs wie Googles eigene Such-URLs: einfach, 1 Erwachsener, Economy, ns = nur Nonstop; tfu = gleich alle Flüge
function gUrl(os,ds,day,ns=true,tfu=true){
  const seg=[...ld(2,enc(day)),...(ns?vf(5,0):[]),...os.flatMap(a=>apt(13,a)),...ds.flatMap(a=>apt(14,a))];
  const b=[...vf(1,28),...vf(2,2),...ld(3,seg),...vf(8,1),...vf(9,1),...vf(14,1),...vf(19,2)];
  const t=btoa(String.fromCharCode(...b)).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
  return `${GF}?tfs=${t}${tfu?'&tfu=EgYIABABGAA':''}&hl=de&gl=DE&curr=EUR`;
}
class Stop extends Error{constructor(m,h){super(m);this.pauseH=h}}   // ganzer Lauf hört auf (+ Pause in Stunden)

// Seite nur so weit lesen, bis 'ds:1' komplett da ist – dann abbrechen (spart den Rest der ~2 MB)
async function readDs1(r){
  const rd=r.body.getReader(),dec=new TextDecoder();let s='';
  try{for(;;){const {value,done}=await rd.read();if(done)break;s+=dec.decode(value,{stream:true});
    const k=s.search(/key:\s*'ds:1'/);if(k>=0&&s.indexOf('sideChannel',k)>0){rd.cancel().catch(()=>{});break}
    if(s.length>8e6){rd.cancel().catch(()=>{});break}}}catch(e){}
  return s;
}
// → {inner} | {throttle:true} (Google bremst: ErrorResponse statt Ergebnis) | null (keine Daten)
function ds1(html){
  const k=html.search(/key:\s*'ds:1'/);if(k<0)return null;
  const a=html.indexOf('data:',k),b=a<0?-1:html.indexOf(', sideChannel',a);if(b<0)return null;
  const blob=html.slice(a+5,b);if(/ErrorResponse/.test(blob))return {throttle:true};
  // echte Ergebnisseite: langes Array (~30 Felder); kurze Antwort [[…],[[8,…]]] = Google bremst → nie „kein Flug“
  try{const x=JSON.parse(blob);return !Array.isArray(x)?null:x.length<10?{throttle:true}:{inner:x}}catch(e){return null}
}

let noTfu=false, hard=0;   // hard: Seiten, die auch nach Wartezeit gebremst blieben
async function gPage(os,ds,day,ns=true){
  let soft=0;
  for(let k=0;k<6;k++){
    let r;
    // redirect: manual – jede Umleitung (Cookie-Zustimmung, Roboter-Prüfung, „nicht unterstützt“) beendet den Lauf
    try{r=await fetch(gUrl(os,ds,day,ns,!noTfu),{credentials:'include',cache:'no-store',redirect:'manual'})}
    catch(e){if(k>=1)throw new Error('Netzwerkfehler');await sleep(1500);continue}
    if(r.type==='opaqueredirect'||(r.status>=300&&r.status<400))
      throw new Stop('Google leitet die Abfrage um – meist fehlt die Cookie-Zustimmung oder Google prüft auf Roboter. Bitte einmal google.com/travel/flights in Chrome öffnen',3);
    if(r.status===429)throw new Stop('Google bremst die Abrufe (429)',3);
    if(!r.ok){if(k>=1)throw new Error(`Google antwortet mit ${r.status}`);await sleep(1500);continue}
    const h=await readDs1(r),x=ds1(h);
    if(x?.inner)return x.inner;
    // gebremst: 6–10 s warten, bis zu 3× neu versuchen; bleibt es dabei, zählt die Seite als „hart gebremst“ (3 → Pause)
    if(x?.throttle){if(++soft>=3){if(++hard>=2)throw new Stop('Google bremst die Abrufe',1);throw new Error('Google bremst – diese Seite beim nächsten Lauf')}await sleep(30000+Math.random()*30000);continue}
    if(!noTfu){noTfu=true;continue}                 // ohne den Zusatz „alle Flüge“ noch einmal
    if(k>=1)throw new Error('Seite ohne Flugdaten');
    await sleep(1000);
  }
  throw new Error('Seite ohne Flugdaten');
}

// Auftrag {o:[…], d:[…], day, all?} → Ergebnis für Radar (Nonstop) bzw. für die Seite (alle Verbindungen)
async function gJob(j){
  const inner=await gPage(j.o,j.d,j.day,!j.all);
  if(j.all)return {...j,it:trips(inner).filter(t=>j.o.includes(t.o)&&j.d.includes(t.d)&&t.day===j.day&&(!t.cur||t.cur==='EUR'))};
  const fl=flights(inner),cur=fl.length?tokCur(fl[0][10]):'';
  if(cur&&cur!=='EUR')throw new Error(`Preise in ${cur} statt Euro`);
  const f=fl.filter(x=>j.o.includes(x[0])&&j.d.includes(x[1])&&x[9]===j.day).map(x=>x.slice(0,9));
  const ins=j.o.length===1&&j.d.length===1?insight(inner):null;
  return {o:j.o,d:j.d,day:j.day,f,ins:ins?{o:j.o[0],d:j.d[0],...ins}:null};
}

// Mehrere Aufträge, 3 gleichzeitig, kleine Pausen dazwischen; Stop beendet alles
async function gPool(jobs,onEach,par=3,gap=[250,900]){
  let i=0,stop=null;const res=new Array(jobs.length);hard=0;
  const worker=async()=>{while(!stop&&i<jobs.length){const k=i++;
    try{res[k]=await gJob(jobs[k])}catch(e){if(e instanceof Stop){stop=e;break}res[k]={err:String(e?.message||e)}}
    if(k>=5&&!stop&&res.slice(0,6).every(r=>r?.err)){stop=new Stop(`Google liefert keine Daten (${res[0].err})`,1);break}
    try{onEach&&await onEach(k,res[k])}catch(e){}
    await sleep(gap[0]+Math.random()*(gap[1]-gap[0]))}};
  await Promise.all(Array.from({length:Math.min(par,jobs.length)},worker));
  return {res,stop};
}

// Nonstop-Ergebnisse an den Radar – zu große Lieferungen teilen
async function sendPg(pg){
  if(!pg.length)return 0;
  try{await dispatch({v:1,at:new Date().toISOString(),pg});return pg.length}
  catch(e){if(/zu groß/.test(String(e?.message))&&pg.length>1){const h=Math.ceil(pg.length/2);return await sendPg(pg.slice(0,h))+await sendPg(pg.slice(h))}throw e}
}
const pairsOf=r=>r.o.reduce((s,a)=>s+r.d.filter(b=>b!==a).length,0);

// Automatik: alle paar Stunden (nur solange Chrome läuft) die ältesten Strecken nachladen – Auftragsliste kommt vom Radar
const ACFG={auto:24,pages:300,pause:0,pauseWhy:'',done:{},alast:null};
async function planAuto(first){
  const {auto}=await chrome.storage.local.get({auto:ACFG.auto});   // Stunden zwischen den Läufen (0 = aus)
  await chrome.alarms.clear('auto');
  if(auto>0)chrome.alarms.create('auto',{delayInMinutes:first?2:auto*60,periodInMinutes:auto*60});
}
const hhmm=t=>new Date(t).toLocaleString('de-DE',{weekday:'short',hour:'2-digit',minute:'2-digit'});
async function runAuto(why){
  if(running)return {ok:false,err:'Es läuft gerade schon eine Aktualisierung'};
  const c=await chrome.storage.local.get(ACFG);
  if(why!=='Knopf'){
    if(!(c.auto>0))return {ok:false,err:'Automatik aus'};
    if(c.alast?.t&&Date.now()-c.alast.t<c.auto*36e5*0.9)return {ok:true,n:0};          // schon gelaufen (z. B. Chrome neu gestartet)
    if(c.pause>Date.now()){await log(`Automatik pausiert bis ${hhmm(c.pause)} (${c.pauseWhy})`);return {ok:false,err:c.pauseWhy}}}
  let L;
  try{const r=await fetch(SITE+'data/sammler_jobs.json',{cache:'no-store'});if(!r.ok)throw new Error(r.status);L=await r.json()}
  catch(e){await log('Automatik: Auftragsliste vom Radar nicht erreichbar');return {ok:false,err:'Auftragsliste nicht erreichbar'}}
  const now=Date.now(),done=c.done||{};
  for(const k of Object.keys(done))if(now-done[k]>20*864e5)delete done[k];
  const jobs=[];
  for(const x of L.jobs||[]){const [k,o,d,day,iv]=x;const key=`${o}|${d}|${day}`;
    if(done[key]&&now-done[key]<(iv||24)*36e5*0.8)continue;
    jobs.push({k,o:String(o).split(','),d:String(d).split(','),day,key});if(jobs.length>=c.pages)break}
  if(!jobs.length){await log('Automatik: alles aktuell');return {ok:true,n:0}}
  running=true;const ka=setInterval(()=>chrome.runtime.getPlatformInfo(),20000),t0=Date.now();
  await chrome.storage.local.set({busy:{what:'Automatik',t0,pages:0}});
  try{
    const {res,stop}=await gPool(jobs,null,1,[3000,6000]);
    const okI=res.map((r,i)=>r&&!r.err?i:-1).filter(i=>i>=0);
    const ok=okI.map(i=>{done[jobs[i].key]=now;return res[i]});
    const P={direct:1,out:2,ret:2,hop:2,zw:2,lm:3},cnt={1:0,2:0,3:0},err=res.filter(r=>r?.err).length;
    for(const i of okI)cnt[P[jobs[i].k]||3]++;
    let sent=0,serr='';
    try{sent=await sendPg(ok.map(r=>({o:r.o,d:r.d,day:r.day,f:r.f,ins:r.ins})))}catch(e){serr=String(e?.message||e)}
    const routes=ok.reduce((s,r)=>s+pairsOf(r),0),secs=Math.round((Date.now()-t0)/1000);
    const st={t:Date.now(),why,pages:ok.length,p1:cnt[1],p2:cnt[2],p3:cnt[3],routes,err,secs,sent:!serr,serr,stop:stop?.message||''};
    const upd={done,alast:st};
    if(stop){upd.pause=Date.now()+stop.pauseH*36e5;upd.pauseWhy=stop.message}else if(ok.length){upd.pause=0;upd.pauseWhy=''}
    await chrome.storage.local.set(upd);
    await log(`${serr||stop||!ok.length?'✗':'✓'} Automatik: ${ok.length} Google-Seiten in ${secs} s (1 Direkt: ${cnt[1]} · 2 Zwischenstopps/Multistopp: ${cnt[2]} · 3 Rest: ${cnt[3]}) · ${routes} Strecken-Tage`
      +(serr?` · Senden ging nicht: ${serr}`:' an den Radar')+(err?` · ${err} Seiten ohne Daten`:'')
      +(stop?` · Pause bis ${hhmm(upd.pause)}: ${stop.message}`:''));
    return {ok:!serr&&!stop&&(ok.length>0||!err),n:ok.length,routes,err:serr||stop?.message||(err&&!ok.length?'Google hat keine Daten geliefert':'')};
  }finally{clearInterval(ka);running=false;await chrome.storage.local.remove('busy')}
}

// Aufträge von der Radar-Seite (z. B. „Live bei Google prüfen“): direkt, mit Fortschritt; Nonstop-Funde gehen auch an den Radar
async function runDirect(jobs,src){
  const radarTab=src?.tabId;
  if(running)return progress(radarTab,{done:true,ok:false,err:'Es läuft gerade schon eine Aktualisierung'});
  jobs=jobs.filter(j=>Array.isArray(j?.o)&&Array.isArray(j?.d)&&j.o.length&&j.d.length&&j.o.length<=7&&j.d.length<=7
    &&[...j.o,...j.d].every(a=>/^[A-Z]{3}$/.test(a))&&/^\d{4}-\d{2}-\d{2}$/.test(j.day||'')).slice(0,150);
  if(!jobs.length)return progress(radarTab,{done:true,ok:false,err:'Ungültiger Auftrag'});
  running=true;const ka=setInterval(()=>chrome.runtime.getPlatformInfo(),20000);let n=0,days=0;
  try{
    progress(radarTab,{i:0,n:jobs.length,label:jobs[0].label||''});
    const {res,stop}=await gPool(jobs,async(k,r)=>{n++;if(r&&!r.err&&!jobs[k].all)days+=r.f.length?new Set(r.f.map(x=>x[0]+x[1])).size:0;
      progress(radarTab,{i:n,n:jobs.length,label:jobs[k].label||'',days})});
    const ok=res.filter(r=>r&&!r.err),pg=ok.filter((r,i)=>!r.it).map(r=>({o:r.o,d:r.d,day:r.day,f:r.f,ins:r.ins}));
    const byDay={};for(const r of pg)for(const x of r.f)(byDay[r.day]??={day:r.day,trip:2,pax:[1,0,0,0],cur:'EUR',f:[]}).f.push(x);
    const it=ok.flatMap(r=>r.it||[]);
    let sendErr='';try{await sendPg(pg)}catch(e){sendErr=String(e?.message||e)}
    if(stop){await chrome.storage.local.set({pause:Date.now()+stop.pauseH*36e5,pauseWhy:stop.message})}
    await log(`${stop||sendErr?'✗':'✓'} Radar-Auftrag: ${ok.length}/${jobs.length} Google-Seiten`+(it.length?` · ${it.length} Verbindungen`:'')
      +(sendErr?` · Senden ging nicht: ${sendErr}`:'')+(stop?` · ${stop.message}`:''));
    const err=stop?stop.message:!ok.length?(res.find(r=>r?.err)?.err||'Google hat nichts geliefert'):sendErr;
    progress(radarTab,{done:true,days,ok:!err,err,res:{cal:[],fl:Object.values(byDay).slice(0,60),calx:[],it:it.slice(0,400)}});
  }catch(e){progress(radarTab,{done:true,ok:false,err:String(e?.message||e)})}
  finally{clearInterval(ka);running=false}
}

// Alles nachholen: Direktflüge + Zwischenstopps der nächsten 2 Monate in einem Rutsch (Teile à 300 Seiten, gleiches Tempo)
async function runCatchup(max=2500){
  if(running)return {ok:false,err:'Es läuft gerade schon eine Aktualisierung'};
  await chrome.storage.local.set({catchup:{active:true,t:Date.now()}});
  let L;
  try{const r=await fetch(SITE+'data/sammler_jobs.json',{cache:'no-store'});if(!r.ok)throw new Error(r.status);L=await r.json()}
  catch(e){await log('Nachholen: Auftragsliste vom Radar nicht erreichbar');return {ok:false,err:'Auftragsliste nicht erreichbar'}}
  const lim=new Date(Date.now()+61*864e5).toISOString().slice(0,10);
  running=true;const ka=setInterval(()=>chrome.runtime.getPlatformInfo(),20000),t0=Date.now();
  let pages=0,routes=0,part=0,stop=null,serr='';
  await chrome.storage.local.set({busy:{what:'Nachholen',t0,pages:0}});
  try{
    for(;;){
      const {done={}}=await chrome.storage.local.get({done:{}}),now=Date.now(),jobs=[];
      for(const [k,o,d,day,iv] of L.jobs||[]){
        if(k==='zw'&&day>lim)continue;                                   // Zwischenstopps: nur die nächsten 2 Monate
        const key=`${o}|${d}|${day}`;if(done[key]&&now-done[key]<(iv||24)*36e5*0.8)continue;
        jobs.push({k,o:String(o).split(','),d:String(d).split(','),day,key});if(jobs.length>=Math.min(300,max-pages))break}
      if(!jobs.length||pages>=max)break;
      part++;const r=await gPool(jobs,null,1,[3000,6000]);
      const okI=r.res.map((x,i)=>x&&!x.err?i:-1).filter(i=>i>=0),ok=okI.map(i=>r.res[i]);
      for(const i of okI)done[jobs[i].key]=now;
      await chrome.storage.local.set({done});
      pages+=ok.length;routes+=ok.reduce((s,x)=>s+pairsOf(x),0);
      try{await sendPg(ok.map(x=>({o:x.o,d:x.d,day:x.day,f:x.f,ins:x.ins})))}catch(e){serr=String(e?.message||e)}
      await log(`Nachholen Teil ${part}: ${ok.length} Seiten · zusammen ${pages}`);
      await chrome.storage.local.set({busy:{what:'Nachholen',t0,pages}});
      if(r.stop){stop=r.stop;break}
      if(serr||!ok.length)break;
    }
    const mins=Math.round((Date.now()-t0)/60000),upd={catchup:{active:!!stop,t:Date.now()},alast:{t:Date.now(),why:'Nachholen',pages,routes,secs:Math.round((Date.now()-t0)/1000),sent:!serr,serr,stop:stop?.message||''}};
    if(stop){upd.pause=Date.now()+stop.pauseH*36e5;upd.pauseWhy=stop.message;chrome.alarms.create('catchup',{when:upd.pause+60000})}
    await chrome.storage.local.set(upd);
    await log(`${serr?'✗':stop?'⏸':'✓'} Nachholen ${serr?'abgebrochen':stop?'pausiert – geht danach von selbst weiter':'fertig'}: ${pages} Google-Seiten in ${mins} Min. · ${routes} Strecken-Tage an den Radar`
      +(serr?` · Senden ging nicht: ${serr}`:'')+(stop?` · Pause bis ${hhmm(upd.pause)}: ${stop.message}`:''));
    return {ok:!serr&&!stop,pages,routes,err:serr||stop?.message||''};
  }finally{clearInterval(ka);running=false;await chrome.storage.local.remove('busy')}
}
