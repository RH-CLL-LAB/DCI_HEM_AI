"""Run with python -B test_quality_project.py from reference-work.

Only temporary copies are modified. No sample is accepted. The feedback
writer is redirected to a disposable preview, never a project build control.
"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from compile_reference import csv_bytes, immutable, read_csv, read_json, sha
import quality_project as project
import quality_round as rounds


ROUND_PIN = "75d89d3c944313413bb9c140c0d3d2cae3d38b4e51de0ac53e4627e318bb7f69"
ARTIFACTS = ("review-items.csv","pending.csv","decisions-template.csv","receipt.json")


class ProjectQuality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.real_round = project.CURRENT
        cls.real_parent = project.PARENT
        cls.real_pack = project.PROJECT
        cls.earlier = {p:sha(p) for p in (cls.real_parent/n for n in ARTIFACTS)}
        cls.actual = {p:sha(p) for p in (cls.real_round/n for n in ARTIFACTS)}
        if cls.actual[cls.real_round/"receipt.json"] != ROUND_PIN:
            raise ValueError("Unexpected recorded quality receipt")
        scratch = tempfile.TemporaryDirectory(prefix="qa-", dir=cls.real_round)
        cls.addClassCleanup(scratch.cleanup)
        cls.work = Path(scratch.name).resolve()
        cls.parent = cls.work/"review/round-02"
        cls.current = cls.work/"review/round-03"
        cls.pack = cls.work/"public-pack"
        for original,target,members in (
            (cls.real_parent,cls.parent,ARTIFACTS),
            (cls.real_pack,cls.pack,("definitions.csv","manifest.json","decision.json")),
        ):
            target.mkdir(parents=True)
            for name in members:
                (target/name).write_bytes((original/name).read_bytes())
        for module,attribute,value in (
            (project,"PARENT",cls.parent), (project,"CURRENT",cls.current),
            (project,"PROJECT",cls.pack), (rounds,"WORK",cls.work),
        ):
            active=patch.object(module,attribute,value)
            active.start()
            cls.addClassCleanup(active.stop)
        if project.produce_project()!=ROUND_PIN:
            raise ValueError("Reproduction did not match Round 03")
        cls.form=cls.work/"fictional-submission.csv"
        cls.samples=list(read_csv(cls.current/"review-items.csv"))
        cls.deferred=[[r["decision_id"],"defer","Synthetic import check only"] for r in cls.samples]

    @classmethod
    def tearDownClass(cls):
        if any(sha(p)!=v for p,v in {**cls.earlier,**cls.actual}.items()):
            raise ValueError("Original quality files changed")
        if list(cls.work.rglob("next-build.json")):
            raise ValueError("Unexpected build control created")

    def test_artifacts(self):
        self.assertEqual(project.produce_project(),ROUND_PIN)
        for name in ARTIFACTS:
            self.assertEqual((self.real_round/name).read_bytes(),(self.current/name).read_bytes())
        prior=[r for r in read_csv(self.parent/"review-items.csv") if r["type"]=="sample"]
        self.assertEqual(len(prior),5)
        for new,old in zip(self.samples,prior,strict=True):
            self.assertEqual(list(new.values())[1:],list(old.values())[1:])
            self.assertTrue(new["decision_id"].startswith("R3-"))
            self.assertNotEqual(new["decision_id"],old["decision_id"])
        self.assertEqual(list(read_csv(self.current/"pending.csv")),[])
        self.assertEqual((self.current/"pending.csv").read_bytes(),csv_bytes(project.FIELDS,[],True))
        template=list(read_csv(self.current/"decisions-template.csv"))
        self.assertEqual(template,[dict(decision_id=r["decision_id"],decision="",reason="") for r in self.samples])
        receipt=read_json(self.current/"receipt.json")
        self.assertEqual(receipt["previous_round"],sha(self.parent/"receipt.json"))
        self.assertEqual(receipt["pack"],sha(self.pack/"manifest.json"))
        self.assertEqual(receipt["decision_sha256"],sha(self.pack/"decision.json"))
        self.assertEqual(receipt["project_provenance"],read_json(self.pack/"decision.json"))
        self.assertEqual(receipt["project_provenance"]["external_discrepancy"],"open")
        self.assertEqual((receipt["held"],receipt["pending"],receipt["exceptions"],receipt["quality_samples"]),(0,0,0,5))
        self.assertEqual((receipt["resolved"],receipt["agent_resolved"],receipt["project_resolved"]),(709,708,1))
        self.assertEqual([(r["code"],r["action"]) for r in receipt["project_provenance"]["records"]],
                         [("FE14K0","use_confirmed_short_text"),("FE13M0","confirm_unchanged")])

    def invoke(self, rows, pin=ROUND_PIN, output=None, header=rounds.FORM, raw=None):
        self.form.write_bytes(raw if raw is not None else csv_bytes(header,rows,True))
        destination=output or self.work/"review/feedback-test"
        def preview(path, data):
            self.assertEqual(path,destination/"next-build.json")
            immutable(path.with_name("temporary-feedback.json"),data)
        with patch.object(rounds,"immutable",side_effect=preview) as writer:
            result=rounds.record(self.form,pin,destination,project=True)
            writer.assert_called_once()
        self.assertEqual(result,read_json(destination/"temporary-feedback.json"))
        return result

    def reject(self, *args, **kwargs):
        # A validation exception must occur before any output request.
        destination=kwargs.pop("output",self.work/"review/refused")
        pin=kwargs.pop("pin",ROUND_PIN)
        header=kwargs.pop("header",rounds.FORM)
        raw=kwargs.pop("raw",None)
        self.assertFalse(kwargs)
        self.form.write_bytes(raw if raw is not None else csv_bytes(header,args[0],True))
        with patch.object(rounds,"immutable") as writer:
            with self.assertRaises(ValueError):
                rounds.record(self.form,pin,destination,project=True)
            writer.assert_not_called()

    def test_import_only_on_disposable_copies(self):
        result=self.invoke(list(reversed(self.deferred)))
        self.assertEqual(result["round_receipt"],ROUND_PIN)
        self.assertEqual(result["pack"],project.PIN)
        self.assertEqual(result["form_sha256"],sha(self.form))
        self.assertFalse(result["release_authorised"])
        self.assertEqual(result["effective"],"next_eligible_rebuild_only")
        self.assertEqual(result["suspended_systems"],[])
        self.assertEqual(len(result["decisions"]),5)
        self.assertTrue(all(r["state"]=="pending_sample" for r in result["decisions"]))
        self.reject(self.deferred,output=self.work/"review/feedback-test")
        rows=[r.copy() for r in self.deferred]
        rows[0][1]="reject"
        result=self.invoke(rows,output=self.work/"review/rejection-test")
        self.assertEqual(result["suspended_systems"],[self.samples[0]["classification"]])
        self.assertEqual(result["decisions"][0]["state"],"suspend_system_edition")
        self.assertFalse(result["release_authorised"])

    def test_bad_submissions(self):
        base=self.deferred
        stale=next(iter(read_csv(self.parent/"review-items.csv")))["decision_id"]
        self.reject(base,pin=project.PREVIOUS)
        self.reject(base,pin="0"*64)
        self.reject(base,output=self.current/"feedback")
        self.reject(base,output=self.parent/"feedback")
        self.reject(base,output=self.work/"outside-review")
        self.reject(base,raw=(self.current/"decisions-template.csv").read_bytes())
        self.reject(base,raw=(self.parent/"decisions-template.csv").read_bytes())
        self.reject(base,raw=b"\xff")
        self.reject(base,raw=b'decision_id,decision,reason\n"unterminated')
        self.reject(base[:-1])
        self.reject(base+[base[0]])
        self.reject(base[:-1]+[base[0]])
        self.reject([x+["extra"] for x in base],header=rounds.FORM+["reason"])
        self.reject([x+["extra"] for x in base])
        for col,value in ((0,stale),(1,"approve"),(1,""),(2,""),(2,"   "),(2,"=bad"),(2," @bad"),
                          (2,"+bad"),(2,"-bad"),(2,"bad\nreason"),(2,"x"*401)):
            with self.subTest(column=col,value=value[:16]):
                rows=[r.copy() for r in base]
                rows[0][col]=value
                self.reject(rows)

    def test_changed_evidence(self):
        for folder,names in ((self.pack,("manifest.json","definitions.csv","decision.json")),
                             (self.parent,ARTIFACTS),(self.current,ARTIFACTS)):
            for name in names:
                with self.subTest(folder=folder.name,name=name):
                    p=folder/name
                    original=p.read_bytes()
                    try:
                        p.write_bytes(original+b" ")
                        self.reject(self.deferred)
                        with self.assertRaises(ValueError):
                            project.produce_project()
                    finally:
                        p.write_bytes(original)
        # Recomputing a receipt around a malicious form cannot establish a trusted edition.
        receipt_path=self.current/"receipt.json"
        template=self.current/"decisions-template.csv"
        original,blank=receipt_path.read_bytes(),template.read_bytes()
        try:
            template.write_bytes(csv_bytes(rounds.FORM,self.deferred,True))
            forged=read_json(receipt_path)
            forged["form_sha256"]=sha(template)
            receipt_path.write_bytes(json.dumps(forged,sort_keys=True,indent=2).encode())
            self.reject(self.deferred,pin=sha(receipt_path))
        finally:
            template.write_bytes(blank)
            receipt_path.write_bytes(original)


if __name__=="__main__":
    unittest.main(verbosity=2)
