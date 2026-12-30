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

let noTfu=false, hard=0, softN=0, dripMode=false;   // hard: nach Wartezeit weiter gebremst · softN: Bremsseiten gesamt
async function gPage(os,ds,day,ns=true){
  let soft=0;
  for(let k=0;k<6;k++){
    let r;
    // redirect: manual – jede Umleitung (Cookie-Zustimmung, Roboter-Prüfung, „nicht unterstützt“) beendet den Lauf
    try{r=await fetch(gUrl(os,ds,day,ns,!noTfu),{credentials:'include',cache:'no-store',redirect:'manual',signal:AbortSignal.timeout(45000)})}
    catch(e){if(k>=1)throw new Error('Netzwerkfehler');await sleep(1500);continue}
    if(r.type==='opaqueredirect'||(r.status>=300&&r.status<400))
      throw new Stop('Google leitet die Abfrage um – meist fehlt die Cookie-Zustimmung oder Google prüft auf Roboter. Bitte einmal google.com/travel/flights in Chrome öffnen',3);
    if(r.status===429)throw new Stop('Google bremst die Abrufe (429)',3);
    if(!r.ok){if(k>=1)throw new Error(`Google antwortet mit ${r.status}`);await sleep(1500);continue}
    const h=await readDs1(r),x=ds1(h);
    if(x?.inner)return x.inner;
    // gebremst: 6–10 s warten, bis zu 3× neu versuchen; bleibt es dabei, zählt die Seite als „hart gebremst“ (3 → Pause)
    if(x?.throttle){softN++;if(dripMode)throw new Error('Google bremst – diese Seite später');if(++soft>=2){if(++hard>=2)throw new Stop('Google bremst die Abrufe',0.5);throw new Error('Google bremst – diese Seite später')}await sleep(5000+Math.random()*3000);continue}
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

// Takt „knapp unter der Bremse“ (Messung 29./30.12.: gebremst nach ~300 Seiten bei 1/s, nach ~100–180 bei ~2/s,
// danach 1–2 Std. Sperre → wie ein Topf mit ~100 Seiten, der sich mit ~0,6/s nachfüllt; darunter bremst Google nicht).
// - eine Seite nach der anderen, fester Takt 1 Seite je 3 s = Deckel (reicht: 3.840 Suchen in gut 3 Std.) – kein Hochtasten
// - nur nach einer Bremse gesenkt; dann je 10 Min. ohne Bremse +10 % zurück bis zur gemerkten Obergrenze
// - neue Bremse (nach guten Seiten): Obergrenze = 85 % des Tempos, bei dem es passierte; Tempo −40 %; 2 Min. Ruhe
//   → nächste Seite wieder gebremst: Lauf endet (Pause 15 → 30 → 60 → 120 Min.); 429/Umleitung: Lauf endet sofort
// - noch gesperrt (erste Seite nach der Pause gebremst): nur 1 Abfrage, Tempo bleibt – eine laufende Sperre sagt nichts übers Tempo
// - 24 Std. ohne Bremse: Obergrenze +5 %, damit der Sammler das Maximum wiederfindet
// brk: [Zeit ms, Art, Tempo/s, Seiten im Abschnitt, Sek. im Abschnitt]
//   Art 1 = neue Bremse · 2 = danach weiter gebremst → Halt · 3 = 429/Umleitung · 4 = noch gesperrt · 5 = keine Daten (kein Bremsen)
let R0=1/3, RMIN=0.05, RMAX=1/3, UP_MIN=10, COOL=120000, SEG=600, SEG_MS=12*6e4, preempt=false, wantResume=false;
const nap=async ms=>{const e=Date.now()+ms;while(!preempt&&Date.now()<e)await sleep(Math.min(250,e-Date.now()))};
function slow(T){T.ceil=Math.max(RMIN,T.rate*0.85);T.rate=Math.max(RMIN,T.rate*0.6);T.up=T.brk=Date.now()}
async function gDrip(jobs,T,brk,onPage){
  const res=new Array(jobs.length),t0=Date.now(),ev=k=>brk.push([Date.now(),k,+T.rate.toFixed(3),n,Math.round((Date.now()-t0)/1000)]);
  let stop=null,seen=softN,n=0;hard=0;dripMode=true;T.rate=Math.min(T.rate,T.ceil);
  try{
    for(let k=0;k<jobs.length;k++){
      if(preempt||Date.now()-t0>SEG_MS)break;
      const ts=Date.now(),fresh=T.ok>T.brk;n++;                     // fresh: seit der letzten Bremse kamen gute Seiten
      try{res[k]=await gJob(jobs[k])}
      catch(e){if(e instanceof Stop){stop=e;if(fresh){ev(3);slow(T)}else ev(4);break}res[k]={err:String(e?.message||e)}}
      if(softN>seen){seen=softN;
        if(!fresh){stop=new Stop('Google bremst die Abrufe',0.5);ev(n>1?2:4);break}
        ev(1);slow(T);await nap(COOL);continue}
      if(!res[k].err){T.ok=Date.now();onPage&&onPage()}
      if(k>=5&&res.slice(0,6).every(r=>r?.err)){stop=new Stop(`Google liefert keine Daten (${res[0].err})`,1);ev(5);break}
      if(Date.now()-T.up>UP_MIN*6e4){T.rate=Math.min(RMAX,T.ceil,T.rate*1.1);T.up=Date.now()}
      const gap=1000/T.rate*(0.8+Math.random()*0.4)-(Date.now()-ts);if(gap>0)await nap(gap);
    }
  }finally{dripMode=false}
  return {res,stop,n};
}

// Nonstop-Ergebnisse an den Radar – zu große Lieferungen teilen; Messwerte (diag) nur im ersten Teil
async function sendPg(pg,diag){
  if(!pg.length&&!diag)return 0;
  try{await dispatch({v:1,at:new Date().toISOString(),pg,...(diag?{diag}:{})});return pg.length}
  catch(e){if(/zu groß/.test(String(e?.message))&&pg.length>1){const h=Math.ceil(pg.length/2);return await sendPg(pg.slice(0,h),diag)+await sendPg(pg.slice(h))}throw e}
}
const pairsOf=r=>r.o.reduce((s,a)=>s+r.d.filter(b=>b!==a).length,0);

// Automatik: Abschnitte von bis zu 300 Seiten bzw. 12 Min. im Takt (gDrip), danach nach 30 s sofort weiter.
// Bremst Google hart: 15 → 30 → 60 → 120 Min. Pause, danach je 1 Kontrollabfrage (misst die Erholzeit). Neu geprüft wird außerdem alle 3 Std. und beim Chrome-Start.
const PAUSE_MIN=[15,30,60,120];
async function planAuto(first){
  const {auto=1}=await chrome.storage.local.get('auto');
  await chrome.alarms.clear('auto');
  if(auto)chrome.alarms.create('auto',{delayInMinutes:first?1:180,periodInMinutes:180});
}
const hhmm=t=>new Date(t).toLocaleString('de-DE',{weekday:'short',hour:'2-digit',minute:'2-digit'});
const BUSY={ok:false,err:'Es läuft gerade schon eine Aktualisierung'};
// Wächter: alle 5 Min. (Wecker „wache“) – startet, sobald etwas fällig ist, keine Pause läuft und nichts arbeitet.
// Fängt alles ab: alte Pausen, Neuladen, Chrome-Neustart, Ruhezustand, beendeter Hintergrund. War nichts fällig: 1 Std. Ruhe.
chrome.alarms.get('wache').then(a=>{if(!a)chrome.alarms.create('wache',{delayInMinutes:1,periodInMinutes:5})});
async function guard(){
  if(running)return;
  const c=await chrome.storage.local.get({auto:1,pause:0,pauseN:0,idle:0});
  if(!c.auto)return awake(false);
  if(c.pause>Date.now())return awake(c.pauseN<=6);                        // in der Pause wach bleiben, nach ~8 Std. Sperre nicht mehr
  if(Date.now()-c.idle<36e5)return awake(false);
  return runAll('Wächter');
}
// Rechner wach halten, solange noch etwas zu holen ist (Bildschirm darf ausgehen; zugeklappt schläft er trotzdem)
function awake(on){try{on?chrome.power.requestKeepAwake('system'):chrome.power.releaseKeepAwake()}catch(e){}}
async function runAll(why){
  if(running){if(why!=='Knopf')wantResume=true;return BUSY}               // Radar-Auftrag läuft → danach fortsetzen
  const c=await chrome.storage.local.get({auto:1,pause:0,pauseWhy:'',pauseN:0});
  if(why!=='Knopf'&&c.auto&&c.pause>Date.now())chrome.alarms.create('resume',{when:c.pause+30000});   // Pause (auch einer alten Version): danach von selbst starten
  if(why!=='Knopf'&&(!c.auto||c.pause>Date.now()))return {ok:false,err:c.auto?c.pauseWhy:'Automatik aus'};
  let L;
  try{const r=await fetch(SITE+'data/sammler_jobs.json',{cache:'no-store',signal:AbortSignal.timeout(30000)});if(!r.ok)throw new Error(r.status);L=await r.json()}
  catch(e){if(why!=='Wächter')await log('Auftragsliste vom Radar nicht erreichbar');return {ok:false,err:'Auftragsliste nicht erreichbar'}}
  if(running){if(why!=='Knopf')wantResume=true;return BUSY}
  running=true;preempt=false;wantResume=false;const ka=setInterval(()=>chrome.runtime.getPlatformInfo(),20000),t0=Date.now(),P={direct:1,out:2,ret:2,hop:2,zw:2,lm:3},cnt={1:0,2:0,3:0};
  let pages=0,routes=0,part=0,stop=null,serr='',more=false,tried=0;
  const st0=await chrome.storage.local.get({tempo:null,brk:[]}),brk=st0.brk.slice(-200),nb=brk.length,t1=Date.now();
  const T={rate:R0,ceil:RMAX,up:t1,cup:t1,ok:t1,brk:0,...(st0.tempo||{})};T.ceil=Math.min(T.ceil,RMAX);                 // Tempo, Obergrenze, Zeitpunkte
  if(t1-Math.max(T.brk,T.cup)>864e5){T.ceil=Math.min(RMAX,T.ceil*1.05);T.cup=t1}           // 24 Std. ohne Bremse
  awake(true);
  await chrome.storage.local.set({busy:{what:why==='Knopf'?'Abruf':'Automatik',t0,pages:0}});
  try{
    for(;;){
      const {done={}}=await chrome.storage.local.get({done:{}}),now=Date.now(),jobs=[];
      for(const k of Object.keys(done))if(now-done[k]>20*864e5)delete done[k];
      for(const [k,o,d,day,iv] of L.jobs||[]){const key=`${o}|${d}|${day}`;
        if(done[key]&&now-done[key]<(iv||24)*36e5*0.8)continue;
        jobs.push({k,o:String(o).split(','),d:String(d).split(','),day,key});if(jobs.length>=SEG)break}
      if(!jobs.length)break;
      part++;let live=0;const r=await gDrip(jobs,T,brk,()=>chrome.storage.local.set({busy:{what:why==='Knopf'?'Abruf':'Automatik',t0,pages:++live}}));tried=r.n;
      more=jobs.length>=SEG||r.n<jobs.length;
      const okI=r.res.map((x,i)=>x&&!x.err?i:-1).filter(i=>i>=0),ok=okI.map(i=>r.res[i]);
      for(const i of okI){done[jobs[i].key]=now;cnt[P[jobs[i].k]||3]++}
      pages+=ok.length;routes+=ok.reduce((s,x)=>s+pairsOf(x),0);
      const diag={ver:chrome.runtime.getManifest().version,rate:+T.rate.toFixed(3),ceil:+T.ceil.toFixed(3),n:r.n,ok:ok.length,secs:Math.round((Date.now()-t0)/1000),brk:brk.slice(nb)};
      try{await sendPg(ok.map(x=>({o:x.o,d:x.d,day:x.day,f:x.f,ins:x.ins})),diag);await chrome.storage.local.set({done})}catch(e){serr=String(e?.message||e)}   // erledigt erst, wenn gesendet
      await chrome.storage.local.set({busy:{what:why==='Knopf'?'Abruf':'Automatik',t0,pages}});
      if(r.stop){stop=r.stop;break}
      break;                                                          // ein Abschnitt je Lauf
    }
    const secs=Math.round((Date.now()-t0)/1000),upd={tempo:T,brk:brk.slice(-200),alast:{t:Date.now(),why,pages,p1:cnt[1],p2:cnt[2],p3:cnt[3],routes,secs,sent:!serr,serr,stop:stop?.message||'',rate:+T.rate.toFixed(3)}};
    if(stop){const n=Math.min(c.pauseN,PAUSE_MIN.length-1);upd.pause=Date.now()+PAUSE_MIN[n]*6e4;upd.pauseWhy=stop.message;upd.pauseN=c.pauseN+1;
      chrome.alarms.create('resume',{when:upd.pause+30000})}
    else if(serr){const n=Math.min(c.pauseN,2);upd.pause=Date.now()+[30,60,120][n]*6e4;upd.pauseWhy='Senden ging nicht: '+serr;upd.pauseN=c.pauseN+1;
      chrome.alarms.create('resume',{when:upd.pause+30000})}
    else if(more){upd.pause=0;upd.pauseWhy='';upd.pauseN=0;chrome.alarms.create('resume',{when:Date.now()+30000})}
    else if(pages){upd.pause=0;upd.pauseWhy='';upd.pauseN=0}
    upd.idle=!stop&&!serr&&!more?Date.now():0;awake(!upd.idle);
    await chrome.storage.local.set(upd);
    const bn=brk.length-nb;
    await log(`${serr?'✗':stop?'⏸':'✓'} ${pages} Google-Seiten in ${Math.max(1,Math.round(secs/60))} Min. · Tempo jetzt ${Math.round(T.rate*60)}/Min.${bn?` · ${bn}× gebremst`:''} (1 Direkt: ${cnt[1]} · 2 Zwischenstopps/Multistopp: ${cnt[2]} · 3 Rest: ${cnt[3]})`
      +(serr?` · Senden ging nicht: ${serr}`:'')+(stop?` · Google bremst – geht um ${hhmm(upd.pause)} von selbst weiter`
        :more?' · geht gleich weiter':pages?' · alles Fällige geholt':' · alles aktuell'));
    return {ok:!serr&&!stop,n:pages,routes,err:serr||stop?.message||''};
  }finally{clearInterval(ka);running=false;await chrome.storage.local.remove('busy')}
}

// Aufträge von der Radar-Seite (z. B. „Live bei Google prüfen“): direkt, mit Fortschritt; Nonstop-Funde gehen auch an den Radar
async function runDirect(jobs,src){
  const radarTab=src?.tabId;
  const pre=running;if(pre){preempt=true;for(let w=0;w<40&&running;w++)await sleep(500)}   // Automatik hält nach der laufenden Seite an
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
  finally{clearInterval(ka);running=false;
    if(pre||wantResume){wantResume=false;const {pause=0}=await chrome.storage.local.get('pause');chrome.alarms.create('resume',{when:Math.max(Date.now(),pause)+30000})}}   // Automatik danach fortsetzen
}
