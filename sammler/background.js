// Sammelt erkannte Preise, schickt sie gebündelt an den Radar (GitHub workflow_dispatch → inbox.yml).
// Ab 1.1: lädt Google-Suchseiten selbst (direct.js) – ohne Tabs, auch automatisch alle paar Stunden.
importScripts('parse.js','direct.js');
// Unerwartete Fehler im Fenster der Erweiterung anzeigen (statt still zu hängen)
self.addEventListener('unhandledrejection',e=>log(`Fehler: ${e.reason?.message||e.reason}`));
self.addEventListener('error',e=>log(`Fehler: ${e.message}`));

const EMPTY={cal:[],fl:[],dbg:[]};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let lock=Promise.resolve(), running=false, timer=null, creating=null, jobRes=null;
const waiter={}, tabDays={};
const locked=fn=>(lock=lock.then(fn,fn));           // Ablage nacheinander ändern (keine verlorenen Funde)
const cfg=()=>chrome.storage.local.get({token:'',repo:'RolfSuhr/flugradar',debug:false});

async function log(msg){await locked(async()=>{const {log:l=[]}=await chrome.storage.local.get('log');
  l.unshift({t:Date.now(),msg});await chrome.storage.local.set({log:l.slice(0,15)})})}

// Nur, was der Radar annimmt: einfach, 1 Person, Euro, Kalender nonstop
function why(x,cal){
  if(x.trip!==2)return 'keine einfache Strecke';
  if(JSON.stringify(x.pax)!=='[1,0,0,0]')return 'nicht 1 Erwachsener';
  if(x.cur!=='EUR')return `Währung ${x.cur||'?'}`;
  if(cal&&x.stops!==1)return 'Filter nicht „Nonstop“';
  return '';
}
const desc=r=>[...r.cal.map(c=>`Kalender ${c.o}→${c.d} ${c.days.length} Tage`),...r.fl.map(f=>`Flüge ${f.f[0]?.[0]}→${f.f[0]?.[1]} ${f.day.slice(8)}.${f.day.slice(5,7)}. (${f.f.length})`)].join(', ');

async function onCap(c,tabId){
  const r=analyse(c),bad=[];
  const calx=r.cal.filter(x=>!why(x,false)&&x.stops!==1);          // Kalender inkl. Umstieg: nur für die Anzeige
  const it=why(r.ctx,false)?[]:r.it.filter(t=>!t.cur||t.cur==='EUR');
  r.cal=r.cal.filter(x=>{if(calx.includes(x))return false;const w=why(x,true);if(w)bad.push(w);return !w});
  r.fl=r.fl.filter(x=>{const w=why(x,false);if(w)bad.push(w);return !w});
  const n=r.cal.reduce((s,x)=>s+x.days.length,0)+r.fl.length, {debug}=await cfg();
  await locked(async()=>{const {pend:P=structuredClone(EMPTY)}=await chrome.storage.local.get('pend');
    P.cal.push(...r.cal);P.fl.push(...r.fl);
    if((!n&&!bad.length&&!it.length&&!calx.length||debug)&&P.dbg.length<3)P.dbg.push({m:c.m,url:c.url,href:c.href,body:(c.body||'').slice(0,20000),text:(c.text||'').slice(0,25000)});
    await chrome.storage.local.set({pend:P})});
  await log(n?desc(r):it.length?`Flüge: ${it.length} Verbindungen (inkl. Umstieg, nur für die Radar-Seite)`:calx.length?`Kalender inkl. Umstieg: ${calx[0].days.length} Tage (nur für die Radar-Seite)`
    :bad.length?`${c.m}: übersprungen (${[...new Set(bad)].join(', ')})`:`${c.m}: nichts erkannt (Rohdaten zur Prüfung mitgeschickt)`);
  if(tabId!=null&&jobRes&&(await jobTabs()).includes(tabId)){   // Ergebnis geht auch direkt an die Radar-Seite
    jobRes.cal.push(...r.cal);jobRes.fl.push(...r.fl);jobRes.calx.push(...calx);
    for(const t of it){const k=t.fn.join('|')+t.dep+t.day;if(!jobRes.k.has(k)){jobRes.k.add(k);jobRes.it.push(t)}}}
  if(tabId!=null){tabDays[tabId]=(tabDays[tabId]||0)+r.cal.reduce((s,x)=>s+x.days.length,0);if((r.cal.length||calx.length)&&waiter[tabId])waiter[tabId](true)}
  if(!running)schedule();
}

function schedule(){clearTimeout(timer);timer=setTimeout(()=>flush(),10000);chrome.alarms.create('flush',{delayInMinutes:0.5})}
chrome.alarms.onAlarm.addListener(a=>{if(a.name==='flush'&&!running)flush();if(a.name==='auto')runAuto('Zeitplan').catch(e=>log(`Automatik: ${e?.message||e}`));
  if(a.name==='catchup')runCatchup().catch(e=>log(`Nachholen: ${e?.message||e}`))});
