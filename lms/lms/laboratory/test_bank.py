import json
import sqlite3
import unittest

from lms.lms.laboratory import bank


class TestBank(unittest.TestCase):
	def setUp(self):
		self.db = sqlite3.connect(":memory:")
		self.addCleanup(self.db.close)
		self.db.row_factory = sqlite3.Row
		self.db.execute("CREATE TABLE entries (id,source,title,slot,size,searchable,items)")
		for n in (*bank.SLOTS, 0):
			self.add(n, str(n))
		self.add(7, "pinned")

	def add(self, n, key):
		items = [dict(label=str(i), sig=key + str(i), uid=key) for i in bank.BLOCKS.get(n, [n])]
		self.db.execute(
			"INSERT INTO entries VALUES (?,?,?,?,?,?,?)",
			(key, "bank", "topic", n, len(items), "test", json.dumps(items)),
		)

	def test_fill_preserves_pinned_and_order(self):
		result = bank.assemble(self.db, ["pinned", "29"], "bank")
		self.assertEqual(next(row["id"] for row in result if row["slot"] == 7), "pinned")
		self.assertEqual([int(item["label"]) for row in result for item in row["items"]], list(range(1, 35)))

	def test_reject_incomplete_duplicate_and_sample_as_block(self):
		for args in [(["1"], None), (["7", "pinned"], ""), (["0"], ""), ([], "missing"), (["unknown"], "")]:
			with self.assertRaises(ValueError):
				bank.assemble(self.db, *args)

	def test_selected_is_first_even_when_filtered_out(self):
		result = bank.find(self.db, 7, "other", "none", 0, "pinned")
		self.assertEqual([r["id"] for r in result["rows"]], ["pinned"])
		with self.assertRaises(ValueError):
			bank.find(self.db, 1, "", "", 0, "pinned")
