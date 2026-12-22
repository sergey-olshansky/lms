from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from lms.lms import quiz_catalog
from lms.lms.laboratory import api
from lms.lms.test_helpers import BaseTestUtils


class TestLaboratory(IntegrationTestCase):
	def test_publisher_links_are_private_even_for_assigned_quizzes(self):
		import sqlite3
		from contextlib import closing, nullcontext

		from lms.lms.doctype.lms_quiz.lms_quiz import get_question_meta
		from lms.lms.laboratory import sources
		from lms.lms.utils import get_quiz_with_questions

		user_id = frappe.generate_hash(length=12)
		teacher = BaseTestUtils._create_user(
			f"teacher-{user_id}@example.com", "Lab", "Teacher", ["Course Creator"]
		)
		student = BaseTestUtils._create_user(
			f"student-{user_id}@example.com", "Lab", "Student", ["LMS Student"]
		)
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user(teacher.name)
		with (
			closing(sqlite3.connect(":memory:")) as db,
			patch.object(sources, "_index", return_value=nullcontext(db)),
		):
			db.execute("CREATE TABLE links(token, url, label)")
			for entry in ("sample", "oge:sample"):
				items = [dict(label=str(i), html=f"<p>Question {i}</p>", marks=1) for i in (1, 2)]
				keys = [dict(answers=["1"], count=0, unordered=False), {}]
				for i, item in enumerate(items):
					key = sources.token(entry, i, api.bank.identity(item))
					db.execute("INSERT INTO links VALUES (?,?,?)", (key, f"https://stepenin.ru/{i}", entry))
				entries = [dict(id=entry, items=items)]
				with patch.object(api.bank, "grading", side_effect=keys):
					result = api._insert(
						None, entries, entry + user_id, "oge_sample" if ":" in entry else "sample"
					)
				with patch.object(api.bank, "grading", side_effect=keys):
					api._preview(None, entries, interactive=True)
				names = [q.question for q in frappe.get_doc("LMS Quiz", result["name"]).questions]
				meta = get_question_meta(names)
				for i, name in enumerate(names):
					self.assertEqual(meta[name]["source_link"], items[i]["source_link"])
					self.assertEqual(meta[name]["source_link"]["url"], f"https://stepenin.ru/{i}")
					self.assertNotIn("source_link", items[i]["controls"])
				frappe.set_user(student.name)
				with self.assertRaises(frappe.PermissionError):
					get_question_meta(names)
				with self.assertRaises(frappe.PermissionError):
					api.preview(keys=[entry])
				with patch("lms.lms.permissions.can_access_quiz", return_value=True):
					payload = get_quiz_with_questions(result["name"])
					self.assertEqual(set(payload["questions_by_name"]), set(names))
					for marker in ("source_link", "source_token", "stepenin.ru"):
						self.assertNotIn(marker, str(payload))
				frappe.set_user(teacher.name)

	def test_trainer_uses_the_original_ordinal_for_repeated_third_questions(self):
		from contextlib import nullcontext

		from lms.lms.laboratory import sources

		token = frappe.generate_hash(length=12)
		teacher = BaseTestUtils._create_user(
			f"trainer-{token}@example.com", "Lab", "Teacher", ["Course Creator"]
		)
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user(teacher.name)

		def read(db, key):
			return dict(
				id=key,
				slot=1,
				source="ФИПИ",
				items=[
					dict(label=str(n), marks=1, html=f"<p>{key} {n}</p>", sig=key + str(n), uid="")
					for n in (1, 2, 3)
				],
			)

		def grading(db, key, ordinal, item):
			self.assertEqual(ordinal, 2)
			return dict(answers=["42"], count=0, unordered=False) if key == "first" else None

		keys = [dict(id=key, slot=3) for key in ("first", "second")]
		with (
			patch.object(api, "_catalog", return_value=nullcontext(None)),
			patch.object(api.bank, "read", side_effect=read),
			patch.object(api.bank, "grading", side_effect=grading),
		):
			preview = api.preview(keys, trainer=1)
			self.assertEqual([row["items"][0]["mode"] for row in preview], ["input", "pending"])
			self.assertEqual(api.create(keys, trainer=1, title=token), {"manual": ["2"]})
			result = api.create(keys, trainer=1, title=token, allow_manual=1)
		quiz = frappe.get_doc("LMS Quiz", result["name"])
		self.assertEqual(quiz.laboratory_origin, "trainer")
		self.assertEqual(quiz_catalog.organize(quiz, dry_run=True), "ЕГЭ · Тренажёры")
		self.assertEqual(len(quiz.questions), 2)
		for index, question in enumerate(quiz.questions):
			ref = frappe.get_doc("LMS Quiz Reference", question.question)
			key = keys[index]["id"]
			item = read(None, key)["items"][2]
			self.assertEqual(ref.source_token, sources.token(key, 2, api.bank.identity(item)))
			self.assertEqual(ref.manual_only, index)

	def test_oge_grading_and_group(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import process_results
		from lms.lms.laboratory import oge

		token = frappe.generate_hash(length=12)
		teacher = BaseTestUtils._create_user(f"oge-{token}@example.com", "Lab", "Teacher", ["Course Creator"])
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user(teacher.name)
		items = [dict(label=str(i), html=f"<p>Statement {i}</p>", marks=oge.marks(i)) for i in range(1, 24)]
		keys = [dict(answers=["124"], count=0, unordered=False) for _ in range(19)] + [{}] * 4
		keys[0] = None
		with patch.object(api.bank, "grading", side_effect=keys):
			result = api._insert(None, [dict(id="oge:sample", items=items)], "OGE " + token, "oge_sample")
		quiz = frappe.get_doc("LMS Quiz", result["name"])
		self.assertEqual((quiz.total_marks, quiz.duration), (38, "180"))
		self.assertEqual(quiz_catalog.organize(quiz, dry_run=True), "Варианты ОГЭ")
		self.assertEqual([q.type for q in quiz.questions[19:]], ["Open Ended"] * 4)
		for index, answer, expected in [
			(0, "124", 0),
			(3, "124", 2),
			(3, "123", 1),
			(3, "321", 0),
			(14, "123", 0),
		]:
			row = process_results(
				[dict(question_name=quiz.questions[index].question, answer=[answer])], quiz
			)["results"][0]
			self.assertEqual(row["marks"], expected)

	def test_preview_shows_controls_without_answer_keys(self):
		keys = [
			dict(answers=["12"], count=3, unordered=True),
			dict(answers=["42"], count=0, unordered=False),
			{},
			None,
		]
		items = [{"label": str(i), "html": "<p>Question</p>"} for i, _ in enumerate(keys, 1)]
		with patch.object(api.bank, "grading", side_effect=keys):
			api._preview(None, [{"id": "test", "items": items}], interactive=True)
		self.assertEqual(
			items[0]["controls"],
			dict(type="Choices", multiple=1, option_1="1", option_2="2", option_3="3"),
		)
		self.assertEqual(items[1]["controls"], dict(type="User Input"))
		self.assertEqual(items[2]["controls"], dict(type="Open Ended"))
		self.assertNotIn("controls", items[3])
		self.assertEqual(items[3]["mode"], "pending")

	def test_sample_is_an_independent_editable_quiz(self):
		from frappe.client import set_value

		from lms.lms.doctype.lms_quiz.lms_quiz import check_input_answers, process_results, verify_answer

		token = frappe.generate_hash(length=12)
		teacher = BaseTestUtils._create_user(
			f"lab-t-{token}@example.com", "Lab", "Teacher", ["Course Creator"]
		)
		student = BaseTestUtils._create_user(f"lab-s-{token}@example.com", "Lab", "Student", ["LMS Student"])
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user(teacher.name)
		entries = [
			{
				"id": "sample",
				"items": [
					{"label": str(i), "html": f"<p>Statement {i}</p>", "marks": 2} for i in range(1, 5)
				],
			}
		]
		keys = [
			dict(answers=["25"], count=5, unordered=True),
			dict(answers=["212", "314"], count=0, unordered=False),
			dict(answers=["2,5"], count=0, unordered=False),
			{},
		]
		with patch.object(api.bank, "grading", side_effect=keys):
			result = api._insert(None, entries, "Sample " + token, "sample")
		quiz = frappe.get_doc("LMS Quiz", result["name"])
		self.assertIn(quiz.name, [q.name for q in quiz_catalog.library()["quizzes"]])
		self.assertEqual(quiz.total_marks, 8)

		self.assertEqual(
			[q.type for q in quiz.questions], ["Choices", "User Input", "User Input", "Open Ended"]
		)
		a, b, c, _ = [q.question for q in quiz.questions]
		self.assertTrue(verify_answer(a, ["5", "2"]))
		self.assertFalse(verify_answer(a, ["5"]))
		self.assertTrue(check_input_answers(b, "314"))
		self.assertFalse(check_input_answers(b, "221"))
		self.assertTrue(check_input_answers(c, "2.50"))

		# QuestionCard writes the bank record first, then QuizForm saves the quiz and its rows.
		changes = quiz.as_dict()
		set_value("LMS Question", a, dict(question="Changed", marks=5, is_correct_2=0, is_correct_3=1))
		set_value("LMS Question", b, dict(possibility_1="42", possibility_2=None))
		changes.update(passing_percentage=75, max_attempts=3, duration="90", total_marks=999)
		changes.questions[0].update(question_detail="Changed", marks=5)
		changes.questions[-1].marks = 4
		set_value("LMS Quiz", quiz.name, changes)
		quiz.reload()
		self.assertEqual((quiz.passing_percentage, quiz.max_attempts, quiz.duration), (75, 3, "90"))
		self.assertEqual(quiz.laboratory_origin, "sample")
		self.assertEqual(quiz.questions[0].question_detail, "Changed")
		self.assertEqual([row.marks for row in quiz.questions], [5, 2, 2, 4])
		self.assertEqual(quiz.total_marks, 13)
		self.assertFalse(verify_answer(a, ["2", "5"]))
		self.assertFalse(check_input_answers(b, "314"))
		self.assertTrue(check_input_answers(b, "42"))
		score = process_results([dict(question_name=a, answer=["3", "5"])], quiz)["results"][0]
		self.assertEqual((score["marks"], score["marks_out_of"]), (5, 5))
		self.assertFalse(frappe.db.get_value("LMS Quiz Reference", a, "reference"))
		self.assertEqual(
			frappe.db.get_value("LMS Test Placement", {"quiz": quiz.name}, "test_group"), result["group"]
		)

		# Saving the same source again still yields the original paper and keys.
		with patch.object(api.bank, "grading", side_effect=keys):
			copy = api._insert(None, entries, "Another " + token, "sample")
		other = frappe.get_doc("LMS Quiz", copy["name"])
		self.assertNotEqual(other.questions[0].question, a)
		self.assertTrue(verify_answer(other.questions[0].question, ["2", "5"]))
		self.assertEqual(other.total_marks, 8)
		self.assertEqual(other.passing_percentage, 100)

		# A marks-only edit keeps the imported grading rule. A new answer type
		# must not accept permutations just because the original was a selection.
		choice = other.questions[0].question
		set_value("LMS Question", choice, {"marks": 3})
		self.assertEqual(frappe.db.get_value("LMS Quiz Reference", choice, "unordered"), 1)
		set_value("LMS Question", choice, dict(type="User Input", possibility_1="123"))
		self.assertTrue(check_input_answers(choice, "123"))
		self.assertFalse(check_input_answers(choice, "321"))
		with self.assertRaises(frappe.PermissionError):
			set_value("LMS Quiz", quiz.name, {"laboratory_origin": ""})
		due = str(frappe.utils.add_days(frappe.utils.today(), 3))
		with patch.object(frappe, "sendmail"):
			self.assertTrue(quiz_catalog.assign(quiz.name, student.name, due, token)["name"])
		frappe.set_user(student.name)
		self.assertTrue(frappe.has_permission("LMS Quiz", "read", doc=quiz.name))
		with self.assertRaises(frappe.PermissionError):
			set_value("LMS Quiz", quiz.name, {"passing_percentage": 20})
		with self.assertRaises(frappe.PermissionError):
			set_value("LMS Question", a, {"question": "Changed by student"})
		with self.assertRaises(frappe.PermissionError):
			api.catalog()

	def test_missing_keys_require_explicit_manual_grading(self):
		rows = [{"id": "sample", "items": [{"label": "1"}]}]
		with patch.object(api.bank, "grading", return_value=None), patch("frappe.enqueue") as queued:
			self.assertEqual(api._prepare(None, rows, 0), dict(manual=["1"]))
			self.assertIsNone(api._prepare(None, rows, 1))
			queued.assert_not_called()

	def test_identical_predictions_never_become_keys(self):
		import json
		import sqlite3

		from . import solving
		from .answers import identity, result

		db = sqlite3.connect(":memory:")
		self.addCleanup(db.close)
		db.executescript("""
		CREATE TABLE parts(hash);
		CREATE TABLE attempts(hash,pass,payload,primary key(hash,pass));
		CREATE TABLE keys(hash primary key,payload,source);
		""")
		short = dict(label="4", html="question")
		written = dict(label="29", html="written")
		key = identity(short)
		db.execute("INSERT INTO parts VALUES (?)", (key,))
		rows = [("demo2026", json.dumps([short, written]))]
		one, two = result(["24"], 5, True), result(["23"], 5, True)
		with patch.object(solving, "solve", side_effect=[{key: one}, {key: two}, {key: one}]) as solve:
			solving.run(db, db, {}, rows, passes=2)
			self.assertFalse(db.execute("SELECT * FROM keys").fetchall())
			solving.run(db, db, {}, rows, passes=3)
			self.assertEqual(db.execute("SELECT payload FROM keys").fetchall(), [])
			self.assertTrue(
				all(
					call.args[0] == [(key, dict(short, modern=True, assets={}))]
					for call in solve.call_args_list
				)
			)

	def test_picture_preview_and_saved_question_use_the_same_private_png(self):
		import hashlib
		import io

		from PIL import Image

		image = io.BytesIO()
		Image.new("RGB", (20, 10), (128, 128, 128)).save(image, format="PNG")
		content = image.getvalue()
		picture = hashlib.sha256(content).hexdigest()
		item = dict(label="32", html="<p>Original</p>", marks=5, picture=picture)
		entry = dict(id="sample", items=[item])
		with (
			patch.object(api.bank, "grading", return_value={}),
			patch.object(api, "_image", return_value=content) as load,
		):
			preview = api._preview(None, [dict(entry, items=[item.copy()])], interactive=True)
			prompt = preview[0]["items"][0]
			self.assertNotIn("picture", prompt)
			self.assertTrue(prompt["html"].startswith('<img src="data:image/png;base64,'))
			self.assertEqual(prompt["controls"]["type"], "Open Ended")
			result = api._insert(None, [entry], "Diagram " + frappe.generate_hash(length=12), "sample")
			self.assertEqual(load.call_count, 2)
			load.assert_called_with(None, picture)
		quiz = frappe.get_doc("LMS Quiz", result["name"])
		file = frappe.get_doc("File", {"attached_to_doctype": "LMS Quiz", "attached_to_name": quiz.name})
		self.assertTrue(file.is_private)
		# The quiz sheet reads the full prompt, not the stripped child row.
		from lms.lms.utils import get_quiz_with_questions

		sheet = get_quiz_with_questions(quiz.name)
		saved = sheet["questions_by_name"][quiz.questions[0].question]
		self.assertIn(file.file_url, saved["question"])
		self.assertNotIn("Original", saved["question"])
		self.assertEqual(file.get_content(), content)
		self.assertEqual(quiz.total_marks, 5)

	def test_manual_questions_and_confirmed_regrade(self):
		import json

		from lms.lms.doctype.lms_quiz.lms_quiz import get_submission_correct_answers, submit_quiz
		from lms.lms.laboratory import regrade
		from lms.lms.quiz_ai import grading, runs

		token = frappe.generate_hash(length=12)
		teacher = BaseTestUtils._create_user(
			f"keys-t-{token}@example.com", "Bank", "Teacher", ["Course Creator"]
		)
		student = BaseTestUtils._create_user(
			f"keys-s-{token}@example.com", "Bank", "Student", ["LMS Student"]
		)
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user(teacher.name)
		items = [dict(label=str(n), html=f"<p>Problem {n}</p>", marks=2) for n in (4, 7, 14, 17)]
		keys = [
			dict(answers=["23"], count=5, unordered=True),
			dict(answers=["1532"], count=0, unordered=False),
			dict(answers=["3645"], count=0, unordered=False),
			None,
		]
		with patch.object(api.bank, "grading", side_effect=keys):
			result = api._insert(None, [dict(id="sample", items=items)], "Sample " + token, "sample")
		quiz = frappe.get_doc("LMS Quiz", result["name"])
		a, b, c, d = [q.question for q in quiz.questions]
		with patch("frappe.sendmail"):
			quiz_catalog.assign(
				quiz.name, student.name, str(frappe.utils.add_days(frappe.utils.today(), 3)), token
			)
		frappe.set_user(student.name)
		answers = [["5", "3"], ["1522"], ["2645"], ["123"]]
		with patch.object(grading, "enabled", return_value=True):
			sub = submit_quiz(
				quiz.name,
				results=json.dumps(
					[
						dict(question_name=row.question, answer=value)
						for row, value in zip(quiz.questions, answers, strict=True)
					]
				),
			)
		self.assertEqual(sub["review_status"], "pending_review")
		doc = frappe.get_doc("LMS Quiz Submission", sub["submission"])
		self.assertEqual(doc.result[-1].ai_status, "manual")
		self.assertFalse(runs._targets(doc))
		self.assertFalse(doc.result[-1].graded)
		with self.assertRaises(frappe.PermissionError):
			regrade.preview(doc.name)
		frappe.set_user(teacher.name)
		for name, key in [(a, "35"), (b, "1522"), (c, "2645")]:
			frappe.db.set_value("LMS Quiz Reference", name, dict(bank_corrected=1, reference=key))
			frappe.db.set_value(
				"LMS Question",
				name,
				dict(is_correct_2=0, is_correct_5=1) if name == a else dict(possibility_1=key),
			)
		doc.result[1].ai_status = "rejected"
		doc.result[2].teacher_override = 1
		doc.result[2].marks = 1
		doc.result[2].teacher_note = "Keep note"
		doc.flags.server_grading = True
		doc.save(ignore_permissions=True)
		preview = regrade.preview(doc.name)
		self.assertEqual((preview["before"], preview["after"]), (1, 5))
		self.assertEqual(doc.reload().score, 1)
		with self.assertRaises(frappe.ValidationError):
			regrade.apply(doc.name, "stale")
		self.assertEqual(regrade.apply(doc.name, preview["version"])["score"], 5)
		doc.reload()
		self.assertEqual(doc.result[1].ai_status, "accepted")
		self.assertEqual(doc.result[2].teacher_note, "Keep note")
		self.assertEqual(doc.result[2].marks, 1)
		self.assertEqual(doc.result[0].answer, "5, 3")
		self.assertEqual(doc.review_status, "pending_review")
		self.assertFalse(regrade.preview(doc.name)["changes"])
		self.assertEqual(get_submission_correct_answers(doc.name)[a], ["3", "5"])
		self.assertEqual(get_submission_correct_answers(doc.name)[d], [])

	def test_reconcile_twice_preserves_edits_and_refreshes_student_locks(self):
		import json
		import sqlite3

		from lms.lms.doctype.lms_quiz.lms_quiz import check_answer
		from lms.lms.laboratory.answers import identity, result
		from lms.lms.laboratory.reconcile import reconcile
		from lms.lms.utils import get_quiz_with_questions

		token = frappe.generate_hash(length=12)
		teacher = BaseTestUtils._create_user(
			f"locked-t-{token}@example.com", "Lab", "Teacher", ["Course Creator"]
		)
		student = BaseTestUtils._create_user(
			f"locked-s-{token}@example.com", "Lab", "Student", ["LMS Student"]
		)
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user(teacher.name)
		items = [dict(label=str(n), html=f"<p>Problem {token} {n}</p>", marks=2) for n in (7, 14)]
		pairs = [("1532", "1522"), ("3645", "2645")]
		with patch.object(api.bank, "grading", side_effect=[json.loads(result([a])) for a, _ in pairs]):
			created = api._insert(None, [dict(id="sample", items=items)], "Sample " + token, "sample")
		quiz = frappe.get_doc("LMS Quiz", created["name"])
		with patch("frappe.sendmail"):
			quiz_catalog.assign(
				quiz.name, student.name, str(frappe.utils.add_days(frappe.utils.today(), 3)), token
			)
		edited, pristine = [q.question for q in quiz.questions]
		frappe.db.set_value("LMS Question", edited, "marks", 1)
		frappe.db.set_value("LMS Quiz", quiz.name, "allow_self_check", 1)
		frappe.set_user(student.name)
		for name, (_, answer) in zip((edited, pristine), pairs, strict=True):
			self.assertEqual(check_answer(quiz.name, name, "User Input", json.dumps([answer])), 0)

		def database(*args):
			db = sqlite3.connect(":memory:")
			db.row_factory = sqlite3.Row
			db.executescript("""
				CREATE TABLE entries(items);
				ATTACH DATABASE ':memory:' AS grading;
				CREATE TABLE grading.keys(hash, payload);
				CREATE TABLE grading.evidence(hash, status, source, previous, payload);
			""")
			db.execute("INSERT INTO entries VALUES (?)", (json.dumps(items),))
			for item, (before, after) in zip(items, pairs, strict=True):
				db.execute("INSERT INTO grading.keys VALUES (?,?)", (identity(item), result([after])))
				db.execute(
					"INSERT INTO grading.evidence VALUES (?, 'corrected', 'https://example.org', ?, ?)",
					(identity(item), result([before]), result([after])),
				)
			return db

		frappe.set_user("Administrator")
		with patch.object(api.bank, "connect", side_effect=database):
			for expected in ("corrected", "verified"):
				actions = reconcile(apply=True)
				self.assertEqual(actions[edited], "manual")
				self.assertEqual(actions[pristine], expected)
		self.assertEqual(frappe.db.get_value("LMS Question", edited, "possibility_1"), "1532")
		frappe.set_user(student.name)
		checks = get_quiz_with_questions(quiz.name)["quiz"]["checked_answers"]
		self.assertEqual(checks[edited], {"answer": ["1522"], "correct": None})
		self.assertEqual(checks[pristine], {"answer": ["2645"], "correct": 1})
		self.assertEqual(check_answer(quiz.name, pristine, "User Input", '["2645"]'), 1)
		with self.assertRaises(frappe.ValidationError):
			check_answer(quiz.name, pristine, "User Input", '["3645"]')

	def test_twenty_theory_cards(self):
		import json

		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz

		token = frappe.generate_hash(length=12)
		teacher = BaseTestUtils._create_user(
			f"cards-t-{token}@example.com", "Lab", "Teacher", ["Course Creator"]
		)
		student = BaseTestUtils._create_user(
			f"cards-s-{token}@example.com", "Lab", "Student", ["LMS Student"]
		)
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user(teacher.name)
		quiz = frappe.get_doc(
			dict(
				doctype="LMS Quiz",
				title="Cards " + token,
				theory_cards=1,
				shuffle_questions=1,
				shuffle_options=1,
				passing_percentage=90,
			)
		).insert()
		for n in range(20):
			formula, answer = [
				("H₂SO₄", "Серная кислота"),
				("Fe₂(SO₄)₃", "Сульфат железа (III)"),
				("NH₄⁺", "Ион аммония"),
			][n % 3]
			q = frappe.get_doc(
				dict(
					doctype="LMS Question",
					question=formula,
					type="Choices",
					marks=1,
					option_1="Метан",
					option_2=answer,
					is_correct_2=1,
					explanation_2="Пояснение",
				)
			).insert()
			quiz.append("questions", dict(question=q.name, question_detail=formula, type="Choices", marks=1))
		quiz.save()
		self.assertEqual(quiz.total_marks, 20)
		quiz_catalog.regroup([quiz.name], [quiz_catalog.save_group("Cards " + token)])
		q.is_correct_1 = 1
		with self.assertRaises(frappe.ValidationError):
			q.save()
		with patch("frappe.sendmail"):
			quiz_catalog.assign(
				quiz.name, student.name, str(frappe.utils.add_days(frappe.utils.today(), 3)), token
			)
		frappe.set_user(student.name)
		from lms.lms.utils import get_quiz_with_questions

		data = get_quiz_with_questions(quiz.name)
		self.assertTrue(data["quiz"]["theory_cards"])
		self.assertTrue(data["quiz"]["shuffle_options"])
		rows = data["questions_by_name"]
		self.assertEqual(len(rows), 20)
		self.assertNotIn("is_correct_2", rows[q.name])
		result = submit_quiz(
			quiz.name,
			results=json.dumps(
				[
					dict(question_name=name, answer=[row["option_2"]])
					for name, row in reversed(list(rows.items()))
				]
			),
		)
		self.assertEqual(result["score"], 20)
