// Google-Flights-Antworten auswerten (Format wie in der fli-Bibliothek dokumentiert)
// Antwort: ")]}'" + Blöcke [["wrb.fr", null|rpc, "<JSON als Text>"], …], dazwischen Längenzeilen

function wrbChunks(text){
  const out=[];if(typeof text!=='string')return out;
  for(let p of text.replace(/^\)\]\}'/,'').split(/\n\d+\r?\n(?=\[)/)){
    const i=p.indexOf('[');if(i<0)continue;p=p.slice(i).trim();
    let j;try{j=JSON.parse(p)}catch(e){continue}
    for(const r of Array.isArray(j)?j:[])
      if(Array.isArray(r)&&r[0]==='wrb.fr'&&typeof r[2]==='string'){try{out.push(JSON.parse(r[2]))}catch(e){}}
  }
  return out;
}

// Protobuf lesen (für Preis-Token und tfs-URL)
function pbFields(u){
  const f=[];let o=0;
  const vi=()=>{let v=0,s=0;for(;;){if(o>=u.length)throw new Error('Ende');const c=u[o++];v+=(c&127)*2**s;if(!(c&128))return v;s+=7}};
  while(o<u.length){const t=vi(),n=Math.floor(t/8),w=t&7;
    if(w===0)f.push([n,0,vi()]);else if(w===2){const L=vi();f.push([n,2,u.subarray(o,o+L)]);o+=L}
    else if(w===1)o+=8;else if(w===5)o+=4;else throw new Error('Typ')}
  return f;
}
function b64u(s){const b=s.replace(/-/g,'+').replace(/_/g,'/');const bin=atob(b+'='.repeat((4-b.length%4)%4));return Uint8Array.from(bin,c=>c.charCodeAt(0))}
const txt=u=>new TextDecoder().decode(u);

// Währung aus Googles Preis-Token (Feld 3 → Feld 3)
function tokCur(tok){
  try{for(const [n,w,v] of pbFields(b64u(tok)))if(n===3&&w===2)for(const [m,w2,v2] of pbFields(v))if(m===3&&w2===2)return txt(v2).toUpperCase()}catch(e){}
  return '';
}

// Suchanfrage aus dem POST-Body (f.req) → {trip, pax, stops, o, d}
function reqInfo(body){
  try{
    const fr=new URLSearchParams(String(body||'')).get('f.req');if(!fr)return null;
    const inner=JSON.parse(JSON.parse(fr)[1]);let F=null;
    (function walk(x,k){if(F||!Array.isArray(x)||k>6)return;
      if([1,2,3].includes(x[2])&&Array.isArray(x[6])&&x[6].length===4&&Array.isArray(x[13])){F=x;return}
      for(const y of x)walk(y,k+1)})(inner,0);
    if(!F)return null;
    const seg=F[13][0]||[];
    const codes=a=>{const o=[];(function w(x){if(typeof x==='string'&&/^[A-Z]{3}$/.test(x))o.push(x);else if(Array.isArray(x))x.forEach(w)})(a);return [...new Set(o)]};
    return {trip:F[2],pax:F[6],stops:typeof seg[3]==='number'?seg[3]:null,o:codes(seg[0]),d:codes(seg[1])};
  }catch(e){return null}
}

// Ersatz: Suche aus der Seiten-URL (tfs-Protobuf; Feld 5 = max. Stopps, 0 = nonstop)
function tfsInfo(href){
  try{
    const t=new URL(href).searchParams.get('tfs');if(!t)return null;
    const top=pbFields(b64u(t)),segs=top.filter(x=>x[0]===3&&x[1]===2);if(!segs.length)return null;
    const sf=pbFields(segs[0][2]),ap=n=>sf.filter(x=>x[0]===n&&x[1]===2).map(x=>{const c=pbFields(x[2]).find(y=>y[0]===2&&y[1]===2);return c?txt(c[2]):''}).filter(c=>/^[A-Z]{3}$/.test(c));
    const ms=sf.find(x=>x[0]===5&&x[1]===0),trip=top.find(x=>x[0]===19&&x[1]===0);
    const pax=[0,0,0,0];for(const x of top)if(x[0]===8&&x[1]===0)pax[x[2]===1?0:x[2]===2?1:x[2]===4?2:3]++;
    return {trip:trip?trip[2]:1,pax,stops:ms?ms[2]+1:0,o:ap(13),d:ap(14)};
  }catch(e){return null}
}

