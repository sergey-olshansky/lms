"""Contract tests for the offline private evidence importer. All data is synthetic."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from lms.lms.laboratory.answers import identity, result
from scripts.laboratory.audit import audit, check_structure, checksum, classify, proof_index


class TestAudit(unittest.TestCase):
	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		self.directory = Path(tmp.name)
		self.item = dict(label="4", html="test", marks=1, sig="", uid="")
		self.proof = dict(
			bank="a" * 64,
			hash=identity(self.item),
			payload=dict(answers=["21"], count=3, unordered=True),
			source="https://example.org/paper",
			document="b" * 64,
			method="page 3",
		)
		self.ledger = self.directory / "proofs.jsonl"

	def test_old_key_without_evidence_is_never_active(self):
		self.assertEqual(classify([], result(["1"]), False), ("missing", "", None))
		self.assertEqual(classify([], None, True), ("written", "written", "{}"))

	def test_conflicting_ordered_answers_are_held(self):
		proofs = [(result([answer]), "https://example.org", "test") for answer in ("112", "121")]
		self.assertEqual(classify(proofs, None, False)[0], "conflict")
		self.assertIsNone(classify(proofs, None, False)[2])
		with self.assertRaises(ValueError):
			classify(proofs, None, True)

	def test_invalid_provenance(self):
		for fields in ({"source": "model x2"}, {"document": ""}, {"bank": "d" * 64}, {"method": " "}):
			self.ledger.write_text(json.dumps({**self.proof, **fields}))
			with self.assertRaises(ValueError):
				proof_index(self.ledger, self.proof["bank"])

	def test_rejects_missing_image_or_reordered_rows(self):
		original = {"items": [self.item]}
		for fields in ({"picture": "c" * 64}, {"html": '<img src="asset:abc"/>'}, {"label": "1"}):
			with self.assertRaises(ValueError):
				check_structure("sample", [{**self.item, **fields}], original, set())

	def test_reconcile_duplicates_without_modifying_input(self):
		bank = self.directory / "bank.db"
		before = self.directory / "old.db"
		out = self.directory / "new.db"
		manifest = self.directory / "manifest.json"
		rows = [self.item, dict(self.item, label="5"), dict(self.item, label="29")]
		manifest.write_text(
			json.dumps(
				dict(
					samples=[dict(id="sample", items=rows)], blocks=[dict(id="block", slot=4, items=rows[:1])]
				)
			)
		)
		with closing(sqlite3.connect(bank)) as db:
			db.executescript(
				"create table entries(id,source,title,size,slot,items); create table images(id,content);"
			)
			for key, items, slot in (("sample", rows, 0), ("block", rows[:1], 4)):
				db.execute(
					"insert into entries values(?,?,?,?,?,?)",
					(key, "test", "test", len(items), slot, json.dumps(items)),
				)
			db.commit()
		with closing(sqlite3.connect(before)) as db:
			db.executescript(
				"create table parts(entry,ordinal,hash); create table keys(hash,payload,source);"
			)
			for i, item in enumerate(rows):
				db.execute("insert into parts values(?,?,?)", ("sample", i, identity(item)))
				db.execute("insert into keys values(?,?,?)", (identity(item), result(["23"]), "model x2"))
			db.execute("insert into parts values(?,?,?)", ("block", 0, identity(rows[0])))
			db.commit()
		self.ledger.write_text(json.dumps(dict(self.proof, bank=checksum(bank))))
		old = checksum(before)
		report = audit(bank, before, manifest, self.ledger, out)
		self.assertEqual(checksum(before), old)
		self.assertEqual(report["positions"], {"corrected": 2, "missing": 1, "written": 1})
		self.assertEqual(report["unique"]["corrected"], 1)
		with closing(sqlite3.connect(out)) as db:
			self.assertEqual(db.execute("select count(*) from keys").fetchone()[0], 2)
			row = db.execute(
				"select keys.payload,evidence.payload,previous from evidence join keys using(hash) where status='corrected'"
			).fetchone()
			self.assertEqual(row, (result(["12"], 3, True), result(["12"], 3, True), result(["23"])))
		with self.assertRaises(FileExistsError):
			audit(bank, before, manifest, self.ledger, out)
