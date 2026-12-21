import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from lms.lms.laboratory import bank, oge
from scripts.laboratory.audit import checksum
from scripts.laboratory.compile_oge import compile_oge


class TestCompileOge(unittest.TestCase):
	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		self.root = Path(tmp.name)
		self.source = self.root / "source.txt"
		self.source.write_text("synthetic fixture")
		self.proof = dict(
			file=self.source.name,
			document=checksum(self.source),
			method="test",
			source="https://example.org/source",
			payload=dict(answers=["312"]),
		)
		self.items = {
			n: dict(id=f"test{n}", label=str(n), marks=oge.marks(n), sig=f"sig{n}", html=f"<p>Task {n}</p>")
			for n in range(1, 24)
		}
		self.items[4]["proofs"] = [self.proof]
		self.data = dict(
			blocks=[
				dict(
					id=f"oge:{slot}",
					title=str(slot),
					source="fixture",
					slot=slot,
					items=[self.items[n] for n in oge.BLOCKS.get(slot, (slot,))],
				)
				for slot in oge.SLOTS
			],
			samples=[
				dict(
					id="oge:sample", title="Sample", source="fixture", slot=0, items=list(self.items.values())
				)
			],
		)

	def build(self):
		manifest = self.root / "manifest.json"
		manifest.write_text(json.dumps(self.data))
		return compile_oge(manifest, self.root / "out")

	def test_counts_exclude_samples_and_written_answers(self):
		report = self.build()
		self.assertEqual(report["counts"][4], dict(total=1, verified=1))
		self.assertEqual(report["counts"][19], dict(total=1, missing=1))
		self.assertEqual(report["counts"][23], dict(total=1, written=1))
		with closing(bank.connect(self.root / "out" / "laboratory-oge.sqlite")) as db:
			rows = bank.assemble(db, [], "", exam="oge")
			self.assertEqual(bank.grading(db, "oge:4", 0, rows[3]["items"][0])["answers"], ["312"])
			self.assertIsNone(bank.grading(db, "oge:18", 1, rows[17]["items"][1]))
			self.assertEqual(bank.grading(db, "oge:23", 0, rows[-1]["items"][0]), {})

	def test_changed_document(self):
		self.source.write_text("changed")
		with self.assertRaisesRegex(ValueError, "Changed source"):
			self.build()

	def test_repeated_block(self):
		self.data["blocks"].append(dict(self.data["blocks"][0], id="oge:duplicate"))
		with self.assertRaisesRegex(ValueError, "Duplicate OGE"):
			self.build()
