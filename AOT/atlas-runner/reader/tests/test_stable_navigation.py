"""Fictional browser tests for explicit identities, rejected stale routes and retry isolation."""
import html
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from urllib.parse import parse_qs, urlencode

from test_navigation import three
from test_owners import browser, build_sample, build, decision, package, result_links


def instrument(site, script):
    """Add a driver to a disposable copy. The synthetic sealed build stays untouched."""
    copy = site.parent / "exercise"
    shutil.copytree(site, copy, ignore=shutil.ignore_patterns("reader-manifest.json"))
    page = copy / "explore.html"
    entry = page.read_text(encoding="utf-8")
    page.write_text(entry.replace("</head>", '<script defer src="driver.js"></script></head>'), encoding="utf-8")
    (copy / "driver.js").write_text("""
const main = document.querySelector('main');
function inspect() {
 if (!main.dataset.ready) return;
 watched.disconnect();
 """ + script + """
}
const watched = new MutationObserver(inspect);
watched.observe(main,{attributes:true,attributeFilter:['data-ready']});
inspect();
""", encoding="utf-8")
    return copy


def comparison(site):
    dom = browser(site, "tests?q=X01&metric=frequency")
    links = re.findall(r'href="#(test\?[^"]+)"', dom.split('id="results">')[-1])
    link, = links
    return html.unescape(link)


def selection(dom):
    return sorted(re.findall(
        r'data-owner="selected" data-code="X01" data-source="([^"]+)" data-field="([^"]+)" data-metric="([^"]*)"',dom))


def journey(site, route, steps):
    """Run real navigations, checking the first completed render of each destination."""
    exercise = instrument(site, r"""
const one = selector => main.querySelector(selector);
const all = selector => [...main.querySelectorAll(selector)];
const go = action => new Promise(resolve => {
 const next = new MutationObserver(() => {
  if (!main.dataset.ready) return;
  next.disconnect();
  resolve();
 });
 next.observe(main,{attributes:true,attributeFilter:['data-ready']});
 if (typeof action === 'string') one(action).click();
 else action();
});
const type = value => {
 const input = one('#query');
 input.value = value;
 input.dispatchEvent(new Event('input',{bubbles:true}));
};
const check = (ok,reason) => {if (!ok) throw Error(reason)};
const timing = '.compare-card[data-source=Dawn] a[href="#time?source=Dawn"]';
const identity = el => ['code','source','field','metric'].map(k => el.dataset[k]);
const same = (left,right) => JSON.stringify(left) === JSON.stringify(right);
(async () => {
""" + steps + """
})().then(() => main.dataset.outcome = 'passed', err => main.dataset.outcome = err.message);
""")
    dom = browser(exercise, route)
    result = re.search(r'data-outcome="([^"]+)"', dom)
    return html.unescape(result[1]) if result else "navigation did not finish"


@unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
class StableNavigation(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_slow_previous_result_never_wins(self):
        site = build_sample(self.root, three())
        exercise = instrument(site, r"""
const stamp = window.evidenceIndex.decision.decision_sha256;
const fresh = '#test?code=X02&source=Dusk&field=Set&metric=&decision='+stamp;
const append = document.head.append.bind(document.head);
const delay = new Promise(resolve => {
 document.head.append = el => {
  if(el.src?.endsWith('/test-99.js'))resolve(el);
  else append(el);
 };
});
const ready = () => new Promise(resolve => {
 const m = new MutationObserver(()=>{
  if(main.dataset.ready==='test'){m.disconnect();resolve()}
 });
 m.observe(main,{attributes:true,attributeFilter:['data-ready']});
});
const valid = () => location.hash===fresh &&
 main.dataset.currentResults===JSON.stringify([[stamp,'X02','Dusk','Set','']]) &&
 main.querySelectorAll('[data-current-result]').length===1 &&
 main.querySelector('[data-current-result]').dataset.code==='X02' &&
 main.querySelectorAll('.compare-card[data-selected=yes]').length===1 &&
 main.querySelector('.compare-card[data-selected=yes]').dataset.code==='X02';
(async()=>{
 location.hash='#test?code=X01&source=Dawn&field=Rise&metric=frequency&decision='+stamp;
 const script=await delay;
 const newer=ready();location.hash=fresh;await newer;
 if(!valid())throw Error('Fresh result lost');
 await new Promise(resolve=>{script.addEventListener('load',resolve);append(script)});
 await new Promise(resolve=>setTimeout(resolve,80));
 if(!valid())throw Error('Late response overwrote active result');
 main.dataset.outcome='passed';
})().catch(err=>main.dataset.outcome=err.message);
""")
        # Give X01 a separate page only inside this disposable driver copy.
        folder = exercise / "parts"
        def part(name):
            return json.loads((folder / name).read_text(encoding="utf-8").split("(",1)[1].rsplit(")",1)[0])
        def save(name, value):
            (folder / name).write_text("window.evidencePart("+json.dumps(value)+");\n", encoding="utf-8")
        locator = part("locator.js")
        row, = [r for r in locator[2] if r[0]=="X01"]
        bucket = part(f"test-{row[1]}.js")
        row[1] = 99
        save("test-99.js",[bucket[0],"test-99",[r for r in bucket[2] if r[0]=="X01"]])
        save("locator.js",locator)
        dom = browser(exercise,"home")
        self.assertIn('data-outcome="passed"',dom)

    def test_qualified_field_wins_over_label(self):
        rows = three()
        rows["field-evidence"].reverse()
        for item in rows["field-evidence"]:
            if item["source_name"] == "Dusk" and item["column_name"] == "Set":
                item["display_name"] = "Dawn Rise"
        site = instrument(build_sample(self.root,rows), """
const input = document.getElementById('query'), out = document.getElementById('results');
const filter = document.getElementById('source');
let clicked = [];
out.addEventListener('click', event => {
 event.preventDefault();
 event.stopPropagation();
 clicked.push(event.target.closest('a').hash);
},true);
function check(q, wanted) {
 clicked = [];
 input.value = q;
 input.dispatchEvent(new Event('input'));
 input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
 const marked = Array.from(out.querySelectorAll('.direct-match a'), a => a.hash);
 if(JSON.stringify(clicked)!==JSON.stringify(wanted)||JSON.stringify(marked)!==JSON.stringify(wanted))
   throw Error('Wrong field identity');
}
const expected = ['#field?source=Dawn&field=Rise'];
for (const q of ['Dawn.Rise','dAwn.riSe','Dawn Rise','Rise']) check(q,expected);
for (const q of ['Dawn / Rise','Dawn.Rise?','Dawn:Rise']) check(q,[]);
filter.value = 'Dusk';
check('Dawn.Rise',[]);
filter.value = 'Dawn';
check('Dawn.Rise',expected);
main.dataset.qualified = 'passed';
""")
        self.assertIn('data-qualified="passed"',browser(site, "find"))

    def test_comparison_replays_only_on_its_own_build(self):
        rows = three()
        site = build_sample(self.root,rows)
        a = comparison(site)
        operations = rows["collection-outcomes"]
        by_id = [op["id"] for op in operations]
        i, j = by_id.index("Dawn"), by_id.index("Dusk")
        operations[i], operations[j] = operations[j], operations[i]
        other = self.root / "other"
        other.mkdir()
        reversed_site = build_sample(other,rows)
        b = comparison(reversed_site)
        wanted = [("Dawn","Rise","frequency"),("Noon","High","frequency")]
        for current, fresh, stale in [(site,a,b),(reversed_site,b,a)]:
            with self.subTest(current=current.name, link=fresh):
                self.assertEqual(selection(browser(current,fresh)),wanted)
                self.assertIn('data-ready="error"',browser(current,stale))
        cfg = self.root / "settings.json"
        settings = json.loads(cfg.read_bytes())
        settings["profile"]["title"] = "Alternate sky"
        alt = self.root / "alternate.json"
        alt.write_bytes(package.encode(settings).encode("utf-8"))
        archive, changed = self.root / "example.zip", self.root / "configured"
        build.build(archive,alt,changed,input_sha256=package.digest(archive),config_sha256=package.digest(alt))
        self.assertIn('data-ready="error"',browser(changed,a))

    def test_explicit_availability_cannot_acquire_a_breakdown(self):
        rows = three()
        frequency = build_sample(self.root, rows)
        rows["test-coverage"] = [r for r in rows["test-coverage"]
                                 if (r["table_name"], r["descriptor"]) != ("Dawn", "X01")]
        alternate = self.root / "alternate"
        alternate.mkdir()
        availability = build_sample(alternate, rows)
        rows["collection-outcomes"].reverse()
        reordered = self.root / "reordered"
        reordered.mkdir()
        same_metric = build_sample(reordered, rows)
        links = {}
        for site in (availability, frequency, same_metric):
            links[site], = result_links(site, source="Dawn", field="Rise", q="X01")
        for site, link in links.items():
            metric = "frequency" if site == frequency else ""
            self.assertEqual(selection(browser(site, link)), [("Dawn", "Rise", metric)])
            for other, stale in links.items():
                if site == other:
                    continue
                with self.subTest(current=site.parent.name, previous=other.parent.name):
                    doc = browser(site, stale)
                    self.assertEqual(selection(doc), [])
                    self.assertIn('data-ready="error"', doc)
            with self.subTest(metric=metric):
                self.assertEqual(parse_qs(link.split("?", 1)[1], keep_blank_values=True),
                                 dict(code=["X01"], source=["Dawn"], field=["Rise"], metric=[metric],
                                      decision=[decision(site)]))

    def test_selection_rejects_partial_mixed_duplicate_and_ambiguous_requests(self):
        site = build_sample(self.root, three())
        fresh, = result_links(site, q="X01", source="Dawn")
        browse = browser(site, "test?code=X01")
        self.assertIn('data-ready="test"', browse)
        self.assertEqual(selection(browse), [])
        malformed = ["test?code=X01&source=Dawn&field=Rise", fresh + "&owners=[]",
                     comparison(site) + "&decision=" + decision(site)]
        for key in ("code", "source", "field", "metric", "decision"):
            params = parse_qs(fresh.split("?", 1)[1], keep_blank_values=True)
            params.pop(key, None)
            malformed.extend([fresh + "&" + key + "=", "test?" + urlencode(params, doseq=True)])
        for i, link in enumerate(malformed):
            with self.subTest(case=i):
                self.assertIn('data-ready="error"', browser(site, link))
        # Duplicate the exact owner in a disposable transport to challenge the reader independently.
        copy = self.root / "ambiguous"
        shutil.copytree(site, copy, ignore=shutil.ignore_patterns("reader-manifest.json"))
        path = copy / "parts/test-0.js"
        payload = json.loads(path.read_text(encoding="utf-8").removeprefix("window.evidencePart(").removesuffix(");\n"))
        owners = next(x[2] for x in payload[2] if x[0] == "X01")
        owners.extend(list(owners))
        path.write_text("window.evidencePart(" + json.dumps(payload) + ");\n", encoding="utf-8")
        self.assertIn('data-ready="error"', browser(copy, fresh))

    def test_new_search_displaces_study_selection_and_preserves_exact_return(self):
        build_sample(self.root, three())
        archive, settings = self.root / "example.zip", self.root / "settings.json"
        config = json.loads(settings.read_bytes())
        config["guides"][0]["steps"][0]["links"].append(dict(label="Compare", descriptor="X01"))
        settings.write_text(package.encode(config), encoding="utf-8")
        site = self.root / "guided"
        build.build(archive, settings, site, input_sha256=package.digest(archive), config_sha256=package.digest(settings))
        self.assertEqual(journey(site, "studies?study=sky", """
await go('[data-step="1"] a[href="#test?code=X01"]');
await go(timing);
await go('a[href^="#find?source=Dawn"]');
one('#clear').click();
one('#source').value = 'Dusk';
one('#source').dispatchEvent(new Event('change'));
type('X02');
await go('#results .list a');
const trail = one('.trail').innerText;
check(!trail.includes('Selected result · X01'), 'stale selected result');
check(trail.includes('Selected result · X02 · Dusk · Set · Availability'), 'current selection missing');
const dusk = ['X02','Dusk','Set',''];
for (const selector of ['.compare-card[data-selected=yes]','[data-owner=selected]','[data-current-result]'])
 check(same(all(selector).map(identity),[dusk]),'conflicting owner');
check(same(identity(one('[data-restore=prior]')),['X01','Dawn','Rise','frequency']), 'wrong previous result');
check(!!one('[data-restore=list]') && !!one('[data-restore=study]'), 'missing one return');
await go('[data-restore=prior]');
check(document.activeElement===one(timing), 'wrong return focus');
check(!one('[data-current-result],[data-owner=selected]'), 'selected an unfiltered comparison');
"""), "passed")

    def test_direct_timing_binds_exact_measurement_and_not_just_source(self):
        site = build_sample(self.root, three())
        self.assertEqual(journey(site, "test?code=X01", """
await go(timing);
check(main.innerText.includes('Calendar evidence cannot establish sequence') &&
 main.innerText.includes('Epoch') && main.innerText.includes('treatment administration'), 'missing timing stop');
check(same(identity(one('[data-current-result]')),['X01','Dawn','Rise','frequency']), 'missing exact measurement');
check(!one('[data-restore=study]'), 'invented origin');
await go('[data-restore=result]');
check(document.activeElement===one(timing), 'wrong return target');
await go('.compare-card[data-source=Dusk] a[href="#time?source=Dusk"]');
check(main.innerText.includes('No source date selected') &&
 same(identity(one('[data-current-result]')),['X01','Dusk','Set','year']), 'wrong missing-date selection');
await go('a[href^="#find?source=Dusk"]');
check(!one('[data-current-result]'), 'list inherited a selection');
"""), "passed")

    def test_comparison_set_has_no_inferred_or_dropped_selection(self):
        site = build_sample(self.root, three())
        self.assertEqual(journey(site, comparison(site), """
const expected = [['X01','Dawn','Rise','frequency'],['X01','Noon','High','frequency']];
for (const selector of ['.compare-card[data-selected=yes]','[data-owner=selected]','[data-current-result]'])
 check(same(all(selector).map(identity).sort(),expected),'comparison member lost');
await go(timing);
check(same(all('[data-current-result]').map(identity),expected.slice(0,1)), 'timing not scoped');
await go('[data-restore=result]');
check(same(all('[data-current-result]').map(identity).sort(),expected), 'comparison collapsed on return');
"""), "passed")

    def test_history_identical_reference_addresses_restore_one_render_per_entry(self):
        site = build_sample(self.root, three())
        self.assertEqual(journey(site, "reference?full=1", """
if(one('#open-reference'))await go('#open-reference');
type('X01');
const first=history.state.filters;
one('details:has([data-system])').open=true;
await go('a[data-system=Fiction]');
one('#clear').click();
type('X02');
const second=history.state.filters;
check(first && second && first!==second && location.hash==='#reference?full=1', 'expected distinct handles');
let renders=0;
const observer=new MutationObserver(records=>renders+=records.filter(r=>r.oldValue===null).length);
observer.observe(main,{attributes:true,attributeOldValue:true,attributeFilter:['data-ready']});
async function move(direction,handle,code){
 const before=renders;
 await go(()=>history[direction]());
 check(history.state.filters===handle && one('#query').value===code && one('#system').value==='',
  'history and filters disagree');
 const links=all('#results .list a');
 check(links.length===1 && links[0].hash==='#test?code='+code, 'wrong released result');
 if(code==='X01')check(document.activeElement===links[0],'Back did not focus the exact released result');
 check(renders===before+1,'duplicate render');
}
await move('back',first,'X01');
await move('forward',second,'X02');
await move('back',first,'X01');
await go(()=>document.activeElement.click());
check(one('.intro')?.textContent==='X01','wrong opened result');
await go(()=>history.back());
await go(()=>history.forward());
check(one('.intro')?.textContent==='X01' && renders===6,'duplicate or stale navigation');
"""), "passed")

    def test_explicit_return_restores_snapshot_at_identical_address(self):
        site = build_sample(self.root, three())
        self.assertEqual(journey(site, "find", """
type('X01');
const original=history.state.filters;
await go('#results .list a');
await go('.compare-card[data-source=Dusk] a[href="#time?source=Dusk"]');
check(same(identity(one('[data-current-result]')),['X01','Dusk','Set','year']), 'wrong timing owner');
await go('a[href^="#find?source=Dusk"]');
one('#clear').click();
type('X02');
const edited=history.state.filters;
check(one('[data-restore=list]')?.hash===location.hash && location.hash==='#find', 'missing return');
await go('[data-restore=list]');
const returned=history.state.filters;
check(returned && returned!==original && returned!==edited,'return reused an editable entry');
check(one('#query').value==='X01' && !one('#source').value && !one('#kind').value &&
 all('#results .list a').length===1 && one('#results .list a').hash==='#test?code=X01' &&
 document.activeElement===one('#results .list a'),'filtered return lost');
check(!one('[data-current-result]'),'invented selection');
await go(()=>history.back());
check(history.state.filters===edited && one('#query').value==='X02' &&
 document.activeElement===one('[data-restore=list]'),'edited selection lost');
await go(()=>history.forward());
check(history.state.filters===returned && one('#query').value==='X01','return lost on Forward');
await go(()=>document.activeElement.click());
check(same(identity(one('.compare-card[data-source=Dusk]')),['X01','Dusk','Set','year']), 'wrong reopened metric');
"""), "passed")

    def test_typing_does_not_evict_or_rewrite_an_earlier_search(self):
        site = build_sample(self.root, three())
        self.assertEqual(journey(site, "find", """
type('Dawn.Rise');
await go('#results .list a');
await go('[data-restore=list]');
for (let i=0;i<100;i++) type('invented'+i);
check(!(location.href + JSON.stringify(history.state)).includes('invented'), 'search persisted');
await go(() => history.back());
await go(() => history.back());
check(one('#query')?.value==='Dawn.Rise' && all('#results .list a').length===1, 'earlier search widened');
check(document.activeElement===one('#results .list a'), 'earlier focus lost');
await go(() => history.forward());
await go(() => history.forward());
check(one('#query')?.value==='invented99', 'later search lost');
"""), "passed")

    def test_live_handle_cannot_be_replayed_with_another_source(self):
        site = build_sample(self.root, three())
        self.assertEqual(journey(site, "find?source=Dawn", """
type('X01');
const saved=history.state;
await go(()=>{location.hash='practice'});
await go(()=>{
 history.replaceState(saved,'','#find?source=Dusk');
 dispatchEvent(new PopStateEvent('popstate',{state:saved}));
 dispatchEvent(new HashChangeEvent('hashchange'));
});
check(main.dataset.ready==='expired' && one('[data-reselect]') && !one('#results,#query'),
 'a live handle accepted another source');
await go('[data-reselect]');
check(!one('#query').value && !one('#source').value,'unexpected reselection');
await go(()=>{
 history.replaceState({journey:'expired'},'','#test?code=X01');
 dispatchEvent(new PopStateEvent('popstate',{state:history.state}));
});
check(main.dataset.ready==='expired' && !one('.compare-card'),'expired journey showed evidence');
await go('[data-reselect]');
check(main.dataset.ready==='find' && !one('#query').value,'expired result did not restart safely');
"""), "passed")

    def test_expired_filters_require_an_explicit_restart(self):
        site = build_sample(self.root, three())
        self.assertEqual(journey(site, "find", """
type('Dawn.Rise');
const saved = history.state;
for (let i=0;i<50;i++) await go(() => {location.hash=i%2?'practice':'oversight'});
// Revisit a genuine, evicted history handle without depending on the browser's history depth.
await go(() => {
 history.replaceState(saved,'','#find');
 dispatchEvent(new HashChangeEvent('hashchange'));
});
check(main.innerText.includes('Selection expired. Choose the filters again.') &&
 !one('#results,#query'), 'expired filter silently widened');
await go('[data-reselect]');
type('Dusk.Set');
check(all('#results .list a').length===1 && one('#results .list a').hash==='#field?source=Dusk&field=Set',
 'cannot reselect');
"""), "passed")

    def test_partial_or_ambiguous_owner_requests_are_rejected(self):
        site = build_sample(self.root,three())
        fresh = comparison(site)
        subset = json.loads(parse_qs(fresh.split("?",1)[1], keep_blank_values=True)["owners"][0])
        self.assertIn('data-ready="error"',browser(site,"test?code=X01&owners=%5B0%2C6%5D"))
        stamp, code, owners = subset
        for bad in ([owners[0],owners[0]], [owners[0],["Echo","Rise","frequency"]],
                    [owners[0],["Noon","High","year"]], owners[:1]):
            with self.subTest(bad=bad):
                link = "test?" + urlencode(dict(code=code, owners=json.dumps([stamp,code,bad])))
                self.assertIn('data-ready="error"',browser(site,link))
        for bad in ("&source=Dawn","&code=X02","&owners=[]"):
            self.assertIn('data-ready="error"',browser(site,fresh+bad))

    def test_query_erased_before_invalid_filters_and_route_errors(self):
        site = instrument(build_sample(self.root,three()), """
const seen = () => (location.href+JSON.stringify(history.state)).includes('invented-text');
const field = document.getElementById('query');
if (seen()) throw Error('Incoming text retained');
if (main.dataset.ready==='tests') {
 if (field.value!=='invented-text') throw Error('Valid search not applied');
 field.value = 'typed-invented-text';
 field.dispatchEvent(new Event('input'));
 if (seen()) throw Error('Typed text retained');
}
main.dataset.scrub = 'passed';
""")
        for route, status in (("tests?q=invented-text&source=Dawn","tests"),
                              ("tests?source=unknown&q=invented-text","error"),
                              ("unknown?x=y&%71=invented-text","error"),
                              ("test?code=X01&owners=bad&q=invented-text","error"),
                              ("tests?source=unknown?q=invented-text","error")):
            with self.subTest(route=route):
                dom = browser(site,route)
                self.assertIn('data-ready="'+status+'"',dom)
                self.assertIn('data-scrub="passed"',dom)

    def test_search_component_erased_even_if_history_throws_or_index_missing(self):
        site = instrument(build_sample(self.root, three()), """
if (!location.search && !location.href.includes('fiction-canary') &&
    !JSON.stringify(history.state).includes('fiction-canary')) main.dataset.private = 'clean';
""")
        query = "%71=fiction-canary&filter=fiction-canary&qaSearch=fiction-canary"
        def verify(route, status):
            doc = browser(site, route, query=query)
            self.assertIn('data-ready="' + status + '"', doc)
            self.assertIn('data-private="clean"', doc)
            return doc

        with self.subTest(case="combined"):
            self.assertIn("Dawn", verify("source?source=Dawn&g=fiction-canary", "source"))
        with self.subTest(case="unknown"):
            verify("unknown?search=fiction-canary", "error")
        page = site / "explore.html"
        page.write_text(page.read_text(encoding="utf-8").replace("<head>", '<head><script src="file.js"></script>'),
                        encoding="utf-8")
        (site / "file.js").write_text("""
if (location.search) history.replaceState = () => { throw new DOMException('File history blocked'); };
""", encoding="utf-8")
        with self.subTest(case="file fallback"):
            self.assertIn('data-time-source="Dawn"', verify("time?source=Dawn", "time"))
        (site / "reader-index.js").write_text("", encoding="utf-8")
        with self.subTest(case="missing index"):
            self.assertIn("matching index", verify("find?q=fiction-canary", "error"))

    def test_out_of_order_scripts_cannot_claim_retry(self):
        # Execute the real loader with deterministic timers and distinct script identities.
        script = (Path(__file__).resolve().parents[1]/"web/reader.js").read_text(encoding="utf-8")
        loader = script[script.index("const cache=new Map()"):script.index("const all=async")]
        (self.root/"explore.html").write_text('<html><body><script src="driver.js"></script></body></html>',encoding="utf-8")
        (self.root/"driver.js").write_text("""
async function trial(late,final) {
 const timers=[], attempts=[], X={identity:['sky','edition','revision'],decision:{decision_sha256:'a'.repeat(64)}};
 const setTimeout=fn=>timers.push(fn)-1, clearTimeout=i=>timers[i]=null;
 const window={}, document={createElement:()=>({remove(){}}),head:{append:s=>attempts.push(s)}};
 """ + loader + """
 function deliver(index,item) {
  document.currentScript=attempts[index];
  window.evidencePart([[...X.identity,X.decision.decision_sha256],'sky',item]);
  document.currentScript=null;
 }
 const expired=load('sky').catch(()=>true);
 timers[0]();
 await expired;
 let observed='pending';
 load('sky').then(data=>observed=data,()=>observed='failed');
 if(late==='error')attempts[0].onerror();
 if(late==='success'){
  try {deliver(0,'expired')} catch {}
  attempts[0].onload();
 }
 if(final==='success'){deliver(1,'current');attempts[1].onload()}
 else timers[1]();
 await Promise.resolve();
 if(observed!==(final==='success'?'current':'failed'))throw Error('Retry lost or misbound');
 if(final==='success' && await load('sky')!=='current')throw Error('Stale cache');
}
(async()=>{
 for(const late of ['none','error','success'])
  for(const final of ['success','timeout'])await trial(late,final);
 document.body.dataset.retry='passed';
})();
""",encoding="utf-8")
        self.assertIn('data-retry="passed"',browser(self.root,""))


if __name__ == "__main__":
    unittest.main()
