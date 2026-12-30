"""Fictional questions, releases and source comparisons in the local browser."""
import os
from pathlib import Path
import tempfile
import unittest

from test_owners import browser, build_sample, fictional_rows


@unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
class Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.site = build_sample(Path(scratch.name), fictional_rows())

    def page(self, route):
        page = browser(self.site, route)
        self.assertIn('data-ready="' + route.split('?')[0] + '"', page[:4200])
        return page.split('<main')[1].split('</main>')[0]

    def test_home_opens_question_and_domain(self):
        page = self.page('home')
        self.assertIn('id="home-query"', page)
        self.assertIn('href="#studies?study=sky"', page)
        self.assertIn('href="#matrix"', page)
        self.assertIn('Dawn-sky', page)
        self.assertIn('href="#practice"', page)

    def test_candidate_year_is_never_an_observation(self):
        page = self.page('matrix')
        self.assertIn('data-year="2041" data-state="candidate"', page)
        self.assertNotIn('data-year="2041" data-state="observed"', page)
        self.assertIn('Dusk', page)

    def test_comparison_precedes_details_and_names_fields(self):
        page = self.page('test?code=X01')
        first = page.index('id="comparison"')
        last = page.index('data-owner="source"')
        self.assertLess(first, last)
        for label in ('Dawn', 'Rise', 'Set', 'Dusk', 'Eligible', 'Distinct people',
                      'Recorded', 'Parsed', 'Specimen', 'Timing', 'Stored unit'):
            self.assertIn(label, page[first:last])
        self.assertIn('href="#time?source=Dawn"', page)
        cards = page[first:last].split('<article class="compare-card"')[1:]
        self.assertEqual(len(cards), 2)
        for card in cards:
            # Desktop opens the disclosure. Its open attribute changes the tag.
            lead, extra = card.split('<details', 1)
            self.assertTrue(extra.startswith(('>', ' open=')))
            self.assertIn('class="result-summary"', lead)
            for text in ('40 people', '80 records', 'Numeric coverage unverified', 'Timing unverified',
                         'Check treatment timing for', 'data-evidence=', 'availability'):
                self.assertIn(text,lead)
            self.assertNotIn('960 people',lead)
            self.assertIn('Whole source',extra)
            self.assertIn('<caption',extra)

    def test_guide_has_step_navigation_and_limits(self):
        page = self.page('studies?study=sky')
        self.assertIn('data-step="1"', page)
        self.assertIn('data-jump="1"', page)
        self.assertIn('Dawn.Epoch', page)

    def test_reference_groups_only_documented_systems(self):
        page = self.page('reference?full=1')
        self.assertIn('data-system="Fiction"', page)
        self.assertIn('Star X01', page)
        self.assertIn('Reference only', page)

    def test_practice_runs_without_released_sources(self):
        page = self.page('practice')
        self.assertIn('data-exercise', page)
        self.assertIn('id="practice-result"', page)
        self.assertNotIn('Dawn', page)


if __name__ == '__main__':
    unittest.main()
