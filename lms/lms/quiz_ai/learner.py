"""One learner request per set of solutions. Persist claims with the queued work."""

import hashlib
import json
import math

import frappe
from frappe.utils import get_datetime, now_datetime

from lms.lms.permissions import can_access_quiz
from lms.lms.quiz_submission_attachments import _bound_rows

from . import grading, homework, runs

COOLDOWN = 15 * 60


def _digest(*values):
	return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def _files(rows):
	if not rows:
		return set()
	return set(
		frappe.get_all("File", filters={"name": ("in", [r.file for r in rows])}, pluck="content_hash")
	) - {None, ""}


def _inputs(doc, shared):
	return (
		shared
		| _files(_bound_rows(doc.name))
		| {
			_digest(r.question_name, " ".join(r.answer.split()))
			for r in runs._targets(doc)
			if (r.answer or "").strip()
		}
	)


def _claim(kind, name, inputs):
	return dict(
		learner_scope=_digest(frappe.session.user, kind, name), solution_hashes=json.dumps(sorted(inputs))
	)


def _history(filters, lock):
	# A current read matters even after locking the user: the transaction may
	# already have an older consistent snapshot from request authentication.
	return frappe.db.get_values(
		runs.RUN,
		filters,
		["state", "creation", "solution_hashes", "learner_scope"],
		as_dict=True,
		order_by="creation desc",
		for_update=lock,
	)


def _limit(history, inputs, *, manual_scope=None):
	if any(row.state in runs.ACTIVE for row in history):
		return "running", 0
	if not inputs:
		return "hidden", 0
	if not history:
		return "ready", 0
	wait = max(0, math.ceil(COOLDOWN - (now_datetime() - get_datetime(history[0].creation)).total_seconds()))
	# A deferred automatic result still permits one explicit request.
	# Its start time counts towards the same fifteen-minute interval.
	seen = {
		value
		for row in history
		if not manual_scope or row.learner_scope == manual_scope
		for value in json.loads(row.solution_hashes)
	}
	if not inputs.difference(seen):
		return "unchanged", wait
	return ("cooldown" if wait else "ready"), wait


def _quiz_history(quiz, lock):
	scopes = [_digest(frappe.session.user, kind, quiz) for kind in ("automatic", "test")]
	return _history({"learner_scope": ("in", scopes)}, lock)


def automatic(doc):
	"""A retake cannot buy another automatic check by resending the same file."""
	inputs = _inputs(doc, set())
	claim = _claim("automatic", doc.quiz, inputs)
	history = _quiz_history(doc.quiz, True)
	if _limit(history, inputs)[0] == "ready":
		return runs.create([doc], automatic=True, claims={doc.name: claim})
	# Save the attempt normally even if it cannot start another worker.
	for row in doc.result:
		if row.ai_status == "pending":
			row.ai_status = "manual"
	doc.flags.server_grading = True
	# nosemgrep: lms-unjustified-ignore-permissions - only the newly submitted own attempt, no grades changed
	doc.save(ignore_permissions=True)
	return []


def _attempts(hw):
	seen = set()
	for row in runs._attempts(hw):
		if row.quiz not in seen:
			seen.add(row.quiz)
			yield row.name


def _summary(hw):
	"""Only totals for the current loose sheets. Never send reasons or keys."""
	last = homework.latest(hw.name)
	if not last:
		return ""
	if last.state in ("timeout", "failed"):
		return "Проверка не завершена. Обратитесь к учителю."
	if not last.report or last.fingerprint != homework.snapshot(hw, homework.shared(hw)):
		return ""
	rows = list(json.loads(last.report).values())
	labels = {"accepted": "Верно", "rejected": "Неверно", "manual": "Нужен учитель"}
	return " · ".join(
		f"{label} — {n}" for key, label in labels.items() if (n := sum(r.get("status") == key for r in rows))
	)


def _check(submission, assignment, *, start):
	if bool(submission) == bool(assignment):
		frappe.throw("Укажите попытку или домашнюю работу")
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw("Требуется вход", frappe.PermissionError)
	if not grading.enabled():
		return dict(state="hidden")
	if start:
		# Same lock/order as quiz_sheet.enforce during submission. All entry
		# points share this lock until the request commits its runs.
		frappe.db.get_value("User", user, "name", for_update=True)
	hw = None
	shared = set()
	if assignment:
		hw = frappe.get_doc(runs.HW, assignment, for_update=start)
		if hw.student != user or hw.cancelled:
			frappe.throw("Нет доступа к этой работе", frappe.PermissionError)
		if hw.status == "Done":
			return dict(state="hidden")
		if frappe.db.get_value(
			runs.RUN, {"assignment": hw.name, "state": ("in", runs.ACTIVE)}, "name", for_update=start
		):
			return dict(state="running")
		shared = _files(homework.shared(hw))
		names = sorted(_attempts(hw))
	else:
		names = [submission]
	docs, claims = [], {}
	inputs = set(shared)
	for name in names:
		doc = frappe.get_doc(runs.SUB, name, for_update=start)
		if doc.member != user:
			frappe.throw("Нет доступа к этой попытке", frappe.PermissionError)
		if runs.active(name, lock=start):
			return dict(state="running")
		if doc.review_status != "pending_review" or not runs._targets(doc):
			continue
		if not can_access_quiz(doc.quiz) or frappe.db.get_value("LMS Quiz", doc.quiz, "laboratory_origin"):
			continue
		solutions = _inputs(doc, shared)
		claim = _claim("test", doc.quiz, solutions)
		history = _quiz_history(doc.quiz, start)
		state, wait = _limit(history, solutions, manual_scope=claim["learner_scope"])
		if state in ("running", "cooldown") or (state != "ready" and not hw):
			return dict(state=state, retry_after=wait)
		inputs.update(solutions)
		if state == "ready":
			docs.append(doc)
			claims[doc.name] = claim
	if hw:
		history = _history({"assignment": hw.name, "learner_scope": ("is", "set")}, start)
		state, wait = _limit(history, inputs)
		if state != "ready":
			result = dict(state=state, retry_after=wait)
			if state == "unchanged" and not start:
				result["message"] = _summary(hw)
			return result
	if not shared and not docs:
		return dict(state="hidden")
	if not start:
		return dict(state="ready")
	queued = runs.create(docs, hw.name if hw else None, claims=claims)
	if hw and shared:
		homework.enqueue(hw, queued, claim=_claim("homework", hw.name, shared))
	return dict(state="running", started=True)


@frappe.whitelist()
def status(submission: str | None = None, assignment: str | None = None):
	return _check(submission, assignment, start=False)


@frappe.whitelist(methods=["POST"])
def start(submission: str | None = None, assignment: str | None = None):
	return _check(submission, assignment, start=True)
