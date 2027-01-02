// Read only this site's screened output tables. The ordinary Atlas reader owns
// script loading, run/build binding, shard checks and the registry policy guard.
(function(){
'use strict';
const fields='registry_field_summaries',terms='npu_reference_search',dictionary='npu_display_dictionary';
const present=s=>typeof s==='string'&&!!s.trim();
function requireOK(ok){if(!ok)throw new Error('Unverified evidence');}
function identity(e,d,query){
  if(e?.schema_version!==1||d?.schema_version!==2||!present(e.run_id)||!present(e.build_id)||
     d.run_id!==e.run_id||d.build_id!==e.build_id||typeof e.synthetic_validation!=='boolean'||
     d.synthetic_validation!==e.synthetic_validation||!Array.isArray(d.tables)||
     !Number.isSafeInteger(d.minimum_cell_count)||d.minimum_cell_count<5)return false;
  const p=new URLSearchParams(query);
  return !p.has('run')&&!p.has('build')||['run','build'].every(k=>p.getAll(k).length===1&&p.get(k)===d[k+'_id']);
}
async function available(d,reader,id){
  const t=d.tables.find(t=>t.id===id);
  requireOK(t&&['available','limited'].includes(t.status));
  const table=await reader.ensureDescriptor(id);
  requireOK(table.id===id&&['available','limited'].includes(table.status));
  return table;
}
async function inventory(reader,id,criteria,limit){
  const out=[];
  let total=null;
  do{
    const page=await reader.scanTable(id,'',0,null,null,{...criteria,offset:out.length});
    requireOK(page.complete===true&&Number.isSafeInteger(page.total_matches)&&page.total_matches<=limit&&
      (total===null||page.total_matches===total)&&page.rows.length<=50);
    total=page.total_matches;
    requireOK(page.next_offset===out.length+page.rows.length&&page.next_offset<=total&&(page.rows.length||!total));
    out.push(...page.rows);
  }while(out.length<total);
  return out;
}
async function registry(d,reader,win){
  const table=await available(d,reader,fields);
  const rows=await inventory(reader,fields,{},217);
  requireOK(win.DALYCARE_REGISTRY_BUILD_ID===d.build_id&&rows.length===table.represented_row_count);
  const seen=new Set();
  return rows.map(row=>{
    const checked=win.DALYCARERegistryV2.validate(row,win.DALYCARE_REGISTRY_V2_RESOURCE,d.minimum_cell_count);
    requireOK(checked&&checked.contract_version==='registry-summary-v2');
    const key=JSON.stringify([row.table_name,row.source_column]);
    requireOK(!seen.has(key));seen.add(key);
    return checked;
  });
}
function isCurrent(row){
  return row.evidence_file==='current panel: vital_descriptors'&&row.mapping_status!=='saved_definition_inventory_unassessed';
}
async function vitals(d,reader){
  const id='semantic_dictionary',source='SP_VitaleVaerdier';
  await available(d,reader,id);
  const rows=await inventory(reader,id,{source},4096);
  return rows.filter(r=>r.data_shape==='long_descriptor_table'&&r.source_name===source&&
    present(r.raw_descriptor)&&present(r.value_column)&&present(reader.measurementLink(r)));
}
async function search(d,reader,query,page){
  const table=await available(d,reader,terms);
  const exact=/^NPU\d{4,5}$/i.test(query);
  const result=await reader.scanTable(terms,query,page);
  requireOK(result.complete&&result.rows.length<=50);
  if(exact){
    const matches=result.rows.filter(r=>r.code===query.toUpperCase());
    requireOK(matches.length<=1&&result.total_matches===result.rows.length);
    return {rows:matches,total_matches:matches.length,complete:table.complete};
  }
  return {...result,complete:table.complete};
}
async function definition(d,reader,row){
  const t=await available(d,reader,dictionary);
  requireOK(present(row.code)&&present(row.label)&&present(row.shard));
  const part=await reader.loadShard(t.id,row.shard);
  const found=part.filter(r=>r.code===row.code);
  requireOK(found.length===1&&found[0].label===row.label);
  return found[0];
}
function band(g){return g.lower===null?'x < '+g.upper:g.upper===null?'x ≥ '+g.lower:g.lower+' ≤ x < '+g.upper;}
function spread(r){return r.iqr_upper===null?'At least '+r.iqr_lower+' · upper bound unavailable':r.iqr_lower+' to '+r.iqr_upper;}
if(typeof module!=='undefined'&&module.exports){
  module.exports={identity,registry,vitals,search,definition,band,spread,isCurrent};return;
}
const el=id=>document.getElementById(id);
const reader=window.DALYCARE_OUTPUTS,d=window.DALYCARE_DIRECTORY,e=window.DALYCARE_ENTRY;
function status(text,error=false){
  el('progress').setAttribute('role',error?'alert':'status');el('progress').textContent=text;
}
if(!identity(e,d,window.location.search)||!reader){
  status('This page could not verify the run and build. Open Atlas home from the matching, fully extracted site.',true);return;
}
const pin={run:d.run_id,build:d.build_id};
const url=(name,params={})=>name+'?'+new URLSearchParams({...params,...pin});
const table=(id,params={})=>url('DALYCARE_outputs.html',{table:id,...params});
const node=(tag,text,cls)=>{const a=document.createElement(tag);if(cls)a.className=cls;if(text!=null)a.textContent=text;return a;};
const link=(text,href)=>{const a=node('a',text);a.href=href;return a;};
const btn=(text,action)=>{const b=node('button',text);b.type='button';b.onclick=action;return b;};
const format=x=>x.toLocaleString('en-GB');
const results=el('results'),pages=el('pages'),filters=el('filters'),query=el('query'),kind=el('kind'),source=el('source');
const options=(select,pairs)=>select.replaceChildren(...pairs.map(([value,label])=>{const o=node('option',label);o.value=value;return o;}));
const tag=(text,ok)=>node('span',text,'tag '+(ok?'ok':'hold'));
const labels={
  field_absent:'Field unavailable in this run',source_unavailable:'Source unavailable',
  needs_person_key:'Person key unconfirmed',missing_person_key:'Missing person key',
  query_failed:'Query failed',resource_limit:'Collection limit reached',
  empty_source:'Empty source',all_missing:'Values missing',all_unrecognised:'Values unrecognised',
  all_conflicting:'Conflicting values',no_usable_values:'No usable values',
  withheld_privacy:'Withheld',needs_mapping:'Mapping required',
  needs_unit_evidence:'Stored unit unverified',needs_numeric_policy:'Band policy needed',
  invalid_contract:'Validation failed'
};
const advice={
  field_absent:'Check the exact field and form version in this source.',
  source_unavailable:'Check the source status before planning an analysis.',
  needs_person_key:'Confirm the field that links records to people before computing a distribution.',
  missing_person_key:'Review missing person keys before counting distinct people.',
  query_failed:'Check collection diagnostics inside DALY-CARE.',
  resource_limit:'Review the query budget and collection status inside DALY-CARE.',
  withheld_privacy:'Disclosure checks prevent a distribution. Missing detail does not imply zero observations.',
  needs_mapping:'Verify the meanings of locally recorded codes with the source owner.',
  needs_unit_evidence:'A verified stored unit and approved bands are required. A reference unit alone is insufficient.',
  needs_numeric_policy:'An approved set of bands is required for this exact field and unit.'
};
function numbers(rows){
  const t=node('table'),head=t.createTHead().insertRow();
  head.append(node('th','Recorded value'),node('th','People'));
  const body=t.createTBody();
  for(const [label,n] of rows){
    const tr=body.insertRow();tr.append(node('td',label),node('td',format(n)));
  }
  return t;
}
function registryItem(r){
  const published=r.summary_status==='published',numeric=r.kind==='numeric';
  const details=node('details'),head=node('summary');
  head.append(node('strong',r.label),tag(published?(numeric?'Grouped measurement':'Recorded codes'):labels[r.summary_status]||'Not assessed',published),
    node('span',r.table_name+'.'+r.source_column+' · '+r.phase,'sub'));
  const body=node('div',null,'body');
  if(published){
    body.append(node('p',format(r.n_valid)+' people with one unambiguous usable value among '+format(r.denominator_n)+' assessed. Repeated identical records count once per person.'));
    if(numeric){
      const locate=id=>band(r.groups.find(g=>g.band_id===id));
      body.append(node('h3','Where values fall · '+r.unit_code));
      const meters=node('div',null,'meters');
      for(const [label,value] of [['Q1 band',locate(r.p25_band)],['Median band',locate(r.median_band)],['Q3 band',locate(r.p75_band)],['IQR width bounds',spread(r)]]){
        const m=node('div',label);m.append(node('strong',value));meters.append(m);
      }
      body.append(meters,node('p','Nearest-rank quartiles among usable people. Bounds describe the distance between Q1 and Q3. Exact values and measurement-level quartiles are unavailable.','sub'),
        numbers(r.groups.map(g=>[band(g)+' '+r.unit_code,g.n])));
    }else{
      body.append(node('p','Code labels apply only to this field. Keep unverified codes separate from clinical categories.','sub'),
        numbers(r.categories.map(c=>[c.label&&c.label.startsWith('Recorded code ')?c.label:c.code+' · '+(c.label||'Meaning unverified'),c.n])));
    }
  }else body.append(node('p',advice[r.summary_status]||'No distribution was released. Check the original assessment for the collection and data status.'));
  const known=d.sources?.some(s=>s.table_name===r.table_name);
  body.append(known?link('Inspect registry assessment',table(fields,{source:r.table_name,field:r.source_column})):
    link('Inspect registry assessments',table(fields)));
  details.append(head,body);return details;
}
function vitalItem(r){
  const current=isCurrent(r),item=node('article');
  item.append(node('strong',r.raw_descriptor),tag(current?'Current name':'Reference only',current),
    node('span',r.source_name+'.'+r.raw_column+' → '+r.value_column,'sub'),
    node('p',r.semantic_meaning||'No description supplied.'),
    link('Inspect measurement definition',reader.measurementLink(r)));
  return item;
}
let mode='',inventoryRows=[],busy=false;
function clear(){results.replaceChildren();pages.replaceChildren();}
function pageControls(page,total,size,callback){
  pages.replaceChildren();
  const go=n=>()=>{callback(n);el('controls').focus();};
  if(page>0)pages.append(btn('← Previous',go(page-1)));
  if((page+1)*size<total)pages.append(btn('Next →',go(page+1)));
}
function paint(page=0){
  clear();
  const reg=mode==='registry',needle=query.value.trim().toLowerCase();
  const rows=inventoryRows.filter(r=>{
    if(reg){
      if(source.value&&source.value!==r.table_name)return false;
      if(kind.value==='released'&&r.summary_status!=='published'||kind.value==='unavailable'&&r.summary_status==='published')return false;
      if(['numeric','categorical'].includes(kind.value)&&kind.value!==r.kind)return false;
    }else if(kind.value&&isCurrent(r)!==(kind.value==='current'))return false;
    return (reg?[r.label,r.source_column,r.table_name,r.phase,r.topic]:[r.raw_descriptor,r.value_column,r.clinical_variable,r.semantic_meaning])
      .some(x=>present(x)&&x.toLowerCase().includes(needle));
  });
  const state=d.tables.find(t=>t.id===(reg?fields:'semantic_dictionary'));
  const scope=state?.status==='limited'||!state?.complete?'Limited inventory. ':'';
  const unit=reg?'field assessments':'name and result pairs';
  status(scope+(rows.length?rows.length+' '+unit+' match. '+(reg?'Open a field for the distribution or the reason it is missing.':'Names alone cannot establish a distribution.'):'No matching '+unit+' in this view. This does not establish absence.'));
  const size=12;
  for(const row of rows.slice(page*size,(page+1)*size))results.append(reg?registryItem(row):vitalItem(row));
  pageControls(page,rows.length,size,paint);
}
async function run(action){
  if(busy)return;
  busy=true;
  const controls=[...document.querySelectorAll('button,input,select')];
  for(const x of controls)x.disabled=true;
  try{
    requireOK(identity(e,d,window.location.search));
    await action();
  }catch{
    clear();inventoryRows=[];
    const id=mode==='registry'?fields:mode==='vitals'?'semantic_dictionary':terms;
    status('This evidence is unavailable or failed validation. Keep the matching files together, check the table status and retry.',true);
    results.append(link('Inspect table status',mode==='vitals'?'DALYCARE_clinical.html#clinical/clinical-vitals':table(id)));
    filters.hidden=true;
    pages.append(btn('Retry',()=>openMode(mode)));
  }finally{
    for(const x of controls)x.disabled=false;
    busy=false;
  }
}
function termRow(item){
  const card=node('article'),header=node('div',null,'row');
  const label=node('strong',item.code+' · '+item.label);
  const show=btn('Definition',()=>run(()=>expand(item,card)));
  header.append(label,show);card.append(header);return card;
}
async function expand(item,card){
  const row=await definition(d,reader,item);
  card.replaceChildren(node('h3',row.code+' · '+row.label),
    node('p',row.definition||'No full definition supplied.'),
    node('p','System · '+(row.system||'Unspecified')+'   /   Reference unit · '+(row.unit||'Unspecified')),
    node('p',[row.source_label,row.status,row.note].filter(present).join(' · ')||'Reference snapshot only.','sub'),
    link('Browse reference table',table(dictionary)));
  card.tabIndex=-1;card.focus();
}
function lookup(page=0,term=query.value.trim()){
  return run(async()=>{
    clear();query.value=term;
    if(term.length<2){status('Enter an NPU code or at least two characters of a name.');return;}
    status('Searching this build’s local reference…');
    const matches=await search(d,reader,term,page);
    const exact=/^NPU\d{4,5}$/i.test(term);
    for(const item of matches.rows)results.append(termRow(item));
    if(exact&&matches.rows.length===1)await expand(matches.rows[0],results.firstChild);
    status((matches.complete?'':'Limited reference. ')+(matches.rows.length?
      matches.total_matches+' matching reference entries. The reference does not establish local usage.':
      'No match in this reference. A missing definition does not imply absence from the laboratory.'));
    pageControls(page,matches.total_matches,50,n=>lookup(n,term));
  });
}
function openMode(next){
  return run(async()=>{
    clear();mode=next;inventoryRows=[];query.value='';filters.hidden=true;
    for(const id of ['registry','lab','vitals'])el(id).setAttribute('aria-pressed',String(mode===id));
    const reg=mode==='registry',lab=mode==='lab',intro=el('intro');
    el('type').hidden=lab;el('scope').hidden=!reg;el('submit').hidden=!lab;
    intro.replaceChildren();status('Checking screened evidence…');
    if(lab){
      intro.append(node('h2','What does this laboratory code mean?'),
        node('p','Search the pinned NPU reference. Use the separate laboratory table to check the status of observed codes. Local frequencies and stored units cannot be inferred from definitions.'),
        link('Observed-code evidence',table('lab_npu_code_coverage')),document.createTextNode('  ·  '),
        link('Pathology evidence','DALYCARE_clinical.html#laboratory/lab-pathology'),
        node('p','This lookup covers laboratory terminology only. Danish pathology codes and SNOMED CT require separate references.','sub'));
      el('label').textContent='Exact NPU code or reference text';
      query.placeholder='Search the local dictionary';
      await available(d,reader,terms);await available(d,reader,dictionary);
      status('Search stays in this browser. Use codes or terms only.');
    }else if(reg){
      intro.append(node('h2','Which fields have usable person-level summaries?'),
        node('p','Released distributions appear first. Grouped quartiles require verified units and approved bands. These summaries cover the assessed form phase and do not describe annual trends.'));
      el('label').textContent='Find a field, topic or form phase';query.placeholder='Search registry fields';
      options(kind,[['','All assessments'],['released','Released distributions'],['numeric','Numeric fields'],['categorical','Categorical fields'],['unavailable','No distribution']]);
      inventoryRows=await registry(d,reader,window);
      inventoryRows.sort((a,b)=>Number(b.summary_status==='published')-Number(a.summary_status==='published')||a.label.localeCompare(b.label));
      options(source,[['','All registries'],...[...new Set(inventoryRows.map(x=>x.table_name))].sort().map(v=>[v,v])]);paint();
    }else{
      intro.append(node('h2','Where is each vital measurement stored?'),
        node('p','Use the measurement name and its result column together. A shared column cannot supply a separate distribution for each measurement. Current names may be incomplete. Reference-only names do not establish observations.'));
      el('label').textContent='Find a measurement or result column';query.placeholder='Search vital names';
      options(kind,[['','All names'],['current','Current names'],['saved','Reference only']]);
      inventoryRows=await vitals(d,reader);
      inventoryRows.sort((a,b)=>Number(isCurrent(b))-Number(isCurrent(a))||a.raw_descriptor.localeCompare(b.raw_descriptor));paint();
    }
    filters.hidden=false;
  });
}
el('home').href=url('DALYCARE_atlas.html');
el('fixture').hidden=!e.synthetic_validation;
el('identity').textContent='Run '+pin.run+'  ·  Build '+pin.build;
el('outcome').textContent=e.outcomes?.collection==='complete'&&e.outcomes?.interpretation==='complete'?
  'Screened results from this build. Check the evidence for each field.':
  'Collection or interpretation is incomplete or unconfirmed. Missing evidence does not establish zero observations.';
el('modes').hidden=false;
for(const name of ['registry','lab','vitals'])el(name).onclick=()=>openMode(name);
filters.onsubmit=event=>{event.preventDefault();if(mode==='lab')lookup();else paint();};
query.oninput=()=>{if(mode!=='lab')paint();else{clear();status('Submit to search the local reference.');}};
kind.onchange=source.onchange=()=>paint();
openMode('registry');
})();
