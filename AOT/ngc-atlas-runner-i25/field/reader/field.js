// I25 collection summary. Appended to the local workspace after its initial render.
;(function(window,document) {
  'use strict';
  const root=document.getElementById('workspace');
  if(!root || location.hash || typeof MutationObserver!=='function')return;
  const entry=window.DALYCARE_ENTRY,dir=window.DALYCARE_DIRECTORY,idx=window.DALYCARE_SEARCH;
  const valid=s=>typeof s==='string' && !!s.trim() && !/[\u0000-\u001f\ufffd]/.test(s);
  function unique(rows,key){
    return Array.isArray(rows) && rows.every(r=>valid(r?.[key])) &&
      new Set(rows.map(r=>r[key])).size===rows.length;
  }
  if(entry?.schema_version!==1 || dir?.schema_version!==2 || idx?.schema_version!==1 ||
    !valid(entry.run_id) || !valid(entry.build_id) || typeof entry.synthetic_validation!=='boolean' ||
    dir.run_id!==entry.run_id || dir.synthetic_validation!==entry.synthetic_validation ||
    dir.build_id!==entry.build_id || idx.build_id!==entry.build_id ||
    !unique(dir.sources,'table_name') || !unique(dir.tables,'id') ||
    !Array.isArray(idx.sources) || !idx.sources.every(valid) || !Array.isArray(idx.fields) ||
    !idx.fields.every(r=>Array.isArray(r)&&Number.isSafeInteger(r[0])&&valid(idx.sources[r[0]])&&valid(r[1])))return;

  const el=(name,label,cls)=>{
    const node=document.createElement(name);
    if(label)node.textContent=label;
    if(cls)node.className=cls;
    return node;
  };
  const link=(title,file,params={})=>{
    const a=el('a',title+' ↗');
    a.href=file+'?'+new URLSearchParams({...params,run:entry.run_id,build:entry.build_id});
    a.target='_blank';a.rel='noopener';
    a.setAttribute('aria-label',title+(params.source?' · '+params.source:'')+' (new tab)');
    return a;
  };
  const labels=new Map([
    ['ok','Loaded'],['failed','Failed'],['skipped','Skipped'],['skipped_risky_full_load','Skipped for size'],
    ['special_manual','Manual resource'],['manual_file_not_available','Manual file unavailable'],
    ['embedded_fields','Embedded fields'],['embedded_fields_represented','Embedded fields represented'],
    ['known_unavailable','Unavailable']
  ]);
  const available=new Map(dir.tables.map(t=>[t.id,t.status]));
  const rows=dir.sources.map(r=>({name:r.table_name,status:r.load_status}));
  const loaded=rows.filter(r=>r.status==='ok'),check=rows.filter(r=>r.status!=='ok');
  function row({name,status}){
    const item=el('li'),actions=el('span');
    item.append(el('strong',name),el('span',labels.get(status)||'Status unknown'));
    for(const [table,title] of [['sources','Load report'],['column_profiles','Fields'],['atlas_temporal_coverage','Dates']]){
      if(table!=='sources'&&status!=='ok')continue;
      const publication=available.get(table);
      if(publication==='available'||publication==='limited')
        actions.append(link(title+(publication==='limited'?' (limited)':''),'DALYCARE_outputs.html',{table,source:name}));
    }
    item.append(actions);
    return item;
  }
  function inventory(){
    if(!rows.length)return el('p','No source inventory in this build. Check the run details.');
    const drawer=el('details'),summary=el('summary',loaded.length+' of '+rows.length+' loaded');
    summary.append(el('span',check.length?check.length+' to check':'Review sources',check.length?'i25-warn':''));
    const controls=el('label','Show sources '),select=el('select'),list=el('ul');
    for(const [key,title,n] of [['check','To check',check.length],['loaded','Loaded',loaded.length],['all','All',rows.length]]){
      if(!n)continue;
      const option=el('option',title+' · '+n);
      option.value=key;select.append(option);
    }
    select.value=check.length?'check':'all';
    const render=()=>list.replaceChildren(...(select.value==='check'?check:select.value==='loaded'?loaded:rows).map(row));
    select.addEventListener('change',render);
    render();
    controls.append(select);
    drawer.append(summary,el('p','Each entry is a source or supporting resource. Loaded can mean schema only. Verify fields and dates before choosing a study period.'),controls,list);
    return drawer;
  }
  function phase(key){
    const s=entry.outcomes?.[key];
    return ['complete','partial','failed','not_started','running'].includes(s)?s.replace('_',' '):'unknown';
  }
  function mount(){
    if(root.dataset.view!=='home'||location.hash||root.querySelector('.i25-check'))return;
    const intro=root.querySelector('.ws-intro');
    if(!intro)return;
    const box=el('section','','i25-check'),brief=el('div'),action=el('div');
    box.setAttribute('aria-label','I25 · Check this build');
    const origin=entry.build_origin==='collection'?'Fresh collection':entry.build_origin==='offline_rebuild'?'Offline rebuild':'Origin unverified';
    const run=el('div','I25 · '+(entry.synthetic_validation?'Synthetic · ':'')+origin,'ws-kicker');
    const collection=phase('collection'),interpretation=phase('interpretation');
    brief.append(run,el('p','Collection '+collection+' · Interpretation '+interpretation,
      collection==='complete'&&interpretation==='complete'?'':'i25-incomplete'));
    if(loaded.length)brief.append(el('p','A source load can cover the schema alone.'));
    action.append(link('Check codes & distributions','I25_evidence.html'),
      el('p','Verify code use, units and whether a summary counts people or records.'));
    box.append(brief,inventory(),action);
    intro.after(box);
  }
  // Existing navigation replaces the workspace in place. Leave other views untouched.
  mount();
  new MutationObserver(mount).observe(root,{childList:true});
})(window,document);
