"""Asynchronous grading of one submitted attempt, including a common answer sheet."""

import io
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import frappe
import pdfplumber
from frappe.utils import cint, get_datetime, now_datetime, strip_html
from PIL import Image

from . import client

PROMPT = """Ты проверяешь одну сданную работу. Первые student_pages изображений — работа ученика, затем только условия заданий в указанном порядке. Сопоставляй строго по номеру, не путай соседние ответы. Для short перепиши только итоговый ответ ученика (цифры соответствия подряд, без букв и разделителей), для choices — список номеров отмеченных вариантов. Не решай вместо ученика и не подставляй правильные ответы. Для written самостоятельно проверь решение, опираясь на условие и критерии, допускай равносильные решения. Вынеси accepted или rejected только при уверенной проверке с учётом всех необходимых шагов. Неясная нумерация, конфликт, отсутствие ответа или неразборчивое фото — uncertain. Для written верни краткую дословную выдержку именно из работы ученика как answer. Не включай в ответ эталон или пояснения. Формат {"results":[{"number":1,"answer":"текст ученика","verdict":"accepted|rejected|uncertain|read"}]}. Для short и choices verdict=read или uncertain."""


def enabled():
	"""Student submissions are private. PDF import credentials do not opt a site into AI grading."""
	return cint(frappe.conf.get("lms_quiz_ai_grading")) == 1


def usable_keys(kinds):
	"""A blank or image-only short-answer key cannot yield a reliable comparison."""
	from lms.lms.doctype.lms_quiz.lms_quiz import _correct_answers_for_questions

	if not kinds:
		return set()
	keys = _correct_answers_for_questions(list(kinds))
	return {
		name
		for name, answers in keys.items()
		if any(
			str(answer).strip() and (kinds[name] == "Choices" or "<img" not in str(answer).lower())
			for answer in answers
		)
	}


def prepare(rows, questions, pool, carried, has_files):
	"""Typed answers take priority. Add omitted file-only answers in offered order."""
	offered = pool or list(questions)
	positions = {q: i for i, q in enumerate(offered, 1)}
	if has_files:
		missing = set(offered) - {r["question_name"] for r in rows}
		for name in offered:
			if name in missing and name in questions:
				q = questions[name]
				rows.append(
					dict(
						question_name=name,
						question=q.question_detail,
						question_type=q.type,
						answer="",
						marks_out_of=q.marks,
					)
				)
	refs = (
		dict(
			frappe.get_all(
				"LMS Quiz Reference",
				filters={"question": ("in", list(questions))},
				fields=["question", "source_number"],
				as_list=True,
			)
		)
		if questions
		else {}
	)
	objective = {r["question_name"]: r["question_type"] for r in rows if r["question_type"] != "Open Ended"}
	from lms.lms.laboratory.protection import manual_questions

	manual = manual_questions(objective)
	keyed = usable_keys(objective)
	allow_ai = enabled()
	for row in rows:
		q = row["question_name"]
		row["source_number"] = refs.get(q) or positions.get(q) or 0
		if q in carried:
			continue
		written = row["question_type"] == "Open Ended"
		typed = bool((row.get("answer") or "").strip())
		# A definite mismatch with a valid key is a grade. Missing evidence is not.
		unresolved = typed and (q not in keyed or row.get("graded") == 0)
		if q in manual:
			row.update(marks=0, graded=0, is_correct=0, ai_status="manual")
			continue
		if written or unresolved or (has_files and not typed):
			row.update(
				marks=0,
				graded=0,
				is_correct=0,
				ai_status="pending" if allow_ai and (typed or has_files) else "manual",
			)


def enqueue(doc):
	if not enabled() or frappe.flags.in_test or not any(r.ai_status == "pending" for r in doc.result):
		return
	from .learner import automatic

	automatic(doc)


def _remaining(doc):
	from .runs import active, remaining

	if run := active(doc.name):
		return remaining(run)
	return client.TIMEOUT - (now_datetime() - get_datetime(doc.creation)).total_seconds()


def display_state(attempt):
	"""Honor the deadline on read, even when the site scheduler is paused.

	History is also used during homework recomputation. Never write a
	submission here: doing so would re-enter its own on_update hook.
	"""
	if attempt.ai_state == "pending" and (not enabled() or _remaining(attempt) <= 0):
		return "manual"
	return attempt.ai_state


def _student_pages(submission):
	from lms.lms.quiz_submission_attachments import _bound_rows

	return _pages(_bound_rows(submission), "LMS Quiz Submission Attachment")


def _pages(rows, doctype):
	pages, texts = [], []
	for row in rows:
		f = frappe.get_doc("File", row.file)
		if not f.is_private or f.attached_to_doctype != doctype or f.attached_to_name != row.name:
			raise ValueError("Invalid submission file")
		rendered, words = file_pages(f)
		pages.extend(rendered)
		texts.extend(words)
		if len(pages) > 20 or sum(map(len, texts)) > 50000:
			raise ValueError("Review large submissions manually")
	return pages, texts


