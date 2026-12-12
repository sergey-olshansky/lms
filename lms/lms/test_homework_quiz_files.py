# Copyright (c) 2026, tutor LMS contributors
# For license information, please see license.txt

"""Owner clarification #1904-B: a homework whose requirements include a
written-solution quiz shows that quiz's submission file bundle in the
homework's files section as its OWN block -- never mixed into the common
solution files -- and the teacher can export EVERYTHING (common files + quiz
bundles) as one archive.

Covered contract:

- ``list_attachments`` returns a separate ``quiz_files`` section per required
  written-solution quiz, carrying the student's latest bundle rows.
- ``download_quiz_bundle_file`` streams one quiz file to the assignment's
  student or teacher (the homework's own viewer authority -- the teacher need
  not be the quiz's reviewer), and refuses anyone else.
- ``download_assignment_archive`` is the teacher-only one-click export: the
  common solution files plus every quiz bundle, each quiz in its own folder.
"""

import io
import json
import unittest
import zipfile
from contextlib import contextmanager

import frappe
from frappe.tests import IntegrationTestCase
from werkzeug.datastructures import FileStorage

from lms.lms import homework_api, homework_attachments
from lms.lms.test_helpers import BaseTestUtils as B

PNG_1PX = bytes.fromhex(
	"89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
	"0000000d4944415478da6364f8cfc00000030101006b04e9a70000000049454e44ae426082"
)


@contextmanager
def _multipart(filename: str, content: bytes):
	"""Fake the multipart transport the browser posts: request.files['file']."""
	real = getattr(frappe.local, "request", None)
	frappe.local.request = frappe._dict(headers={}, files={"file": FileStorage(stream=io.BytesIO(content), filename=filename)})
	try:
		yield
	finally:
		frappe.local.request = real


