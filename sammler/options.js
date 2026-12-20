const $=id=>document.getElementById(id), msg=(h,c)=>{$('msg').className=c||'';$('msg').textContent=h};
chrome.storage.local.get({token:'',repo:'RolfSuhr/flugradar',debug:false}).then(s=>{$('token').value=s.token;$('repo').value=s.repo;$('debug').checked=s.debug});
$('save').onclick=async()=>{await chrome.storage.local.set({token:$('token').value.trim(),repo:$('repo').value.trim()||'RolfSuhr/flugradar',debug:$('debug').checked});msg('Gespeichert.','ok')};
$('test').onclick=async()=>{await $('save').onclick();msg('Teste …');
  const r=await chrome.runtime.sendMessage({type:'test'});
  r.ok?msg('Verbindung klappt: GitHub hat die Test-Lieferung angenommen.','ok'):msg('Fehler: '+r.err,'bad')};
