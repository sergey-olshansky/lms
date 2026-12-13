import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from lms.lms import quiz_catalog as catalog
from lms.lms import study_insights as insights
from lms.lms import study_progress as progress
from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import (
	finalize_submission_review,
	save_submission_grades,
)
from lms.lms.test_homework_quiz_files import HomeworkQuizFilesBase


class TestClassification(IntegrationTestCase):
	def test_rank_disclosure(self):
		self.assertEqual([progress._stars(i) for i in (None, 1, 2, 3, 4, 5, 6)], [0, 3, 2, 1, 0, 0, 0])

	def test_conflict_and_parts(self):
		self.assertEqual(catalog.classify("Вопрос №5 ОГЭ", "ЕГЭ")[0], "conflict")
		self.assertEqual(catalog.classify("Тест\nпо химииТренажер задания 19 _часть2", "ЕГЭ")[2], 19)
		self.assertEqual(catalog.classify("Полувариант 2", "ЕГЭ")[0], "half")
		self.assertEqual(catalog.classify("Вариант №2 · tasks 1–10", "ЕГЭ")[0], "fragment")
		self.assertEqual(catalog.classify("Вариант №7", "ОГЭ")[0], "variant")
		self.assertEqual(catalog.classify("Другое")[0], "review")

	def test_topics_require_two_successes_and_no_misses_across_three_tests(self):
		rows = [
			frappe._dict(name=str(i), cells=[
				{"n": 1, "marks": int(i < 3), "maximum": 1},
				{"n": 2, "marks": 1 if i else 0, "maximum": 1},
				{"n": 3, "marks": None, "maximum": 1},
			]) for i in range(4)
		]
		facts = insights.evidence(rows)
		self.assertEqual(len(facts), 6)
		plan = {
			str(i): {"topic": "Кислоты" if i % 2 else "Соли", "skill": "Определить состав"}
			for i in range(6)
		}
		result = insights._describe(rows, facts, plan, True)
		self.assertEqual(result["strengths"], ["Соли"])
		self.assertEqual(result["focus"][0]["n"], 2)
		self.assertEqual(result["error_count"], 1)
		self.assertFalse(insights._describe(rows[:1], facts[:2], plan, True)["strengths"])
		for output in ({"99": plan["0"]}, {"0": {"topic": "Тема", "skill": "<script>код</script>"}}):
			with self.assertRaises(ValueError):
				insights._validated(output, set(plan))


