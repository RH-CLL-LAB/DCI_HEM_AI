"""Check the exact scope of the published DK-PATO clarification without writing a release."""
import unittest
from compile_reference import read_csv
from project_display import apply_decision, CODES, PATH, R2, PROJECT


class MarkerDecision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = list(read_csv(R2 / "definitions.csv"))
        cls.pair = {row["code"]: row for row in cls.prior
                    if row["system"] == PATH and row["code"] in CODES}

    def test_release(self):
        actual = list(apply_decision(self.prior))
        self.assertEqual(len(actual), 46359)
        self.assertEqual(actual, list(read_csv(PROJECT / "definitions.csv")))
        changed = [b for a, b in zip(self.prior, actual, strict=True) if a != b]
        self.assertEqual(len(changed), 1)
        row = changed[0]
        self.assertEqual((row["code"], row["label"], row["full"]),
                         ("FE14K0", "CSF1R mutation ikke påvist", ""))
        self.assertNotIn("CEBPA", str(row))
        self.assertIn("Project-confirmed", row["notice"])
        self.assertEqual(self.pair["FE13M0"]["label"], "CEBPA mutation ikke påvist")

    def test_requires_both_and_unique(self):
        a, b = self.pair["FE14K0"], self.pair["FE13M0"]
        for rows in ([a], [b], [a, a, b], [a, b, b], [dict(a, system="SNOMED-CT"), b]):
            with self.assertRaises(ValueError):
                list(apply_decision(rows))

    def test_rejects_stale_evidence(self):
        for code in CODES:
            for field in ("start", "end", "edition", "source_row", "full", "label", "disposition"):
                with self.subTest(code=code, field=field), self.assertRaises(ValueError):
                    rows = [dict(row, **{field: "different"}) if k == code else row
                            for k, row in self.pair.items()]
                    list(apply_decision(rows))

    def test_preserves_other_namespaces(self):
        other = dict(self.pair["FE14K0"], system="FICTIONAL")
        self.assertEqual(list(apply_decision([other, *self.pair.values()]))[0], other)


if __name__ == "__main__":
    unittest.main(verbosity=2)