// Preiskalender: Einträge [tag, rückflugtag|null, [[_, preis], token]] → [[tag, preis, token]] (nur einfache Flüge)
function calDays(inner){
  const out=[],seen=new Set();
  (function walk(x,k){if(!Array.isArray(x)||k>14)return;
    if(typeof x[0]==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x[0])&&Array.isArray(x[2])&&Array.isArray(x[2][0])&&typeof x[2][0][1]==='number'){
      if(x[1]==null&&!seen.has(x[0])){seen.add(x[0]);out.push([x[0],x[2][0][1],typeof x[2][1]==='string'?x[2][1]:''])}
      return}
    for(const y of x)walk(y,k+1)})(inner,0);
  return out;
}

// Suchergebnisse: nur Nonstop-Flüge → [von, nach, preis, airline, flugnr, ab, an, dauer, name, tag, token]
function flights(inner){
  const out=[];if(!Array.isArray(inner))return out;
  const hm=t=>Array.isArray(t)?`${String(t[0]||0).padStart(2,'0')}:${String(t[1]||0).padStart(2,'0')}`:'';
  for(const i of [2,3]){const blk=inner[i];if(!Array.isArray(blk)||!Array.isArray(blk[0]))continue;
    for(const row of blk[0]){try{
      const det=row[0],pb=row[1],legs=det[2]||[];if(legs.length!==1)continue;
      const head=pb&&pb[0];const p=Array.isArray(head)&&typeof head[head.length-1]==='number'?head[head.length-1]:null;if(!p)continue;
      const L=legs[0],ai=L[22]||[],dd=L[20];
      const day=Array.isArray(dd)?`${dd[0]}-${String(dd[1]).padStart(2,'0')}-${String(dd[2]).padStart(2,'0')}`:'';
      out.push([L[3],L[6],p,ai[0]||'',`${ai[0]||''}${ai[1]||''}`,hm(L[8]),hm(L[10]),L[11]||det[9]||0,
        Array.isArray(det[1])&&typeof det[1][0]==='string'?det[1][0]:'',day,typeof pb[1]==='string'?pb[1]:'']);
    }catch(e){}}}
  return out;
}

// Googles Preis-Einschätzung samt Verlauf (nur bei Suche mit genau einer Strecke sinnvoll)
function insight(inner){
  try{const x=inner[5];if(!Array.isArray(x)||x.length<=10)return null;
    const num=v=>Array.isArray(v)&&v.length>1&&typeof v[1]==='number'?v[1]:null;
    const pts=Array.isArray(x[10])&&Array.isArray(x[10][0])?x[10][0]:[];
    return {lvl:Number.isInteger(x[0])?x[0]:null,v:[1,2,3,4,5].map(i=>num(x[i])),
      hist:pts.filter(q=>Array.isArray(q)&&typeof q[0]==='number'&&typeof q[1]==='number').slice(0,500).map(q=>[q[0],q[1]])};
  }catch(e){return null}
}

