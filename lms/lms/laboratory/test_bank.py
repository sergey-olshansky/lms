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
		self.db.execute("CREATE TABLE eligible (entry PRIMARY KEY)")
		for n in (*bank.SLOTS, 0):
			self.add(n, str(n))
		self.add(7, "pinned")

	def add(self, n, key):
		self.db.execute("INSERT INTO eligible VALUES (?)", (key,))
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

	def test_all_questions_selectable_but_no_blank_auto_key(self):
		self.db.execute("delete from eligible where entry='4'")
		self.assertTrue(bank.find(self.db, 4, "", "", 0, "")["rows"])
		self.assertIn("4", [row["id"] for row in bank.assemble(self.db, [], "bank")])
		with self.assertRaises(ValueError):
			bank.trainer_task(None, 1)
		with self.assertRaises(ValueError):
			bank.trainer_task(dict(answers=["16"], count=5, unordered=True), 4)

	def test_removes_only_empty_trailing_answer_box(self):
		box = "<div><br/><div><table><tr><td></td></tr></table></div><br/></div>"
		self.assertEqual(bank.numbered("<p>Question</p>" + box), "<p>Question</p>")
		condition = box.replace("<td>", "<td>KCl")
		self.assertEqual(bank.numbered(condition), condition)

	def test_explicit_numbers(self):
		self.assertEqual(
			bank.numbered("<ul><li>Na</li><li>K</li></ul>"), "<div><b>1)</b> Na</div><div><b>2)</b> K</div>"
		)

	def test_catalog_counts_complete_blocks_and_search_ignores_outside_pin(self):
		self.db.execute("ATTACH ':memory:' AS grading")
		self.db.execute("CREATE TABLE grading.ready(entry PRIMARY KEY)")
		self.db.execute("INSERT INTO grading.ready VALUES ('1')")
		self.add(1, "other")
		rows = bank.catalog(self.db)["slots"]
		self.assertEqual((rows[0]["total"], rows[0]["ready"]), (2, 1))
		self.assertEqual(bank.find(self.db, 1, "", "missing", 0, "1")["total"], 0)
		self.assertEqual(bank.find(self.db, 1, "", "test", 0, "1")["total"], 2)
