"""One ranking for progress, the homework checklist and quiz review."""

import frappe


def pending_grades(names: list[str]) -> set[str]:
	if not names:
		return set()
	states = dict(frappe.get_all("LMS Quiz Submission", filters={"name": ("in", names)},
		fields=["name", "review_status"], as_list=True))
	pending = {name for name, state in states.items() if state == "pending_review"}
	legacy = [name for name in names if not states.get(name)]
	if not legacy:
		return pending
	return pending | {
		row.parent
		for row in frappe.get_all(
			"LMS Quiz Result",
			filters={
				"parenttype": "LMS Quiz Submission",
				"parent": ("in", legacy),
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
	ai = frappe.get_all("LMS Quiz Result", filters={"parent": ("in", list(pending)), "parenttype": "LMS Quiz Submission",
		"ai_status": ("in", ["pending", "manual"])}, fields=["parent", "ai_status"]) if pending else []
	checking = {r.parent for r in ai if r.ai_status == "pending"}
	manual = {r.parent for r in ai if r.ai_status == "manual"}
	grouped = {}
	for row in rows:
		attempts = grouped.setdefault(row.quiz, [])
		attempts.append(row)
		row.attempt_number = len(attempts)
		row.pending = row.name in pending
		row.ai_pending = row.name in checking
		row.ai_manual = row.name in manual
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
		from lms.lms.permissions import homework_reviewer
		if homework_reviewer(doc.name):
			return [a for a in history(doc.member, [doc.quiz]).get(doc.quiz, []) if homework_reviewer(a.name)]
		frappe.throw(frappe._("You are not authorized to grade this submission."), frappe.PermissionError)
	return history(doc.member, [doc.quiz]).get(doc.quiz, [])


def _active_assignments(member, quiz):
	parents = frappe.get_all(
		"LMS Homework Requirement",
		filters={"parenttype": "LMS Homework Assignment", "quiz": quiz, "requirement_type": "Pass Quiz"},
		pluck="parent",
	)
	if not parents:
		return []
	return frappe.get_all(
		"LMS Homework Assignment",
		filters={
			"name": ("in", parents), "student": member, "cancelled": 0,
			"status": ("in", ["To Do", "In Progress"]),
		},
		pluck="name",
	)


def draft_version(quiz):
	member = frappe.session.user
	if not _active_assignments(member, quiz):
		return None
	return frappe.db.count("LMS Quiz Submission", {"member": member, "quiz": quiz})


def _draft_key(assignment, quiz, version):
	# A late write after submission cannot revive a previous draft.
	return f"homework-draft:{assignment}:{quiz}:{version}"


@frappe.whitelist(methods=["POST"])
def sync_draft(quiz: str, version: int, questions: list, answers: list, current: str):
	"""Transient read-only teacher snapshot. Never creates or grades a submission."""
	from frappe.utils import now_datetime
	from lms.lms.permissions import can_access_quiz

	member = frappe.session.user
	if not isinstance(quiz, str) or not can_access_quiz(quiz):
		frappe.throw(frappe._("Not permitted"), frappe.PermissionError)
	assignments = _active_assignments(member, quiz)
	if not assignments or version != frappe.db.count("LMS Quiz Submission", {"member": member, "quiz": quiz}):
		return
	allowed = set(frappe.get_all("LMS Quiz Question", filters={"parent": quiz}, pluck="question"))
	if not questions or any(not isinstance(q, str) or q not in allowed for q in questions):
		frappe.throw(frappe._("Invalid quiz submission."))
	if len(questions) != len(set(questions)) or current not in questions:
		frappe.throw(frappe._("Invalid quiz submission."))
	data = {}
	for row in answers:
		if not isinstance(row, dict) or row.get("question_name") not in questions:
			frappe.throw(frappe._("Invalid quiz submission."))
		values = row.get("answer")
		if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
			frappe.throw(frappe._("Invalid quiz submission."))
		text = ", ".join(values).strip()
		if text:
			data[row["question_name"]] = text
	if sum(map(len, data.values())) > 512000:
		return
	snapshot = {"questions": questions, "answers": data, "current": current, "updated": str(now_datetime())}
	for assignment in assignments:
		frappe.cache.set_value(_draft_key(assignment, quiz, version), snapshot, expires_in_sec=7 * 86400)


@frappe.whitelist()
def homework_attempts(assignment: str):
	"""Only the assignment's reviewer may see its learner's unfinished answers."""
	from lms.lms.homework_api import _is_privileged
	from lms.lms.doctype.lms_quiz.lms_quiz import _can_review_submission

	if not isinstance(assignment, str) or not assignment:
		frappe.throw(frappe._("Not permitted"), frappe.PermissionError)
	doc = frappe.get_doc("LMS Homework Assignment", assignment)
	if doc.cancelled or doc.student == frappe.session.user or (
		doc.teacher != frappe.session.user and not _is_privileged()
	):
		frappe.throw(frappe._("Not permitted"), frappe.PermissionError)
	quizzes = {
		r.quiz: r.label for r in doc.requirements
		if r.requirement_type == "Pass Quiz" and r.quiz and _can_review_submission(r.quiz)
	}
	by_quiz = history(doc.student, list(quizzes))
	result = []
	for quiz, title in quizzes.items():
		attempts = by_quiz.get(quiz, [])
		draft = None
		if doc.status in ("To Do", "In Progress"):
			draft = frappe.cache.get_value(_draft_key(doc.name, quiz, len(attempts)))
		rows = []
		if draft:
			texts = {
				r.question: r.question_detail for r in frappe.get_all(
					"LMS Quiz Question", filters={"parent": quiz}, fields=["question", "question_detail"]
				)
			}
			rows = [
				{"text": texts.get(q), "answer": draft["answers"].get(q), "current": q == draft["current"]}
				for q in draft["questions"] if q in texts
			]
		result.append({
			"quiz": quiz, "title": title, "attempts": attempts, "draft": rows,
			"updated": draft["updated"] if draft else None,
			"limit": frappe.db.get_value("LMS Quiz", quiz, "max_attempts") or 0,
		})
	return result
