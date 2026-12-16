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
from test_owners import browser, build_sample, build, package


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


@unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
class StableNavigation(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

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

    def test_partial_or_ambiguous_owner_requests_are_rejected(self):
        site = build_sample(self.root,three())
        fresh = comparison(site)
        subset = json.loads(parse_qs(fresh.split("?",1)[1])["owners"][0])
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
