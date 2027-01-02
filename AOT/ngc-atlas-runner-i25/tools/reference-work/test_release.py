"""Negative controls for the local reference kit, using disposable responses only."""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import check_kit
import compile_reference as comp
import quality_round as qa
from compile_reference import WORK, OUT, read_csv, read_json, sha, need, csv_bytes

ROUND_PIN = "8fc984a4431c8abafbec639fc9d8d4390a006dad48ec39718fb6f9909872a5ee"


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.items=list(read_csv(qa.ROUND/"review-items.csv"))
        self.ids=[r["decision_id"] for r in self.items]
        self.answers=[[i,"accept","Fictional test only"] for i in self.ids]
        self.tmp=tempfile.TemporaryDirectory(dir=WORK/"review")
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)

    def form(self,rows,pin=ROUND_PIN):
        form=self.folder/"demonstration.csv"
        form.write_bytes(csv_bytes(qa.FORM,rows,True))
        return qa.record(form,pin,self.folder/"decision")

    def test_scoped_sample(self):
        self.assertEqual(len(set(self.ids)),10)
        self.assertEqual(sum(r["type"]=="sample" for r in self.items),5)
        self.assertEqual(sum(r["type"]=="exception" for r in self.items),5)
        self.assertEqual(len(list(read_csv(WORK/"review/pending.csv"))),709)
        self.assertEqual(sum(r["priority"]=="high" for r in self.items),5)
        for r in self.items:
            self.assertTrue(all(not v or v==qa.literal(v) for v in r.values()))
            self.assertIn("IFCC and IUPAC",r["credit"])

    def test_sample_rejection_stops_kit(self):
        self.answers[0][1]="reject"
        r=self.form(self.answers[::-1])
        self.assertEqual(r["suspended_systems"],["IFCC-NPU"])
        self.assertFalse(r["release_authorised"])
        self.assertEqual(sum(x["state"]=="needs_authoritative_resolution" for x in r["decisions"]),5)
        with self.assertRaisesRegex(ValueError,"new release"):
            check_kit.check_status()
        with self.assertRaises(ValueError):
            self.form(self.answers)

    def test_unsafe_responses(self):
        with self.assertRaises(ValueError):
            self.form(self.answers,"0"*64)
        for rows in (self.answers[:-1],self.answers[1:]+[self.answers[1]], self.answers+[[self.ids[1],"reject","test"]]):
            with self.assertRaises(ValueError):
                self.form(rows)
        for change in (["X","accept","test"],[self.ids[0],"yes","test"],[self.ids[0],"accept"," "],
                       [self.ids[0],"reject"," =2+2"],[self.ids[0],"accept","test","extra"]):
            with self.assertRaises(ValueError):
                self.form([change]+self.answers[1:])

    def test_challenge_objection(self):
        real=comp.read_json
        def challenge(path):
            data=real(path)
            if path.name=="challenge-current.json":
                data["disagreements"]=["IFCC-NPU:10"]
            return data
        with patch.object(comp,"read_json",challenge),self.assertRaisesRegex(ValueError,"cross-review"):
            comp.validate_reviews()

    def test_agreed_but_wrong(self):
        # Even two identical corrupted ballots cannot override the publication.
        def altered(p):
            for i,r in enumerate(read_csv(p)):
                if p.name=="votes.csv" and not i:
                    r["label"]="fictional wrong answer"
                yield r
        with patch.object(comp,"read_csv",altered),self.assertRaisesRegex(ValueError,"independent replay"):
            next(comp.matched_rows())

    def test_disputed_text_redacted(self):
        held=0
        for r in read_csv(OUT/"definitions.csv"):
            if r["disposition"]=="hold":
                held+=1
                self.assertFalse(any(r[k] for k in ("label","full","unit","axis","context")))
        self.assertEqual(held,709)

    def test_kit_allowlist(self):
        data,files=check_kit.create()
        self.assertEqual(len(files),11)
        self.assertEqual(data,(check_kit.KIT/check_kit.NAME).read_bytes())
        self.assertFalse(any("review" in k or "vote" in k for k in files))
        self.assertTrue(all("F:\\" not in b.decode("utf-8") for b in files.values()))


if __name__=="__main__":
    unittest.main()
