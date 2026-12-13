"""Grader integration through the private process API with a local synthetic GLM stream."""

import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime
from frappe.utils.background_jobs import get_redis_conn
from PIL import Image

from lms.lms import homework_attachments
from lms.lms.quiz_ai import agent, dispatcher, grading, runs
from lms.lms.test_homework_quiz_files import HomeworkQuizFilesBase, _multipart


class StubGLM(BaseHTTPRequestHandler):
	def log_message(self, *args):
		pass

	def do_POST(self):
		body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
		prompt = body["messages"][0]["content"]
		raw = body["messages"][1]["content"]
		data = json.loads(raw if isinstance(raw, str) else raw[0]["text"])
		if prompt.startswith(agent.EXTRACT):
			answer = {"tasks": [dict(id=t["id"], text=t["text"], complete=True) for t in data["tasks"]]}
		elif prompt.startswith(agent.READ):
			answer = {"parts": [dict(text="2 + 2 = 4", readable=True)]}
		elif prompt.startswith(agent.MATCH):
			answer = {
				"matches": [
					dict(task=data["tasks"][0]["id"], parts=list(data["parts"]), certain=True, conflict=False)
				]
			}
		else:
			answer = dict(
				answer="2 + 2 = 4", correct=True, status="checked", reason="ok", reference_answer="4"
			)
		self.send_response(200)
		self.end_headers()
		event = {"choices": [{"delta": {"content": json.dumps(answer)}, "finish_reason": "stop"}]}
		self.wfile.write(b"data: " + json.dumps(event).encode() + b"\n\n")


class TestGradingRuns(HomeworkQuizFilesBase):
	def test_arene_sheet(self):
		# Four tasks on five unique photos, one duplicate upload, continuations and a split page.
		tasks = [dict(id=str(n), scope="quiz", typed="") for n in range(1, 5)]
		parts = {str(n): dict(scope="shared", page=p) for n, p in enumerate([1, 2, 3, 4, 4, 5])}
		matches = [
			dict(task=t["id"], parts=ids, certain=True, conflict=False)
			for t, ids in zip(tasks, [["0"], ["1"], ["2", "3"], ["4", "5"]], strict=True)
		]
		self.assertEqual(len(agent.distribute(tasks, parts, matches)), 4)
		matches[0]["parts"].append("1")
		self.assertEqual(set(agent.distribute(tasks, parts, matches)), {"3", "4"})
		parts["5"]["scope"] = "other"
		self.assertEqual(set(agent.distribute(tasks, parts, matches)), {"3"})

	def test_no_solution_no_job(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz

		self.quiz.set("questions", [])
		self.quiz.append("questions", {"question": self.choice.name, "marks": 2})
		self.quiz.save()
		frappe.set_user(self.student.name)
		with patch.object(grading, "enabled", return_value=True), patch.object(grading, "enqueue") as enqueue:
			result = submit_quiz(
				self.quiz.name, results=json.dumps([dict(question_name=self.choice.name, answer=["4"])])
			)
			enqueue.assert_not_called()
			self.assertFalse(result["ai_review"])
			self.assertFalse(runs.active(result["submission"]))
			self.assertEqual(result["score"], 2)

	def test_empty_written_no_job(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz

		frappe.set_user(self.student.name)
		with patch.object(grading, "enabled", return_value=True), patch.object(grading, "enqueue") as enqueue:
			result = submit_quiz(
				self.quiz.name, results=json.dumps([dict(question_name=self.choice.name, answer=["4"])])
			)
			enqueue.assert_not_called()
			self.assertFalse(result["ai_review"])
			self.assertEqual(result["review_status"], "pending_review")

	def test_submit_and_late_teacher_grade(self):
		from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import save_submission_grades

		with patch.object(grading, "enabled", return_value=True):
			result = self._sit_quiz_with_bundle()
			name = result["submission"]
			self.assertTrue(result["ai_review"])
			doc = frappe.get_doc(runs.SUB, name)
			with patch.dict(frappe.flags, in_test=False):
				grading.enqueue(doc)
			run = frappe.get_doc(runs.RUN, runs.active(name).name)
			self.assertEqual(run.state, "queued")
			row = next(r for r in doc.result if r.question_type == "Open Ended")
			frappe.set_user(self.teacher.name)
			save_submission_grades(name, [{"name": row.name, "marks": 3}])
			dispatcher._apply(
				run, [dict(row=row.name, result=dict(answer="4", correct=True, status="checked"))], False
			)
			self.assertEqual(grading.status(name)["score"], 5)

	def test_slots(self):
		conn = get_redis_conn()
		key = "test-grading-slots-" + frappe.generate_hash(length=16)
		try:
			self.assertEqual(
				[conn.eval(dispatcher.CLAIM, 1, key, 10, 600, n) for n in range(11)], [1] * 10 + [0]
			)
		finally:
			conn.delete(key)

	def test_old_homework(self):
		png = io.BytesIO()
		Image.new("RGB", (50, 50), "white").save(png, "PNG")
		with patch("lms.lms.test_homework_quiz_files.PNG_1PX", png.getvalue()):
			name = self._sit_quiz_with_bundle()["submission"]
		frappe.set_user(self.student.name)
		for n in range(2):
			with _multipart(f"sheet{n}.txt", b"2. proof"):
				homework_attachments.upload_solution_file(self.assignment)
		with patch.object(grading, "enabled", return_value=True):
			with self.assertRaises(frappe.PermissionError):
				runs.start(submission=name)
			frappe.set_user(self.teacher.name)
			self.assertEqual(runs.panel(assignment=self.assignment)["choices"][0]["name"], name)
			args = dict(assignment=self.assignment, attempts=[name])
			self.assertEqual(runs.start(**args)["started"], 1)
			self.assertEqual(runs.start(**args)["started"], 0)
			frappe.db.set_value(runs.SUB, name, "creation", add_to_date(now_datetime(), seconds=-901))
			self.assertEqual(grading.status(name)["stage"], "queued")
			self.assertEqual(runs.panel(submission=name, show_queue=1)["items"][0]["position"], 1)
			server = ThreadingHTTPServer(("127.0.0.1", 0), StubGLM)
			thread = Thread(target=server.serve_forever, daemon=True)
			thread.start()
			try:
				config = dict(api_key="stub", url=f"http://127.0.0.1:{server.server_port}")
				with (
					patch.object(frappe.db, "commit"),
					patch.object(dispatcher.client, "settings", return_value=config),
				):
					group = [frappe.get_doc(runs.RUN, runs.active(name).name)]
					data = dispatcher._payload(group, get_redis_conn(), True)
					self.assertEqual(len(data["sheets"]), 2)
					dispatcher.pump()
			finally:
				server.shutdown()
				server.server_close()
			frappe.set_user(self.teacher.name)
			self.assertEqual(grading.status(name)["score"], 7)
			self.assertEqual(grading.status(name)["review_status"], "final")
			self.assertIsNone(runs.active(name))
			self.assertTrue(runs.panel(submission=name)["report"])
			frappe.set_user(self.student.name)
			with self.assertRaises(frappe.PermissionError):
				runs.panel(submission=name)
