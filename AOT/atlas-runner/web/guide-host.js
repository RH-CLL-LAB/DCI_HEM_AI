/* Bind the guide renderer to this site's screened reference scripts and field directory. */
(function(window,document) {
  'use strict';
  const build=window.ATLAS_DIRECTORY.build_id;
  const element=id=>document.getElementById(id);
  const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const reader={
    explorerPage:'guides.html',outputsPage:'index.html',
    safeReturn:url=>typeof url==='string' && /^(?:guides|index)\.html(?:[?#][^\s\\]*)?$/.test(url),
    fieldLink:(source,field,from)=>'index.html?'+new URLSearchParams({source,field,from})
  };
  const pending=new Map();
  function loadReview(page) {
    if(!Number.isSafeInteger(page) || page<1)throw Error('Invalid review page');
    const key='ATLAS_REVIEW_PAGE_'+page;
    if(window[key]?.build_id===build)return Promise.resolve();
    if(pending.has(page))return pending.get(page);
    const request=new Promise((resolve,reject)=>{
      const script=document.createElement('script');
      script.src='reader-review-'+page+'.js';
      script.onload=()=>window[key]?.build_id===build?resolve():reject(Error('Definition build mismatch'));
      script.onerror=()=>reject(Error('Definition page unavailable'));
      document.head.appendChild(script);
    }).finally(()=>pending.delete(page));
    pending.set(page,request);return request;
  }
  let version=0;
  async function render() {
    const requested=++version;
    const [path,query]=window.location.hash.slice(1).split('?');
    const sub=path?.match(/^quickstart\/quickstart-(resources|definitions|recipes|rstudio|terminal|preflight)$/)?.[1]||'resources';
    const p=new URLSearchParams(query),source=p.get('source')||'',field=p.get('field')||'';
    const title=element('route-title'),target=element('route-content');
    try {
      for(const bundle of [window.ATLAS_RESOURCES,window.ATLAS_STUDY_GUIDES,window.ATLAS_REGISTRY_REVIEW]) {
        if(bundle?.build_id!==build)throw Error('Guide build mismatch');
      }
      if(sub==='definitions' && source && field) {
        const row=window.ATLAS_REGISTRY_REVIEW.data.index.find(r=>r.table_name===source && r.source_column===field);
        if(row)await loadReview(row.page);
      }
      if(requested!==version)return;
      window.ATLAS_GUIDE_ROUTE.render({route:{sub:'quickstart-'+sub,p,source,field},reader,title,target,esc:escape});
    }catch(error) {
      if(requested!==version)return;
      title.textContent='Guide unavailable';target.textContent=error.message;
    }
  }
  window.addEventListener('hashchange',render);
  render();
})(window,document);
