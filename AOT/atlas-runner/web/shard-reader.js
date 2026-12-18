/* Bounded reader for local script-based catalogues. The caller supplies its row policy. */
(function (window) {
  'use strict';
  window.createAtlasShardReader = function createAtlasShardReader(document, adapter) {
  const MAX_BYTES=262144,MAX_ROWS=250,CACHE_BYTES=1048576;
  const cache=new Map(); let cacheBytes=0,activeTable=null,pending=null,scanEpoch=0;
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  const id=value=>typeof value==='string' && /^[A-Za-z0-9_-]+$/.test(value);
  const utf8=value=>new TextEncoder().encode(value).length;
  function catalogue() {
    const directory=adapter.directory();
    const c=directory || adapter.catalogue();
    if (!c || c.schema_version!==(directory?2:1)) throw new Error('Unsupported or missing catalogue version');
    if (!id(c.build_id) || !Array.isArray(c.tables)) throw new Error('Invalid catalogue build');
    const ids=new Set();
    for(const table of c.tables){
      if(!table || !id(table.id) || ids.has(table.id) || typeof table.title!=='string' || (c.schema_version===1&&(!Array.isArray(table.columns)||!Array.isArray(table.shards))))throw new Error('Invalid catalogue table schema or identity');
      ids.add(table.id);
    }
    return c;
  }
  function tableFor(tableId) {
    const c=catalogue(),t=c.tables.find(t=>t.id===tableId);
    if (!t || !id(t.id) || !Array.isArray(t.columns) || !Array.isArray(t.shards)) throw new Error('Unknown table or incompatible schema');
    const keys=new Set();
    if(['available','limited'].includes(t.status))for(const column of t.columns){if(!column || typeof column.key!=='string' || !column.key || ['__proto__','constructor','prototype'].includes(column.key) || keys.has(column.key) || !['string','number','boolean'].includes(column.type))throw new Error('Incompatible column schema type');keys.add(column.key);}
    const shards=new Set(),identities=new Set();
    for(const shard of t.shards){
      if(!shard || !id(shard.id) || shards.has(shard.id))throw new Error('Invalid or duplicate shard identity');
      if(typeof shard.src!=='string' || !/^output-shards\/[A-Za-z0-9_-]+\.js$/.test(shard.src))throw new Error('Invalid shard path');
      if(!Number.isInteger(shard.rows) || shard.rows<0 || shard.rows>MAX_ROWS || !Number.isInteger(shard.bytes) || shard.bytes<2 || shard.bytes>MAX_BYTES)throw new Error('Shard row or byte descriptor exceeds limit');
      if(own(shard,'asset_bytes')&&(!Number.isInteger(shard.asset_bytes)||shard.asset_bytes<shard.bytes||shard.asset_bytes>MAX_BYTES))throw new Error('Shard asset byte descriptor exceeds limit');
      if(own(shard,'fields')&&(!Array.isArray(shard.fields)||shard.fields.length!==shard.rows||shard.fields.some(pair=>!Array.isArray(pair)||pair.length!==2||pair.some(v=>typeof v!=='string'))))throw new Error('Invalid exact field locator');
      if(adapter.uniqueLocators(t.id)&&Array.isArray(shard.fields))for(const pair of shard.fields){const key=JSON.stringify(pair);if(identities.has(key))throw new Error('Duplicate field locator identity');identities.add(key);}
      shards.add(shard.id);
    }
    return {c,t};
  }
  function settle(error,rows,bytes) {
    const request=pending;if(!request)return;
    pending=null;clearTimeout(request.timer);request.script.remove();
    if(error) request.reject(error);
    else {
      while(cacheBytes+bytes>CACHE_BYTES && cache.size){const first=cache.keys().next().value;cacheBytes-=cache.get(first).bytes;cache.delete(first);}
      for(const row of rows)Object.freeze(row);Object.freeze(rows);
      cache.set(request.key,{rows,bytes,schema:request.schema,context:request.context});cacheBytes+=bytes;request.resolve(rows);
    }
  }
  function cancel() {scanEpoch++;settle(new Error('Search incomplete: read cancelled'));}
  function selectTable(tableId) {if(activeTable!==tableId){cancel();activeTable=tableId;}}
  function loadShard(tableId,shardId) {
    try {
      const {c,t}=tableFor(tableId);selectTable(tableId);
      if(!['available','limited'].includes(t.status)) throw new Error('Table rows unavailable');
      const s=t.shards.find(s=>s.id===shardId);
      if(!s || !id(s.id)) throw new Error('Unknown shard identity');
      const key=c.build_id+':'+tableId+':'+shardId,context=adapter.validationContext(tableId,c);
      if(cache.has(key)){const item=cache.get(key);cache.delete(key);if(!adapter.sameContext(item.context,context)){cacheBytes-=item.bytes;throw new Error('Cached privacy context changed; reload the complete site');}if(item.schema===JSON.stringify(t)){cache.set(key,item);return Promise.resolve(item.rows);}cacheBytes-=item.bytes;}
      if(pending){if(pending.key===key)return pending.promise;throw new Error('A table shard read is already active');}
      const script=document.createElement('script');script.src=s.src;script.async=true;
      const request={key,c,t,s,script,buildId:c.build_id,schema:JSON.stringify(t),minimum:c.minimum_cell_count,context};request.promise=new Promise((resolve,reject)=>{request.resolve=resolve;request.reject=reject;});pending=request;
      script.onerror=()=>{if(pending===request)settle(new Error('Shard failed to load'));};
      script.onload=()=>{if(pending===request)settle(new Error('Shard registration missing'));};
      request.timer=setTimeout(()=>{if(pending===request)settle(new Error('Shard load timeout; retry available'));},15000);
      document.head.appendChild(script);return request.promise;
    } catch(error){return Promise.reject(error);}
  }
  function register(data) {
    const r=pending;
    // Correlate the actual executing script, so late timeout/cancel responses cannot poison a retry.
    if(!r || document.currentScript!==r.script)return;
    try {
      if(!data || data.schema_version!==1 || data.build_id!==r.buildId || catalogue().build_id!==r.buildId || data.table_id!==r.t.id || data.shard_id!==r.s.id)throw new Error('Shard version/build/table identity mismatch');
      if(JSON.stringify(tableFor(r.t.id).t)!==r.schema||catalogue().minimum_cell_count!==r.minimum||!adapter.sameContext(r.context,adapter.validationContext(r.t.id,catalogue())))throw new Error('Table schema or privacy policy changed during load');
      if(typeof data.rows_json!=='string' || data.rows_json.length>MAX_BYTES || utf8(data.rows_json)!==r.s.bytes)throw new Error('Shard byte mismatch or limit exceeded');
      const rows=parseRows(data.rows_json);
      if(!Array.isArray(rows) || rows.length!==r.s.rows || rows.length>MAX_ROWS)throw new Error('Shard row count mismatch or limit exceeded');
      const keys=new Set(r.t.columns.map(c=>c.key));
      const identities=new Set();
      for(const [rowIndex,row] of rows.entries()) {
        if(!row || typeof row!=='object' || Array.isArray(row) || Object.keys(row).some(k=>!keys.has(k)))throw new Error('Shard contains unreviewed schema columns');
        for(const column of r.t.columns) {
          if(!own(row,column.key)) {
            if(adapter.optionalColumn(r.t.id,row,column.key))continue;
            throw new Error('Shard missing schema column');
          }
          const value=row[column.key];if(value===null)continue;
          if(typeof value==='object' || !['string','number','boolean'].includes(typeof value))throw new Error('Invalid row value');
          if(column.type==='number' && (typeof value!=='number' || !Number.isFinite(value)))throw new Error('Invalid numeric schema value');
          if(column.type==='boolean' && typeof value!=='boolean')throw new Error('Invalid boolean schema value');
          if(column.type==='string' && typeof value!=='string')throw new Error('Invalid string schema value');
        }
        adapter.validateRow(r,row,rowIndex,identities);
      }
      settle(null,rows,r.s.bytes);
    }catch(error){settle(error);}
  }
  let descriptorRequest=null;
  function parseRows(text) {
    const tokens=text.match(/"(?:\\.|[^"\\])*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null|[{}\[\],:]/g)||[];
    let pos=0;
    function value(depth){
      if(depth>128)throw new Error('JSON depth limit');
      const token=tokens[pos++];
      if(token==='{'||token==='['){const object=token==='{',end=object?'}':']',keys=new Set();if(tokens[pos]===end){pos++;return;}
        for(;;){if(object){const key=JSON.parse(tokens[pos++]);if(typeof key!=='string'||['__proto__','constructor','prototype'].includes(key)||keys.has(key)||tokens[pos++]!==':')throw new Error('Unsafe or duplicate JSON key');keys.add(key);}value(depth+1);if(tokens[pos]===end){pos++;break;}if(tokens[pos++]!==',')throw new Error('Invalid JSON separator');}
      }else if(token===undefined)throw new Error('Invalid JSON value');
    }
    value(0);if(pos!==tokens.length)throw new Error('Invalid JSON suffix');return JSON.parse(text);
  }
  function ensureDescriptor(tableId){
    const c=catalogue(),t=c.tables.find(t=>t.id===tableId);
    if(!t)return Promise.reject(new Error('Unknown table'));
    if(Array.isArray(t.columns)&&Array.isArray(t.shards))return Promise.resolve(t);
    if(typeof t.descriptor!=='string'||!/^table-descriptors\/[A-Za-z0-9_-]+\.js$/.test(t.descriptor))return Promise.reject(new Error('Invalid descriptor path'));
    if(descriptorRequest){if(descriptorRequest.table===t)return descriptorRequest.promise;return descriptorRequest.promise.catch(()=>{}).then(()=>ensureDescriptor(tableId));}
    const script=document.createElement('script');script.src=t.descriptor;
    const r={table:t,identity:t.id,snapshot:JSON.stringify(t),build:c.build_id,script};r.promise=new Promise((resolve,reject)=>{r.resolve=resolve;r.reject=reject;});descriptorRequest=r;
    r.finish=(error)=>{if(descriptorRequest!==r)return;descriptorRequest=null;clearTimeout(r.timer);script.remove();error?r.reject(error):r.resolve(t);};
    script.onerror=()=>r.finish(new Error('Table descriptor failed; retry available'));script.onload=()=>r.finish(new Error('Descriptor registration missing'));r.timer=setTimeout(()=>r.finish(new Error('Descriptor timeout; retry available')),15000);document.head.appendChild(script);return r.promise;
  }
  function registerDescriptor(data){
    const r=descriptorRequest;if(!r||document.currentScript!==r.script)return;
    try{
      if(!data||data.schema_version!==1||data.build_id!==r.build||catalogue().build_id!==r.build||!data.table||data.table.id!==r.identity||JSON.stringify(r.table)!==r.snapshot||utf8(JSON.stringify(data))>MAX_BYTES)throw new Error('Descriptor identity or byte mismatch');
      const candidate=data.table;if(!Array.isArray(candidate.columns)||!Array.isArray(candidate.shards)||Object.keys(candidate).some(k=>['__proto__','constructor','prototype'].includes(k)))throw new Error('Invalid descriptor schema');
      const before={...r.table};Object.assign(r.table,candidate);
      try{tableFor(r.table.id);}catch(e){Object.keys(r.table).forEach(k=>delete r.table[k]);Object.assign(r.table,before);throw e;}
      r.finish();
    }catch(error){r.finish(error);}
  }

  function beginScan(tableId) {
    selectTable(tableId); cancel();
    const epoch=scanEpoch;
    return {
      current:()=>epoch===scanEpoch && activeTable===tableId,
      cancel:()=>{if(epoch===scanEpoch)cancel();}
    };
  }
  return {catalogue,tableFor,ensureDescriptor,registerDescriptor,register,loadShard,cancel,beginScan,
    get cacheBytes(){return cacheBytes;}, maxBytes:MAX_BYTES};
  };
})(window);
