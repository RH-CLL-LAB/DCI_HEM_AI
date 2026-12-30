"""Fictional rubric checks. These tests are neither reviewer approvals nor usability results."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from exercises import HERE, TASKS, checks, read_json
import review


class TestAssessment(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.folder = home / "forms"
        identity = {"schema": 1, "run": "fiction", "build": "example",
                    "manifest_sha256": "0"*64}
        questions = [{"id": q, "question": "Fictional question"} for q in review.QUESTIONS]
        answers = [{"id": q, "decision": "answer" if index < 30 else "abstain",
                    "expected": "fictional result", "points": 1,
                    "citations": [{"file": "fiction.csv", "key": {"task": q},
                                   "status": {"review": "proposed"}}]}
                   for index, q in enumerate(review.QUESTIONS)]
        for name, items in (("questions", questions), ("key", answers)):
            review.save_new(home, name + ".json", dict(identity, items=items))
        checksum = hashlib.sha256((home / "questions.json").read_bytes() + b"\0" +
                                  (home / "key.json").read_bytes()).hexdigest()
        (home / "reference.sha256").write_text(checksum)
        self.info = review.pack_info(home)
        review.prepare(self.folder, checksum)
        self.docs = {p.stem: read_json(p) for p in self.folder.glob("*.json")}
        for name in ("clinical", "engineering"):
            self.docs[name].update(candidate="fiction", reviewer=name)
            for item in self.docs[name]["items"].values():
                item.update(passed=True, critical=[])
        self.docs["decision"].update(candidate="fiction", disclosure_reviewer="test",
                                     disclosure_approved=True)
        self.docs["task-results"] = read_json(HERE / "expected.json")

    def grade(self):
        for name in ("clinical", "engineering", "task-results", "decision"):
            path = self.folder / (name + ".json")
            path.write_text(json.dumps(self.docs[name]), encoding="utf-8")
            if name == "task-results":
                self.docs["decision"]["task_results_sha256"] = review.digest(path.read_bytes())
        return review.grade_candidate(self.info, self.folder)

    def test_complete(self):
        self.assertTrue(self.grade()["passed"])
        self.assertEqual(len(TASKS), 15)

    def test_tampering_and_missing_disclosure(self):
        self.docs["decision"]["disclosure_approved"] = False
        self.assertFalse(self.grade()["passed"])
        (self.folder.parent / "key.json").write_text("{}")
        with self.assertRaises(ValueError):
            review.pack_info(self.folder.parent)

    def test_disagreement_requires_resolution(self):
        self.docs["clinical"]["items"]["Q01"]["passed"] = False
        with self.assertRaises(ValueError):
            self.grade()
        self.docs["decision"].update(adjudicator="third", disagreements={
            "Q01": {"passed": False, "reason": "Incomplete fictional citation"}})
        self.assertTrue(self.grade()["passed"])  # 29 of 30
        for role in ("clinical", "engineering"):
            self.docs[role]["items"]["Q02"]["passed"] = False
        self.assertFalse(self.grade()["passed"])

    def test_hard_errors_cannot_be_overridden(self):
        for failure in review.CRITICAL:
            self.docs["engineering"]["items"]["S01"]["critical"] = [failure]
            self.assertFalse(self.grade()["passed"])

    def test_abstention_required(self):
        for role in ("clinical", "engineering"):
            self.docs[role]["items"]["Q31"]["passed"] = False
        self.assertFalse(self.grade()["passed"])

    def test_invalid_or_incomplete_review(self):
        self.docs["clinical"]["reviewer"] = "ENGINEERING"
        with self.assertRaises(ValueError):
            self.grade()
        self.docs["clinical"]["reviewer"] = "clinical"
        self.docs["decision"]["disclosure_reviewer"] = "clinical"
        with self.assertRaises(ValueError):
            self.grade()
        self.docs["decision"]["disclosure_reviewer"] = "test"
        self.docs["clinical"]["items"]["Q05"]["critical"] = None
        with self.assertRaises(ValueError):
            self.grade()

    def test_task_outputs_strict(self):
        self.docs["task-results"]["S04"][0] = [True]
        self.assertFalse(self.grade()["passed"])
        self.docs["task-results"].pop("S01")
        with self.assertRaises(ValueError):
            checks(self.docs["task-results"])

    def test_novices(self):
        data = self.docs["novices"]
        with self.assertRaises(ValueError):
            review.grade_novices(data)
        data["reader_version"] = "example"
        for rows in data["sessions"].values():
            for task in rows.values():
                task.update(correct=True, cited=True, help=False, seconds=4,
                            wrong_turns=0, critical=[])
        one = data["sessions"]["N04"]
        one["T04"]["help"] = True
        one["T01"]["cited"] = False
        self.assertTrue(review.grade_novices(data)["passed"])
        one["T02"]["correct"] = False
        self.assertFalse(review.grade_novices(data)["passed"])
        one["T02"].update(correct=True, critical=["wrong_person_denominator"])
        self.assertFalse(review.grade_novices(data)["passed"])


if __name__ == "__main__":
    unittest.main()
