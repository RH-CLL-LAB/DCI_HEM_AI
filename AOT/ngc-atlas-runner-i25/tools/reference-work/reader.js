'use strict';
const byId=id=>document.getElementById(id);
const system=byId('system'),mode=byId('mode'),q=byId('query'),date=byId('date');
const statusLine=byId('status'),output=byId('output'),more=byId('more');
const lab=()=>system.value==='IFCC-NPU';
const pending=new Map(),cache=new Map();
let generation=0, results=[],shown=0;

function bucket(code){
  let x=0;
  for(const c of code)x=(x*31+c.codePointAt(0))%64;
  return x;
}
function load(id){
  if(cache.has(id))return cache.get(id);
  const digest=sections[id];
  if(!digest)throw Error('Missing partition');
  const promise=new Promise((resolve,reject)=>{
    const s=document.createElement('script');
    s.src='data/'+id+'.js';
    s.onerror=()=>{pending.delete(id);reject(Error('Missing data'))};
    s.onload=()=>{if(pending.delete(id))reject(Error('Invalid data section'))};
    pending.set(id,{resolve,reject,digest});
    document.head.append(s);
  });
  cache.set(id,promise);
  return promise;
}
async function receive(id,rows){
  const task=pending.get(id);
  if(!task)return;
  pending.delete(id);
  try{
    const bits=new TextEncoder().encode(JSON.stringify(rows));
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bits)),
                         v=>v.toString(16).padStart(2,'0')).join('');
    if(hash!==task.digest)throw Error('Changed partition');
    task.resolve(rows);
  }catch(e){task.reject(e)}
}
function clear(){
  generation++;results=[];shown=0;output.replaceChildren();more.hidden=true;
  statusLine.textContent='';
}
function configure(){
  clear();
  const exact=mode.value==='exact';
  byId('datebox').hidden=lab();
  byId('prompt').textContent=exact?'Full code, including prefix':'Words in a published definition';
  q.placeholder=exact?(lab()?'NPU03899':'F01051'):(lab()?'ferritin':'fibrose');
  byId('explain').textContent=(exact?'Codes are case-sensitive. ':'Search reads all local sections of this classification. Results are suggestions only. ')+
    (lab()?'The English file covers a single snapshot.':'Leave the date empty to inspect every period. No version is selected automatically.');
}
function add(parent,tag,value,cls){
  const node=document.createElement(tag);node.textContent=value;
  if(cls)node.className=cls;
  parent.append(node);return node;
}
function show(){
  for(const r of results.slice(shown,shown+12)){
    const [row,code,start,end,label,full,axis,unit,context,disposition,reason,notice]=r;
    const card=add(output,'article','',disposition);
    const head=add(card,'h2','');add(head,'code',code);
    add(head,'span',lab()?'IFCC · English':'patoSnoMed · Danish','tag');
    if(!lab())add(card,'p',start+' through '+end+' · inclusive');
    if(disposition==='hold'){
      add(card,'b','On hold for review');
      add(card,'p',notice||(reason==='definition_changed'?'The published NPU definition changed between snapshots.':'The Danish code text and full text differ.'));
    }else{
      if(notice)add(card,'p',notice,'advisory');
      if(full!==label)add(card,'strong',lab()?'IFCC short definition':'Kodetekst · published short label');
      add(card,'p',label);
      if(full!==label){
        add(card,'strong',lab()?'IFCC full definition':'Fuldtekst · published full label');
        add(card,'p',full);
      }
      add(card,'b',lab()?'System '+axis+'   ·   Unit '+(unit||'unspecified'):'Axis '+axis);
      if(context)add(card,'p','Context required. Do not assign a local meaning from the code alone.');
      if(lab()&&code.length===7)add(card,'p','Four digits in the source. Adding a zero selects a different identifier.');
      if(lab())add(card,'p','Source start '+(start||'unknown')+' · current snapshot only','muted');
    }
    add(card,'div',(lab()?'IFCC retrieved 2027-01-02':'SDS January 2027')+' · source row '+row,'muted');
  }
  shown=Math.min(shown+12,results.length);
  more.hidden=shown===results.length;
}
async function search(){
  clear();
  const epoch=generation, term=q.value, exact=mode.value==='exact',isLab=lab();
  const day=isLab?'':date.value;
  if(!isLab&&!date.validity.valid){statusLine.textContent='Complete the date or clear it.';return}
  if(!term.trim()||(!exact&&term.trim().length<3)){
    statusLine.textContent=exact?'Enter the full code.':'Enter at least three characters.';return;
  }
  if(isLab&&exact&&term==='NPU63013'){
    statusLine.textContent='Retired in LabTerm. The current IFCC file omits this code. No replacement has been substituted.';return;
  }
  const prefix=isLab?'n':'p', words=term.trim().toLowerCase().split(/\s+/);
  statusLine.textContent='Checking local definitions…';
  let matches=[];
  try{
    const ids=exact?[prefix+bucket(term)]:Object.keys(sections).filter(k=>k[0]===prefix);
    for(let i=0;i<ids.length;i+=6){
      const parts=await Promise.all(ids.slice(i,i+6).map(load));
      if(epoch!==generation)return;
      for(const rows of parts)for(const r of rows){
        if(exact?r[1]===term:r[9]==='display'&&words.every(w=>(r[4]+' '+r[5]).toLowerCase().includes(w)))matches.push(r);
      }
    }
  }catch(e){
    if(epoch===generation)statusLine.textContent='A local section failed verification. Reopen a checked copy.';
    return;
  }
  if(!matches.length){statusLine.textContent=exact?'No exact entry in this edition. Check the system, prefix and spelling.':'No matching displayed definitions.';return}
  results=matches.filter(r=>!day||(r[2]<=day&&day<=r[3]));
  if(!results.length){statusLine.textContent='No published interval covers this date. No fallback was applied.';return}
  results.sort((a,b)=>a[1].localeCompare(b[1])||a[2].localeCompare(b[2]));
  statusLine.textContent=results.length+' '+(results.length===1?'entry':'entries')+
    (!exact?' · text search only':(!isLab&&!day?' · history only, choose a date to resolve':' · exact reference'));
  show();
}
for(const s of [mode,system])s.addEventListener('change',()=>{q.value='';date.value='';configure();q.focus()});
for(const el of [date,q]){
  el.addEventListener('input',clear);
  el.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();search()}});
}
byId('find').onclick=search;
more.onclick=show;
for(const btn of document.querySelectorAll('[data-code]'))btn.onclick=()=>{
  const code=btn.dataset.code;
  system.value=code.startsWith('NPU')?'IFCC-NPU':'DK-PATO';mode.value='exact';q.value=code;date.value='';
  configure();search();
};
configure();
statusLine.textContent=window.i25Resolved||'45,650 definitions available · 709 held for review';
if(window.i25Resolved){
  const p=new URLSearchParams(location.hash.slice(1)), key=p.get('code')||'';
  const type=p.get('system');
  if(p.getAll('system').length===1 && (type==='IFCC-NPU'||type==='DK-PATO')){
    system.value=type;
    if(p.getAll('code').length===1 && (lab()?/^NPU[0-9]{4,5}$/:/^[MEFPSTJÆ][A-ZÆØÅ0-9]{5}$/u).test(key)){
      if(p.get('embed')==='1'&&window.top!==window) document.body.classList.add('embedded');
      configure();q.value=key;search();
    }else if(!lab())configure();
  }
}
