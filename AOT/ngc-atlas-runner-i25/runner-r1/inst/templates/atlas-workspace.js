/* Local research desk. Topic descriptions are questions, never patient or field mappings.
   Input is limited to the public indexes emitted with this build. No external dependencies. */
(function(window, document){
  'use strict';
  const root=document.getElementById('workspace'), entry=window.DALYCARE_ENTRY;
  if(!root || !entry || entry.schema_version!==1 || !entry.build_id || location.hash) return;
  const dir=window.DALYCARE_DIRECTORY, idx=window.DALYCARE_SEARCH;
  const metadata='metadata/index.html';
  const compatible=()=>dir?.schema_version===2 && idx?.schema_version===1 &&
    dir.build_id===entry.build_id && idx.build_id===entry.build_id &&
    dir.run_id===entry.run_id && dir.synthetic_validation===entry.synthetic_validation &&
    Array.isArray(dir.sources) && Array.isArray(dir.tables) && Array.isArray(idx.sources) &&
    Array.isArray(idx.fields) && idx.fields.every(r=>Array.isArray(r) && typeof idx.sources[r[0]]==='string' && typeof r[1]==='string');
  const esc=s=>String(s??'').replace(/[<>&"']/g,x=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[x]));
  const fold=s=>String(s).toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replace(/ø/g,'o').replace(/æ/g,'ae').trim();
  const diseases={
    cll:{title:'CLL',source:'RKKP_CLL',match:/\bcll\b|chronic lymphocytic|kronisk lymfatisk/,route:'reg-cll'},
    renal:{title:'Myeloma',source:'RKKP_DaMyDa',match:/myelom|damyda|\bmm\b/,route:'reg-damyda'},
    lyfo:{title:'Lymphoma',source:'RKKP_LYFO',match:/lymphoma|lymfom|lyfo/,route:'reg-lyfo'}
  };
  const kidney=/creatin|kreatin|kidney|nyre|renal|egfr/,specimen=/specimen|sample|prove|unit|enhed|materiale/,
    therapy=/treatment|therap|behandl|kemoterap|administration|\bdos(?:e|is)\b|cycle|cyklus|\bkur(?:en)?\b|seponering|\b(?:first|second|third|forste|anden|tredje|\d{1,2}(?:st|nd|rd|th|\.)?)[ -]+(?:line|lin[ji]e)\b/,
    infection=/infection|infektion|sepsis/,admission=/admission|admitted|indlag|indlaeg|hospitali[sz]|discharge|udskriv/,
    years=/\byears?\b|\bar\b|coverage|daekning|calendar|\b(?:19|20)\d\d\b/,
    diagnosis=/diagnos|diagnosetid/,stage=/stage|stadi|binet/,response=/respon|remission|refrakt/,
    overlap=/overlap|linkage|linkable|\bjoin\b|shared (?:people|patients)|in both|faelles patienter|begge kilder|same (?:people|patients)/;
  // Each guide names the unresolved definition, the possible catalogue terms and a reviewer.
  const concepts={
    diagnosis:['Diagnosis date',diagnosis,'Which date marks diagnosis? Separate diagnosis, registration and specimen dates. Verify the event and time precision with the registrar.',/diagnos|diagnosetid/],
    stage:['Stage',stage,'Which staging system and version were used? Ask the registrar when the assessment was made relative to the index event.',stage],
    response:['Response',response,'What qualifies as a response? Ask the clinical lead to verify the criteria, assessment date and how missing assessments are handled.',response],
    treatment:['Treatment',therapy,'Which event starts treatment? Ask the treatment team to distinguish a plan, order or prescription from an actual administration and verify its date.',/behandl|^beh_|kemoter|treatment|therap|administr/],
    feasibility:['Response by stage',/response by stage|stage and response|respons.*stadi/,'Stage and response need distinct, verified definitions. Check treatment and response dates separately with the registry lead.',/binet|stadi|stage|respon/],
    molecular:['Molecular data',/molecul|molekyl|fish|tp53|ighv/,'Which assay, specimen and result definition apply? The laboratory must distinguish untested from a negative finding.',/fish|tp53|ighv|mutat|karyot/],
    coverage:['Year coverage',years,'Which years are represented and which date supplies the year? The source owner must confirm event meaning and reporting gaps. An empty year is not evidence of no events.',/date|dato|time|tid/],
    compare:['Kidney function · Creatinine',kidney,'Are the registry field and the laboratory result comparable? Verify analyte, specimen, stored unit and date with the laboratory. A code definition alone cannot establish equivalence.',kidney],
    units:['Specimen & units',specimen,'Which material, unit and method were recorded? Ask the laboratory for the stored unit, conversion rule and changes over time before pooling results.',/unit|enhed|specimen|sample|material|prove|kreatin|creatin/],
    population:['Eligibility',/eligib|population|cohort|inklus|registry|register|lyfo/,'Who enters the register? Ask the registrar to verify inclusion dates, repeat entries and the person denominator. A source row is not a unique person.',/diagnos|inklusion|subtype|registr/],
    timing:['Treatment timing',therapy,'For a baseline example only, identify samples before first actual administration. Ask the clinical lead to define the window, repeat rule, same-day ties and dose cancellations.',/sampling|sample|prove|administr|behandl|dato|date/],
    cytogenetics:['Cytogenetics',/cytogen|fish|karyot|kromos/,'Which panel, time point and abnormality definition apply? The laboratory must verify the assay and missing-test rules.',/cytogen|fish|karyot|kromos/],
    pathology:['Pathology',/patholog|patolog|biops|histolog/,'Which biopsy and report establish the diagnosis? Confirm specimen, site, coding version and report delay with pathology.',/patolog|patholog|biops|histolog/],
    infection:['Infections',infection,'Which events qualify as infections? Ask the clinical lead to distinguish diagnoses, microbiology results and antimicrobial use and define a repeat episode.',infection],
    admissions:['Admissions',admission,'Which encounter defines entry and discharge? Ask the hospital data manager how transfers, open contacts and readmissions are recorded.',admission]
  };
  const menus={cll:['diagnosis','stage','response','treatment','feasibility','molecular','coverage'],
    renal:['compare','units','timing','population','response','stage','cytogenetics','coverage'],
    lyfo:['population','pathology','treatment','infection','timing','admissions','coverage']};
  function guide(d,t){
    if(d==='cll' && t==='feasibility')return [concepts[t][0],concepts[t][1],studyStop(d),concepts[t][3]];
    if(t==='timing'&&studyOrder(d,current?.query)?.separate)return ['Treatment timing',therapy,
      'Identify the intended milestone and confirm its date, event order and time window independently.',concepts.timing[3]];
    if(d==='lyfo' && t==='timing')return ['Infection after treatment',infection,'Verify actual administration, first qualifying infection and follow-up. Ask the clinical lead for the post-treatment window and handling of prior infections.',/infect|infekt|treatment|dato|date|^beh_/];
    if(d==='lyfo' && t==='population')return ['Registry · LYFO',...concepts.population.slice(1)];
    return concepts[t];
  }
  const studies={
    cll:{title:'Response by stage',steps:['diagnosis','stage','treatment','response','feasibility'],
      stop:'Stage and response need separate, verified definitions. Verify treatment and assessment dates independently.',
      owner:'CLL registrar and clinical lead',next:'Identify the stage system and assessment date, the response definition and its assessment window.'},
    renal:{title:'Kidney function before treatment',steps:['population','compare','units','timing'],
      stop:'A registry value and a test definition do not establish the same specimen, stored unit or baseline window.',
      owner:'Laboratory lead and treatment data manager',next:'Confirm the specimen and recorded unit, then anchor the repeat-sample rule to actual first administration.'},
    lyfo:{title:'Infections after treatment',steps:['population','treatment','infection','admissions','timing'],
      stop:'Separate counts cannot establish a linked treatment episode, incident infection or time at risk.',
      owner:'LYFO registrar, infection lead and linkage custodian',next:'Verify actual administration, infection definition, date ordering, episode deduplication and permitted linkage.'}
  };
  // Domain routes are the same routes accepted by the standalone clinical explorer.
  const domains=[
    ['Measurements',/measure|maling|laborat|blodprov|\blabs?\b|npu|creatin|kreatin|kidney/,'laboratory/lab-npu','Check definitions separately from observed summaries, result fields and units.'],
    ['Admissions & contacts',admission,'clinical/clinical-admissions','Define admission, discharge, transfers and the time at risk independently.'],
    ['Treatment, prescriptions & medicines',/treatment|therapy|medicin|medication|drug|prescri|recept|behand|ordre|administration/,'treatment','Prescriptions, orders and planned doses do not establish actual administrations. Verify each event and date separately.'],
    ['Follow-up',/follow.up|opfolg|survival/,'overview/overview-temporal','Identify the final observation date, censoring and loss to follow-up with the source owner.'],
    ['Vital signs',/vital|puls|blood pressure|blodtryk|weight|height|hojde|vaegt|bmi/,'clinical/clinical-vitals','Compare the raw and processed fields and ask which unit and timestamp apply.'],
    ['Disease registries',/registr|rkkp|damyda|lyfo/,'registries/reg-overview','Verify eligibility, repeat registrations and disease-specific definitions.'],
    ['Pathology',/patholog|patolog|biops|histolog/,'laboratory/lab-pathology','Distinguish a specimen date from a report or diagnosis date.'],
    ['Microbiology',/microbio|mikrobio|culture|dyrkning|sepsis/,'laboratory/lab-microbiology','A positive test may not establish a clinical infection. Ask for the case definition.'],
    ['Imaging',/imaging|radiolog|billeddiag/,'laboratory/lab-imaging','An imaging catalogue entry does not establish access to a scan or its interpretation.'],
    ['Biobank',/biobank|samples|specimens/,'laboratory/lab-biobank','Recorded material does not imply sample availability, consent or access.'],
    ['Cause of death',/cause of death|death|mortality|dodsarsag|dodelig/,null,'Verify the death date separately from cause codes, certifier, reporting period and permission with the custodian.'],
    ['Diagnoses',diagnosis,'clinical/clinical-diagnoses','Distinguish diagnosis, registration and biopsy dates and coding versions.'],
    ['Social history & notes',/smoking|alcohol|notes|rygning|alkohol|social/,'clinical/clinical-social','Only supplied metadata can be assessed. Confirm what the source covers with its owner.'],
    ['Data quality & provenance',/lineage|quality|provenance|infrastructure|datakvalitet/,'infrastructure/infra-qa','Check collection failures, partial sources and the field dictionary before analysis.']
  ];
  const modeNames={fields:'Field dictionary',audit:'Find evidence',sources:'Sources',measurements:'Measurements',coverage:'Year & region coverage'};
  const session=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
  const names=Object.keys(diseases), sessions=new Map();
  let current,controller,serial=0,actions=[],dependencies;
  const sourceNames=()=>[...new Set([...dir.sources.map(r=>r.table_name),...idx.sources].filter(x=>typeof x==='string' && x.length))];
  const fields=()=>idx.fields.map(([i,f,label])=>({source:idx.sources[i],f,label,id:idx.sources[i]+'.'+f}));
  const listed=s=>sourceNames().includes(s);
  function button(label,action,attrs='',cls=''){
    const id=actions.push(action)-1;
    return '<button type="button" class="ws-btn '+cls+'" data-act="'+id+'" '+attrs+'>'+esc(label)+'</button>';
  }
  const jump=(label,view,attrs='',cls='')=>button(label,()=>go(view),attrs,cls);
  const external=(text,url)=>'<a class="ws-external" target="_blank" rel="noopener" href="'+esc(url)+'">'+esc(text)+' ↗ <span>(new tab)</span></a>';
  const evidence=(mode,label,scope={},attrs='')=>jump(label||modeNames[mode],{view:'evidence',options:{mode,...scope}},attrs);
  const exact=(f,label=f.id)=>evidence('fields',label,{q:f.id,source:f.source},'data-exact');
  const topic=(d,t,label=guide(d,t)[0],cls='')=>jump(label,{view:'topic',d,t},'data-topic="'+t+'" aria-label="'+esc(label+' · '+diseases[d].title)+'"',cls);
  const study=d=>jump('Worked study · '+diseases[d].title+(current.view==='topic'?' · '+example(d,studyOrder(d,current.query)).title:''),{view:'study',d},'data-study="'+d+'"','ws-strong');
  const resume=()=>current.origin && sessions.has(current.origin)?button('Resume '+diseases[sessions.get(current.origin).d].title+' study',()=>restore(current.origin),'data-resume','ws-strong'):'';
  const linkage=()=>jump('Check linkage',{view:'linkage'},'data-linkage');
  const domain=i=>jump(i===0?'Explore measurement sources':domains[i][0],{view:'domain',i},'data-domain="'+i+'"');
  const callout=(label,body)=>'<div class="ws-alert"><strong>'+esc(label)+'</strong> '+esc(body)+'</div>';
  const chips=body=>'<div class="ws-row">'+body+'</div>';
  const title=(kicker,heading)=>'<div class="ws-kicker">'+esc(kicker)+'</div><h1 tabindex="-1">'+esc(heading)+'</h1>'+
    (entry.synthetic_validation&&current.view!=='home'?'<div class="ws-validation">Synthetic validation only</div>':'');
  const small=s=>'<p class="ws-hint">'+esc(s)+'</p>';
  const sourceOf=d=>listed(diseases[d].source)?diseases[d].source:'';
  const hasTerms=()=>!!document.getElementById('i25-terminology');
  const termLink=()=>hasTerms()?'<a class="ws-btn" href="reference/index.html">NPU &amp; Danish pathology</a>':'';
  function exactTerm(q){
    if(!hasTerms())return '';
    const npu=/^NPU[0-9]{4,5}$/.test(q);
    if(!npu&&!/^[MEFPSTJÆ](?=.*[0-9])[A-ZÆØÅ0-9]{5}$/u.test(q))return '';
    const url='reference/index.html#system='+(npu?'IFCC-NPU':'DK-PATO')+'&amp;code='+encodeURIComponent(q);
    const actions='<a class="ws-btn" href="'+url+'">Open full reference</a>'+
      (npu?evidence('measurements','Check '+q+' in retained evidence',{q},'data-code'):
       '<a class="ws-btn" href="DALYCARE_clinical.html#laboratory/lab-pathology">Explore pathology sources</a>');
    return title('Published terminology',q)+'<div id="matches">'+chips(actions)+
      small('The reference is independent of the retained collection. A match does not establish use in any source.')+
      '<iframe title="Exact published definition" class="ws-reference" src="'+url+'&amp;embed=1"></iframe></div>'+searchForm();
  }
  function searchForm(){
    return '<form id="ws-form" role="search"><label for="research-query">Find a topic, field, source, test, table, citation or evidence key</label>'+
      '<div class="ws-find"><input id="research-query" type="search" maxlength="8192" required autocomplete="off" spellcheck="false" aria-describedby="ws-help" value="'+esc(current.q)+'">'+
      '<button class="ws-btn ws-strong" type="submit">Search</button></div><p class="ws-hint" id="ws-help">English or Danish · Keep personal details out of searches.</p></form>';
  }
  function navigation(){
    return chips(jump('Explore',{view:'home'})+evidence('sources')+evidence('fields')+evidence('measurements')+evidence('coverage')+linkage()+evidence('audit')+jump('Studies',{view:'studies'}));
  }
  function cards(only=''){
    return '<div class="ws-grid">'+names.filter(d=>!only||d===only).map(d=>'<section class="ws-card ws-'+d+'"><div class="ws-head"><h3>'+diseases[d].title+'</h3><span>'+menus[d].length+' topics</span></div>'+
      menus[d].map(t=>topic(d,t,guide(d,t)[0],'ws-line')).join('')+'<div class="ws-foot">'+study(d)+'</div></section>').join('')+'</div>';
  }
  function indexedSources(){
    const counts=new Map();
    for(const [index] of idx.fields)counts.set(idx.sources[index],(counts.get(idx.sources[index])||0)+1);
    const top=Array.from(counts.entries()).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).slice(0,6);
    return '<h2>Sources &amp; fields</h2>'+small(top.length?
      'Indexed field names per source · up to six largest indexes. These bars describe the dictionary. They cannot establish patient counts or completeness.':
      'No field names in this index. Check the source inventory for availability.')+
      '<div class="ws-index">'+top.map(([source,n])=>'<div class="ws-index-row">'+
        evidence('fields',source+' · '+n+(n===1?' field':' fields'),{source})+
        '<div class="ws-meter" aria-hidden="true"><div style="width:'+(100*n/top[0][1])+'%"></div></div></div>').join('')+'</div>'+
      chips(evidence('sources','All source assessments')+evidence('coverage','Compare years and regions'));
  }
  function home(){
    const heading=current.only?diseases[current.only].title+' questions':'Explore by disease';
    return '<div class="ws-intro"><div>'+title('Research workspace','What can I study?')+searchForm()+
      chips(['',...names].map(d=>button(d?diseases[d].title:'All diseases',()=>go({view:'home',only:d}),'aria-pressed="'+((current.only||'')===d)+'" aria-controls="ws-results"')).join(''))+'</div>'+
      '<div class="ws-tools"><h2>Check the evidence</h2>'+chips(termLink()+evidence('measurements','Search measurement evidence')+evidence('fields')+evidence('sources')+evidence('coverage')+linkage()+evidence('audit'))+'</div></div>'+
      '<div class="ws-head ws-list-heading"><h2 tabindex="-1" id="ws-results">'+heading+'</h2>'+
      small('Use topics as checklists. Verify definitions, eligibility and timing independently.')+'</div>'+cards(current.only)+
      '<h2>Browse by domain</h2>'+chips(domains.map((_,i)=>domain(i)).join(''))+
      '<h2>Events, dates & sources</h2>'+chips(jump('Infection after discharge',{view:'results',q:'infection after discharge'})+jump('Diagnosis to treatment',{view:'results',q:'time from diagnosis to treatment'})+jump('Compare study checklists',{view:'studies'}))+
      indexedSources()+small('This workspace uses the screened indexes in this export. The clinical explorer and data tables provide additional source detail.');
  }
  // Only a recognised, whole treatment phrase can supply a milestone. The
  // portable note uses fixed names and bounded ordinals, never free text.
  function milestone(phrase){
    const term=phrase.trim().replace(/[?!.,]+$/,'').replace(/[\u2010-\u2015-]/g,' ')
      .replace(/^(?:(?:myelom\w*|lymfom\w*|lymphoma|cll|lyfo|mm|the|den) +)*/,'')
      .replace(/\b(first|forste|second|anden|andet|third|tredje|fourth|fjerde)(?=\b|lin[ji]e|cyklus|behandl|kur)/g,
        x=>/first|forste/.test(x)?'1 ':/second|anden|andet/.test(x)?'2 ':/third|tredje/.test(x)?'3 ':'4 ')
      .replace(/\b([1-9]\d?)(?:st|nd|rd|th|\.)?(?=\b|linje|cyklus|behandl)/g,'$1 ')
      .replace(/behandling(?:en|s)?|kemoterapi|chemotherapy|therapy|treatment/g,' T ')
      .replace(/cyklus(?:sen)?|cycle|kur(?:en)?/g,' cycle ').replace(/linje|linie/g,' line ')
      .replace(/dosis|dose/g,' dose ').replace(/\s+/g,' ').trim();
    if(/^(?:1 )?T$/.test(term))return term==='T'?'treatment':'treatment 1';
    const anchor=term.replace(/\bT\b/g,' ').replace(/\b(?:of|af|the|for)\b/g,' ').replace(/\s+/g,' ').trim();
    if(/^(?:end|ends|ended|ending|completion|completed|afslutning(?:en)?|afsluttes|afsluttet|slut|slutter)$/.test(anchor))return 'treatment end';
    if(/^(?:cessation|discontinuation|discontinued|stopping|stop|stops|stopped|ophor|ophorer|seponering|afbrydelse)$/.test(anchor))return 'treatment cessation';
    if(/^(?:start|starts|begins|initiation|opstart|startes|starter)$/.test(anchor))return 'treatment start';
    if(/^(?:1 )?administration$/.test(anchor))return 'treatment '+(anchor==='administration'?'administration':'administration 1');
    const pair=anchor.match(/^(?:([1-9]\d?) )?(line|cycle|dose)(?: ([1-9]\d?))?$/);
    if(pair&&!(pair[1]&&pair[3]))return 'treatment '+pair[2]+' '+(pair[1]||pair[3]||'unspecified');
    if(/^[1-9]\d?$/.test(anchor)&&term.includes('T'))return 'treatment '+anchor;
    return '';
  }
  // Bind the relation to the first event AFTER the connector. Never infer it
  // merely from the presence of two event words in the same question.
  function timing(q){
    const text=fold(q.toLowerCase().replace(/\bfør\b/g,'before')).replace(/(\d)\.(?=\s|[a-z])/g,'$1 ')
      .replace(/^((?:myelom\w*|lymfom\w*|lymphoma|cll|lyfo|mm) )?(before|after|inden|efter|during|under) ([^,;]+),\s*([^,;]+)$/,'$1$4 $2 $3');
    const matches=[...text.matchAll(/\b(before|prior to|preceding|inden|after|efter|following|subsequent to|during|under|from|fra)\b/g)];
    if(matches.length!==1)return {};
    const [m]=matches,after=text.slice(m.index+m[0].length);
    // A diagnosis interval cannot also order a specimen or infection. Keep
    // the same uncertainty in results, topics and the worked study note.
    if((kidney.test(text)||infection.test(text))&&therapy.test(text)){
      const boundary=/[,;.!?]|\b(?:and|but|og|men)\b/;
      const clause=text.slice(0,m.index).split(boundary).at(-1)+m[0]+after.split(boundary)[0];
      if(diagnosis.test(text)||/\b(?:pre|post)[ -]?(?:treatment|therapy)\b/.test(text)||
        [kidney,infection,therapy].some(re=>re.test(text)&&!re.test(clause)))return {};
    }
    const relation=/after|efter|following|subsequent/.test(m[0])?'After':/during|under/.test(m[0])?'During':/from|fra/.test(m[0])?'From':'Before';
    const words=[['admission',/admission|admitted|indlag|indlaeg|hospitali[sz]/],['discharge',/discharge|udskriv/],['treatment',therapy],['infection',infection],['diagnosis',diagnosis],['creatinine',kidney],['response',response]];
    const events=words.map(([id,re])=>[id,after.search(re)]).filter(a=>a[1]>=0).sort((a,b)=>a[1]-b[1]);
    if(!events.length||/^\s*(?:19|20)\d\d/.test(after))return {};
    const anchor=events[0][0];
    if((kidney.test(text)||infection.test(text)||response.test(text))&&therapy.test(text)){
      const left=text.slice(0,m.index),right=after;
      if(/\b(?:or|eller)\b/.test(right)||therapy.test(left)===therapy.test(right)||events.length!==1)return {};
      const label=milestone(anchor==='treatment'?right:left);
      if(!label||relation==='From')return {};
      return {relation,anchor,label};
    }
    return {relation,anchor};
  }
  // Resolve only the event pair supported by the worked example. Never put
  // verbatim search text into the handoff, the URL or browser history.
  function studyOrder(d,q){
    if(!q)return null;
    const text=fold(q),renal=d==='renal',subject=renal?kidney:d==='cll'?response:infection;
    if(!subject.test(text))return null;
    const {relation,anchor,label}=timing(q);
    if(d==='cll'&&(!label||label==='treatment'))return null;
    let rel=relation?.toLowerCase(),event=anchor;
    const name=renal?(/creatin|kreatin/.test(text)?'Creatinine':'Kidney function'):d==='cll'?'Response':'Infection';
    const baseline=renal?'before':'after';
    const flipped={before:'after',after:'before'};
    const endpoint=renal?'creatinine':d==='cll'?'response':'infection';
    if(event===endpoint&&therapy.test(text)&&flipped[rel]){
      rel=flipped[rel];event='treatment';
    }
    if(!event || event===endpoint || (therapy.test(text)&&admission.test(text))){
      return {label:name+' · event order unresolved',warning:'Order unverified',separate:true};
    }
    const separate=event!=='treatment'||label!=='treatment'||rel==='during';
    const warning=event!=='treatment'?'Different event':rel!==baseline?'Different order':separate?'Milestone unverified':'';
    const clue=rel+' '+(label||event);
    return {label:name+' '+clue,warning,separate,clue:clue[0].toUpperCase()+clue.slice(1)};
  }
  function example(d,order){
    if(!order?.separate||d==='cll')return studies[d];
    return {...studies[d],title:(d==='renal'?'Kidney function':'Infection')+' and treatment timing',
      stop:d==='renal'?'A registry value and a test definition do not establish specimen, stored unit or timing.':studies[d].stop,
      next:'Confirm the intended event, its date and the observation window before applying a repeat-event rule.'};
  }
  function orderWarning(d,order){
    if(!order?.warning)return '';
    if(order.separate)return order.warning+' · Verify the specific event and order separately. Do not assume treatment initiation.';
    return order.warning+' · The example checks '+studies[d].title.toLowerCase()+'. Do not apply this example to the search. Verify the event sequence separately.';
  }
  // A population qualifier or another endpoint must never supply a missing
  // interval boundary. Recognise only a whole, two-event question.
  function interval(q){
    const pair=fold(q.toLowerCase().replace(/\bfør\b/g,'before'))
      .replace(/^(?:(?:cll|myeloma|lymphoma|time|interval|tid|from|fra) +)*/,'')
      .replace(/[?.]$/,'').replace(/,\s*|\s+/g,' ')
      .replace(/\b(?:diagnosis|diagnosen?|diagnosedato)\b/g,'D')
      .replace(/\b(?:first |forste )?(?:treatment|therapy|behandling(?:en)?)\b/g,'T')
      .replace(/\b(?:before|inden|prior to|to|til)\b/g,'<').replace(/\b(?:after|efter|following)\b/g,'>')
      .replace(/^([<>]) ([DT]) ([DT])(?: begins)?$/,'$3 $1 $2');
    if(pair==='D < T'||pair==='T > D')return 'Diagnosis → treatment';
    if(pair==='T < D'||pair==='D > T')return 'Treatment → diagnosis';
    return 'Event order unresolved. Which two events define the interval?';
  }
  function eventNote(q){
    const text=fold(q),{relation,anchor,label}=timing(q);
    const order=anchor?relation+' '+anchor:'Event order unresolved';
    if(admission.test(text))return order+' · Verify admission and discharge dates, episode boundaries and transfers with the hospital data manager. No ordered events were tested.';
    if(diagnosis.test(text) && therapy.test(text)){
      return interval(q)+' · Verify both event dates and the requested order separately. No interval was calculated.';
    }
    if(therapy.test(text)||/\bdose\b/.test(text)){
      const clue=label&&label!=='treatment'?studyOrder(kidney.test(text)?'renal':infection.test(text)?'lyfo':'cll',q)?.clue:'';
      return (clue||order)+' · Verify actual administration, the time window, repeats and same-day rules. A planned dose is insufficient.';
    }
    if(/biops|specimen/.test(text))return 'Verify specimen collection, report and diagnosis dates independently with pathology.';
    return '';
  }
  // Absence of infection and time without an infection are distinct endpoints.
  // Check before offering a positive event. Normalize spaces and dash variants
  // only here so exact identifiers and evidence keys retain their spelling.
  function infectionEndpointStop(text){
    if(!infection.test(text))return '';
    const words=text.replace(/[^\p{L}\d]+/gu,' ').trim();
    if(/\b(?:infections?|infektions?|infektioner|sepsis) *(?:free|fri\w*)\b/.test(words)||
       /\b(?:free (?:of|from)|freedom from|absence of|fravaer af|lack of|ingen|intet) (?:\w+ ){0,3}(?:infections?|infektion\w*|sepsis)\b/.test(words)||
       /\b(?:survival|overlevelse|non ?infection|non ?infected)\b/.test(words)){
      return 'This endpoint is unsupported. An infection event cannot establish freedom from infection or survival. Ask the clinical lead to define the endpoint and observation window. ';
    }
    return '';
  }
  // A topic label can communicate a specific order only for a simple event pair.
  // For longer searches, show the timing separately. Do not try to enumerate
  // ways a researcher might require, exclude or qualify an event.
  function uncertainInfection(q){
    if(!q||!infection.test(fold(q)))return false;
    const phrase=fold(q.toLowerCase().replace(/\bfør\b/g,'before')).replace(/[\u2010-\u2015-]/g,' ').replace(/[?.!]+$/,'').replace(/\s+/g,' ')
      .replace(/^(?:(?:non hodgkin )?lymphoma|lymfom|lyfo) /,'');
    const parts=phrase.split(/ (?:before|prior to|preceding|after|following|subsequent to|inden|efter) /);
    if(parts.length!==2)return true;
    const event=/^(?:infections?|infektion(?:er)?)$/;
    const anchor=/^(?:(?:first |forste )?(?:treatment|therapy|behandling)|admission|discharge|indlaeggelse|udskrivelse)$/;
    return !(event.test(parts[0])&&anchor.test(parts[1]) || anchor.test(parts[0])&&event.test(parts[1]));
  }
  const endpointLimit='Confirm with the requester whether infection must be present or absent. The worked example cannot decide this.';
  const citationStop=reason=>callout('Unverified citation.',reason+' Check the citation in the original export. No broader selection was substituted.');
  function tableResult(table,source='',field='',pinned=false){
    const scope=[table.id,source,field].filter(Boolean).join(' / ');
    const params=new URLSearchParams({table:table.id});
    if(source)params.set('source',source);
    if(field)params.set('field',field);
    if(pinned){params.set('run',entry.run_id);params.set('build',entry.build_id);}
    return small(table.title+' · '+String(table.status).replaceAll('_',' '))+
      chips(external('Data tables · '+scope,'DALYCARE_outputs.html?'+params))+
      small('Check filters, page and individual descriptors separately. Downloads cover all scopes.');
  }
  // A registry field can have an assessed absence without a schema entry.
  // Verify such citations against the table's own locator, including the source.
  async function checkField(host,table,source,field,pinned){
    try{
      await loadEvidence();
      if(!host.isConnected)return;
      const descriptor=await window.DALYCARE_OUTPUTS.ensureDescriptor(table.id);
      if(!host.isConnected)return;
      const located=descriptor.shards.length&&descriptor.shards.every(s=>Array.isArray(s.fields));
      const found=located?descriptor.shards.some(s=>s.fields.some(([name,f],i)=>name===source&&
        (f===field||table.id==='semantic_dictionary'&&s.measurements?.some(m=>m[0]===i&&m[3]===field)))):
        fields().some(f=>f.source===source&&f.f===field);
      host.innerHTML=compatible()&&found?tableResult(table,source,field,pinned):
        citationStop('The source and field could not be verified together.');
    }catch{
      if(host.isConnected)host.innerHTML=citationStop('The field index is unavailable.');
    }
  }
  async function checkMeasurement(host,{table,source,field,item,descriptor,value_column}){
    try{
      await loadEvidence();
      if(!host.isConnected)return;
      const reader=window.DALYCARE_OUTPUTS;
      const result=await reader.scanTable(table,'',0,null,null,{source,field,measurement:{item,descriptor,value_column}});
      if(!host.isConnected)return;
      // Only a screened row can generate the URL, never user-supplied text.
      const link=compatible()&&result.complete&&result.total_matches===1&&reader.measurementLink(result.rows[0]);
      host.innerHTML=link?small('Measurement, run and build match this export.')+
        chips(external('Open exact measurement',link)):citationStop('Measurement selector does not match one definition.');
    }catch{if(host.isConnected)host.innerHTML=citationStop('The measurement index is unavailable.');}
  }
  function catalogueResult(q){
    const render=body=>title('Search results',q)+'<div id="matches">'+body+'</div>'+searchForm();
    const verified=(table,source,field,pinned)=>{
      if(!table||source&&!listed(source)||field&&!source)return render(citationStop('Unknown table, source or invalid field scope.'));
      const notice=pinned?small('Run and build match this export.'):
        callout('Originating build unverified.','The run matches. This copy uses build '+entry.build_id+'.');
      if(!field)return render(notice+tableResult(table,source,field,pinned));
      const view=current;
      queueMicrotask(()=>{
        if(current===view)checkField(document.getElementById('ws-citation'),table,source,field,pinned);
      });
      return render(notice+'<div role="status" id="ws-citation">Checking the source and field…</div>');
    };
    const prefix='DALYCARE_outputs.html?';
    if(q.startsWith(prefix)){
      const p=new URLSearchParams(q.slice(prefix.length));
      const measurement=['item','descriptor','value_column'].some(k=>p.has(k));
      const keys=['table','run','build',...(measurement?['source','field','item','descriptor','value_column']:
        ['source','field'].filter(k=>p.has(k)))];
      const ok=q.length<=8192&&!q.includes('#')&&p.size===keys.length&&
        keys.every(k=>p.get(k)?.trim()&&!/[\u0000-\u001f\ufffd]/.test(p.get(k)))&&
        p.get('run')===entry.run_id&&p.get('build')===entry.build_id&&
        (!measurement||p.get('table')==='semantic_dictionary'&&
          ['field','value_column'].every(k=>fields().some(f=>f.source===p.get('source')&&f.f===p.get(k))));
      if(!ok)return render(citationStop('Incomplete, stale or unknown selector.'));
      if(!measurement)return verified(dir.tables.find(t=>t.id===p.get('table')),p.get('source'),p.get('field'),true);
      const view=current;
      queueMicrotask(()=>{if(current===view)checkMeasurement(document.getElementById('ws-citation'),Object.fromEntries(p));});
      return render('<div role="status" id="ws-citation">Checking the exact measurement…</div>');
    }
    if(q.toLowerCase()==='metadata'&&entry.metadata===metadata){
      return render(chips(external('Metadata',metadata))+small('Review the screened catalogue, field mappings and policy definitions for this build.'));
    }
    const parts=q.split(/\s+\/\s+/),id=parts.shift();
    if(!parts.length){
      const table=dir.tables.find(t=>t.id===id.replace(/\.csv$/i,''));
      return table?render(tableResult(table)):'';
    }
    const table=dir.tables.find(t=>t.id===id);
    const build=parts.at(-1).startsWith('build ')?parts.pop():'';
    if(!table&&!build&&parts.length<3&&!id.includes('_'))return '';
    const run=parts.pop();
    if(!entry.run_id||run!==entry.run_id)return render(citationStop('Unknown or stale run. This export cannot verify that run ID.'));
    if(build&&build!=='build '+entry.build_id)return render(citationStop('Unknown or stale build. The run matches but the build ID differs.'));
    if(!table)return render(citationStop('Unknown table in this export.'));
    const [source,field]=parts;
    if(parts.length>2||parts.some(part=>!part)||source&&!listed(source))return render(citationStop('Unknown source or invalid citation format.'));
    return verified(table,source,field,!!build);
  }
  function results(){
    const direct=exactTerm(current.q)||catalogueResult(current.q);
    if(direct)return direct;
    const q=current.q,text=fold(q),typed=names.filter(d=>diseases[d].match.test(text)),event=eventNote(q);
    const chosen=typed.length?typed:current.only?[current.only]:[];
    const scope=chosen.length===1?sourceOf(chosen[0]):'',order=timing(q);
    const requested=[...new Set(q.match(/[^\s.,;:/()]+[.][^\s.,;:/()]+/gu)||[])].filter(x=>!/^\d+\.(?:\d+$|[-]?(?:lin[ji]e|cyklus|behandl))/i.test(x));
    const no=/\b(no|without|not|exclude|excluding|cancelled|canceled|uden|ikke|aflyst)\b/.test(text);
    const known=sourceNames().filter(s=>fold(s)===text||text.split(/[^\p{L}\d_]+/u).includes(fold(s)));
    const matched=fields().filter(f=>requested.includes(f.id)||f.id===q||f.f===q);
    const unsupported=matched.length||requested.length||known.some(s=>fold(s)===text)?'':infectionEndpointStop(text);
    const unknown=requested.filter(x=>!matched.some(f=>f.id===x));
    const pairs=known.length>=2||new Set(requested.map(x=>x.split('.')[0])).size>=2||overlap.test(text);
    const codes=new Set(q.toUpperCase().match(/(?<![\p{L}\d_])NPU\d{4,5}(?![\p{L}\d_])/gu)||[]);
    const uncertain=uncertainInfection(q);
    let hits=[],extra='',warn='';
    if(!no&&!unsupported){
      if(matched.length){
        hits.push(...matched.slice(0,8).map(f=>exact(f)));
        if(matched.length>8)hits.push(evidence('fields','All field matches',{q}));
      }
      if(unknown.length)warn+='Unmatched field identifiers · '+unknown.join(', ')+'. ';
      if(pairs){
        warn+='No joint field, disease, year, test, qualifier or shared population was evaluated. Linkage is a separate source-level check. ';
        hits.push(linkage());
      }
      for(const code of codes)hits.push(evidence('measurements','Check '+code+' · reference and evidence',{q:code},'data-code'));
      for(const source of known)hits.push(evidence('sources','Inspect '+source,{source}));
      if(!requested.length && !pairs && !matched.length){
        const found=[];
        for(const d of chosen.length?chosen:names){
          for(const t of menus[d]){
            if(!guide(d,t)[1].test(text))continue;
            if(t==='timing'&&(admission.test(text)||(d==='lyfo'?uncertain||order.anchor!=='treatment'||order.relation!=='After':(!kidney.test(text)&&!/\bdose\b/.test(text)))))continue;
            if(t==='coverage' && !chosen.length)continue;
            if(t==='population'&&d==='lyfo' && /lyfo/.test(text) && /infection/.test(text))continue;
            found.push({d,t});
          }
        }
        if(uncertain&&found.some(x=>x.d==='lyfo'))warn+='Endpoint unresolved. '+endpointLimit+' ';
        found.sort((a,b)=>Number(b.t==='timing')-Number(a.t==='timing'));
        hits.push(...found.map(({d,t})=>topic(d,t,diseases[d].title+' · '+guide(d,t)[0])));
        if(!found.length)hits.push(...chosen.map(d=>jump(diseases[d].title+' topics',{view:'home',only:d})));
        domains.forEach(([,re],i)=>{if(re.test(text))hits.push(domain(i))});
        if(years.test(text)){
          const requestedYears=text.match(/\b(?:19|20)\d\d\b/g)||[];
          const single=requestedYears.length===1&&!/\b(after|since|from|before|until|between|prior|following|over|through|efter|fra|for|indtil)\b|[<>+]/.test(text);
          const year=single?requestedYears[0]:'';
          if(!single&&requestedYears.length)warn+='The year condition was not applied. ';
          hits.push(evidence('coverage','Calendar · '+(scope||'all sources')+' · '+(year||'all years'),{source:scope,year}));
        }
        if(text.length>=3&&!codes.size){
          const possible=fields().filter(f=>fold(f.f).includes(text)||fold(f.label||'').includes(text));
          if(possible.length)hits.push(evidence('fields','Find matching field names',{q}));
        }
      }
    }
    if(hits.length){
      extra=callout('Partial paths only.',warn+'Only the items below matched. Other words and filters were not applied. No eligible population or event sequence was calculated.')+(event?small(event):'');
    }else{
      extra=callout('No supported match.',(unsupported||(no?'Exclusions, negatives and cancellations cannot be applied. ':warn))+'Try an exact identifier or explore related topics separately.');
    }
    return title('Search results',q)+(current.only?small('Selected · '+diseases[current.only].title+'. '+(typed.length?'Your named disease takes precedence. ':'')+'Domain and evidence catalogues span all sources.'):'')+'<div id="matches">'+extra+chips(hits.join(''))+'</div>'+
      '<h2>Search another catalogue</h2>'+chips(evidence('audit','Check this text in evidence',{q})+evidence('fields','Check field names',{q}))+searchForm()+
      '<h2>Related topics</h2>'+chips(names.filter(d=>!chosen.length||chosen.includes(d)).map(d=>jump(diseases[d].title,{view:'home',only:d})).join('')+domains.map((_,i)=>domain(i)).join(''));
  }
  function candidates(d,t){
    const src=sourceOf(d), re=guide(d,t)[3];
    return fields().filter(f=>(f.source===src || ['units','compare','pathology','admissions','infection','treatment','timing'].includes(t) && !/^RKKP_/i.test(f.source)) &&
      re.test(fold(f.f+' '+(f.label||''))));
  }
  function relatedFields(list){
    return list.length?small('Candidates by name only. Check the exact source, definition, unit and release status.')+
      chips(list.slice(0,8).map(f=>exact(f,(f.label?f.label+' · ':'')+f.id)).join(''))+
      (list.length>8?small('First eight name matches shown. Search the field dictionary for the rest.'):''):
      small('No matching field name in this index. Availability and counts remain unknown.');
  }
  function question(){
    const {d,t}=current, dis=diseases[d], [label,,detail]=guide(d,t),source=sourceOf(d),
      event=current.query?eventNote(current.query):'',matches=candidates(d,t);
    const order=studyOrder(d,current.query),uncertain=d==='lyfo'&&uncertainInfection(current.query);
    return title(dis.title+' · research question',label)+
      (uncertain?callout('Endpoint unresolved.',endpointLimit):'')+
      (order?.warning?callout((uncertain?order.clue||'Timing unclear':order.label)+'.',orderWarning(d,order)):'')+callout('Unverified.',detail)+
      (event?small(event):'')+chips(resume()||study(d))+
      '<h2>Check the evidence</h2>'+relatedFields(matches)+
      (source?chips(evidence('sources','Inspect '+source,{source})+evidence('fields','Fields in '+source,{source})+
        evidence('coverage','Dates and coverage · '+source,{source})):
        small(dis.source+' is absent from this source index. Confirm scope with the registry owner.'))+
      chips((['compare','units','infection','molecular','cytogenetics'].includes(t)?t==='compare'?evidence('measurements','Check creatinine evidence',{q:'creatinine'}):evidence('measurements','Browse all measurement evidence'):'')+
        (['treatment','feasibility','timing'].includes(t)?domain(2):'')+
        (['population','feasibility','timing'].includes(t)?linkage():'')+
        external(dis.title+' clinical explorer','DALYCARE_clinical.html#registries/'+dis.route))+
      '<h2>Related questions</h2>'+chips(menus[d].filter(x=>x!==t).map(x=>topic(d,x)).join(''))+
      chips(names.filter(x=>x!==d).map(x=>jump(diseases[x].title+' topics',{view:'home',only:x})).join(''));
  }
  function domainDetail(){
    const [label,re,route,note]=domains[current.i], matches=fields().filter(f=>re.test(fold(f.f+' '+(f.label||'')))),
      sources=dir.sources.filter(s=>re.test(fold([s.table_name,s.domain,s.subdomain].join(' '))));
    return title('Clinical domain',label)+callout('Review needed.',note)+
      '<h2>Source evidence in this export</h2>'+
      (sources.length?chips(sources.slice(0,10).map(s=>evidence('sources',s.table_name+' · '+(s.load_status||'status unknown'),{source:s.table_name})).join('')):
        small('No matching source name or domain label in this index. This does not establish absence in DALY-CARE.'))+
      relatedFields(matches)+chips(evidence('fields','Search all fields')+evidence('sources','Review all sources')+
      (current.i===0||current.i===4?evidence('measurements'):'')+(route?external(label+' in Clinical explorer','DALYCARE_clinical.html#'+route):''))+
      '<h2>Other domains</h2>'+chips(domains.map((_,i)=>i===current.i?'':domain(i)).join(''));
  }
  function studyStop(d){
    if(d==='cll'){
      const missing=['response','stage'].filter(t=>!candidates(d,t).length);
      if(missing.length)return 'No '+missing.join(' or ')+' candidate in this field index. Confirm availability and independent definitions with the registrar.';
    }
    return studies[d].stop;
  }
  function checklist(){
    const {d}=current,dis=diseases[d],source=sourceOf(d);
    const order=studyOrder(d,current.query),s=example(d,order),stop=d==='cll'?studyStop(d):s.stop;
    // Only Back and Resume restore this in-memory study instance.
    const done=current.reviewed??=new Set();
    const rows=s.steps.map(t=>({t,refs:candidates(d,t).slice(0,8)}));
    const other=[...new Set(rows.flatMap(r=>r.refs.map(f=>f.source)).filter(name=>name!==source))];
    const sources=['Primary registry · '+(source||dis.source+' absent from this index'),
      'Other candidate sources · '+(other.join(', ')||'none cited')];
    const dates=['Administration date · unverified. Confirm actual treatment separately.',
      ...(d==='lyfo'?['Infection onset · unverified. A specimen date cannot establish onset.']:[]),
      ...(d==='cll'?['Response assessment date · unverified.']:[])];
    const reference=f=>f.id+(/sampling_?date/i.test(f.f)?' (specimen date candidate only)':'');
    // A matched component is never a restatement of the full protocol.
    // Keep these limits with the note even if it is read outside the study.
    const scope=current.query?'Search limits · The endpoint, time window, specimen, treatment line and other qualifiers were not evaluated.':'';
    const uncertain=d==='lyfo'&&uncertainInfection(current.query);
    const match=uncertain?'Timing clue · '+(order?.clue||'Order unresolved'):order?(order.separate?'Timing clue · ':'Matched topic · ')+order.label:'';
    const note=[...(uncertain?['Endpoint unresolved · '+endpointLimit]:[]),
      dis.title+' · Worked example · '+s.title,
      ...[match,orderWarning(d,order),scope].filter(Boolean),
      (entry.synthetic_validation?'Synthetic validation only. ':'')+'Feasibility unresolved. '+stop,
      'Next reviewer · '+s.owner+'. '+s.next,
      ...sources,...dates,
      'Field dictionary · up to eight name matches per step, each unverified.',
      ...rows.map(({t,refs})=>guide(d,t)[0]+' — '+(refs.map(reference).join(', ')||'No candidate in index')),
      'No person-level linkage or outcome was tested.',
      originNote(),
      'Run '+(entry.run_id||'unspecified')+' · build '+entry.build_id].join('\n');
    return title('Worked study · '+dis.title,s.title)+
      (uncertain?callout('Endpoint unresolved.',endpointLimit):'')+
      (order?.warning?callout(match+'.',orderWarning(d,order)):'')+
      (scope?small(scope):'')+
      callout('Stop · feasibility unresolved.',stop)+
      '<p><strong>Next reviewer · '+esc(s.owner)+'</strong> '+esc(s.next)+'</p>'+
      small(sources.join(' · '))+small(dates.join(' '))+
      '<h2>Review the steps</h2>'+small('Review marks track reading only. They do not confirm feasibility. Progress lasts until reload.')+
      '<ol class="ws-steps">'+rows.map(({t,refs},i)=>{
        const [label,,detail]=guide(d,t);
        return '<li><h3>'+esc(label)+'</h3><p>'+esc(detail)+'</p>'+chips(
          jump('Check '+label,{view:'topic',d,t},'data-check="'+i+'"')+
          refs.slice(0,2).map(f=>exact(f)).join(''))+
          '<label><input type="checkbox" data-progress="'+i+'" '+(done.has(i)?'checked':'')+'> Reviewed step '+(i+1)+' · '+esc(label)+'</label></li>';
      }).join('')+'</ol><div role="status" id="ws-total">'+done.size+' of '+s.steps.length+' steps reviewed</div>'+
      '<h2>Separate date check</h2>'+chips((source?evidence('coverage','Verify dates · '+source,{source}):evidence('coverage'))+linkage())+
      '<h2>Feasibility note</h2><pre id="study-note">'+esc(note)+'</pre>';
  }
  function linkCheck(){
    const named=sourceNames().filter(s=>fold(current.query||'').includes(fold(s)));
    const limited=dir.tables.filter(t=>/overlap|intersection/.test(t.id));
    return title('Whole sources · all time','Can I follow people across sources?')+
      callout('Shared people unknown.','This export provides no general pairwise population measure. Do not join records, add source counts or infer individual follow-up from these summaries.')+
      '<p>Ask the linkage custodian to verify the permitted keys, population, dates, duplicates and legal scope. Confirm the distinct-person denominator separately for each source.</p>'+
      (current.query?small('No year, disease, field or test filter was applied to linkage.'):'')+
      chips(named.slice(0,8).map(s=>evidence('sources',s,{source:s})).join('')+evidence('sources','Check source status')+
        evidence('coverage','Compare reporting years',named.length===2?{source:named[0],compare:named[1]}:{}))+
      (limited.length?'<h2>Study-specific outputs</h2>'+small('These entries have their own population and scope. They cannot establish general source overlap.')+
        '<ul>'+limited.map(t=>'<li>'+esc(t.title)+' · '+esc(t.status||'status unknown')+'</li>').join('')+'</ul>'+
        external('Study-specific feasibility','DALYCARE_clinical.html#clinical-feasibility/mcl-triangle-feasibility'):'');
  }
  function evidenceView(){
    const opt=current.options;
    return title('Run evidence',modeNames[current.snapshot?.mode||opt.mode])+
      (opt.q||opt.source||opt.year?small('Opened from · '+[opt.source,opt.q,opt.year].filter(Boolean).join(' · ')):'')+
      '<div id="run-evidence"></div>';
  }
  function loadModule(src){
    return new Promise((resolve,reject)=>{
      const tag=document.createElement('script');tag.onload=resolve;tag.onerror=reject;tag.src=src;document.head.appendChild(tag);
    });
  }
  function loadEvidence(){
    if(!dependencies)dependencies=loadModule('atlas-reader.js').then(()=>loadModule('atlas-evidence.js')).catch(error=>{
      dependencies=null;
      throw error;
    });
    return dependencies;
  }
  function originNote(){
    return 'Collection · '+(entry.outcomes?.collection||'unknown')+' · Interpretation · '+(entry.outcomes?.interpretation||'unknown')+
      '\nBuild origin · '+(entry.build_origin||'unknown')+' · Provenance · '+(entry.provenance||'unknown')+
      '\nParent build · '+(entry.parent_build_id||(entry.build_origin==='collection'?'none (fresh collection)':'unknown'));
  }
  const fieldTools=selection=>'<button type="button" aria-haspopup="dialog" data-field-meta="'+
    esc(JSON.stringify(selection))+'">Field metadata · '+esc(selection.s+'.'+selection.f)+'</button>';
  // Keep the live preview, filters and review steps mounted. Even browser Back
  // can close this dialog without reloading the document or replaying a search.
  let inspector,invoker;
  function reopenField(){
    const saved=current.overlay,button=root.querySelector('.ae-preview [data-field-meta]');
    if(saved&&saved.id===history.state?.overlay&&button?.dataset.fieldMeta===saved.selection)
      inspect(saved.nav?document.querySelector('nav a[href="'+metadata+'"]'):button,button,true);
  }
  async function inspect(trigger,button,again=false){
    if(inspector||!button?.isConnected||!compatible())return;
    const {s,f,table,identity,storage,label,item}=JSON.parse(button.dataset.fieldMeta);
    const dialog=document.createElement('dialog');
    dialog.className='ws-inspector';
    dialog.setAttribute('aria-labelledby','ws-selected');
    dialog.innerHTML='<button autofocus type="button">Return to field</button>'+
      '<h2 id="ws-selected">Field metadata · '+esc(s+'.'+f)+'</h2>'+
      (label?'<p>'+esc(label)+'</p>':'')+
      '<p class="ae-mute">Evidence key · <code>'+esc(table+'.csv · '+identity)+'</code></p>'+
      '<div role="status">Checking table origin…</div>'+
      '<p class="ws-origin">'+esc(originNote())+'</p>'+small('Run '+(entry.run_id||'unknown')+' · Build '+entry.build_id)+
      external('Full metadata guide and verification',metadata);
    root.append(dialog);
    inspector=dialog;invoker=trigger;
    if(!again){
      current.overlay={nav:trigger!==button,selection:button.dataset.fieldMeta,id:++serial};
      history.pushState({atlasDesk:current.id,session,overlay:serial},'');
    }
    const back=e=>{e.preventDefault();history.back()};
    dialog.querySelector('button').onclick=back;
    dialog.oncancel=back;
    dialog.showModal();
    const status=dialog.querySelector('[role=status]');
    try{
      const reader=window.DALYCARE_OUTPUTS,descriptor=await reader.ensureDescriptor(table);
      if(!compatible()||descriptor.id!==table)throw new Error();
      const source=dir.sources.find(r=>r.table_name===s);
      let policy='';
      if(/^RKKP_/.test(s)){
        const registry=await reader.ensureDescriptor('registry_field_summaries').catch(()=>null);
        const assessed=registry?.shards?.some(shard=>shard.fields?.some(([source,field])=>source===s&&field===f));
        const rule=assessed&&window.AtlasEvidence.registryAuthority?.(registry,s,f);
        policy=rule?callout('Registry assessment · '+rule.effective_action,
          [rule.field_protection,rule.evidence_scope,rule.decision_reason].filter(Boolean).join(' · ')):
          small('No registry assessment verified for this field.');
      }
      if(dialog!==inspector||!compatible())return;
      status.innerHTML='<p><strong>Source load · '+esc(source?.load_status||'unknown')+'</strong>'+
        (storage?' · Stored type · '+esc(storage):'')+'</p>'+policy+
        '<p><strong>Table origin · '+esc(descriptor.provenance||'unknown')+'</strong> · '+esc(descriptor.status||'unknown')+
        (descriptor.complete===false?' · incomplete':'')+'</p>'+
        (descriptor.reason?small(descriptor.reason):'')+
        small('One row · '+(descriptor.row_grain||'definition unknown'))+small('Count basis · '+(descriptor.count_basis||'unknown'));
    }catch{status.textContent='Table origin unknown. Cannot verify this selection. Do not rely on it.';}
  }
  async function mountEvidence(view){
    const host=document.getElementById('run-evidence');
    host.textContent='Opening local evidence…';
    try{
      await loadEvidence();
      if(!host.isConnected || current!==view)return;
      if(!compatible())throw new Error('Build changed');
      controller=window.AtlasEvidence.mount(host,view.snapshot||view.options,entry.metadata===metadata?fieldTools:null);
      await controller.ready;
      if(host.isConnected&&current===view)reopenField();
    }catch{
      dependencies=null;
      if(host.isConnected)host.innerHTML=callout('Evidence unavailable.','Check that the complete export belongs to one build and reopen Home.');
    }
  }
  const pages={home,topic:question,results,domain:domainDetail,study:checklist,linkage:linkCheck,evidence:evidenceView,
    studies:()=>title('Research workspace','Worked studies')+
      small(current.origin?'Resume to keep your question, warnings and reviewed steps. The choices below start new examples.':'Each choice starts a new example with no search context or marked steps.')+
      '<h2>Start a new example</h2>'+chips(names.map(study).join('')),
    expired:()=>title('Local session','Your previous selection expired')+small('This page was reloaded or an older step expired. No broader selection was substituted. Choose your question and filters again.')};
  function show(view,restoreFocus=false,first=false){
    if(controller){current.snapshot=controller.snapshot();controller.destroy();controller=null;}
    actions=[];current=view;
    const valid=compatible(),start=view.view==='home'&&valid;
    root.dataset.view=view.view;
    document.getElementById('original-home').hidden=!start&&valid;
    const body=valid?pages[view.view]():title('Export incomplete','Cannot verify the indexes')+callout('Check the local files.','A file is missing, invalid or from a different build. Reopen the complete archive.');
    const parent=sessions.get(view.parent);
    const back=parent?button('← Back to '+(parent.view==='results'?'results':parent.view==='study'?'study':parent.view==='topic'?'question':parent.view==='home'?'Explore':'previous view'),()=>restore(view.parent)):'';
    const context=view.query&&view.view!=='results'?small('Original question · '+view.query):'';
    const head=valid&&!start?'<div class="ws-return">'+chips(back+(view.view==='topic'?'':resume())+
        (view.view!=='expired'?jump('Explore',{view:'home'}):''))+context+'</div>':'';
    root.innerHTML=head+body+(valid&&!start?'<div class="ws-bottom">'+navigation()+'</div>':'');
    document.title=root.querySelector('h1').textContent+' · DALY-CARE';
    if(view.view==='evidence'&&valid)mountEvidence(view);
    if(first)return;
    const target=restoreFocus&&view.focus?root.querySelector(view.focus):null;
    const focus=target||(start&&view.only!==undefined&&root.querySelector('#ws-results'))||root.querySelector('h1');
    focus.focus({preventScroll:true});
    focus.scrollIntoView({block:target?'center':'start',behavior:'instant'});
  }
  // The URL and browser history contain only an opaque entry number. Search and
  // review details stay in this document's memory and expire on reload.
  function go(next){
    const parent=current;
    const id=++serial;
    const view={...next,id,parent:parent?.id};
    if(parent && !['home','results','studies'].includes(view.view)){
      if(view.view!=='study')view.origin=parent.view==='study'?parent.id:parent.origin;
      view.query=parent.view==='results'?parent.q:parent.query;
    }
    if(view.view==='studies'&&parent)view.origin=parent.view==='study'?parent.id:parent.origin;
    if(view.view==='home'&&view.only)view.origin=parent?.origin;
    sessions.set(id,view);
    if(sessions.size>80)sessions.delete(sessions.keys().next().value);
    history.pushState({atlasDesk:id,session},'');
    show(view);
  }
  function restore(id,push=true){
    if(push)history.pushState({atlasDesk:id,session},'');
    show(sessions.get(id)||{view:'expired'},true);
  }
  root.addEventListener('click',e=>{
    const field=e.target.closest('[data-field-meta]');
    if(field)return inspect(field,field);
    const el=e.target.closest('button[data-act]');
    if(!el)return;
    current.focus='[data-act="'+el.dataset.act+'"]';
    actions[Number(el.dataset.act)]();
  });
  root.addEventListener('submit',e=>{
    if(e.target.id!=='ws-form')return;
    e.preventDefault();
    const q=document.getElementById('research-query').value.trim();
    if(!q)return;
    if(current.view==='home')current.q=q;
    current.focus='#research-query';
    // Match a whole citation in the audit catalogue, including the table name.
    // Unknown keys must never fall back to a partial field or disease match.
    if(/^[a-z0-9_]+\.csv\s+·\s+.+$/i.test(q))go({view:'evidence',options:{mode:'audit',q}});
    else go({view:'results',q,only:current.only});
  });
  root.addEventListener('change',e=>{
    if(e.target.dataset.aeId==='mode' && current.view==='evidence' && Object.hasOwn(modeNames,e.target.value)){
      root.querySelector('h1').textContent=modeNames[e.target.value];
      document.title=modeNames[e.target.value]+' · DALY-CARE';
    }
    if(!e.target.matches('[data-progress]'))return;
    const done=current.reviewed,i=Number(e.target.dataset.progress);
    if(e.target.checked)done.add(i);else done.delete(i);
    document.getElementById('ws-total').textContent=done.size+' of '+studies[current.d].steps.length+' steps reviewed';
  });
  const skip=document.querySelector('.ws-skip');
  skip.hidden=false;
  skip.addEventListener('click',e=>{
    e.preventDefault();const node=root.querySelector('h1');node.focus({preventScroll:true});node.scrollIntoView({block:'start'});
  });
  history.scrollRestoration='manual';
  window.addEventListener('popstate',e=>{
    const id=e.state?.session===session?e.state.atlasDesk:null,overlay=current.overlay;
    if(inspector){
      inspector.close();inspector.remove();inspector=null;
      const target=invoker;invoker=null;
      if(id===current.id){target?.focus();return;}
    }
    if(id===current.id&&overlay&&e.state?.overlay===overlay.id)return reopenField();
    restore(id,false);
  });
  const expired=history.state?.atlasDesk>1;
  const start={view:expired?'expired':'home',id:++serial};
  sessions.set(start.id,start);history.replaceState({atlasDesk:serial,session},'');
  root.hidden=false;
  document.body.classList.add('ws-active');
  // Keep the research session in this document when consulting other pages.
  for(const a of document.querySelectorAll('nav a[data-clinical-link],nav a[href="DALYCARE_outputs.html"]')){
    a.target='_blank';a.rel='noopener';
    a.title=a.textContent+' (new tab)';a.setAttribute('aria-label',a.title);
    if(window.matchMedia('(min-width:40rem)').matches)a.append(' ↗');
  }
  if(compatible()&&entry.metadata===metadata){
    const link=document.createElement('a');
    link.href=metadata;
    link.target='_blank';link.rel='noopener';
    link.textContent='Metadata';
    link.onclick=e=>{
      const button=root.querySelector('.ae-preview [data-field-meta]');
      if(button&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey){e.preventDefault();inspect(link,button);}
    };
    document.querySelector('nav .shell')?.append(link);
  }
  document.querySelector('header h1').hidden=true;
  document.querySelector('header p:not(.eyebrow)').hidden=true;
  // Keep the synthetic/partial state in view when the long run identifier wraps.
  const status=document.getElementById('entry-status');
  const details=document.createElement('details'),summary=document.createElement('summary');
  details.className='ws-details';
  const complete=entry.outcomes && entry.outcomes.collection==='complete' && entry.outcomes.interpretation==='complete';
  summary.textContent=(entry.synthetic_validation?'Synthetic validation · ':'')+(complete?'Run details':'Partial or unverified · run details');
  status.before(details);details.append(summary,status);
  const narrow=matchMedia('(max-width: 650px)');
  const compact=()=>{details.open=!narrow.matches;};
  compact();narrow.addEventListener('change',compact);
  show(start,false,!expired);
})(window,document);
