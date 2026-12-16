(()=>{
'use strict';
const X=window.evidenceIndex, P=X.profile, T=X.totals, main=document.querySelector('main');
const queries=new Map();
let referenceOpen=false,referencePending='';
const locked=X.decision.state!=='approved';
const restriction='Private review only · '+(X.decision.disclosure_hold?'Disclosure hold':'Release unconfirmed')+' · Do not distribute';
if(locked)document.querySelector('a[href="#downloads"]').textContent='Evidence inventory';
if(!locked)document.querySelector('#documents').innerHTML='<a href="reader-manifest.json">Reader manifest</a> · <a href="catalogue.json">Metadata catalogue</a> · ';
const tabs={home:'Home',diseases:'Diseases',landscape:'Clinical data',studies:'Study guides',sources:'Sources',oversight:'Review'};
const $=q=>document.querySelector(q);
const e=x=>String(x??'').replace(/[<>"'&]/g,c=>({'<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','&':'&amp;'}[c]));
const plain=x=>e(x||'Unresolved').replaceAll('_',' ');
const num=x=>x===''||x==null?'Not released':Number(x).toLocaleString('en-US');
const text=x=>`<p>${x}</p>`, small=x=>`<p class="small">${x}</p>`,note=x=>`<p class="note">${x}</p>`;
const tag=x=>`<span class="tag ${/missing|hold|withheld|unknown|needs|unverified|unavailable|timeout|absent|unrecognised|conflict|no_usable|partial|requires|linked_only|private|pending|blocked/i.test(x)?'hold':''}">${plain(x)}</span>`;
const href=(view,p={})=>'#'+view+(Object.keys(p).length?'?'+new URLSearchParams(p):'');
const a=(title,view,p={},cls='')=>`<a class="${cls}" href="${e(href(view,p))}">${e(title)}</a>`;
const chip=(label,view,args)=>a(label,view,args,'chip');
const links=(...items)=>`<div class="links">${items.filter(Boolean).join('')}</div>`;
const panel=(title,body,cls='panel')=>`<section class="${cls}"><h2>${e(title)}</h2>${body}</section>`;
const facts=rows=>`<dl>${rows.map(([k,v])=>`<div><dt>${e(k)}</dt><dd>${v||'Unresolved'}</dd></div>`).join('')}</dl>`;
const metrics=(...rows)=>`<div class="metrics">${rows.map(([k,v])=>`<div class="metric"><strong>${num(v)}</strong><span>${e(k)}</span></div>`).join('')}</div>`;
const head=(k,t,desc='')=>`<p class="kicker">${e(k)}</p><h1>${e(t)}</h1>${desc?`<p class="intro">${e(desc)}</p>`:''}`;
const row=(link,info='',side='')=>`<div class="row"><div>${link}${info?text(info):''}</div>${side}</div>`;
const list=arr=>arr.length?`<div class="list">${arr.join('')}</div>`:small('No matches in this selection. Try another term or clear the filters.');
const detail=(label,body)=>`<details><summary>${e(label)}</summary>${body}</details>`;
const table=(cols,rows)=>rows.length?`<div class="scroll" tabindex="0" role="region" aria-label="${e(cols.join(', '))}"><table><thead><tr>${cols.map(k=>`<th scope="col">${e(k)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(v=>`<td>${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:'';
const cite=(file,key)=>detail('Evidence · '+file+'.csv',text(`<code>${e(key)}</code>`)+small(X.identity.slice(0,2).map(e).join(' · '))+(locked?small('File restricted to independent review.'):`<a href="downloads/${file}.csv" download>Original screened file</a>`));
const sourceLink=s=>a(s,'source',{source:s}), fieldLink=(s,f,title)=>a(title||f,'field',{source:s,field:f});
const feature=()=>links(...P.featured.map(x=>chip(...x)));
const getSource=s=>{if(!X.sources.includes(s))throw Error();return s};
const find=(arr,fn)=>{const item=arr.find(fn);if(!item)throw Error();return item};
const cache=new Map(), pending=new Map();
// A retry for the same key owns a different script, payload and deadline.
const retired=new WeakSet();
window.evidencePart=([id,key,data])=>{
 const entry=pending.get(key), script=document.currentScript;
 if(retired.has(script))return;
 if(!entry||('currentScript' in document&&entry.script!==script))throw Error('Mismatched reader part');
 if(JSON.stringify(id)!==JSON.stringify([...X.identity,X.decision.decision_sha256])||'payload' in entry){
  entry.fail();return;
 }
 entry.payload=data;
};
function load(key){
 if(!/^[a-z0-9-]+$/.test(key))throw Error();
 if(cache.has(key))return Promise.resolve(cache.get(key));
 if(pending.has(key))return pending.get(key).promise;
 const script=document.createElement('script'), entry={script};
 entry.promise=new Promise((resolve,reject)=>{
  const finish=error=>{
   if(pending.get(key)!==entry)return;
   clearTimeout(deadline);
   retired.add(script);script.remove();pending.delete(key);
   if(error||!('payload' in entry))return reject(Error(error||'Unavailable part'));
   cache.set(key,entry.payload);
   if(cache.size>85)cache.delete(cache.keys().next().value);
   resolve(entry.payload);
  };
  const deadline=setTimeout(()=>finish('Load timeout'),15000);
  script.src='parts/'+key+'.js';
  script.onload=()=>finish();
  script.onerror=entry.fail=()=>finish('Unavailable part');
 });
 pending.set(key,entry);
 try{document.head.append(script)}catch{entry.fail()}
 return entry.promise;
}
const all=async keys=>(await Promise.all(keys.map(load))).flat();
const norm=x=>String(x??'').toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replaceAll('ø','o').replaceAll('æ','ae').replace(/[^a-z0-9]+/g,' ').trim();
const matcher=q=>{const words=norm(q).split(' ');return x=>words.every(w=>x.includes(w))};
const sourceMenu=['source','Source',X.sources.slice().sort()];
const unique=(arr,key)=>[...new Set(arr.map(x=>x[key]).filter(Boolean))].sort();
// Check operators on the original input in every directory. Normalising for
// word matching first would erase the distinction between inclusion and exclusion.
const clarify={title:'Clarify your search',body:'Exclusions, signs or multiple concepts need a separate search. Rephrase using one term or an exact identifier.',links:[],terms:[],intent:'guide'};
function parseSearch(raw,identity){
 const text=raw.normalize('NFKC'), chars=Array.from(text);
 const letter=c=>!!c&&/[\p{L}\p{N}\p{M}]/u.test(c);
 const words=norm(text), tokens=words.split(' ');
 // Slash units are literal search text. A separator or question mark
 // cannot silently turn a choice into a direct result.
 const units=P.discovery?.slashUnits||[];
 const alternative=text.split(/\s+/u).some(token=>token.includes('/')&&
   !units.some(unit=>unit.toLowerCase()===token.toLowerCase()));
 let ambiguous=!!raw&&!words||!identity&&(alternative||/[?&|\u2044]/u.test(text));
 for(let i=0;i<chars.length&&!ambiguous;i++){
  const c=chars[i];
  // Only an internal joining hyphen is part of an ordinary term. Quotes,
  // brackets, a trailing sign or whitespace must not hide an operator.
  if((c==='-'||c==='\u2010')&&letter(chars[i-1])&&letter(chars[i+1]))continue;
  if(/[\p{Pd}\p{Sm}\p{Cf}!]/u.test(c))ambiguous=true;
 }
 const negatives=['no','not','non','without','except','excluding','exclude','minus','neither','nor','or','eller','versus','vs',
  ...(P.discovery?.negations||[]).map(norm)];
 if(!(identity&&!/\s/u.test(raw))&&tokens.some(t=>negatives.includes(t)))ambiguous=true;
 return {words,ambiguous};
}
// A qualifier can narrow a query, never supply new evidence or override a source selection.
function intentFor(q,view,identity,raw){
 const cfg=P.discovery;
 if(!q||!cfg||identity)return null;
 if(Array.isArray(cfg))return cfg.find(h=>h.queries.some(t=>norm(t)===q));
 const tokens=q.split(' ');
 const choices=[];
 for(const rule of cfg.rules){
  for(const name of rule.queries){
   const words=norm(name).split(' '), rest=tokens.slice();
   if(words.every(w=>{const i=rest.indexOf(w);if(i<0)return false;rest.splice(i,1);return true}))
    choices.push({rule,rest});
  }
 }
 if(!choices.length)return null;
 choices.sort((a,b)=>a.rest.length-b.rest.length);
 const {rule,rest}=choices[0];
 if(choices.some(x=>x.rule!==rule&&(x.rest.length===rest.length||
   x.rule.queries.some(name=>norm(name).split(' ').every(w=>rest.includes(w))))))return clarify;
 if(rule.intent==='explicit'&&!rest.length)
  return rule.queries.some(t=>t.toLowerCase()===raw.replace(/\s+/gu,' '))?null:clarify;
 // Remove a connector only in a reviewed term + connector + specimen
 // sequence. All other words remain filters, even in a different order.
 if(rest.length===2&&rule.connectors?.some(([link,word])=>link===rest[0]&&word===rest[1])&&
    rule.queries.some(name=>q===norm(name)+' '+rest.join(' ')))rest.shift();
 const qualifiers=rest.map(word=>cfg.qualifiers.map(group=>group.map(norm)).find(group=>group.includes(word))||[word]);
 const terms=view==='reference'&&rule.references.length?rule.references:rule.terms;
 return {...rule,qualifiers,terms,links:rule.links.filter(([,route,target])=>route!==view||norm(target)!==q)};
}
function hintPanel(hint,view,query){
 if(!hint)return '';
 const controls=hint.links.map(([label,route,target])=>{
  if(route==='vitals')return chip(label,'tests',{source:P.vitalSource});
  if(route==='studies')return chip(label,route,{study:target});
  return chip(label,route,{q:target});
 });
 const type=view==='reference'?'Reference only':'Search guidance';
 return '<section class="search-hint" aria-live="polite" aria-label="Search guidance">'+tag(type)+'<h2>'+e(hint.title)+'</h2>'+
  small('Your search · '+e(query))+text(e(hint.body))+(controls.length?links(...controls):'')+
  small('Search suggestions cannot establish an observation or a clinical mapping.')+'</section>';
}
function directory(entries,filters=[],placeholder='Search this view'){
 return {html:`<div class="toolbar"><label>${e(placeholder)}<input type="search" id="query" autocomplete="off" spellcheck="false" maxlength="160"></label>${filters.map(([k,label,options])=>`<label>${e(label)}<select id="${e(k)}"><option value="">All</option>${options.map(x=>`<option value="${e(x)}">${plain(x)}</option>`).join('')}</select></label>`).join('')}<button id="clear" type="button">Clear</button></div><div id="results"></div>`,
 bind(params,view){
  const search=$('#query'), out=$('#results');
  search.value=params.get('q')??queries.get(history.state?.searchId)??(view==='reference'?referencePending:'');
  referencePending='';
  const searchId=history.state?.searchId||crypto.randomUUID();
  const controls=filters.map(([key])=>{
   const ctrl=$('#'+key);ctrl.value=params.get(key)||'';
   if(ctrl.selectedIndex<0)throw Error();
   return [key,ctrl];
  });
  const catalog=['find','tests','reference'].includes(view);
  const items=entries.map(x=>({...x,terms:norm(x.terms),id:String(x.exact||'').toLowerCase(),exact:norm(x.exact),title:norm(x.heading)}));
  const identities=new Set(items.map(x=>x.id));
  // Match a source and field before folding punctuation or considering a label.
  const paths=new Map(), folded=new Set();
  if(view==='find')for(const item of items){
   if(item.kind!=='Field'&&item.kind!=='Absent identity')continue;
   for(const join of ['.',' ']){
    const path=item.source.toLowerCase()+join+item.id;
    if(!paths.has(path))paths.set(path,[]);
    paths.get(path).push(item);
    folded.add(norm(path));
   }
  }
  let selectable=false,displayed=null;
  function display(start=0,move=false){
   displayed=search.value;const raw=displayed.trim().toLowerCase();
   const identifier=raw&&identities.has(raw);
   const {words:q,ambiguous}=parseSearch(raw,identifier);
   const scoped=paths.get(raw), conflict=scoped&&(scoped.length!==1||identifier||scoped[0].kind!=='Field');
   const hint=ambiguous||(!scoped&&!identifier&&folded.has(q))?clarify:
    catalog&&!scoped&&intentFor(q,view,identifier,raw);
   const needles=hint?hint.terms.map(norm):[q], terms=needles.map(matcher);
   const qualifiers=hint?.qualifiers||[];
   const matches=(value,r)=>{
    if(scoped&&!hint)return scoped.includes(r)||r.id===raw;
    if(identifier&&catalog&&!hint)return r.id===raw;
    if(!hint)return r.exact===q||terms.some(match=>match(value));
    const padded=' '+value+' ';
    return terms.some(match=>match(value))&&qualifiers.every(group=>group.some(w=>padded.includes(' '+w+' ')));
   };
   const accepts=r=>controls.every(([k,c])=>!c.value||r[k]===c.value);
   const filtered=[];
   for(const r of items){
    if(!r.owners){
     if(accepts(r)&&matches(r.terms,r))filtered.push(r);
     continue;
    }
    // A selected owner must satisfy the entire query, including all filters.
    const selected=r.owners.filter(x=>accepts(x)&&matches(x.terms,r));
    if(selected.length)filtered.push({...r,html:()=>r.html(selected,controls.some(([,c])=>c.value))});
   }
   function direct(x){
    if(!q||view==='reference')return false;
    if(scoped)return !conflict&&x===scoped[0];
    if(identifier)return x.id===raw&&x.kind!=='Absent identity';
    return hint?hint.intent==='term'&&!qualifiers.length&&needles.includes(x.title):x.title===q;
   }
   function score(x){
    const rank=hint&&x.heading?(needles.includes(x.title)?70:needles.some(n=>x.title.startsWith(n+' '))?38:0):0;
    return (x.id===raw?600:direct(x)||(!hint&&x.title===q)?300:x.exact.startsWith(q)&&!hint?30:0)+rank+(x.boost||0);
   }
   if(q)filtered.sort((a,b)=>score(b)-score(a));
   const page=start>=filtered.length||!Number.isSafeInteger(start)||start<0?0:start;
   const exact=filtered.filter(x=>x.id===raw);
   selectable=!!raw&&!ambiguous&&!page&&filtered.length>0&&
    (catalog?direct(filtered[0])&&!filtered.slice(1).some(direct)&&(!hint||identifier)&&
       !filtered.some(x=>x.kind==='Absent identity'&&(x.id===raw||x.exact===q))
     :identifier&&exact.length===1&&filtered[0]===exact[0]);
   function result(x){
    const html=x.html();
    if(!catalog||!q)return html;
    const type=view==='reference'?'reference':direct(x)?'direct':'related';
    const label=type==='related'?'Related match':type==='direct'?'Direct match':'Reference only';
    return html.replace('<div class="row"><div>', '<div class="row"><div class="'+type+'-match">')
     .replace('</a>',m=>m+(type==='reference'?'':' '+tag(label)));
   }
   const update=new URLSearchParams();
   for(const [key,c] of controls)if(c.value)update.set(key,c.value);
   queries.set(searchId,search.value);
   if(queries.size>64)queries.delete(queries.keys().next().value);
   if(view==='reference')update.set('full','1');
   if(page)update.set('start',page);
   history.replaceState({...history.state,searchId},'','#'+view+(update.size?'?'+update:''));
   const choose=scoped&&!hint&&(conflict||!filtered.length);
   out.innerHTML=(choose?note('Check the exact source and field. Clear conflicting filters or choose a result explicitly.'):'')+
    hintPanel(hint,view,search.value)+`<div class="pager"><span role="status">${num(filtered.length)} matches${filtered.length?` · ${page+1}–${Math.min(filtered.length,page+20)}`:''}</span><div><button id="previous" ${page?'':'disabled'}>Previous</button> <button id="next" ${page+20<filtered.length?'':'disabled'}>Next</button></div></div>`+(hint&&!filtered.length?small('No direct matches in this selection. Review the guidance above.'):list(filtered.slice(page,page+20).map(result)));
   $('#previous').onclick=()=>display(page-20,true);$('#next').onclick=()=>display(page+20,true);
   if(move)search.focus();
  }
  search.oninput=()=>display();
  search.onkeydown=ev=>{
   if(ev.key!=='Enter'||ev.isComposing)return;
   ev.preventDefault();
   if(search.value!==displayed){display();return}
   const first=out.querySelector('.list a'),choice=out.querySelector('.search-hint a');
   if(selectable)first?.click();else choice?.focus();
  };
  controls.forEach(([,c])=>c.onchange=()=>display());
  $('#clear').onclick=()=>{controls.forEach(([,c])=>c.value='');search.value='';display(0,true)};
  display(Number(params.get('start')||0));
 }};
}
const withDirectory=(intro,dir)=>({...dir,html:intro+dir.html});
function sourceNav(s){
 return links(chip('Source profile','source',{source:s}),chip('All fields','find',{source:s,kind:'Field'}),
  chip('Time & place','time',{source:s}),chip('Checks','checks',{source:s}));
}
function population(r){
 if(!r)return note('No source population released here. Do not infer the number of people from source records.');
 return panel('Supported population',tag(r.route)+' '+tag(r.denominator)+metrics(['Source records',r.records],['Eligible records',r.eligible],['Excluded records',r.excluded],['Distinct people',r.people],['People with repeats',r.repeated])+
  (r.denominator==='linked_only'?note('Linked only. People and results exclude unresolved records. Selection bias may affect interpretation. Do not extrapolate.'):'')+
  small('Repeats mean at least two eligible records per person. This population applies to the source as a whole, not a particular test or time window.')+cite('source-populations',r.table_name));
}
function sourceRows(data){
 return data.rows.map(s=>({terms:[s.source_name,s.resource_label,s.domain,s.role,s.source_status,s.alias_of,s.row_grain].join(' '),exact:s.source_name,domain:s.domain,status:s.source_status,kind:'Source',source:s.source_name,
 html:()=>row(sourceLink(s.source_name),e(s.resource_label||s.role)+' · '+e(s.row_grain)+(s.alias_of?' · Alias of '+e(s.alias_of)+' · Exclude duplicate inventory':''),tag(s.source_status))}));
}
async function sources(){
 const data=await load('sources');
 const intro=head('Resource map','Sources and records','Follow a resource to its logical sources. Aliases, related tables and overlapping events can describe the same people.')+
 metrics(['Canonical resources',T.resources],['Logical entries',T.sources],['Unassigned entries',data.unassigned.length],['Released populations',T.populations])+
 detail('Inventory and population limits',facts(Object.entries(T.sourceStates).map(([k,v])=>[k.replaceAll('_',' '),num(v)]))+text(num(T.linked)+' published source populations are linked only. Aliases repeat a target. Individual people and events can occur in multiple resources.')+cite('source-evidence','source_name / source_status / count_rule'))+
 links(chip('Canonical directory','resources'),chip('Pair evidence','links'))+
 detail('Unassigned entries',list(data.unassigned.map(x=>row(sourceLink(x.source),e(x.reason),tag(x.role)))));
 return withDirectory(intro,directory(sourceRows(data),[['domain','Domain',unique(data.rows,'domain')],['status','Status',unique(data.rows,'source_status')]],'Find a source, role or alias'));
}
async function resources(params){
 const d=await load('sources'), id=params.get('id');
 if(!id)return withDirectory(head('Resources','Canonical directory')+links(chip('All logical entries','sources')), directory(d.resources.map(r=>({terms:Object.values(r).join(' '),exact:r.id,domain:r.domain,html:()=>row(a(r.label,'resources',{id:r.id}),e(r.sources),tag(r.domain))})),[['domain','Domain',unique(d.resources,'domain')]]));
 const r=find(d.resources,x=>x.id===id), pairs=(await load('links')).rows.filter(x=>[x.left,x.right].includes(id));
 return head('Canonical resource',r.label,r.row_grain)+links(...r.sources.split(' | ').map(s=>chip(getSource(s),'source',{source:s})))+
 note('Sources can overlap. An alias, common label or shared person does not establish an approved study relationship.')+panel('Record context',facts([['Role',e(r.role)],['Derivation',e(r.derivation)],['Time anchor',e(r.time_anchor)],['Directory provenance',e(r.evidence)]])+cite('resource-guide',id))+
 panel('Relationship requirements',pairs.length?list(pairs.map(pairRow)):small('No measured or proposed pair is listed here.'))+links(chip('All resources','resources'));
}
async function source(params){
 const name=getSource(params.get('source')), data=await load('sources'), s=find(data.rows,x=>x.source_name===name);
 return head(s.domain+' / '+s.source_status.replaceAll('_',' '),name,s.row_grain)+sourceNav(name)+
 (P.sourceNotes[name]?note(e(P.sourceNotes[name])):'')+
 panel(s.resource_label||'Source metadata',facts([['Resource assignment',s.assigned_resource_id?a(s.assigned_resource_id,'resources',{id:s.assigned_resource_id}):'Unassigned'],['Inventory',num(s.n_rows)+' records · '+plain(s.count_rule)],['Role',e(s.role)],['Load status',plain(s.load_status)],['Person route',plain(s.key_status)],['Derivation',e(s.derivation)],['Overlap',e(s.overlap_caveat)],['Time anchor',e(s.date_column||'No selected field')]])+
 (s.alias_of?note('Alias of '+sourceLink(s.alias_of)+'. Exclude this repeated inventory from source totals.'):'')+cite('source-evidence',name))+
 population(data.populations[name])+
 (s.assigned_resource_id?links(chip('Resource and relationships','resources',{id:s.assigned_resource_id})):small('No reviewed canonical assignment. An alias cannot establish a relationship.'))+
 (P.laboratories.includes(name)||name===P.vitalSource?links(chip('Released descriptors','tests',{source:name})): '');
}
function testItems(index,jobs){
 return index.map(([code,label,page,ids,classes,metrics,system,da])=>{
  if(!ids.length||ids.length!==classes.length||ids.length!==metrics.length)throw Error();
  const owners=ids.map((id,i)=>{
   const {source,field}=jobs[id], local=X.testClasses[classes[i]], metric=X.testMetrics[metrics[i]];
   if(!source||!field||!local||metric===undefined)throw Error();
   return {id,source,field,local,metric,kind:'Measurement',
    terms:norm([code,label,system,da,P.aliases[code],source,field].join(' '))};
  });
  return {owners,exact:code,heading:label,boost:10,html:(selected,filtered)=>{
   const {source,field,metric}=selected[0];
   const args=selected.length===1?{code,source,field,...(metric?{metric}:{})}:
    selected.length<owners.length||filtered?{code,owners:JSON.stringify([X.decision.decision_sha256,code,
     selected.map(x=>[x.source,x.field,x.metric])])}:{code};
   const lines=selected.map(x=>e(x.source+' · '+x.field)+' '+tag(x.metric||'Availability')).join('<br>');
   return row(a(label,'test',args),e([code,system].filter(Boolean).join(' · '))+'<br>'+lines+(system?small('System from reference terminology. Confirm specimen and unit in each source.'):'')+(P.aliases[code]?small('Search aid · '+e(P.aliases[code])):''));
  }};
 });
}
async function search(params){
 const rows=await all(X.fields), data=await load('source-list'), jobs=await load('job-list');
 const items=rows.map(([i,col,title,terms,status])=>({source:X.sources[i],kind:'Field',exact:col,heading:title,terms:[X.sources[i],col,title,terms].join(' '),boost:status==='published'?20:0,
 html:()=>row(fieldLink(X.sources[i],col,title||col),e(X.sources[i]+'.'+col)+' · '+e(terms?'Topic, phase or reviewed search terms · '+terms:'Exact field'),tag(status||'Field'))}));
 const other=jobs.filter(j=>j.state==='field_absent').map(j=>({exact:j.field,source:j.source,kind:'Absent identity',boost:-150,terms:j.source+' '+j.field,
 html:()=>row(a(j.field,'check',{id:j.id}),e(j.source)+' · No field profile. Never substitute by name.',tag(j.state))}));
 const records=sourceRows({rows:data}).concat(items,testItems(await all(X.tests),jobs),other);
 return withDirectory(head('Evidence directory','What is recorded?','Search by clinical term, source, field or test code. Use clinical terms only. Keep personal details out of searches.')+
 feature()+small('Search includes screened tests and reviewed synonyms. '+a('Search the full terminology reference','reference')+' for definitions regardless of observed use.'),
 directory(records,[['kind','Look in',['Field','Measurement','Source','Absent identity']],sourceMenu],'Search terms and exact names'));
}

function groupsTable(rows,kind,eligible){
 if(!rows.length)return small('No group rows released. Check the assessment status.');
 if(kind==='encoding')return table(['Recorded class','Registry people'],rows.map(r=>[e(r.group_value),num(r.person_count)]))+note('Encoding only. Missing does not mean no. These classes do not establish clinical events.');
 function share(r){
  if(!r.share_of_eligible)return 'Unavailable';
  const percent=Number(r.share_of_eligible)*100, shown=Number(percent.toFixed(4));
  if(shown===0&&Number(r.record_count)>0)return 'Positive, below display precision';
  if(shown===100){
   if(!eligible||!r.record_count)return 'Rounded share · completeness unknown';
   if(String(r.record_count)!==String(eligible))return 'Below 100%, difference below display precision';
  }
  return shown+'%';
 }
 return table(['Group','Records','People','People with repeats','Eligible source records (%)'],rows.map(r=>[plain(r.group_value),num(r.record_count),num(r.person_count),num(r.repeated),share(r)]))+
 small('Each percentage uses eligible source records. People with repeats have at least two records in that group. Never add people across groups.');
}
function checkRow(j){
 return row(a(j.source+'.'+j.field,'check',{id:j.id}),plain(j.module)+' · '+plain(j.denominator)+' · '+plain(j.review),tag(j.state)+' '+tag(j.screen));
}
async function checks(params){
 const jobs=await load('jobs'), older=await load('original');
 const intro=head('Assessment inventory','What was checked?','A completed assessment can still have no releasable groups. Legacy operations and supplementary checks can describe different partitions.')+
 metrics(['Historical operations',T.historical],['Supplementary checks',T.jobs],['Completed checks',T.states.complete],['Checks with groups',T.released])+
 links(...P.keyCases.map(([label,source])=>chip(label,'checks',{source})))+
 detail('How to read outcomes',text('The assessment state records whether the check ran. The release decision governs what you can see. Withheld siblings protect related representations. Private comparisons are diagnostic only. Never reconstruct hidden results by subtraction.')+
 facts(Object.entries(T.decisions).map(([k,v])=>[k.replaceAll('_',' '),num(v)])));
 const rows=jobs.map(j=>({...j,layer:'Supplementary',terms:Object.values(j).join(' '),exact:j.field,html:()=>checkRow(j)}));
 older.forEach(r=>rows.push({source:r.table_name,layer:'Historical',state:r.status,module:r.dimension,terms:Object.values(r).join(' '),exact:r.value_column,
 html:()=>row(sourceLink(r.table_name)+' · '+plain(r.dimension)+' '+e(r.value_column),
 'Historical · '+e(r.date_column)+' · '+plain(r.denominator)+' · '+e(r.reason)+cite('measurement-operations',[r.table_name,r.dimension,r.value_column].join(' / ')),tag(r.status))}));
 return withDirectory(intro,directory(rows,[['layer','Layer',['Historical','Supplementary']],sourceMenu,['module','Check',unique(rows,'module')],['state','Outcome',unique(rows,'state')],['screen','Release',unique(jobs,'screen')]],'Find an operation or field'));
}
async function check(params){
 const jobs=await load('jobs'), j=find(jobs,x=>x.id===params.get('id')), i=jobs.indexOf(j),s=j.source;
 const items=j.module==='availability'?[]:await load('group-'+i);
 const descriptorMessage={
  screened:'Groups are released for this result field. Check each descriptor separately.',
  partial:'Only some groups are released. Other groups remain unknown.',
  withheld_sibling:'No groups released for this representation. A related result field is protected. Keep sibling results separate.',
  withheld:'Groups are withheld for this representation. Do not infer values from another result field.',
  unavailable:'No groups available for this representation. Check the assessment outcome. An unavailable result is not a zero.'
 };
 const other=j.module==='availability'&&['screened','partial'].includes(j.screen)?
  links(chip('Inspect released descriptors','tests',{source:s,field:j.field})):'';
 const caption=({annual:'The selected source date is descriptive. Observation may be incomplete.',candidate_year:'Candidate year only. Day and month order and event timing remain unverified.',decimal_shadow:'This diagnostic does not change the exact route or approve a new key.',specimen:'Requisition repetition is a proxy only. Specimen identity requires validation.',repeated_form:'Missing form labels cannot establish form order or exclude repeated records.',bmi:'Direct field. Do not combine with flowsheet readings or calculate a new result from separate margins.'})[j.module];
 return head(j.module.replaceAll('_',' '),s+'.'+j.field)+sourceNav(s)+
 panel('Supplementary assessment',tag(j.state)+' '+tag(j.screen)+facts([['Review',plain(j.review)],['Denominator',plain(j.denominator)],['Basis',plain(j.basis)],['Unit decision',plain(j.unit_decision)],['Previous',plain(j.previous)],['Comparison',plain(j.comparison)]])+
 (j.state==='field_absent'?note('Exact field absent. No profile or substitution is available.'):links(chip('Open exact field','field',{source:s,field:j.field})))+
 cite('collection-outcomes',j.id))+
 (caption?note(caption):'')+(P.sourceNotes[s]?small(e(P.sourceNotes[s])):'')+
 (j.module==='availability'?panel('Descriptor evidence',text(descriptorMessage[j.screen]||'Check the release decision before interpreting this assessment.')+other):
 panel('Released groups',groupsTable(items,j.module,(await load('population'))[s]?.eligible)+(items.length?cite('aggregate-products',j.id+' / all / group shown'):'')+small('A code shape or numeric spelling does not validate meaning, timing or units.')))+
 (j.module==='encoding'?'':population((await load('population'))[s]));
}
async function tests(){
 const idx=await all(X.tests),jobs=await load('job-list');
 const intro=head('Measurements','Tests & vitals','Compare results only within their source, field and descriptor. A shared code does not establish common specimens, units or people.')+
 metrics(['Laboratory source/code pairs',T.labPairs],['Released laboratory codes',T.labCodes],['Codes in all lab sources',T.overlap],['Local codes represented',T.localCodes])+
 small(num(T.dictionarySize)+' codes in the local dictionary · '+num(T.references)+' reference definitions. Unreleased observations remain unknown.')+
 links(P.vitalSource&&chip('Vital signs','tests',{source:P.vitalSource}),...P.featured.filter(f=>f[1]==='test'||f[0].includes('BMI')).map(f=>chip(...f)),chip('Reference only','reference'),chip('All result fields','checks',{module:'availability'}))+
 detail('Compare all result fields',small('Number of descriptors with released products. A dash means no product was released. Columns overlap. Observed unit spellings do not verify storage.')+
 table(['Source and field','Release','Available','Recorded','Numeric','Year groups','Observed unit'],T.channels.map(c=>[a(c.source+'.'+c.field,'check',{id:c.id}),tag(c.screen),...[c.counts.availability,c.counts.recorded,c.counts.numeric,c.annual,c.units].map(n=>n?num(n):'—')]))+
 cite('aggregate-products','Availability owner, descriptor and group')+cite('test-coverage','Source, result field, descriptor and breakdown'))+
 detail('What can I compare?',text('Availability counts all eligible descriptor records. Recorded requires a nonmissing result. Numeric and parsed may cover identical readings. Decimal-comma candidates have not been converted. Annual, frequency and observed-category products are independent of clinical validation.')+
 text('Observed specimens, test names and result types can be unavailable, missing or unrecognised. Never fill them from a terminology definition. No verified stored units or measurement bands are available.'));
 return withDirectory(intro,directory(testItems(idx,jobs),[['source','Source',[P.vitalSource,...P.laboratories].filter(Boolean)],['field','Result field',unique(T.channels,'field')],['metric','Breakdown',['frequency','scope','year']],['local','Local group',['matched','outside_local_group','not_applicable']]],'Search test, code or result field'));
}
async function reference(params){
 const intro=head('Terminology','Reference dictionary','These are reference definitions only. Search by name, code, system or unit. Open a released descriptor separately to check use.')+links(chip('Released descriptors','tests'));
 if(X.decision.disclosure_hold&&!referenceOpen){
  // Loading all definitions always requires an explicit action on this page.
  referencePending=params.get('q')||'';
  history.replaceState(history.state,'','#reference');
  return {html:intro+panel('Full reference search',text(num(T.references)+' entries · opens the complete local index on request.')+
   '<button type="button" id="open-reference">Load reference index</button>'),bind(){
    $('#open-reference').onclick=()=>{referenceOpen=true;history.replaceState(history.state,'','#reference?full=1');render()};
  }};
 }
 if(!params.has('q')&&!params.has('start')&&!params.has('full'))return intro+panel('Full reference search',text(num(T.references)+' entries · opens the complete local index on request.')+chip('Load reference index','reference',{full:'1'}));
 const refs=await all(X.references), released=new Set((await load('locator')).map(r=>r[0]));
 const systems=[...new Set(refs.map(x=>x[2]).filter(Boolean))].sort();
 const groups=systems.length?detail('Browse terminology by reference system',
  small('Reference systems group definitions only. A shared system cannot establish the stored specimen, method or unit.')+
  '<div class="domains">'+systems.map(system=>'<a data-system="'+e(system)+'" href="'+e(href('reference',{full:'1',system}))+'">'+e(system)+'</a>').join('')+'</div>'):'';
 return withDirectory(intro+groups,directory(refs.map(([code,label,system,unit,da])=>({system,heading:label,terms:[code,label,system,unit,da].join(' '),exact:code,html:()=>row(e(code)+' · '+e(label),e([da,system,unit].filter(Boolean).join(' · '))+' · Reference only',released.has(code)?chip('Released evidence','test',{code}):tag('No released descriptor'))})),systems.length?[['system','Reference system',systems]]:[],'Search reference definitions'));
}
async function test(params){
 const code=params.get('code');
 const bucket=find(await load('locator'),x=>x[0]===code)[1];
 const [,ref,allOwners]=find(await load('test-'+bucket),x=>x[0]===code);
 const jobs=await load('jobs'), pop=await load('population');
 const selected=params.has('source')||params.has('field')||params.has('metric');
 // Never interpret array positions from an older index as source identities.
 if(['code','owners','source','field','metric'].some(k=>params.getAll(k).length>1))throw Error();
 const chosen=new Set();
 function choose(source,field,metric){
  const hits=allOwners.filter(([id,,facets])=>jobs[id].source===source&&jobs[id].field===field&&
   (metric===null||(facets[0]?.metric||'')===metric));
  if(hits.length!==1||chosen.has(hits[0][0]))throw Error();
  chosen.add(hits[0][0]);
 }
 if(params.has('owners')){
  const selection=JSON.parse(params.get('owners'));
  if(selected||!Array.isArray(selection)||selection.length!==3||selection[0]!==X.decision.decision_sha256||
     selection[1]!==code||!Array.isArray(selection[2])||selection[2].length<2||selection[2].length>allOwners.length)throw Error();
  for(const key of selection[2]){
   if(!Array.isArray(key)||key.length!==3||!key.every(x=>typeof x==='string'))throw Error();
   choose(...key);
  }
 }else if(selected)choose(params.get('source'),params.get('field'),params.get('metric'));
 const owners=[...allOwners].sort(([x],[y])=>Number(chosen.has(y))-Number(chosen.has(x)));
 const channels=await load('channels');
 const seen=new Set(), order=['availability','recorded','numeric','parsed','decimal_comma_candidate','qualified','qualitative','invalid','missing'];
 let html=head(ref?'Laboratory test':'Vital descriptor',P.labels[code]||ref?.label||code,code)+
  '<div class="links"><button type="button" id="compare-link">Source comparisons ↓</button>'+chip('All measurements','tests')+chip('General availability checks','checks',{module:'availability'})+'</div>';
 const cards=owners.map(([id,rows,facets])=>{
  const j=jobs[id],s=j.source,scope=pop[s],metric=facets[0]?.metric||'';
  const channel=channels.find(([name,field])=>name===s&&field===j.field);
  if(!channel||!scope)throw Error();
  const by=key=>rows.find(r=>r.group_value===key);
  const target=by('availability');
  const values=[['Descriptor',target],['Recorded',by('recorded')],['Numeric',by('numeric')],['Parsed',by('parsed')]];
  const specimens=unique(facets,'specimen'),units=unique(facets,'observed_unit');
  const selection=chosen.size?(chosen.has(id)?tag('Selected result'):tag('Other source')):'';
  const identity=s+' · '+j.field+' · '+(metric||'Availability');
  return '<article class="compare-card" data-result="'+e(identity)+'">'+selection+
   '<h3>'+sourceLink(s)+' · '+fieldLink(s,j.field)+'</h3>'+text(e(channel[2]||'Confirm row meaning'))+
   small('Eligible · '+num(scope.eligible)+' source records · '+plain(scope.denominator)+' · '+num(scope.people)+' people')+
   table(['Evidence','Records','Distinct people','With repeats'],values.map(([label,r])=>[label,num(r?.record_count),num(r?.person_count),num(r?.repeated)]))+
   small('Breakdown · '+plain(metric||'unavailable'))+
   facts([['Specimen',e(specimens.join(', ')||'Unconfirmed')],['Stored unit',plain(channel[3])+' · '+e(units.join(', ')||'No observed unit supplied')],
          ['Reference unit',e(ref?.unit||'Unavailable')],['Timing','Clinical event unverified']])+
   links(chip('Check timing','time',{source:s}),chip('Assessment','check',{id:j.id}),'<button type="button" data-detail="'+id+'">Inspect result</button>')+
   cite('aggregate-products',[s,j.field,j.id,code,...rows.map(r=>r.scope+' / '+r.group_value)].join(' / '))+'</article>';
 });
 html+='<section id="comparison" tabindex="-1"><h2>Source comparison</h2>'+
   note('Read each source separately. Availability, recorded, numeric and parsed counts overlap. A parser accepts a spelling only. Stored units are unverified. No conversion, pooling or cross-source deduplication is supported.')+
   '<div class="comparison-grid">'+cards.join('')+'</div></section>';
 if(ref)html+=detail('Reference only · '+ref.system+' · '+ref.unit,text(e(ref.definition))+facts([['Reference system',e(ref.system)],['Reference unit',e(ref.unit)],['Terminology',e(ref.source_label)]])+cite('npu_display_dictionary',code));
 for(const [id,rows,facets] of owners){
  const j=jobs[id],s=j.source, by=g=>rows.find(r=>r.group_value===g), available=by('availability'), numeric=by('numeric');
  if(!available||available.descriptor!==code||available.id!==j.id)throw Error();
  seen.add(s);
  const scope=pop[s];
  const role=chosen.size?(chosen.has(id)?'selected':'comparison'):'source';
  const body=(chosen.size?small(role==='selected'?'Selected result':'Other source for comparison'):'')+
  tag(j.screen)+' '+tag(scope.denominator)+' '+tag(available.local_group)+metrics(['Descriptor records',available.record_count],['Distinct people',available.person_count],['People with repeats',available.repeated])+
  (numeric?text('Numeric syntax · '+num(numeric.record_count)+' records in '+num(numeric.person_count)+' people.'):note('No numeric result count released. Descriptor availability alone cannot establish numeric coverage.'))+
  small(e(P.sourceNotes[s]))+
  groupsTable(rows.slice().sort((x,y)=>order.indexOf(x.group_value)-order.indexOf(y.group_value)),j.module,scope.eligible)+
  small('Eligible source denominator · '+num(scope.eligible)+' records. Unlisted classes are unknown. Decimal-comma candidates remain separate.')+
  cite('aggregate-products',[s,j.field,j.id,code,...rows.map(r=>r.scope+' / '+r.group_value)].join(' / '))+
  (facets.length?'<h3>Independent breakdown · '+plain(facets[0].metric)+'</h3>'+
   table(['Group','Records','People','Specimen','Result type','Observed unit','Test name'],facets.map(r=>[plain(r.group_value),num(r.record_count),num(r.person_count),plain(r.specimen),plain(r.result_type),e(r.observed_unit)+' · '+plain(r.unit_status),plain(r.test_name)]))+
   small((facets[0].metric==='scope'?'Observed categories may be unknown. They do not verify a specimen or stored unit. ':facets[0].metric==='year'?'People can repeat across years. ':'Frequency describes records per person. ')+'Do not combine these margins with result classes or infer intersections.')+
   cite('test-coverage',[s,j.field,code,facets[0].metric,...facets.map(r=>[r.group_value,r.specimen,r.result_type,r.observed_unit,r.test_name].join(' / '))].join(' / ')):small('No independent breakdown released for this descriptor.'))+
  links(chip('Open '+j.field,'field',{source:s,field:j.field}),chip('Assessment','check',{id:j.id}),chip('Source population','source',{source:s}));
  html+='<section class="panel result-detail" tabindex="-1" data-job="'+id+'" data-owner="'+role+'" data-code="'+e(code)+'" data-source="'+e(s)+'" data-field="'+e(j.field)+'" data-metric="'+e(facets[0]?.metric)+'"><h2>'+e(s+' · '+j.field)+'</h2>'+body+'</section>';
 }

 if(ref)for(const s of P.laboratories)if(!seen.has(s))html+=panel(s,text('No availability product released for this code. Absence does not establish non-use.')+sourceLink(s));
 return {html,bind(){
  $('#compare-link').onclick=()=>{$('#comparison').focus();$('#comparison').scrollIntoView({block:'start'})};
  if(matchMedia('(max-width:760px)').matches)for(const card of main.querySelectorAll('.compare-card')){
   const details=document.createElement('details'), summary=document.createElement('summary');
   summary.textContent='Counts, units and timing · '+card.dataset.result;
   details.append(summary);
   const title=card.querySelector('h3');
   while(title.nextSibling)details.append(title.nextSibling);
   card.append(details);
  }
  main.querySelectorAll('[data-detail]').forEach(control=>control.onclick=()=>{
   const row=main.querySelector('[data-job="'+control.dataset.detail+'"]');
   row.focus();row.scrollIntoView({block:'start'});
  });
 }};
}
async function field(params){
 const s=getSource(params.get('source')), name=params.get('field'), i=X.sources.indexOf(s), terms=await load('fieldmap');
 const n=terms.findIndex(x=>x[0]===i&&x[1]===name);
 if(n<0)throw Error();
 const [f,r,d,w]=(await load('field-'+Math.floor(n/X.fieldStep)))[n%X.fieldStep];
 if(f.source_name!==s||f.column_name!==name)throw Error();
 const jobs=await load('jobs'), own=jobs.filter(j=>j.source===s&&j.field===name);
 let html=head('Field profile',f.display_name||name,s+'.'+name)+sourceNav(s)+text(e(f.definition))+
 panel('Record availability',tag(f.availability_privacy_status)+metrics(['Source rows',f.n_rows],['Recorded rows',f.n_available],['Missing rows',f.n_missing])+small(e(f.row_grain)+' Counts describe records. People can repeat.')+cite('field-evidence',s+' / '+name));
 if(r){
  const cats=JSON.parse(r.category_counts_json||'[]');
  html+=panel('Registry people',tag(r.summary_status)+(r.denominator_n?metrics(['Registry people',r.denominator_n],['Recognised',r.n_valid],['Missing',r.n_missing],['Unrecognised',r.n_unrecognised],['Conflicting',r.n_conflicting]):note('Person counts were not released.'))+
  (r.summary_status==='published'&&cats.length?table(['Recorded code','People among '+num(r.n_valid)+' recognised'],cats.map(x=>[e(x.code),num(x.n)])):'')+
  note('These are registry people. The figures do not establish a treated cohort, response eligibility or timing.')+cite('registry_field_summaries',s+' / '+name));
  const ix=jobs.findIndex(x=>x.source===s&&x.field===name&&x.module==='encoding');
  if(ix>=0&&jobs[ix].screen==='screened')html+=panel('Supplementary encoding',groupsTable(await load('group-'+ix),'encoding')+cite('aggregate-products',jobs[ix].id+' / all / class shown'));
  const documentRef=(await load('definitions')).find(x=>x.id===d.source_id);
  html+=panel('Documentary review',tag(w.queue)+' '+tag(d.definition_status)+text(e(d.definition))+facts([['Form phase',e(d.phase)],['Locator',e(d.locator)],['Revision',e(documentRef?.revision)],['Form codes',e(d.form_codes||'Unavailable')],['Form unit',e(d.form_unit||'Unavailable')],['Decision owner',e(w.owner)],['Interpretation',plain(w.blocker)],['Stored evidence',plain(d.stored_evidence_status)],['Disposition',e(w.disposition)]])+note(e(w.reason)+' A form or reference unit cannot verify stored values or authorise conversion.')+cite('registry-definition-review',s+' / '+name));
 }
 for(const j of own.filter(x=>x.module==='bmi'))html+=panel('Direct field · result syntax',groupsTable(await load('group-'+jobs.indexOf(j)),j.module,(await load('population'))[s]?.eligible)+note('These results belong to the direct field only. Keep flowsheet measurements separate.'));
 if(own.length)html+=panel('Related checks',list(own.map(checkRow))+(own.some(x=>x.module==='availability'&&['screened','partial'].includes(x.screen))?links(chip('Inspect descriptors','tests',{source:s,field:name})):''));
 return html+panel('Meaning and limitations',facts([['Field type',e(f.column_type)],['Definition',plain(f.definition_status)],['Confidence',plain(f.confidence)],['Code family',plain(f.coding_system)],['Reference unit',e(f.reference_unit||'Unavailable')],['Stored unit',plain(f.stored_unit_status)],['Concept index',plain(f.concept_status)],['Sensitivity',f.is_sensitive==='TRUE'?'Protected metadata only':'Screened metadata'],['Time scope',plain(f.time_scope)],['Date meaning',e(f.date_meaning)],['Provenance',e(f.provenance)]])+note(e(f.barriers))+
 (P.dictionary?`<a href="${e(P.dictionary+href('field',{source:s,field:name}))}">Original field evidence</a>`:''));
}
async function review(){
 const rows=await load('review'),count=fn=>rows.filter(fn).length;
 return withDirectory(head('Clinical curation','Registry review','Review the form and recording convention before interpreting an option. Priorities reflect unrecognised volume, not clinical importance.')+
 metrics(['Fields',rows.length],['First review',count(x=>x.queue==='First review')],['Other priority',count(x=>x.queue==='Other priority')],['Documentary conflicts',count(x=>x.decision==='conflicting_documentation')],['Numeric unit reviews',count(x=>x.kind==='numeric')])+
 small('First review covers Y or Y/N plus missing with at least '+num(P.threshold)+' unrecognised people. A conflict takes precedence over a simple-looking code.')+
 links(chip('First review','review',{queue:'First review'}),chip('Conflicts','review',{decision:'conflicting_documentation'}),chip('Absent fields','review',{status:'field_absent'})),
 directory(rows.map(r=>({...r,terms:[r.source,r.field,r.label,r.reason,...r.tokens].join(' '),exact:r.field,
 html:()=>row(r.status==='field_absent'?a(r.field,'check',{id:r.id}):fieldLink(r.source,r.field,r.label),e(r.source+'.'+r.field)+' · '+plain(r.status)+' · '+e(r.owner)+small(e(r.tokens.join(' · ')))+small(e(r.reason)),tag(r.queue)+' '+tag(r.decision)+' '+tag(r.blocker))})),
 [['queue','Review order',unique(rows,'queue')],['source','Registry',unique(rows,'source')],['status','Outcome',unique(rows,'status')],['decision','Definition',unique(rows,'decision')],['kind','Type',unique(rows,'kind')]]));
}

// Use the same three independent status messages for directory rows,
// directly opened time views and the plain-text feasibility note.
function timeLayers(s,jobs){
 const readable=x=>x.replaceAll('_',' ');
 function layer(key,label){
  const j=jobs.find(x=>x.source===s.source_name&&x.field===s.date_column&&x.module===key);
  if(!j)return {key,label,status:'unlisted',message:s.date_column?'No assessment listed':'No date selected'};
  const message=[j.state,j.screen,j.denominator].map(readable).join(' · ');
  const caution=key==='candidate_year'&&j.screen==='screened'?' · Year only. Day and month order unresolved.':'';
  return {key,label,status:j.screen,message:message+caution};
 }
 const failure=X.yearFailures?.find(([src,col])=>src===s.source_name&&col===s.date_column)?.[2];
 const primary=failure||s.year_evidence||(s.date_column?'Primary status unavailable':'No date selected');
 return [{key:'primary',label:'Primary years',status:failure||s.year_evidence||'unlisted',message:readable(primary)},
         layer('annual','Supplementary annual'),layer('candidate_year','Candidate years')];
}
function timeSummary(s,layers){
 return '<div data-time-source="'+e(s.source_name)+'">'+facts(layers.map(x=>[x.label,
  '<span data-time-layer="'+x.key+'" data-status="'+e(x.status)+'">'+e(x.message)+'</span>']))+'</div>';
}
async function time(params){
 const name=params.get('source'), data=await load('sources'), jobs=await load('jobs');
 const intro=head('Source coverage','Time & place','Dates can describe different events. A year range cannot establish continuous observation, a clinical index date or a joint time and region population.')+
 small('Annual checks · '+Object.entries(T.annualStates).map(([s,n])=>num(n)+' '+plain(s)).join(' · ')+'. Candidate years are assessed separately.')+
 links(...P.timeExamples.map(source=>chip(source,'time',{source})));
 if(!name)return withDirectory(intro,directory(data.rows.map(s=>{
  const layers=timeLayers(s,jobs);
  return {terms:[s.source_name,s.resource_label,s.date_column,s.date_meaning,...layers.map(x=>x.message)].join(' '),
   exact:s.source_name,html:()=>row(a(s.source_name,'time',{source:s.source_name}),
    [s.date_column||'No date selected',s.regions_released||s.region_evidence].filter(Boolean).map(e).join(' · '),
    timeSummary(s,layers))};
 }),[],'Select a source, date field or status'));
 const s=find(data.rows,x=>x.source_name===name), d=await load('time-'+X.sources.indexOf(name));
 const relevant=jobs.filter(j=>j.source===name&&['annual','candidate_year'].includes(j.module));
 const older=d.atlas_temporal_coverage_years.filter(r=>r.date_column===s.date_column), regions=d.atlas_spatial_region_counts;
 const layers=timeLayers(s,jobs);
 let html=intro+sourceNav(name)+panel(name, (s.date_column?fieldLink(name,s.date_column):'No date selected')+text(e(s.date_meaning))+timeSummary(s,layers)+
 note('Clinical timing unverified. '+e(s.format_review)+' '+e(P.sourceNotes[name]))+small('Primary parser · '+e(X.yearFailures?.some(([src,col])=>src===name&&col===s.date_column)?layers[0].message:s.parse_result||s.year_evidence))+cite('source-evidence',name));
 for(const job of relevant){
  const values=await load('group-'+jobs.indexOf(job));
  const years=values.filter(x=>/^\d{4}$/.test(x.group_value)).map(x=>x.group_value).sort();
  const candidate=job.module==='candidate_year';
  const dated=values.filter(x=>years.includes(x.group_value)).reduce((sum,r)=>sum+Number(r.record_count),0);
  html+=panel((candidate?'Candidate years':'Supplementary annual evidence')+(years.length?' · '+years[0]+'–'+years.at(-1):''),
  tag(job.state)+' '+tag(job.screen)+' '+tag(job.denominator)+text(e(job.field))+
  (years.length?text('<b>'+num(dated)+' records</b> across the released year groups. This counts records with a year, not distinct people.'):'')+
  (candidate?note('Year only. Day and month order and event timing remain unresolved. The primary parser result is unchanged.'):small('Missing year is a separate state. Repeated people can appear in more than one year.'))+
  (values.length?yearChart(values,years)+groupsTable(values,job.module,data.populations[name]?.eligible)+cite('aggregate-products',job.id+' / all / year or state shown'):small('No released year groups. Never infer zero observations.'))+cite('collection-outcomes',job.id)+a('Check assessment','check',{id:job.id}));
 }
 const unavailable={query_failed:'The primary year query failed.',budget_skipped:'The query budget prevented the primary year assessment.'};
 const reason=unavailable[layers[0].status];
 const primaryReason=reason?reason+' No primary year count is available. This cannot establish an absence of records.':!s.date_column?'No date selected for this source.':
  /no[ _-]+usable/i.test(s.year_evidence)?'No usable years released by this parser.':
  'No primary year rows released. Check the primary status and the separate supplementary assessments.';
 html+=panel('Primary year evidence',tag(layers[0].message)+
 (older.length?table(['Year label','Records','Release'],older.map(r=>[e(r.year),num(r.n_rows),plain(r.count_privacy_status)]))+cite('atlas_temporal_coverage_years',name+' / '+s.date_column+' / year'):text(primaryReason))+
 detail('Date quality and selection',table(['Field','State','Records'],d.atlas_date_quality_counts.map(r=>[e(r.date_column),plain(r.quality_state),num(r.n_rows)]))+table(['Dimension','Field','Collection','Release'],d.atlas_coverage_status.map(r=>[plain(r.dimension),e(r.column_name),plain(r.collection_status),plain(r.release_status)]))+cite('atlas_date_quality_counts',name+' / '+s.date_column)+cite('atlas_coverage_status',name+' / column and dimension')));
 const remit=(await load('regions')).filter(r=>r.domain===s.domain);
 return html+panel('Regional evidence',tag(s.region_evidence)+text(e(regions.length&&s.regions_released||'No regional counts established here.'))+
  list(d.atlas_coverage_status.filter(r=>r.dimension==='region').map(r=>row(e(r.column_name),plain(r.collection_status)+' · '+plain(r.release_status),cite('atlas_coverage_status',[name,'region',r.column_name].join(' / ')))))+
 note('Region role unverified. Residence, treatment location and reporting authority can differ. Keep region totals separate from years.')+
 table(['Region field','Released label','Records','Basis'],regions.map(r=>[e(r.region_column),e(r.region_name),num(r.n_rows),plain(r.count_basis)]))+
 (regions.length?cite('atlas_spatial_region_counts',name+' / region field and code'):'')+
 (remit.length?detail('Domain context only',table(['Region','Domain status','Expected remit'],remit.map(r=>[e(r.region_name),plain(r.coverage_status),plain(r.expected_remit)]))+cite('atlas_spatial_region_coverage',s.domain+' / region code')):''))+
 population(data.populations[name]);
}
function yearChart(values,years){
 if(years.length<2)return '';
 const peak=Math.max(...values.filter(r=>years.includes(r.group_value)).map(r=>Number(r.record_count)));
 if(!peak)return '';
 const bars=years.map(y=>{
  const count=values.find(r=>r.group_value===y).record_count;
  return '<div><span>'+e(y)+'</span><meter min="0" max="'+peak+'" value="'+Number(count)+'" aria-label="Records for '+e(y)+'"></meter><span>'+num(count)+'</span></div>';
 });
 return detail('Compare yearly record volumes',small('Released years only. Bar length is relative to the largest released year. Omitted years are unknown.')+'<div class="years">'+bars.join('')+'</div>');
}
const pairRow=r=>row(a(r.left+' ↔ '+r.right,'links',{pair:r.pair}),e(r.pair)+' · '+plain(r.cardinality),tag(r.status));
async function relationships(params){
 const data=await load('links'), code=params.get('pair');
 const intro=head('Resource relationships','Linkage','These are directional, all-time aggregates. No study join is authorised. Separate keys, event definitions, multiplicity and time windows need review.');
 if(!code)return intro+list(data.rows.map(pairRow));
 const pair=find(data.rows,r=>r.pair===code), prior=data.evidence.find(r=>r.id===code);
 const d=await load('sources'), left=find(d.resources,r=>r.id===pair.left),right=find(d.resources,r=>r.id===pair.right);
 let body=tag(pair.status)+' '+tag(pair.cardinality)+text('All time · no clinical window');
 if(pair.status==='published'){
  if(pair.cardinality==='no_matches')body+=note('No shared people were found in this all-time comparison. Both source populations were assessed.');
  if(pair.cardinality==='mixed_direction')body+=note('Records repeat on each side for different matched people. No matched person repeats on both sides.');
  body+=metrics(['Shared people',pair.shared],['People · '+(left.label||pair.left),pair.people_left],['People · '+(right.label||pair.right),pair.people_right]);
  for(const side of ['left','right']){
   const percent=Number(pair['coverage_'+side])*100, shown=percent.toFixed(2);
   const boundary=Number(shown)===0&&Number(pair.shared)>0?'Positive, below display precision':
    Number(shown)===100&&Number(pair['only_'+side])>0?'Below 100%, difference below display precision':'';
   body+=text(`<b>${e(pair[side])}</b> · ${num(pair.shared)} of ${num(pair['people_'+side])} people · <b>${boundary||shown+'%'}</b>`);
   if(!boundary)body+=`<progress max="100" value="${percent}" aria-label="Coverage on ${side}"></progress>`;
  }
  body+=note('This overlap cannot establish a shared clinical event or its sequence. Multiple records may belong to one person.');
 }else{
  const reason={
   requires_bridge:'The demographics bridge is unverified. No overlap is available.',
   budget_skipped:'The query budget prevented this assessment.',
   query_failed:'The comparison query failed.',
   empty_source:'One or both source populations were empty.',
   incomplete_keys:'The required keys were incomplete.',
   binding_mismatch:'The reviewed binding did not match the source.',
   source_unavailable:'A required source was unavailable.',
   invalid_evidence:'The evidence failed validation.',
   withheld_privacy:'Overlap is withheld for privacy.'
  };
  body+=note((reason[pair.status]||'Needs review. The required linkage has no published overlap.')+
    ' An unavailable count cannot establish zero overlap. Do not infer it from another pair.');
 }
 return intro+panel(left.label+' ↔ '+right.label,body+cite('relationship-coverage',pair.pair))+
 `<div class="grid">${[left,right].map(r=>panel(r.label,text(e(r.row_grain))+text(e(r.time_anchor))+links(chip('Open resource','resources',{id:r.id}),...r.sources.split(' | ').map(s=>chip(s,'source',{source:s}))))).join('')}</div>`+
 (prior?panel('Documented basis',text(e(prior.basis))+text(e(prior.scope))+cite('relationship-evidence',prior.id)):'')+
 panel('Other requirements',list(data.rows.filter(x=>x!==pair).map(pairRow)));
}
function practice(params){
 const cases=[
  ['Registry forms','Orchard.Stage','One person can have several forms. Stage was recorded on 100 of 120 forms. Among 80 registry people, 60 have recognised stage. Response counts are withheld.',
   'Which denominator describes the stage categories?',['120 forms','60 people with recognised stage','80 registry people'],1,
   'Use the 60 people with recognised stage. No linked treatment and response population is established. Ask the registry clinician to check eligibility.'],
  ['Laboratory results','Brook.Result','A reference dictionary lists a unit. The source reports numeric spelling, an unknown stored unit and an unverified collection date.',
   'What can be concluded about a pretreatment value?',['Use the reference unit','Use the first calendar year','Neither the unit nor timing is confirmed'],2,
   'Stop before conversion or defining baseline. Ask the laboratory owner about specimen and units and confirm the event date.'],
  ['Transfer task','Birch and Reed','Two fictional sources share 60 people at any time. Birch includes 100 people. Reed includes 150. Events have no confirmed order.',
   'Which claim is supported?',['60% of Birch also appear in Reed','60% of Reed also appear in Birch','Overlap confirms a later infection'],0,
   'The denominator is Birch. In the other direction the proportion is 40%. Neither direction identifies an event sequence or authorises a join.']
 ];
 const i=Number(params.get('task')||1)-1;
 if(!Number.isInteger(i)||!cases[i])throw Error();
 const [title,key,context,question,options,right,answer]=cases[i];
 const html=head('Training only','Fictional practice','All names and figures here are invented. No study records are loaded.')+
  links(...cases.map(([t],j)=>chip((j+1)+' · '+t,'practice',{task:j+1})))+
  panel(title,'<h3>'+key+'</h3>'+text(context)+'<fieldset data-exercise><legend>'+question+'</legend>'+
   options.map((o,k)=>'<label class="check"><input type="radio" name="choice" value="'+k+'">'+o+'</label>').join('')+
   '<button id="submit-exercise">Check decision</button></fieldset><div id="practice-result" role="status"></div>')+
  detail('How to use this exercise',text('Read the evidence, select one decision and check it before continuing.'))+
  panel('Five useful terms',facts([['Grain','What one row represents.'],['Denominator','The population a count or share refers to.'],['Withheld','Evidence is restricted. Never infer a hidden value.'],['Unavailable','The check cannot supply the answer.'],['Overlap','People represented on both sides. A study join still needs authorisation.']]))+
  links(chip('First visit','help',{page:'onboarding'}),chip('Worked studies','studies'));
 return {html,bind(){
  $('#submit-exercise').onclick=()=>{
   const value=$('input[name=choice]:checked');
   $('#practice-result').innerHTML=!value?text('Choose a decision first.'):Number(value.value)===right?
    note('Correct. '+answer)+(i<cases.length-1?chip('Next exercise','practice',{task:i+2}):chip('Finish practice','home')):
    note('Check what was measured, which population applies and what remains unknown. Try again.');
  };
 }};
}
function studyRoute(l){
 if(l.pair)return href('links',{pair:l.pair});
 if(l.descriptor)return href('test',{code:l.descriptor});
 return l.field?href('field',{source:l.source,field:l.field}):href('source',{source:l.source});
}
async function studies(params){
 const guides=await load('guides'),key=params.get('study');
 if(!key)return head('Study design','Worked studies','Use the evidence to plan a study and identify where further decisions are needed. No linked cohort or clinical effect has been estimated.')+
 list(guides.map((g,i)=>row(a(g.title,'studies',{study:g.key}),e(g.question),tag('Study '+(i+1)))))+(locked?note(restriction+'. Use clinical terms only. Keep all evidence on this screen. No copying, saving, printing or sharing.'):'')+links(chip('Fictional practice','practice'),chip('First visit','help',{page:'onboarding'}),chip('Check relationships','links'));
 const g=find(guides,r=>r.key===key),done=params.get('done')||'';
 const sources=await load('sources'), jobs=await load('jobs');
 const namedSources=unique(g.steps.flatMap(step=>step.links),'source');
 const timing=namedSources.map(source=>{
  const s=find(sources.rows,x=>x.source_name===source);
  return {s,layers:timeLayers(s,jobs),source};
 });
 const timeNote=timing.length?['','Year evidence for explicitly named sources. Clinical timing remains unverified.',
  ...timing.flatMap(({s,layers,source})=>[source+' · '+(s.date_column||'No date selected')+' · explore.html'+href('time',{source}),
   ...layers.map(layer=>layer.label+' · '+layer.message)])]:[];
 function stepEvidence(step){
  const entries=step.links.filter(l=>l.source).map(l=>{
   const src=find(sources.rows,x=>x.source_name===l.source),pop=sources.populations[l.source];
   const assessments=jobs.filter(j=>j.source===l.source&&j.field===l.field);
   return [l.field?fieldLink(l.source,l.field,l.source+'.'+l.field):sourceLink(l.source),
    e(src.row_grain||'Confirm row meaning')+' · Source records '+num(src.n_rows),
    pop?plain(pop.denominator)+' · '+num(pop.eligible)+' eligible records · '+num(pop.people)+' people':'Population unavailable',
    assessments.map(j=>a(j.module,'check',{id:j.id})+' '+tag(j.state)+' '+tag(j.screen)+' '+plain(j.review)).join('<br>')||
     (l.field?'Check field evidence':'Source context only')];
  });
  return table(['Exact evidence','Grain','Source population only','Assessment and release'],entries);
 }
 const absent=jobs.filter(j=>j.state==='field_absent'&&namedSources.includes(j.source));
 const question=g.disease||g.title;
 const tabs=g.steps.map(s=>s.tab||s.heading);
 const jump='<nav class="step-nav" aria-label="Steps in this question">'+tabs.map((label,i)=>'<button data-jump="'+(i+1)+'">'+(i+1)+' · '+e(label)+'</button>').join('')+'</nav>';
 const direct=g.steps.flatMap((s,i)=>s.links.filter(l=>l.descriptor||l.pair).map(l=>
  '<a class="chip" data-origin="'+(i+1)+'" href="'+e(studyRoute(l))+'">'+e(l.label)+' →</a>'));
 const html=head('Worked study · '+question,g.title,g.question)+jump+(direct.length?links(...direct):'')+
  (g.answer?panel('What the evidence supports',text(e(g.answer))+note(e(g.decision))):'')+
  (absent.length?detail('Absent identities in these sources · never substitute',list(absent.map(checkRow))):'')+note('These are protocol proposals. Marking a step records your progress only. Clinical meaning and linkage permissions stay unchanged.')+
  g.steps.map((s,i)=>'<section class="panel step" data-step="'+(i+1)+'" tabindex="-1"><h2>'+(i+1)+' · '+e(s.heading)+'</h2>'+
   (s.kind==='proposal'?tag('Study proposal'):s.kind==='evidence'?tag('Screened evidence'):tag('Documentary context'))+text(e(s.body))+
   links(...s.links.map(l=>'<a class="chip" href="'+e(studyRoute(l))+'">'+e(l.label)+'</a>'))+
   stepEvidence(s)+(s.citations.length?detail('Evidence trail',s.citations.map(c=>small(e(c))).join('')):'')+
   '<label class="check"><input type="checkbox" '+(done[i]==='1'?'checked':'')+'> Reviewed this step</label></section>').join('')+
(timing.length?detail('Year evidence for explicitly named sources',timing.map(({s,layers,source})=>a(source,'time',{source})+timeSummary(s,layers)).join('')):'')+
 panel('Feasibility note',text(locked?'Review on screen only. Copy, save and print are restricted.': 'Keep this note local. Use Copy only with a private clipboard and sync disabled. The relative link reopens these steps on this version of the atlas.')+
 `<textarea rows="9" readonly id="note" aria-label="Feasibility note"></textarea><div class="links">${locked?'':'<button id="copy">Copy note</button><button id="save">Save note</button>'}<a id="resume">Reopen checklist</a></div><p id="message" role="status"></p>`)+links(chip('All studies','studies'),chip('Review guidance','help'));
 return {html,bind(){
  activeStudy={question:g.question,disease:question,steps:tabs};
  const requested=params.get('step');
  if(requested!==null&&(!/^[1-9][0-9]*$/.test(requested)||Number(requested)>tabs.length))throw Error();
  for(const button of main.querySelectorAll('[data-jump]'))button.onclick=()=>{
   const target=main.querySelector('[data-step="'+button.dataset.jump+'"]');
   target.focus();target.scrollIntoView({block:'start'});
  };
  const checks=Array.from(main.querySelectorAll('input[type=checkbox]'));
  function update(){
   const bits=checks.map(c=>c.checked?'1':'0').join(''),route=href('studies',{study:key,done:bits});
   history.replaceState(history.state,'',route);
   $('#resume').href='explore.html'+route;
   $('#note').value=[...(locked?[restriction,'For local evidence review · '+X.decision.decision_sha256]:[]),g.title,g.question,...(g.answer?[g.answer,g.decision]:[]),'Local study proposal only. No person join authorised.',X.identity.join(' / '),'explore.html'+route,...g.steps.map((s,i)=>['',checks[i].checked?'[Reviewed]':'[Open]',s.heading,s.body,...s.citations,...s.links.map(l=>l.label+' · explore.html'+studyRoute(l))].join('\n')),...timeNote].join('\n');
   $('#message').textContent=checks.filter(c=>c.checked).length+' of '+checks.length+' reviewed. Evidence gaps remain.';
  }
  checks.forEach(c=>c.onchange=update);update();
  if(requested)requestAnimationFrame(()=>{
    if(activeStudy&&main.dataset.ready==='studies')main.querySelector('[data-jump="'+requested+'"]')?.click();
  });
  if(locked)return;
  $('#copy').onclick=async()=>{try{await navigator.clipboard.writeText($('#note').value);$('#message').textContent='Copied. Keep this note local.'}catch{$('#note').select();$('#message').textContent='The browser blocked clipboard access. Press Ctrl+C to copy the selection.'}};
  $('#save').onclick=()=>{
   const url=URL.createObjectURL(new Blob([$('#note').value],{type:'text/plain;charset=utf-8'}));
   const anchor=document.createElement('a');anchor.download='feasibility-note.txt';anchor.href=url;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
  };
 }};
}
async function help(params){
 const files=await load('help'), page=params.get('page')==='onboarding'?'onboarding':'manual';
 const html=head('Using this atlas','Help and onboarding')+(locked?note(restriction+'. Use clinical terms only. Keep all evidence on this screen. No copying, saving, printing or sharing.'):'')+links(chip('Fictional practice','practice'),chip('First visit','help',{page:'onboarding'}),chip('Reader manual','help',{page:'manual'}),chip('Try a study','studies'),chip(locked?'Evidence inventory':'Download evidence','downloads'))+
 `<label>Find a section<input type="search" id="manual-filter" autocomplete="off"></label><article id="manual" class="panel"></article>`+(locked?'':`<a download href="${page}.txt">Save plain text</a>`);
 return {html,bind(){
  const display=()=>{const q=norm($('#manual-filter').value);$('#manual').innerHTML=files[page].split(/\n\s*\n/).filter(t=>norm(t).includes(q)).map(t=>'<pre>'+e(t)+'</pre>').join('')||'No matching section.'};
  $('#manual-filter').oninput=display;display();
 }};
}
function downloads(){
 const k=X.contract;
 return head('Screened evidence',locked?'Evidence inventory':'Downloads',locked?'Files remain in the private source archive. Review the evidence here. No downloads are available.':'Keep these files local. Always use exact identities from the same run and build. Blank cells are unavailable.')+
 list(X.downloads.map(([file,title,desc,view])=>row(locked?`<strong data-held-file="downloads/${file}">${e(title)}</strong>`:`<a download href="downloads/${file}">${e(title)}</a>`,e(file)+' · '+e(desc),chip('Explore',view))))+
 panel('Release provenance',facts([['Contract',e(k.version)],['Collection',plain(X.outcomes.collection)],['Interpretation',plain(X.outcomes.interpretation)],['Original website',plain(X.outcomes.website)],['Internal packaging','Sign-off unknown'],['Minimum cell size',num(k.threshold)],['Numeric band minimum',num(k.numeric_people)]])+
 text(e(k.scope))+text(e(k.interpretation))+note('Minimum thresholds alone cannot authorise release. Do not reconstruct hidden values.')+
 detail('Collection digests',small('Software · '+e(k.collection.software_sha256))+small('Configuration · '+e(k.collection.configuration_sha256))))+
 (P.dictionary?`<a href="${e(P.dictionary)}#data">${locked?'Original evidence inventory':'Original evidence downloads'}</a>`:'');
}
async function missing(params){
 const matches=(await load('jobs')).filter(j=>j.source===params.get('source')&&j.field===params.get('field')&&j.state==='field_absent');
 if(matches.length!==1)throw Error();
 return check(new URLSearchParams({id:matches[0].id}));
}
// Document-only selection state. History holds opaque keys, never clinical text.
const journeys=new Map(), locations=new Map();
let inFlight, activeStudy;
function remember(map,x){
 const id=crypto.randomUUID();
 map.set(id,x);
 if(map.size>48)map.delete(map.keys().next().value);
 return id;
}
function currentSpot(link){
 return {url:location.hash||'#home',y:scrollY,state:history.state,
  anchor:[...main.querySelectorAll('a')].indexOf(link),href:link.getAttribute('href'),
  open:[...main.querySelectorAll('details')].map(d=>d.open)};
}
function track(link){
 const target=link.getAttribute('href');
 if(!target?.startsWith('#'))return;
 const prev=currentSpot(link);
 history.replaceState({...history.state,spot:remember(locations,prev)},'',location.href);
 const context=journeys.get(history.state?.journey);
 if(link.dataset.restore==='list'){
  inFlight={target,restore:locations.get(history.state?.fromList)};return;
 }
 if(link.dataset.restore&&context){
  inFlight={target,restore:context[link.dataset.restore]};
  return;
 }
 if(!/^#(field|time|test|tests|source|resources|links|check|checks|find|missing|reference)(\?|$)/.test(target))return;
 const step=link.closest('[data-step]')?.dataset.step||link.dataset.origin;

 const trip=activeStudy&&step?{...activeStudy,step,study:prev}:context&&{...context};
 if(!activeStudy&&link.closest('.compare-card')&&!trip){
  const origin=history.state?.fromList;
  if(origin&&locations.has(origin))inFlight={target,fromList:origin};
 }
 if(!trip&&['find','tests'].includes(main.dataset.ready)){
  inFlight={target,fromList:remember(locations,prev)};
 }
 if(!trip)return;
 if(link.closest('[data-result]')||link.closest('[data-owner]')){
  trip.selection=link.closest('[data-result]')?.dataset.result||link.closest('[data-owner]').dataset.source+' · '+link.closest('[data-owner]').dataset.field;
  trip.result=prev;
 }
 inFlight={target,journey:remember(journeys,trip)};
}
function startRoute(){
 const move=inFlight;
 inFlight=null;activeStudy=null;
 if(move?.target===location.hash){
  const state=move.restore?{...move.restore.state,spot:remember(locations,move.restore)}:
    move.fromList?{fromList:move.fromList}:{journey:move.journey};
  history.replaceState(state,'',location.href);
 }
}
function restoreSpot(){
 const spot=locations.get(history.state?.spot);
 if(!spot||spot.url!==(location.hash||'#home'))return false;
 const a=main.querySelectorAll('a')[spot.anchor];
 if(!a||a.getAttribute('href')!==spot.href)return false;
 main.querySelectorAll('details').forEach((d,i)=>d.open=!!spot.open[i]);
 a.focus({preventScroll:true});window.scrollTo(0,spot.y);return true;
}
function trail(){
 const key=history.state?.journey, trip=journeys.get(key);
 const origin=locations.get(history.state?.fromList);
 if(!trip&&origin)return '<aside class="trail"><a data-restore="list" href="'+e(origin.url)+'">← Return to filtered results</a></aside>';
 if(!trip)return (history.state?.fromList||key)?note('The study context expired. '+a('Choose a study again','studies')):'';
 const back=(id,label)=>'<a class="chip" data-restore="'+id+'" href="'+e(trip[id].url)+'">'+e(label)+'</a>';
 return '<aside class="trail" aria-label="Current question"><b>'+e(trip.disease)+' · '+e(trip.steps[trip.step-1])+'</b>'+
  text(e(trip.question))+ (trip.selection?small('Selected result · '+e(trip.selection)):'')+
  '<nav class="step-nav" aria-label="Related study steps">'+trip.steps.map((label,i)=>
   '<a href="'+e(trip.study.url+'&step='+(i+1))+'"'+(String(i+1)===trip.step?' aria-current="step"':'')+'>'+e(label)+'</a>').join('')+'</nav>'+
  links(back('study','← Back to '+trip.steps[trip.step-1]),trip.result&&trip.result.url!==location.hash?back('result','Return to comparison'):'')+'</aside>';
}
const marks=[
 '<circle cx="8" cy="8" r="5"/><circle cx="19" cy="16" r="6"/><circle cx="6" cy="21" r="3"/>',
 '<path d="M3 5v18h22M7 17l5-6 4 3 7-9"/><circle cx="12" cy="11" r="1.5"/><circle cx="23" cy="5" r="1.5"/>',
 '<circle cx="6" cy="6" r="3"/><circle cx="21" cy="14" r="4"/><circle cx="6" cy="22" r="3"/><path d="M9 7l9 5M9 21l9-5M6 9v10"/>'
];
const glyph=i=>'<svg width="28" height="28" aria-hidden="true" viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+marks[i%3]+'</svg>';
function questions(topics){
 return '<div class="questions" aria-label="Start here">'+topics.map(([id,disease,question,steps],i)=>
  '<a class="question" href="'+e(href('studies',{study:id}))+'"><span>'+glyph(i)+e(disease)+
  '</span><strong>'+e(question)+'</strong><span class="steps">'+steps.map(x=>e(x[1])).join(' · ')+'</span><span class="go">Explore study →</span></a>').join('')+'</div>';
}
async function diseases(){return head('Clinical workspaces','Diseases','Choose a question and follow it from population to evidence and limitations.')+questions(await load('topics'))}
function quickSearch(){
 return '<form id="quick" role="search"><label class="sr" for="home-query">Search clinical terms and exact names</label><input id="home-query" type="search" autocomplete="off" spellcheck="false" maxlength="160" placeholder="Term, code, source or field" aria-describedby="search-privacy"><button>Search</button></form>'+
  '<p id="search-privacy" class="small">English or Danish · Clinical terms only. Keep personal details out of searches.</p>';
}
function searchFor(value){
 const searchId=remember(queries,value);
 history.pushState({searchId},'','#find');
 render().then(()=>$('#query')?.focus());
}
const exploreLinks=()=>links(chip('Data landscape','landscape'),chip('Coverage over time','matrix'),chip('Relationships','links'));
function domains(data){
 const historical=$('#domain-map');
 return '<div class="domains">'+(historical?historical.innerHTML:unique(data.resources,'domain').map(d=>a(d,'resources',{domain:d})).join(''))+'</div>';
}
function catalogue(data){
 const byName=new Map(data.rows.map(x=>[x.source_name,x]));
 const cards=unique(data.resources,'domain').map(d=>{
  const group=data.resources.filter(r=>r.domain===d);
  return detail(d+' · '+group.length,group.map(r=>detail(r.label,text(e(r.role||r.row_grain||'Confirm the purpose with the source custodian.'))+
   r.sources.split(' | ').map(name=>{
    const v=byName.get(name),p=data.populations[name];
    if(!v)return small('Resource reference only. Confirm its source.');
    return '<div class="catalogue-row">'+sourceLink(name)+small(e(v.row_grain||'Row meaning unresolved')+' · '+(p?plain(p.denominator)+' · '+num(p.people)+' people':'Population unconfirmed'))+
      small('Time field · '+(v.date_column?fieldLink(name,v.date_column):'Unconfirmed')+' · '+plain(v.year_evidence||'unassessed'))+
      links(chip('Fields','find',{source:name,kind:'Field'}),chip('Coverage','time',{source:name}))+'</div>';
   }).join('')+a('Inspect resource and limits','resources',{id:r.id}))).join(''));
 });
 return '<section class="atlas-catalogue"><h2>Browse the data landscape</h2>'+small('Expand a domain, then a resource. Sources may overlap. People cannot be added across entries.')+
  '<div class="domain-list">'+cards.join('')+'</div></section>';
}
async function landscape(){
 const data=await load('sources');
 return head('Data landscape','Explore clinical data','Start with a domain or inspect a resource in the catalogue.')+
  domains(data)+exploreLinks()+links(chip('Tests & vitals','tests'),chip('Time & place','time'),chip('Registry review','review'),chip('Full terminology','reference'))+catalogue(data);
}
async function home(){
 const [topics,data]=await Promise.all([load('topics'),load('sources')]);
 const html='<section class="welcome"><p class="kicker">Clinical research · Feasibility</p><h1>Explore the '+e(P.title.replace(/\s+atlas$/i,''))+' data</h1>'+quickSearch()+'</section>'+
  '<section class="starts"><h2>What would you like to study?</h2>'+questions(topics)+'</section>'+
  '<section class="starts"><h2>Explore by clinical domain</h2>'+domains(data)+'</section>'+
  '<div class="overview">'+exploreLinks()+a('Try a fictional example →','practice')+'</div>'+catalogue(data)+
  ($('#previous-tools')?detail('Earlier tools and saved study routes',$('#previous-tools').innerHTML):'');
 return {html,bind(){
  $('#quick').onsubmit=event=>{event.preventDefault();searchFor($('#home-query').value)};
  for(const control of main.querySelectorAll('[data-term]'))control.onclick=ev=>{ev.preventDefault();searchFor(control.dataset.term)};
  document.documentElement.dataset.atlasReady='entry';
 }};
}
function oversight(){
 return head('Review','Evidence and release checks','Start with the exact source, field and assessment. Keep unresolved clinical interpretations open.')+
  links(chip('Assessment inventory','checks'),chip('Registry review','review'),chip('Evidence inventory','downloads'),chip('Reader manual','help'),chip('First visit','help',{page:'onboarding'}))+
  panel('Release information',facts([['Revision',e(X.identity[2])],['Collection',plain(X.outcomes.collection)],['Interpretation',plain(X.outcomes.interpretation)],['Access',plain(X.decision.state)]]))+
  note('Review the documentary definition, clinical meaning and permitted population before designing a study. A relationship never grants permission to join records.');
}
async function matrix(){
 const rows=await load('calendar');
 const years=[...new Set(rows.flatMap(r=>r[4].map(v=>v[0])))].sort();
 const label={observed:'Observed',label:'Label only',candidate:'Candidate',annual:'Annual'};
 const html=head('Data landscape','Coverage over time','Only released calendar labels appear. Each line is a separate assessment. A gap is unknown. A candidate year cannot establish event timing.')+
  links(chip('Time & place','time'),chip('Relationships','links'))+
  note('Regional availability describes the source inventory. It cannot establish residence, representativeness or the joint distribution of years and regions.')+
  '<label>Filter by source or field<input id="year-filter" type="search" autocomplete="off" spellcheck="false"></label><div id="calendar"></div>';
 return {html,bind(){
  function show(){
   const term=norm($('#year-filter').value);
   const entries=rows.filter(([name,col])=>norm(name+' '+col).includes(term)).map(([name,col,kind,state,bins])=>{
    const labels=new Map(bins);
    return [a(name,'time',{source:name})+small(e(col||'No date selected')),plain(kind)+'<br>'+tag(state),...years.map(y=>{
     const status=labels.get(y);
     return status?'<span class="year '+status+'" data-year="'+y+'" data-state="'+status+'">'+label[status]+'</span>':'<span aria-label="Unknown">—</span>';
    })];
   });
   $('#calendar').innerHTML=table(['Source and field','Assessment',...years],entries)||text('No matching sources.');
  }
  $('#year-filter').oninput=show;show();
 }};
}
const pages={home,landscape,diseases,matrix,oversight,practice,missing,find:search,sources,resources,source,field,time,checks,check,review,tests,test,reference,links:relationships,studies,help,downloads};
const navMap={resources:'sources',source:'sources',check:'oversight',checks:'oversight',review:'oversight',downloads:'oversight',help:'oversight',test:'landscape',tests:'landscape',reference:'landscape',field:'sources',find:'sources',matrix:'landscape',links:'landscape',time:'landscape'};
// Scrub incoming search text synchronously, including malformed and failed routes.
// The in-memory params survive for this render only.
function readRoute(){
 const [key,query='',extra]=location.hash.slice(1).split('?');
 const params=new URLSearchParams(query), clean=new URLSearchParams(params);
 if(extra!==undefined||params.getAll('q').length>1){
  history.replaceState(history.state,'','#invalid');
  return ['invalid',new URLSearchParams()];
 }
 if(clean.has('q')){
  clean.delete('q');
  history.replaceState(history.state,'','#'+key+(clean.size?'?'+clean:''));
 }
 return [key,params];
}
let epoch=0;
async function render(){
 if(location.hash==='#content')history.replaceState(null,'','#find');
 const [key,params]=readRoute(),view=key||(location.pathname.endsWith('/DALYCARE_atlas.html')?'home':'find'),generation=++epoch;
 startRoute();
 main.removeAttribute('data-ready');main.innerHTML='<p role="status">Reading local evidence…</p>';
 for(const item of document.querySelectorAll('header nav a')){
  if(item.hash==='#'+(navMap[view]||view))item.setAttribute('aria-current','page');else item.removeAttribute('aria-current');
 }
 try{
  if(!Object.hasOwn(pages,view))throw Error();
  const result=await pages[view](params);
  if(generation!==epoch)return;
  main.innerHTML=trail()+(typeof result==='string'?result:result.html);
  result.bind?.(params,view);
  main.dataset.ready=view;
 }catch{
  if(generation!==epoch)return;
  main.innerHTML='<p role="alert">Check the local evidence files or try again.</p>'+head('Unavailable','Evidence could not be matched','Check the exact source, field and build. Keep all reader files together.')+links(chip('Choose a measurement again','tests'),chip('Search the directory','find'));
  main.dataset.ready='error';
 }
 document.title=main.querySelector('h1').textContent+' · '+P.title;
 if(!restoreSpot()){main.focus({preventScroll:true});window.scrollTo(0,0)}
}
main.addEventListener('click',ev=>{
 const l=ev.target.closest('a');
 if(l?.hash.startsWith('#reference?q='))referenceOpen=true;
 if(l&&!ev.ctrlKey&&!ev.metaKey&&!ev.shiftKey&&!ev.defaultPrevented)track(l);
});
$('#home').href=P.dictionary?P.home:'#home';$('#home span').textContent=/atlas$/i.test(P.title)?P.title:P.title+' Atlas';
$('#release').textContent='Reader '+X.identity[2]+' · Offline';
$('#provenance').textContent='Run '+X.identity[0]+' · Build '+X.identity[1]+' · Reader '+X.identity[2];
$('header nav').innerHTML=Object.entries(tabs).map(([v,t])=>v==='home'&&P.dictionary?'<a href="'+e(P.home)+'">Home</a>':a(t,v)).join('')+a('Search','find');
$('.skip').onclick=ev=>{ev.preventDefault();main.focus();main.scrollIntoView()};
window.addEventListener('hashchange',render);
render();

})();
