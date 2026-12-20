"""Server-owned checks for the current unsubmitted quiz, separate from grades."""

import hashlib
import json

import frappe
from frappe import _
from frappe.utils import cint

LOCK = "LMS Quiz Answer Lock"


def _key(quiz):
	return hashlib.sha256(json.dumps([frappe.session.user, quiz]).encode()).hexdigest()


def _serialize():
	# Share the transaction boundary with submission, including the first
	# check, when there is no draft row yet to lock.
	frappe.db.get_value("User", frappe.session.user, "name", for_update=True)


def version(quiz, *, writing=False):
	return (
		frappe.db.get_value(
			"LMS Quiz Submission",
			{"member": frappe.session.user, "quiz": quiz},
			"name",
			order_by="creation desc, name desc",
			for_update=writing,
		)
		or "initial"
	)


def current(quiz, *, writing=False):
	raw = frappe.db.get_value(LOCK, _key(quiz), "payload", for_update=writing)
	if not raw:
		return {}
	from lms.lms.doctype.lms_quiz.lms_quiz import check_input_answers, verify_answer

	# Keep the original answer locked. A verdict stored before a key correction
	# must never supersede the current key or a manual review decision.
	checked = json.loads(raw)
	for ref in frappe.get_all(
		"LMS Quiz Reference",
		filters={"question": ("in", list(checked))},
		fields=["question", "manual_only", "bank_corrected"],
	):
		row = checked[ref.question]
		if ref.manual_only:
			row["correct"] = None
		elif ref.bank_corrected:
			kind = frappe.db.get_value("LMS Question", ref.question, "type")
			row["correct"] = int(
				verify_answer(ref.question, row["answer"])
				if kind == "Choices"
				else check_input_answers(ref.question, row["answer"][0])
			)
	return checked


def _different():
	frappe.throw(_("Ответ уже зафиксирован. Обновите страницу, чтобы увидеть его."), frappe.ValidationError)


def check(quiz, question, answers, attempt):
	from lms.lms.doctype.lms_question.lms_question import QUESTION_OPTION_FIELDS
	from lms.lms.doctype.lms_quiz.lms_quiz import check_input_answers, verify_answer
	from lms.lms.schedule_utils import assert_within_schedule

	if any(not isinstance(v, str) or not v.strip() for v in answers) or len(answers) > 10:
		frappe.throw(_("Invalid answers submitted."), frappe.ValidationError)
	if sum(map(len, answers)) > 64000:
		frappe.throw(_("Invalid answers submitted."), frappe.ValidationError)
	settings = frappe.db.get_value(
		"LMS Quiz",
		quiz,
		[
			"title",
			"allow_self_check",
			"show_answers",
			"enable_proctoring",
			"enable_scheduling",
			"schedule_start",
			"schedule_end",
			"max_attempts",
		],
		as_dict=True,
	)
	if not settings.show_answers and not (settings.allow_self_check and not settings.enable_proctoring):
		frappe.throw(_("Live answer checking is not enabled for this quiz."), frappe.PermissionError)
	assert_within_schedule(
		settings.enable_scheduling, settings.schedule_start, settings.schedule_end, label=settings.title
	)
	kind = frappe.db.get_value("LMS Question", question, "type")
	from lms.lms.laboratory.protection import manual_questions

	if kind not in ("Choices", "User Input") or question in manual_questions([question]):
		frappe.throw(_("Это задание проверяет преподаватель."), frappe.ValidationError)
	if not answers:
		# Preserve the legacy empty request shape without revealing missing options.
		return [0] * len(QUESTION_OPTION_FIELDS) if kind == "Choices" else 0
	if kind == "Choices":
		values = frappe.db.get_value(
			"LMS Question", question, ["multiple", *QUESTION_OPTION_FIELDS], as_dict=True
		)
		if (
			(not values.multiple and len(answers) != 1)
			or len(set(answers)) != len(answers)
			or not set(answers).issubset({values.get(k) for k in QUESTION_OPTION_FIELDS if values.get(k)})
		):
			frappe.throw(_("Invalid answers submitted."), frappe.ValidationError)
	elif len(answers) != 1:
		frappe.throw(_("Invalid answers submitted."), frappe.ValidationError)

	_serialize()
	if attempt and version(quiz, writing=True) != attempt:
		frappe.throw(_("Эта попытка уже сдана. Обновите страницу."), frappe.ValidationError)
	if settings.max_attempts and frappe.db.count(
		"LMS Quiz Submission", {"member": frappe.session.user, "quiz": quiz}
	) >= cint(settings.max_attempts):
		frappe.throw(_("Попытки закончились."), frappe.PermissionError)
	checked = current(quiz, writing=True)
	if question in checked:
		if answers != checked[question]["answer"]:
			_different()
		return checked[question]["correct"]
	from lms.lms.quiz_ai.grading import usable_keys

	if question not in usable_keys({question: kind}):
		# Do not lock an uncheckable response as incorrect before submission.
		return {"deferred": True}
	# A scalar only: an option-by-option bitmap would disclose the key.
	correct = int(
		bool(
			verify_answer(question, answers)
			if kind == "Choices"
			else check_input_answers(question, answers[0])
		)
	)
	checked[question] = {"answer": answers, "correct": correct}
	key = _key(quiz)
	payload = json.dumps(checked, ensure_ascii=False)
	if len(checked) > 1:
		frappe.db.set_value(LOCK, key, "payload", payload)
	else:
		# nosemgrep: lms-unjustified-ignore-permissions - private state for the authenticated learner only
		frappe.get_doc({"doctype": LOCK, "scope_key": key, "payload": payload}).insert(
			ignore_permissions=True
		)
	return correct


def enforce(quiz, results, *, submitting=False):
	"""Never accept a changed or removed locked response from a second tab."""
	if submitting:
		_serialize()
	checked = current(quiz, writing=submitting)
	if not checked:
		return False
	allowed = set(frappe.get_all("LMS Quiz Question", filters={"parent": quiz}, pluck="question"))
	incoming = {row["question_name"]: row.get("answer") for row in results}
	for name, row in checked.items():
		if name in allowed and incoming.get(name) != row["answer"]:
			_different()
	return True


def clear(quiz):
	frappe.db.delete(LOCK, {"name": _key(quiz)})
