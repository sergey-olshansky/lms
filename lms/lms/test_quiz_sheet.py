import json

import frappe

from lms.lms import quiz_sheet
from lms.lms.doctype.lms_quiz.lms_quiz import check_answer, submit_quiz
from lms.lms.test_homework_quiz_files import HomeworkQuizFilesBase
from lms.lms.utils import get_quiz_with_questions


class TestAnswerLocks(HomeworkQuizFilesBase):
	def setUp(self):
		super().setUp()
		frappe.db.set_value("LMS Quiz", self.quiz.name, "allow_self_check", 1)
		frappe.set_user(self.student.name)

	def check(self, value):
		return check_answer(self.quiz.name, self.choice.name, "Choices", json.dumps([value]), "initial")

	def test_no_key_does_not_lock_a_false_verdict(self):
		frappe.db.set_value("LMS Question", self.choice.name, "is_correct_1", 0)
		self.assertEqual(self.check("4"), {"deferred": True})
		self.assertFalse(quiz_sheet.current(self.quiz.name))

	def test_checked_choice_stays_locked_and_private(self):
		self.assertEqual(self.check("5"), 0)
		self.assertEqual(self.check("5"), 0)
		self.assertFalse(frappe.has_permission(quiz_sheet.LOCK, "read"))
		doc = get_quiz_with_questions(self.quiz.name)
		self.assertFalse(doc["quiz"]["show_answers"])
		self.assertNotIn("is_correct_1", doc["questions_by_name"][self.choice.name])
		self.assertEqual(doc["quiz"]["checked_answers"][self.choice.name], {"answer": ["5"], "correct": 0})
		with self.assertRaises(frappe.ValidationError):
			self.check("4")
		frappe.set_user(self.outsider.name)
		self.assertEqual(quiz_sheet.current(self.quiz.name), {})
		with self.assertRaises(frappe.PermissionError):
			self.check("5")

	def test_submit_and_draft_cannot_override_or_drop_checked_answers(self):
		self.assertEqual(self.check("4"), 1)
		changed = [{"question_name": self.choice.name, "answer": ["5"]}]
		with self.assertRaises(frappe.ValidationError):
			quiz_sheet.enforce(self.quiz.name, changed)
		for rows in (changed, []):
			with self.assertRaises(frappe.ValidationError):
				submit_quiz(self.quiz.name, json.dumps(rows))
		changed[0]["answer"] = ["4"]
		submit_quiz(self.quiz.name, json.dumps(changed))
		self.assertEqual(quiz_sheet.current(self.quiz.name), {})
		with self.assertRaises(frappe.ValidationError):
			self.check("5")

	def test_cannot_use_an_arbitrary_answer_type_or_question(self):
		with self.assertRaises(frappe.ValidationError):
			check_answer(self.quiz.name, self.open_ended.name, "Choices", '["4"]')
		with self.assertRaises(frappe.ValidationError):
			self.check("not an option")
		frappe.db.set_value("LMS Quiz", self.quiz.name, "allow_self_check", 0)
		with self.assertRaises(frappe.PermissionError):
			self.check("4")
		self.assertFalse(quiz_sheet.current(self.quiz.name))

	def test_typed_answer_and_independent_choices(self):
		frappe.set_user("Administrator")
		q = frappe.get_doc(
			{"doctype": "LMS Question", "question": "Number?", "type": "User Input", "possibility_1": "012"}
		).insert()
		self.quiz.reload()
		self.quiz.append("questions", {"question": q.name, "marks": 1})
		self.quiz.save()
		frappe.set_user(self.student.name)
		self.assertEqual(check_answer(self.quiz.name, q.name, "User Input", '["012"]'), 1)
		self.assertEqual(self.check("5"), 0)
		self.assertEqual(len(quiz_sheet.current(self.quiz.name)), 2)
		with self.assertRaises(frappe.ValidationError):
			check_answer(self.quiz.name, q.name, "User Input", '["12"]')

	def test_grouping_by_image_source_preserves_hidden_keys(self):
		from lms.patches.v2_0 import quiz_sheet_checks

		frappe.set_user("Administrator")
		frappe.db.set_value("LMS Quiz", self.quiz.name, "allow_self_check", 0)
		frappe.db.set_value(
			"LMS Question", self.choice.name, "question", '<img src="/private/files/chemedge-task-17.png">'
		)
		quiz_sheet_checks.execute()
		self.assertEqual(
			tuple(frappe.db.get_value("LMS Quiz", self.quiz.name, ["allow_self_check", "show_answers"])),
			(1, 0),
		)