class TestStudyProgress(HomeworkQuizFilesBase):
	def _legacy_attempt(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz

		frappe.set_user("Administrator")
		third = frappe.get_doc(
			{"doctype": "LMS Question", "type": "User Input", "question": "Third?", "possibility_1": "42"}
		).insert()
		second = frappe.get_doc(
			{"doctype": "LMS Question", "type": "User Input", "question": "Skipped?", "possibility_1": "1"}
		).insert()
		self.quiz.reload()
		self.quiz.questions[1].question = second.name
		self.quiz.append("questions", {"question": third.name, "marks": 1})
		self.quiz.save()
		frappe.set_user(self.student.name)
		attempt = submit_quiz(
			self.quiz.name,
			results=json.dumps(
				[
					{"question_name": third.name, "answer": ["43"]},
					{"question_name": self.choice.name, "answer": ["4"]},
				]
			),
			question_pool=json.dumps([self.choice.name, third.name]),
		)["submission"]
		frappe.set_user("Administrator")
		frappe.db.set_value("LMS Quiz Result", {"parent": attempt}, "quiz_position", 0)
		return attempt, third.name

	def test_positions_are_ordinals_even_when_imported_indexes_start_at_31(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz
		from lms.lms.utils import get_quiz_with_questions
		from lms.patches.v2_0 import quiz_result_positions

		frappe.set_user("Administrator")
		self.quiz.reload()
		third = frappe.get_doc(
			{"doctype": "LMS Question", "type": "User Input", "question": "Third?", "possibility_1": "42"}
		).insert()
		self.quiz.append("questions", {"question": third.name, "marks": 1})
		self.quiz.save()
		for q, idx in zip(self.quiz.questions, (31, 32, 69), strict=True):
			frappe.db.set_value("LMS Quiz Question", q.name, "idx", idx)
		frappe.set_user(self.student.name)
		displayed = get_quiz_with_questions(self.quiz.name)["quiz"]["questions"]
		pool = [q.question for q in displayed]
		self.assertEqual(pool, [self.choice.name, self.open_ended.name, third.name])
		name = submit_quiz(
			self.quiz.name,
			results=json.dumps(
				[
					{"question_name": third.name, "answer": ["43"]},
					{"question_name": self.choice.name, "answer": ["4"]},
				]
			),
			question_pool=json.dumps(pool),
		)["submission"]

		def assert_displayed():
			attempt = progress.progress()["attempts"][0]
			self.assertEqual({r["n"]: r["marks"] for r in attempt.cells}, {1: 2, 2: None, 3: 0})
			self.assertEqual(
				[(c["n"], c["marks"], c["maximum"]) for _, c in insights.evidence([attempt])],
				[(1, 2, 2), (3, 0, 1)],
			)

		assert_displayed()
		frappe.set_user("Administrator")
		frappe.db.set_value("LMS Quiz Result", {"parent": name}, "quiz_position", 0)
		frappe.set_user(self.student.name)
		assert_displayed()
		frappe.set_user("Administrator")
		quiz_result_positions.execute()
		saved = frappe.get_doc("LMS Quiz Submission", name)
		self.assertEqual(
			{r.question_name: r.quiz_position for r in saved.result}, dict(zip(pool, [1, 2, 3], strict=True))
		)

	def test_legacy_positions_follow_question_identity_across_skips_and_retakes(self):
		attempt, third = self._legacy_attempt()
		for pool in (None, json.dumps([third]), json.dumps([third, self.choice.name])):
			frappe.db.set_value("LMS Quiz Submission", attempt, "question_pool", pool)
			frappe.set_user(self.student.name)
			result = progress.progress()
			row = result["attempts"][0]
			self.assertEqual({cell["n"]: cell["marks"] for cell in row.cells}, {1: 2, 3: 0})
			self.assertEqual(result["summary"]["focus"][0]["n"], 3)
			self.assertEqual((row.score, row.maximum, row.checked), (2, 3, 2))
			self.assertNotIn(third, json.dumps(row.cells))
			frappe.set_user("Administrator")

	def test_position_backfill_is_idempotent_and_preserves_known_positions(self):
		from lms.patches.v2_0 import quiz_result_positions

		attempt, third = self._legacy_attempt()
		frappe.db.set_value(
			"LMS Quiz Result", {"parent": attempt, "question_name": self.choice.name}, "quiz_position", 7
		)
		quiz_result_positions.execute()
		quiz_result_positions.execute()
		row = frappe.get_doc("LMS Quiz Submission", attempt)
		self.assertEqual(
			{r.question_name: r.quiz_position for r in row.result}, {self.choice.name: 7, third: 3}
		)
		self.assertEqual([r.question_name for r in row.result], [third, self.choice.name])
		frappe.db.set_value("LMS Quiz Question", {"parent": self.quiz.name, "question": third}, "idx", 5)
		frappe.set_user(self.student.name)
		cells = progress.progress()["attempts"][0].cells
		self.assertEqual([(r["n"], r["marks"]) for r in cells], [(3, 0), (7, 2)])

	def test_missing_legacy_position_never_mislabels_another_question(self):
		_, third = self._legacy_attempt()
		frappe.db.delete("LMS Quiz Question", {"parent": self.quiz.name, "question": third})
		frappe.set_user(self.student.name)
		row = progress.progress()["attempts"][0]
		self.assertEqual((row.score, row.maximum, row.checked), (2, 3, 2))
		self.assertEqual([c["n"] for _, c in insights.evidence([row])], [1])
		self.assertEqual([r["n"] for r in row.cells], [1, None])

	def test_grades_are_scoped_and_ungraded_does_not_count(self):
		sub = self._sit_quiz_with_bundle()["submission"]
		frappe.set_user(self.student.name)
		first = progress.progress()["attempts"][0]
		self.assertEqual((first.score, first.maximum, first.method), (2, 2, "pending"))
		self.assertEqual({r["method"] for r in first.cells}, {"auto", "pending"})
		self.assertNotIn("answer", json.dumps(first.cells))
		for fn in (progress.progress, progress.homework_history, progress.sessions):
			with self.assertRaises(frappe.PermissionError):
				fn(member=self.outsider.name)
		for fn in (progress.roster, catalog.library):
			with self.assertRaises(frappe.PermissionError):
				fn()
		with self.assertRaises(frappe.PermissionError):
			catalog.save_group("My group")
		frappe.set_user(self.teacher.name)
		self.assertEqual(progress.progress(self.student.name)["homework"]["issued"], 1)
		self.assertIn(self.student.name, [r.name for r in progress.roster(search="Qz")["students"]])
		doc = frappe.get_doc("LMS Quiz Submission", sub)
		written = next(r for r in doc.result if r.question_type == "Open Ended")
		save_submission_grades(sub, [{"name": written.name, "marks": 0, "graded": 1}])
		finalize_submission_review(sub)
		second = progress.progress(self.student.name)["attempts"][0]
		self.assertEqual((second.score, second.maximum, second.method), (2, 7, "teacher"))
		row = next(r for r in progress.roster(search="Qz")["students"] if r.name == self.student.name)
		self.assertEqual((float(row.rating), row.test_count), (50.0, 1))
		self.assertEqual(second.checked, 2)
		self.assertEqual(progress.progress(self.student.name)["summary"]["focus"][0]["n"], 2)

	def test_teacher_move_survives_repeat_and_unauthorized_writes(self):
		frappe.set_user("Administrator")
		q = self.quiz.name
		key = catalog.save_group("Моя группа " + frappe.generate_hash(6))
		extra = catalog.save_group("Вторая " + frappe.generate_hash(length=6))
		catalog.regroup([q], [key, extra], 1, 21)
		catalog.regroup([q], [key], 1, 21)
		catalog.organize(self.quiz)
		catalog.organize(self.quiz)
		row = next(r for r in catalog.library()["quizzes"] if r.name == q)
		self.assertEqual(row.groups, [key])
		self.assertEqual(row.task_number, 21)
		self.assertEqual(row.size, 2)
		frappe.set_user(self.outsider.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.regroup([q], [key], 1)

	def test_direct_issue_and_idempotency(self):
		frappe.set_user("Administrator")
		q = self.quiz.name
		key = catalog.save_group("Выдача " + frappe.generate_hash(6))
		catalog.regroup([q], [key], 1)
		args = dict(
			quiz=q,
			student=self.outsider.name,
			due=frappe.utils.add_days(frappe.utils.today(), 3),
			request_id=frappe.generate_hash(length=24),
			note="реши",
		)
		assign = catalog.assign(**args)
		self.assertTrue(assign["created"])
		self.assertEqual(catalog.assign(**args)["name"], assign["name"])
		args["request_id"] = frappe.generate_hash(length=24)
		self.assertTrue(catalog.assign(**args)["already_active"])
		frappe.set_user(self.outsider.name)
		self.assertEqual(progress.homework_history()[0].name, assign["name"])
		with self.assertRaises(frappe.PermissionError):
			catalog.assign(**args)

	def test_separate_schedule(self):
		frappe.set_user(self.teacher.name)
		args = dict(
			member=self.student.name,
			title="Химия",
			lesson_date="2027-01-02",
			starts_at="14:15",
			weekdays=[1, 3],
		)
		name = progress.save_session(**args)
		frappe.set_user(self.student.name)
		self.assertEqual(progress.sessions()[0].name, name)
		with self.assertRaises(frappe.PermissionError):
			progress.save_session(**args)
		frappe.set_user(self.teacher.name)
		progress.remove_session(name, self.student.name)
		self.assertEqual(progress.sessions(self.student.name), [])

	def test_fragment_and_corrected_final_are_scoped_to_attempt(self):
		from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import correct_grade, save_fragment
		from lms.lms.quiz_submission_attachments import get_submission_attachments

		sub = self._sit_quiz_with_bundle()["submission"]
		frappe.set_user(self.teacher.name)
		doc = frappe.get_doc("LMS Quiz Submission", sub)
		written = next(r for r in doc.result if r.question_type == "Open Ended")
		file = get_submission_attachments(sub)["rows"][0]["name"]
		args = dict(
			submission=sub,
			row_name=written.name,
			attachment=file,
			box=[1, 500, 700, 400],
			note="Есть неточность",
		)
		change = dict(submission=sub, row_name=written.name, points=4, previous=3, note="Учтён второй способ")
		frappe.set_user(self.student.name)
		with self.assertRaises(frappe.PermissionError):
			save_fragment(**args)
		with self.assertRaises(frappe.PermissionError):
			correct_grade(**change)
		frappe.set_user(self.teacher.name)
		for bad in (
			{"box": [0, 0, 500, 999999]},
			{"box": [0, 0, 500, True]},
			{"attachment": "elsewhere"},
			{"row_name": "unknown"},
		):
			with self.assertRaises(frappe.ValidationError):
				save_fragment(**{**args, **bad})
		self.assertEqual(json.loads(save_fragment(**args)["solution_fragment"])["box"], args["box"])
		save_submission_grades(sub, [{"name": written.name, "marks": 3, "graded": 1}])
		with self.assertRaises(frappe.ValidationError):
			correct_grade(**change)
		finalize_submission_review(sub)
		with self.assertRaises(frappe.ValidationError):
			correct_grade(**{**change, "points": 6})
		self.assertEqual(correct_grade(**change)["score"], 6)
		with self.assertRaises(frappe.ValidationError):
			correct_grade(**change)
		frappe.set_user(self.student.name)
		row = progress.progress()["attempts"][0]
		self.assertEqual(row.score, 6)
		self.assertEqual(row.cells[1]["note"], change["note"])
		self.assertNotIn(file, json.dumps(row.cells))

	def test_submit_refreshes_window_ties_and_inactive_tab(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz

		frappe.set_user(self.teacher.name)
		q = frappe.new_doc("LMS Quiz")
		q.update({"title": "Rank " + frappe.generate_hash(length=8), "passing_percentage": 50})
		q.append("questions", {"question": self.choice.name, "marks": 2})
		q.save()
		group = catalog.save_group("Rank " + frappe.generate_hash(length=8))
		catalog.regroup([q.name], [group], 1)
		for student in (self.student, self.outsider):
			catalog.assign(
				quiz=q.name, student=student.name, due=frappe.utils.add_days(frappe.utils.today(), 3),
				request_id=frappe.generate_hash(length=24),
			)

		def submit(user, answer):
			frappe.set_user(user.name)
			with patch("frappe.publish_realtime") as publish:
				result = submit_quiz(
					q.name, results=json.dumps([{"question_name": self.choice.name, "answer": [answer]}]),
					question_pool=json.dumps([self.choice.name]),
				)
				for target in (user.name, self.teacher.name):
					publish.assert_any_call("study_progress_changed", room=f"user:{target}", after_commit=True)
			frappe.set_user(self.teacher.name)
			return result["submission"]

		other = submit(self.outsider, "4")
		for answer in ["5", "4", "4", "4", "4"]:
			submit(self.student, answer)
		rows = progress.roster(group=group)["students"]
		self.assertEqual([(r.stars, float(r.rating)) for r in rows], [(3, 100), (2, 80)])
		now = frappe.utils.now_datetime()
		frappe.db.set_value(progress.SUBMISSION, other, "creation", frappe.utils.add_days(now, -8))
		rows = progress.roster(group=group)["students"]
		self.assertEqual([(r.stars, float(r.rating)) for r in rows], [(3, 80), (0, 100)])
		frappe.set_user(self.outsider.name)
		self.assertEqual(progress.progress(group=group)["stars"], 0)
		frappe.db.set_value(progress.SUBMISSION, other, "creation", frappe.utils.add_days(now, -6))
		frappe.set_user(self.student.name)
		personal = progress.progress(group=group)
		self.assertEqual(personal["stars"], 2)
		self.assertTrue({"placement", "rank", "placement_label"}.isdisjoint(personal))
		submit(self.student, "4")
		frappe.set_user(self.student.name)
		self.assertEqual(progress.progress(group=group)["stars"], 3)
		frappe.set_user(self.teacher.name)
		rows = progress.roster(group=group)["students"]
		self.assertEqual([r.stars for r in rows], [3, 3])
		self.assertEqual(next(r for r in rows if r.name == self.student.name).checked, 5)
		frappe.db.set_value(progress.SUBMISSION, other, "creation", frappe.utils.add_days(frappe.utils.today(), -35))
		self.assertEqual([r.name for r in progress.roster(group=group)["students"]], [self.student.name])
		inactive = progress.roster(group=group, inactive=1)["students"]
		self.assertEqual([(r.name, r.stars) for r in inactive], [(self.outsider.name, 0)])

	def test_standalone_quiz_and_untrusted_result_properties(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz

		frappe.set_user(self.teacher.name)
		q = frappe.new_doc("LMS Quiz")
		q.update({"title": "ОГЭ задание 7 " + frappe.generate_hash(length=8), "passing_percentage": 50})
		q.append("questions", {"question": self.choice.name, "marks": 1})
		q.save()
		catalog.assign(
			quiz=q.name,
			student=self.student.name,
			due=frappe.utils.add_days(frappe.utils.today(), 3),
			request_id=frappe.generate_hash(length=24),
		)
		frappe.set_user(self.student.name)
		res = submit_quiz(
			q.name,
			results=json.dumps(
				[
					{
						"question_name": self.choice.name,
						"answer": ["5"],
						"marks": 999,
						"teacher_override": 1,
						"teacher_note": "fake",
						"solution_fragment": "fake",
						"quiz_position": 10,
					}
				]
			),
			question_pool=json.dumps([self.choice.name]),
		)
		r = progress.progress()["attempts"][0]
		self.assertEqual(r.name, res["submission"])
		self.assertEqual((r.score, r.maximum, r.method), (0, 1, "auto"))
		self.assertEqual((r.cells[0]["n"], r.cells[0]["note"]), (1, ""))

	def test_only_attached_question_images_are_used(self):
		from base64 import b64decode

		png = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
		frappe.set_user("Administrator")
		image = frappe.get_doc({
			"doctype": "File", "file_name": "task.png", "is_private": 1, "content": png,
			"attached_to_doctype": "LMS Quiz", "attached_to_name": self.quiz.name,
		}).insert()
		row = frappe._dict(question_name=self.choice.name, question=(
			f'<img src="{image.file_url}" alt="Формула"><img src="https://example.invalid/x.png">'
		))
		text, images = insights._question(row, self.quiz.name)
		self.assertEqual(text, "Формула")
		self.assertEqual(len(images), 1)
		self.assertTrue(images[0].startswith("data:image/jpeg;base64,"))
		self.assertEqual(insights._question(row, "unrelated")[1], [])

		frappe.db.set_value("LMS Question", self.choice.name, "question", "<p>Task 4</p>" + row.question)
		rows = {"legacy": frappe._dict(question_name=self.choice.name, question="Task 4")}
		facts = [(frappe._dict(quiz=self.quiz.name), {"row": "legacy"})]
		insights._restore_images(rows, facts)
		self.assertEqual(len(insights._question(rows["legacy"], self.quiz.name)[1]), 1)
		rows["legacy"].question = "Task 5"
		insights._restore_images(rows, facts)
		self.assertEqual(rows["legacy"].question, "Task 5")

	def test_background_advice_uses_question_snapshots_and_rejects_unknown_tasks(self):
		sub = self._sit_quiz_with_bundle()["submission"]
		frappe.set_user(self.teacher.name)
		written = next(
			r for r in frappe.get_doc("LMS Quiz Submission", sub).result if r.question_type == "Open Ended"
		)
		from frappe.utils import CallbackManager

		callbacks = CallbackManager()
		with (
			patch.object(frappe.db, "after_commit", callbacks),
			patch("lms.lms.chemedge_pdf_import._ai_settings", return_value={"api_key": "test"}),
			patch("frappe.enqueue") as queue,
		):
			save_submission_grades(sub, [{"name": written.name, "marks": 1, "graded": 1}])
			self.assertFalse(
				any(c.args and c.args[0] == "lms.lms.study_insights.refresh" for c in queue.call_args_list)
			)
			callbacks.run()
			self.assertTrue(
				any(c.args and c.args[0] == "lms.lms.study_insights.refresh" for c in queue.call_args_list)
			)
		finalize_submission_review(sub)
		opts = {"api_key": "test", "url": "https://example.invalid", "model": "stub"}
		with (
			patch.object(insights.client, "ask") as ask,
			patch.object(frappe.db, "rollback"),
			patch.object(frappe.db, "commit"),
		):
			ask.return_value = {"5": {"topic": "Ошибка", "skill": "Лишняя ссылка"}}
			insights._refresh_group(self.student.name, "", opts)
			self.assertFalse(progress.progress(self.student.name)["summary"]["assisted"])
			sent = ask.call_args.args[2]
			self.assertEqual(sent["0"]["question"], "2 + 2 = ?")
			self.assertEqual(sent["1"]["question"], "Explain your solution.")
			self.assertTrue(all(set(r) == {"question", "images"} for r in sent.values()))
			ask.return_value = {
				"0": {"topic": "Сложение", "skill": "Вычислить сумму"},
				"1": {"topic": "Обоснование", "skill": "Объяснить ход решения"},
			}
			insights._refresh_group(self.student.name, "", opts)
			frappe.set_user(self.student.name)
			summary = progress.progress()["summary"]
			self.assertTrue(summary["assisted"])
			self.assertEqual(summary["focus"][0]["skill"], "Объяснить ход решения")
			self.assertEqual(summary["strengths"], [])
			frappe.set_user(self.teacher.name)
			insights._refresh_group(self.student.name, "", opts)
			self.assertEqual(ask.call_count, 2)
		from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import correct_grade

		correct_grade(submission=sub, row_name=written.name, points=5, previous=1, note="Исправлено")
		updated = progress.progress(self.student.name)["summary"]
		self.assertFalse(updated["assisted"])
		self.assertEqual(updated["focus"], [])

	def test_file_only_short_answers_await_a_teacher_even_when_they_have_keys(self):
		from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz
		from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import save_fragment
		from lms.lms.quiz_submission_attachments import get_submission_attachments, upload_quiz_attachment
		from lms.lms.test_homework_quiz_files import PNG_1PX, _multipart

		frappe.set_user(self.student.name)
		with _multipart("sheet.png", PNG_1PX):
			upload_quiz_attachment(self.quiz.name)
		with patch("lms.lms.quiz_ai.grading.enqueue") as queue:
			result = submit_quiz(
				self.quiz.name,
				results="[]",
				question_pool=json.dumps([self.choice.name, self.open_ended.name]),
			)
			queue.assert_not_called()
		self.assertFalse(result["ai_review"])
		self.assertEqual(progress.progress()["attempts"], [])
		frappe.set_user(self.teacher.name)
		sub = result["submission"]
		doc = frappe.get_doc("LMS Quiz Submission", sub)
		choice = next(r for r in doc.result if r.question_type == "Choices")
		written = next(r for r in doc.result if r.question_type == "Open Ended")
		file = get_submission_attachments(sub)["rows"][0]["name"]
		save_fragment(sub, choice.name, file, [0, 0, 500, 500], "Первый ответ")
		self.assertIsNone(
			next(r for r in progress.roster(search="Qz")["students"] if r.name == self.student.name).rating
		)
		save_submission_grades(sub, [{"name": written.name, "marks": 3, "graded": 1}])
		partial = progress.progress(self.student.name)["attempts"][0]
		self.assertEqual((partial.score, partial.maximum, partial.method), (3, 5, "pending"))
		self.assertEqual([c["n"] for _, c in insights.evidence([partial])], [2])
		save_submission_grades(sub, [{"name": choice.name, "marks": 0, "graded": 1}])
		finalize_submission_review(sub)
		final = progress.progress(self.student.name)["attempts"][0]
		self.assertEqual((final.score, final.maximum, final.method), (3, 7, "teacher"))
		self.assertEqual({r["method"] for r in final.cells}, {"teacher"})

	def test_full_queue_cannot_block_submission_or_score_summary(self):
		from frappe.utils import CallbackManager

		callbacks = CallbackManager()
		with (
			patch.object(frappe.db, "after_commit", callbacks),
			patch("lms.lms.chemedge_pdf_import._ai_settings", return_value={"api_key": "test"}),
		):
			sub = self._sit_quiz_with_bundle()["submission"]

			def overloaded(*args, **kwargs):
				frappe.throw("full", frappe.QueueOverloaded)

			old_mute = frappe.flags.mute_messages
			messages = list(frappe.local.message_log)
			with patch("frappe.enqueue", side_effect=overloaded) as queue:
				callbacks.run()
				self.assertEqual(frappe.flags.mute_messages, old_mute)
				self.assertEqual(frappe.local.message_log, messages)
				self.assertTrue(
					any(
						c.args and c.args[0] == "lms.lms.study_insights.refresh" for c in queue.call_args_list
					)
				)
		frappe.set_user(self.student.name)
		result = progress.progress()
		self.assertEqual(result["attempts"][0].name, sub)
		self.assertEqual(result["attempts"][0].score, 2)
		self.assertIsNone(result["summary"])
