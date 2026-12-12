/* Render aggregate field metadata using the same bounded reader as the collection site. */
(function (window, document) {
  'use strict';
  const directory=window.ATLAS_DIRECTORY;
  const minimum=directory.minimum_cell_count;
  if(!Number.isSafeInteger(minimum) || minimum<5)throw new Error('Invalid minimum group size');
  const allowedCount=n=>Number.isSafeInteger(n) && (n===0 || n>=minimum);
  const reader=window.createAtlasShardReader(document,{
    directory:()=>directory, catalogue:()=>null,
    validationContext:()=>minimum, sameContext:(left,right)=>left===right,
    uniqueLocators:()=>true, optionalColumn:()=>false,
    validateRow(request,row,index) {
      if(request.t.id!=='fields' || !row.source || !row.column_name || !row.storage_type)
        throw new Error('Field identity is incomplete');
      const identity=request.s.fields?.[index];
      if(!identity || identity[0]!==row.source || identity[1]!==row.column_name)
        throw new Error('Field identity differs from its declared page');
      if(row.status==='withheld_or_unavailable' && row.available===null && row.missing===null)return;
      if(row.status==='released' && allowedCount(row.available) && allowedCount(row.missing) &&
         Number.isSafeInteger(row.available+row.missing) && row.available+row.missing>=minimum)return;
      throw new Error('Field count or release status is invalid');
    }
  });
  window.ATLAS_OUTPUTS=reader;
  const get=id=>document.getElementById(id);
  const status=get('status'), body=get('fields'), filter=get('field-filter');
  const query=new URLSearchParams(window.location.search);
  const requestedSource=query.get('source'),requestedField=query.get('field');
  const scoped=(source,field)=>(!requestedSource||requestedSource===source)&&(!requestedField||requestedField===field);
  const exactField=!!(requestedSource && requestedField);
  const fieldStatus=get('selected-status');
  const refreshTools=window.AtlasFieldView.bindTools(document,()=>({exactField,activeSearch:filter.value}));
  refreshTools();
  if(exactField) {
    get('selected-field').hidden=false;
    get('selected-identity').textContent=requestedSource+'.'+requestedField;
  }
  const back=query.get('from');
  if(back && /^guides\.html#quickstart\/quickstart-[^\s\\]*$/.test(back)) {
    get('back').href=back;get('back').hidden=false;
  }
  let page=0, table, shards=[], rows=[], busy=false;
  function render() {
    body.replaceChildren();
    const matches=window.createAtlasFieldMatcher(filter.value);
    const matching=rows.filter(row=>scoped(row.source,row.column_name)&&matches([row.source,row.column_name,row.storage_type]));
    for(const row of matching) {
      const tr=document.createElement('tr');
      for(const value of [row.source,row.column_name,row.storage_type,row.available,row.missing]) {
        const cell=document.createElement('td');
        cell.textContent=value===null?'Withheld or unavailable':String(value);
        tr.appendChild(cell);
      }
      body.appendChild(tr);
    }
    status.textContent='Page '+(page+1)+' of '+shards.length+' · '+matching.length+' matching fields';
    get('previous').disabled=page===0;
    get('next').disabled=page+1===shards.length;
  }
  async function show(index) {
    if(busy)return;
    busy=true;
    get('load').disabled=true;
    get('results').hidden=true;
    status.textContent='Loading field metadata…';
    if(exactField)fieldStatus.textContent='Checking screened availability…';
    try {
      table=await reader.ensureDescriptor('fields');
      shards=table.shards.filter(s=>!requestedSource&&!requestedField||s.fields.some(([source,field])=>scoped(source,field)));
      const shard=shards[index];
      if(!shard && exactField) {
        fieldStatus.textContent='No matching field was found in the screened directory.';
        status.textContent='';
        get('load').hidden=true;
        return;
      }
      if(!shard)throw new Error('No matching field page');
      rows=await reader.loadShard(table.id,shard.id);
      if(exactField) {
        const row=rows.find(item=>scoped(item.source,item.column_name));
        if(!row)throw new Error('Selected field missing from its declared page');
        fieldStatus.textContent=row.status==='released'
          ? window.AtlasFieldView.coverageHeadline(row.available,row.available+row.missing,'source records have a recorded value.')
          : 'Available and missing source-record counts were withheld or unavailable.';
      }
      page=index;render();
      get('load').hidden=true;
      get('results').hidden=false;
    } catch(error) {
      rows=[];body.replaceChildren();
      if(exactField)fieldStatus.textContent='Field availability could not be verified.';
      status.textContent='Unable to display field metadata. '+error.message;
      get('load').hidden=false;
    } finally {busy=false;get('load').disabled=false;}
  }
  get('load').addEventListener('click',()=>show(0));
  get('previous').addEventListener('click',()=>show(page-1));
  get('next').addEventListener('click',()=>show(page+1));
  filter.addEventListener('input',render);
  if(requestedSource||requestedField)show(0);
})(window,document);
