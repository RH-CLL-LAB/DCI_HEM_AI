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
    uniqueLocators:()=>false, optionalColumn:()=>false,
    validateRow(request,row) {
      if(request.t.id!=='fields' || !row.source || !row.column_name || !row.storage_type)
        throw new Error('Field identity is incomplete');
      if(row.status==='withheld_or_unavailable' && row.available===null && row.missing===null)return;
      if(row.status==='released' && allowedCount(row.available) && allowedCount(row.missing) &&
         row.available+row.missing>=minimum)return;
      throw new Error('Field count or release status is invalid');
    }
  });
  window.ATLAS_OUTPUTS=reader;
  const get=id=>document.getElementById(id);
  const status=get('status'), body=get('fields'), filter=get('field-filter');
  let page=0, table, rows=[], busy=false;
  function render() {
    body.replaceChildren();
    const query=filter.value.trim().toLowerCase();
    const matching=rows.filter(row=>[row.source,row.column_name,row.storage_type].some(v=>v.toLowerCase().includes(query)));
    for(const row of matching) {
      const tr=document.createElement('tr');
      for(const value of [row.source,row.column_name,row.storage_type,row.available,row.missing]) {
        const cell=document.createElement('td');
        cell.textContent=value===null?'Withheld or unavailable':String(value);
        tr.appendChild(cell);
      }
      body.appendChild(tr);
    }
    status.textContent='Page '+(page+1)+' of '+table.shards.length+' · '+matching.length+' matching fields';
    get('previous').disabled=page===0;
    get('next').disabled=page+1===table.shards.length;
  }
  async function show(index) {
    if(busy)return;
    busy=true;
    get('load').disabled=true;
    get('results').hidden=true;
    status.textContent='Loading field metadata…';
    try {
      table=await reader.ensureDescriptor('fields');
      const shard=table.shards[index];
      if(!shard)throw new Error('Requested page is unavailable');
      rows=await reader.loadShard(table.id,shard.id);
      page=index;render();
      get('load').hidden=true;
      get('results').hidden=false;
    } catch(error) {
      rows=[];body.replaceChildren();
      status.textContent='Unable to display field metadata. '+error.message;
      get('load').hidden=false;
    } finally {busy=false;get('load').disabled=false;}
  }
  get('load').addEventListener('click',()=>show(0));
  get('previous').addEventListener('click',()=>show(page-1));
  get('next').addEventListener('click',()=>show(page+1));
  filter.addEventListener('input',render);
})(window,document);
