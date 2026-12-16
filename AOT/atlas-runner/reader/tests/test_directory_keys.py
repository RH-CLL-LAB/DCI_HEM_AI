"""Exercise ordinary directory keyboard events on an instrumented fictional copy."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from test_build import build, package, sample
from test_owners import browser
from test_qualified import policy


# The test records the actual target chosen by the reader without following
# the link. Ordinary navigation, Back and focus are checked in deployment QA.
DRIVER = r"""
const exercise=()=>{
 const main=document.querySelector('main');
 if(!main.dataset.ready)return;
 observer.disconnect();
 const input=document.querySelector('#query');
 if(!input)throw Error('Missing query control');
 const out=document.querySelector('#results');
 const hits=[];
 out.addEventListener('click',ev=>{
   ev.preventDefault();ev.stopPropagation();
   hits.push(ev.target.closest('a')?.hash);
 },true);
 function run(query){
  input.focus();input.value=query;
  input.dispatchEvent(new Event('input',{bubbles:true}));
  hits.length=0;
  input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}));
 }
 const named=['find','tests','reference'].includes(main.dataset.ready);
 const subject=named?'grove':'Oak';
 for(const suffix of [' -marker',' -[marker]',' -“marker”',' ‑marker',' —marker',
    ' −marker',' <> marker',' ≠ marker',' != marker',' ¬marker',' !marker',
    ' - (marker)',' marker (-)',' marker (+)',' <marker',' －marker',
    ' non-marker',' not marker',' without marker',' −',' -',' \u200b-marker']){
  run(subject+suffix);
  if(hits.length||out.querySelector('.list a,.direct-match')||
    !out.textContent.includes('Clarify your search')||document.activeElement!==input)
    throw Error('Excluded input changed navigation');
 }
 run('-'+subject);
 if(hits.length||!out.textContent.includes('Clarify your search'))throw Error('Leading minus');
 for(const q of ['', 'o', 'unrelated invented phrase']){
   run(q);
   if(hits.length||location.href.includes('unrelated')||JSON.stringify(history.state).includes('unrelated'))
     throw Error('Speculative navigation or retained search');
 }
 if(named){
   for(const q of ['grove / marker','grove/marker','grove (marker?)','grove (marker)',
                   'grove marker?','grove or marker','grove eller marker','X001?','X001/','X001 &']){
    run(q);
    if(hits.length||out.querySelector('.direct-match')||!out.textContent.includes('Clarify your search'))
      throw Error('Ambiguous query selected a result');
   }
   run('grove mL/min');
   if(!out.textContent.includes('Two meanings')||hits.length)throw Error('Unit was treated as a choice');
   if(main.dataset.ready!=='reference'){
    function signature(query){
     run(query);
     if(hits.length||out.querySelector('.direct-match'))throw Error('Specimen cannot select a direct match');
     return Array.from(out.querySelectorAll('.list a'),a=>a.hash).join('|');
    }
    const short=signature('bud wood');
    if(!short.includes('X001')||signature('bud in wood')!==short||signature('bud i timber')!==short)
      throw Error('Reviewed connector changed the results');
    for(const invalid of ['bud of wood','bud in in wood','bud in oak','bud wood in','in bud wood']){
     if(signature(invalid))throw Error('Unapproved phrase broadened the search');
    }
   }
   run('grove-oak');
   if(!out.textContent.includes('Two meanings'))throw Error('Internal hyphen');
   for(const positive of ['grove marker','X001']){
    run(positive);
    if(main.dataset.ready==='reference'){
     if(hits.length)throw Error('Reference auto-navigation');
    }else if(hits.length!==1||!hits[0].includes('code=X001'))throw Error('Positive lost');
   }
 }
 main.dataset.keyboard='passed';
};
const observer=new MutationObserver(exercise);
observer.observe(document.querySelector('main'),{attributes:true,attributeFilter:['data-ready']});
exercise();
"""


class DirectoryKeys(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
    def test_polarity_and_enter(self):
        with tempfile.TemporaryDirectory() as work:
            args = sample(Path(work) / "mock")
            path = args["settings"]
            config = json.loads(path.read_bytes())
            config["profile"]["labels"]["X001"] = "Grove marker"
            config["profile"]["aliases"]["X001"] = "Wood"
            config["discovery"] = policy()
            config["discovery"]["rules"][2]["terms"] = ["Grove marker"]
            config["discovery"]["rules"][2]["connectors"] = [["in", "wood"], ["i", "timber"]]
            config["discovery"]["slashUnits"] = ["mL/min"]
            path.write_bytes(package.encode(config).encode("utf-8"))
            pin = build.build(**dict(args, config_sha256=package.digest(path)))
            page = Path(work) / "browser"
            shutil.copytree(args["output"], page, ignore=shutil.ignore_patterns("reader-manifest.json"))
            entry = page / "explore.html"
            entry.write_text(entry.read_text(encoding="utf-8").replace(
                "</head>", '<script defer src="exercise.js"></script></head>'), encoding="utf-8")
            (page / "exercise.js").write_text(DRIVER, encoding="utf-8")
            for view in ("find", "tests", "reference?full=1", "checks", "review", "resources", "sources", "time"):
                with self.subTest(view=view):
                    dom = browser(page, view)
                    self.assertTrue('data-keyboard="passed"' in dom, view)
            package.verify_tree(args["output"], pin=pin)


if __name__ == "__main__":
    unittest.main()
