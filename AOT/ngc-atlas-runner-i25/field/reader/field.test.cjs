// Run with node --test field.test.cjs. Screened fictional directory, no browser or network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname,'field.js'),'utf8');
function desk(mutate = () => {}) {
  const sources = ['A & B','Cloud','Stone','Water','Wind'];
  const pin = {build_id:'build+2',run_id:'Run #2',synthetic_validation:true};
  const window = {
    DALYCARE_ENTRY:{...pin,schema_version:1,build_origin:'collection',outcomes:{collection:'partial',interpretation:'complete'}},
    DALYCARE_DIRECTORY:{...pin,schema_version:2,
      tables:['sources','column_profiles','atlas_temporal_coverage'].map(id=>({id,status:'available'})),
      sources:sources.map((table_name,i)=>({table_name,load_status:['ok','failed','skipped','embedded_fields',null][i]}))},
    DALYCARE_SEARCH:{build_id:pin.build_id,schema_version:1,sources,fields:[[0,'Day']]},
    location:{hash:''}
  };
  const make = tag => ({tag,children:[],dataset:{},append(...nodes){this.children.push(...nodes)},
    setAttribute(k,v){this[k]=v}, addEventListener(k,v){this[k]=v},
    replaceChildren(...nodes){this.children=nodes}});
  let panel,refresh;
  const intro = {after(node){panel=node}};
  const root={dataset:{view:'home'},querySelector:q=>q==='.ws-intro'?intro:panel};
  const document={createElement:make,getElementById:id=>id==='workspace'?root:null};
  class MutationObserver {constructor(fn){refresh=fn}observe(){}}
  mutate(window,root);
  vm.runInNewContext(script,{window,document,URLSearchParams,MutationObserver,location:window.location});
  const all = (node=panel)=>node?[node,...node.children.flatMap(n=>all(n))]:[];
  return {panel,window,all,links:()=>all().filter(n=>n.tag==='a'),
    words:()=>all().map(n=>n.textContent).join(' '),
    redraw(view){panel=null;root.dataset.view=view;refresh();return panel}};
}
test('field summary separates inventory from collection and interpretation',()=>{
  const d=desk();
  assert.match(d.words(),/1 of 5 loaded/);
  assert.match(d.words(),/4 to check/);
  assert.match(d.words(),/Interpretation complete/i);
  assert.match(d.words(),/Collection partial/i);
  assert.match(d.words(),/schema/i);
  assert.match(d.words(),/failed/i);
  assert.match(d.words(),/embedded/i);
  assert.match(d.words(),/unknown/i);
  assert.equal(d.redraw('results'),null);
  assert.ok(d.redraw('home'));
});
test('drill-through links pin the exact local run, build, source and table',()=>{
  const d=desk();
  const links=d.links();
  assert.ok(links.some(n=>n.href.startsWith('I25_evidence.html?')));
  for(const n of links){
    assert.equal(n.target,'_blank');
    assert.equal(n.rel,'noopener');
    assert.match(n.href,/^(I25_evidence|DALYCARE_outputs)\.html\?/);
    const args=new URLSearchParams(n.href.split('?')[1]);
    assert.equal(args.get('run'),'Run #2');
    assert.equal(args.get('build'),'build+2');
    if(args.has('source')&&args.get('source')!=='A & B')assert.equal(args.get('table'),'sources');
  }
  const filter=d.all().find(n=>n.tag==='select');
  filter.value='all';filter.change();
  assert.ok(d.links().some(n=>n.href.includes('source=A+%26+B')&&n.href.includes('table=column_profiles')));
});
test('no home enhancement on invalid indexes, saved routes or mismatched builds',()=>{
  for(const mutate of [
    w=>w.location.hash='#overview/overview-summary',
    w=>w.DALYCARE_DIRECTORY.run_id='other',
    w=>w.DALYCARE_DIRECTORY.synthetic_validation=false,
    w=>w.DALYCARE_SEARCH.build_id='other',
    w=>w.DALYCARE_ENTRY.build_id='',
    w=>w.DALYCARE_DIRECTORY.sources.push(w.DALYCARE_DIRECTORY.sources[0]),
    w=>w.DALYCARE_SEARCH.fields=[[23,'nowhere']],
    w=>w.DALYCARE_DIRECTORY.sources=[null],
    w=>w.DALYCARE_DIRECTORY.tables=[null],
    w=>w.DALYCARE_SEARCH=undefined
  ])assert.equal(desk(mutate).panel,undefined);
});
test('missing evidence, empty inventory and unrecognised states stay explicit',()=>{
  const d=desk(w=>{
    w.DALYCARE_DIRECTORY.sources=[];
    w.DALYCARE_DIRECTORY.tables=[];
    w.DALYCARE_ENTRY.outcomes={collection:'secret-token'};
  });
  assert.match(d.words(),/No source inventory/);
  assert.match(d.words(),/unknown/);
  assert.doesNotMatch(d.words(),/secret-token|0 of 0|complete/i);
  assert.equal(d.links().length,1);
});
test('status labels are allowlisted and unavailable tables have no links',()=>{
  const d=desk(w=>{
    w.DALYCARE_DIRECTORY.tables[0].status='unavailable';
    w.DALYCARE_DIRECTORY.sources[1].load_status='private-message';
  });
  assert.ok(!d.links().some(n=>n.href.includes('table=sources')));
  assert.doesNotMatch(d.words(),/private-message/);
});