// Alle Verbindungen (auch mit Umstieg) → nur für die Anzeige auf der Radar-Seite, nicht für den Radar
// Zeile: det[2] Teilflüge (L[3]/L[6] Flughäfen, L[8]/L[10] Zeit, L[20]/L[21] Datum, L[22] [Airline, Nr.]),
//        det[1] Airline-Namen, det[9] Gesamtdauer, det[12] selbst umsteigen, det[13] Umstiege [Minuten, …, Stadt]
function trips(inner){
  const out=[];if(!Array.isArray(inner))return out;
  const hm=t=>Array.isArray(t)?`${String(t[0]||0).padStart(2,'0')}:${String(t[1]||0).padStart(2,'0')}`:'';
  const dy=d=>Array.isArray(d)?`${d[0]}-${String(d[1]).padStart(2,'0')}-${String(d[2]).padStart(2,'0')}`:'';
  const gap=(a,b)=>Array.isArray(a)&&Array.isArray(b)?Math.round((Date.UTC(b[0],b[1]-1,b[2])-Date.UTC(a[0],a[1]-1,a[2]))/864e5):0;
  for(const i of [2,3]){const blk=inner[i];if(!Array.isArray(blk)||!Array.isArray(blk[0]))continue;
    for(const row of blk[0]){try{
      const det=row[0],pb=row[1],legs=det[2]||[];if(!legs.length)continue;
      const head=pb&&pb[0];const p=Array.isArray(head)&&typeof head[head.length-1]==='number'?head[head.length-1]:null;if(!p)continue;
      const A=legs[0],Z=legs[legs.length-1],U=Array.isArray(det[13])?det[13]:[];
      // Umstieg: [Flughafen, Minuten, Stadt, anderer Abflughafen, über Nacht]
      const lay=legs.slice(0,-1).map((L,k)=>{const N=legs[k+1],e=Array.isArray(U[k])?U[k]:[];
        return [L[6],typeof e[0]==='number'?e[0]:0,typeof e[5]==='string'?e[5]:'',N[3]!==L[6]?N[3]:'',gap(L[21],N[20])>0]});
      out.push({o:A[3],d:Z[6],day:dy(A[20]),p,dep:hm(A[8]),arr:hm(Z[10]),ad:gap(A[20],Z[21]),
        dur:typeof det[9]==='number'?det[9]:legs.reduce((s,L)=>s+(L[11]||0),0)+lay.reduce((s,x)=>s+x[1],0),
        st:legs.length-1,lay,al:[...new Set(legs.map(L=>(L[22]||[])[0]).filter(Boolean))],
        fn:legs.map(L=>{const a=L[22]||[];return `${a[0]||''}${a[1]||''}`}),
        an:Array.isArray(det[1])?det[1].filter(x=>typeof x==='string').join(', '):'',self:det[12]===true,best:i===2,
        cur:typeof pb[1]==='string'?tokCur(pb[1]):''});
    }catch(e){}}}
  return out;
}

// Eine mitgelesene Antwort → {cal:[…], fl:[…], it:[…]}; cal/fl im Lieferformat des Radars, it nur für die Seite
function analyse(cap){
  const info=reqInfo(cap.body)||tfsInfo(cap.href)||{};
  const urlCur=(()=>{try{return (new URL(cap.href).searchParams.get('curr')||'').toUpperCase()}catch(e){return ''}})();
  const res={cal:[],fl:[],it:[],ctx:{trip:info.trip,pax:info.pax,stops:info.stops,cur:urlCur}};
  const chunks=wrbChunks(cap.text);
  for(const inner of chunks){
    if(/Calendar/.test(cap.m)){
      const days=calDays(inner);
      if(days.length&&info.o?.length===1&&info.d?.length===1)
        res.cal.push({o:info.o[0],d:info.d[0],stops:info.stops,trip:info.trip,pax:info.pax,cur:tokCur(days[0][2])||urlCur,days:days.map(x=>[x[0],x[1]])});
    }else if(info.stops===1){       // Nonstop-Suche: Flüge gehen an den Radar (Blöcke je Tag zusammenführen)
      const one=info.o?.length===1&&info.d?.length===1,ins=one?insight(inner):null;
      for(const x of flights(inner)){
        let e=res.fl.find(y=>y.day===x[9]);
        if(!e)res.fl.push(e={day:x[9],trip:info.trip,pax:info.pax,cur:tokCur(x[10])||urlCur,f:[],ins:null,_k:new Set()});
        const k=x[4]+x[5];if(!e._k.has(k)){e._k.add(k);e.f.push(x.slice(0,9))}
        if(ins&&!e.ins)e.ins={o:info.o[0],d:info.d[0],...ins};
      }
    }
  }
  // Alle Verbindungen: der letzte Block ist der vollständigste (Googles endgültige Reihenfolge) → von hinten einsammeln
  if(!/Calendar/.test(cap.m)){const seen=new Set();
    for(const inner of chunks.slice().reverse())for(const t of trips(inner)){const k=t.fn.join('|')+t.dep+t.day;if(seen.has(k))continue;seen.add(k);t.cur=t.cur||urlCur;res.it.push(t)}}
  for(const e of res.fl)delete e._k;
  if(new Set(res.fl.map(e=>e.day)).size>1)for(const e of res.fl)e.ins=null;   // Einschätzung nur bei genau einem Tag eindeutig
  return res;
}

if(typeof module!=='undefined')module.exports={wrbChunks,tokCur,reqInfo,tfsInfo,calDays,flights,trips,insight,analyse,pbFields,b64u};
