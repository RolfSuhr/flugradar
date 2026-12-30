// Auf der Radar-Seite: Erweiterung anmelden (mit Version) und Aufträge („Live bei Google prüfen“) weiterreichen
const V=chrome.runtime.getManifest().version;
const mark=()=>{const h=document.documentElement;if(!h)return false;h.dataset.sammler='1';h.dataset.sammlerV=V;return true};
if(!mark())document.addEventListener('readystatechange',mark,{once:true});
const back=m=>window.postMessage({__frp:1,...m},location.origin);
function onPage(e){const d=e.data;if(e.source!==window||!d||d.__frj!==1)return;
  // Nach einem Update der Erweiterung ist dieses Skript verwaist → Seite muss einmal neu geladen werden
  if(!chrome.runtime?.id){window.removeEventListener('message',onPage);return back({done:true,ok:false,stale:true,err:'Die Erweiterung wurde aktualisiert – bitte diese Seite einmal neu laden (F5).'})}
  try{chrome.runtime.sendMessage({type:'jobs',jobs:(d.jobs||[]).slice(0,150)}).then(()=>back({ack:true}),e=>back({done:true,ok:false,err:String(e?.message||e)}))}
  catch(e){back({done:true,ok:false,stale:true,err:'Die Erweiterung wurde aktualisiert – bitte diese Seite einmal neu laden (F5).'})}}
window.addEventListener('message',onPage);
chrome.runtime.onMessage.addListener(m=>{if(m&&m.type==='progress')back(m)});
