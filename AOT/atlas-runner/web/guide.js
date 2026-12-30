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
    let here=address(page,Object.fromEntries(route.p));
    const link=(url,label)=>'<a href="'+esc(url)+'">'+esc(label)+'</a>';
    const list=(items)=>'<ol>'+items.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ol>';
    const facts=(fields)=>'<dl class="answer-facts">'+fields.filter(([,v])=>v!==undefined&&v!==null&&v!=='').map(([k,v])=>'<div><dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd></div>').join('')+'</dl>';
    const back=route.p.get('from');
    title.textContent=pages[page]||pages.recipes;
    const guides=window.ATLAS_STUDY_GUIDES?.data||{};
    const nav=ids=>ids.map(id=>id===page?'<span aria-current="page">'+esc(pages[id])+'</span>':link(address(id),pages[id])).join('');
    const tools=['rstudio','terminal','preflight'];
    const technical='<details class="guide-technical"'+(tools.includes(page)?' open':'')+'><summary>Technical instructions</summary><nav class="topic-links">'+nav(tools)+'</nav></details>';
    document.getElementById('task-content').innerHTML=(!ctx.directory&&reader.safeReturn(back)?link(back,'Back to selected item'):'')+
      '<nav class="topic-links" aria-label="Atlas guides">'+nav(['recipes','resources','definitions'])+'</nav>'+technical;
    function stepLink(step) {
      if(step.view==='requirements')return '#required-pairs';
      if(step.field) return reader.fieldLink(step.source,step.field,here);
      if(step.pair) return address('resources',{pair:step.pair,from:here});
      if(step.view==='resource') return address('resources',{source:step.source,from:here});
      return reader.outputsPage+'?'+new URLSearchParams({view:step.view,source:step.source,from:here});
    }
    function requirements(rows) {
      if(!rows?.length)return '';
      const {resources=[],pairs=[],measured=[]}=window.ATLAS_RESOURCES?.data||{};
      const side=id=>{
        const item=resources.find(r=>r.id===id);
        return item?link(address('resources',{resource:id,from:here}),item.label):esc(id);
      };
      return '<section id="required-pairs" tabindex="-1"><h2>Linkage evidence for this study</h2>'+
        '<p>Ticks record your review only. They do not change the evidence below. Unknown overlap does not mean zero matches.</p>'+
        '<ul class="requirement-list">'+rows.map(row=>{
          const pair=pairs.find(r=>r.left===row.left&&r.right===row.right || r.left===row.right&&r.right===row.left);
          const measurement=pair&&measured.find(m=>m.pair_id===pair.id);
          const key=pair?.route_status==='reviewed_same_database'?'Shared person key documented.':
            pair?.route_status==='requires_bridge'?'Validated bridge required.':'Person link unverified.';
          const result=measurement?.status==='published'?
            'People in both sources: '+esc(measurement.matched_people)+'. Cardinality: '+esc(measurement.cardinality)+'.':
            (measurement?.status==='withheld_privacy'?'Measurement withheld. ':'')+'Overlap and repeat counts unknown.';
          return '<li><h3>'+side(row.left)+' ↔ '+side(row.right)+'</h3><p><strong>'+key+'</strong> '+result+'</p>'+
            '<p><b>Dates</b> · '+esc(row.dates)+'</p><p><b>Repeated events</b> · '+esc(row.repeat)+'</p>'+
            '<p><b>Check</b> · '+esc(row.check)+'</p>'+(pair?link(address('resources',{pair:pair.id,from:here}),'Review pair evidence'):'')+'</li>';
        }).join('')+'</ul></section>';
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
        const reason=measurement?.status||(pair.route_status==='reviewed_same_database'?'not_collected':pair.route_status);
        title.textContent=pair.label;
        const label=id=>resources.find(resource=>resource.id===id)?.label||id;
        const left=label(pair.left),right=label(pair.right);
        const keyStatus={
          reviewed_same_database:'Shared person key documented.',
          requires_bridge:'These resources require a validated link between databases.',
          needs_review:'The person key still needs review.'
        }[pair.route_status]||'Check the documented basis for this relationship.';
        const result={
          published:'This run measured distinct people and repeated records for the two sources.',
          not_collected:'This run did not measure how many people matched or how often records repeated.',
          requires_bridge:'Match coverage is unknown until the bridge is validated and the pair is measured.',
          withheld_privacy:'The measurement was withheld to protect small groups.',
          empty_source:'At least one source had no eligible people.'
        }[reason]||'This run has no releasable pair measurement. Review the collection status before estimating a linked cohort.';
        const measuredFacts=reason==='published'?facts([['Cardinality across matching people',measurement.cardinality],['Distinct people in '+left,measurement.left_people],['Distinct people in '+right,measurement.right_people],['People in both sources',measurement.matched_people]]):'';
        target.innerHTML='<p><strong>'+esc(keyStatus)+'</strong> '+esc(result)+'</p>'+measuredFacts+
          facts([['Relationship evidence',pair.basis],['Scope',pair.scope]])+
          '<nav class="topic-links" aria-label="Resources in this pair">'+link(address('resources',{resource:pair.left,from:here}),left)+link(address('resources',{resource:pair.right,from:here}),right)+'</nav>'+
          '<details><summary>Technical status</summary>'+facts([['Documented linkage',pair.route_status],['Measurement status',reason]])+'</details>';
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
      const matchesQuery=window.createAtlasFieldMatcher(q);
      const lookup=window.atlasReviewedFields(window.ATLAS_REGISTRY_REVIEW.data,ctx.directory?.reader_display?.sources);
      const matches=index.filter(r=>matchesQuery(lookup(r.table_name,r.source_column).terms));
      target.innerHTML=searchForm('Find a registry field, definition, synonym or form phase',q,matches.length+' of '+index.length+' reviewed fields')+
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
      const audiences=['clinician','researcher','checklist'];
      if(!audiences.includes(audience)) {
        target.innerHTML='<ul>'+audiences.filter(a=>guides[a]).map(a=>'<li>'+link(address('recipes',{audience:a}),guides[a].title)+'</li>').join('')+'</ul>';
        return;
      }
      const guide=guides[audience];
      if(guide) {
        title.textContent=guide.title;
        const checklist=audience==='checklist';
        target.innerHTML='<p>'+esc(guide.intro)+'</p><ol class="guide-steps">'+guide.steps.map(step=>{
          const heading=checklist?'<label><input type="checkbox"> '+esc(step.heading)+'</label>':esc(step.heading);
          return '<li><h2>'+heading+'</h2><p>'+esc(step.body)+'</p>'+link(stepLink(step),step.action)+'</li>';
        }).join('')+'</ol>';
        if(checklist) {
          target.insertAdjacentHTML('beforeend','<p role="status" id="check-progress"></p>');
          const boxes=Array.from(target.querySelectorAll('input[type=checkbox]'));
          const update=()=>{
            const checked=boxes.map(box=>box.checked?'1':'0').join('');
            route.p.set('checks',checked);
            here=address('recipes',Object.fromEntries(route.p));
            window.history.replaceState(null,'',here);
            target.querySelectorAll('.guide-steps a').forEach((a,i)=>{
              a.href=stepLink(guide.steps[i]);
            });
            const anchor=target.querySelector('a[href="#required-pairs"]');
            if(anchor)anchor.onclick=e=>{
              e.preventDefault();
              const section=document.getElementById('required-pairs');
              section.scrollIntoView();
              section.focus({preventScroll:true});
            };
            const old=document.getElementById('required-pairs');
            if(old)old.remove();
            target.insertAdjacentHTML('beforeend',requirements(guide.requirements));
            const pending=boxes.filter(box=>!box.checked).length;
            const progress=document.getElementById('check-progress');
            if(pending===0)progress.textContent='All items marked for this review. Evidence gaps remain independent of your ticks. Confirm the study definition with your data manager.';
            else if(pending===1)progress.textContent='One requirement still needs evidence. Review it before estimating the cohort.';
            else progress.textContent=pending+' requirements still need evidence. Review them before estimating the cohort.';
          };
          boxes.forEach((box,i)=>{
            box.checked=route.p.get('checks')?.[i]==='1';
            box.onchange=update;
          });
          update();
        }else if(guides.checklist)target.innerHTML+='<p>'+link(address('recipes',{audience:'checklist',from:here}),guides.checklist.title)+'</p>';
        return;
      }
    }
    target.innerHTML='<p>This guide is unavailable in this configuration.</p>';
  }
  window.ATLAS_GUIDE_ROUTE={render};
})(window,document);

