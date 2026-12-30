const t=ms=>new Date(ms).toLocaleString('de-DE',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
async function show(){
  const s=await chrome.storage.local.get({token:'',pend:{cal:[],fl:[]},last:null,log:[],auto:24,pause:0,pauseWhy:'',alast:null,busy:null,catchup:null});
  // läuft gerade etwas? (älter als 2 Std. = hängengeblieben)
  const B=s.busy&&Date.now()-s.busy.t0<2*36e5?s.busy:null;
  for(const id of ['catch','run']){const b=document.getElementById(id);b.disabled=!!B;if(B)b.textContent='Läuft …';else b.textContent=id==='catch'?'Alles nachholen':'Jetzt aktualisieren'}
  const n=s.pend.cal.reduce((a,x)=>a+x.days.length,0)+s.pend.fl.length, a=s.alast;
  const CW=!B&&s.catchup?.active;   // Nachholen wartet (Pause) und macht danach von selbst weiter
  if(CW){const b=document.getElementById('catch');b.disabled=true;b.textContent='Nachholen wartet …'}
  document.getElementById('st').innerHTML=(B?`<p class="ok"><b>Läuft gerade: ${B.what}</b> seit ${t(B.t0)} · bisher ${B.pages} Seiten fertig</p>`:'')+
    (CW?`<p><b>Nachholen pausiert</b>${s.pause>Date.now()?` bis ${t(s.pause)}`:''} – geht danach von selbst weiter. <a href="#" id="cstop">Beenden</a></p>`:'')+(s.token?'':'<p class="bad">Noch kein Token – bitte in den Einstellungen eintragen.</p>')+
    `<p>Automatik: <b>${s.auto>=24?'1× täglich':s.auto>0?`alle ${s.auto} Std.`:'aus'}</b>${a?` · zuletzt ${t(a.t)}: ${a.pages} Seiten`:''}`+
    (s.pause>Date.now()?`<br><span class="bad">Pause bis ${t(s.pause)}: ${s.pauseWhy.replace(/</g,'&lt;')}</span>`:'')+
    (n?`<br>Wartet auf Versand: <b>${n}</b> Tage`:'')+`</p>`;
  document.getElementById('log').innerHTML=s.log.map(x=>`<li><span class="k">${t(x.t)}</span> ${x.msg.replace(/</g,'&lt;')}</li>`).join('')||'<li class="k">noch nichts</li>';
}
document.getElementById('run').onclick=async e=>{e.target.disabled=true;e.target.textContent='Läuft …';
  await chrome.runtime.sendMessage({type:'flush'}).catch(()=>{});
  const r=await chrome.runtime.sendMessage({type:'autorun'}).catch(x=>({ok:false,err:String(x)}));
  e.target.disabled=false;e.target.textContent='Jetzt aktualisieren';if(!r?.ok&&r?.err)alert(r.err);show()};
document.addEventListener('click',async e=>{if(e.target.id==='cstop'){e.preventDefault();await chrome.runtime.sendMessage({type:'catchstop'});show()}});
document.getElementById('catch').onclick=async e=>{e.target.disabled=true;e.target.textContent='Läuft …';
  await chrome.runtime.sendMessage({type:'catchup'}).catch(()=>{});show()};
show();setInterval(show,3000);