class HomeworkQuizFilesBase(B, IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		token = frappe.generate_hash(length=10)

		self.teacher = B._create_user(
			f"qz-t-{token}@example.com", "Qz", "Teach", ["Course Creator", "LMS Student"]
		)
		self.student = B._create_user(
			f"qz-s-{token}@example.com", "Qz", "Stud", ["LMS Student"]
		)
		self.outsider = B._create_user(
			f"qz-o-{token}@example.com", "Qz", "Other", ["LMS Student"]
		)

		# The course belongs to the homework's teacher, but the QUIZ stays
		# Administrator's own: the teacher is NOT the quiz's reviewer, so every
		# read below exercises the homework's own authority, never the quiz's.
		frappe.set_user(self.teacher.name)
		self.course = B._create_course(
			title=f"QZ Course {token}", instructor=self.teacher.name
		)
		frappe.set_user("Administrator")

		choice = frappe.new_doc("LMS Question")
		choice.update(
			{
				"question": "2 + 2 = ?",
				"type": "Choices",
				"option_1": "4",
				"is_correct_1": 1,
				"option_2": "5",
				"is_correct_2": 0,
			}
		)
		choice.save()
		self.choice = choice

		open_ended = frappe.new_doc("LMS Question")
		open_ended.update(
			{"question": "Explain your solution.", "type": "Open Ended", "marks": 5}
		)
		open_ended.save()
		self.open_ended = open_ended

		self.quiz = frappe.new_doc("LMS Quiz")
		self.quiz.update(
			{
				"title": f"QZ quiz {token}",
				"course": self.course.name,
				"passing_percentage": 50,
				"show_answers": 0,
			}
		)
		for question, marks in [(self.choice, 2), (self.open_ended, 5)]:
			self.quiz.append("questions", {"question": question.name, "marks": marks})
		self.quiz.save()
		self.quiz_title = self.quiz.title

		frappe.set_user(self.teacher.name)
		self.template = homework_api.save_homework(
			title=f"QZ hw {token}",
			days=3,
			items=[{"source_type": "Quiz", "name": self.quiz.name}],
		)["name"]
		self.assignment = homework_api.assign_homework(
			homework=self.template,
			student=self.student.name,
			idempotency_key=frappe.generate_hash(length=24),
		)["name"]
		frappe.set_user("Administrator")

	def _sit_quiz_with_bundle(self):
		"""The student stages one bundle file, then sits the quiz with no typed
		open answer (#1902): the bundle binds to the attempt."""
		from lms.lms.quiz_submission_attachments import upload_quiz_attachment

		frappe.set_user(self.student.name)
		uploaded = None
		try:
			with _multipart("solution.png", PNG_1PX):
				uploaded = upload_quiz_attachment(self.quiz.name)

			from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz

			return submit_quiz(
				self.quiz.name,
				results=json.dumps(
					[{"question_name": self.choice.name, "answer": ["4"]}]
				),
				question_pool=json.dumps(
					[self.choice.name, self.open_ended.name]
				),
			)
		finally:
			frappe.set_user("Administrator")
			self.assertTrue(uploaded and uploaded.get("name"))


class TestQuizBundleSection(HomeworkQuizFilesBase):
	def test_resume_review_from_homework_and_finish_after_autosave(self):
		from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import (
			save_submission_grades, finalize_submission_review,
		)
		from lms.lms.quiz_submission_attachments import get_submission_attachments

		submission = self._sit_quiz_with_bundle()["submission"]
		frappe.set_user(self.student.name)
		self.assertNotIn("reviews", homework_api.get_homework_assignment(self.assignment)["requirements"][0])

		frappe.set_user(self.teacher.name)
		def requirement():
			return homework_api.get_homework_assignment(self.assignment)["requirements"][0]

		row = requirement()
		self.assertEqual(row["status"], "Awaiting Grading")
		self.assertEqual(row["reviews"][0]["submission"], submission)
		self.assertTrue(row["reviews"][0]["pending"])
		doc = frappe.get_doc("LMS Quiz Submission", submission)
		doc.check_permission("read")
		attachment = get_submission_attachments(submission)["rows"][0]["name"]
		file_row = frappe.get_doc("LMS Quiz Submission Attachment", attachment)
		file_row.check_permission("read")
		written = next(r.name for r in doc.result if r.question_type == "Open Ended")
		grade = [{"name": written, "marks": 4, "graded": 1}]
		save_submission_grades(submission, grade)
		self.assertEqual(requirement()["status"], "Awaiting Grading")
		self.assertEqual(frappe.db.get_value("LMS Quiz Result", written, "marks"), 4)
		frappe.set_user(self.outsider.name)
		with self.assertRaises(frappe.PermissionError):
			file_row.check_permission("read")
		with self.assertRaises(frappe.PermissionError):
			save_submission_grades(submission, grade)
		frappe.set_user(self.teacher.name)
		finalize_submission_review(submission)
		self.assertEqual(requirement()["status"], "Completed")
		self.assertFalse(requirement()["reviews"][0]["pending"])
		with self.assertRaises(frappe.ValidationError):
			save_submission_grades(submission, grade)


	def test_list_attachments_carries_a_separate_quiz_files_section(self):
		frappe.set_user(self.student.name)
		with _multipart("common.txt", b"homework solution"):
			homework_attachments.upload_solution_file(
				doctype="LMS Homework Assignment", docname=self.assignment
			)
		self._sit_quiz_with_bundle()

		# The teacher reads the work: common files in rows, the quiz bundle in
		# its own clearly-labeled section.
		frappe.set_user(self.teacher.name)
		state = homework_attachments.list_attachments(self.assignment)
		self.assertEqual(len(state["rows"]), 1)
		self.assertEqual(state["rows"][0]["file_name"], "common.txt")

		self.assertEqual(len(state["quiz_files"]), 1)
		section = state["quiz_files"][0]
		self.assertEqual(section["quiz"], self.quiz.name)
		self.assertEqual(section["quiz_title"], self.quiz_title)
		self.assertEqual(len(section["rows"]), 1)
		self.assertEqual(section["rows"][0]["file_name"], "solution.png")

	def test_no_section_without_required_open_quiz_bundle(self):
		# A quiz with no Open Ended question carries no bundle, so no section.
		state = homework_attachments.list_attachments(self.assignment)
		self.assertEqual(state["quiz_files"], [])


class TestQuizBundleFileDownload(HomeworkQuizFilesBase):
	def setUp(self):
		super().setUp()
		response = self._sit_quiz_with_bundle()
		self.submission = response["submission"]
		self.attachment = frappe.get_all(
			"LMS Quiz Submission Attachment",
			filters={"submission": self.submission},
			pluck="name",
		)[0]

	def _download(self):
		homework_attachments.download_quiz_bundle_file(
			assignment=self.assignment, attachment=self.attachment
		)
		content = frappe.local.response.get("filecontent")
		frappe.local.response = frappe._dict()
		return content

	def test_teacher_streams_the_quiz_file_through_homework_authority(self):
		# The teacher is neither the quiz's owner nor its reviewer.
		frappe.set_user(self.teacher.name)
		self.assertEqual(self._download(), PNG_1PX)

	def test_student_streams_their_own_quiz_file(self):
		frappe.set_user(self.student.name)
		self.assertEqual(self._download(), PNG_1PX)

	def test_outsider_is_refused(self):
		frappe.set_user(self.outsider.name)
		with self.assertRaises(frappe.PermissionError):
			homework_attachments.download_quiz_bundle_file(
				assignment=self.assignment, attachment=self.attachment
			)


class TestAssignmentArchive(HomeworkQuizFilesBase):
	def setUp(self):
		super().setUp()
		frappe.set_user(self.student.name)
		with _multipart("common.txt", b"homework solution"):
			homework_attachments.upload_solution_file(
				doctype="LMS Homework Assignment", docname=self.assignment
			)
		frappe.set_user("Administrator")
		self._sit_quiz_with_bundle()

	def _archive_names(self):
		homework_attachments.download_assignment_archive(assignment=self.assignment)
		content = frappe.local.response.get("filecontent")
		filename = frappe.local.response.get("filename")
		frappe.local.response = frappe._dict()
		self.assertTrue(filename.endswith(".zip"))
		with zipfile.ZipFile(io.BytesIO(content)) as archive:
			return archive.namelist()

	def test_teacher_export_contains_common_files_and_each_quiz_bundle(self):
		frappe.set_user(self.teacher.name)
		names = self._archive_names()
		self.assertIn("solution/common.txt", names)
		quiz_entries = [name for name in names if name.startswith("quiz-") and name.endswith("solution.png")]
		self.assertEqual(len(quiz_entries), 1)
		# The quiz's files never blend into the common solution folder.
		self.assertNotIn("solution/solution.png", names)

	def test_student_cannot_export_the_archive(self):
		frappe.set_user(self.student.name)
		with self.assertRaises(frappe.PermissionError):
			homework_attachments.download_assignment_archive(assignment=self.assignment)


if __name__ == "__main__":
	unittest.main()
