const $=id=>document.getElementById(id), msg=(h,c)=>{$('msg').className=c||'';$('msg').textContent=h};
const tt=t=>new Date(t).toLocaleString('de-DE',{weekday:'short',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
async function load(){
  const s=await chrome.storage.local.get({token:'',repo:'RolfSuhr/flugradar',debug:false,auto:24,pages:300,pause:0,pauseWhy:'',alast:null});
  $('token').value=s.token;$('repo').value=s.repo;$('debug').checked=s.debug;$('auto').value=String(s.auto);$('pages').value=String(s.pages);
  const a=s.alast;
  $('auto_st').textContent=(a?`Letzter Lauf ${tt(a.t)}: ${a.pages} Seiten in ${a.secs} s (1 Direkt: ${a.p1??0} · 2 Zwischenstopps/Multistopp: ${a.p2??0} · 3 Rest: ${a.p3??0}), ${a.routes} Strecken-Tage${a.sent?' an den Radar geschickt':''}${a.err?`, ${a.err} ohne Daten`:''}.`:'Noch kein automatischer Lauf.')
    +(s.pause>Date.now()?` Pause bis ${tt(s.pause)} – ${s.pauseWhy}.`:'');
}
load();
$('save').onclick=async()=>{await chrome.storage.local.set({token:$('token').value.trim(),repo:$('repo').value.trim()||'RolfSuhr/flugradar',
  debug:$('debug').checked,auto:+$('auto').value,pages:+$('pages').value});msg('Gespeichert.','ok')};
$('test').onclick=async()=>{await $('save').onclick();msg('Teste …');
  const r=await chrome.runtime.sendMessage({type:'test'});
  r.ok?msg('Verbindung klappt: GitHub hat die Test-Lieferung angenommen.','ok'):msg('Fehler: '+r.err,'bad')};
$('run').onclick=async()=>{await $('save').onclick();msg('Läuft … (je nach Seitenzahl 1–8 Minuten)');
  const r=await chrome.runtime.sendMessage({type:'autorun'});
  r.ok?msg(r.n?`Fertig: ${r.n} Google-Seiten, ${r.routes} Strecken-Tage an den Radar geschickt.`:'Alles aktuell – nichts zu tun.','ok'):msg('Fehler: '+(r.err||'?'),'bad');load()};
