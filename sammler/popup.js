const t=ms=>new Date(ms).toLocaleString('de-DE',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
async function show(){
  const s=await chrome.storage.local.get({token:'',pend:{cal:[],fl:[]},last:null,log:[]});
  const n=s.pend.cal.reduce((a,x)=>a+x.days.length,0)+s.pend.fl.length;
  document.getElementById('st').innerHTML=(s.token?'':'<p class="bad">Noch kein Token – bitte in den Einstellungen eintragen.</p>')+
    `<p>Wartet auf Versand: <b>${n}</b> Tage${s.last?` · Zuletzt ${t(s.last.t)}: ${s.last.ok?'<span class="ok">gesendet</span>':`<span class="bad">${s.last.err}</span>`}`:''}</p>`;
  document.getElementById('log').innerHTML=s.log.map(x=>`<li><span class="k">${t(x.t)}</span> ${x.msg.replace(/</g,'&lt;')}</li>`).join('')||'<li class="k">noch nichts</li>';
}
document.getElementById('send').onclick=async()=>{await chrome.runtime.sendMessage({type:'flush'});show()};
show();
