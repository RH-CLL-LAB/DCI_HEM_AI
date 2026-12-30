// Fail closed if a page is opened with a missing index or an older, unscoped index.
const readReaderRoute = (() => {
  'use strict';
  const index = window.evidenceIndex;
  const d = index?.decision, page = document.body.dataset;
  const allowed={
    '':'',content:'',home:'',landscape:'',diseases:'',disease:'d topic',matrix:'source',oversight:'disease domain owner resolution status start',downloads:'',
    source:'source',field:'source field',missing:'source field',check:'id',links:'pair',
    studies:'study done step',help:'page',practice:'task',
    test:'code owners source field metric decision',
    find:'kind source start',sources:'domain status start',resources:'id domain start',
    checks:'layer source module state screen start',time:'source start',
    review:'queue source status decision kind start',tests:'source field metric local start',
    reference:'full system start'
  };
  const rules={
    allow:k=>Object.hasOwn(allowed,k),
    search:k=>allowed[k].includes('start'),
    accept(view,k,v,fragment){
      if(!index||!d||!fragment||!k||!allowed[view].split(' ').includes(k))return;
      if(k==='source')return index?.sources?.includes(v)?v:null;
      if(k==='owners'){
        const [stamp,code,owners]=JSON.parse(v);
        if(stamp!==d?.decision_sha256||typeof code!=='string'||!Array.isArray(owners)||
           !owners.every(row=>Array.isArray(row)&&row.length===3&&index.sources.includes(row[0])&&
             typeof row[1]==='string'&&index.testMetrics.includes(row[2])))return;
        return v;
      }
      if(k==='decision'&&view==='test')return v===d?.decision_sha256?v:null;
      if(k==='metric')return ['','year','scope','frequency'].includes(v)?v:null;
      if(k==='page')return ['manual','onboarding'].includes(v)?v:null;
      if(k==='full')return v==='1'?v:null;
      if(k==='done')return /^[01]+$/.test(v)?v:null;
      if(['start','task','step'].includes(k))return /^\d{1,9}$/.test(v)?v:null;
      // Product-specific identifiers are resolved against the loaded part before rendering.
      if(v&&v.length<=512&&!/[\x00-\x1f?#&=]/.test(v))return v;
    }
  };
  let first=window.ReaderRoutes.scrub(rules);
  if(!first)return null;
  if (!d || d.version !== 1 || !['held','review_only','unresolved','approved'].includes(d.state)
      || page.state !== d.state || page.decision !== JSON.stringify(d) || !/^[0-9a-f]{64}$/.test(d.decision_sha256)
      || d.review_only !== (d.state !== 'approved') || d.disclosure_hold !== (d.state === 'held')
      || d.review_only !== Boolean(document.getElementById('review-hold'))
      || JSON.stringify([d.run,d.build,d.revision]) !== JSON.stringify(index.identity)
      || !Array.isArray(index.testMetrics) || !Array.isArray(index.testClasses)
      || !Array.isArray(index.identity) || index.identity.length !== 3
      || index.identity[2] !== index.profile?.revision) {
    const root = document.querySelector('main');
    root.textContent = 'This reader needs its matching index. Open a complete, verified local build.';
    root.dataset.ready = 'error';
    throw new Error('Incompatible reader index');
  }
  if (d.review_only) {
    for (const type of ['copy','cut','dragstart']) {
      document.addEventListener(type, ev=>{ev.preventDefault();ev.stopImmediatePropagation()},true);
    }
    document.addEventListener('keydown',ev=>{
      if((ev.ctrlKey||ev.metaKey)&&['p','s'].includes(ev.key.toLowerCase()))ev.preventDefault();
    },true);
  }
  Object.freeze(d);
  return ()=>{
    const route=first?.target===location.href?first:window.ReaderRoutes.scrub(rules);
    first=null;
    if(!route)return null;
    const [key,raw]=location.hash.slice(1).split('?'),params=new URLSearchParams(raw);
    if(route.transient!==null)params.set('q',route.transient);
    return [key,params];
  };
})();
