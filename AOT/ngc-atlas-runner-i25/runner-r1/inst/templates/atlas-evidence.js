// Local research workspace. All screened row access stays behind atlas-reader.js.
(function (window, document) {
  'use strict';
  const modes={audit:'Evidence finder',fields:'Fields',sources:'Sources',measurements:'Measurements',coverage:'Years and regions'};
  const coverage={
    atlas_temporal_coverage:'Date field',atlas_temporal_coverage_years:'Year',
    atlas_spatial_region_counts:'Region',atlas_date_quality_counts:'Date quality',atlas_coverage_status:'Collection'
  };
  const registry='registry_field_summaries', profiles='column_profiles', labs='lab_npu_code_coverage';
  const semantic='semantic_dictionary', vitals='SP_VitaleVaerdier', reference='npu_reference_search';
  const pageSize=12;
  // One decision per exact pair, in the same order as the screened shards.
  // Never infer permission from a label, a count, or a published row alone.
  function registryAuthority(table,s,f){
    const closed={field_protection:'unknown',effective_action:'abstain',evidence_scope:'unavailable',
      decision_reason:'Registry permission unavailable. Cite identity only and check with the data custodian.'};
    if(!s||!f||!Array.isArray(table?.shards)||!Array.isArray(table.authority)||!Array.isArray(table.decision_indices))return closed;
    let offset=0,hit=-1;
    for(const shard of table.shards){
      if(!Array.isArray(shard?.fields))return closed;
      for(const pair of shard.fields){
        if(!Array.isArray(pair)||pair.length!==2)return closed;
        if(pair[0]===s&&pair[1]===f){
          if(hit!==-1)return closed;
          hit=offset;
        }
        offset++;
      }
    }
    if(hit===-1||offset!==table.decision_indices.length)return closed;
    const i=table.decision_indices[hit],rule=Number.isSafeInteger(i)&&i>=0&&table.authority[i];
    if(typeof rule?.decision_reason!=='string'||!rule.decision_reason.trim())return closed;
    const {field_protection:p,effective_action:action,evidence_scope:scope}=rule;
    if(action==='abstain'&&scope==='unavailable'&&['schema_only','protected_field','unknown'].includes(p))return rule;
    if(p==='schema_only'&&((action==='cite_grouped'&&scope==='distribution')||
      (action==='cite_assessed_counts'&&scope==='assessed_counts_only')))return rule;
    return closed;
  }
  const text=x=>String(x??'');
  const escape=x=>text(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const lower=x=>text(x).trim().toLowerCase();
  const plain=x=>text(x).replace(/_/g,' ');
  const key=(...items)=>items.filter(i=>i!==''&&i!=null).join(' / ');
  const full=(s,f)=>f?s+'.'+f:s;
  const count=x=>Number.isSafeInteger(x)&&x>=0;
  const quantity=(n,noun)=>count(n)?n.toLocaleString('en-US')+' '+noun:noun+' not released';
  const safeIdentifier=x=>typeof x==='string'&&!!x.trim();
  const option=(value,label,current)=>'<option value="'+escape(value)+'"'+(value===current?' selected':'')+'>'+escape(label)+'</option>';
  const output=(table,source,field='',extra)=>{
    const {run_id:run,build_id:build}=window.DALYCARE_DIRECTORY;
    return 'DALYCARE_outputs.html?'+new URLSearchParams({table,...(source?{source}:{}),...(field?{field}:{}),...(extra||(run&&build?{run,build}:{}))});
  };
  const calendar=(source,table)=>output(table||'atlas_temporal_coverage',source,'',{view:'timeplace'});
  const definition=code=>'DALYCARE_clinical.html#laboratory/lab-npu?'+new URLSearchParams({q:code,item:code});
  const definitionLabel=item=>(item.reference==='active'?'Pinned definition':item.reference==='reviewed_legacy_reference'?'Legacy reference':'Check reference')+' · '+item.code;
  const styles='<style>'+
    '.ae-view{color:#173843;overflow-wrap:anywhere;line-height:1.5;min-width:0}'+
    '.ae-view *{box-sizing:border-box;min-width:0}.ae-view p{margin:.35rem 0}'+
    '.ae-view :is(input,select,button){border:1px solid #6c888b;background:white;color:#10323e;padding:.48rem .68rem;border-radius:.42rem;font:inherit;max-width:100%;min-height:2.6rem}'+
    '.ae-view :is(button,summary){cursor:pointer;font-weight:650}.ae-view button:hover{background:#e8f4f1}'+
    '.ae-view .ae-apply{background:#00665e;color:white;border-color:#00665e}.ae-view .ae-apply:hover{background:#104840}'+
    '.ae-view .ae-form,.ae-actions,.ae-pager{display:flex;flex-wrap:wrap;gap:.55rem;align-items:end}'+
    '.ae-form label{flex:1 1 11rem;font-weight:650;display:grid;gap:.25rem}.ae-form .ae-find{flex:2 1 18rem}'+
    '.ae-form :is(input,select){width:100%;font-weight:400}.ae-view .ae-mute{font-size:.92em;color:#455f66}'+
    '.ae-results{border:1px solid #c7d9d6;background:#fff;border-radius:.65rem;margin-top:.7rem}'+
    '.ae-row+.ae-row{border-top:1px solid #c7d9d6}.ae-view .ae-row>button{display:flex;width:100%;align-items:center;gap:.4rem 1rem;flex-wrap:wrap;text-align:left;background:transparent;border:0;padding:.72rem .95rem;font-weight:400}'+
    '.ae-view .ae-row>button:is(:hover,[aria-expanded=true]){background:#e7f3f0}.ae-row>button>span:first-child{flex:2 1 17rem}.ae-row>button>span:nth-child(2){flex:1 1 15rem}'+
    '.ae-view .ae-id{color:#00665e;font-weight:650}.ae-row code{display:inline;color:#334e56;font-size:.92em;white-space:normal}.ae-row>button code{display:block}'+
    '.ae-preview{padding:.75rem 1rem 1rem;border-left:4px solid #00665e;background:#f8fbfa}'+
    '.ae-view a{color:#00665e;text-decoration:underline;text-underline-offset:.2em;font-weight:600}.ae-view .ae-actions{align-items:center;gap:.55rem 1.15rem;margin-top:.6rem}'+
    '.ae-stop{background:#fff3dd;border-left:4px solid #a3691b;color:#603909;padding:.6rem .85rem}.ae-pager{align-items:center;justify-content:space-between;margin-top:.8rem}'+
    '.ae-view :focus-visible{outline:3px solid #ab5904;outline-offset:2px}.ae-view [tabindex],.ae-view :is(button,input,select,a){scroll-margin-block:4.2rem}'+
    '.ae-compare{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:.5rem}.ae-compare section{background:white;border:1px solid #c7d9d6;padding:.65rem;border-radius:.4rem}'+
    '</style>';

  function mount(container,options={},fieldTools){
    const dir=window.DALYCARE_DIRECTORY, index=window.DALYCARE_SEARCH, reader=window.DALYCARE_OUTPUTS;
    let active=true,revision=0,timer,queue=Promise.resolve(),visible=[],returnFocus='';
    const state={
      mode:Object.hasOwn(modes,options.mode)?options.mode:'audit', q:text(options.q),
      source:text(options.source),year:text(options.year),compare:text(options.compare),
      page:Number.isSafeInteger(options.page)&&options.page>=0?options.page:0,
      preview:text(options.preview),focus:text(options.focus),family:text(options.family)
    };
    if(state.mode!=='coverage')state.year=state.compare='';
    if(!state.source||state.source===state.compare)state.compare='';
    const cache=new Map(), issues=new Set(), byTable=new Map(), sources=new Map(), fields=new Map();
    const exactField=(s,f)=>fields.get(JSON.stringify([s,f]));
    const snapshot=()=>({...state});
    const handlers={click:action,input:input,submit:submit,change:change,focusin:remember,keydown:keyDown};
    function destroy(){
      active=false; clearTimeout(timer);
      for(const [name,fn] of Object.entries(handlers))container.removeEventListener(name,fn);
      cache.clear();
    }
    function fail(){
      container.innerHTML='<p role="alert">Evidence unavailable. Reopen the complete export from one build.</p>';
    }
    try {
      if(!reader||!dir||!dir.build_id||dir.schema_version!==2||index?.build_id!==dir.build_id||index.schema_version!==1||
         !Array.isArray(index.fields)||!Array.isArray(index.sources)||!Array.isArray(dir.tables))throw Error();
      for(const t of dir.tables)byTable.set(t.id,t);
      for(const s of dir.sources||[])if(safeIdentifier(s.table_name))sources.set(s.table_name,s);
      for(const [i,f,label] of index.fields){
        const s=index.sources[i],id=JSON.stringify([s,f]);
        if(!Number.isInteger(i)||!safeIdentifier(s)||!safeIdentifier(f)||fields.has(id))throw Error();
        if(!sources.has(s))sources.set(s,{table_name:s});
        fields.set(id,{s,f,label,table:profiles,type:'Field',identity:key(s,f),
          status:label?'Reviewed display name':'Definition unavailable',note:'Source records · check availability'});
      }
    }catch{fail();return {ready:Promise.resolve(),snapshot,destroy};}
    for(const [name,fn] of Object.entries(handlers))container.addEventListener(name,fn);

    // The reader is sequential. Never expose a prefix as a complete evidence family.
    async function read(table,source='',field='',query=''){
      const id=JSON.stringify([table,source,field,query]);
      const entry=byTable.get(table);
      if(!entry||!['available','limited'].includes(entry.status)){
        issues.add(table+' · '+plain(entry?.status||'not supplied'));return [];
      }
      if(entry.status==='limited')issues.add(table+' · limited export');
      if(cache.has(id))return cache.get(id);
      const collected=[];
      try{
        let offset=0,total;
        do{
          if(!active)return [];
          const result=await reader.scanTable(table,query,0,undefined,undefined,{source,field,offset,explicitFull:true});
          if(!result.complete||!count(result.total_matches)||!Array.isArray(result.rows)||
             (total!==undefined&&result.total_matches!==total)||result.next_offset!==offset+result.rows.length||
             result.next_offset>result.total_matches||(!result.rows.length&&offset<result.total_matches))throw Error();
          total=result.total_matches;
          collected.push(...result.rows);
          offset=result.next_offset;
        }while(offset<total);
        if(table!==profiles&&table!==reference)cache.set(id,collected);
        return collected;
      }catch{issues.add(table+' · read incomplete');return [];}
    }

    function sourceRows(){
      return [...sources.values()].map(r=>({s:r.table_name,identity:r.table_name,table:'sources',type:'Source',
        label:[r.domain,r.subdomain].filter(Boolean).join(' · '),status:'Collection · '+plain(r.load_status||'unknown'),
        note:/^embedded_fields/.test(r.load_status)?'Embedded resource · separate table unverified':'Whole source · inspect fields and dates'}));
    }
    function assessment(r){
      const s=r.table_name,f=r.source_column;
      const authority=registryAuthority(byTable.get(registry),s,f);
      const abstain=authority.effective_action==='abstain';
      const status=r.summary_status==='published'?(abstain?'Identity only':'Published '+(r.kind==='numeric'?'numeric bands':'recorded codes')):
        plain(reader.formatValue(r.summary_status||'not_assessed','summary_status',r));
      const note=abstain?(authority.field_protection==='protected_field'?'Protected field · identity only':'No registry counts approved'):
        count(r.denominator_n)?quantity(r.denominator_n,'distinct people')+' assessed'+(count(r.n_valid)?' · '+r.n_valid+' usable':''):'Person denominator unavailable';
      return {table:registry,s,f,label:r.label,type:'Registry assessment',identity:key(s,f),status,note,authority,
        terms:[r.topic,r.phase,r.summary_status,r.kind],absent:r.summary_status==='field_absent',row:r};
    }
    async function measurementRows(includeAll){
      const out=[];
      for(const r of await read(registry)){
        if((includeAll||r.kind==='numeric')&&r.table_name&&r.source_column)out.push(assessment(r));
      }
      if(!includeAll){
        // Same reviewed identities as the clinical shell's height, weight and BMI tasks.
        for(const f of ['bmi','height_in_cm','weight_in_kg']){
          const item=exactField('SP_PatientInfo',f);
          if(item)out.push({...item,note:'Source records · stored unit unverified'});
        }
      }
      if(sources.has(vitals)){
        for(const r of await read(semantic,vitals)){
          if(r.source_name!==vitals||r.data_shape!=='long_descriptor_table'||!r.raw_descriptor||!r.raw_column||!r.value_column)continue;
          const current=r.evidence_file==='current panel: vital_descriptors'&&r.mapping_status!=='saved_definition_inventory_unassessed';
          out.push({table:semantic,type:'Measurement name',s:vitals,f:r.value_column,
            label:r.raw_descriptor+(r.clinical_variable?' · '+r.clinical_variable:''),identity:key(vitals,r.raw_column,r.raw_descriptor,r.value_column),
            status:current?'Current descriptor · counts unavailable':'Reference only · current use unverified',
            note:'Name field · '+r.raw_column+' · stored unit unverified',terms:[r.raw_descriptor,r.clinical_variable,r.raw_column,full(vitals,r.raw_column),r.semantic_id],row:r});
        }
      }
      const hidden=new Set();
      for(const r of await read(labs)){
        const s=r.table_name,f=r.code_column;
        if(!s||!f)continue;
        // Withheld code rows do not reveal which tests, or how many tests, were recorded.
        const code=r.value_privacy_status==='published'&&/^NPU\d{4,5}$/.test(r.lab_code)?r.lab_code:'';
        const identity=key(s,f,code);
        if(!code&&hidden.has(identity))continue;
        if(!code)hidden.add(identity);
        out.push({s,f,identity,table:labs,type:'Laboratory usage',label:code||'Laboratory code column',
          status:code?'Screened laboratory code':'Code identities withheld or unavailable',
          note:code&&r.count_privacy_status==='published'&&count(r.n)?quantity(r.n,'source records'):'Usage counts unavailable',code});
      }
      return out;
    }
    async function calendarRows(){
      const out=[];
      for(const [table,type] of Object.entries(coverage)){
        for(const r of await read(table)){
          const s=r.table_name,f=r.date_column||r.region_column||r.column_name||'';
          if(!s)continue;
          const item={table,type,s,f,row:r,identity:key(s,f)};
          if(type==='Date field'){
            item.status=f?'Selected date field':'No date field identified';
            item.note=r.event_meaning||'Event meaning unverified';
          }else if(type==='Collection'){
            item.identity=key(s,r.dimension,f);item.label=plain(r.dimension);
            item.status='Release · '+plain(r.release_status||'unknown');item.note='Collection · '+plain(r.collection_status||'unknown');
          }else{
            const basis=r.coverage_basis||r.count_basis;
            if(type==='Year'&&basis==='source_date_range'){
              if(!state.source||state.source===s||state.compare===s)issues.add(s+' · source date range withheld. A range cannot establish observed years.');
              continue;
            }
            if(type==='Year'&&!/^\d{4}$/.test(r.year))continue;
            if(type==='Region'&&!r.region_code)continue;
            if(type==='Date quality'&&!r.quality_state)continue;
            item.year=type==='Year'?text(r.year):'';
            item.label=item.year||r.region_name||plain(r.quality_state)||text(r.region_code);
            item.identity=key(s,f,item.year||r.region_code||r.quality_state);
            const released=(basis==='person_supported_complete_partition'||type==='Date quality'&&r.partition_complete===true)&&
              (!r.count_privacy_status||r.count_privacy_status==='published')&&count(r.n_rows);
            item.status=released?quantity(r.n_rows,'source records'):'Record count withheld or unavailable';
            item.note=type==='Region'?'Region code · '+r.region_code:type==='Year'?'Source year · event unverified':'Source date check';
          }
          out.push(item);
        }
      }
      return out;
    }
    function match(row,query){
      if(!query)return true;
      if(/^npu\d/.test(query))return lower(row.code)===query;
      const names=[row.identity,full(row.s,row.f),row.f,row.label,row.code,...(row.terms||[])].filter(Boolean);
      if([...names,row.table+'.csv · '+row.identity,row.table+'.csv',row.table].some(v=>lower(v)===query))return true;
      // Complete keys are literal. A typo in source.field must never broaden to a prefix match.
      if(/[./·]/.test(query)||/^npu\d/.test(query))return false;
      const haystack=lower([...names,row.s,row.status,row.type].join(' '));
      return query.split(/\s+/).every(word=>haystack.includes(word));
    }
    async function collect(){
      const {mode,source,compare,year,family}=state,q=lower(state.q);
      let all=[];
      if(mode==='sources'||mode==='audit')all.push(...sourceRows());
      if(mode==='fields'||mode==='audit')all.push(...fields.values());
      const expanded=mode==='audit'&&!!(q||family||source);
      if(mode==='measurements'||expanded){
        const items=await measurementRows(expanded);
        const code=q.replace(/^npu_display_dictionary\.csv · /,'').toUpperCase();
        if(/^NPU\d{4,5}$/.test(code)){
          if(items.some(r=>r.table===labs&&!r.code&&(!source||source===r.s)))issues.add('Laboratory code identities are withheld or unavailable. A definition cannot establish use.');
          if(!source){
            const matches=(await read(reference,'','',code)).filter(r=>r.code===code);
            if(matches.length>1)issues.add('Ambiguous reference identity. Check the original dictionary.');
            if(matches.length===1){
              try{
                const r=reader.npuDefinition?await reader.npuDefinition(matches[0]):matches[0];
                const origin=r.status==='active'?'Pinned collection release':r.status==='reviewed_legacy_reference'?'Reviewed legacy reference · fallback':'Provenance unverified';
                items.push({table:'npu_display_dictionary',type:'NPU definition',s:'',label:r.label,
                  code:r.code,identity:r.code,reference:r.status,status:'Reference only · '+origin,
                  note:'Local grouping, observed use and stored unit unverified'});
              }catch{issues.add('Reference unavailable. The exact definition could not be verified.');}
            }
          }else issues.add('Remove the source filter for independent reference definitions.');
        }
        all=items.concat(all);
      }
      if(mode==='coverage'||expanded)all.push(...await calendarRows());
      const scope=all.filter(r=>!source||r.s===source||compare&&r.s===compare);
      const years=[...new Set(scope.map(r=>r.year).filter(Boolean))].sort().reverse();
      const families=[...new Set(all.map(r=>r.type))].sort();
      if(mode==='audit'&&!expanded)families.push('Registry assessment','Measurement name','Laboratory usage',...Object.values(coverage));
      const rows=scope.filter(r=>(!year||r.year===year)&&(!family||r.type===family)&&match(r,q));
      const order=r=>{
        if(r.absent)return 4;
        if(r.type==='NPU definition'||r.table==='sources'&&lower(r.s)===q)return 0;
        if(r.table===registry)return 1;
        if(r.table===profiles)return [full(r.s,r.f),r.identity,r.f].some(v=>lower(v)===q)?1:3;
        return 2;
      };
      rows.sort((a,b)=>order(a)-order(b)||(b.year||'').localeCompare(a.year||'')||text(a.s).localeCompare(b.s));
      return {rows,years,families,all};
    }

    function link(url,label){
      return '<a href="'+escape(url)+'" target="_blank" rel="noopener noreferrer" aria-label="'+
        escape(label.endsWith('(new tab)')?label:label+' (new tab)')+'">'+escape(label)+' <span aria-hidden="true">↗</span></a>';
    }
    function profile(r){
      if(!r)return '<p>Exact profile unavailable. Confirm the field with the source owner.</p>';
      if(r.is_sensitive||r.value_privacy_status==='protected_field'||r.numeric_privacy_status==='protected_field')return '<p>Protected field · schema only.</p>';
      if(r.availability_privacy_status==='registry_identity_only')return '<p>Field identity only. Confirm permission with the data custodian before citing counts.</p>';
      const held=r.availability_privacy_status&&r.availability_privacy_status!=='published';
      const total=quantity(r.n_rows,'source records');
      const availability=held?'Availability withheld · '+plain(r.availability_privacy_status):
        'Value recorded in '+quantity(r.n_available,'source records')+' · '+quantity(r.n_missing,'missing records');
      return '<p>'+escape([r.column_type||'Type unavailable',total,availability].join(' · '))+'</p>'+
        '<p>Records can repeat for one person. Verify the clinical definition, stored unit and timing separately.</p>';
    }
    async function preview(item,position){
      const {s,f,table,identity,row:r,code}=item,actions=[];
      const addField=(source,field)=>{
        if(!exactField(source,field))return;
        const name=full(source,field);
        actions.push(link(output(profiles,source,field),'Record profile · '+name));
      };
      let detail='',storage='';
      if(table===profiles){
        const values=await read(profiles,s,f);
        const detailRow=values.length===1&&values[0].table_name===s&&values[0].column_name===f?values[0]:null;
        storage=detailRow?.column_type;
        detail=profile(detailRow);
        addField(s,f);
        // Check the descriptor only on preview. No assessment rows are needed for a profile.
        if(/^RKKP_/.test(s)&&['available','limited'].includes(byTable.get(registry)?.status)){
          try{
            const descriptor=await reader.ensureDescriptor(registry);
            if(descriptor.shards.some(shard=>shard.fields?.some(([source,field])=>source===s&&field===f)))
              actions.push(link(output(registry,s,f),'Registry assessment · '+full(s,f)));
          }catch{issues.add(registry+' · assessment index unavailable');}
        }
        if(byTable.has(semantic))actions.push(link(output(semantic,s,f),'Meaning and provenance · '+full(s,f)));
      }else if(table===registry){
        const {authority}=item;
        const abstain=authority.effective_action==='abstain';
        const exclusions=abstain?[]:[['n_missing','missing'],['n_unrecognised','unrecognised'],['n_invalid','invalid'],['n_conflicting','conflicting']]
          .filter(([name])=>count(r[name])).map(([name,label])=>quantity(r[name],label));
        detail='<p'+(abstain?' class="ae-stop"':'')+'><strong>'+(abstain?'Do not cite counts. ':'')+'</strong>'+escape(authority.decision_reason)+'</p>'+
          '<p>'+escape([plain(r.topic),plain(r.phase),plain(r.kind),...exclusions].filter(Boolean).join(' · '))+'</p>';
        if(r.kind==='numeric'&&authority.field_protection==='schema_only')detail+='<p>'+escape(r.unit_status==='verified'&&r.unit_code?'Verified stored unit · '+r.unit_code:'Stored unit unverified.')+'</p>';
        detail+='<p>One assessment per exact registry field. Check the form revision and event date before defining a study population.</p>';
        actions.push(link(output(registry,s,f),'Registry assessment · '+full(s,f)));
        if(!item.absent)addField(s,f);
      }else if(table==='sources'){
        const values=await read('sources',s);
        const one=values.length===1&&values[0].table_name===s?values[0]:null;
        detail='<p>'+escape(one?quantity(one.n_rows,'source records'):'Whole-source denominator unavailable')+
          ' · '+[...fields.values()].filter(row=>row.s===s).length+' indexed fields. People may contribute repeated records.</p>';
        actions.push(link('DALYCARE_outputs.html?'+new URLSearchParams({view:'fields',source:s}),'Fields in '+s));
        if(byTable.has('sources'))actions.push(link(output('sources',s),'Source inventory · '+s));
      }else if(table===semantic){
        detail='<p>'+escape(r.semantic_meaning||'Definition unavailable')+'</p>'+
          '<p>Keep <code>'+escape(full(s,r.raw_column))+'</code> = <strong>'+escape(r.raw_descriptor)+'</strong> with <code>'+escape(full(s,f))+'</code>. The shared result column cannot establish this measurement’s distribution.</p>';
        const href=reader.measurementLink?.(r);
        if(href)actions.push(link(href,'Exact measurement and citation · '+r.raw_descriptor+' · '+f));
        addField(s,r.raw_column);
        addField(s,f);
      }else if(table===labs){
        detail='<p>Source records may repeat. The code column cannot establish the result field, stored unit, test year or patient denominator.</p>';
        actions.push(link(output(labs,s),'Laboratory usage · '+s));
        addField(s,f);
      }else if(table==='npu_display_dictionary'){
        detail='<p>The reference definition describes terminology. It cannot verify source membership, specimen collection or a recorded result.</p>';
      }else if(coverage[table]){
        detail='<p>'+escape(plain(r.selection_basis||r.coverage_basis||r.count_basis||''))+'</p>'+
          '<p>Coverage is source-wide. A year cannot date a specific test. Annual and regional counts are independent and cannot identify common people.</p>';
        actions.push(link(calendar(s,table),item.type+' evidence · '+s));
        addField(s,f);
      }
      if(code)actions.push(link(definition(code),definitionLabel(item)));
      if(s&&table!=='atlas_temporal_coverage'&&byTable.has('atlas_temporal_coverage'))actions.push(link(calendar(s),'Years and regions · '+s));
      // Pass only the screened selection, never a row or the search text.
      if(fieldTools&&exactField(s,f))actions.unshift(fieldTools({s,f,table,identity,storage,
        label:exactField(s,f).label,item:table===semantic?r.semantic_id:''}));
      return '<div class="ae-preview">'+detail+'<p class="ae-mute">Evidence key · <code>'+escape(table+'.csv · '+identity)+'</code></p>'+
        '<p class="ae-mute">↗ Opens a local page in a new tab.</p><div class="ae-actions">'+actions.join('')+
        '<button type="button" data-ae-id="return-'+position+'" data-ae-return="'+position+'">Return to '+escape(item.code||full(s,f))+'</button></div></div>';
    }
    function rowHtml(item,i,detail){
      const label=item.label||item.code||full(item.s,item.f);
      const name=item.s?full(item.s,item.f):item.code;
      const title=item.type+' · '+label;
      return '<div class="ae-row"><button type="button" data-ae-id="row-'+i+'" data-ae-row="'+i+'" aria-expanded="'+!!detail+'">'+
        '<span><span class="ae-id">'+escape(title)+'</span>'+(label!==name?'<code>'+escape(name)+'</code>':'')+'</span>'+
        '<span>'+escape(item.status)+'<span class="ae-mute" style="display:block">'+escape(item.note)+'</span></span>'+
        '<b class="ae-id">'+(detail?'Close':'Preview')+'</b></button>'+detail+
        (item.code&&!detail?'<p style="padding:0 1rem .5rem">'+link(definition(item.code),definitionLabel(item)+' (new tab)')+'</p>':'')+'</div>';
    }
    function compareYears(rows){
      if(state.mode!=='coverage'||!state.source||!state.compare||!rows.some(r=>r.year))return '';
      return '<p><b>Compare source calendars</b> · Separate records for each source. No linkage or shared population established.</p>'+
        '<div class="ae-compare">'+[state.source,state.compare].map(s=>{
          const years=rows.filter(r=>r.s===s&&r.year);
          return '<section><b>'+escape(s)+'</b><p>'+
            (years.map(r=>escape([r.f||'Date field unknown',r.year,r.status].join(' · '))).join('<br>')||'No matching year evidence in this selection.')+'</p></section>';
        }).join('')+'</div>';
    }
    function form(years,families,all){
      const names=[...new Set([...sources.keys(),...all.map(r=>r.s),state.source,state.compare].filter(Boolean))].sort();
      const list=(name,label,values,first,current)=>'<label>'+label+'<select data-ae-id="'+name+'">'+
        option('',first,current)+[...new Set([...values,current].filter(Boolean))].map(s=>option(s,s,current)).join('')+'</select></label>';
      return '<form class="ae-form" role="search" aria-label="Screened evidence">'+
        '<label>Explore<select data-ae-id="mode">'+Object.entries(modes).map(([v,label])=>option(v,label,state.mode)).join('')+'</select></label>'+
        '<label class="ae-find">Find a name, code or full key<input data-ae-id="q" value="'+escape(state.q)+'" type="search" autocomplete="off" spellcheck="false" maxlength="1024"></label>'+
        list('source','Source',names,'All sources',state.source)+
        (families.length>1||state.family?list('family','Evidence type',families,'All types',state.family):'')+
        (state.mode==='coverage'?list('year','Source year',years,'All years',state.year)+
          (state.source?list('compare','Compare with',names.filter(s=>s!==state.source),'No comparison',state.compare):''):'')+
        '<button data-ae-id="find" class="ae-apply">Find</button>'+
        '<button data-ae-id="clear" type="button">Clear</button></form>';
    }
    function hints(){
      const help={
        fields:'Use source.field for an exact match. Preview keeps your place in the list.',
        sources:'Each source has its own collection status. A field listing alone cannot establish coverage.',
        audit:'Enter a source, source.field, NPU code or the complete evidence key from a preview. Entering a term also checks measurements and coverage.',
        measurements:'Registry summaries count people. Measurement names identify fields. Enter an exact NPU code to check the independent reference dictionary.',
        coverage:'Source years, regional records and date checks are separate. Missing years do not imply zero records. Select a source to compare calendars.'
      };
      return '<p class="ae-mute">'+help[state.mode]+' Keep personal details out.</p>'+
        (state.year?'<p class="ae-stop">Only source years are shown. This selection cannot date tests or restrict regional counts.</p>':'');
    }
    function pager(total){
      if(total<=pageSize)return '';
      const button=(name,label,enabled)=>'<button type="button" data-ae-id="'+name+'"'+(enabled?'':' disabled')+'>'+label+'</button>';
      return '<div class="ae-pager">'+button('previous','Previous',state.page>0)+'<span>Page '+(state.page+1)+' of '+Math.ceil(total/pageSize)+'</span>'+
        button('next','Next',(state.page+1)*pageSize<total)+'</div>';
    }
    const identity=item=>JSON.stringify([item.table,item.identity]);
    function target(id){
      return /^[a-z0-9-]+$/.test(id)?container.querySelector('[data-ae-id="'+id+'"]'):null;
    }
    function focus(id){
      const el=target(id);
      if(!el)return;
      el.focus({preventScroll:true});
      el.scrollIntoView({block:'nearest'});
    }
    async function draw(task){
      if(!active||task!==revision)return;
      issues.clear();
      const {rows,years,families,all}=await collect();
      if(!active||task!==revision)return;
      state.page=Math.min(state.page,Math.max(0,Math.ceil(rows.length/pageSize)-1));
      const offset=state.page*pageSize,page=rows.slice(offset,offset+pageSize);
      const selected=page.findIndex(item=>identity(item)===state.preview);
      if(selected<0)state.preview='';
      const detail=selected<0?'':await preview(page[selected],selected);
      if(!active||task!==revision)return;
      visible=page;
      const range=rows.length?' · showing '+(offset+1)+'–'+(offset+page.length):'';
      const matches=rows.length+' '+(rows.length===1?'entry':'entries')+' in selection'+range;
      const messages=[...issues].map(s=>'<p class="ae-stop">'+escape(s)+'</p>').join('');
      const waiting=target('q'),cursor=waiting?.selectionStart;
      const previous=container.contains(document.activeElement)?document.activeElement?.dataset?.aeId:'';
      const desired=returnFocus||previous;
      container.innerHTML=styles+'<div class="ae-view">'+form(years,families,all)+hints()+
        '<p role="status" aria-atomic="true" tabindex="-1" data-ae-id="total"><b>'+matches+'</b> · '+all.length+' entries in this view</p>'+
        messages+compareYears(rows)+(rows.length?'<div class="ae-results">'+page.map((r,i)=>rowHtml(r,i,i===selected?detail:'')).join('')+'</div>':
        '<p class="ae-stop">No matching evidence in this selection. Check the key and filters. Missing evidence does not establish absence.</p>')+
        pager(rows.length)+'</div>';
      returnFocus='';
      if(desired){
        focus(desired);
        if(desired==='q'&&typeof cursor==='number')target('q')?.setSelectionRange(cursor,cursor);
      }
    }
    function refresh(focusId='',delay=0){
      clearTimeout(timer);
      const task=++revision;
      returnFocus=focusId;
      const status=target('total');
      if(status)status.textContent='Checking screened evidence…';
      const schedule=()=>{queue=queue.then(()=>draw(task)).catch(()=>{if(active&&task===revision)fail();});return queue;};
      if(delay)timer=setTimeout(schedule,delay);
      else return schedule();
    }
    function resetPage(){
      state.page=0;
      state.preview='';
    }
    function remember(event){
      const id=event.target.dataset.aeId;
      if(id)state.focus=id;
    }
    function input(event){
      if(event.target.dataset.aeId!=='q')return;
      state.q=event.target.value;resetPage();refresh('',250);
    }
    function submit(event){
      event.preventDefault();
      state.q=target('q').value;resetPage();refresh('total');
    }
    function change(event){
      const {aeId:id}=event.target.dataset;
      if(!['mode','source','family','year','compare'].includes(id))return;
      state[id]=event.target.value;
      if(id==='mode')state.family=state.compare=state.year='';
      if(id==='source'&&(!state.source||state.source===state.compare))state.compare='';
      if(id==='year'&&state.year)state.family='';
      if(id==='family'&&state.family&&state.family!=='Year')state.year='';
      resetPage();refresh(id);
    }
    function action(event){
      const button=event.target.closest('button[data-ae-id]');
      if(!button||!container.contains(button))return;
      const {aeId:id,aeRow:position,aeReturn:back}=button.dataset;
      if(id==='clear'){
        state.source=state.year=state.compare=state.q=state.family='';
        resetPage();refresh('q');
      }else if(id==='previous'||id==='next'){
        state.page+=id==='previous'?-1:1;
        state.preview='';refresh('total');
      }else if(position!==undefined&&visible[position]){
        const key=identity(visible[position]);
        state.preview=state.preview===key?'':key;
        refresh(id);
      }else if(back!==undefined){
        state.preview='';refresh('row-'+back);
      }
    }
    function keyDown(event){
      if(event.key!=='Escape'||!state.preview||!event.target.closest('.ae-row'))return;
      const position=visible.findIndex(r=>identity(r)===state.preview);
      if(position>=0){event.preventDefault();state.preview='';refresh('row-'+position);}
    }
    container.innerHTML='<p role="status">Reading screened evidence…</p>';
    return {ready:refresh(state.focus),snapshot,destroy};
  }
  window.AtlasEvidence={mount,registryAuthority};
})(window,document);