def file_pages(f, *, page_index=None):
	"""Render a file after its owning submission or material was authorized."""
	content = f.get_content()
	if isinstance(content, str):
		content = content.encode()
	return document_pages(f.file_name, content, page_index=page_index)


def document_pages(file_name, content, *, page_index=None):
	pages, texts = [], []
	if content.lstrip().startswith(b"%PDF"):
		with pdfplumber.open(io.BytesIO(content)) as pdf:
			if len(pdf.pages) > 20:
				raise ValueError("Review long submissions manually")
			for page in pdf.pages:
				if page_index is not None:
					try:
						text = (page.extract_text() or "").strip()[:2500]
						visual = bool(page.images or page.curves or page.lines or page.rects)
						page_index.append(dict(text=text, visual=visual or not text))
					except Exception:
						page_index.append(dict(text="", visual=True))
				pages.append(
					client.jpeg(
						page.to_image(resolution=min(170, 150000 / max(page.width, page.height))).original
					)
				)
	elif file_name.lower().endswith(".txt"):
		texts.append(content.decode("utf8"))
	else:
		with Image.open(io.BytesIO(content)) as im:
			if im.width * im.height > 45000000 or getattr(im, "n_frames", 1) != 1:
				raise ValueError("Unsupported image")
			pages.append(client.jpeg(im))
			if page_index is not None:
				page_index.append(dict(text="", visual=True))
	return pages, texts


def _request(rows, pages, texts):
	tasks, images = [], list(pages)
	for r in rows:
		kind = {"Open Ended": "written", "User Input": "short", "Choices": "choices"}[r.question_type]
		task = dict(number=r.source_number, kind=kind)
		if kind == "written":
			ref = frappe.db.get_value(
				"LMS Quiz Reference", r.question_name, ["reference", "source_image"], as_dict=True
			)
			task.update(question=strip_html(r.question or ""), response=strip_html(r.answer or ""))
			if ref:
				task["reference"] = ref.reference
				with Image.open(io.BytesIO(frappe.get_doc("File", ref.source_image).get_content())) as image:
					images.append(client.jpeg(image))
					task["image"] = len(images)
			elif "<img" in (r.question or ""):
				raise ValueError("Incomplete question")
		tasks.append(task)
	return dict(student_pages=len(pages), student_text=texts, tasks=tasks), images


def _verdicts(rows, response):
	from lms.lms.doctype.lms_quiz.lms_quiz import check_input_answers, get_question_details, verify_answer

	results = response.get("results")
	if not isinstance(results, list):
		return {}
	verdicts = {}
	for row in rows:
		items = [
			i
			for i in results
			if isinstance(i, dict) and type(i.get("number")) is int and i["number"] == row.source_number
		]
		if len(items) != 1:
			continue
		item = items[0]
		answer = item.get("answer")
		if not isinstance(answer, str) or not answer.strip() or len(answer) > 2000 or "<" in answer:
			continue
		verdict = item.get("verdict")
		if row.question_type == "Open Ended":
			if verdict not in ("accepted", "rejected"):
				continue
			correct = verdict == "accepted"
		elif verdict != "read":
			continue
		elif row.question_type == "User Input":
			correct = check_input_answers(row.question_name, answer)
		else:
			question = get_question_details(row.question_name)
			if (
				question.multiple
				and re.fullmatch(r"[1-9]{2,9}", answer.strip())
				and not question.get("option_10")
			):
				answer = ",".join(answer.strip())
			if not re.fullmatch(r"(?:10|[1-9])(?:[,; ]+(?:10|[1-9]))*", answer.strip()):
				continue
			choices = [question.get("option_" + i) for i in re.split("[,; ]+", answer.strip())]
			if not all(choices) or (not question.multiple and len(choices) != 1):
				continue
			correct = verify_answer(row.question_name, choices)
			answer = ", ".join(choices)
		verdicts[row.name] = (answer.strip(), bool(correct))
	return verdicts


