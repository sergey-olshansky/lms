"""Regression through the real quiz, private attachment and homework paths."""

import io
import json
from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime
from PIL import Image

from lms.lms import homework_attachments
from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz
from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import (
	finalize_submission_review,
	save_submission_grades,
)
from lms.lms.quiz_ai import grading
from lms.lms.quiz_ai.answers import matches
from lms.lms.quiz_submission_attachments import upload_quiz_attachment
from lms.lms.test_homework_quiz_files import HomeworkQuizFilesBase, _multipart


class TestQuizGrading(HomeworkQuizFilesBase):
	def test_notation(self):
		self.assertTrue(matches("H2SO4", "H₂SO₄"))
		self.assertTrue(matches("−1,50", " -1.5 "))
		self.assertFalse(matches("CO", "Co"))
		self.assertFalse(matches("1234567", "1234576"))
		self.assertTrue(matches("42", "24", True))

	def _sheet(self):
		frappe.set_user(self.student.name)
		buffer = io.BytesIO()
		Image.new("RGB", (200, 200), "white").save(buffer, "PNG")
		with _multipart("paper.png", buffer.getvalue()):
			upload_quiz_attachment(self.quiz.name)
		return submit_quiz(
			self.quiz.name, results="[]", question_pool=json.dumps([self.choice.name, self.open_ended.name])
		)

	def _run(self, submission, replies):
		# IntegrationTestCase owns the transaction. Don't let the RQ commit
		# boundary escape the test fixture.
		with (
			patch.object(frappe.db, "commit"),
			patch.object(frappe.db, "rollback"),
			patch.object(grading.client, "ask", side_effect=replies),
		):
			grading.run(submission)
		return frappe.get_doc("LMS Quiz Submission", submission)

	def test_all_on_paper_and_teacher_correction(self):
		result = self._sheet()
		self.assertEqual(result["auto_score_out_of"], 0)
		self.assertEqual([r["status"] for r in result["grading"]["rows"]], ["pending", "pending"])

		def replies(config, prompt, data, images, **kwargs):
			assert data["student_pages"] == len(images) == 1
			task = data["tasks"][0]
			assert "reference" not in task
			if task["kind"] == "choices":
				return {"results": [{"number": 1, "answer": "1", "verdict": "read"}]}
			return {"results": [{"number": 2, "answer": "2 + 2 = 4", "verdict": "accepted"}]}

		doc = self._run(result["submission"], replies)
		self.assertEqual((doc.review_status, doc.score), ("final", 7))
		frappe.set_user(self.teacher.name)
		save_submission_grades(doc.name, [{"name": doc.result[0].name, "marks": 0}])
		self.assertEqual(grading.status(doc.name)["score"], 2)

	def test_partial_failure_is_visible_to_both_and_can_be_closed(self):
		frappe.set_user(self.student.name)
		with _multipart("paper.txt", b"2. proof"):
			upload_quiz_attachment(self.quiz.name)
		r = submit_quiz(
			self.quiz.name,
			results=json.dumps([dict(question_name=self.choice.name, answer=["4"])]),
			question_pool=json.dumps([self.choice.name, self.open_ended.name]),
		)
		self.assertEqual(r["score"], 2)
		doc = self._run(r["submission"], TimeoutError())
		self.assertEqual((doc.review_status, doc.score), ("pending_review", 2))
		frappe.set_user(self.outsider.name)
		with self.assertRaises(frappe.PermissionError):
			grading.status(doc.name)
		for member in (self.student.name, self.teacher.name):
			frappe.set_user(member)
			self.assertEqual(grading.status(doc.name)["rows"][1]["status"], "manual")
			self.assertTrue(
				homework_attachments.list_attachments(self.assignment)["quiz_files"][0]["ai_manual"]
			)
		with self.assertRaises(frappe.ValidationError):
			finalize_submission_review(doc.name)
		save_submission_grades(doc.name, [{"name": doc.result[1].name, "marks": 5}])
		finalize_submission_review(doc.name)
		self.assertEqual(grading.status(doc.name)["score"], 7)

	def test_deadline_and_late_result(self):
		result = self._sheet()
		name = result["submission"]
		frappe.db.set_value(
			"LMS Quiz Submission", name, "creation", add_to_date(now_datetime(), seconds=-601)
		)
		self.assertEqual([r["status"] for r in grading.status(name)["rows"]], ["manual", "manual"])
		doc = frappe.get_doc("LMS Quiz Submission", name)
		frappe.set_user(self.teacher.name)
		save_submission_grades(name, [{"name": r.name, "marks": 0} for r in doc.result])
		grading._finish(name, {r.name: ("late answer", True) for r in doc.result}, final=True)
		finalize_submission_review(name)
		self.assertEqual(grading.status(name)["score"], 0)

	def test_expired_sheet_in_homework_without_student_polling(self):
		from lms import hooks
		from lms.lms.homework_api import get_homework_assignment

		self.assertIn("lms.lms.quiz_ai.grading.expire", hooks.scheduler_events["cron"]["* * * * *"])
		self.assertNotIn("lms.lms.quiz_ai.grading.expire", hooks.after_migrate)
		name = self._sheet()["submission"]
		frappe.set_user(self.teacher.name)
		future = add_to_date(now_datetime(), seconds=601)
		with patch.object(grading, "now_datetime", return_value=future):
			files = homework_attachments.list_attachments(self.assignment)["quiz_files"]
			self.assertTrue(files[0]["ai_manual"])
			self.assertFalse(files[0]["ai_pending"])
			review = get_homework_assignment(self.assignment)["requirements"][0]["reviews"][0]
			self.assertEqual(review["ai_state"], "manual")
			self.assertEqual(frappe.db.get_value("LMS Quiz Submission", name, "ai_state"), "pending")
			grading.expire()
			self.assertEqual(frappe.db.get_value("LMS Quiz Submission", name, "ai_state"), "manual")
			grading.expire()
			self.assertTrue(all(r["status"] == "manual" for r in grading.status(name)["rows"]))

	def test_forged_grades_and_repeat_uploads(self):
		self._sheet()
		second = self._sheet()
		frappe.set_user(self.teacher.name)
		bundles = homework_attachments.list_attachments(self.assignment)["quiz_files"]
		self.assertEqual([b["attempt_number"] for b in bundles], [2, 1])
		self.assertEqual(bundles[0]["submission"], second["submission"])
		frappe.set_user(self.student.name)
		result = submit_quiz(
			self.quiz.name,
			results=json.dumps(
				[
					dict(
						question_name=self.open_ended.name,
						answer=["guess"],
						marks=5,
						graded=1,
						ai_status="accepted",
						teacher_override=1,
					)
				]
			),
		)
		self.assertEqual(result["score"], 0)
		self.assertEqual(result["grading"]["rows"][0]["status"], "pending")
