const $=id=>document.getElementById(id), msg=(h,c)=>{$('msg').className=c||'';$('msg').textContent=h};
const tt=t=>new Date(t).toLocaleString('de-DE',{weekday:'short',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
async function load(){
  const s=await chrome.storage.local.get({token:'',repo:'RolfSuhr/flugradar',debug:false,auto:1,pause:0,pauseWhy:'',alast:null});
  $('token').value=s.token;$('repo').value=s.repo;$('debug').checked=s.debug;$('auto').value=s.auto?'1':'0';
  const a=s.alast;
  $('auto_st').textContent=(a?`Letzter Lauf ${tt(a.t)}: ${a.pages} Seiten in ${Math.max(1,Math.round(a.secs/60))} Min. (1 Direkt: ${a.p1??0} · 2 Zwischenstopps/Multistopp: ${a.p2??0} · 3 Rest: ${a.p3??0}).`:'Noch kein Lauf.')
    +(s.pause>Date.now()?` Pause bis ${tt(s.pause)} – ${s.pauseWhy}.`:'');
}
load();
$('save').onclick=async()=>{await chrome.storage.local.set({token:$('token').value.trim(),repo:$('repo').value.trim()||'RolfSuhr/flugradar',debug:$('debug').checked,auto:+$('auto').value});msg('Gespeichert.','ok')};
$('test').onclick=async()=>{await $('save').onclick();msg('Teste …');
  const r=await chrome.runtime.sendMessage({type:'test'});
  r.ok?msg('Verbindung klappt: GitHub hat die Test-Lieferung angenommen.','ok'):msg('Fehler: '+r.err,'bad')};
$('run').onclick=async()=>{await $('save').onclick();await chrome.runtime.sendMessage({type:'autorun'});msg('Läuft im Hintergrund – Fortschritt im Fenster der Erweiterung.','ok')};
