"""Fictional catalogue, calendar and directional relationship journeys."""
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from test_build import build, package, sample
from test_consistency import candidate
from test_interop import coverage
from test_owners import browser


def example(failed=False):
    rows = coverage([10] * 16)
    rows['resource-guide'][0].update(label='Leaf register', domain='Botany', role='Seasonal variation')
    rows['resource-guide'][1].update(label='Wood register', domain='Ecology', role='Growth cycles')
    rows['source-evidence'][0].update(year_evidence='released_years', overlap_caveat='Possible repeated forms')
    for r in rows['source-evidence'] + rows['field-evidence']:
        if r['source_name'] == 'Oak':
            r.update(domain='Botany', overlap_caveat='Possible repeated forms')
        else:
            r.update(domain='Ecology', date_column='When')
    rows['field-evidence'][2]['display_name'] = 'Oak.Prøve'
    rows['source-evidence'][1]['n_cols'] = 2
    rows['field-evidence'].append(dict(rows['field-evidence'][2], column_name='When', display_name='Recorded',
                                       registry_summary_status='', registry_denominator='', distribution_denominator=''))
    rows['atlas_temporal_coverage'][1]['date_column'] = 'When'
    rows['atlas_coverage_status'].append(dict(rows['atlas_coverage_status'][0], table_name='oak',
                                              release_status='budget_skipped', collection_status='budget_skipped'))
    timeline = candidate(160)
    check = timeline['collection-outcomes'][-1]
    rows['collection-outcomes'].extend([check, dict(check, id='annual', module='annual',
                                                    review='timing_unconfirmed', screen='withheld')])
    rows['aggregate-products'].append(dict(timeline['aggregate-products'][-1], group_value='2027'))
    for table in rows.values():
        for item in table:
            for key in ('date_column', 'column_name', 'field'):
                if item.get(key) == 'When':
                    item[key] = 'Event_When'
    if failed:
        pair = rows['relationship-coverage'][0]
        pair.update(status='query_failed', cardinality='unassessed')
        for field in ('people_left', 'people_right', 'shared', 'only_left', 'only_right',
                      'coverage_left', 'coverage_right'):
            pair.pop(field)
    return rows


def build_example(path, *, failed=False, withdrawn=False):
    args = sample(path, example(failed))
    config = json.loads(args['settings'].read_bytes())
    config['synonyms'] = [
        dict(source='Oak', field='Prøve', terms=['leaf count', 'bladantal', 'canopy'] +
             ([] if withdrawn else ['frond'])),
        dict(source='oak', field='Flag', terms=['canopy'])]
    args['settings'].write_text(package.encode(config), encoding='utf-8')
    pin = build.build(**dict(args, config_sha256=package.digest(args['settings'])), review_only=True)
    package.verify_tree(args['output'], pin=pin)
    return args['output']


# The sealed site stays unchanged. Record behaviour from its separate test copy.
DRIVER = r"""
const main=document.querySelector('main');
const $=q=>main.querySelector(q);
const type=(control,value)=>{
 control.value=value;
 control.dispatchEvent(new Event('input',{bubbles:true}));
};
async function lookup(value,domain=''){
 const query=$('#catalogue-filter'), select=$('#catalogue-domain');
 if(!query||!select)return {};
 select.value=domain;select.dispatchEvent(new Event('change',{bubbles:true}));
 type(query,value);
 for(let i=0;i<60&&$('.atlas-catalogue [aria-busy=true]');i++)
  await new Promise(resolve=>setTimeout(resolve,20));
 const root=$('.domain-list');
 const visible=s=>[...root.querySelectorAll(s)].filter(t=>t.getClientRects().length);
 return {resources:visible(':scope > details > details > summary').map(s=>s.textContent),
         opened:root.querySelectorAll(':scope > details > details[open]').length,
         fields:visible('a[href^="#field?"]').map(a=>a.hash),
         status:$('.atlas-catalogue [role=status]')?.innerText,
         leaked:location.href.includes(value)||JSON.stringify(history.state).includes(value),
         body:root.innerText};
}
async function inspect(){
 if(!main.dataset.ready)return;
 observer.disconnect();
 const results={};
 if(['home','landscape'].includes(main.dataset.ready)){
  for(const term of ['leaf count','bladantal','Oak.Prøve','canopy','frond','canopy -leaf','lost phrase','growth cycles'])
   results[term]=await lookup(term);
  results.scoped=await lookup('canopy','Ecology');
  results.conflict=await lookup('Oak.Prøve','Ecology');
 }else if(main.dataset.ready==='matrix'){
  const rows=[...main.querySelectorAll('#calendar tbody tr')];
  results.rows=rows.map(row=>{
   const first=row.querySelector('td[tabindex="0"]');
   first?.focus();
   first?.dispatchEvent(new KeyboardEvent('keydown',{key:'End',bubbles:true,cancelable:true}));
   const last=row.querySelector('td:last-child');
   const headers=(last.getAttribute('headers')||'').split(' ').map(id=>document.getElementById(id));
   const bounds=last.closest('.scroll').getBoundingClientRect();
   const rect=last.getBoundingClientRect(), heading=headers[0]?.getBoundingClientRect();
   const stacked=matchMedia('(max-width:760px)').matches;
   return {id:JSON.parse(row.dataset.context||'null'), cells:row.querySelectorAll('td').length,
           title:row.querySelector('th[scope=row]')?.innerText, last:last.innerText,
           focused:document.activeElement===last,
           stacked,label:last.getAttribute('aria-label'),
           visible:rect.right<=bounds.right+1&&rect.bottom<=bounds.bottom+1&&
            heading?.top>=bounds.top-1&&heading.left>=bounds.left-1&&
            (stacked?rect.top>=heading.bottom-1:rect.left>=heading.right-1),
           headers:headers.map(h=>[h?.scope,h?.innerText])};
  });
  for(const term of ['Oak.Event_When','nonexistent date']){
   type($('#year-filter'),term);
   results[term]={rows:main.querySelectorAll('#calendar tbody tr').length,
      status:main.querySelector('[role=status]')?.innerText,
      leaked:location.href.includes(term)||JSON.stringify(history.state).includes(term)};
  }
 }
 main.dataset.probe=JSON.stringify(results);
}
const observer=new MutationObserver(inspect);
observer.observe(main,{attributes:true,attributeFilter:['data-ready']});
inspect();
"""


