from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from lms.lms import quiz_catalog
from lms.lms.laboratory import api
from lms.lms.test_helpers import BaseTestUtils


class TestLaboratory(IntegrationTestCase):
	def test_sample_is_assignable_but_immutable(self):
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
		from lms.lms.doctype.lms_quiz.lms_quiz import check_input_answers, verify_answer

		self.assertEqual(
			[q.type for q in quiz.questions], ["Choices", "User Input", "User Input", "Open Ended"]
		)
		a, b, c, _ = [q.question for q in quiz.questions]
		self.assertTrue(verify_answer(a, ["5", "2"]))
		self.assertFalse(verify_answer(a, ["5"]))
		self.assertTrue(check_input_answers(b, "314"))
		self.assertFalse(check_input_answers(b, "221"))
		self.assertTrue(check_input_answers(c, "2.50"))
		with self.assertRaises(frappe.PermissionError):
			quiz.laboratory_origin = ""
			quiz.save()
		with self.assertRaises(frappe.PermissionError):
			question = frappe.get_doc("LMS Question", quiz.questions[0].question)
			question.question = "Changed"
			question.save()
		due = str(frappe.utils.add_days(frappe.utils.today(), 3))
		with patch.object(frappe, "sendmail"):
			self.assertTrue(quiz_catalog.assign(quiz.name, student.name, due, token)["name"])
		frappe.set_user(student.name)
		self.assertTrue(frappe.has_permission("LMS Quiz", "read", doc=quiz.name))
		with self.assertRaises(frappe.PermissionError):
			api.catalog()
