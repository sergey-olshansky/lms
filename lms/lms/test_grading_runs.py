"""Grader integration through the private process API with a local synthetic GLM stream."""

import io
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime
from frappe.utils.background_jobs import get_redis_conn
from PIL import Image

from lms.lms import homework_attachments, homework_keys
from lms.lms.quiz_ai import agent, client, dispatcher, grading, homework, runs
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
		elif prompt.startswith(agent.HOMEWORK):
			answer = {
				"results": [
					dict(
						id=a["id"],
						status="checked",
						correct=False,
						question=data["material"],
						reason="Ответ не совпадает с " + data["guides"][0]["text"]
						if data.get("guides")
						else "Ответ не совпадает",
						reference_answer="5",
						criteria=[dict(met=False, reason="Сумма вычислена неверно")],
					)
					for a in data["answers"]
				]
			}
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

	def test_missing_keys_fall_back_but_definite_wrong_stays_graded(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz

		short = frappe.get_doc(
			dict(
				doctype="LMS Question", question="Сколько будет 3 + 4?", type="User Input", possibility_1="7"
			)
		).insert()
		self.quiz.set("questions", [])
		for item in (self.choice, short):
			self.quiz.append("questions", {"question": item.name, "marks": 2})
		self.quiz.save()
		# Legacy imported key is blank. The valid key on the other question rejects "5".
		frappe.db.set_value("LMS Question", short.name, "possibility_1", " ")
		frappe.set_user(self.student.name)
		with patch.object(grading, "enabled", return_value=True):
			result = submit_quiz(
				self.quiz.name,
				results=json.dumps(
					[
						dict(question_name=self.choice.name, answer=["5"]),
						dict(question_name=short.name, answer=["7"]),
					]
				),
			)
			self.assertTrue(result["ai_review"])
			doc = frappe.get_doc(runs.SUB, result["submission"])
			self.assertEqual([r.graded for r in doc.result], [1, 0])
			self.assertEqual(result["auto_score_out_of"], 2)
			runs.create([doc], automatic=True)
			run = frappe.get_doc(runs.RUN, runs.active(doc.name).name)
			tasks = dispatcher._payload([run], get_redis_conn(), True)["tasks"]
			self.assertEqual(len(tasks), 1)
			self.assertTrue(tasks[0]["needs_judgment"])
			self.assertEqual(tasks[0]["typed"], "7")
			dispatcher._apply(
				run,
				[dict(row=tasks[0]["id"], result=dict(answer="7", correct=True, status="checked"))],
				False,
			)
			updated = frappe.get_doc(runs.SUB, doc.name)
			self.assertEqual((updated.score, updated.review_status), (2, "final"))
			self.assertEqual(updated.result[0].marks, 0)

	def test_choice_without_verdict_has_options_and_defers_to_agent(self):
		from lms.lms.doctype.lms_quiz import lms_quiz

		self.quiz.set("questions", [])
		self.quiz.append("questions", {"question": self.choice.name, "marks": 2})
		self.quiz.save()
		frappe.set_user(self.student.name)
		with (
			patch.object(grading, "enabled", return_value=True),
			patch.object(lms_quiz, "verify_answer", return_value=None),
		):
			result = lms_quiz.submit_quiz(
				self.quiz.name, results=json.dumps([dict(question_name=self.choice.name, answer=["4"])])
			)
			self.assertTrue(result["ai_review"])
			doc = frappe.get_doc(runs.SUB, result["submission"])
			runs.create([doc], automatic=True)
			run = frappe.get_doc(runs.RUN, runs.active(doc.name).name)
			task = dispatcher._payload([run], get_redis_conn(), True)["tasks"][0]
			self.assertEqual(task["options"], {1: "4", 2: "5"})
			self.assertTrue(task["needs_judgment"])
			dispatcher._apply(run, [dict(row=task["id"], result=dict(answer="4", status="unchecked"))], False)
			self.assertEqual(grading.status(doc.name)["rows"][0]["status"], "manual")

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

	def test_learner_only_submits_and_reads_status(self):
		enqueue = grading.enqueue

		def queue_attempt(doc):
			with patch.dict(frappe.flags, in_test=False):
				enqueue(doc)

		with (
			patch.object(grading, "enabled", return_value=True),
			patch.object(grading, "enqueue", queue_attempt),
		):
			name = self._sit_quiz_with_bundle()["submission"]
			frappe.set_user(self.student.name)
			job = runs.active(name)
			self.assertEqual(job.state, "queued")
			for params in ({"submission": name}, {"assignment": self.assignment}):
				for method in (runs.start, runs.panel):
					with self.assertRaises(frappe.PermissionError):
						method(**params)
			status = grading.status(name)
			self.assertNotIn("report", status)
			self.assertIn("pending", [row["status"] for row in status["rows"]])
			self.assertEqual(runs.active(name).name, job.name)
			frappe.set_user(self.teacher.name)
			self.assertTrue(runs.panel(submission=name)["choices"][0]["busy"])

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

	def test_unreadable_page_keeps_uncertain_answers_for_review(self):
		tasks = [dict(id="a", scope="one", typed="", image=None)]
		data = dict(
			tasks=tasks,
			sources=[],
			sheets={
				"first": dict(scope="shared", image="img", text=""),
				"second": dict(scope="one", image="damaged", text=""),
			},
		)
		progress = []

		def ask(prompt, body, images):
			if prompt == agent.EXTRACT:
				return {"tasks": [dict(id="a", complete=True, text="Задача")]}
			if prompt == agent.READ:
				if images == ["damaged"]:
					raise ValueError("invalid transcription")
				return {"parts": [dict(readable=True, text="1. Решение")]}
			return {"matches": [dict(task="a", certain=True, conflict=False, parts=["f1"])]}

		mapped = agent.prepare(data, ask, progress.append)
		self.assertTrue(mapped["a"]["task"]["missing_page"])
		self.assertEqual([e["page"] for e in progress if "page" in e], [1, 2])

	def test_mixed_subparts_cannot_be_graded_zero_or_full(self):
		count = agent.subpart_count("Арены. 1) Формула вещества 2) Структура 3) Уравнение реакции")
		self.assertEqual(count, 3)
		self.assertEqual(agent.subpart_count("Ca(OH)2 + 2HCl"), 0)
		for correct in (True, False):
			self.assertTrue(agent.consistent_parts(dict(correct=correct, subparts=[correct] * 3), count))
			for parts in ([True, True, False], [True, None, True], [], [False], [True, True, 1]):
				self.assertFalse(agent.consistent_parts(dict(correct=correct, subparts=parts), count))

	def test_slots(self):
		conn = get_redis_conn()
		key = "test-grading-slots-" + frappe.generate_hash(length=16)
		try:
			self.assertEqual(
				[conn.eval(dispatcher.CLAIM, 1, key, 10, 600, n) for n in range(11)], [1] * 10 + [0]
			)
		finally:
			conn.delete(key)

	def test_separate_files_without_attempt_and_private_report(self):
		frappe.db.set_value(runs.HW, self.assignment, "details", "<p>Сложите 2 и 3</p>")
		frappe.set_user(self.student.name)
		with _multipart("loose.txt", b"2+3=4"):
			homework_attachments.upload_solution_file(self.assignment)
		with patch.object(grading, "enabled", return_value=True):
			for user in [self.student.name, self.outsider.name]:
				frappe.set_user(user)
				for method in (homework.review, homework.download, runs.start, runs.panel):
					with self.assertRaises(frappe.PermissionError):
						method(assignment=self.assignment)
			frappe.set_user(self.teacher.name)
			with _multipart("key.txt", b"2+3=5"):
				homework_keys.upload(runs.HW, self.assignment)
			self.assertEqual(runs.start(assignment=self.assignment)["started"], 1)
			self.assertEqual(runs.start(assignment=self.assignment)["started"], 0)
			self.assertTrue(runs.panel(assignment=self.assignment)["items"])
			server = ThreadingHTTPServer(("127.0.0.1", 0), StubGLM)
			Thread(target=server.serve_forever, daemon=True).start()
			try:
				config = dict(api_key="stub", url=f"http://127.0.0.1:{server.server_port}")
				with (
					patch.object(frappe.db, "commit"),
					patch.object(dispatcher.client, "settings", return_value=config),
				):
					dispatcher.pump()
			finally:
				server.shutdown()
				server.server_close()
			frappe.set_user(self.teacher.name)
			report = homework.review(self.assignment)
			self.assertEqual(report["loose"][0]["status"], "rejected")
			self.assertEqual(report["loose"][0]["ai_decision"], "rejected")
			self.assertIn("Сложите 2 и 3", report["loose"][0]["question"])
			self.assertIn("2+3=5", report["loose"][0]["reason"])
			self.assertFalse(report["tests"][0]["attempts"])
			report["loose"][0]["reason"] = "<script>test</script>"
			self.assertIn("&lt;script&gt;", homework.report_html(report))
			frappe.db.set_value(runs.HW, self.assignment, "details", "Другие условия")
			self.assertFalse(homework.review(self.assignment)["has_report"])

	def test_mixed_files_and_duplicate_filenames(self):
		frappe.set_user(self.student.name)
		for line in (b"first", b"second", b"first"):
			with _multipart("same.txt", line):
				homework_attachments.upload_solution_file(self.assignment)
		frappe.set_user(self.teacher.name)
		hw = runs._homework(self.assignment)
		rows = homework.shared(hw)
		used = rows[0]
		entry = {"evidence": [dict(file=used.file_name, attachment=used.name)]}
		remaining = homework.remaining_files(
			hw, rows, {"test": [frappe._dict(name="example")]}, {"example": {"row": entry}}
		)
		self.assertEqual([r.name for r in remaining], [rows[1].name])
		self.assertFalse(homework.resolve({"evidence": [dict(file="same.txt")]}, rows))

	def test_materials_only_use_visible_lesson_text_and_vouched_files(self):
		from lms.lms.doctype.course_lesson import course_lesson

		lesson = frappe._dict(
			body="",
			instructor_content="teacher secret",
			content=json.dumps(
				{
					"blocks": [
						{"type": "paragraph", "data": {"text": "<p>Задача 2</p>"}},
						{"type": "pdf", "data": {"url": "/private/files/lesson.pdf"}},
						{"type": "pdf", "data": {"url": "/private/files/foreign.pdf"}},
						{"type": "quiz", "data": {"text": "not homework"}},
					]
				}
			),
		)
		with (
			patch.object(course_lesson, "can_access_lesson", return_value=True),
			patch.object(course_lesson, "_resolve_lesson_references", side_effect=lambda url: url),
			patch.object(
				course_lesson,
				"_references_vouched_by_owner",
				side_effect=lambda url: [("lesson", False)] if url.endswith("/lesson.pdf") else [],
			),
			patch.object(frappe, "get_doc", return_value=lesson),
			patch.object(frappe.db, "get_value", return_value="file") as lookup,
		):
			texts, files = homework._lesson_sources(
				frappe._dict(teacher=self.teacher.name), frappe._dict(lesson="lesson")
			)
		self.assertEqual("".join(texts), "Задача 2")
		self.assertEqual(files, ["file"])
		lookup.assert_called_once_with("File", {"file_url": "/private/files/lesson.pdf"}, "name")

	def test_loose_file_without_material_does_not_invent_a_grade(self):
		output = []
		body = dict(material="", source_pages=0, answers=[dict(id="loose")])
		agent.check_homework(dict(body=body, images=[]), self.fail, output.append)
		self.assertEqual(output[0]["review"]["status"], "manual")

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
			self.assertIn("Без оценки", homework.report_html(homework.review(self.assignment)))
			with _multipart("key.txt", b"secret-guide"):
				guide = homework_keys.upload(runs.HW, self.assignment)
			args = dict(assignment=self.assignment)
			self.assertEqual(runs.start(**args)["started"], 1)
			self.assertEqual(runs.start(**args)["started"], 0)
			frappe.db.set_value(
				runs.HW, self.assignment, "assigned_at", add_to_date(now_datetime(), seconds=-1000)
			)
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
					patch.object(dispatcher, "time", wraps=time) as clock,
				):
					group = [frappe.get_doc(runs.RUN, runs.active(name).name)]
					data = dispatcher._payload(group, get_redis_conn(), True)
					self.assertEqual(len(data["sheets"]), 2)
					self.assertNotIn("secret-guide", str(data))
					# RQ intake closes during preparation. Grading must continue
					# immediately even without a second wake-up from the scheduler.
					ticks = iter([0, 599])
					clock.monotonic.side_effect = lambda: next(ticks, 601)
					dispatcher.pump()
					self.assertIsNone(runs.active(name))
					# The homework pass starts only after the quiz has committed.
					dispatcher.pump()
			finally:
				server.shutdown()
				server.server_close()
			frappe.set_user(self.teacher.name)
			self.assertEqual(grading.status(name)["score"], 7)
			self.assertEqual(grading.status(name)["review_status"], "final")
			self.assertIsNone(runs.active(name))
			report = runs.panel(submission=name)["report"]
			self.assertIn("accepted", [item["ai_decision"] for item in report.values()])
			review = homework.review(self.assignment)
			self.assertFalse(review["loose"])
			items = review["tests"][0]["attempts"][0]["items"]
			for item in items:
				if item["name"] in report:
					self.assertEqual(item["ai_decision"], report[item["name"]]["ai_decision"])
			self.assertEqual(homework.latest(self.assignment).state, "done")
			homework_keys.remove(runs.HW, self.assignment, guide["name"])
			self.assertEqual(homework.review(self.assignment)["tests"], review["tests"])
			frappe.set_user(self.student.name)
			with self.assertRaises(frappe.PermissionError):
				runs.panel(submission=name)

	def test_large_homework_selects_sources_and_preserves_partial_results(self):
		body = dict(
			material="",
			source_pages=30,
			guides=[dict(images=[31], text="key")],
			answers=[dict(id=str(n), images=[32 + n], text="") for n in range(9)],
		)
		index = [dict(document=1, page=n, text="condition", visual=n == 3) for n in range(1, 31)]
		data = dict(body=body, page_index=index, images=list(range(1, 41)))

		def ask(prompt, request, images):
			if prompt == agent.LINK:
				self.assertEqual(images, list(range(32, 41)))
				return {"links": []}
			if prompt == agent.PAGE_INDEX:
				self.assertEqual(images, [3])
				return {"pages": [dict(page=1, description="reaction")]}
			if prompt == agent.SELECT:
				self.assertEqual(len(images), 3)
				self.assertEqual(len(request["pages"]), 30)
				self.assertEqual(request["pages"][3]["graphics"], "reaction")
				return {
					"matches": [
						dict(id=a["id"], pages=[3, 4, 4, 0, 31, 100], certain=True, tasks="reaction")
						for a in request["answers"]
					]
				}
			self.assertIn(prompt, (agent.HOMEWORK, agent.AUDIT))
			self.assertEqual(images[:3], [3, 4, 31])
			self.assertEqual(request["source_pages"], 2)
			self.assertEqual(request["guides"][0]["images"], [3])
			self.assertEqual(request["answers"][0]["images"], [4])
			if images[3] == 35:
				raise ValueError("incomplete response")
			return dict(
				results=[
					dict(
						id=a["id"],
						sources=[1],
						calculation="ok",
						correct=True,
						status="checked",
						question="Q",
						reason="OK",
						criteria=[dict(met=True, reason="ok")],
					)
					for a in request["answers"]
				]
			)

		events = []
		agent.check_homework(data, ask, events.append)
		self.assertTrue(events[-1]["failed"])
		reviews = {e["file"]: e["review"]["status"] for e in events if "file" in e}
		self.assertEqual(len(reviews), 9)
		self.assertEqual([k for k, v in reviews.items() if v == "manual"], ["3", "4", "5"])
		self.assertEqual(sum(v == "accepted" for v in reviews.values()), 6)
		self.assertIn(
			"Материал 1, стр. 3", next(e["review"]["reason"] for e in events if e.get("file") == "0")
		)

	def test_homework_rejects_another_sheets_condition(self):
		body = dict(
			source_pages=2,
			locations=["a", "b"],
			material="",
			candidates={"photo": dict(pages=[2], certain=True)},
			answers=[dict(id="photo")],
		)
		for refs in ([], [1], [3], ["guides"], [True], ["material"]):
			result = dict(id="photo", sources=refs, correct=True, status="checked", question="q", reason="ok")
			out = []
			agent._check_batch(body, [], lambda *args: {"results": [result]}, out.append)
			self.assertEqual(out[0]["review"]["status"], "manual")

	def test_photo_review_uses_bounded_direct_response(self):
		config = dict(api_key="mock", url="http://stub")
		data = dict(
			operation="homework",
			config=config,
			until=time.time() + 300,
			images=[],
			body=dict(source_pages=0, material="condition", answers=[dict(id="photo")]),
		)
		with patch.object(client.requests, "post") as post:
			stream = post.return_value.__enter__.return_value
			stream.iter_lines.return_value = [b'data: {"choices":[{"finish_reason":"length"}]}']
			with self.assertRaises(client.OutputLimit):
				agent.run(data, lambda event: None)
			request = post.call_args.kwargs["json"]
			self.assertEqual(request["thinking"]["type"], "disabled")
			self.assertNotIn("reasoning_effort", request)
			self.assertEqual(request["max_tokens"], 8192)
			stream.iter_lines.return_value = [b"data: [DONE]"]
			with self.assertRaises(client.StreamInterrupted):
				client.ask(config, agent.CHECK, {}, deadline=data["until"])
			self.assertEqual(post.call_args.kwargs["json"]["thinking"]["type"], "enabled")
			stream.iter_lines.return_value = [b'data: {"error":{"message":"private info"}}']
			with self.assertRaises(client.ProviderStopped) as caught:
				agent.run(data, lambda event: None)
			self.assertNotIn("private", str(caught.exception))

	def test_photo_verdict_requires_consistent_audit_and_unambiguous_source(self):
		body = dict(
			source_pages=2,
			locations=["a", "b"],
			material="",
			candidates={"photo": dict(pages=[1, 2], certain=True)},
			answers=[dict(id="photo")],
		)
		for ref, correct, certain, status in [
			(1, False, True, "manual"),
			(1, True, False, "manual"),
			(2, True, True, "manual"),
			(1, True, True, "accepted"),
		]:
			body["candidates"]["photo"]["certain"] = certain

			def ask(prompt, request, images):
				self.assertNotIn("locations", request)
				if prompt == agent.HOMEWORK:
					return dict(
						results=[
							dict(
								id="photo",
								sources=[1],
								correct=True,
								status="checked",
								question="Q",
								reason="OK",
							)
						]
					)
				self.assertTrue(certain)
				self.assertEqual(prompt, agent.AUDIT)
				self.assertNotIn("results", request)
				return dict(results=[dict(id="photo", sources=[ref], correct=correct, calculation="check")])

			out = []
			agent._check_batch(body, [], ask, out.append)
			self.assertEqual(out[0]["review"]["status"], status)

	def test_continuation_across_group_boundary_retains_both_photos(self):
		rows = [dict(id=str(n), text="", images=[n]) for n in range(1, 6)]
		images = list("abcde")

		def ask(prompt, request, photos):
			self.assertEqual(prompt, agent.LINK)
			self.assertEqual(photos, images)
			return dict(
				links=[
					dict(start="3", end="4", evidence="same formula"),
					dict(start="4", end="missing", evidence="foreign"),
					dict(start="1", end="2", evidence=""),
				]
			)

		groups = list(agent._groups(rows, images, ask))
		self.assertEqual([[r["id"] for r in g] for g in groups], [["3", "4"], ["1", "2", "5"]])
		self.assertEqual(groups[0][1]["linked"], {"3": "same formula"})
		body = dict(material="conditions", source_pages=0, answers=rows)
		req, photos = agent._batch_request(dict(body=body, images=images), groups[0], {}, ask)
		self.assertEqual(photos, list("cd"))
		self.assertEqual(req["answers"][1]["images"], [2])
		self.assertEqual(req["answers"][0]["linked"], {"4": "same formula"})
