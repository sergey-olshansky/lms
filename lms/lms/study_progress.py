"""Checked points and teacher feedback. Never return answers, keys or file URLs."""

from __future__ import annotations

import json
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
		s.creation, s.review_status, s.reviewed_by, NULL AS imported_cells, NULL AS score, NULL AS maximum
		FROM `tabLMS Quiz Submission` s LEFT JOIN `tabLMS Quiz` q ON q.name=s.quiz
		WHERE s.member=%(student)s AND EXISTS (SELECT 1 FROM `tabLMS Quiz Result` r
			WHERE r.parent=s.name AND r.parenttype='LMS Quiz Submission'
			AND (COALESCE(r.ai_status,'') NOT IN ('manual','pending') AND (r.graded=1 OR (COALESCE(r.ai_status,'')='' AND r.question_type IN ('Choices','User Input')))))"""
		+ group_where
		+ """
		UNION ALL
		SELECT i.name,NULL,i.title,CAST(i.taken_on AS DATETIME),NULL,NULL,i.cells,i.score,i.maximum
		FROM `tabLMS Study Result` i WHERE i.member=%(student)s AND (%(grp)s='' OR i.test_group=%(grp)s)"""
		+ f" ORDER BY creation {order}, name {order} LIMIT %(limit)s OFFSET %(offset)s",
		values,
		as_dict=True,
	)
	return _with_marks(rows)


def _with_marks(rows):
	if not rows:
		return []
	native = []
	for row in rows:
		payload = row.pop("imported_cells", None)
		if payload is None:
			native.append(row)
			continue
		row.method = "imported"
		row.cells = [
			{**c, "method": "imported", "row": f"import:{row.name}:{c['n']}"}
			for c in json.loads(payload)
		]
		row.checked = len(row.cells)
	if not native:
		return rows
	results = defaultdict(list)
	answers = frappe.get_all(
		"LMS Quiz Result",
		filters={"parent": ("in", [r.name for r in native]), "parenttype": SUBMISSION},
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
	positions = missing_positions(native, answers)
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
	for row in native:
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
			WHERE g.kind NOT IN ('conflict','review') AND (
				EXISTS (SELECT 1 FROM `tabLMS Test Placement` p JOIN `tabLMS Quiz Submission` s ON s.quiz=p.quiz
					WHERE p.test_group=g.name AND s.member=%s)
				OR EXISTS (SELECT 1 FROM `tabLMS Study Result` i WHERE i.member=%s AND i.test_group=g.name)
			) ORDER BY g.title""",
			(member, member),
			as_dict=True,
		)
	return frappe.get_all(
		"LMS Test Group",
		filters={"kind": ("not in", ["conflict", "review"])},
		fields=["name", "title"],
		order_by="title",
	)


# Only final, fully marked submissions enter the five-test window. Activity
# includes submitted work awaiting a teacher. Rank before search and pagination.
_ELIGIBLE = """
			SELECT u.name,u.first_name,u.full_name,u.user_image FROM `tabUser` u
			WHERE u.enabled=1 {scope} AND u.name NOT IN ('Guest','Administrator')
			AND EXISTS (SELECT 1 FROM `tabHas Role` h WHERE h.parenttype='User'
				AND h.parent=u.name AND h.role='LMS Student')
			AND NOT EXISTS (SELECT 1 FROM `tabHas Role` h WHERE h.parenttype='User'
				AND h.parent=u.name AND h.role IN %(staff)s)
		"""

_SCORES = "WITH eligible AS (" + _ELIGIBLE + """), imported AS (
			SELECT i.name,i.member,CAST(i.taken_on AS DATETIME) AS creation,i.correct,i.checked
			FROM `tabLMS Study Result` i JOIN eligible e ON e.name=i.member
			WHERE %(grp)s='' OR i.test_group=%(grp)s
		), submissions AS (
			SELECT s.name,s.member,s.creation,s.review_status FROM `tabLMS Quiz Submission` s
			JOIN eligible e ON e.name=s.member
			WHERE %(grp)s='' OR EXISTS (SELECT 1 FROM `tabLMS Test Placement` p
				WHERE p.quiz=s.quiz AND p.test_group=%(grp)s)
		), scored AS (
			SELECT s.member,s.name,s.creation,0 AS is_import,
				SUM(CASE WHEN r.marks_out_of>0 AND r.marks=r.marks_out_of THEN 1 ELSE 0 END) AS correct,
				SUM(CASE WHEN r.marks_out_of>0 THEN 1 ELSE 0 END) AS checked
			FROM submissions s JOIN `tabLMS Quiz Result` r
				ON r.parent=s.name AND r.parenttype='LMS Quiz Submission'
			WHERE COALESCE(s.review_status,'') <> 'pending_review'
			GROUP BY s.member,s.name,s.creation
			HAVING SUM(r.marks_out_of)>0 AND MIN(CASE WHEN
				COALESCE(r.ai_status,'') NOT IN ('manual','pending') AND
				(r.graded=1 OR (COALESCE(r.ai_status,'')='' AND r.question_type IN ('Choices','User Input')))
				THEN 1 ELSE 0 END)=1
			UNION ALL
			SELECT member,name,creation,1,correct,checked FROM imported WHERE checked>0
		), recent AS (
			SELECT member,name,correct,checked,is_import,ROW_NUMBER() OVER (PARTITION BY member ORDER BY creation DESC,name DESC) AS seq
			FROM scored
		)"""

