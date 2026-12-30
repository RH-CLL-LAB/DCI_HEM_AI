"""Clinical directory and field meaning, exercised on the invented sky atlas."""
from pathlib import Path
import tempfile
import unittest
import os
from urllib.parse import urlencode

from test_owners import browser, build_sample, fictional_rows


@unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
class DiscoveryJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.site = build_sample(Path(temp.name), fictional_rows())

    def test_unicode_never_becomes_a_different_identity(self):
        for term in ("Rise α","Rise β","Star X02 β","Rise −β","Rise ㎎"):
            with self.subTest(query=term):
                page = browser(self.site, "find?"+urlencode({"q":term})).split('id="results">')[1]
                self.assertIn("0 matches",page)
                self.assertNotIn("direct-match",page)

    def test_search_distinguishes_existence_and_observations(self):
        page = browser(self.site, "find?q=Dawn.Rise")
        self.assertIn("Sources, fields and measurements",page)
        self.assertIn("Availability assessed",page)
        page = browser(self.site, "find?q=X01")
        self.assertIn("Descriptor observations confirmed",page)

    def test_compact_navigation(self):
        page = browser(self.site, "home")
        primary = page.split('aria-label="Explore evidence">')[1].split('</nav>')[0]
        self.assertEqual(primary.count('<a '),5)
        for label in ('Home','Diseases','Clinical data','Studies','Review'):
            self.assertIn('>'+label+'</a>',primary)
        self.assertIn('Browse sources and fields',page)

    def test_inventory_and_record_bar(self):
        page = browser(self.site, "find?kind=Field")
        self.assertIn('id="field-preview"',page)
        page = browser(self.site, "field?source=Dawn&field=Rise")
        self.assertIn('Recorded rows in Dawn.Rise',page)
        self.assertIn('1,920 of 1,920',page)


if __name__ == "__main__":
    unittest.main()
