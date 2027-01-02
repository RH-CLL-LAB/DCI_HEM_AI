"""Keep both old and new decisions auditable. Never use real review responses in these checks."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from compile_reference import WORK,sha,read_csv,read_json,csv_bytes
from resolve_release import CONFLICT,REV,LAB,PATH,disposition,lab_checks,verify_files
from quality_resolved import CURRENT,PIN
import quality_round as qa

RECEIPT="4ba7a3e1f93699b011bfb439cec6f09c5a383fef125f4055fa5c7cd10a6bf097"


class ResolvedTests(unittest.TestCase):
    def setUp(self):
        self.items=list(read_csv(CURRENT/"review-items.csv"))
        self.work=tempfile.TemporaryDirectory(dir=WORK/"review")
        self.addCleanup(self.work.cleanup)
        self.root=Path(self.work.name)
        self.responses=[[r["decision_id"],"accept","Fictional quality control"] for r in self.items]

    def submit(self,rows,pin=RECEIPT):
        path=self.root/"responses.csv"
        path.write_bytes(csv_bytes(qa.FORM,rows,True))
        return qa.record(path,pin,self.root/"changes",resolved=True)

    def test_vote_controls(self):
        b=verify_files()
        k=(LAB,"9430")
        self.assertEqual(disposition(k,b["final"]),"display")
        b["final"][1][k]["action"]="hold"
        self.assertEqual(disposition(k,b["final"]),"hold")
        for v in b["final"]:v[CONFLICT]["action"]="display"
        self.assertEqual(disposition(CONFLICT,b["final"]),"hold")

    def test_labterm_controls(self):
        checks=dict(x.split() for x in (REV/"labterm-checks.txt").read_text().splitlines())
        self.assertEqual(len(lab_checks(checks)),30)
        checks["08829"],checks["08830"]=checks["08830"],checks["08829"]
        with self.assertRaises(ValueError):lab_checks(checks)

    def test_sample(self):
        self.assertEqual(sha(CURRENT/"receipt.json"),RECEIPT)
        self.assertEqual(len(self.items),6)
        self.assertEqual(sum(r["type"]=="sample" for r in self.items),5)
        self.assertEqual(sum(r["classification"]==LAB for r in self.items),2)
        self.assertTrue(all(qa.literal(x)==x for r in self.items for x in r.values()))
        last=self.items[-1]
        self.assertEqual(last["identifier"],"Code FE14K0")
        self.assertFalse(last["short_definition"] or last["full_definition"])

    def test_veto_and_pending(self):
        self.responses[0][1]="reject"
        decision=self.submit(self.responses)
        self.assertEqual(decision["pack"],PIN)
        self.assertFalse(decision["release_authorised"])
        self.assertEqual(decision["suspended_systems"],[LAB])
        self.assertEqual(decision["decisions"][-1]["state"],"needs_authoritative_resolution")
        with self.assertRaisesRegex(ValueError,"Reconcile"):verify_files()

    def test_stale(self):
        with self.assertRaises(ValueError):self.submit(self.responses,"0"*64)
        with self.assertRaises(ValueError):self.submit(self.responses[:-1])
        self.responses[0][0]=self.responses[1][0]
        with self.assertRaises(ValueError):self.submit(self.responses)


if __name__=="__main__":
    unittest.main()
