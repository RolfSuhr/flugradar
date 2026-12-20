// Brücke Google-Flights-Seite → Erweiterung. In Tabs, die der Radar geöffnet hat: Kalender öffnen und zwei Monate weiterblättern.
window.addEventListener('message',e=>{const d=e.data;if(e.source!==window||!d||d.__fr!==1)return;
  chrome.runtime.sendMessage({type:'cap',m:d.m,url:d.url,body:d.body,text:d.text,href:d.href}).catch(()=>{})});
chrome.runtime.sendMessage({type:'hello'}).then(r=>{if(r&&r.auto)auto()}).catch(()=>{});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function find(fn,ms=20000){const t=Date.now();while(Date.now()-t<ms){const x=fn();if(x)return x;await wait(400)}return null}
async function auto(){
  const lbl=el=>`${el.getAttribute('aria-label')||''} ${el.getAttribute('placeholder')||''}`;
  const inp=await find(()=>[...document.querySelectorAll('input')].find(i=>/Abflug|Hinflug|Departure/i.test(lbl(i))&&i.offsetParent));
  if(!inp)return chrome.runtime.sendMessage({type:'auto',ok:false,why:'Datumsfeld nicht gefunden'});
  await wait(1200);inp.click();
  for(let k=0;k<2;k++){            // weiterblättern lädt die Preise der Folgemonate
    const nx=await find(()=>[...document.querySelectorAll('[role=dialog] button,[role=dialog] [role=button]')].find(b=>/Weiter|Nächste|Next/i.test(b.getAttribute('aria-label')||'')&&b.offsetParent),6000);
    if(!nx)break;await wait(2500);nx.click();
  }
  chrome.runtime.sendMessage({type:'auto',ok:true});
}
