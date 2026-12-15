from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from lms.lms import quiz_catalog
from lms.lms.laboratory import api
from lms.lms.test_helpers import BaseTestUtils


class TestLaboratory(IntegrationTestCase):
	def test_preview_shows_controls_without_answer_keys(self):
		keys = [
			dict(answers=["12"], count=3, unordered=True),
			dict(answers=["42"], count=0, unordered=False),
			{},
			None,
		]
		items = [{"html": "<p>Question</p>"} for _ in keys]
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

	def test_pending_keys_enqueue_then_reuse(self):
		rows = [{"id": "sample", "items": [{"label": "1"}]}]
		with patch.object(api.bank, "grading", return_value=None), patch("frappe.enqueue") as queued:
			with patch("frappe.utils.background_jobs.is_job_enqueued", return_value=False):
				self.assertEqual(api._prepare(None, rows, 0), dict(pending=1, total=1))
			with patch("frappe.utils.background_jobs.is_job_enqueued", return_value=True):
				self.assertEqual(api._prepare(None, rows, 1), dict(pending=1, total=1))
			queued.assert_called_once()

	def test_only_agreeing_answers_become_keys(self):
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
			self.assertEqual(db.execute("SELECT payload FROM keys").fetchall(), [(one,)])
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
