"""Grading queue, teacher actions and access checks. One durable run per attempt."""

import hashlib
import json

import frappe
from frappe.utils import get_datetime, now_datetime

from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import _may_grade_submission
from lms.lms.quiz_submission_attachments import _bound_rows

from . import grading

RUN = "LMS Grading Run"
SUB = "LMS Quiz Submission"
HW = "LMS Homework Assignment"
ACTIVE = ("queued", "extracting", "reading", "matching", "ready", "checking")


def active(name, *, lock=False):
	return frappe.db.get_value(
		RUN,
		{"submission": name, "state": ("in", ACTIVE)},
		["name", "state", "creation", "deadline"],
		as_dict=True,
		for_update=lock,
	)


def remaining(run):
	if not run.deadline:
		return grading.client.TIMEOUT
	return (get_datetime(run.deadline) - now_datetime()).total_seconds()


def _teacher(doc):
	return doc.member != frappe.session.user and _may_grade_submission(doc.quiz, doc.name)


def _homework(assignment, *, lock=False):
	from lms.lms.homework_attachments import _teacher_of

	hw = frappe.get_doc(HW, assignment, for_update=lock)
	if hw.cancelled or not _teacher_of(hw) or hw.student == frappe.session.user:
		frappe.throw("Нет доступа к проверке домашней работы", frappe.PermissionError)
	return hw


def _attempts(hw):
	quizzes = {r.quiz for r in hw.requirements if r.requirement_type == "Pass Quiz" and r.quiz}
	if not quizzes:
		return []
	return frappe.get_all(
		SUB,
		filters={
			"member": hw.student,
			"quiz": ("in", list(quizzes)),
			"creation": (">=", hw.assigned_at),
			"review_status": "pending_review",
		},
		fields=["name", "quiz", "quiz_title", "creation"],
		order_by="creation desc, name desc",
	)


def _targets(doc):
	from lms.lms.laboratory.protection import manual_questions

	manual = manual_questions([row.question_name for row in doc.result])
	return [
		r
		for r in doc.result
		if r.question_name not in manual and not r.graded
		and not r.teacher_override
		and (
			r.question_type == "Open Ended"
			or r.ai_status in ("manual", "pending")
			or (r.answer or "").strip()
		)
	]


def attachments(doc, assignment):
	rows = [("LMS Quiz Submission Attachment", doc.name, r) for r in _bound_rows(doc.name)]
	if assignment:
		rows.extend(
			("LMS Homework Attachment", "shared", r)
			for r in frappe.get_all(
				"LMS Homework Attachment",
				filters={"assignment": assignment, "student": doc.member},
				fields=["name", "file", "file_name"],
				order_by="creation asc, name asc",
			)
		)
	return rows


def fingerprint(doc, assignment, ids):
	files = sorted(
		(scope, row.name, row.file, frappe.db.get_value("File", row.file, "content_hash"))
		for _, scope, row in attachments(doc, assignment)
	)
	rows = [
		(
			r.name,
			r.question_name,
			r.question,
			r.answer,
			r.marks_out_of,
			r.source_number,
			str(frappe.db.get_value("LMS Quiz Reference", r.question_name, "modified")),
			str(frappe.db.get_value("LMS Question", r.question_name, "modified")),
		)
		for r in doc.result
		if r.name in ids
	]
	return hashlib.sha256(json.dumps([doc.member, doc.quiz, rows, files], default=str).encode()).hexdigest()


def wake():
	try:
		frappe.enqueue(
			"lms.lms.quiz_ai.dispatcher.pump",
			queue="long",
			timeout=1320,
			job_id="quiz-grader-pump",
			deduplicate=True,
		)
	except Exception:
		frappe.logger("lms").warning("Grader dispatch deferred to scheduler")


def create(docs, assignment=None, automatic=False, *, claims=None):
	batch = frappe.generate_hash(length=24)
	names = []
	for doc in docs:
		if active(doc.name, lock=True):
			continue
		rows = [r for r in _targets(doc) if not automatic or r.ai_status == "pending"]
		if doc.review_status != "pending_review" or not rows:
			continue
		if not attachments(doc, assignment) and not any(r.answer for r in rows):
			continue
		if not automatic:
			for r in rows:
				r.ai_status = "pending"
			doc.flags.server_grading = True
			# nosemgrep: lms-unjustified-ignore-permissions - caller checks reviewer or ownership and quota on each locked attempt
			doc.save(ignore_permissions=True)
		ids = [r.name for r in rows]
		# nosemgrep: lms-unjustified-ignore-permissions - internal job for an authorized attempt, no public insert
		run = frappe.get_doc(
			dict(
				doctype=RUN,
				batch=batch,
				**(claims[doc.name] if claims else {}),
				submission=doc.name,
				assignment=assignment,
				state="queued",
				targets=json.dumps(ids),
				fingerprint=fingerprint(doc, assignment, ids),
			)
		).insert(ignore_permissions=True)
		names.append(run.name)
	if names:
		frappe.db.after_commit.add(wake)
	return names


def _latest(assignment):
	"""One submission per quiz, newest pending attempt with material."""
	seen = set()
	for attempt in _attempts(_homework(assignment)):
		if attempt.quiz in seen:
			continue
		doc = frappe.get_doc(SUB, attempt.name)
		targets = _targets(doc)
		if _teacher(doc) and targets and (attachments(doc, assignment) or any(r.answer for r in targets)):
			seen.add(attempt.quiz)
			yield attempt