@unittest.skipUnless(os.environ.get('READER_TEST_CHROME'), 'Needs a local browser')
class Landscape(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        root = Path(work.name)
        cls.original = build_example(root / 'initial')
        cls.failed = build_example(root / 'revised', failed=True, withdrawn=True)
        cls.probes = {}
        for site in (cls.original, cls.failed):
            probe = site.parent / 'probe'
            shutil.copytree(site, probe, ignore=shutil.ignore_patterns('reader-manifest.json'))
            entry = probe / 'explore.html'
            entry.write_text(entry.read_text(encoding='utf-8').replace(
                '</head>', '<script defer src="probe.js"></script></head>'), encoding='utf-8')
            (probe / 'probe.js').write_text(DRIVER, encoding='utf-8')
            cls.probes[site] = probe
        cls.results = {}

    def test_calendar_source_is_exact(self):
        for source, other in (("Oak","oak"),("oak","Oak")):
            doc = browser(self.original,"matrix?source="+source)
            self.assertTrue('data-ready="matrix"' in doc)
            self.assertTrue("Source calendar · "+source in doc)
            self.assertTrue("does not identify a disease cohort" in doc)
            body = doc.split('id="calendar">')[-1].split('</main>')[0]
            self.assertTrue('href="#time?source='+source+'"' in body)
            self.assertFalse('href="#time?source='+other+'"' in body)
        self.assertTrue('data-ready="error"' in browser(self.original,'matrix?source=OAK'))
        self.assertTrue('Global calendar' in browser(self.original,'matrix'))

    def inspect(self, route, site=None, width=None):
        site = site or self.original
        if (site, route, width) not in self.results:
            if width:
                with tempfile.TemporaryDirectory() as profile:
                    command = [os.environ['READER_TEST_CHROME'], '--headless=new', '--no-first-run',
                               '--no-default-browser-check', '--disable-sync', '--disable-background-networking',
                               '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND',
                               '--no-proxy-server', '--disable-gpu', '--user-data-dir=' + profile,
                               f'--window-size={width},820', '--virtual-time-budget=3000', '--dump-dom',
                               (self.probes[site] / 'explore.html').as_uri() + '#' + route]
                    result = subprocess.run(command, capture_output=True, timeout=40, check=True,
                                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                    page = result.stdout.decode('utf-8')
            else:
                page = browser(self.probes[site], route)
            self.assertIn('data-ready="' + route + '"', page[:4200])
            match = re.search(r'data-probe="([^"]*)"', page)
            self.assertIsNotNone(match, 'Browser exercise did not finish')
            self.results[site, route, width] = json.loads(html.unescape(match[1]))
        return self.results[site, route, width]

    def test_exact_owner_beats_alias_and_two_languages_find_same_field(self):
        for route in ['home', 'landscape']:
            for name in ['leaf count', 'bladantal', 'Oak.Prøve']:
                with self.subTest(route=route, name=name):
                    result = self.inspect(route)[name]
                    self.assertEqual(result.get('resources'), ['Leaf register'])
                    self.assertIn('#field?source=Oak&field=Pr%C3%B8ve', result['fields'])
                    for cue in ('Seasonal variation', 'Fictional observation', '80', 'Possible repeated forms'):
                        self.assertIn(cue, result['body'])
                    self.assertFalse(result['leaked'])

    def test_ambiguous_search_requires_choice_and_domain_cannot_change_exact_owner(self):
        results = self.inspect('landscape')
        self.assertCountEqual(results['canopy'].get('resources', []), ['Leaf register', 'Wood register'])
        self.assertEqual(results['canopy']['opened'], 0)
        self.assertRegex(results['canopy']['status'], r'(?i)choose')
        self.assertEqual(results['scoped']['resources'], ['Wood register'])
        self.assertIn('#field?source=oak&field=Flag', results['scoped']['fields'])
        self.assertEqual(results['conflict']['resources'], [])
        self.assertEqual(results['canopy -leaf']['resources'], [])
        self.assertEqual(results['growth cycles']['resources'], ['Wood register'])

    def test_withdrawn_synonym_and_empty_result_do_not_match(self):
        self.assertEqual(self.inspect('landscape')['frond'].get('resources'), ['Leaf register'])
        for name in ['frond', 'lost phrase']:
            result = self.inspect('landscape', self.failed)[name]
            self.assertEqual(result['resources'], [])
            self.assertRegex(result['status'], r'(?i)no match|0 resource')
            self.assertFalse(result['leaked'])

    def test_last_year_retains_exact_assessment_and_owner(self):
        for width in (320, 1280):
            with self.subTest(width=width):
                self.check_calendar(width)

    def check_calendar(self, width):
        rows = self.inspect('matrix', width=width)['rows']
        self.assertEqual(len(rows), 4)
        for row, (source, kind, state, last) in zip(rows, [
                ('Oak', 'primary', 'published', 'Observed'),
                ('Oak', 'candidate', 'screened', 'Candidate'),
                ('Oak', 'annual', 'withheld', 'Unknown'),
                ('oak', 'primary', 'budget_skipped', 'Unknown')], strict=True):
            with self.subTest(kind=kind, source=source):
                self.assertEqual(row['id'], [source, 'Event_When', kind, state])
                self.assertEqual(row['cells'], 16)
                self.assertTrue(row['focused'])
                self.assertEqual(row['stacked'], width == 320)
                self.assertTrue(row['visible'], 'Focused year or row heading is hidden')
                self.assertIn('Event_When', row['label'])
                if row['stacked']:
                    self.assertIn('2027', row['last'])
                self.assertIn(last, row['last'])
                self.assertIn(source, row['title'])
                self.assertRegex(row['title'], r'\sEvent_When\s')
                self.assertIn(kind, row['title'].lower())
                self.assertIn(state.split('_')[-1], row['title'].lower())
                self.assertEqual(row['headers'], [['row', row['title']], ['col', '2027']])

    def test_calendar_filter_announces_matches_and_empty_result_privately(self):
        result = self.inspect('matrix')
        self.assertEqual(result['Oak.Event_When']['rows'], 3)
        self.assertRegex(result['Oak.Event_When']['status'], r'3 assessments')
        self.assertEqual(result['nonexistent date']['rows'], 0)
        self.assertRegex(result['nonexistent date']['status'], r'(?i)no match|0 assessment')
        self.assertFalse(result['nonexistent date']['leaked'])

    def test_bars_name_both_populations_in_direction_and_use_pair_denominators(self):
        page = browser(self.original, 'links?pair=comparison')
        self.assertIn('data-ready="links"', page[:4200])
        labels = re.findall(r'<progress[^>]*aria-label="([^"]+)"', page)
        self.assertEqual(len(labels), 2)
        for raw, source, target, total, pct in [
                (labels[0], 'Leaf register', 'Wood register', 80, 50),
                (labels[1], 'Wood register', 'Leaf register', 100, 40)]:
            label = html.unescape(raw)
            self.assertIn(source, label)
            self.assertIn(target, label)
            self.assertLess(label.index(source), label.index(target))
            self.assertIn('all time', label.lower())
            self.assertIn(f'40 of {total} people', label)
            self.assertIn(f'{pct}.00%', label)
            self.assertIn(f'40 of {total} people · <b>{pct}.00%</b>', page)

    def test_failed_comparison_has_neutral_explanation_without_bars_or_zero(self):
        page = browser(self.failed, 'links?pair=comparison')
        self.assertIn('data-ready="links"', page[:4200])
        self.assertRegex(page, r'class="tag neutral"[^>]*>[^<]*query failed')
        self.assertIn('comparison query failed', page)
        self.assertNotIn('<progress', page)
        self.assertNotIn('0.00%', page)
        self.assertNotIn('>published<', page)


if __name__ == '__main__':
    unittest.main()
