"""One ranking for progress, the homework checklist and quiz review."""

import frappe


def pending_grades(names: list[str]) -> set[str]:
	if not names:
		return set()
	return {
		row.parent
		for row in frappe.get_all(
			"LMS Quiz Result",
			filters={
				"parenttype": "LMS Quiz Submission",
				"parent": ("in", names),
				"question_type": "Open Ended",
			},
			fields=["parent", "graded", "answer"],
		)
		if not row.graded and (row.answer or "").strip()
	}


def history(member: str, quizzes: list[str]) -> dict[str, list]:
	"""Caller checks access. Number chronologically, use latest on an exact tie."""
	if not quizzes:
		return {}
	rows = frappe.get_all(
		"LMS Quiz Submission",
		filters={"member": member, "quiz": ("in", quizzes)},
		fields=[
			"name", "quiz", "quiz_title", "score", "score_out_of",
			"percentage", "passing_percentage", "creation",
		],
		order_by="creation asc, name asc",
	)
	pending = pending_grades([r.name for r in rows])
	grouped = {}
	for row in rows:
		attempts = grouped.setdefault(row.quiz, [])
		attempts.append(row)
		row.attempt_number = len(attempts)
		row.pending = row.name in pending
		row.best = False
	for attempts in grouped.values():
		best = max(
			(a for a in attempts if not a.pending),
			key=lambda a: (a.percentage or 0, a.attempt_number),
			default=None,
		)
		if best:
			best.best = True
		attempts.reverse()
	return grouped


def best_attempt(attempts):
	return next((a for a in attempts if a.best), None)


@frappe.whitelist()
def my_attempts(quiz: str) -> list:
	if not isinstance(quiz, str) or not quiz:
		return []
	return history(frappe.session.user, [quiz]).get(quiz, [])


@frappe.whitelist()
def review_attempts(submission: str) -> list:
	if not isinstance(submission, str) or not submission:
		frappe.throw(frappe._("Invalid quiz submission."))
	doc = frappe.get_doc("LMS Quiz Submission", submission)
	doc.check_permission("read")
	from lms.lms.doctype.lms_quiz.lms_quiz import _can_review_submission

	if not _can_review_submission(doc.quiz):
		frappe.throw(frappe._("You are not authorized to grade this submission."), frappe.PermissionError)
	return history(doc.member, [doc.quiz]).get(doc.quiz, [])
