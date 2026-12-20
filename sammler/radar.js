// Auf der Radar-Seite: Erweiterung anmelden und Aufträge („Mit Google aktualisieren“) weiterreichen
const mark=()=>document.documentElement&&(document.documentElement.dataset.sammler='1');
if(!mark())document.addEventListener('readystatechange',mark,{once:true});
window.addEventListener('message',e=>{const d=e.data;if(e.source!==window||!d||d.__frj!==1)return;
  chrome.runtime.sendMessage({type:'jobs',jobs:(d.jobs||[]).slice(0,12)}).catch(()=>{})});
chrome.runtime.onMessage.addListener(m=>{if(m&&m.type==='progress')window.postMessage({__frp:1,...m},location.origin)});
