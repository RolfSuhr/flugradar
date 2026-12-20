// Liest mit, was Google Flights ohnehin lädt (Preiskalender + Suchergebnisse). Keine eigenen Anfragen.
(()=>{
  if(window.__frHook)return;window.__frHook=1;
  const RX=/FlightsFrontendService\/(GetShoppingResults|GetCalendarPicker|GetCalendarGraph)\b/;
  const body=b=>typeof b==='string'?b:b instanceof URLSearchParams?b.toString():'';
  const send=(m,url,b,text)=>{try{window.postMessage({__fr:1,m,url:String(url).slice(0,400),body:body(b).slice(0,40000),
    text:String(text).slice(0,4e6),href:location.href},location.origin)}catch(e){}};
  const X=XMLHttpRequest.prototype,O=X.open,S=X.send;
  X.open=function(m,u){this.__fru=String(u);return O.apply(this,arguments)};
  X.send=function(b){const k=(this.__fru||'').match(RX);
    if(k)this.addEventListener('load',()=>{try{if(this.status===200&&(!this.responseType||this.responseType==='text'))send(k[1],this.__fru,b,this.responseText)}catch(e){}});
    return S.apply(this,arguments)};
  const F=window.fetch;
  window.fetch=function(i,o){const u=typeof i==='string'?i:(i&&i.url)||'',k=u.match(RX),p=F.apply(this,arguments);
    if(k)p.then(r=>{if(r.ok)r.clone().text().then(t=>send(k[1],u,o&&o.body,t)).catch(()=>{})}).catch(()=>{});
    return p};
})();
