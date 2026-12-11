(function(window, document) {
  'use strict';
  const pages = {recipes:'Study walkthroughs', resources:'Resource relationships', definitions:'Registry field definitions',
    rstudio:'RStudio', terminal:'Terminal rebuild', preflight:'Preflight'};
  function guideUrl(base, page, params={}) {
    const query = new URLSearchParams(Object.entries(params).filter(([,value])=>value));
    return base+page+(query.size?'?'+query:'');
  }
  function refUrl(url) {
    try {const u=new URL(url);return u.protocol==='https:' ? u.href : '';} catch {return '';}
  }
  function render(ctx) {
    const {route,esc,target,title,reader}=ctx;
    const address=(page,params)=>guideUrl(reader.explorerPage+'#quickstart/quickstart-',page,params);
    const page=route.sub.replace(/^quickstart-/,'');
    const here=address(page,Object.fromEntries(route.p));
    const link=(url,label)=>'<a href="'+esc(url)+'">'+esc(label)+'</a>';
    const list=(items)=>'<ol>'+items.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ol>';
    const facts=(fields)=>'<dl class="answer-facts">'+fields.filter(([,v])=>v!==undefined&&v!==null&&v!=='').map(([k,v])=>'<div><dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd></div>').join('')+'</dl>';
    const back=route.p.get('from');
    title.textContent=pages[page]||pages.recipes;
    const nav=Object.entries(pages).map(([id,label])=>id===page?'<span aria-current="page">'+esc(label)+'</span>':link(address(id),label)).join('');
    document.getElementById('task-content').innerHTML='<nav class="topic-links" aria-label="Atlas guides">'+nav+'</nav>'+(reader.safeReturn(back)?link(back,'Back to selected item'):'');
    const guides=window.ATLAS_STUDY_GUIDES?.data||{};
    function stepLink(step) {
      if(step.field) return reader.fieldLink(step.source,step.field,here);
      if(step.pair) return address('resources',{pair:step.pair,from:here});
      if(step.view==='resource') return address('resources',{source:step.source,from:here});
      return reader.outputsPage+'?'+new URLSearchParams({view:step.view,source:step.source,from:here});
    }
    function searchForm(label,current,choices) {
      return '<form id="guide-filter" role="search"><label for="guide-query">'+esc(label)+'</label> <input type="search" id="guide-query" value="'+esc(current)+'"> <button>Search</button></form><p aria-live="polite">'+esc(choices)+'</p>';
    }
    function bindFilter(next) {
      document.getElementById('guide-filter').onsubmit=function(e) {
        e.preventDefault();window.location.href=address(next,{filter:document.getElementById('guide-query').value.trim(),from:back});
      };
    }
    if(page==='resources') {
      const {resources=[],pairs=[],measured=[],unassigned_sources=[]}=window.ATLAS_RESOURCES?.data||{};
      const selected=resources.find(r=>r.id===route.p.get('resource') || (route.source && (r.sources||[]).includes(route.source)));
      const pair=pairs.find(r=>r.id===route.p.get('pair'));
      if(pair) {
        const measurement=measured.find(r=>r.pair_id===pair.id);
        const reason=measurement?.status||'not_collected';
        title.textContent=pair.label;
        const measuredFacts=reason==='published'?facts([['Cardinality across matching people',measurement.cardinality],['Distinct people on the left',measurement.left_people],['Distinct people on the right',measurement.right_people],['People in both sources',measurement.matched_people]]):'';
        const explanation={
          published:'These aggregate counts describe the selected run and reviewed source pair. Check the index date and event interval separately.',
          requires_bridge:'The resources reside in separate databases. A reviewed bridge is required before measuring a person-level match.',
          not_collected:'This run has no released pair measurement. Match coverage and join cardinality remain unknown. Run the reviewed pair check inside the approved environment before estimating a linked cohort.'
        }[reason]||'A pair measurement could not be released. Review the stated limitation and the source-specific checks inside the approved environment.';
        target.innerHTML=facts([['Left resource',pair.left],['Right resource',pair.right],['Relationship evidence',pair.basis],['Scope',pair.scope],['Documented linkage',pair.route_status],['Measurement status',reason]])+'<p>'+esc(explanation)+'</p>'+measuredFacts+'<nav class="topic-links">'+link(address('resources',{resource:pair.left,from:here}),'Open left resource')+link(address('resources',{resource:pair.right,from:here}),'Open right resource')+'</nav>';
        return;
      }
      if(selected) {
        title.textContent=selected.label;
        const associated=pairs.filter(r=>r.left===selected.id||r.right===selected.id);
        const fields=selected.sources.map(source=>link(reader.outputsPage+'?'+new URLSearchParams({view:'fields',source,from:here}),source));
        target.innerHTML=facts([['Canonical resource',selected.id],['Domain',selected.domain],['One row represents',selected.row_grain],['Source role',selected.role],['Derivation',selected.derivation],['Time anchor',selected.time_anchor],['Basis',selected.evidence]])+
          '<h2>Mapped sources</h2>'+(fields.length?'<nav class="topic-links">'+fields.join('')+'</nav>':'<p>Source-field mapping is pending.</p>')+
          '<h2>Reviewed relationships</h2>'+(associated.length?'<ul>'+associated.map(r=>'<li>'+link(address('resources',{pair:r.id,from:here}),r.label)+'</li>').join('')+'</ul>':'<p>Pair-level linkage evidence is pending.</p>');
        return;
      }
      const q=route.p.get('filter')||route.source||'';
      const matches=resources.filter(r=>[r.id,r.label,r.domain,r.role,...r.sources].some(v=>String(v||'').toLocaleLowerCase().includes(q.toLocaleLowerCase())));
      const other=unassigned_sources.filter(r=>[r.source,r.role,r.reason].some(v=>v.toLocaleLowerCase().includes(q.toLocaleLowerCase())));
      const pending=other.length?'<h2>Sources awaiting canonical linkage</h2><ul>'+other.map(r=>'<li>'+link(reader.outputsPage+'?'+new URLSearchParams({view:'fields',source:r.source,from:here}),r.source)+' · '+esc(r.role)+'<p>'+esc(r.reason)+'</p></li>').join('')+'</ul>'+link('downloads/unassigned-sources.csv','Download unassigned source list'):'';
      target.innerHTML=searchForm('Find a resource by name, source, role or domain',q,matches.length+' of '+resources.length+' documented resources')+
        '<ul class="guide-directory">'+matches.map(r=>'<li>'+link(address('resources',{resource:r.id,from:here}),r.label)+' · '+esc(r.domain)+'</li>').join('')+'</ul><h2>Reviewed pairs</h2><ul>'+pairs.map(r=>'<li>'+link(address('resources',{pair:r.id,from:here}),r.label)+'</li>').join('')+'</ul><nav class="topic-links">'+link('downloads/resource-guide.csv','Download resource guide')+link('downloads/resource-pairs.csv','Download documented pairs')+'</nav>'+pending;
      bindFilter('resources');return;
    }
    if(page==='definitions') {
      const {index=[],sources=[]}=window.ATLAS_REGISTRY_REVIEW?.data||{};
      const identity=index.find(r=>r.table_name===route.source && r.source_column===route.field);
      if(identity) {
        const rows=window['ATLAS_REVIEW_PAGE_'+identity.page]?.data||[];
        const row=rows.find(r=>r.table_name===route.source&&r.source_column===route.field);
        if(!row) throw Error('Definition missing from selected review page');
        const ref=sources.find(s=>s.id===row.source_id);
        title.textContent=row.label;
        target.innerHTML='<p><code>'+esc(row.table_name)+'.'+esc(row.source_column)+'</code></p>'+facts([['Form phase',row.phase],['Definition review',row.definition_status],['Documented definition',row.definition],['Codes on the form',row.form_codes],['Unit on the form',row.form_unit],['Evidence for stored values',row.stored_evidence_status],['Review action',row.review_action],['Source',ref?.title],['Source revision',ref?.revision],['Source location',row.locator]])+
          '<nav class="topic-links">'+(refUrl(ref?.url)?link(refUrl(ref.url),'Open cited source'):'')+link(reader.fieldLink(row.table_name,row.source_column,here),'Open field outcome in this run')+'</nav>';
        return;
      }
      const q=route.p.get('filter')||route.field||route.source||'';
      const matches=index.filter(r=>[r.table_name,r.source_column,r.label,r.phase,r.topic].some(v=>String(v||'').toLocaleLowerCase().includes(q.toLocaleLowerCase())));
      target.innerHTML=searchForm('Find a registry field, label or form phase',q,matches.length+' of '+index.length+' reviewed fields')+
        '<ul class="guide-directory">'+matches.map(r=>'<li>'+link(address('definitions',{source:r.table_name,field:r.source_column,from:here}),r.label)+' · <code>'+esc(r.table_name)+'.'+esc(r.source_column)+'</code></li>').join('')+'</ul><nav class="topic-links">'+link('downloads/registry-definition-review.csv','Download field reviews')+link('downloads/registry-definition-sources.csv','Download citations')+'</nav>';
      bindFilter('definitions');return;
    }
    if(guides.operator?.[page]) {
      const guide=guides.operator[page];
      title.textContent=guide.title;target.innerHTML=list(guide.steps)+(guide.command?'<pre><code>'+esc(guide.command)+'</code></pre>':'')+link('OPERATING.txt','Open operating instructions');
      return;
    }
    if(page==='recipes'){
      const audience=route.p.get('audience');
      if(!['clinician','researcher'].includes(audience)) {
        target.innerHTML='<ul>'+['clinician','researcher'].filter(a=>guides[a]).map(a=>'<li>'+link(address('recipes',{audience:a}),guides[a].title)+'</li>').join('')+'</ul>';
        return;
      }
      const guide=guides[audience];
      if(guide) {
        title.textContent=guide.title;
        target.innerHTML='<p>'+esc(guide.intro)+'</p><ol class="guide-steps">'+guide.steps.map(step=>'<li><h2>'+esc(step.heading)+'</h2><p>'+esc(step.body)+'</p>'+link(stepLink(step),step.action)+'</li>').join('')+'</ol>';
        return;
      }
    }
    target.innerHTML='<p>This guide is unavailable in this configuration.</p>';
  }
  window.ATLAS_GUIDE_ROUTE={render};
})(window,document);