@frappe.whitelist(methods=["POST"])
def start(submission: str | None = None, assignment: str | None = None):
	if not grading.enabled():
		frappe.throw("Проверка ИИ выключена")
	if assignment and not submission:
		from . import homework

		hw = _homework(assignment, lock=True)
		if frappe.db.get_value(
			RUN, {"assignment": assignment, "state": ("in", ACTIVE)}, "name", for_update=True
		):
			return {"started": 0}
		attempts = [a.name for a in _latest(assignment)]
	elif submission and not assignment:
		attempts = [submission]
	else:
		frappe.throw("Укажите попытку или домашнюю работу")
	docs = [frappe.get_doc(SUB, n, for_update=True) for n in sorted(attempts)]
	if not all(_teacher(d) for d in docs):
		frappe.throw("Нет права проверять попытку", frappe.PermissionError)
	if assignment and any(active(d.name, lock=True) for d in docs):
		return {"started": 0}
	names = create(docs, assignment)
	extra = assignment and homework.enqueue(hw, names)
	return {"started": len(names) or int(bool(extra))}


@frappe.whitelist()
def panel(submission: str | None = None, assignment: str | None = None, show_queue: int = 0):
	if not grading.enabled():
		return {"enabled": False}
	choices = []
	report = {}
	last_state = None
	partial = False
	submission_modified = None
	if assignment:
		from . import homework

		choices = list(_latest(assignment))
		last = homework.latest(assignment)
		last_state = last.state if last else None
		partial = bool(
			last
			and last.report
			and any(i.get("status") in ("accepted", "rejected") for i in json.loads(last.report).values())
		)
	elif submission:
		doc = frappe.get_doc(SUB, submission)
		if not _teacher(doc):
			frappe.throw("Нет права проверять попытку", frappe.PermissionError)
		submission_modified = doc.modified
		if (
			doc.review_status == "pending_review"
			and _targets(doc)
			and (active(doc.name) or attachments(doc, None) or any(r.answer for r in _targets(doc)))
		):
			choices.append(doc)
		latest = frappe.get_all(
			RUN,
			filters={"submission": submission},
			fields=["report", "state", "assignment"],
			order_by="creation desc",
			limit=1,
		)
		if latest:
			last_state = latest[0].state
		from lms.lms.homework_attachments import _teacher_of

		from . import homework

		common = []
		context = None
		prior = frappe.get_all(
			RUN,
			filters={"submission": submission, "assignment": ("is", "set")},
			pluck="assignment",
			order_by="creation desc",
			limit=1,
		)
		if prior:
			hw = frappe.get_doc(HW, prior[0])
			if not hw.cancelled and hw.student == doc.member and _teacher_of(hw):
				context = hw.name
				common = homework._public_rows(homework.shared(hw))
		report = homework.reports([submission], context).get(submission, {})
		own = homework._public_rows(_bound_rows(submission))
		for entry in report.values():
			entry["files"] = homework.resolve(entry, own + common)
	else:
		frappe.throw("Укажите попытку или домашнюю работу")
	from .dispatcher import page_progress

	items, slots = [], set()
	waiting = 0
	busy = set()
	for r in frappe.get_all(
		RUN,
		filters={"state": ("in", ACTIVE)},
		fields=["name", "batch", "submission", "assignment", "state", "deadline", "creation"],
		order_by="creation asc, name asc",
	):
		busy.add(r.submission)
		if r.deadline:
			slots.add(r.name if r.state == "checking" else r.batch)
		else:
			waiting += 1
		if not r.submission:
			if not show_queue and assignment != r.assignment:
				continue
			from lms.lms.homework_attachments import _teacher_of

			hw = frappe.get_doc(HW, r.assignment)
			if not hw.cancelled and _teacher_of(hw) and hw.student != frappe.session.user:
				items.append(
					dict(
						assignment=hw.name,
						title=hw.title,
						student=frappe.utils.get_fullname(hw.student),
						stage="homework" if r.deadline else "queued",
						seconds=max(0, int(remaining(r))) if r.deadline else None,
						position=None if r.deadline else waiting,
					)
				)
			continue
		if not show_queue and not any(a.name == r.submission for a in choices):
			continue
		attempt = frappe.db.get_value(SUB, r.submission, ["quiz", "member", "quiz_title"], as_dict=True)
		if (
			attempt
			and attempt.member != frappe.session.user
			and _may_grade_submission(attempt.quiz, r.submission)
		):
			items.append(
				dict(
					submission=r.submission,
					title=attempt.quiz_title,
					student=frappe.utils.get_fullname(attempt.member),
					stage=r.state,
					progress=page_progress(r),
					seconds=max(0, int(remaining(r))) if r.deadline else None,
					position=None if r.deadline else waiting,
				)
			)
	ready = [a for a in choices if a.name not in busy]
	file_count = sum(len(_bound_rows(a.name)) for a in ready)
	shared_count = frappe.db.count("LMS Homework Attachment", {"assignment": assignment}) if assignment else 0
	return dict(
		file_count=file_count,
		shared_count=shared_count,
		enabled=True,
		last_state=last_state,
		partial=partial,
		submission_modified=submission_modified,
		occupied=len(slots),
		items=items,
		report=report,
		choices=[dict(name=a.name, quiz=a.quiz, title=a.quiz_title, busy=a.name in busy) for a in choices],
	)
