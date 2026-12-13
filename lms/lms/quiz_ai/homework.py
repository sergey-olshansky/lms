"""Teacher review and the final pass over solutions outside a submitted quiz."""

import hashlib
import json
import re
from urllib.parse import unquote

import frappe
from frappe.utils import strip_html

from lms.lms import homework_keys
from lms.lms.quiz_history import history
from lms.lms.quiz_submission_attachments import _bound_rows, _public_rows

from . import client, grading, runs

FILES = "LMS Homework Attachment"


def shared(hw):
	return frappe.get_all(
		FILES,
		filters={"assignment": hw.name, "student": hw.student},
		fields=["name", "file", "file_name", "file_size", "uploaded_at"],
		order_by="creation asc, name asc",
	)


def attempts(hw):
	quizzes = list(
		dict.fromkeys(r.quiz for r in hw.requirements if r.requirement_type == "Pass Quiz" and r.quiz)
	)
	return {
		q: [a for a in rows if not hw.assigned_at or a.creation >= hw.assigned_at]
		for q, rows in history(hw.student, quizzes).items()
	}


def reports(names, assignment):
	"""A retry only replaces the rows it checked. Keep the others and their evidence."""
	out = {}
	if names:
		for r in frappe.get_all(
			runs.RUN,
			filters={"submission": ("in", names)},
			fields=["submission", "assignment", "report"],
			order_by="creation asc, name asc",
		):
			if r.report and (not r.assignment or r.assignment == assignment):
				entries = json.loads(r.report)
				for item in entries.values():
					item["ai_decision"] = {
						"Зачтено": "accepted",
						"Не зачтено": "rejected",
					}.get(item.get("verdict"), "manual")
				out.setdefault(r.submission, {}).update(entries)
	return out


def resolve(entry, files):
	# Reports produced before attachment IDs were recorded can only use unique filenames.
	matched = {}
	for p in entry.get("evidence", []):
		options = [
			f
			for f in files
			if (f["name"] == p["attachment"] if p.get("attachment") else f["file_name"] == p.get("file"))
		]
		if len(options) == 1:
			matched[options[0]["name"]] = options[0]
	return list(matched.values())


def remaining_files(hw, files, by_quiz, results):
	"""Exclude matching attachments and byte-identical copies, regardless of filename."""
	if not files:
		return []
	used = set()
	for rows in by_quiz.values():
		for a in rows:
			own = _bound_rows(a.name)
			used.update(r.file for r in own)
			for entry in results.get(a.name, {}).values():
				used.update(r.file for r in resolve(entry, own + files))
	hashes = dict(
		frappe.get_all(
			"File",
			filters={"name": ("in", list(used | {r.file for r in files}))},
			fields=["name", "content_hash"],
			as_list=True,
		)
	)
	seen = {hashes[k] for k in used if hashes.get(k)}
	out = []
	for row in files:
		key = hashes.get(row.file) or row.file
		if row.file not in used and key not in seen:
			out.append(row)
			seen.add(key)
	return out


