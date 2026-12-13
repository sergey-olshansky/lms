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
		entries = [{"items": [{"html": "<p>Statement</p>", "marks": 2}]}]
		result = api._insert(None, entries, "Sample " + token, "sample")
		quiz = frappe.get_doc("LMS Quiz", result["name"])
		self.assertIn(quiz.name, [q.name for q in quiz_catalog.library()["quizzes"]])
		self.assertEqual(quiz.total_marks, 2)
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
