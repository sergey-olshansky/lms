import io
import json
import zipfile
from unittest.mock import patch

import frappe
from PIL import Image

from lms.lms import homework_api, homework_attachments
from lms.lms import homework_keys as keys
from lms.lms.quiz_ai import agent, grading, homework, runs
from lms.lms.test_homework_quiz_files import HomeworkQuizFilesBase, _multipart

GUIDE = "№ 33. а) Составить уравнение. б) Проверить корни.".encode()


class TestHomeworkKeys(HomeworkQuizFilesBase):
	def setUp(self):
		super().setUp()
		frappe.set_user(self.teacher.name)

	def attach(self, filename="guide.txt", content=GUIDE):
		with _multipart(filename, content):
			return keys.upload(runs.HW, self.assignment)

	def test_frozen_on_issue_and_restricted_to_scope(self):
		with _multipart("answers.txt", GUIDE):
			source = keys.upload(keys.TEMPLATE, self.template)
		issued = homework_api.assign_homework(
			homework=self.template,
			student=self.student.name,
			force=True,
			idempotency_key=frappe.generate_hash(length=24),
		)["name"]
		self.assertEqual(keys.list_keys(runs.HW, self.assignment), [])
		(copy,) = keys.list_keys(runs.HW, issued)
		self.assertNotEqual(copy["name"], source["name"])
		with self.assertRaises(frappe.PermissionError):
			keys.download(runs.HW, self.assignment, copy["name"])
		keys.remove(keys.TEMPLATE, self.template, source["name"])
		self.assertEqual(keys.list_keys(keys.TEMPLATE, self.template), [])
		keys.download(runs.HW, issued, copy["name"])
		self.assertEqual(frappe.local.response.filecontent, GUIDE)
		frappe.local.response = frappe._dict()
		keys.remove(runs.HW, issued, copy["name"])
		self.assertFalse(frappe.db.exists(keys.KEY, source["name"]))

	def test_no_student_or_outsider_access_even_with_id(self):
		guide = self.attach()
		with _multipart("answers.txt", GUIDE):
			source = keys.upload(keys.TEMPLATE, self.template)
		for user in [self.student.name, self.outsider.name]:
			frappe.set_user(user)
			for dt, name, key in [
				(runs.HW, self.assignment, guide["name"]),
				(keys.TEMPLATE, self.template, source["name"]),
			]:
				self.assertFalse(frappe.has_permission(keys.KEY, "read", doc=key))
				with self.assertRaises(frappe.PermissionError):
					keys.list_keys(dt, name)
				with self.assertRaises(frappe.PermissionError):
					keys.download(dt, name, key)
				with self.assertRaises(frappe.PermissionError):
					keys.remove(dt, name, key)
				with self.assertRaises(frappe.PermissionError), _multipart("answers.txt", GUIDE):
					keys.upload(dt, name)
		frappe.set_user(self.student.name)
		with _multipart("answer.txt", b"33. x=4"):
			homework_attachments.upload_solution_file(self.assignment)
		data = json.dumps(
			homework_api.get_homework_assignment(self.assignment), default=str, ensure_ascii=False
		)
		for secret in (guide["name"], guide["file_name"], GUIDE.decode()):
			self.assertNotIn(secret, data)
		with self.assertRaises(frappe.PermissionError):
			homework.review(self.assignment)
		frappe.set_user(self.teacher.name)
		homework_attachments.download_assignment_archive(assignment=self.assignment)
		with zipfile.ZipFile(io.BytesIO(frappe.local.response.filecontent)) as archive:
			self.assertEqual(archive.namelist(), ["solution/answer.txt"])
		frappe.local.response = frappe._dict()

	def test_invalid_and_duplicate_guides(self):
		self.attach()
		for filename, content in [
			("bad.pdf", b"invalid"),
			("empty.txt", b" "),
			("duplicate.txt", GUIDE),
			("bad.png", b"bad"),
		]:
			with self.assertRaises(frappe.ValidationError):
				self.attach(filename, content)
		with patch.object(keys, "LIMIT", len(GUIDE)), self.assertRaises(frappe.ValidationError):
			self.attach("more.txt", b"1")
		with self.assertRaises(frappe.PermissionError):
			keys.list_keys("LMS Quiz", self.quiz.name)
		self.assertEqual(len(keys.assigned(self.assignment)), 1)

	@patch.object(grading, "enabled", return_value=True)
	def test_only_loose_answers_graded_with_guides_and_results_expire(self, enabled):
		key = self.attach()
		pdf = io.BytesIO()
		Image.new("RGB", (50, 50), "white").save(pdf, "PDF")
		self.attach("guide.pdf", pdf.getvalue())
		frappe.set_user(self.student.name)
		photo = io.BytesIO()
		Image.new("RGB", (50, 50), "blue").save(photo, "PNG")
		with _multipart("work.png", photo.getvalue()):
			homework_attachments.upload_solution_file(self.assignment)
		frappe.set_user(self.teacher.name)
		self.assertEqual(runs.start(assignment=self.assignment)["started"], 1)
		with self.assertRaises(frappe.ValidationError):
			keys.remove(runs.HW, self.assignment, key["name"])
		run = frappe.get_doc(runs.RUN, homework.latest(self.assignment).name)
		with patch.object(grading.client, "settings", return_value={}):
			payload = homework.payload(run)
		body = payload["body"]
		self.assertEqual(body["guides"][0]["text"], GUIDE.decode())
		self.assertEqual(body["guides"][1]["images"], [1])
		(answer,) = body["answers"]
		self.assertEqual(answer["images"], [2])
		self.assertEqual(answer["text"], "")
		self.assertEqual(len(payload["images"]), 2)
		self.assertNotIn("guide.txt", str(body))
		events = []

		def ask(prompt, request, images):
			self.assertIn("проверь каждый пункт", prompt)
			return dict(
				results=[
					dict(
						id=answer["id"],
						status="checked",
						correct=True,
						question="№ 33",
						reason="Решение верно.",
						criteria=[
							dict(met=True, reason="а) Верно."),
							dict(met=True, reason="б) Корни проверены."),
						],
					)
				]
			)

		agent.check_homework(payload, ask, events.append)
		homework.finish(run, events, False)
		result = homework.review(self.assignment)
		self.assertEqual(result["loose"][0]["status"], "accepted")
		self.assertIn("✓ а) Верно.\n✓ б) Корни проверены.", result["loose"][0]["reason"])
		keys.remove(runs.HW, self.assignment, key["name"])
		result = homework.review(self.assignment)
		self.assertFalse(result["has_report"])
		self.assertEqual(result["loose"][0]["status"], "waiting")
		self.assertTrue(result["stale"])

	def test_partial_or_missing_criteria_require_review(self):
		body = dict(material="", source_pages=0, guides=[dict(text="а) 4 б) 6")], answers=[dict(id="page")])
		answer = dict(id="page", status="checked", correct=True, question="№ 33", reason="Оценка")
		for criteria in [[], [dict(met=True, reason="а) верно"), dict(met=False, reason="б) ошибка")]]:
			events = []
			answer["criteria"] = criteria
			agent.check_homework(dict(body=body, images=[]), lambda *_: dict(results=[answer]), events.append)
			self.assertEqual(events[0]["review"]["status"], "manual")
		self.assertIn("− б) ошибка", events[0]["review"]["reason"])
