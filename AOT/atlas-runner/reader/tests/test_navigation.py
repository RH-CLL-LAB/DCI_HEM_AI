"""Fictional owner collisions and incomplete releases."""
import html
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from test_owners import browser, build_sample, fictional_rows


def three():
    rows = fictional_rows()
    for table in rows.values():
        for item in list(table):
            serialized = json.dumps(item)
            if 'Dusk' in serialized:
                table.append(json.loads(serialized.replace('Dusk','Noon').replace('Set','High')))
    for row in rows['test-coverage']:
        if row['table_name']=='Noon' and row['descriptor']=='X01':
            row.update(metric='frequency',group_value='2_to_4')
    return rows


@unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
class Navigation(unittest.TestCase):
    def test_comparison_preserves_subset(self):
        for reverse in (False, True):
            with tempfile.TemporaryDirectory() as work:
                rows = three()
                if reverse:
                    for table in rows.values():
                        table.reverse()
                site = build_sample(Path(work),rows)
                results = browser(site,'tests?metric=frequency&q=X01').split('id="results"')[-1]
                target = html.unescape(re.search(r'href="#(test\?[^"]+)"',results)[1])
                doc = browser(site,target)
                self.assertEqual(sorted(re.findall(r'data-owner="selected" data-code="X01" data-source="([^"]+)"',doc)),
                                 ['Dawn','Noon'])
                self.assertEqual(doc.count('data-owner="comparison"'),1)
                self.assertIn('data-ready="error"',browser(site,target+'&source=Dusk'))

    def test_safe_practice_and_study_context(self):
        with tempfile.TemporaryDirectory() as work:
            site=build_sample(Path(work),three())
            example=browser(site,'practice')
            self.assertTrue('data-ready="practice"' in example)
            self.assertIn('Fictional practice',example)
            self.assertNotIn('Dawn',example.split('<main')[-1].split('</main>')[0])
            study=browser(site,'studies?study=sky')
            self.assertIn('Dawn.Epoch',study)
            self.assertIn('Assessment and release',study)
            self.assertIn('Source records',study)

    def test_skip_target_and_wrong_decision(self):
        with tempfile.TemporaryDirectory() as work:
            site=build_sample(Path(work),three())
            self.assertIn('data-ready="find"',browser(site,'content'))
            path=site/'parts/source-list.js'
            data=path.read_text(encoding="utf-8")
            claim=json.loads(data[len('window.evidencePart('):-3])[0]
            self.assertEqual(len(claim),4)
            path.write_text(data.replace(claim[3],'0'*64),encoding='utf-8')
            self.assertIn('data-ready="error"',browser(site,'find'))
