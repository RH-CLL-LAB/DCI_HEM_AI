(function(window){
 'use strict';
 const topics={stage:'Stage and risk',baseline:'Blood measurements and markers',treatment:'Treatment',response:'Response and follow-up',workup:'Workup and genetics',sites:'Disease sites'};
 const meanings={field_absent:'Field absent from the checked source schema',source_unavailable:'Source unavailable in this run',needs_person_key:'Reviewed person-key mapping required',missing_person_key:'Person key missing from this source',query_failed:'Summary query did not complete',resource_limit:'Summary collection reached its resource limit',empty_source:'Completed source contains no people',all_missing:'All assessed people have no recorded value',all_unrecognised:'All assessed values are unrecognised',all_conflicting:'All assessed people have conflicting values',no_usable_values:'No usable values after complete assessment',needs_mapping:'Recorded values require source-specific mapping',needs_unit_evidence:'Verified stored-unit evidence required',needs_numeric_policy:'Approved fixed numeric bands required',withheld_privacy:'Distribution withheld by privacy checks',withheld_small_group:'Distribution withheld for small groups',withheld_constant:'Constant numeric distribution withheld',withheld_near_unique:'Near-unique numeric distribution withheld',no_values:'No valid values reported; reason unavailable in this legacy export',field_unavailable:'Field availability unverified in this export',invalid_contract:'Evidence failed validation',not_assessed:'This evidence was not assessed',unavailable_person_partition_evidence:'Observed coverage cannot be verified from this legacy export',partial_labels_counts_withheld:'Supported labels shown; partition counts withheld',withheld_partition_counts:'Counts withheld',missing_column:'Required source column not identified',budget_skipped:'Collection not completed within the resource budget',needs_verified_grouped_evidence:'Verified stored-unit and grouped numeric evidence required'};
 const sourceOf=r=>r.source_name||r.table_name||'',fieldOf=r=>r.source_column||r.raw_column||r.column_name||r.date_column||r.region_column||r.code_column||'';
 function selection(route){if(route.p.get('view')==='timeplace'||/temporal|spatial|coverage/.test(route.sub))return 'timeplace';if(route.tab==='registries')return 'registries';if(/vitals/.test(route.sub)||route.p.get('measurement'))return 'vitals';if(route.tab==='clinical-feasibility')return 'feasibility';if(['treatment','situation','infrastructure','variables','ehr'].includes(route.tab))return route.tab;if(route.tab==='laboratory'||route.tab==='dictionary'&&/codes/.test(route.sub))return 'laboratory';if(route.tab==='dictionary')return 'variables';return 'sources';}
 function topicLink(hash){return 'DALYCARE_clinical.html'+hash;}
 const headings={
  diagnoses:'Diagnoses and codes',admissions:'Admissions and contacts',notes:'Clinical note metadata',social:'Smoking, alcohol and social history',
  imaging:'Imaging',microbiology:'Microbiology',pathology:'Pathology',biobank:'Biobank samples',detective:'Laboratory code review',
  isotype:'Isotype results',damyda:'Myeloma registry',lyfo:'Lymphoma registry',cll:'CLL registry'
 };
 function render(ctx){const {route,directory,index,esc,target,title}=ctx,key=selection(route),group=window.DALYCARE_ROUTE_GROUPS[key];
  const view=route.p.get('view'),table=directory.tables.find(t=>t.id===route.p.get('table'));
  const library=/DALYCARE_outputs/.test(window.location.pathname)&&!view&&!route.p.has('table')&&!route.source&&!route.field&&!window.location.hash;
  const focus=route.sub.split('-').at(-1),theme=route.p.get('theme');
  const heading=route.field?'Field evidence':table?.title||(library?'Data tables':view==='fields'?'Source fields':headings[focus]||group.title);
  title.textContent=[heading,route.source&&route.source+(route.field?'.'+route.field:''),theme&&Object.hasOwn(topics,theme)&&topics[theme]].filter(Boolean).join(' · ');
  const source=route.source,domains={'clinical-diagnoses':/diagn|icd/i,'clinical-admissions':/admi|contact|encounter|icu|transfer/i,'clinical-notes':/note|text|document/i,'clinical-social':/smok|alcohol|social/i,'lab-imaging':/imag|radiol|pacs/i,'clinical-imaging':/imag|radiol|pacs/i,'lab-microbiology':/micro|culture/i,'clinical-microbiology':/micro|culture/i,'lab-pathology':/path|patobank|snomed/i,'clinical-pathology':/path|patobank|snomed/i,'lab-biobank':/biobank|sample|material/i};
  const panelIds={'clinical-diagnoses':'diagnosis_atlas','clinical-admissions':'clinical_adt','clinical-notes':'clinical_notes','clinical-social':'clinical_social_history','clinical-vitals':'clinical_vitals','lab-imaging':'clinical_imaging','clinical-imaging':'clinical_imaging','lab-microbiology':'clinical_microbiology','clinical-microbiology':'clinical_microbiology','lab-pathology':'clinical_pathology','clinical-pathology':'clinical_pathology','lab-biobank':'clinical_biobank','clinical-biobank':'clinical_biobank'};
  const inventory=window.DALYCARE_MEMBERSHIP?.inventory,membership=inventory?.rows?.filter(r=>r.panel_id===panelIds[route.sub])||[],exact=new Set(membership.map(r=>r.source_key)),match=domains[route.sub]||group.match;
  // Laboratory field membership comes from source identity, never a substring in a field label (e.g. LYFO IPI).
  const inDomain=f=>exact.size?exact.has(index.sources[f[0]]):key==='laboratory'&&!domains[route.sub]?/lab|npu|biokemi/i.test(index.sources[f[0]]):match.test(index.sources[f[0]]+' '+f[1]+' '+f[2]);
  let fields=ctx.findFields('',source).filter(f=>(!route.field||f[1]===route.field)&&inDomain(f));
  const measurement=route.p.get('measurement');if(measurement)fields=ctx.findFields('',source).filter(f=>measurement==='bmi'?index.sources[f[0]]==='SP_PatientInfo'&&f[1]==='bmi':[['SP_PatientInfo','weight_in_kg'],['SP_PatientInfo','height_in_cm'],['RKKP_DaMyDa','Reg_Vaegt'],['RKKP_DaMyDa','Reg_Hoejde']].some(pair=>pair[0]===index.sources[f[0]]&&pair[1]===f[1]));
  const sourceRows=(directory.sources||[]).filter(r=>(!source||r.table_name===source)&&(exact.size?exact.has(r.table_name):match.test([r.table_name,r.domain,r.subdomain].join(' '))));
  const identities=sourceRows.map(r=>{
   const member=membership.find(m=>m.source_key===r.table_name);
   const role=member?'<p>'+esc(member.membership_role==='context'?'Context only':member.membership_role)+' · '+esc(member.evidence_layer?.replaceAll('_',' '))+'</p>':'';
   return '<article><h3>'+esc(r.table_name)+'</h3>'+role+'<p>Collection · '+esc(r.load_status||'Unknown')+' · '+ctx.findFields('',r.table_name).length+' discovered schema fields</p><a href="DALYCARE_outputs.html?'+esc(new URLSearchParams({view:'fields',source:r.table_name}))+'">Explore fields · '+esc(r.table_name)+'</a></article>';
  }).join('');
  const links='<nav class="topic-links" aria-label="Related topics">'+[['Myeloma','#registries/reg-damyda'],['Lymphoma','#registries/reg-lyfo'],['CLL','#registries/reg-cll'],['Treatment','#treatment'],['Vitals','#clinical/clinical-vitals'],['Laboratory','#laboratory/lab-npu'],['Imaging','#laboratory/lab-imaging'],['Microbiology','#laboratory/lab-microbiology'],['Pathology','#laboratory/lab-pathology'],['Biobank','#laboratory/lab-biobank'],['Time and place','#overview/overview-temporal']].map(([label,url])=>'<a href="'+topicLink(url)+'">'+label+'</a>').join('')+'</nav>';
  let tasks='';
  const embedded=source&&(directory.sources||[]).find(r=>r.table_name===source&&['embedded_fields_represented','embedded_fields'].includes(r.load_status));
  if(embedded)tasks='<h2>'+esc(source)+' is an embedded resource</h2><p>Its fields may belong to other sources; this does not identify a standalone table or establish observed results.</p><p><a href="DALYCARE_outputs.html?'+esc(new URLSearchParams({view:'fields',g:source}))+'">Search current exact fields across sources for '+esc(source)+'</a></p><p>This search matches schema names and reviewed labels; matches are not a verified resource-to-field mapping.</p>';
  if(key==='registries'&&source)tasks='<nav class="topic-links" aria-label="Registry themes">'+Object.entries(topics).filter(([id])=>id!=='sites'||source==='RKKP_LYFO').map(([id,label])=>'<a '+(route.p.get('theme')===id?'aria-current="page" ':'')+'href="'+topicLink('#registries/'+route.sub+'?'+new URLSearchParams({theme:id}))+'">'+label+'</a>').join('')+'</nav>';
  if(key==='vitals')tasks='<p>Each row is a measurement event. Keep the measurement name and its result together; a shared result column cannot supply a separate distribution for each name.</p><nav class="topic-links" aria-label="Measurement tasks"><a href="'+topicLink('#clinical/clinical-vitals')+'">All vital names</a><a href="'+topicLink('#infrastructure/infra-columns?measurement=weight-height')+'">Weight and height</a><a href="'+topicLink('#infrastructure/infra-columns?measurement=bmi')+'">BMI</a></nav>';
  if(key==='vitals')tasks+='<form id="measurement-search"><label for="measurement-query">Find a measurement name</label> <input id="measurement-query" type="search" value="'+esc(route.q)+'"><button>Search measurement names</button></form>';
  if(key==='timeplace'&&!source)tasks+='<h2>Choose a source for its event dates and regions</h2>'+sourceRows.map(r=>'<p><a href="DALYCARE_outputs.html?'+esc(new URLSearchParams({view:'timeplace',source:r.table_name}))+'">'+esc(r.table_name)+'</a></p>').join('');
  if(key==='vitals'&&group.reference)tasks+='<details><summary>Reference vocabulary — current membership unverified</summary>'+group.reference.map(r=>'<p><strong>'+esc(r.title)+'</strong>: '+esc(r.descriptors.join(' / '))+(r.unit?' · reference unit '+esc(r.unit):'')+'</p>').join('')+'<p>Reference units never verify source result units.</p></details>';
  if(key==='timeplace'&&source)tasks='<nav class="topic-links" aria-label="Coverage evidence">'+[['atlas_temporal_coverage','Selected event/date'],['atlas_temporal_coverage_years','Supported years'],['atlas_spatial_region_counts','Observed regions'],['atlas_date_quality_counts','Date quality'],['atlas_coverage_status','Coverage limitations']].map(([id,label])=>{
   const t=directory.tables.find(item=>item.id===id);
   if(!t)return '<span>'+label+' · Not supplied</span>';
   const active=(table?.id||'atlas_temporal_coverage')===id;
   return '<a '+(active?'aria-current="page" ':'')+'href="DALYCARE_outputs.html?'+esc(new URLSearchParams({view:'timeplace',table:id,source,from:window.DALYCARE_SHELL.returnUrl()}))+'">'+label+(['available','limited'].includes(t.status)?'':' · Not supplied')+'</a>';
  }).join('')+'</nav>';
  const ids=/pathology/.test(route.sub)?['patobank_ki67_percent_summary','patobank_ki67_percent_validation','ki67_discovery_summary','semantic_dictionary']:/diagnoses/.test(route.sub)?['diagnosis_icd_groups','semantic_dictionary','column_profiles']:group.ids;
  const scoped=!!(route.field||route.item||table),domain=!!domains[route.sub];
  if(view==='fields'&&source&&!route.field)fields=ctx.findFields('',source);
  const contextOnly=domain&&membership.length&&membership.every(r=>r.membership_role==='context');
  const fieldsFirst=!scoped&&!contextOnly&&(domain||measurement||view==='fields'||key==='treatment');
  const description=contextOnly?'Context only · No primary source listed for this topic. The full source schema below does not establish a topic-specific field or observation.':
   domain?exact.size?
   'These are source inventories. Confirm which fields represent this topic. '+(membership.some(m=>m.membership_role==='context')?'Some sources provide context only.':''):
   'No reviewed source membership was found for this topic. Name matches are leads only. Verify each field with the source owner.':
   key==='treatment'?'Distinguish orders, plans and administrations. A treatment field alone cannot confirm a dose was given.':
   key==='laboratory'?'Search reference terms independently of local clinical grouping and observed usage. Definitions do not verify stored result units.':group.text;
  document.getElementById('task-content').innerHTML=tasks+
   (scoped||library||embedded||measurement||view==='fields'||['vitals','timeplace'].includes(key)?'':'<p class="scope">'+esc(description)+'</p>')+
   '<details id="topic-tools"'+(key==='registries'&&!source?' open':'')+'><summary>Related clinical topics</summary>'+links+'</details>';
  const sources='<details'+(!library&&!fieldsFirst&&!scoped&&!source&&key==='sources'?' open':'')+'><summary>Source identities and collection states</summary>'+(identities||'<p>No matching source identity was published. Upstream data absence is not established.</p>')+'</details>';
  const fieldList='<details'+(fieldsFirst?' open':'')+'><summary>Exact source fields'+(contextOnly?' · Context sources only':'')+'</summary><div id="topic-fields"></div></details>';
  const available='<details><summary>Available evidence and complete downloads</summary>'+ctx.tableLinks(ids)+'</details>';
  const tables=library||!route.tab||route.tab==='overview'&&!view&&!scoped?'<details'+(library?' open':'')+'><summary>All '+directory.tables.length+' registered outputs and their states</summary>'+
    '<label for="find-table">Filter data tables by title, identifier or status</label><input id="find-table" type="search" autocomplete="off" spellcheck="false"><p id="table-count" role="status"></p><div id="table-list">'+ctx.tableLinks(directory.tables.map(t=>t.id),'')+'</div></details>':'';
  target.innerHTML=(library?tables:'')+(fieldsFirst?fieldList+sources:sources+fieldList)+available+(library?'':tables);
  const measurementForm=document.getElementById('measurement-search');if(measurementForm)measurementForm.onsubmit=e=>{e.preventDefault();window.DALYCARE_SHELL.showTable('semantic_dictionary',document.getElementById('measurement-query').value,'SP_VitaleVaerdier');};
  if(fields.length)ctx.renderFields(fields,0,'topic-fields');else document.getElementById('topic-fields').innerHTML='<p>No mapped source fields in this scope. Search every field above or open the source catalogue.</p>';
 }
 function renderTable({table,result,source='',field='',criteria={},esc,format,target}){
  const rows=result.rows,reference=table.id==='npu_reference_search',rawColumns=reference?table.columns.filter(c=>['code','label'].includes(c.key)):table.columns;
  const origin=reference||table.id==='npu_display_dictionary'?'NPU reference catalogue · check provenance for each code':table.provenance==='csv_run'?'From this run’s CSV outputs':table.provenance==='project_reference'?'Reviewed project reference definitions':'Imported aggregate evidence; original completeness may be unknown';
  const status=s=>meanings[s]||String(s||'Evidence unavailable').replace(/_/g,' '),value=x=>x===null||x===undefined?'Not released':esc(x);
  const line=(label,text)=>'<div><dt>'+label+'</dt><dd>'+text+'</dd></div>',dl=lines=>'<dl class="answer-facts">'+lines.join('')+'</dl>';
  const context=r=>window.DALYCARE_SHELL?.contextLinks?.(sourceOf(r),fieldOf(r))||'';
  const card=(title,body,r={})=>'<article data-primary-answer><h2>'+esc(title)+'</h2>'+body+'</article>';
  const exact=r=>'<code>'+esc([sourceOf(r),fieldOf(r)].filter(Boolean).join('.'))+'</code>';
  const replay=r=>window.DALYCARE_OUTPUTS.measurementLink(r);
  const definition=r=>'<a data-measurement href="'+esc(replay(r))+'">'+esc(r.raw_descriptor)+' · '+esc(r.value_column)+'</a>';
  let answer='';
  if(table.id==='registry_field_summaries')answer=rows.map(r=>{
   const policy=window.DALYCARE_REGISTRY_V2_RESOURCE?.fields.find(f=>f.table_name===r.table_name&&f.source_column===r.source_column),checked=r.contract_version==='registry-summary-v2'?window.DALYCARERegistryV2?.validate(r,window.DALYCARE_REGISTRY_V2_RESOURCE,window.DALYCARE_DIRECTORY?.minimum_cell_count||5):null;
   let body='<p>Registry assessment · '+exact(r)+' · '+esc(r.phase||'Form phase unavailable')+'</p><p class="answer-state">'+esc(r.summary_status==='published'?'Published '+(r.kind==='numeric'?'grouped numeric distribution':'recorded-code distribution'):status(r.summary_status))+'</p>';
   if(r.denominator_n!=null)body+='<p>'+value(r.denominator_n)+' distinct people assessed; '+value(r.n_valid)+' with one unambiguous usable value. '+value(r.n_missing)+' missing · '+value(r.n_unrecognised??r.n_invalid)+' unrecognised · '+value(r.n_conflicting)+' conflicting.</p>';
   if(r.summary_status==='published'&&r.kind==='categorical'){const cells=JSON.parse(r.category_counts_json);body+='<ul class="result-list">'+cells.map(c=>'<li><strong>Recorded code '+esc(c.code)+'</strong> — '+esc(policy?.codes?.find(x=>x.code===c.code)?.label||'Meaning unverified')+' <span>'+value(c.n)+' people</span></li>').join('')+'</ul>';}
   if(r.kind==='numeric'){
    body+='<p>Stored unit · '+(r.unit_status==='verified'?esc(r.unit_code)+' · verified stored-unit evidence':'Unverified. Reference units do not verify stored units.')+'</p>';
    if(checked&&r.summary_status==='published'){
     const bandText=g=>g?(g.lower==null?'value < '+g.upper:g.upper==null?'value ≥ '+g.lower:g.lower+' ≤ value < '+g.upper):'Not estimated';
     const band=id=>esc(bandText(checked.groups.find(g=>g.band_id===id))),unit=' '+esc(r.unit_code||'');
     const iqr=r.iqr_lower==null?'Bounds unavailable':r.iqr_upper==null?'At least '+value(r.iqr_lower)+unit+' · no finite upper bound from the released bands':value(r.iqr_lower)+' to '+value(r.iqr_upper)+unit;
     body+='<ul class="result-list">'+checked.groups.map(g=>'<li>'+esc(bandText(g))+' <span>'+g.n+' people</span></li>').join('')+'</ul>'+dl([
      line('Approximate midpoint mean',r.approximate_mean==null?'Not estimated from released bands':value(r.approximate_mean)+unit),
      line('Q1 · 25th percentile band',band(r.p25_band)),line('Median · 50th percentile band',band(r.median_band)),
      line('Q3 · 75th percentile band',band(r.p75_band)),line('IQR bounds · Q3 − Q1',iqr),line('Modal band',band(r.modal_band))])+
      '<p>Nearest-rank quartiles fall within the bands shown. The exact quartiles and IQR cannot be read from these groups. At least 20 people contributed and each group meets the privacy threshold. Open tails may prevent a midpoint mean.</p>';
    }
   }
   body+='<details><summary>Definition, method and recognition lineage</summary><p>'+esc(r.mapping_status||'Mapping unreviewed')+' · '+esc(r.summary_method||'Method unavailable')+'</p><p>Stored-unit evidence: '+esc(r.unit_evidence_id||'Not supplied')+'</p>'+(policy?.mapping_lineage?.length?'<pre>'+esc(JSON.stringify(policy.mapping_lineage,null,2))+'</pre>':'<p>No additional reviewed recognition lineage supplied.</p>')+'</details>';const answer=card(r.label||r.source_column,body,r);return field?answer:'<details class="field-outcome"><summary>'+esc(r.label||r.source_column)+' · <code>'+esc(r.table_name)+'.'+esc(r.source_column)+'</code> <span>'+esc(r.summary_status==='published'?'Published summary':status(r.summary_status))+'</span></summary>'+answer+'</details>';
  }).join('');
  else if(table.id==='column_profiles'&&field)answer=rows.map(r=>{
   const label=window.DALYCARE_SEARCH?.fields.find(f=>window.DALYCARE_SEARCH.sources[f[0]]===r.table_name&&f[1]===r.column_name)?.[2];
   const date=r.is_date_like===true||r.profile_kind==='date';
   const limitation=date?'Confirm which event this date represents before defining baseline or follow-up.':
    'Numeric clinical results require verified stored-unit and grouped evidence. Populated source records do not establish usable values or a distribution across people.';
   const count=key=>{
    const text=format(r[key],key,r);
    return r[key]==null&&(!text||text==='Missing')?'Not released':esc(text);
   };
   const policy=r.numeric_privacy_status||r.value_privacy_status||r.availability_privacy_status;
   const reason=policy?format(policy,r.numeric_privacy_status?'numeric_privacy_status':'value_privacy_status',r):'';
   const mapping=new URLSearchParams({table:'semantic_dictionary',source:r.table_name,field:r.column_name,from:window.DALYCARE_SHELL?.returnUrl?.()||''});
   const from=window.DALYCARE_SHELL?.route?.().p.get('from')||'',prefix='DALYCARE_outputs.html?';
   const selected=new URLSearchParams(from.startsWith(prefix)?from.slice(prefix.length):'');
   const previous=selected.get('table')==='semantic_dictionary'&&selected.get('source')===r.table_name&&selected.get('value_column')===r.column_name&&selected.get('item')?
    '<a href="'+esc(prefix+selected)+'">Verify selected measurement · '+esc(selected.get('descriptor'))+'</a><br>':'';
   const supplied=window.DALYCARE_DIRECTORY?.tables.some(t=>t.id==='semantic_dictionary'&&['available','limited'].includes(t.status));
   return card(label||r.column_name,'<p>Record profile · '+exact(r)+' · '+(label?'Reviewed display name':'Description unavailable')+'</p>'+
    '<p class="answer-state">'+esc(reason&&reason!==policy?reason:status(policy||'Interpretation unreviewed'))+'</p><p>'+limitation+'</p>'+
    dl([line('Available source records',count('n_available')),line('Missing source records',count('n_missing')),line('Schema type',value(r.column_type)),
     line('Meaning and exact mapping',supplied?previous+'<a href="DALYCARE_outputs.html?'+esc(mapping)+'">Open reviewed definition and provenance if supplied</a>':'No mapping table supplied. Verify the definition with the source owner.')]),r);
  }).join('');
  else if(table.id==='lab_npu_code_coverage'){
   const seen=new Set();answer=rows.filter(r=>{const key=JSON.stringify([r.table_name,r.code_column,r.lab_code]);if(seen.has(key))return false;seen.add(key);return true;}).map(r=>card(r.lab_code||'Laboratory code column', '<p>'+exact(r)+'</p>'+(r.lab_code?'<p>Recorded code · <strong>'+esc(r.lab_code)+'</strong></p><a href="DALYCARE_clinical.html#laboratory/lab-npu?'+esc(new URLSearchParams({q:r.lab_code,item:r.lab_code,source:r.table_name}))+'">Check the exact reference</a>':'<p>Observed code values withheld or unavailable.</p>')+'<p>'+(r.n==null?'Usage counts not released.':value(r.n)+' source records. People may contribute repeatedly.')+' Stored result unit unverified. Reference coverage and local clinical grouping require separate checks.</p>',r)).join('');
  }
  else if(table.id==='npu_display_dictionary')answer='<h2>Reference definitions</h2>'+rows.map(r=>{
   const provenance=r.status==='active'?'Pinned release · active':r.status==='reviewed_legacy_reference'?'Reviewed legacy reference · fallback':'Release status unverified';
   return card(r.code+' · '+(r.label||'Definition name unavailable'),dl([
    line('Reference status',provenance),line('Reference definition',esc(r.definition||'Definition unavailable')),
    line('Local readable alias',esc(r.label_da||'No local alias supplied')),line('Reference unit',esc(r.unit||r.unit_code||'Not specified')),
    line('System / specimen',esc(r.system||r.system_name||r.specimen||'See formal definition')),
    line('Release provenance',esc([r.source_label,r.source,r.version,r.retrieved_on,r.retrieved_at,r.retrieved_date,r.source_url].filter(Boolean).join(' · ')||'Provenance unavailable'))])+
    '<p>Reference definitions do not establish observed usage. A reference unit does not verify the stored result unit. Check local clinical grouping separately.</p>');
  }).join('');
  else if(/^npu_(?:detective_|lab_|dictionary_)/.test(table.id))answer=card('Local clinical grouping',
    '<p>A dictionary match here concerns local grouping only. It cannot establish reference coverage, observed use, a recorded result or its stored unit. Check the exact reference and screened laboratory usage separately.</p>');
  else if(table.id==='semantic_dictionary'&&field&&rows.every(r=>r.data_shape!=='long_descriptor_table'))answer=rows.map(r=>card(r.clinical_variable||r.raw_column,'<p>'+exact(r)+'</p>'+dl([line('Meaning',esc(r.semantic_meaning||'Description unavailable')),line('Definition evidence',esc(r.evidence_file||'Not supplied'))])+'<p>Exact schema definition; this field-scoped result does not assess current measurement-name membership or a numeric distribution.</p>',r)).join('');
  else if(table.id==='semantic_dictionary'&&(source==='SP_VitaleVaerdier'||rows.some(r=>r.data_shape==='long_descriptor_table'))){
   const descriptors=rows.filter(r=>r.raw_descriptor&&r.data_shape==='long_descriptor_table'),current=descriptors.filter(r=>r.evidence_file==='current panel: vital_descriptors'&&r.mapping_status!=='saved_definition_inventory_unassessed'),saved=descriptors.filter(r=>!current.includes(r));
   const group=items=>{const grouped=new Map();for(const row of items){const key=JSON.stringify([row.source_name,row.raw_column,row.raw_descriptor]);if(!grouped.has(key))grouped.set(key,[]);grouped.get(key).push(row);}return [...grouped.values()];};
   const resultLink=item=>{
    const url=replay(item);
    return (url&&!criteria.measurement?definition(item)+' · ':'')+'<a href="'+esc(window.DALYCARE_SHELL.fieldLink(item.source_name,item.value_column,url||undefined))+'">Record profile · <code>'+esc(item.source_name)+'.'+esc(item.value_column)+'</code></a>';
   };
   const descriptor=items=>{const r=items[0];return card(r.clinical_variable||r.raw_descriptor,'<p><strong>'+esc(r.raw_descriptor)+'</strong> · '+esc(r.semantic_meaning||'Description unavailable')+'</p>'+dl([line('Required filter','<code>'+esc(r.source_name)+'.'+esc(r.evidence_filter)+'</code>'),line('Distinct result columns',items.map(resultLink).join('<br>'))]),{});};
   if(criteria.measurement)answer='<p><strong>'+(current.length?'Current measurement name · Counts withheld or not supplied':'Reference-only name · Current observations unverified')+'</strong></p>'+
    descriptor(descriptors)+'<p>Definition evidence · '+esc(rows[0].evidence_file||'Source unavailable')+'. Stored unit unverified. A shared column profile cannot establish this measurement’s distribution.</p>';
   else
   answer='<h2>Supported current measurement names</h2><p>Counts withheld or not supplied. This inventory may be partial; omitted names are not established as absent. Separate descriptors and result columns remain separate.</p>'+dl([line('Measurement-name column',[...new Set(descriptors.map(r=>r.source_name+'.'+r.raw_column))].map(name=>'<code>'+esc(name)+'</code>').join(', ')||'Not identified in this evidence scope'),line('Time column',source==='SP_VitaleVaerdier'&&window.DALYCARE_SEARCH?.fields.some(f=>window.DALYCARE_SEARCH.sources[f[0]]==='SP_VitaleVaerdier'&&f[1]==='recorded_time')?'<code>SP_VitaleVaerdier.recorded_time</code>':'Not identified'),line('Stored unit','Unverified; reference names do not verify stored units')])+'<p>No descriptor-specific grouped numeric result supplied. A shared result-column profile is not a distribution for each measurement name.</p>'+(group(current).map(descriptor).join('')||'<p>Current descriptor membership is unassessed or no supported names were released. Exact schema fields remain available.</p>')+'<h2>Reference-only names</h2>'+(group(saved).map(descriptor).join('')||'<p>The reference vocabulary provides additional definitions without establishing current observations.</p>');

  }
  else if(/^atlas_(temporal_coverage|spatial_region_counts|date_quality_counts|coverage_status)/.test(table.id)){
   answer='<p>Source metadata and released temporal or regional records are separate evidence. Group counts represent records, not people; person counts by group are withheld because people may appear in several groups. Missing years never imply zero; expected remit is separate reference context.</p>'+rows.map(r=>{
    const label=r.year??r.region_name??r.quality_state??r.dimension??r.table_name,partial=r.count_privacy_status==='withheld_partition_counts';
    if(table.id==='atlas_temporal_coverage'&&!r.date_column)return card(String(label),'<p>No date field identified. Temporal coverage is not assessed for this source.</p>'+dl(r.n_rows!=null?[line('Source records',value(r.n_rows))]:[])+'<p>A source total does not establish temporal observations or person-supported coverage.</p>',r);
    return card(String(label),'<p>'+exact(r)+'</p>'+(table.id==='atlas_temporal_coverage'?'<p>Date-field metadata only; supported observed coverage is not established by this row. Inspect released years and coverage limitations.</p>':'')+dl([...(r.event_meaning?[line('Event represented',esc(r.event_meaning)),line('Selection basis',esc(({name_prioritised_date_candidate:'Selected by date-field name priority',reviewed_source_mapping:'Selected by reviewed source mapping'})[r.selection_basis]||'Selection method documented in the screened evidence'))]:[]),...(r.n_rows!=null||partial?[line(table.id==='atlas_temporal_coverage'?'Source records':'Observed records',partial?'Counts withheld':value(r.n_rows))]:[]),...(r.release_status?[line('Coverage state',esc(status(r.release_status))),line('Collection',esc(status(r.collection_status)))]:[])])+(partial?'<p>Supported label only; the complete numeric partition could not be released.</p>':''),r);
   }).join('');
  }
  if(!rows.length&&result.complete!==false){const text=reference?'No reference definition matches this search.':table.id==='lab_npu_code_coverage'?'No observed-code evidence was supplied for this selection.':/^atlas_/.test(table.id)?'No supported observations were released for this scope. This does not establish zero observations.':'No result in this screened evidence scope. Missing evidence does not establish zero observations.';answer=card(table.title,'<p>'+text+'</p><p>Check the exact field and collection status with the source owner.</p>');}
  if(reference&&rows.length)answer='<h2>NPU reference matches</h2><p>Reference names do not establish observed test use.</p><ul class="result-list">'+rows.map((r,i)=>'<li><strong>'+esc(r.code)+'</strong> '+esc(r.label)+' <button data-definition="'+i+'">Open exact definition · '+esc(r.code)+'</button></li>').join('')+'</ul>';
  if(table.id==='registry_field_summaries'){
   const policyFields=(window.DALYCARE_REGISTRY_V2_RESOURCE?.fields||[]).filter(r=>!source||r.table_name===source);
   const discovered=(window.DALYCARE_SEARCH?.fields||[]).filter(f=>!source||window.DALYCARE_SEARCH.sources[f[0]]===source);
   let shortcuts='';
   if(source&&!field&&Array.isArray(criteria.fields)){
    const mapped=discovered.filter(([,id])=>criteria.fields.includes(id));
    shortcuts='<p><strong>'+mapped.length+' matching schema fields in this theme</strong> · '+criteria.fields.length+' configured definitions. Presence in the schema does not establish a usable value.</p>'+
     (mapped.length?'<nav class="topic-links" aria-label="Fields present in this registry theme">'+mapped.map(([,id,label])=>
      '<a href="'+esc(window.DALYCARE_SHELL.fieldLink(source,id,undefined,'registry_field_summaries'))+'">Registry assessment · '+(label?esc(label)+' · ':'')+'<code>'+esc(source+'.'+id)+'</code></a>').join('')+'</nav>':'');
   }
   answer=shortcuts+'<p>'+policyFields.length+' configured policy fields'+(source?' for '+esc(source):'')+' · '+discovered.length+' discovered schema fields in this source scope. This page shows '+rows.filter(r=>r.summary_status==='published').length+' published summaries among '+rows.length+' displayed field outcomes.</p>'+answer;
  }
  if(result.measurements?.length){
   const shown=new Set(rows.filter(r=>r.data_shape==='long_descriptor_table').map(r=>r.semantic_id));
   const links=result.measurements.filter(r=>!shown.has(r.semantic_id)&&replay(r));
   if(links.length)answer='<details'+(links.length<=12?' open':'')+'><summary>Measurement definitions using this field · '+links.length+'</summary>'+
    '<p>Select a name and result column to verify the exact mapping and its citation. Definitions alone do not establish observations.</p>'+
    '<ul class="result-list">'+links.map(r=>'<li>'+definition(r)+'</li>').join('')+'</ul></details>'+answer;
  }
  const contextSource=source||([...new Set(rows.map(sourceOf).filter(Boolean))].length===1?sourceOf(rows[0]):'');if(contextSource)answer+=context({source_name:contextSource,raw_column:field});
  if(['npu_display_dictionary','lab_npu_code_coverage'].includes(table.id))answer+='<p><a href="DALYCARE_outputs.html?table=npu_display_dictionary">Reference definitions</a></p>';
  const title=esc(table.title),raw='<div class="table-scroll" tabindex="0" role="region" aria-label="'+title+' · Scroll for more columns"><table><caption>'+title+'</caption><thead><tr>'+rawColumns.map(c=>'<th scope="col">'+esc(c.label||c.key)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+rawColumns.map(c=>'<td>'+esc(format(row[c.key],c.key,row))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  const range=rows.length&&result.next_offset!=null?' · Showing '+(result.next_offset-rows.length+1)+'–'+result.next_offset:'';
  const directory=window.DALYCARE_DIRECTORY;
  const selected=criteria.measurement&&rows[0],url=selected&&replay(selected);
  const identity=[table.id,source,field,selected?.raw_descriptor,selected?.value_column,directory?.run_id,directory?.build_id&&'build '+directory.build_id].filter(Boolean).map(esc).join(' / ');
  const citation=url?'<br>Replay or paste this citation in the atlas search<br><a data-replay aria-label="Replay exact measurement" href="'+esc(url)+'"><code>'+esc(url)+'</code></a>':'';
  const limit=table.status==='limited'?'<p class="scope">Limited evidence · '+esc(table.reason||'Completeness unverified')+'</p>':'';
  const basis=table.row_grain?'<p>'+esc(table.row_grain)+'</p>':'';
  const csv=reference?'':'<a download href="downloads/'+esc(table.id)+'.csv">Download complete screened table · '+title+' · All scopes</a>';
  const evidence=rows.length?'<details'+(!answer?' open':'')+'><summary>Inspect screened evidence · '+title+'</summary>'+basis+raw+csv+'</details>':'';
  target.innerHTML=limit+answer+'<p class="evidence-caption">Source-field context is retained when values are withheld. '+esc(origin)+' · '+(result.complete===false?'At least ':'')+result.total_matches+' matching screened rows'+range+
   (result.reference_context?' · Navigation context only; reference definitions do not establish observed membership':'')+'<br>'+(url?identity+citation:'<code>'+identity+'</code>')+'</p>'+evidence+
   (result.complete!==false&&result.next_offset<result.total_matches?'<button data-next>Next page</button>':'');
  target.querySelectorAll('[data-definition]').forEach(button=>button.onclick=()=>window.DALYCARE_SHELL.showDefinition(rows[Number(button.dataset.definition)],true));
 }
 window.DALYCARE_TOPIC={selection,render,renderTable,topics,meanings};
})(window);