// Nachholen nach Chrome-Neustart fortsetzen (falls es noch nicht fertig war)
async function resumeCatchup(){const {catchup,pause=0}=await chrome.storage.local.get(['catchup','pause']);
  if(catchup?.active)chrome.alarms.create('catchup',{when:Math.max(Date.now()+120000,pause+60000)})}
chrome.runtime.onInstalled.addListener(()=>{planAuto(true);resumeCatchup()});
chrome.runtime.onStartup.addListener(()=>{planAuto(true);resumeCatchup()});
chrome.storage.onChanged.addListener((c,area)=>{if(area==='local'&&c.auto)planAuto(false)});

async function gz64(s){
  const cs=new CompressionStream('gzip'),w=cs.writable.getWriter();w.write(new TextEncoder().encode(s));w.close();
  const u=new Uint8Array(await new Response(cs.readable).arrayBuffer());let bin='';
  for(let i=0;i<u.length;i+=0x8000)bin+=String.fromCharCode(...u.subarray(i,i+0x8000));
  return btoa(bin);
}

async function dispatch(obj){
  const {token,repo}=await cfg();
  if(!token)throw new Error('Kein Token eingetragen – Einstellungen öffnen');
  let p=await gz64(JSON.stringify(obj));
  if(p.length>60000&&obj.dbg?.length){obj={...obj,dbg:[]};p=await gz64(JSON.stringify(obj))}
  if(p.length>60000)throw new Error('Lieferung zu groß');
  const r=await fetch(`https://api.github.com/repos/${repo}/actions/workflows/inbox.yml/dispatches`,{method:'POST',
    headers:{Authorization:`Bearer ${token}`,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','Content-Type':'application/json'},
    body:JSON.stringify({ref:'main',inputs:{p}})});
  if(r.status!==204){let m='';try{m=(await r.json()).message||''}catch(e){}
    throw new Error(r.status===401?'Token ungültig oder abgelaufen':r.status===403||r.status===404?`Token darf das nicht (GitHub ${r.status}) – Rechte „Actions: Read and write“ für ${repo} nötig`:`GitHub ${r.status} ${m}`)}
}

async function flush(){
  clearTimeout(timer);
  return locked(async()=>{
    const {pend:P=structuredClone(EMPTY)}=await chrome.storage.local.get('pend');
    if(!P.cal.length&&!P.fl.length&&!P.dbg.length)return {ok:true,sent:0};
    const days=P.cal.reduce((s,x)=>s+x.days.length,0),fl=P.fl.length;
    try{await dispatch({v:1,at:new Date().toISOString(),cal:P.cal,fl:P.fl,dbg:P.dbg});
      await chrome.storage.local.set({pend:structuredClone(EMPTY),last:{t:Date.now(),ok:true,days,fl}});
      const {log:l=[]}=await chrome.storage.local.get('log');
      l.unshift({t:Date.now(),msg:`✓ An den Radar geschickt: ${days} Kalendertage, ${fl} Tage mit Flügen – in ein paar Minuten sichtbar`});
      await chrome.storage.local.set({log:l.slice(0,15)});
      return {ok:true,sent:days+fl};
    }catch(e){const err=String(e.message||e);
      await chrome.storage.local.set({last:{t:Date.now(),ok:false,err}});
      const {log:l=[]}=await chrome.storage.local.get('log');l.unshift({t:Date.now(),msg:`✗ Senden fehlgeschlagen: ${err}`});
      await chrome.storage.local.set({log:l.slice(0,15)});
      return {ok:false,err}}
  });
}

// Aufträge vom Radar: Google-Flights-Seiten nacheinander im Hintergrund öffnen, Kalender mitlesen, Tab schließen
const jobTabs=async()=>(await chrome.storage.session.get({jt:[]})).jt;
const setJob=async(id,on)=>{const jt=(await jobTabs()).filter(x=>x!==id);if(on)jt.push(id);await chrome.storage.session.set({jt})};
const progress=(tab,m)=>tab!=null&&chrome.tabs.sendMessage(tab,{type:'progress',...m}).catch(()=>{});

// Chrome lehnt Tab-Änderungen kurz ab, solange jemand einen Tab anfasst oder zieht („Tabs cannot be edited right now“) → kurz warten, nochmal
const busy=e=>/cannot be edited|dragging/i.test(String(e?.message||e));
async function tabCall(fn,tries=12){for(let k=0;;k++){try{return await fn()}catch(e){if(!busy(e)||k>=tries)throw e;await sleep(500)}}}
// Tab im Fenster der Radar-Seite öffnen (gleich daneben); sonst im Hintergrund, sonst irgendwo. Hängt Chrome: nach 15 s abbrechen
async function openTab(url,src){
  const at=src?.windowId!=null?{windowId:src.windowId,index:(src.index??0)+1}:{};
  let last;
  for(const o of [{url,active:true,...at},{url,active:false,...at},{url,active:true}]){
    try{return await tabCall(()=>Promise.race([chrome.tabs.create(o),sleep(15000).then(()=>{throw new Error('Chrome hat den Google-Tab nicht geöffnet')})]))}
    catch(e){last=e;log(`Tab öffnen ging nicht (${e?.message||e})`)}}
  throw new Error(busy(last)?'Chrome lässt gerade keinen neuen Tab zu – bitte gleich noch einmal tippen':String(last?.message||last));
}
async function runJobs(jobs,src){
  if(jobs.length&&jobs.every(j=>Array.isArray(j?.o)))return runDirect(jobs,src);   // ab 1.1: ohne Tab
  const radarTab=src?.tabId;
  if(running)return progress(radarTab,{done:true,ok:false,err:'Es läuft schon eine Aktualisierung'});
  running=true;jobRes={cal:[],fl:[],calx:[],it:[],k:new Set()};let got=0;const ka=setInterval(()=>chrome.runtime.getPlatformInfo(),20000);   // Hintergrund wach halten
  try{
    jobs=jobs.filter(j=>typeof j?.url==='string'&&/^https:\/\/www\.google\.com\/travel\/flights\?tfs=[\w-]+&/.test(j.url));
    for(const [i,j] of jobs.entries()){
      progress(radarTab,{i,n:jobs.length,label:j.label||''});
      // sichtbar öffnen: im Hintergrund zeichnet Chrome die Seite nicht fertig (Kalender bliebe zu)
      creating=openTab(j.url,src).then(async t=>{await setJob(t.id,true);tabDays[t.id]=0;return t});
      const tab=await creating.finally(()=>{creating=null});
      let first=null;const ok=await new Promise(res=>{const to=setTimeout(()=>res(false),40000);waiter[tab.id]=v=>{if(first)return;first=1;clearTimeout(to);res(v)}});
      if(ok)await sleep(10000);                       // Folgemonate (Weiterblättern) abwarten
      delete waiter[tab.id];await setJob(tab.id,false);
      try{await tabCall(()=>chrome.tabs.remove(tab.id))}catch(e){}
      if(radarTab!=null)tabCall(()=>chrome.tabs.update(radarTab,{active:true})).catch(()=>{});
      got+=tabDays[tab.id]||0;delete tabDays[tab.id];
      progress(radarTab,{i:i+1,n:jobs.length,label:j.label||'',days:got});
      await sleep(1500);
    }
  }catch(e){const err=String(e?.message||e);await log(`✗ Aktualisierung abgebrochen: ${err}`);
    clearInterval(ka);running=false;jobRes=null;return progress(radarTab,{done:true,ok:false,err})}
  finally{clearInterval(ka);running=false}
  const f=await flush(),res={cal:jobRes.cal.slice(0,30),fl:jobRes.fl.slice(0,40),calx:jobRes.calx.slice(0,30),it:jobRes.it.slice(0,400)};jobRes=null;
  progress(radarTab,{done:true,days:got,ok:f.ok,err:f.err,res});
}

chrome.runtime.onMessage.addListener((m,s,reply)=>{
  const tab=s.tab?.id;
  if(m.type==='hello'){(async()=>{if(creating)await creating.catch(()=>{});reply({auto:(await jobTabs()).includes(tab)})})();return true}
  if(m.type==='cap'){onCap(m,tab).then(()=>reply({ok:1}));return true}
  if(m.type==='auto'){if(!m.ok&&waiter[tab])waiter[tab](false);if(!m.ok)log(`Kalender nicht geöffnet: ${m.why||'?'}`);return}
  if(m.type==='jobs'){runJobs(m.jobs||[],{tabId:tab,windowId:s.tab?.windowId,index:s.tab?.index});reply({ok:1});return}
  if(m.type==='flush'){flush().then(reply);return true}
  if(m.type==='catchup'){if(running){log('Läuft schon – ein zweiter Klick startet nichts Neues');reply({started:false});return}
    runCatchup().catch(e=>log(`Nachholen: ${e?.message||e}`));reply({started:true});return}
  if(m.type==='catchstop'){chrome.alarms.clear('catchup');chrome.storage.local.set({catchup:{active:false,t:Date.now()}}).then(()=>log('Nachholen beendet (von Hand)'));reply({ok:1});return}
  if(m.type==='autorun'){runAuto('Knopf').then(r=>reply(r||{ok:true}),e=>reply({ok:false,err:String(e?.message||e)}));return true}
  if(m.type==='test'){dispatch({v:1,test:1,at:new Date().toISOString()}).then(()=>reply({ok:true}),e=>reply({ok:false,err:String(e.message||e)}));return true}
});
