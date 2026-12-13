from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime

from lms.lms import homework_attachments
from lms.lms.quiz_ai import dispatcher, grading, homework, learner, runs
from lms.lms.test_homework_quiz_files import HomeworkQuizFilesBase, _multipart


class TestLearnerGrading(HomeworkQuizFilesBase):
	def setUp(self):
		super().setUp()
		self.enterContext(patch.object(grading, "enabled", return_value=True))
		frappe.set_user(self.student.name)
		self.hw = dict(assignment=self.assignment)

	def attach(self, file, text):
		with _multipart(file, text.encode()):
			return homework_attachments.upload_solution_file(self.assignment)

	def test_require_new_content_and_fifteen_minutes(self):
		self.assertEqual(learner.start(**self.hw)["state"], "hidden")
		self.attach("first.txt", "a=5")
		self.assertEqual(learner.status(**self.hw), {"state": "ready"})
		self.assertTrue(learner.start(**self.hw)["started"])
		run = homework.latest(self.assignment)
		self.assertEqual(learner.start(**self.hw), {"state": "running"})
		frappe.db.set_value(runs.RUN, run.name, "state", "done")
		self.attach("renamed.txt", "a=5")
		self.assertEqual(learner.start(**self.hw)["state"], "unchanged")
		self.attach("next.txt", "b=7")
		created = frappe.db.get_value(runs.RUN, run.name, "creation")
		with patch.object(learner, "now_datetime", return_value=add_to_date(created, seconds=899)):
			self.assertEqual(learner.start(**self.hw), dict(state="cooldown", retry_after=1))
		self.assertEqual(frappe.db.count(runs.RUN, self.hw), 1)
		with patch.object(learner, "now_datetime", return_value=add_to_date(created, seconds=900)):
			self.assertTrue(learner.start(**self.hw)["started"])
		self.assertEqual(frappe.db.count(runs.RUN, self.hw), 2)

	def test_roles_and_final_states(self):
		self.attach("first.txt", "a=1")
		for user in [self.teacher.name, self.outsider.name]:
			frappe.set_user(user)
			for endpoint in [learner.status, learner.start]:
				with self.assertRaises(frappe.PermissionError):
					endpoint(**self.hw)
		frappe.set_user(self.student.name)
		with self.assertRaises(frappe.PermissionError):
			runs.start(**self.hw)
		self.assertTrue(learner.start(**self.hw)["started"])
		frappe.db.set_value(runs.RUN, homework.latest(self.assignment).name, "state", "failed")
		self.assertEqual(learner.start(**self.hw)["state"], "unchanged")
		frappe.set_user(self.teacher.name)
		self.assertEqual(runs.start(**self.hw)["started"], 1)
		frappe.set_user(self.student.name)
		frappe.db.set_value(runs.HW, self.assignment, "status", "Done")
		self.assertEqual(learner.start(**self.hw)["state"], "hidden")
		frappe.db.set_value(runs.HW, self.assignment, "cancelled", 1)
		with self.assertRaises(frappe.PermissionError):
			learner.start(**self.hw)

	def test_shared_limits_between_homework_and_test(self):
		name = self._sit_quiz_with_bundle()["submission"]
		frappe.set_user(self.outsider.name)
		with self.assertRaises(frappe.PermissionError):
			learner.start(submission=name)
		frappe.set_user(self.student.name)
		self.assertTrue(learner.start(submission=name)["started"])
		job = runs.active(name)
		self.assertEqual(learner.start(**self.hw)["state"], "running")
		dispatcher._apply(frappe.get_doc(runs.RUN, job.name), [], False)
		self.assertEqual(learner.start(submission=name)["state"], "unchanged")
		self.assertFalse(learner.start(**self.hw).get("started"))
		self.attach("solution.txt", "More work")
		self.assertEqual(learner.start(**self.hw)["state"], "cooldown")
		frappe.db.set_value(runs.RUN, job.name, "creation", add_to_date(now_datetime(), minutes=-16))
		self.assertTrue(learner.start(**self.hw)["started"])
		self.assertTrue(runs.active(name))
		self.assertNotIn("report", learner.status(**self.hw))
		with self.assertRaises(frappe.PermissionError):
			homework.review(self.assignment)

	def test_resubmission_does_not_repeat_automatic_job(self):
		enqueue = grading.enqueue

		def auto(doc):
			with patch.dict(frappe.flags, in_test=False):
				enqueue(doc)

		with patch.object(grading, "enqueue", auto):
			first = self._sit_quiz_with_bundle()["submission"]
			job = runs.active(first)
			self.assertTrue(job)
			frappe.db.set_value(
				runs.RUN, job.name, dict(state="done", creation=add_to_date(now_datetime(), minutes=-30))
			)
			second = self._sit_quiz_with_bundle()
			self.assertFalse(second["ai_review"])
			self.assertFalse(runs.active(second["submission"]))
			self.assertIn("manual", [r["status"] for r in second["grading"]["rows"]])

	def test_auto_and_explicit_share_the_interval(self):
		name = self._sit_quiz_with_bundle()["submission"]
		frappe.set_user(self.student.name)
		(run,) = learner.automatic(frappe.get_doc(runs.SUB, name))
		dispatcher._apply(frappe.get_doc(runs.RUN, run), [], False)
		self.assertEqual(learner.start(submission=name)["state"], "cooldown")
		frappe.db.set_value(runs.RUN, run, "creation", add_to_date(now_datetime(), minutes=-16))
		self.assertTrue(learner.start(submission=name)["started"])
		self.assertIn("learner_check", grading.status(name))

	def test_learner_only_sees_verdict_counts(self):
		self.attach("file.txt", "a=1")
		learner.start(**self.hw)
		run = frappe.get_doc(runs.RUN, homework.latest(self.assignment).name)
		file = homework.shared(frappe.get_doc(runs.HW, self.assignment))[0]
		homework.finish(
			run,
			[dict(file=file.name, review=dict(status="accepted", reason="private", reference="key"))],
			False,
		)
		state = learner.status(**self.hw)
		self.assertEqual(state["message"], "Верно — 1")
		self.assertNotIn("private", str(state))
		self.assertNotIn("key", str(state))