def run(submission):
	"""Only the HTTP requests run in threads. Do not lock rows during inference."""
	doc = frappe.get_doc("LMS Quiz Submission", submission)
	rows = [r for r in doc.result if r.ai_status == "pending"]
	if not rows:
		return
	deadline = time.time() + _remaining(doc)
	pool = ThreadPoolExecutor(max_workers=4)
	try:
		if not enabled() or deadline <= time.time():
			return
		config = client.settings()
		pages, texts = _student_pages(submission)
		# Never assign one answer to two tasks sharing a printed number.
		numbers = [r.source_number for r in doc.result]
		rows = [r for r in rows if r.source_number and numbers.count(r.source_number) == 1]
		if not pages and not texts:
			rows = [r for r in rows if strip_html(r.answer or "").strip()]
		jobs = {}
		for written, size in ((False, 32), (True, 2)):
			group = [r for r in rows if (r.question_type == "Open Ended") == written]
			for offset in range(0, len(group), size):
				batch = group[offset : offset + size]
				try:
					data, images = _request(batch, pages, texts)
				except (ValueError, OSError, frappe.DoesNotExistError):
					continue  # A missing source image only defers its own batch.
				jobs[pool.submit(client.ask, config, PROMPT, data, images, deadline=deadline)] = batch
		frappe.db.commit()
		for future in as_completed(jobs, timeout=max(0.01, deadline - time.time())):
			batch = jobs[future]
			try:
				results = _verdicts(batch, future.result())
				_finish(submission, results, completed={r.name for r in batch})
				frappe.db.commit()
			except Exception as exc:
				frappe.db.rollback()
				frappe.logger("lms").warning(
					"Quiz grading batch failed (%s): %s", submission, type(exc).__name__
				)
				_finish(submission, {}, completed={r.name for r in batch})
				frappe.db.commit()
	except Exception as exc:
		frappe.db.rollback()
		frappe.logger("lms").warning("Quiz grading stopped (%s): %s", submission, type(exc).__name__)
	finally:
		pool.shutdown(wait=False, cancel_futures=True)
		_finish(submission, {}, final=True)
		frappe.db.commit()


def _finish(name, results, completed=(), final=False, run_id=None, timely=False):
	"""Re-read under lock. A teacher verdict and the 10-minute cutoff always win."""
	doc = frappe.get_doc("LMS Quiz Submission", name, for_update=True)
	from .runs import active

	current = active(name)
	if (current.name if current else None) != run_id or doc.review_status != "pending_review":
		return doc
	from lms.lms.laboratory.protection import manual_questions

	manual = manual_questions([r.question_name for r in doc.result])
	expired = not enabled() or (not timely and _remaining(doc) <= 0)
	dirty = False
	for row in doc.result:
		if row.ai_status != "pending" or not (expired or final or row.name in completed):
			continue
		dirty = True
		if expired or row.question_name in manual or row.name not in results:
			row.ai_status = "manual"
			continue
		answer, correct = results[row.name]
		if not row.answer:
			row.answer = answer
		row.ai_status = "accepted" if correct else "rejected"
		row.is_correct = int(correct)
		row.marks = cint(row.marks_out_of) if correct else 0
		row.graded = 1
	if dirty:
		if all(r.graded for r in doc.result) and not any(r.ai_status == "reviewed" for r in doc.result):
			doc.review_status = "final"
		doc.flags.server_grading = True
		doc.save(ignore_permissions=True)
	return doc


def expire():
	"""Reconcile abandoned jobs even when the learner closed the results page."""
	from frappe.utils import add_to_date

	from .runs import ACTIVE, RUN, active, wake

	if frappe.db.exists(RUN, {"state": ("in", ACTIVE)}):
		wake()
	limit = add_to_date(now_datetime(), seconds=-client.TIMEOUT)
	names = frappe.get_all(
		"LMS Quiz Result",
		filters={"parenttype": "LMS Quiz Submission", "ai_status": "pending", "creation": ("<=", limit)},
		pluck="parent",
		distinct=True,
		order_by="parent asc",
		limit=100,
	)
	for name in names:
		if not active(name):
			_finish(name, {}, final=True)


@frappe.whitelist(methods=["POST"])
def status(submission: str):
	from lms.lms.quiz_submission_attachments import _submission_for_viewer

	doc = _submission_for_viewer(submission)
	if any(r.ai_status == "pending" for r in doc.result) and (not enabled() or _remaining(doc) <= 0):
		# Status reads never drive grading. The dispatcher and scheduler persist expiry.
		for row in doc.result:
			if row.ai_status == "pending":
				row.ai_status = "manual"
		doc.ai_state = "manual"
	return snapshot(doc)


def snapshot(doc):
	from .runs import active

	job = active(doc.name) if doc.ai_state == "pending" else None
	return dict(
		stage=job.state if job else None,
		learner_check=doc.member == frappe.session.user
		and doc.review_status == "pending_review"
		and any(r.ai_status == "manual" for r in doc.result)
		and enabled(),
		submission=doc.name,
		score=doc.score,
		score_out_of=doc.score_out_of,
		percentage=doc.percentage,
		review_status=doc.review_status,
		rows=[
			dict(
				number=r.source_number or r.get("quiz_position") or r.idx,
				status=r.ai_status or "auto",
				marks=r.marks,
				total=r.marks_out_of,
			)
			for r in sorted(doc.result, key=lambda r: r.source_number or r.get("quiz_position") or r.idx)
		],
	)
