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

	def test_pair_shares_the_substances_but_not_the_questions(self):
		items = [
			{
				"label": str(n),
				"html": f"<div><p>Из предложенного перечня выберите {n}.</p>"
				"<ol><li>Гидроксид калия</li><li>Оксид марганца (IV)</li><li>NaCl</li></ol>"
				"<p>Допустимо использование водных растворов.</p></div>",
			}
			for n in (29, 30)
		]
		before = list(map(bank.identity, items))
		prefix = (
			"<p>Для выполнения заданий 29 и 30 используйте следующий перечень веществ: "
			"гидроксид калия, оксид марганца (IV), NaCl. Допустимо использование водных растворов.</p>"
		)
		for n, html in enumerate(bank.statements(items), 29):
			self.assertEqual(html, prefix + f"<div><p>Из предложенного перечня выберите {n}.</p></div>")
		self.assertEqual(list(map(bank.identity, items)), before)

	def test_different_premises_stay_separate_in_a_sample(self):
		items = [
			{"label": "16", "html": "<ol><li>Na</li><li>K</li></ol>"},
			{"label": "29", "html": "Из перечня выберите два вещества.<br/>1. Вода<br/>2. Хлор"},
			{
				"label": "30",
				"html": "<p>Из перечня выберите соли.</p><p><em>Перечень веществ:</em> NaCl, KCl.</p>",
			},
		]
		choices, a, b = bank.statements(items)
		self.assertIn("<b>1)</b> Na", choices)
		self.assertTrue(a.startswith("<p>Дан следующий перечень веществ: вода, хлор.</p>"))
		self.assertTrue(b.startswith("<p>Дан следующий перечень веществ: NaCl, KCl.</p>"))
		self.assertNotIn("NaCl", a)
		self.assertNotIn("хлор", b)

	def test_picture_replaces_only_the_display_not_the_key(self):
		item = dict(label="14", html="<p>Question</p>")
		digest = bank.identity(item)
		item["picture"] = "f" * 64
		self.assertEqual(bank.statements([item]), ['<img src="asset:' + "f" * 64 + '"/>'])
		self.assertEqual(bank.identity(item), digest)
		item["picture"] = 'x" onerror="bad'
		with self.assertRaises(ValueError):
			bank.statements([item])


class TestOgeBank(unittest.TestCase):
	def test_complete_oge_and_corrupt_pair(self):
		from lms.lms.laboratory import oge

		db = sqlite3.connect(":memory:")
		self.addCleanup(db.close)
		db.row_factory = sqlite3.Row
		db.execute("CREATE TABLE entries (id,source,title,slot,size,searchable,items)")
		for slot in oge.SLOTS:
			items = [
				dict(label=str(n), marks=oge.marks(n), sig=str(n), uid=str(n))
				for n in oge.BLOCKS.get(slot, (slot,))
			]
			db.execute(
				"INSERT INTO entries VALUES (?,?,?,?,?,?,?)",
				(f"oge:{slot}", "bank", "", slot, len(items), "", json.dumps(items)),
			)
		rows = bank.assemble(db, [], "", exam="oge")
		items = [i for row in rows for i in row["items"]]
		self.assertEqual([int(item["label"]) for item in items], list(range(1, 24)))
		self.assertEqual(sum(i["marks"] for i in items), 38)
		self.assertEqual(sum(i["marks"] for i in items[:19]), 24)
		with self.assertRaises(ValueError):
			bank.layout("other")
		with self.assertRaises(ValueError):
			bank.assemble(db, [], "", exam="ege")
		db.execute("UPDATE entries SET items=? WHERE slot=18", (json.dumps(items[17:18]),))
		with self.assertRaises(ValueError):
			bank.assemble(db, [], "", exam="oge")

	def test_one_substitution_only(self):
		from lms.lms.laboratory.oge import partial_credit

		self.assertTrue(partial_credit("124", "134"))
		for answer in ("", "12", "124", "1234", "421", "1a4"):
			self.assertFalse(partial_credit("124", answer))


class TestTrainer(unittest.TestCase):
	def setUp(self):
		self.db = sqlite3.connect(":memory:")
		self.addCleanup(self.db.close)
		self.db.row_factory = sqlite3.Row
		self.db.execute("CREATE TABLE entries (id,source,title,slot,size,searchable,items)")
		for slot in (1, 7, 18, 29):
			for i in range(18):
				key = f"{slot}-{i}"
				items = [
					dict(label=str(n), marks=1, sig=f"sig-{key}-{n}", uid=f"q-{key}-{n}")
					for n in {**bank.BLOCKS, 18: (18, 19)}.get(slot, (slot,))
				]
				self.db.execute(
					"INSERT INTO entries VALUES (?,?,?,?,?,?,?)",
					(key, "bank" if i < 15 else "extra", "title", slot, len(items), key, json.dumps(items)),
				)

	def test_custom_counts_keep_pins_and_preserve_ordinals(self):
		from . import trainer

		counts = [dict(slot=k, count=n) for k, n in [(1, 10), (3, 10), (7, 15)]]
		keys = [dict(id="1-17", slot=3)]
		rows = trainer.synthesize(self.db, keys, counts, "bank", "ege")
		self.assertEqual([r["slot"] for r in rows], [1] * 10 + [3] * 10 + [7] * 15)
		self.assertEqual(rows[10]["id"], "1-17")
		for row in rows:
			self.assertTrue(row["source"] == "bank" or row["id"] == "1-17")
			self.assertEqual(len(row["items"]), 1)
			self.assertEqual(row["ordinal"], 2 if row["slot"] == 3 else 0)
		self.assertEqual(rows, trainer.selection(self.db, rows, "ege"))

	def test_split_blocks_in_both_exams(self):
		from . import trainer

		for exam, n in [("ege", 3), ("ege", 30), ("oge", 19)]:
			rows = trainer.choices(self.db, n, "extra", "", 0, exam)["rows"]
			self.assertEqual(len(rows), 3)
			self.assertEqual([r["items"][0]["label"] for r in rows], [str(n)] * 3)
		self.assertEqual(len(trainer.selection(self.db, [dict(id="1-1", slot=n) for n in (1, 3)], "ege")), 2)

	def test_rejects_bad_requests_and_never_silently_substitutes_another_source(self):
		from . import trainer

		key = dict(id="1-1", slot=3)
		for keys in [[], [key, key], [dict(id="1-1", slot=7)], ["1-1"], [dict(id="1-1", slot=35)]]:
			with self.assertRaises(ValueError):
				trainer.selection(self.db, keys, "ege")
		for count in (0, -1, 3.5, True, 4):
			with self.assertRaises(ValueError):
				trainer.synthesize(self.db, [], [dict(slot=1, count=count)], "extra", "ege")
		with self.assertRaises(ValueError):
			trainer.synthesize(self.db, [key], [dict(slot=7, count=2)], "bank", "ege")

	def test_uses_only_requested_publishers_for_variants_and_trainers(self):
		from . import trainer

		self.db.execute("UPDATE entries SET source='third' WHERE id='7-17'")
		allowed = {"extra", "third"}
		self.assertEqual(bank.candidate_ids(self.db, 7, allowed), ["7-15", "7-16", "7-17"])
		result = trainer.synthesize(self.db, [], [dict(slot=7, count=3)], allowed, "ege")
		self.assertEqual({row["source"] for row in result}, allowed)
		with self.assertRaises(trainer.InsufficientQuestions):
			trainer.synthesize(self.db, [], [dict(slot=7, count=4)], allowed, "ege")