def latest(assignment):
	rows = frappe.get_all(
		runs.RUN,
		filters={"assignment": assignment, "submission": ("is", "not set")},
		fields=["state", "name", "report", "fingerprint"],
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


def _folder_files(hw):
	from lms.lms.homework_sources import _folder_block_reasons
	from lms.lms.utils import get_folder_images

	folders = {r.folder for r in hw.requirements if r.requirement_type == "Open Folder" and r.folder}
	for folder, images in get_folder_images(sorted(folders)).items():
		if _folder_block_reasons(folder, hw.student):
			continue
		for image in images:
			if frappe.db.exists(
				"File",
				{"name": image.name, "attached_to_doctype": "Course Folder", "attached_to_name": folder},
			):
				yield image.name


def snapshot(hw, files):
	keys = [hw.student, hw.cancelled, hw.details, hw.title]
	keys.extend((r.name, r.digest) for r in homework_keys.assigned(hw.name))
	keys.extend(_folder_files(hw))
	for r in [*files, *hw.materials]:
		keys.append((r.name, r.file, frappe.db.get_value("File", r.file, "content_hash")))
	for r in hw.requirements:
		for dt, name in (("Course Lesson", r.lesson), ("LMS Assignment", r.reference_assignment)):
			if name:
				keys.append((dt, name, frappe.db.get_value(dt, name, "modified")))
	return hashlib.sha256(json.dumps(keys, default=str).encode()).hexdigest()


def enqueue(hw, dependencies, *, claim=None):
	files = shared(hw)
	if not files:
		return False
	# nosemgrep: lms-unjustified-ignore-permissions - caller checked reviewer or ownership and quota on the locked assignment
	frappe.get_doc(
		dict(
			doctype=runs.RUN,
			**(claim or {}),
			assignment=hw.name,
			batch=frappe.generate_hash(length=24),
			state="queued",
			targets=json.dumps(dependencies),
			fingerprint=snapshot(hw, files),
		)
	).insert(ignore_permissions=True)
	if not dependencies:
		frappe.db.after_commit.add(runs.wake)
	return True


def _lesson_sources(hw, row):
	from lms.lms.doctype.course_lesson.course_lesson import (
		_references_vouched_by_owner,
		_resolve_lesson_references,
		can_access_lesson,
	)

	if not can_access_lesson(row.lesson, user=hw.teacher):
		return [], []
	doc = frappe.get_doc("Course Lesson", row.lesson)
	try:
		blocks = json.loads(doc.content or "{}").get("blocks", [])
	except (ValueError, AttributeError):
		blocks = []
	texts = [strip_html(doc.body or "")]
	raw = [doc.body or ""]
	for block in blocks:
		data = block.get("data") or {}
		if block.get("type") in ("quiz", "assignment"):
			continue
		raw.append(json.dumps(data, ensure_ascii=False))
		for key in ("text", "caption", "content"):
			if isinstance(data.get(key), str):
				texts.append(strip_html(data[key]))
	if not blocks and doc.content:
		texts.append(strip_html(doc.content))
		raw.append(doc.content)
	files = []
	# Only local, owner-vouched lesson resources. Never fetch an arbitrary URL or instructor notes.
	for url in dict.fromkeys(
		re.findall(
			r"""(?<![\w./])/(?:private/)?files/[^"'<>?\n]+?\.(?:pdf|jpg|jpeg|png|webp|txt)\b""",
			unquote("\n".join(raw)),
			re.I,
		)
	):
		if url.startswith("/private/") and (row.lesson, False) not in _references_vouched_by_owner(
			_resolve_lesson_references(url)
		):
			continue
		name = frappe.db.get_value("File", {"file_url": url}, "name")
		if name:
			files.append(name)
	return texts, files


def materials(hw, *, page_index=None):
	from lms.lms.homework_materials import _material_download_allowed

	texts = [strip_html(hw.details or "")]
	files = list(_folder_files(hw))
	for row in hw.materials:
		if row.role in ("Material", "Detail Image") and _material_download_allowed(
			frappe.get_doc("File", row.file), hw.teacher
		):
			files.append(row.file)
	for r in hw.requirements:
		if r.requirement_type == "Open Lesson" and r.lesson:
			body, media = _lesson_sources(hw, r)
			texts.extend(body)
			files.extend(media)
		if r.requirement_type == "Open Assignment" and r.reference_assignment:
			texts.append(
				strip_html(frappe.db.get_value("LMS Assignment", r.reference_assignment, "question") or "")
			)
	images = []
	for number, name in enumerate(dict.fromkeys(files), 1):
		f = frappe.get_doc("File", name)
		if not re.search(r"\.(?:pdf|jpe?g|png|webp|txt)$", f.file_name or "", re.I):
			continue
		pages, words = grading.file_pages(f, page_index=page_index)
		if page_index is not None:
			for page, entry in enumerate(page_index[len(images) :], 1):
				entry.update(document=number, page=page)
		images.extend(pages)
		texts.extend(words)
		if len(images) > 40:
			raise ValueError("Too many materials")
	return "\n".join(t for t in texts if t).strip(), images


def validate(run):
	hw = frappe.get_doc(runs.HW, run.assignment)
	files = shared(hw)
	if hw.cancelled or snapshot(hw, files) != run.fingerprint:
		raise ValueError("Homework changed")
	return hw, files


def payload(run):
	hw, files = validate(run)
	by_quiz = attempts(hw)
	result = reports([a.name for rows in by_quiz.values() for a in rows], hw.name)
	rows = remaining_files(hw, files, by_quiz, result)
	page_index = []
	text, images = materials(hw, page_index=page_index) if rows else ("", [])
	sources = len(images)
	guides, answers = [], []
	length = len(text)

	def append(target, pages, words, **metadata):
		nonlocal length
		length += sum(map(len, words))
		if len(images) + len(pages) > 40 or length > 100000:
			raise ValueError("Homework too large")
		target.append(
			dict(
				**metadata,
				images=list(range(len(images) + 1, len(images) + 1 + len(pages))),
				text="\n".join(words),
			)
		)
		images.extend(pages)

	if rows:
		for key in homework_keys.assigned(hw.name):
			append(guides, *homework_keys.pages(key))
	for row in rows:
		append(answers, *grading._pages([row], FILES), id=row.name)
	config = client.settings()
	config["model"] = frappe.conf.get("lms_quiz_grader_model") or client.MODEL
	return dict(
		operation="homework",
		page_index=page_index,
		config=config,
		images=images,
		body=dict(material=text, source_pages=sources, guides=guides, answers=answers),
	)


def finish(run, events, failed):
	report = {}
	try:
		hw, files = validate(run)
		allowed = {f.name for f in files}
		for e in events:
			if e.get("file") in allowed and isinstance(e.get("review"), dict):
				report[e["file"]] = e["review"]
		if failed:
			by_quiz = attempts(hw)
			result = reports([a.name for rows in by_quiz.values() for a in rows], hw.name)
			for row in remaining_files(hw, files, by_quiz, result):
				report.setdefault(
					row.name, dict(status="manual", reason="Разбор листа не завершён. Оцените его вручную.")
				)
	except ValueError:
		failed = True
	state = "timeout" if runs.remaining(run) <= 0 else "failed" if failed else "done"
	frappe.db.set_value(runs.RUN, run.name, dict(state=state, report=json.dumps(report)))


def _attempt(doc, report, common):
	own = _public_rows(_bound_rows(doc.name))
	used = set()
	items = []
	for row in sorted(doc.result, key=lambda x: x.source_number or x.quiz_position or x.idx):
		entry = report.get(row.name, {})
		files = resolve(entry, own + common)
		used.update(f["name"] for f in files)
		status = "manual" if entry else "waiting"
		if row.graded:
			status = "accepted" if row.marks == row.marks_out_of else "partial" if row.marks else "rejected"
		elif row.ai_status == "pending":
			status = "pending"
		items.append(
			dict(
				name=row.name,
				number=row.source_number or row.quiz_position or row.idx,
				status=status,
				ai_decision=entry.get("ai_decision"),
				question=strip_html(row.question or ""),
				question_html=row.question if "<img" in (row.question or "").lower() else None,
				answer=strip_html(row.answer or ""),
				marks=row.marks if row.graded else None,
				total=row.marks_out_of,
				files=files,
				reason=entry.get("reason"),
				reference=entry.get("reference"),
				overridden=bool(row.teacher_override),
				editable=bool(row.ai_status or row.question_type == "Open Ended" or row.answer)
				and not (doc.review_status == "final" and doc.reviewed_on),
			)
		)
	return dict(
		name=doc.name,
		score=doc.score,
		total=doc.score_out_of,
		pending=doc.review_status == "pending_review",
		can_finish=doc.review_status == "pending_review"
		and all(r.graded for r in doc.result if r.ai_status or r.question_type == "Open Ended"),
		items=items,
		files=[f for f in own if f["name"] not in used],
	)


@frappe.whitelist()
def review(assignment: str):
	hw = runs._homework(assignment)
	files = shared(hw)
	common = _public_rows(files)
	by_quiz = attempts(hw)
	results = reports([a.name for rows in by_quiz.values() for a in rows], assignment)
	tests = []
	seen = set()
	for r in hw.requirements:
		if r.requirement_type != "Pass Quiz" or not r.quiz or r.quiz in seen:
			continue
		seen.add(r.quiz)
		attempt_list = []
		for a in by_quiz.get(r.quiz, []):
			doc = frappe.get_doc(runs.SUB, a.name)
			if not runs._teacher(doc):
				continue
			info = _attempt(doc, results.get(a.name, {}), common)
			info.update(attempt_number=a.attempt_number, best=a.best)
			attempt_list.append(info)
		tests.append(dict(quiz=r.quiz, title=r.label or r.quiz, attempts=attempt_list))
	last = latest(assignment)
	report = {}
	stale = bool(last and last.report and last.fingerprint != snapshot(hw, files))
	if last and last.report and not stale:
		report = json.loads(last.report)
	loose = []
	for f in _public_rows(remaining_files(hw, files, by_quiz, results)):
		entry = report.get(f["name"], {})
		loose.append(
			dict(
				name=f["name"],
				files=[f],
				question=entry.get("question"),
				status=entry.get("status", "waiting"),
				ai_decision=entry.get("status"),
				reason=entry.get("reason"),
				reference=entry.get("reference"),
			)
		)
	return dict(
		tests=tests,
		loose=loose,
		stale=stale and bool(loose),
		has_report=bool(report or any(results.values())),
		title=hw.title,
		student=frappe.utils.get_fullname(hw.student),
	)


def report_html(data):
	from html import escape

	def esc(value):
		return escape(str(value or ""))

	labels = dict(
		accepted="Верно",
		rejected="Неверно",
		manual="Нужна проверка",
		waiting="Без оценки",
		partial="Частично верно",
		pending="Проверяется",
	)
	parts = [
		"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><style>
	body{font:14px/1.48 Arial,sans-serif;color:#193535;overflow-wrap:anywhere}
	h1{font-size:23px;margin:6px 0} h2{font-size:17px;border-bottom:1px solid #99bbb6;
	padding-bottom:6px;margin-top:24px;break-after:avoid}
	p{margin:5px 0} section{break-inside:avoid;padding:10px 0;border-bottom:1px solid #e8eded}
	small{color:#546666} .accepted{color:#006758}.rejected{color:#ac3227}.manual,.partial{color:#975511}
	</style></head><body><small>ПРОВЕРКА ДОМАШНЕЙ РАБОТЫ</small>""",
		f"<h1>{esc(data['title'])}</h1>{esc(data['student'])}",
	]

	def item(row):
		title = f"Задание {row['number']}" if row.get("number") else "Решение"
		status = row["status"]
		mark = f" · {row['marks']} / {row['total']}" if row.get("marks") is not None else ""
		if row.get("overridden"):
			mark += " · Оценка учителя"
		parts.append(f'<section><b>{title} · <span class="{status}">{labels[status]}</span>{mark}</b>')
		if row.get("question"):
			parts.append(f"<p>{esc(row['question'])}</p>")
		if row.get("answer"):
			parts.append(f"<p>Ответ ученика · {esc(row['answer'])}</p>")
		if row.get("reason"):
			parts.append(f'<p style="white-space:pre-line"><b>Разбор ИИ</b> · {esc(row["reason"])}</p>')
		if row.get("reference"):
			parts.append(f"<p>Вариант ответа ИИ · {esc(row['reference'])}</p>")
		parts.append("<small>" + ", ".join(esc(f["file_name"]) for f in row["files"]) + "</small></section>")

	for test in data["tests"]:
		if not test["attempts"]:
			parts.append(f"<h2>{esc(test['title'])} · Нет попытки</h2>")
		for a in test["attempts"]:
			score = f"{a['score']} / {a['total']}"
			if a["pending"]:
				score = (
					score + " · Предварительно"
					if any(r["marks"] is not None for r in a["items"])
					else "Без оценки"
				)
			parts.append(f"<h2>{esc(test['title'])} · Попытка {a['attempt_number']} · {score}</h2>")
			for row in a["items"]:
				item(row)
	if data["loose"]:
		parts.append("<h2>Остальные решения</h2>")
		for row in data["loose"]:
			item(row)
	return "".join(parts) + "</body></html>"


@frappe.whitelist()
def download(assignment: str):
	from frappe.utils.pdf import get_pdf

	from lms.lms.homework_pdf import _download_response

	data = review(assignment)
	if not data["has_report"]:
		frappe.throw("Пока нет результатов проверки")
	_download_response(f"review-{assignment}", get_pdf(report_html(data)))