_STANDINGS = _SCORES.format(scope="") + """, activity AS (
			SELECT member,MAX(creation) >= %(cutoff)s AS active,
				MAX(creation) >= %(week)s AS competing
			FROM (SELECT member,creation FROM submissions
				UNION ALL SELECT member,creation FROM imported) all_activity GROUP BY member
		), totals AS (
			SELECT member,SUM(correct) AS correct,SUM(checked) AS checked,
				100.00000000*SUM(correct)/NULLIF(SUM(checked),0) AS ratio,COUNT(*) AS test_count
			FROM recent WHERE seq<=5 GROUP BY member
		), standings AS (
			SELECT a.*,ROUND(a.ratio,1) AS rating,t.active,
				CASE WHEN t.competing THEN RANK() OVER (PARTITION BY t.competing ORDER BY a.ratio DESC) END AS placement
			FROM totals a JOIN activity t ON t.member=a.member
		)
		"""


def _params(group):
	now = frappe.utils.now_datetime()
	return {
		"grp": group,
		"staff": tuple(STAFF),
		"cutoff": frappe.utils.add_months(now, -1),
		"week": frappe.utils.add_days(now, -7),
	}


def _stars(place):
	return {1: 3, 2: 2, 3: 1}.get(place, 0)


def _rated_attempts(members, group):
	by_member = defaultdict(list)
	if not members:
		return by_member
	rows = frappe.db.sql(
		_SCORES.format(scope="AND u.name IN %(members)s")
		+ """ SELECT r.member,r.name,s.quiz,COALESCE(s.creation,CAST(i.taken_on AS DATETIME)) AS creation,
				COALESCE(s.quiz_title,s.quiz,i.title) AS title,i.cells AS imported_cells,i.score,i.maximum
			FROM recent r LEFT JOIN `tabLMS Quiz Submission` s ON r.is_import=0 AND s.name=r.name
			LEFT JOIN `tabLMS Study Result` i ON r.is_import=1 AND i.name=r.name
			WHERE r.seq<=3 ORDER BY r.member,r.seq""",
		{**_params(group), "members": tuple(members)},
		as_dict=True,
	)
	for row in _with_marks(rows):
		by_member[row.member].append(row)
	return by_member


@frappe.whitelist()
def roster(search: str = "", group: str = "", offset: int = 0, inactive: int = 0):
	from lms.lms.study_insights import summaries

	homework_api._require_homework_teacher()
	users = frappe.db.sql(
		_STANDINGS + """SELECT e.name,e.first_name,e.user_image,a.rating,a.placement,a.correct,a.checked,
			COALESCE(a.test_count,0) AS test_count
		FROM eligible e LEFT JOIN standings a ON a.member=e.name
		LEFT JOIN activity t ON t.member=e.name
		WHERE (e.full_name LIKE %(term)s OR e.first_name LIKE %(term)s)
		AND (%(grp)s='' OR t.member IS NOT NULL)
		AND COALESCE(t.active,0)=%(active)s
		ORDER BY (a.placement IS NULL),a.ratio DESC,e.first_name,e.name LIMIT 51 OFFSET %(offset)s""",
		{
			**_params(group),
			"term": "%" + search.strip()[:100] + "%",
			"offset": max(0, offset),
			"active": 0 if cint(inactive) else 1,
		},
		as_dict=True,
	)
	members = [u.name for u in users[:50]]
	analysis = summaries(group, _rated_attempts(members, group))
	for user in users[:50]:
		user.stars = _stars(user.pop("placement"))
		user.summary = analysis.get(user.name)
	return {"groups": _groups(), "students": users[:50], "more": len(users) > 50}


@frappe.whitelist()
def progress(member: str = "", group: str = "", oldest: int = 0, offset: int = 0):
	from lms.lms.study_insights import summaries

	student = _student(member)
	groups = _groups(student)
	if group and group not in {g.name for g in groups}:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	records = _attempts(student, group, bool(oldest), limit=51, offset=max(0, offset))
	if member and student != frappe.session.user:
		from lms.lms.doctype.lms_quiz.lms_quiz import _can_review_submission
		from lms.lms.permissions import homework_reviewer

		rights = {quiz: _can_review_submission(quiz) for quiz in {a.quiz for a in records if a.quiz}}
		for attempt in records:
			attempt.can_review = bool(attempt.quiz) and (rights[attempt.quiz] or homework_reviewer(attempt.name))
	data = {"attempts": records[:50], "more": len(records) > 50}
	if not offset:
		rank = frappe.db.sql(
			_STANDINGS + "SELECT placement FROM standings WHERE member=%(member)s",
			{**_params(group), "member": student},
		)
		place = rank[0][0] if rank else None
		latest = _rated_attempts([student], group)
		data.update(
			groups=groups,
			student=frappe.db.get_value("User", student, ["first_name", "user_image"], as_dict=True),
			homework=_homework_counts([student]).get(student, {}),
			summary=summaries(group, latest, details=True).get(student),
			stars=_stars(place),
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
