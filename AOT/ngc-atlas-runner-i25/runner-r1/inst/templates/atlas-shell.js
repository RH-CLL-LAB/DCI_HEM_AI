(function(window,document){
 'use strict';
 const directory=window.DALYCARE_DIRECTORY,index=window.DALYCARE_SEARCH,reader=window.DALYCARE_OUTPUTS;
 const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 let epoch=0,controller=null,activeRoute=null,referencePage=0,referenceQuery='';
 const el=id=>document.getElementById(id),state=(text,error=false)=>{el('load-state').textContent=text;el('load-state').setAttribute('role',error?'alert':'status');};
 function route(){
  const [fragment='',query='',...suffix]=window.location.hash.replace(/^#/,'').split('?'),[tab='overview',sub='overview-summary']=fragment.split('/');
  const p=new URLSearchParams(query),search=new URLSearchParams(window.location.search);
  // Keep duplicates visible until both parts of the URL have been checked.
  for(const [k,v] of search)p.append(k,v);
  const result={tab:p.get('qaTab')||p.get('tab')||tab,sub:p.get('qaSub')||p.get('sub')||sub,p,source:p.get('source')||'',field:p.get('field')||'',item:p.get('item')||'',q:p.get('qaSearch')||p.get('search')||p.get('q')||'',g:p.has('g')?p.get('g'):p.get('qaSearch')||p.get('search')||p.get('q')||''};
  const pins=['run','build'],pinned=pins.some(k=>p.has(k)),detail=['descriptor','value_column'];
  const measurement=detail.some(k=>p.has(k))||/^current_(?:[a-f0-9]+_){3}[a-f0-9]+$/i.test(result.item)||
     p.get('table')==='semantic_dictionary'&&p.has('item');
  if(['table','source','field','item',...detail,...pins].some(k=>p.getAll(k).length>1)||
     suffix.length||/[=&]/.test(fragment)){
   result.invalid='The selector is duplicated or conflicting.';return result;
  }
  if(pinned||measurement){
   // A legacy measurement link has only table, source, field and ID.
   const keys=['table',...(pinned?pins:[]),...(measurement?['source','field','item',...(pinned?detail:[])]:
     ['source','field'].filter(k=>p.has(k)))];
   if(search.size&&window.location.hash||keys.some(k=>!p.get(k)?.trim()||/[\u0000-\u001f\ufffd]/.test(p.get(k)))||
      [...p.keys()].some(k=>!keys.includes(k)&&k!=='from')||p.getAll('from').length>1||
      result.field&&!result.source||measurement&&p.get('table')!=='semantic_dictionary'){
    result.invalid='The selector is incomplete or conflicting.';
   }else if(pinned&&(p.get('build')!==directory.build_id||p.get('run')!==directory.run_id))result.invalid='The run or build differs from this export.';
   else if(!directory.tables.some(t=>t.id===p.get('table'))||
      result.source&&!index.sources.includes(result.source)&&!directory.sources?.some(r=>r.table_name===result.source))result.invalid='Unknown table or source.';
   else if(measurement)result.measurement={item:result.item,descriptor:p.get('descriptor'),value_column:p.get('value_column')};
   else result.pinned=true;
   return result;
  }
  if(!result.field&&/^current_[0-9a-f]+_[0-9a-f]+$/.test(result.item)){try{const pair=result.item.slice(8).split('_').map(s=>decodeURIComponent(s.match(/../g).map(v=>'%'+v).join('')));if(index.sources.includes(pair[0])&&index.fields.some(f=>index.sources[f[0]]===pair[0]&&f[1]===pair[1])){result.source=pair[0];result.field=pair[1];}}catch{}}
  if(result.tab==='registries'){
   const registry=({'reg-damyda':'RKKP_DaMyDa','reg-lyfo':'RKKP_LYFO','reg-cll':'RKKP_CLL'})[result.sub];
   if(registry&&result.source&&result.source!==registry)result.error='The requested source does not match this registry.';
   if(!result.source)result.source=registry||'';
   const theme=p.get('theme');
   if(theme&&(!['stage','baseline','treatment','response','workup','sites'].includes(theme)||theme==='sites'&&result.source!=='RKKP_LYFO'))result.error='Unrecognised registry theme. Choose a listed theme.';
  }
  if(!result.field&&result.source&&index.fields.some(f=>index.sources[f[0]]===result.source&&f[1]===result.item))result.field=result.item;return result;}
 // Typed queries, open panels and focus bookmarks stay in this document.
 // Only an opaque key is attached to a visit. Native links still work in new tabs.
 const visits=new Map();
 let visit={},sequence=0;
 function bookmark(data){
  const slot=window.crypto?.randomUUID?.()||String(++sequence);
  if(visits.size>=64)visits.delete(visits.keys().next().value);
  visits.set(slot,data);
  return slot;
 }
 function returnUrl(){
  const name=window.location.pathname.split('/').pop(),p=new URLSearchParams(window.location.search);
  const [hash,args]=window.location.hash.split('?'),h=new URLSearchParams(args);
  for(const params of [p,h])params.delete('from');
  return (/^DALYCARE_(?:clinical|outputs|atlas)\.html$/.test(name)?name:'DALYCARE_clinical.html')+(p.size?'?'+p:'')+hash+(h.size?'?'+h:'');
 }
 function safeReturn(value){return typeof value==='string'&&/^DALYCARE_(?:clinical|outputs|atlas)\.html(?:[?#].*)?$/.test(value)?value:'';}
 function focusOn(node,y){
  if(!node?.focus)return;
  for(let d=node.closest('details');d;d=d.parentElement.closest('details'))d.open=true;
  node.focus({preventScroll:true});
  if(y!=null)window.scrollTo(0,y);
  const box=node.getBoundingClientRect();
  if(box.top<6||box.bottom>window.innerHeight-6)node.scrollIntoView({block:box.height>window.innerHeight/2?'start':'center'});
 }
 function sections(){return Array.from(el('evidence').querySelectorAll('details'));}
 function panelName(d){return d.querySelector(':scope > summary')?.textContent;}
 function follow(event){
  const a=event.target.closest('a');
  if(!a||event.defaultPrevented||event.button||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||a.target||a.hasAttribute('download'))return;
  if(a.id==='field-return-link'&&visit.parent&&visits.has(visit.parent)){
   event.preventDefault();window.history.back();return;
  }
  const area=a.closest('#search-results,#task-content,#detail-content,#route-content');
  if(!area||!activeRoute||!/^DALYCARE_(outputs|clinical)\.html[?#]/.test(a.getAttribute('href')))return;
  const next=new URL(window.location.href);
  next.search=a.search;
  next.hash=a.hash;
  const spot={origin:window.location.href,area:area.id,href:a.href,index:Array.from(area.querySelectorAll('a')).indexOf(a),
   panels:sections().map(d=>[panelName(d),d.open]),y:window.scrollY};
  try{
   const parent=bookmark({...visit,spot}),slot=bookmark({parent,back:returnUrl(),label:area.id==='search-results'?'field search results':el('route-title').textContent});
   window.history.replaceState({slot:parent},'');
   window.history.pushState({slot},'',next);
  }catch{return;}
  event.preventDefault();
  navigate();
 }
 document.addEventListener?.('click',follow);
 function restore(selected){
  if(!window.requestAnimationFrame)return;
  const {spot}=visit;
  let node;
  if(spot&&spot.origin===window.location.href){
   const candidate=el(spot.area).querySelectorAll('a')[spot.index],panels=sections();
   if(candidate?.href!==spot.href)return;
   if(spot.panels.length===panels.length&&panels.every((d,i)=>spot.panels[i][0]===panelName(d)))panels.forEach((d,i)=>d.open=spot.panels[i][1]);
   node=candidate;
   node.setAttribute('aria-current','true');
  }else if(visit.parent)node=el('field-return-link');
  if(node)window.requestAnimationFrame(()=>{if(node.isConnected&&selected===activeRoute)focusOn(node,spot?.y);});
 }
 el('skip-evidence').onclick=event=>{
  event.preventDefault();
  const fields=el('topic-fields');
  focusOn(['search-results','detail-content'].map(el).find(n=>n.textContent.trim())||
   (fields?.closest('details')?.open&&fields.querySelector('a')?fields:null)||
   el('find-table')?.closest('details[open]')?.querySelector('input')||el('task-content'));
 };
 function fieldLink(source,field,from=returnUrl(),table='column_profiles'){return 'DALYCARE_outputs.html?'+new URLSearchParams({table,source,field,from:safeReturn(from)});}
 function contextLinks(source,field=''){
  if(!source)return '';
  const from=returnUrl(),link=(view,label)=>'<a href="DALYCARE_outputs.html?'+esc(new URLSearchParams({view,source,from}))+'">'+label+' · '+esc(source)+'</a>';
  const current=(directory.sources||[]).find(r=>r.table_name===source);
  return '<section data-audit><h3>Check the source · '+esc(source)+'</h3><p>Collection · '+esc(current?.load_status?.replaceAll('_',' ')||'Status unavailable')+'</p>'+
   (field?'<p>Source coverage does not date this field. Confirm the event, population and recording window with the source owner. Ask the custodian to verify the linkage key and eligible population before combining records.</p>':'')+
   '<nav class="answer-actions" aria-label="Evidence context">'+link('fields','Source fields')+link('timeplace','Years and regions')+'</nav></section>';
 }

 function findFields(q,source=''){
  const needle=String(q||'').trim().toLowerCase();
  return index.fields.filter(([id,field,label])=>{
   const name=index.sources[id];
   if(source&&name!==source)return false;
   if(!needle)return true;
   return needle.includes('.')?[name+'.'+field,field,name].some(s=>s.toLowerCase()===needle):
    [name,field,label].some(v=>String(v||'').toLowerCase().includes(needle));
  });
 }
 function renderFields(rows,page=0,target='search-results'){
  if(!page&&visit.pages?.[target])page=visit.pages[target];
  page=Math.min(page,Math.max(0,Math.ceil(rows.length/50)-1));
  visit.pages={...visit.pages,[target]:page};
  const selected=rows.slice(page*50,(page+1)*50);
  const list=el(target);
  list.tabIndex=-1;
  list.innerHTML=(!rows.length?'<p>No matching exact field names or reviewed labels in this search. This does not establish that the resource or observations are absent. Try one term or check the source.field spelling.</p>':'')+
   '<p class="scope">'+(target==='search-results'?'All sources · ':'')+rows.length+' exact fields · '+(rows.length?page*50+1:0)+'–'+Math.min((page+1)*50,rows.length)+'</p>'+
   selected.map(([id,field,label])=>{
    const name=esc(index.sources[id]+'.'+field);
    return '<div class="field-row"><a data-result="'+name+'" href="'+esc(fieldLink(index.sources[id],field))+'">'+(label?esc(label)+' · ':'')+'<code>'+name+'</code></a></div>';
   }).join('')+(page?'<button data-previous-fields>Previous fields</button>':'')+(rows.length>(page+1)*50?'<button data-more-fields>Next 50 fields</button>':'');
  const turn=n=>{visit.pages[target]=n;renderFields(rows,n,target);focusOn(list);};
  const more=list.querySelector('[data-more-fields]'),prev=list.querySelector('[data-previous-fields]');
  if(more)more.onclick=()=>turn(page+1);
  if(prev)prev.onclick=()=>turn(page-1);
 }
 function begin(){epoch++;controller?.abort();reader.cancel();controller=new AbortController();return {epoch,signal:controller.signal};}
 function current(task){return task.epoch===epoch&&!task.signal.aborted;}
 const supplied=t=>['available','limited'].includes(t.status);
 function tableLinks(ids,source=activeRoute?.source||''){
  return ids.map(id=>directory.tables.find(t=>t.id===id)).filter(Boolean).map(t=>{
   const title=esc(t.title),status=esc(t.status.replaceAll('_',' ')),available=supplied(t);
   const query=new URLSearchParams({table:t.id,source,from:returnUrl()});
   const csv=available&&t.represented_row_count>0&&t.id!=='npu_reference_search';
   return '<article data-table="'+esc(t.id)+'"><h3>'+title+'</h3><p><code>'+esc(t.id)+'</code> · '+status+
    (available?' · '+esc(t.represented_row_count)+' screened rows in the full export':' · No screened evidence supplied')+
    '</p><a href="DALYCARE_outputs.html?'+esc(query)+'">Inspect evidence'+(available?'':' status')+' · '+title+'</a>'+
    (csv?' · <a download href="downloads/'+esc(t.id)+'.csv">Complete CSV · '+title+'</a>':'')+'</article>';
  }).join('')||'<p>No matching evidence table was listed. Ask the source owner about collection.</p>';
 }
 function tableFilter(){
  const field=el('find-table'),list=el('table-list');
  if(!field||!list)return;
  const apply=()=>{
   const needle=field.value.trim().toLowerCase().replace(/\.csv$/,'');
   let count=0;
   for(const row of list.querySelectorAll('article')){
    row.hidden=!row.textContent.toLowerCase().includes(needle);
    if(!row.hidden)count++;
   }
   el('table-count').textContent=count+' of '+directory.tables.length+' tables listed'+(!count?' · Try the table name or identifier.':'');
  };
  field.value=visit.filter??activeRoute.q;
  field.oninput=()=>{visit.filter=field.value;apply();};
  apply();
 }
 function noMeasurement(reason,source,field){
  const browse=new URLSearchParams({table:'semantic_dictionary'});
  if(source)browse.set('source',source);
  if(field)browse.set('field',field);
  document.title=el('route-title').textContent='Check the measurement selection';
  el('detail-content').innerHTML='<p>'+esc(reason)+'</p><p><a href="DALYCARE_outputs.html?'+esc(browse)+'">Browse broader definitions without this selection</a></p>';
  state('No exact measurement verified. '+reason,true);
  document.documentElement.dataset.atlasReady='route';
 }
 function noCitation(reason){
  document.title=el('route-title').textContent='Check the citation';
  el('detail-content').innerHTML='<p>'+esc(reason)+'</p><p><a href="DALYCARE_outputs.html">Browse data tables without this selection</a></p>';
  state('No exact citation verified. '+reason,true);document.documentElement.dataset.atlasReady='route';
 }
 async function showTable(id,q='',source='',field='',page=0,offset=null,explicitFull=false,criteria={},previous=[],move=false){
  const task=begin(),detail=el('detail-content');
  detail.innerHTML='';state('Loading screened evidence…');
  try{const table=await reader.ensureDescriptor(id);if(!current(task))return;
   if(!supplied(table)){
    if(criteria.measurement)return noMeasurement('This export has no measurement table available.',source,field);
    detail.innerHTML='<article data-primary-answer><h2>'+esc(table.title)+'</h2><p><strong>No evidence supplied</strong> · '+esc(table.reason||table.status.replaceAll('_',' '))+'</p>'+
     '<p>This table cannot establish zero observations. Ask the source owner which records and dates were assessed.</p></article>'+contextLinks(source,field);
    state('Table unavailable · '+table.status.replaceAll('_',' '));
    if(move)focusOn(detail);
    return;
   }
   const result=await reader.scanTable(id,q,page,p=>{if(current(task))state('Searching screened rows: '+p.scanned_rows+' / '+p.total_rows);},task.signal,{...criteria,source,field,offset,explicitFull});if(!current(task))return;
   if(criteria.measurement&&result.rows.length!==1)return noMeasurement('The identifier and fields do not resolve to one definition in this export.',source,field);
   if(criteria.pinned&&field&&(result.reference_context||result.complete&&result.total_matches===0))return noCitation('The cited field cannot be verified in this table and source.');
   if(id==='npu_reference_search'){referenceQuery=q;referencePage=page;}
   visit.scan=[id,q,source,field,page,offset,explicitFull,criteria,previous];
   window.DALYCARE_TOPIC.renderTable({table,result,source,field,criteria,esc,format:reader.formatValue,target:detail});
   const next=detail.querySelector('[data-next]');if(next)next.onclick=()=>showTable(id,q,source,field,page+1,result.next_offset,explicitFull,criteria,[...previous,offset],true);
   if(previous.length){
    const prev=document.createElement('button');
    prev.textContent='Previous page';
    prev.onclick=()=>showTable(id,q,source,field,page-1,previous.at(-1),explicitFull,criteria,previous.slice(0,-1),true);
    detail.append(prev);
   }
   if(!result.complete){detail.innerHTML+='<p>Only part of this source-scoped table has been inspected. Remaining rows have not been searched.</p><button id="full-scoped-search">Search the complete table for this source and field</button>';el('full-scoped-search').onclick=()=>showTable(id,q,source,field,0,null,true,criteria,[],true);}
   if(move)focusOn(detail);
   state((result.complete?'Complete: ':'Partial search: at least ')+result.total_matches+' matching screened rows'+(result.complete?'':' in '+result.scanned_rows+' inspected rows'));return result;
  }catch(error){if(current(task)){state('Load failed. '+error.message,true);detail.innerHTML='<button id="retry-load">Retry this table</button>';el('retry-load').onclick=()=>showTable(id,q,source,field,page,offset,explicitFull,criteria,previous,true);}}
 }
 async function searchReference(q,page=0,move=false){
  el('search-results').innerHTML='';
  delete visit.search;delete visit.definition;
  referencePage=page;referenceQuery=q;
  return showTable('npu_reference_search',q,'','',page,null,false,{},[],move);
 }
 async function showDefinition(row,move=false){
  el('search-results').innerHTML='';
  delete visit.search;
  const task=begin(),detail=el('detail-content');
  detail.innerHTML='';state('Loading exact NPU definition…');
  try{
   const table=await reader.ensureDescriptor('npu_display_dictionary');if(!current(task))return;
   const definition=await reader.npuDefinition(row);if(!current(task))return;
   const source=activeRoute?.source||'';
   window.DALYCARE_TOPIC.renderTable({table,result:{rows:[definition],total_matches:1,reference_context:!!source},source,esc,format:reader.formatValue,target:detail});
   visit.definition=row;
   state('Complete: reference definition '+row.code+(definition.status==='reviewed_legacy_reference'?' · legacy fallback':''));
  }catch(error){
   if(!current(task))return;
   state('Definition load failed: '+error.message,true);
   detail.innerHTML='<p>This definition could not be loaded. The search result does not establish observed usage.</p><button id="retry-definition">Retry this definition</button>';
  }
  detail.innerHTML+='<button id="back-reference">Back to reference results</button>';
  const retry=detail.querySelector('#retry-definition');
  if(retry)retry.onclick=()=>showDefinition(row,true);
  el('back-reference').onclick=async()=>{
   const result=await searchReference(referenceQuery,referencePage);
   const i=result?.rows.findIndex(r=>r.code===row.code);
   if(i>=0)focusOn(detail.querySelector('[data-definition="'+i+'"]'));
  };
  if(move)focusOn(detail);
 }
 const modules=new Map();
 function moduleScript(name,valid){if(modules.has(name))return modules.get(name);const promise=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src=name;const timer=setTimeout(()=>done(new Error('Module load timeout; retry available')),15000);function done(error){clearTimeout(timer);script.remove();if(error){modules.delete(name);reject(error);}else resolve();}script.onload=()=>done(valid()?null:new Error('Module build or registration mismatch'));script.onerror=()=>done(new Error('Module failed to load'));document.head.appendChild(script);});modules.set(name,promise);return promise;}
 async function loadTopic(route){if(!window.DALYCARE_TOPIC){const style=document.createElement('link');style.rel='stylesheet';style.href='atlas-topic.css';document.head.appendChild(style);await moduleScript('atlas-topic.js',()=>!!window.DALYCARE_TOPIC);}const key=window.DALYCARE_TOPIC.selection(route);await moduleScript('atlas-route-'+key+'.js',()=>!!window.DALYCARE_ROUTE_GROUPS?.[key]);if(route.tab==='clinical'||/imaging|microbiology|pathology|biobank/.test(route.sub))await moduleScript('DALYCARE_membership.js',()=>window.DALYCARE_MEMBERSHIP?.build_id===directory.build_id);}
 async function navigate(){
  const task=begin(),selected=activeRoute=route();
  visit=visits.get(window.history.state?.slot)||{};
  const back=el('field-return-link'),from=safeReturn(visit.back||selected.p.get('from'));
  back.hidden=!from;
  if(from){back.href=from;back.textContent='Back to '+(visit.label||'previous selection');}
  el('detail-content').innerHTML='';el('search-results').innerHTML='';el('task-content').innerHTML='';el('route-content').innerHTML='';
  state('Loading topic…');
  try{
   if(selected.invalid){
    if(selected.p.get('table')==='semantic_dictionary'&&selected.p.has('item'))return noMeasurement(selected.invalid,selected.source,selected.field);
    return noCitation(selected.invalid);
   }
   if(selected.error){
    document.title=el('route-title').textContent='Check the registry selection';
    el('detail-content').innerHTML='<p><a href="DALYCARE_clinical.html#registries/reg-overview">Choose a registry</a></p>';
    state(selected.error,true);document.documentElement.dataset.atlasReady='route';return;
   }
   await loadTopic(selected);if(!current(task))return;
   const global=visit.search??activeRoute.g;
   const searched=visit.search!==undefined||global&&!reader.npuCode(activeRoute.item||activeRoute.q);
   el('search-query').value=global;
   el('field-search-tools').open=!!searched||!selected.source&&!selected.field&&!selected.p.get('table')&&!selected.item&&
    (selected.sub==='lab-npu'||selected.p.get('view')==='fields'||selected.sub==='overview-summary'&&!/DALYCARE_outputs/.test(window.location.pathname));
   window.DALYCARE_TOPIC.render({route:activeRoute,directory,index,esc,tableLinks,renderFields,findFields,target:el('route-content'),title:el('route-title')});
   const refs=el('i25-terms-panel');
   if(refs){
    const pathology=selected.sub==='lab-pathology', raw=selected.item||selected.q||'';
    const npu=/^NPU[0-9]{4,5}$/.test(raw);
    const query=npu||pathology&&/^[MEFPSTJÆ][A-ZÆØÅ0-9]{5}$/u.test(raw)?'&code='+encodeURIComponent(raw):'';
    refs.hidden=!(pathology||selected.sub==='lab-npu'||npu||/^npu_/.test(selected.p.get('table')||''));
    const link=refs.querySelector('a');
    link.href='reference/index.html#system='+(pathology&&!npu?'DK-PATO':'IFCC-NPU')+query;
    link.textContent=pathology&&!npu?'Check dated Danish pathology definitions':'Check current IFCC definitions';
   }
   document.title=el('route-title').textContent+' · DALY-CARE';
   tableFilter();
   if(searched)renderFields(findFields(global));
   state('Ready · '+index.fields.length+' fields searchable across all sources');document.documentElement.dataset.atlasReady='route';
   if(visit.spot&&visit.spot.origin===window.location.href&&visit.scan){
    const definition=visit.definition;
    await showTable(...visit.scan);
    if(definition&&activeRoute===selected)await showDefinition(definition);
    return;
   }
   const table=activeRoute.p.get('table');if(table){
    if(selected.q&&!(table==='npu_reference_search'&&reader.npuCode(selected.q))){el('detail-content').innerHTML='<p>Search requested: <strong>'+esc(selected.q)+'</strong>. Search the complete screened table on demand.</p><button id="start-table-search">Search table</button>';el('start-table-search').onclick=()=>showTable(table,selected.q,selected.source,selected.field);state('Ready: exact field matches shown; full table search requires Search table.');}
    else if(table==='column_profiles'&&selected.source&&selected.field)await showField(selected);else await showTable(table,selected.q,selected.source,selected.field,0,null,false,{measurement:selected.measurement,pinned:selected.pinned});
   }
   else if(activeRoute.field&&activeRoute.source)await showField(activeRoute);
   else if(reader.npuCode(selected.item||selected.field||selected.q)){
    const code=reader.npuCode(selected.item||selected.field||selected.q);
    if(selected.item&&selected.q&&reader.npuCode(selected.q)!==code){state('Conflicting NPU selectors.',true);return;}
    const result=await searchReference(code);
    if(activeRoute===selected&&selected.item&&result?.total_matches===1)await showDefinition(result.rows[0]);
   }
   else if(/^npu\d/i.test(selected.item||selected.q))state('Incomplete NPU code. Use four or five digits.',true);
   else await showClinical(activeRoute);
  }catch(error){if(current(task))state('Route load failed: '+error.message,true);}
  finally{if(activeRoute===selected)restore(selected);}
 }
 async function showField(selected){
  // Only legacy links without a table infer an assessment. A record profile has a different denominator.
  if(!selected.p.has('table')&&/^RKKP_/.test(selected.source)&&directory.tables.some(t=>t.id==='registry_field_summaries')){const task={epoch},table=await reader.ensureDescriptor('registry_field_summaries');if(task.epoch!==epoch)return; if(table.shards?.some(s=>s.fields?.some(p=>p[0]===selected.source&&p[1]===selected.field)))return showTable(table.id,'',selected.source,selected.field);}
  const matches=index.fields.filter(([id,field])=>index.sources[id]===selected.source&&field===selected.field);
  if(matches.length!==1){
   el('detail-content').innerHTML='<p role="alert">Could not verify this exact source and field together. Check the original spelling or browse the field directory.</p>';
   state('No unique field identity in this directory.',true);
   return;
  }
  if(directory.sources?.some(r=>r.table_name===selected.source&&r.load_status==='metadata_only')){
   el('detail-content').innerHTML='<article data-primary-answer><h2>'+esc(selected.source+'.'+selected.field)+'</h2><p><strong>Metadata only.</strong> The schema lists the field. Its name cannot establish a recorded value or zero observations.</p></article>'+contextLinks(selected.source,selected.field);
   state('Field identified · Record availability unknown.');
   return;
  }
  return showTable('column_profiles','',selected.source,selected.field,0,null,false,{pinned:selected.pinned});
 }
 async function showClinical(selected){const key=window.DALYCARE_TOPIC.selection(selected),has=id=>directory.tables.some(t=>t.id===id);let id='',source=selected.source,criteria={};
  if(key==='registries'&&source){id='registry_field_summaries';const theme=selected.p.get('theme');if(theme){state('Loading reviewed registry theme…');await reader.registryResource();if(activeRoute!==selected)return;const topic={stage:'stage',baseline:'laboratory',treatment:'treatment',response:'response'}[theme];criteria.fields=window.DALYCARE_REGISTRY_V2_RESOURCE.fields.filter(f=>f.table_name===source&&(topic?f.topic===topic:theme==='workup'?/genetic|workup|cyto|fish/i.test(f.topic):/site/i.test(f.topic))).map(f=>f.source_column);}}
  else if(key==='vitals'&&!selected.p.get('measurement')){id='semantic_dictionary';source='SP_VitaleVaerdier';}
  else if(key==='laboratory'&&selected.sub==='lab-npu')id='lab_npu_code_coverage';
  else if(key==='timeplace'&&source)id='atlas_temporal_coverage';
  if(id&&has(id))await showTable(id,'',source,'',Math.max(0,Number(selected.p.get('page')||1)-1),null,false,criteria);
 }
 window.DALYCARE_SHELL={route,findFields,fieldLink,contextLinks,showTable,showDefinition,searchReference,renderFields,returnUrl};
 if(!directory||directory.schema_version!==2||!index||index.schema_version!==1||index.build_id!==directory.build_id||!Array.isArray(index.sources)||!Array.isArray(index.fields)||!index.fields.every(f=>Array.isArray(f)&&typeof index.sources[f[0]]==='string'&&typeof f[1]==='string')){state('Directory unavailable or from another build. Keep the complete export together.',true);return;}
 if(directory.synthetic_validation)el('fixture-notice').textContent='SYNTHETIC VALIDATION DATA — not DALY-CARE results';
 el('run-identity').textContent='Run · '+(directory.run_id||'Not supplied');
 if(window.matchMedia){
  const narrow=window.matchMedia('(max-width: 760px)');
  const menu=()=>{el('atlas-menu').open=!narrow.matches;};
  menu();narrow.addEventListener?.('change',menu);
 }
 const exactReferenceCode=reader.npuCode;
 function searchFields(){
  begin();
  const q=el('search-query').value,rows=findFields(q);
  visit.search=q;
  visit.pages={...visit.pages,'search-results':0};
  renderFields(rows);
  const code=exactReferenceCode(q);
  if(!rows.length&&code){
   const query=new URLSearchParams({q:code,g:'',item:code,source:activeRoute?.source||'',from:returnUrl()});
   el('search-results').innerHTML+='<p><a href="DALYCARE_clinical.html#laboratory/lab-npu?'+esc(query)+'">Open '+code+' reference definition</a>. Reference lookup is separate from observed laboratory usage.</p>';
  }
  state('Complete: all '+index.fields.length+' field identities searched · '+rows.length+' matches');
  focusOn(el('search-results'));
 }
 el('field-search-button').onclick=searchFields;
 el('field-search').onsubmit=async event=>{event.preventDefault();const code=exactReferenceCode(el('search-query').value);if(!code){searchFields();return;}const selected=activeRoute,result=await searchReference(code,0,true);if(activeRoute===selected&&result?.total_matches===1)await showDefinition(result.rows[0],true);};
 el('reference-search').onclick=()=>searchReference(el('search-query').value,0,true);
 window.addEventListener('hashchange',navigate);window.addEventListener('popstate',navigate);navigate();
})(window,document);
