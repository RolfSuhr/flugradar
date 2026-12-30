const t=ms=>new Date(ms).toLocaleString('de-DE',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
async function show(){
  const s=await chrome.storage.local.get({token:'',log:[],auto:1,pause:0,pauseWhy:'',alast:null,busy:null});
  const B=s.busy&&Date.now()-s.busy.t0<3*36e5?s.busy:null, P=!B&&s.pause>Date.now(), b=document.getElementById('run');   // busy älter als 3 Std. = hängengeblieben
  b.disabled=!!B;b.textContent=B?'Läuft …':'Jetzt alles holen';
  document.getElementById('st').innerHTML=(s.token?'':'<p class="bad">Noch kein Token – bitte in den Einstellungen eintragen.</p>')+
    (B?`<p class="ok"><b>Läuft gerade</b> seit ${t(B.t0)} · ${B.pages} Seiten fertig</p>`:'')+
    (P?`<p><b>Pause bis ${t(s.pause)}</b> (${s.pauseWhy.replace(/</g,'&lt;')}) – geht danach von selbst weiter</p>`:'')+
    (!B&&!P?`<p>Automatik: <b>${s.auto?'an':'aus'}</b>${s.alast?` · zuletzt ${t(s.alast.t)}: ${s.alast.pages} Seiten${s.alast.rate?` · Tempo ${Math.round(s.alast.rate*60)}/Min.`:''}`:''}</p>`:'');
  document.getElementById('log').innerHTML=s.log.map(x=>`<li><span class="k">${t(x.t)}</span> ${x.msg.replace(/</g,'&lt;')}</li>`).join('')||'<li class="k">noch nichts</li>';
}
document.getElementById('run').onclick=async e=>{e.target.disabled=true;e.target.textContent='Läuft …';
  await chrome.runtime.sendMessage({type:'flush'}).catch(()=>{});await chrome.runtime.sendMessage({type:'autorun'}).catch(()=>{});show()};
show();setInterval(show,3000);
