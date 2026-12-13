"""Checked points and teacher feedback. Never return answers, keys or file URLs."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

import frappe
from frappe import _
from frappe.utils import cint

from lms.lms import homework_api, homework_service
from lms.lms.quiz_positions import missing_positions

SUBMISSION = "LMS Quiz Submission"
HOMEWORK = "LMS Homework Assignment"
STAFF = {"Course Creator", "Moderator", "System Manager", "Batch Evaluator"}


def _staff():
	return frappe.session.user == "Administrator" or bool(STAFF.intersection(frappe.get_roles()))


def _student(member=None):
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not member or member == user:
		return user
	if not _staff():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	homework_service.validate_assignment_student(member)
	return member


def _homework_counts(members):
	if not members:
		return {}
	args = {"students": tuple(members)}
	student_where = " AND student IN %(students)s"
	rows = frappe.db.sql(
		"""SELECT student, COUNT(*) AS issued,
		SUM(CASE WHEN status='Done' THEN 1 ELSE 0 END) AS accepted,
		SUM(CASE WHEN first_opened_at IS NOT NULL THEN 1 ELSE 0 END) AS opened,
		SUM(CASE WHEN status='Review' THEN 1 ELSE 0 END) AS waiting
		FROM `tabLMS Homework Assignment` WHERE cancelled=0"""
		+ student_where
		+ " GROUP BY student",
		args,
		as_dict=True,
	)
	return {r.student: {k: cint(r[k]) for k in ("issued", "accepted", "opened", "waiting")} for r in rows}


def _latest_by_student(members, group):
	"""One result per visible student, regardless of class size or history."""
	if not members:
		return {}
	rows = frappe.db.sql(
		"""WITH ranked AS (
		SELECT s.member,s.name,s.quiz,s.quiz_title,s.review_status,s.reviewed_by,
		ROW_NUMBER() OVER (PARTITION BY s.member ORDER BY s.creation DESC,s.name DESC) AS seq
		FROM `tabLMS Quiz Submission` s
		WHERE s.member IN %(members)s AND (%(grp)s='' OR EXISTS
		(SELECT 1 FROM `tabLMS Test Placement` p WHERE p.quiz=s.quiz AND p.test_group=%(grp)s))
		AND EXISTS (SELECT 1 FROM `tabLMS Quiz Result` r WHERE r.parent=s.name
			AND r.parenttype='LMS Quiz Submission'
			AND (COALESCE(r.ai_status,'') NOT IN ('manual','pending') AND (r.graded=1 OR (COALESCE(r.ai_status,'')='' AND r.question_type IN ('Choices','User Input'))))))
		SELECT s.member,s.name,s.quiz,COALESCE(q.title,s.quiz_title,s.quiz) AS title,s.review_status,s.reviewed_by
		FROM ranked s LEFT JOIN `tabLMS Quiz` q ON q.name=s.quiz WHERE s.seq=1""",
		{"members": tuple(members), "grp": group},
		as_dict=True,
	)
	return {r.pop("member"): r for r in _with_marks(rows)}


def _attempts(member, group="", oldest=False, limit=50, offset=0):
	# A recorded zero is a checked result. Unchecked written answers are
	# represented separately and contribute neither score nor maximum.
	values = {"student": member, "grp": group, "limit": limit, "offset": offset}
	group_where = (
		""" AND EXISTS (SELECT 1 FROM `tabLMS Test Placement` p
		WHERE p.quiz=s.quiz AND p.test_group=%(grp)s)"""
		if group
		else ""
	)
	order = "ASC" if oldest else "DESC"
	rows = frappe.db.sql(
		"""SELECT s.name, s.quiz, COALESCE(q.title,s.quiz_title,s.quiz) AS title,
		s.creation, s.review_status, s.reviewed_by
		FROM `tabLMS Quiz Submission` s LEFT JOIN `tabLMS Quiz` q ON q.name=s.quiz
		WHERE s.member=%(student)s AND EXISTS (SELECT 1 FROM `tabLMS Quiz Result` r
			WHERE r.parent=s.name AND r.parenttype='LMS Quiz Submission'
			AND (COALESCE(r.ai_status,'') NOT IN ('manual','pending') AND (r.graded=1 OR (COALESCE(r.ai_status,'')='' AND r.question_type IN ('Choices','User Input')))))"""
		+ group_where
		+ f" ORDER BY s.creation {order}, s.name {order} LIMIT %(limit)s OFFSET %(offset)s",
		values,
		as_dict=True,
	)
	return _with_marks(rows)


def _with_marks(rows):
	if not rows:
		return []
	results = defaultdict(list)
	answers = frappe.get_all(
		"LMS Quiz Result",
		filters={"parent": ("in", [r.name for r in rows]), "parenttype": SUBMISSION},
		fields=[
			"name",
			"teacher_note",
			"parent",
			"question_name",
			"quiz_position",
			"ai_status",
			"question_type",
			"graded",
			"marks",
			"marks_out_of",
			"teacher_override",
		],
		order_by="idx asc",
	)
	positions = missing_positions(rows, answers)
	for r in answers:
		# Legacy typed answers predate the graded flag. Never apply this
		# fallback to short answers awaiting a verdict on a shared file.
		manual = r.ai_status == "reviewed" or (not r.ai_status and r.question_type == "Open Ended")
		checked = r.ai_status not in ("manual", "pending") and bool(
			r.graded or (not r.ai_status and r.question_type in ("Choices", "User Input"))
		)
		method = ("teacher" if manual or r.teacher_override else "auto") if checked else "pending"
		results[r.parent].append(
			{
				"row": r.name,
				"note": r.teacher_note or "",
				"n": r.quiz_position or positions.get(r.name),
				"method": method,
				"marks": cint(r.marks) if checked else None,
				"maximum": cint(r.marks_out_of),
			}
		)
	for row in rows:
		row.cells = sorted(results[row.name], key=lambda c: (c["n"] is None, c["n"]))
		checked = [r for r in row.cells if r["marks"] is not None]
		row.score = sum(r["marks"] for r in checked)
		row.maximum = sum(r["maximum"] for r in checked)
		row.checked = len(checked)
		pending = len(checked) != len(row.cells) or row.review_status == "pending_review"
		teacher = bool(row.pop("reviewed_by", None)) or any(r["method"] == "teacher" for r in checked)
		row.method = "pending" if pending else "teacher" if teacher else "auto"
	return rows


def _groups(member=None):
	if member:
		return frappe.db.sql(
			"""SELECT DISTINCT g.name,g.title FROM `tabLMS Test Group` g
			JOIN `tabLMS Test Placement` p ON p.test_group=g.name
			JOIN `tabLMS Quiz Submission` s ON s.quiz=p.quiz
			WHERE s.member=%s AND g.kind NOT IN ('conflict','review') ORDER BY g.title""",
			(member,),
			as_dict=True,
		)
	return frappe.get_all(
		"LMS Test Group",
		filters={"kind": ("not in", ["conflict", "review"])},
		fields=["name", "title"],
		order_by="title",
	)


@frappe.whitelist()
def roster(search: str = "", group: str = "", offset: int = 0):
	homework_api._require_homework_teacher()
	users = frappe.db.sql(
		"""SELECT u.name, u.first_name, u.user_image FROM `tabUser` u
		WHERE u.enabled=1 AND u.name NOT IN ('Guest','Administrator',%(user)s)
		AND EXISTS (SELECT 1 FROM `tabHas Role` h WHERE h.parenttype='User' AND h.parent=u.name AND h.role='LMS Student')
		AND (u.full_name LIKE %(term)s OR u.first_name LIKE %(term)s)
		AND (%(grp)s='' OR EXISTS (SELECT 1 FROM `tabLMS Quiz Submission` s
			JOIN `tabLMS Test Placement` p ON p.quiz=s.quiz
			WHERE s.member=u.name AND p.test_group=%(grp)s))
		ORDER BY u.first_name,u.name LIMIT 51 OFFSET %(offset)s""",
		{
			"term": "%" + search.strip()[:100] + "%",
			"grp": group,
			"offset": max(0, offset),
			"user": frappe.session.user,
		},
		as_dict=True,
	)
	members = [u.name for u in users[:50]]
	counts = _homework_counts(members)
	latest = _latest_by_student(members, group)
	for user in users[:50]:
		user.homework = counts.get(user.name, {})
		user.latest = latest.get(user.name)
		if user.latest:
			user.latest.pop("cells")
	return {"groups": _groups(), "students": users[:50], "more": len(users) > 50}


@frappe.whitelist()
def progress(member: str = "", group: str = "", oldest: int = 0, offset: int = 0):
	from lms.lms.study_insights import describe

	student = _student(member)
	groups = _groups(student)
	if group and group not in {g.name for g in groups}:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	records = _attempts(student, group, bool(oldest), limit=51, offset=max(0, offset))
	if member and student != frappe.session.user:
		from lms.lms.doctype.lms_quiz.lms_quiz import _can_review_submission
		from lms.lms.permissions import homework_reviewer

		rights = {quiz: _can_review_submission(quiz) for quiz in {a.quiz for a in records}}
		for attempt in records:
			attempt.can_review = rights[attempt.quiz] or homework_reviewer(attempt.name)
	data = {"attempts": records[:50], "more": len(records) > 50}
	if not offset:
		latest = _attempts(student, group, limit=5) if oldest else records[:5]
		data.update(
			groups=groups,
			student=frappe.db.get_value("User", student, ["first_name", "user_image"], as_dict=True),
			homework=_homework_counts([student]).get(student, {}),
			summary=describe(student, group, latest),
		)
	return data


@frappe.whitelist()
def homework_history(member: str = "", offset: int = 0):
	student = _student(member)
	return frappe.get_all(
		HOMEWORK,
		filters={"student": student, "cancelled": 0},
		fields=["name", "teacher", "title", "status", "first_opened_at", "due_at", "needs_revision"],
		order_by="assigned_at desc, name desc",
		limit_page_length=50,
		start=max(0, offset),
	)


@frappe.whitelist()
def sessions(member: str = ""):
	student = _student(member)
	return frappe.get_all(
		"LMS Study Session",
		filters={"student": student},
		fields=["name", "title", "lesson_date", "starts_at", "weekdays", "teacher"],
		order_by="lesson_date asc, starts_at asc",
	)


@frappe.whitelist(methods=["POST"])
def save_session(member: str, title: str, lesson_date: str, starts_at: str, weekdays: list, name: str = ""):
	homework_api._require_homework_teacher()
	homework_service.validate_assignment_student(member)
	if (
		not title.strip()
		or len(title) > 70
		or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", starts_at)
		or not re.fullmatch(r"\d{4}-\d\d-\d\d", lesson_date)
		or not all(type(d) is int and 0 <= d <= 6 for d in weekdays)
	):
		frappe.throw(_("Invalid lesson details."))
	try:
		date.fromisoformat(lesson_date)
	except ValueError:
		frappe.throw(_("Invalid date"))
	doc = _owned_session(name, member) if name else frappe.new_doc("LMS Study Session")
	doc.update(
		{
			"student": member,
			"teacher": frappe.session.user,
			"title": title.strip(),
			"lesson_date": lesson_date,
			"starts_at": starts_at + ":00",
			"weekdays": ",".join(map(str, sorted(set(weekdays)))),
		}
	)
	doc.save(ignore_permissions=True)
	return doc.name


def _owned_session(name, member):
	doc = frappe.get_doc("LMS Study Session", name)
	if doc.student != member or doc.teacher != frappe.session.user:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return doc


@frappe.whitelist(methods=["POST"])
def remove_session(name: str, member: str):
	homework_api._require_homework_teacher()
	_owned_session(name, member).delete(ignore_permissions=True)
	return True
