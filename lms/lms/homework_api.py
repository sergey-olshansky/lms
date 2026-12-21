# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Whitelisted homework API (task #35 spec, section 9.4).

Semantic operation names; every entry re-checks authority server-side. Students
only ever read their own board and fire their own events; a ``status``, ``pass``
verdict or ``member`` from the payload is never trusted.
"""

from __future__ import annotations

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from lms.lms import homework_materials, homework_service, homework_sources
from lms.lms.homework_service import (
	STATUS_DONE,
	STATUS_IN_PROGRESS,
	STATUS_REVIEW,
	STATUS_TO_DO,
	compute_due_at,
	source_alive,
)
from lms.lms.schedule_utils import datetime_to_iso
from lms.lms.utils import get_membership

BOARD_PAGE_SIZE = 10
BOARD_STATUSES = [STATUS_TO_DO, STATUS_IN_PROGRESS, STATUS_REVIEW, STATUS_DONE]


def _homework_group_table_exists() -> bool:
	"""Groups are optional; some restored databases predate their DocType."""
	return frappe.db.table_exists("LMS Homework Group")


# --- Library groups (spec 3.2) --------------------------------------------------


@frappe.whitelist()
def list_homework_groups() -> list[dict]:
	"""The session teacher's groups as a two-level tree, for filters and forms."""
	# A production database clone can predate this optional DocType. Keep the
	# homework library and creation flow usable until the post-clone migration
	# syncs it; an absent group table means there simply are no groups yet.
	if not _homework_group_table_exists():
		return []
	owner_scope = {"owner": frappe.session.user}
	if _is_privileged():
		owner_scope = {}
	rows = frappe.get_all(
		"LMS Homework Group",
		filters=owner_scope,
		fields=["name", "title", "parent_group"],
		order_by="title",
	)
	by_name = {row.name: row for row in rows}
	for row in rows:
		row["path"] = _group_path(row, by_name)
	return rows


def _group_path(row: dict, by_name: dict) -> str:
	parts = [row.title]
	parent = row.parent_group
	while parent and parent in by_name:
		parts.insert(0, by_name[parent].title)
		parent = by_name[parent].parent_group
	return " / ".join(parts)


@frappe.whitelist()
def save_homework_group(name: str | None = None, title: str = "", parent_group: str | None = None) -> dict:
	"""Create or rename/move a group. Depth, cycles and ownership are enforced by
	the doctype's validate (A02, A03)."""
	if name:
		doc = frappe.get_doc("LMS Homework Group", name)
	else:
		doc = frappe.new_doc("LMS Homework Group")
	doc.title = title
	doc.parent_group = parent_group or None
	doc.save()
	return {"name": doc.name, "title": doc.title, "parent_group": doc.parent_group}


@frappe.whitelist()
def delete_homework_group(name: str) -> dict:
	frappe.delete_doc("LMS Homework Group", name)
	return {"deleted": True}


@frappe.whitelist(methods=["POST"])
def move_homework_templates(names: list[str], group: str | None = None) -> dict:
	"""Validate the entire selection before moving it. Issued copies stay untouched."""
	if not names or not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
		frappe.throw(_("Select homework templates."))
	if group:
		frappe.get_doc("LMS Homework Group", group, for_update=True).check_permission("read")
	templates = []
	for name in sorted(set(names)):
		doc = frappe.get_doc("LMS Homework", name, for_update=True)
		doc.check_permission("write")
		if doc.owner != frappe.session.user and not _is_privileged():
			frappe.throw(_("Not permitted"), frappe.PermissionError)
		doc.group = group or None
		doc.validate_group()
		templates.append(doc)
	for doc in templates:
		doc.db_set("group", doc.group)
	return {"moved": len(templates)}


# --- Library of compilations (spec 3.1, 3.3, 8.1) -------------------------------


@frappe.whitelist()
def get_homework_library(
	search: str = "",
	group: str | None = None,
	archived: bool = False,
	limit: int = 25,
	offset: int = 0,
) -> dict:
	"""The teacher's own table: search, group filter, pagination; server-side
	scoped to the owner (A01). Moderators see everything, as their role grants."""
	filters: dict = {"archived": 1 if archived else 0}
	if _is_teacher_scoped():
		filters["owner"] = frappe.session.user
	if search:
		filters["title"] = ("like", f"%{search}%")
	if group:
		filters["group"] = group

	total = frappe.db.count("LMS Homework", filters)
	rows = frappe.get_all(
		"LMS Homework",
		filters=filters,
		fields=["name", "title", "days", "group", "archived", "modified", "owner", "require_solution"],
		order_by="modified desc",
		limit_page_length=limit,
		limit_start=offset,
	)
	_compose_library_counts(rows)
	_group_titles(rows)
	return {"rows": rows, "total": total}


def _group_titles(rows: list) -> None:
	"""Fill ``group_title`` as the readable "Group / Subgroup" path, in two queries."""
	group_names = {row.group for row in rows if row.group}
	if not group_names:
		for row in rows:
			row["group_title"] = ""
		return
	if not _homework_group_table_exists():
		for row in rows:
			row["group_title"] = ""
		return
	groups = {
		row.name: row
		for row in frappe.get_all(
			"LMS Homework Group",
			filters={"name": ("in", list(group_names))},
			fields=["name", "title", "parent_group"],
		)
	}
	parent_names = {row.parent_group for row in groups.values() if row.parent_group}
	parents = (
		{
			row.name: row.title
			for row in frappe.get_all(
				"LMS Homework Group", filters={"name": ("in", list(parent_names))}, fields=["name", "title"]
			)
		}
		if parent_names
		else {}
	)
	for row in rows:
		group = groups.get(row.group)
		if not group:
			row["group_title"] = ""
			continue
		if group.parent_group and group.parent_group in parents:
			row["group_title"] = f"{parents[group.parent_group]} / {group.title}"
		else:
			row["group_title"] = group.title


def _compose_library_counts(rows: list) -> None:
	"""Materialize the «N lessons · M quizzes» column for one page, batched (R20):
	four queries per page, never one per row. Embedded quizzes are counted through
	the placement index, not per-lesson HTML; standalone assignments count as
	materials too (R10)."""
	template_names = [row.name for row in rows]
	if not template_names:
		return

	lessons_by_template: dict[str, set] = {}
	decks_by_template: dict[str, set] = {}
	quizzes_by_template: dict[str, set] = {}
	assignments_by_template: dict[str, set] = {}
	folders_by_template: dict[str, set] = {}
	lesson_names: set = set()
	for row in frappe.get_all(
		"LMS Homework Source",
		filters={"parent": ("in", template_names), "parenttype": "LMS Homework"},
		fields=["parent", "source_type", "lesson", "quiz", "flashcards", "assignment", "folder"],
	):
		if row.source_type == "Lesson" and row.lesson:
			lessons_by_template.setdefault(row.parent, set()).add(row.lesson)
			lesson_names.add(row.lesson)
		elif row.source_type == "Flashcards" and row.flashcards:
			decks_by_template.setdefault(row.parent, set()).add(row.flashcards)
		elif row.source_type == "Quiz" and row.quiz:
			quizzes_by_template.setdefault(row.parent, set()).add(row.quiz)
		elif row.source_type == "Assignment" and row.assignment:
			assignments_by_template.setdefault(row.parent, set()).add(row.assignment)
		elif row.source_type == "Folder" and row.folder:
			folders_by_template.setdefault(row.parent, set()).add(row.folder)

	embedded_by_lesson: dict[str, set] = {}
	if lesson_names:
		for placement in frappe.get_all(
			"LMS Lesson Assessment",
			filters={
				"parent": ("in", list(lesson_names)),
				"parenttype": "Course Lesson",
				"assessment_type": "LMS Quiz",
				"instructor_only": 0,
			},
			fields=["parent", "assessment_name"],
		):
			embedded_by_lesson.setdefault(placement.parent, set()).add(placement.assessment_name)

	issued_templates = set(
		frappe.get_all(
			"LMS Homework Assignment",
			filters={"homework": ("in", template_names)},
			pluck="homework",
		)
	)

	for row in rows:
		lessons = lessons_by_template.get(row.name, set())
		quizzes = quizzes_by_template.get(row.name, set())
		assignments = assignments_by_template.get(row.name, set())
		folders = folders_by_template.get(row.name, set())
		embedded = set().union(*(embedded_by_lesson.get(lesson, set()) for lesson in lessons))
		row["lessons_count"] = len(lessons)
		row["flashcards_count"] = len(decks_by_template.get(row.name, set()))
		row["quizzes_count"] = len(quizzes | embedded)
		row["assignments_count"] = len(assignments)
		row["folders_count"] = len(folders)
		has_items = bool(lessons or quizzes or assignments or folders or row["flashcards_count"])
		row["require_solution"] = bool(row.require_solution and not has_items)
		row["has_materials"] = has_items or row.require_solution
		row["has_assignments"] = row.name in issued_templates


def _require_homework_access(name: str):
	"""The library door every template operation shares (R03): the owner or
	privileged staff. ``frappe.get_doc`` reads without a permission check, so a
	whitelisted endpoint naming another teacher's -- or a student's -- homework
	must be refused here, not by a hidden button."""
	doc = frappe.get_doc("LMS Homework", name)
	if doc.owner != frappe.session.user and not _is_privileged():
		frappe.throw(_("You can only work with your own homework."), frappe.PermissionError)
	return doc


@frappe.whitelist()
def get_homework(name: str) -> dict:
	"""One compilation with its items, for the edit form. Each item carries its
	own working link (R18), so the teacher can view a source before issuing.
	F01: ``counts`` is the CANONICAL composition summary -- lessons, quizzes
	(the standalone picks PLUS the quizzes embedded in the chosen lessons) and
	written assignments -- computed exactly the way the library counts and the
	issue snapshot expand it, so every surface (library, form, assign dialog,
	precheck, PDF) shows one and the same number."""
	doc = _require_homework_access(name)
	items = [
		{
			"source_type": row.source_type,
			"name": row.lesson or row.quiz or row.assignment or row.folder or row.flashcards,
			"answer_mode": row.answer_mode,
			"course": row.course,
			"label": row.label,
			"path": row.path,
		}
		for row in doc.items
	]
	numbers = _lesson_route_lookup(
		{item["name"] for item in items if item["source_type"] == "Lesson"}
	)
	for item in items:
		placement = numbers.get(item["name"]) if item["source_type"] == "Lesson" else None
		if placement:
			item["route"] = {
				"type": "lesson",
				"course": placement["course"],
				"number": placement["number"],
			}
		elif item["source_type"] == "Flashcards":
			item["route"] = {"type": "flashcards", "deck": item["name"]}
		elif item["source_type"] == "Quiz":
			item["route"] = {"type": "quiz", "quiz": item["name"], "course": item["course"]}
		elif item["source_type"] == "Assignment":
			item["route"] = {"type": "assignment", "assignment": item["name"], "course": item["course"]}
		elif item["source_type"] == "Folder":
			item["route"] = {"type": "folder", "folder": item["name"], "course": item["course"]}
	return {
		"name": doc.name,
		"title": doc.title,
		"days": doc.days,
		"site_today": now_datetime().date().isoformat(),
		"max_days": homework_service.MAX_HOMEWORK_DAYS,
		"group": doc.group if _homework_group_table_exists() else None,
		"archived": doc.archived,
		"require_solution": bool(doc.require_solution and not items),
		"items": items,
		"counts": _canonical_counts(doc.items),
		"materials": homework_materials.material_rows_public(doc.materials or []),
		"materials_budget": (
			lambda state: {
				"used": state["used"],
				"quota": state["quota"],
				"remaining": state["remaining"],
			}
		)(homework_materials._template_budget_state(doc.name)),
	}


def _canonical_counts(items) -> dict:
	"""F01: the one composition summary every surface shows. Embedded quizzes
	count through the placement index exactly like the issue expansion; the
	same quiz embedded twice in one lesson is one quiz (spec 3.4), and a quiz
	embedded in a chosen lesson that is ALSO picked standalone stays one."""
	lessons = {row.lesson for row in items if row.source_type == "Lesson" and row.lesson}
	quizzes = {row.quiz for row in items if row.source_type == "Quiz" and row.quiz}
	assignments = {
		row.assignment for row in items if row.source_type == "Assignment" and row.assignment
	}
	folders = {row.folder for row in items if row.source_type == "Folder" and row.folder}
	embedded: set = set()
	if lessons:
		for placement in frappe.get_all(
			"LMS Lesson Assessment",
			filters={
				"parent": ("in", list(lessons)),
				"parenttype": "Course Lesson",
				"assessment_type": "LMS Quiz",
				"instructor_only": 0,
			},
			pluck="assessment_name",
		):
			if placement:
				embedded.add(placement)
	return {
		"lessons": len(lessons),
		"quizzes": len(quizzes | embedded),
		"flashcards": len({row.flashcards for row in items if row.source_type == "Flashcards"}),
		"assignments": len(assignments),
		"folders": len(folders),
	}


@frappe.whitelist()
def save_homework(
	name: str | None = None,
	title: str = "",
	days: int = 7,
	details: str | None = None,
	group: str | None = None,
	items: list | None = None,
	require_solution: bool = False,
) -> dict:
	"""Create or update a compilation. Re-saving updates in place -- no duplicates
	(A04, A05). ``days`` is checked raw here: Frappe would silently truncate a
	fraction before the controller's validate ever sees it. The composition is
	canonicalized from the database (R04): client-sent courses, titles and paths
	are never trusted, and unknown or unreachable sources are refused.

	E05: ``details`` carries rich text, stored SANITIZED; its embedded images
	are bound as managed Detail Image rows. Standalone file tasks use explicit submission."""
	from lms.lms import homework_materials

	days = homework_service.validate_days_raw(days)
	if group and not _homework_group_table_exists():
		# A restored production clone can lack this optional DocType. Ignore stale
		# group IDs from an older client so save/assign still works.
		group = None

	normalized = homework_sources.canonicalize_selection(items or [])
	require_solution = require_solution and not normalized
	sanitized_details = homework_materials.sanitize_details(details)

	if name:
		doc = _require_homework_access(name)
		# E05 / round 8: the ENTIRE template write runs under the per-template
		# budget lock, and the COMMIT happens inside it. A parallel save that
		# released the lock before committing left the next saver reading a
		# stale child list (its sync then REPLACED the peer's image rows) and
		# a budget sum that missed the peer's uncommitted bytes -- both saves
		# passed together. Holding the lock through the commit serializes the
		# writers completely: the second one reloads fresh, sees the first
		# one's committed rows, and the budget verdict refuses it.
		with frappe.db.advisory_lock(f"homework_material_budget:{name}"):
			if not frappe.flags.in_test:
				# The waiting saver's transaction still holds its PRE-lock
				# snapshot (REPEATABLE READ): a reload inside it cannot see the
				# peer's committed rows, and its optimistic-timestamp UPDATE
				# then dies with QueryDeadlockError. End the stale snapshot
				# first -- at this point this request has written nothing yet.
				frappe.db.rollback()
			doc = frappe.get_doc("LMS Homework", name)
			# get_doc serves the request cache: reload() makes the instance
			# carry the peer's committed children too.
			doc.reload()
			doc.title = title
			doc.days = days
			doc.details = sanitized_details
			doc.group = group or None
			doc.require_solution = 1 if require_solution else 0
			doc.set("items", [])
			for item in normalized:
				doc.append(
					"items",
					{
						"source_type": item["source_type"],
						"lesson": item["lesson"],
						"quiz": item["quiz"],
						"flashcards": item.get("flashcards"),
						"answer_mode": item.get("answer_mode"),
						"assignment": item["assignment"],
						"folder": item.get("folder"),
						"course": item["course"],
						"label": item["label"],
						"path": item["path"],
					},
				)
			doc.save()
			homework_materials.sync_detail_images(doc, doc.details)
			homework_materials.assert_template_budget(doc.name)
			if not frappe.flags.in_test:
				frappe.db.commit()
	else:
		doc = frappe.new_doc("LMS Homework")
		doc.title = title
		doc.days = days
		doc.details = sanitized_details
		doc.group = group or None
		doc.require_solution = 1 if require_solution else 0
		doc.set("items", [])
		for item in normalized:
			doc.append(
				"items",
				{
					"source_type": item["source_type"],
					"lesson": item["lesson"],
					"quiz": item["quiz"],
					"flashcards": item.get("flashcards"),
					"answer_mode": item.get("answer_mode"),
					"assignment": item["assignment"],
					"folder": item.get("folder"),
					"course": item["course"],
					"label": item["label"],
					"path": item["path"],
				},
			)
		doc.save()
		# A brand-new template owns its budget alone, but the image binding
		# still rides the lock so a first issue racing the first material
		# add sees one consistent set.
		with frappe.db.advisory_lock(f"homework_material_budget:{doc.name}"):
			homework_materials.sync_detail_images(doc, doc.details)
			homework_materials.assert_template_budget(doc.name)
			if not frappe.flags.in_test:
				frappe.db.commit()
	return {"name": doc.name}


@frappe.whitelist()
def copy_homework(name: str) -> dict:
	"""A fresh template with new ids, same sources, no assignments inherited (8.1).
	Materials are NOT copied: the copy starts with an empty set under its own
	budget (E05) -- a File bound to the source template's rows stays there."""
	source = _require_homework_access(name)
	doc = frappe.new_doc("LMS Homework")
	doc.title = f"{source.title} ({_('copy')})"
	doc.days = source.days
	doc.details = source.details
	doc.group = source.group
	doc.require_solution = source.require_solution
	for row in source.items:
		doc.append(
			"items",
			{
				"source_type": row.source_type,
				"lesson": row.lesson,
				"quiz": row.quiz,
				"flashcards": row.flashcards,
				"answer_mode": row.answer_mode,
				"assignment": row.assignment,
				"folder": row.folder,
				"course": row.course,
				"label": row.label,
				"path": row.path,
			},
		)
	doc.save()
	return {"name": doc.name}


@frappe.whitelist()
def archive_homework(name: str, archived: bool = True) -> dict:
	"""Archiving hides a compilation from the list and blocks new assignments but
	never closes or cancels issued ones (spec 8.1)."""
	doc = _require_homework_access(name)
	doc.archived = 1 if archived else 0
	doc.save()
	return {"name": doc.name, "archived": bool(doc.archived)}


@frappe.whitelist()
def delete_homework(name: str) -> dict:
	"""Only a never-issued compilation can be deleted; the doctype refuses a
	deleted-in-flight history (spec 8.1)."""
	_require_homework_access(name)
	frappe.delete_doc("LMS Homework", name)
	return {"deleted": True}


# --- Source tree (spec 3.4) -----------------------------------------------------


@frappe.whitelist()
def get_homework_courses() -> list[dict]:
	"""Courses the teacher may pick materials from. Closed courses of other
	teachers never appear (A09, A10 side of the picker)."""
	return homework_sources.get_assignable_courses()


@frappe.whitelist()
def get_homework_course_tree(course: str) -> dict:
	tree = homework_sources.get_course_source_tree(course)
	# B11: every leaf carries its working link right in the tree, so the picker
	# hands the form a preview target for freshly chosen materials -- before any
	# save/reload round-trip. Numbers follow the outline's own multi-segment
	# rules (task #28), the same resolver the board and the detail page use.
	numbers = _lesson_numbers_by_course({course}).get(course, {})
	_stamp_tree_routes(tree.get("nodes") or [], course, numbers)
	return tree


def _stamp_tree_routes(nodes: list, course: str, numbers: dict) -> None:
	for node in nodes:
		node_type = node.get("type")
		if node_type == "lesson":
			number = numbers.get(node.get("name"))
			if number:
				node["route"] = {"type": "lesson", "course": course, "number": number}
		elif node_type == "quiz":
			node["route"] = {"type": "quiz", "quiz": node.get("name"), "course": course}
		elif node_type == "assignment":
			node["route"] = {"type": "assignment", "assignment": node.get("name"), "course": course}
		elif node_type == "folder":
			node["route"] = {"type": "folder", "folder": node.get("name"), "course": course}
		_stamp_tree_routes(node.get("children") or [], course, numbers)


@frappe.whitelist()
def get_homework_students(search: str = "") -> list[dict]:
	"""Students this teacher may assign to: members enrolled in courses the teacher
	instructs PLUS the students the teacher has already issued homework to (E04.11
	-- issuing a draft fragment must not require enrolling the student into the
	source course first; an existing assignment IS a "my student" relation). No
	global user list: another teacher's students stay invisible."""
	_require_homework_teacher()
	courses = homework_sources.get_assignable_courses()
	names = [course["name"] for course in courses]
	filters: list = []
	if names:
		filters.append(
			frappe.get_all(
				"LMS Enrollment",
				filters={"course": ("in", names)},
				fields=["member as name", "member_name as full_name"],
			)
		)
	issued = frappe.get_all(
		"LMS Homework Assignment",
		filters={"teacher": frappe.session.user},
		pluck="student",
	)
	if issued:
		# pluck="name" yields plain strings -- the names ARE the values.
		full_names = {
			name: frappe.utils.get_fullname(name)
			for name in frappe.get_all(
				"User", filters={"name": ("in", list(set(issued)))}, pluck="name"
			)
		}
		filters.append(
			[frappe._dict({"name": name, "full_name": full_names.get(name, name)}) for name in issued]
		)
	seen = set()
	students = []
	for rows in filters:
		for row in rows:
			if row.name in seen:
				continue
			seen.add(row.name)
			students.append(row)
	if search:
		needle = search.lower()
		students = [
			row for row in students if needle in (row.full_name or "").lower() or needle in row.name.lower()
		]
	students.sort(key=lambda row: (row.full_name or row.name).lower())
	return students


# --- Assignment flow (spec 4) ---------------------------------------------------


@frappe.whitelist()
def find_homework_student(email: str) -> dict:
	"""Resolve one known email for issuing homework; never expose a global roster.

	The first assignment establishes the existing teacher/student relation used
	by get_homework_students. This lookup creates neither accounts nor access.
	"""
	_require_homework_teacher()
	address = str(email or "").strip().lower()
	return homework_service.validate_assignment_student(address)


def _require_homework_teacher() -> None:
	if not _is_privileged() and not {"Course Creator", "Batch Evaluator"}.intersection(frappe.get_roles()):
		frappe.throw(_("Only teachers can select students for homework."), frappe.PermissionError)


@frappe.whitelist()
def precheck_assignment(homework: str, student: str, days: int | None = None) -> dict:
	"""Everything the confirm dialog needs before issuing: blocking reasons with
	course-access pointers, the computed deadline, and an already-active card."""
	doc = frappe.get_doc("LMS Homework", homework)
	if doc.owner != frappe.session.user and not _is_privileged():
		frappe.throw(_("You can only assign your own homework."), frappe.PermissionError)

	homework_service.validate_assignment_student(student)
	check_days = homework_service.validate_days_raw(days if days is not None else doc.days)
	reasons = (
		homework_sources.validate_sources_for_student(doc.items, student)
		if doc.items or doc.require_solution
		else [_("This homework has no materials.")]
	)
	# E04: which courses the student reaches ONLY through this issue's narrow
	# grant -- surfaced so the dialog can say the fragments open on issue
	# instead of implying a missing enrollment blocks anything.
	narrow_courses = (
		homework_sources.narrow_access_courses(doc.items, student) if doc.items else []
	)
	# Courses the student cannot reach AT ALL remain actionable: the dialog
	# links to the app's own enrollment management for them.
	missing_courses = [
		course
		for course in {item.course for item in (doc.items or []) if item.course}
		if not get_membership(course, student) and course not in narrow_courses
	]
	active = frappe.db.get_value(
		"LMS Homework Assignment", {"homework": homework, "student": student, "cancelled": 0}
	)
	return {
		"ok": not reasons and not doc.archived,
		"reasons": reasons,
		"missing_courses": missing_courses,
		"narrow_courses": narrow_courses,
		"archived": bool(doc.archived),
		"due_at": datetime_to_iso(compute_due_at(now_datetime(), check_days)),
		"days": check_days,
		"already_active": active,
	}


@frappe.whitelist()
def assign_homework(
	homework: str,
	student: str,
	days: int | None = None,
	idempotency_key: str | None = None,
	force: bool = False,
	manual_submission: bool = True,
) -> dict:
	"""Idempotent issuing (A11). ``force`` is the confirmed deliberate re-issue and
	must come with a fresh key. Older clients may still send manual_submission.
	Submission is always manual."""
	return homework_service.create_assignment(
		homework_name=homework,
		student=student,
		days=days,
		idempotency_key=idempotency_key,
		force=force,
	)


# --- Board and detail (spec 5) --------------------------------------------------


def _week_summary(student, start):
	"""Use the site's clock and all deadlines, independent of filters or column paging."""
	end = start + timedelta(days=7)
	rows = frappe.get_all(
		"LMS Homework Assignment",
		filters=[
			["student", "=", student],
			["cancelled", "=", 0],
			["due_at", ">=", start],
			["due_at", "<", end],
		],
		fields=["name", "title", "status"],
		order_by="due_at asc, name asc",
	)
	pending = [r for r in rows if r.status not in (STATUS_DONE, STATUS_REVIEW)]
	return {
		"start": start.isoformat(),
		"end": (end - timedelta(days=1)).isoformat(),
		"total": len(rows),
		"submitted": len(rows) - len(pending),
		"next": pending[0] if pending else None,
	}


@frappe.whitelist()
def get_homework_board(
	student: str | None = None,
	search: str = "",
	status: str | None = None,
	overdue: bool = False,
	course: str | None = None,
	offsets: str | None = None,
	include_cancelled: bool = False,
	week_offset: int | None = None,
) -> dict:
	"""The board of an allowed student, four columns with full counts and per-column
	paging. ``student`` from the URL is never the authority: the server decides whose
	board the session user may read (students: their own; teachers: their own
	assignments to that student via the permission conditions; staff: everything).

	Per-column paging is DEPTH-based (B08): ``offsets[status]`` is how many cards
	from the top of that column the client wants -- always from position 0. A
	load-more raises the depth by one page; a refresh re-reads the whole loaded
	depth in one request, so a tab refocus can never swap a full board for one
	stale-offset page of itself.

	``include_cancelled`` flips the board into the history of recalled assignments
	(spec 8.1): a technical flag with its own view, never a fifth column."""
	target = student or frappe.session.user
	authorize_board(target)

	filters: dict = {"student": target, "cancelled": 1 if include_cancelled else 0}
	# frappe.get_all reads without the scripted permission conditions, so a teacher's
	# view of a student's board is narrowed here, explicitly, to their own issued
	# assignments (spec 5.1: the teacher sees the board "within their own rights").
	if target != frappe.session.user and not _is_privileged():
		filters["teacher"] = frappe.session.user
	if search:
		filters["title"] = ("like", f"%{search}%")
	if status:
		filters["status"] = status
	if course:
		filters["name"] = ("in", _assignments_with_course(target, course, include_cancelled) or ["__none__"])
	# R16: overdue is an ACTIVE-work flag -- To Do / In Progress past the deadline.
	# Work submitted on time is judged late-by-review at most; Done is never
	# overdue. The filter survives the per-column construction below.
	if overdue:
		filters["due_at"] = ("<", now_datetime())
		filters["status"] = ("in", [STATUS_TO_DO, STATUS_IN_PROGRESS])

	column_offsets = frappe.parse_json(offsets) if offsets else {}
	now = now_datetime()
	columns = []
	for column_status in BOARD_STATUSES:
		if status and status != column_status:
			columns.append({"status": column_status, "count": 0, "cards": [], "has_more": False})
			continue
		column_filters = dict(filters)
		column_filters["status"] = column_status
		if overdue and column_status not in (STATUS_TO_DO, STATUS_IN_PROGRESS):
			columns.append({"status": column_status, "count": 0, "cards": [], "has_more": False})
			continue
		count = frappe.db.count("LMS Homework Assignment", column_filters)
		depth = int(column_offsets.get(column_status, 0) or 0)
		rows = frappe.get_all(
			"LMS Homework Assignment",
			filters=column_filters,
			fields=[
				"name",
				"title",
				"teacher",
				"status",
				"due_at",
				"assigned_at",
				"needs_revision",
				"last_revision_comment",
				"require_solution",
				"submitted_for_review_at",
				"reviewed_at",
				"total_requirements",
				"completed_requirements",
				"lessons_total",
				"quizzes_total",
				"quizzes_completed",
			],
			order_by=(
				"reviewed_at desc, name desc" if column_status == STATUS_DONE else "due_at asc, assigned_at asc"
			),
			limit_page_length=depth if depth > BOARD_PAGE_SIZE else BOARD_PAGE_SIZE,
			limit_start=0,
		)
		for row in rows:
			_decorate_card(row, now)
		columns.append(
			{
				"status": column_status,
				"count": count,
				"cards": rows,
				"has_more": len(rows) < count,
			}
		)
	_attach_continue_targets([row for column in columns for row in column["cards"]])
	result = {"student": target, "columns": columns}
	if week_offset is not None and target == frappe.session.user and not include_cancelled:
		offset = max(-52, min(0, cint(week_offset)))
		start = now.date() - timedelta(days=now.weekday()) + timedelta(weeks=offset)
		result["week"] = _week_summary(target, start)
	return result


def _attach_continue_targets(rows: list) -> None:
	"""The card's «Продолжить» target (spec 5.2): the first unfinished material,
	computed for a whole page of cards in batched queries, never one per row.
	Lesson targets resolve through the lesson's CURRENT placement (D07)."""
	names = [row.name for row in rows]
	if not names:
		return
	reqs = frappe.get_all(
		"LMS Homework Requirement",
		filters={"parent": ("in", names), "parenttype": "LMS Homework Assignment"},
		fields=[
			"parent",
			"requirement_type",
			"lesson",
			"quiz",
			"flashcards",
			"reference_assignment",
			"folder",
			"status",
			"course",
		],
		order_by="parent asc, idx asc",
	)
	placements = _lesson_route_lookup({row.lesson for row in reqs if row.lesson})

	_mark_solution_files(rows, reqs)
	course_names = {row.course for row in reqs if row.course}
	titles = _homework_course_titles(course_names)
	courses = {}
	for req in reqs:
		if req.course:
			courses.setdefault(req.parent, {}).setdefault(req.course, titles.get(req.course, req.course))

	targets: dict[str, dict] = {}
	for row in reqs:
		if row.status in {"Completed", "Completed Earlier", "Unavailable"}:
			continue
		if row.parent in targets:
			continue
		placement = placements.get(row.lesson) if row.lesson else None
		if row.requirement_type == "Open Lesson" and placement:
			targets[row.parent] = {
				"type": "lesson",
				"course": placement["course"],
				"number": placement["number"],
			}
		elif row.requirement_type == "Practice Flashcards" and row.flashcards:
			targets[row.parent] = {"type": "flashcards", "deck": row.flashcards}
		elif row.requirement_type == "Pass Quiz" and row.quiz:
			if placement:
				targets[row.parent] = {
					"type": "lesson",
					"course": placement["course"],
					"number": placement["number"],
				}
			else:
				targets[row.parent] = {"type": "quiz", "quiz": row.quiz, "course": row.course}
		elif row.requirement_type == "Open Assignment" and row.reference_assignment:
			targets[row.parent] = {
				"type": "assignment",
				"assignment": row.reference_assignment,
				"course": row.course,
			}
		elif row.requirement_type == "Open Folder" and row.folder:
			targets[row.parent] = {
				"type": "folder",
				"folder": row.folder,
				"course": frappe.db.get_value("Course Folder", row.folder, "course")
				or row.course,
			}
	for row in rows:
		row["continue_target"] = targets.get(row.name)
		row["course_titles"] = list(courses.get(row.name, {}).values())


def _mark_solution_files(rows: list, requirements: list) -> None:
	# Use actual child rows, since an empty folder can also have a zero total.
	with_tasks = {r.parent for r in requirements}
	for row in rows:
		row["require_solution"] = bool(row.require_solution and row.name not in with_tasks)
		row["manual_submission"] = True
	needs_files = [row.name for row in rows if row.get("require_solution")]
	with_files = (
		set(
			frappe.get_all(
				"LMS Homework Attachment", filters={"assignment": ("in", needs_files)}, pluck="assignment"
			)
		)
		if needs_files
		else set()
	)
	for row in rows:
		row["has_solution"] = row.name in with_files


def _homework_course_titles(course_names: set) -> dict:
	if not course_names:
		return {}
	return {
		row.name: row.title
		for row in frappe.get_all(
			"LMS Course", filters={"name": ("in", list(course_names))}, fields=["name", "title"]
		)
	}


def _lesson_numbers_by_course(courses: set) -> dict[str, dict[str, str]]:
	"""course -> {lesson name -> route number} with the outline's own numbering
	rules, including task #28's multi-segment numbers ("2-1-3": section path 2-1,
	third lesson) -- but through the NARROW identity queries (R20), never
	get_course_outline, which would drag every lesson's body/content along just
	to label a link."""
	from lms.lms.utils import get_outline_sections

	maps: dict[str, dict[str, str]] = {}
	for course in courses:
		roots = frappe.get_all(
			"Chapter Reference",
			filters={"parent": course},
			fields=["chapter", "idx"],
			order_by="idx",
		)
		root_names = [row.chapter for row in roots]
		section_rows = get_outline_sections(root_names) if root_names else []
		all_sections = root_names + [row.name for row in section_rows]
		lesson_rows = (
			frappe.get_all(
				"Lesson Reference",
				filters={"parent": ("in", all_sections), "parenttype": "Course Chapter"},
				fields=["parent", "idx", "lesson"],
				order_by="parent, idx",
			)
			if all_sections
			else []
		)

		lessons_by_section: dict[str, list] = {}
		sections_by_parent: dict[str, list] = {}
		for row in lesson_rows:
			if row.lesson:
				lessons_by_section.setdefault(row.parent, []).append(row)
		for row in section_rows:
			sections_by_parent.setdefault(row.chapter_name, []).append(row)

		numbers: dict[str, str] = {}

		def walk(section: str, path: str) -> None:
			lesson_position = 0
			section_position = 0
			for child in sorted(
				lessons_by_section.get(section, []),
				key=lambda row: row.idx,
			):
				lesson_position += 1
				numbers[child.lesson] = f"{path}-{lesson_position}"
			for child in sections_by_parent.get(section, []):
				section_position += 1
				walk(child.name, f"{path}-{section_position}")

		for root in roots:
			walk(root.chapter, str(root.idx))
		maps[course] = numbers
	return maps


def _lesson_route_lookup(lessons: set) -> dict[str, dict]:
	"""lesson -> its placement in the CURRENT course tree (D07).

	A moved lesson keeps a working link by its stable id: the course a lesson
	sits in TODAY is resolved through its chapter (never the snapshot's frozen
	course column, and never ``Course Lesson.course`` -- that mirror goes stale
	on a move), and the outline number is computed for that course. A deleted
	lesson, or one whose chapter no longer resolves, gets no entry: no link may
	ever land on a DIFFERENT lesson that merely inherited the ordinal."""
	from lms.lms.permissions import resolve_lesson_course

	by_course: dict[str, list[str]] = {}
	for lesson in lessons:
		if not lesson or not frappe.db.exists("Course Lesson", lesson):
			continue
		course = resolve_lesson_course(lesson)
		if course:
			by_course.setdefault(course, []).append(lesson)
	if not by_course:
		return {}
	numbers = _lesson_numbers_by_course(set(by_course))
	routes: dict[str, dict] = {}
	for course, lesson_names in by_course.items():
		for lesson in lesson_names:
			number = numbers.get(course, {}).get(lesson)
			if number:
				routes[lesson] = {"course": course, "number": number}
	return routes


def _student_cannot_open_reason(lesson: str, student: str) -> str | None:
	"""Why the assignment's student cannot open this lesson right now (D07): a
	move never widens rights, so a route into a course the student cannot read
	is published together with its reason instead of pretending to work."""
	from lms.lms.permissions import can_access_lesson

	if not student or not frappe.db.exists("User", student):
		return None
	if can_access_lesson(lesson, user=student):
		return None
	return _("This material is not available to the student right now.")


def authorize_board(target: str) -> None:
	if target == frappe.session.user:
		return
	if _is_privileged():
		return
	# A Course Creator sees a student's board only through their own assignments:
	# the permission query condition narrows every list read to student/teacher.
	teacher_side = frappe.db.exists(
		"LMS Homework Assignment", {"student": target, "teacher": frappe.session.user}
	)
	if not teacher_side:
		frappe.throw(_("You cannot view this student's homework board."), frappe.PermissionError)


def _assignments_with_course(student: str, course: str, include_cancelled: bool = False) -> list[str]:
	# get_all with pluck returns plain strings, not documents (R09).
	names = set(
		frappe.get_all(
			"LMS Homework Requirement",
			filters={"parenttype": "LMS Homework Assignment", "course": course},
			pluck="parent",
		)
	)
	if not names:
		return []
	return list(
		set(
			frappe.get_all(
				"LMS Homework Assignment",
				filters={
					"student": student,
					"cancelled": 1 if include_cancelled else 0,
					"name": ("in", list(names)),
				},
				pluck="name",
			)
		)
	)


def _decorate_card(row: dict, now) -> None:
	row["due_at_iso"] = datetime_to_iso(row.due_at)
	# R16: only unfinished active work is overdue; Review/Done are judged by the
	# submission moment instead (submitted_late), never by the review's length.
	row["overdue"] = bool(
		row.due_at and row.due_at < now and row.status in (STATUS_TO_DO, STATUS_IN_PROGRESS)
	)
	row["submitted_late"] = bool(
		row.due_at and row.submitted_for_review_at and row.submitted_for_review_at > row.due_at
	)
	row["teacher_name"] = frappe.utils.get_fullname(row.teacher)


@frappe.whitelist()
def get_homework_assignment(name: str) -> dict:
	"""The full detail: snapshot header, checklist with proofs, history, and the
	first unfinished material for «Продолжить»."""
	doc = frappe.get_doc("LMS Homework Assignment", name)
	if doc.student != frappe.session.user and doc.teacher != frappe.session.user and not _is_privileged():
		frappe.throw(_("You cannot view this homework."), frappe.PermissionError)

	now = now_datetime()
	payload = {
		"name": doc.name,
		"homework": doc.homework,
		"title": doc.title,
		"days": doc.days,
		"teacher": doc.teacher,
		"teacher_name": frappe.utils.get_fullname(doc.teacher),
		"student": doc.student,
		"student_name": frappe.utils.get_fullname(doc.student),
		"status": doc.status,
		"assigned_at": doc.assigned_at,
		"assigned_at_iso": datetime_to_iso(doc.assigned_at),
		"due_at": doc.due_at,
		"due_at_iso": datetime_to_iso(doc.due_at),
		"overdue": bool(doc.due_at and doc.due_at < now and doc.status in (STATUS_TO_DO, STATUS_IN_PROGRESS)),
		"submitted_late": bool(
			doc.due_at and doc.submitted_for_review_at and doc.submitted_for_review_at > doc.due_at
		),
		"needs_revision": doc.needs_revision,
		"last_revision_comment": doc.last_revision_comment,
		"cancelled": doc.cancelled,
		"cancellation_reason": doc.cancellation_reason,
		"total_requirements": doc.total_requirements,
		"completed_requirements": doc.completed_requirements,
		"lessons_total": doc.lessons_total,
		"quizzes_total": doc.quizzes_total,
		"quizzes_completed": doc.quizzes_completed,
		"first_opened_at": doc.first_opened_at,
		"submitted_for_review_at": doc.submitted_for_review_at,
		"reviewed_by": doc.reviewed_by,
		"reviewed_at": doc.reviewed_at,
		"requirements": [format_requirement(row, frozen=bool(doc.cancelled)) for row in doc.requirements],
		"materials": homework_materials.material_rows_public(doc.materials or []),
		# E05.10: embedded detail images ride the authorized endpoint for the
		# reader -- the stored HTML keeps its storage URLs.
		"details": homework_materials.rewrite_detail_urls(doc.details or ""),
		"require_solution": homework_service.file_only(doc),
		"manual_submission": True,
		"has_solution": homework_service.file_only(doc) and homework_service._solution_files_present(doc.name),
		"solution_submitted_at": doc.solution_submitted_at,
		"history": [
			{
				"name": row.name,
				"actor": row.actor,
				"actor_name": row.actor_name,
				"event": row.event,
				"from_status": row.from_status,
				"to_status": row.to_status,
				"comment": row.comment,
				"creation": row.creation,
			}
			for row in reversed(doc.history)
		],
		"continue_target": continue_target(doc),
		"viewer_is_student": doc.student == frappe.session.user,
		"viewer_can_teach": doc.teacher == frappe.session.user or _is_privileged(),
	}
	# Spec 5.3.3: every material row carries its own working link to the real
	# course page, not only the first unfinished one. Numbers are multi-segment
	# under task #28 ("2-1-3") and follow the lesson's CURRENT placement (D07):
	# the snapshot keeps its frozen label and path, the link tracks where the
	# material lives now -- resolved by stable lesson id, never by ordinal, so a
	# deletion cannot redirect a link onto a different lesson that inherited
	# the number. Course titles ship with the assignment itself (R18).
	course_names = {row.course for row in doc.requirements if row.course}
	lesson_routes = _lesson_route_lookup({row.lesson for row in doc.requirements if row.lesson})
	payload["course_titles"] = _homework_course_titles(course_names)
	for formatted, row in zip(payload["requirements"], doc.requirements, strict=True):
		placement = lesson_routes.get(row.lesson) if row.lesson else None
		if placement:
			formatted["route"] = {
				"type": "lesson",
				"course": placement["course"],
				"number": placement["number"],
			}
			# A move does not widen rights (D07): the link ships, but when the
			# student it belongs to cannot open the current location, the reason
			# ships beside it instead of a silent 403.
			blocked = _student_cannot_open_reason(row.lesson, doc.student)
			if blocked:
				formatted["blocked_reason"] = blocked
		elif row.flashcards:
			formatted["route"] = {"type": "flashcards", "deck": row.flashcards}
		elif row.quiz:
			formatted["route"] = {"type": "quiz", "quiz": row.quiz, "course": row.course}
		elif row.reference_assignment:
			formatted["route"] = {
				"type": "assignment",
				"assignment": row.reference_assignment,
				"course": row.course,
			}
		elif row.folder:
			# Task #41: the folder group links into the REAL gallery page, at the
			# folder's CURRENT course (the route follows the folder docname, never
			# a snapshot ordinal). A move never widens rights (D07): when the
			# student cannot reach the course's pages anymore, the reason ships
			# beside the link instead of a silent 403.
			folder_course = (
				frappe.db.get_value("Course Folder", row.folder, "course") or row.course
			)
			formatted["route"] = {
				"type": "folder",
				"folder": row.folder,
				"course": folder_course,
			}
			blocked = _student_cannot_view_course_reason(folder_course, doc.student)
			if blocked:
				formatted["blocked_reason"] = blocked
	from lms.lms.homework_flashcards import attach_progress

	attach_progress(payload["requirements"])
	_stamped_quiz_attempt_states(doc, payload["requirements"])
	if payload["viewer_can_teach"] and not doc.cancelled and doc.student != frappe.session.user:
		_attach_quiz_reviews(doc, payload["requirements"])
	return payload


def _attach_quiz_reviews(doc, rows):
	"""Show all waiting attempts, even if a different attempt earned credit."""
	from lms.lms.quiz_ai.grading import display_state

	quizzes = {row["quiz"] for row in rows if row["quiz"] and row["status"] != "Unavailable"}
	if not quizzes:
		return
	history = {}
	for attempt in frappe.get_all(
		"LMS Quiz Submission",
		filters={"member": doc.student, "quiz": ("in", list(quizzes)), "creation": (">=", doc.assigned_at)},
		fields=["name", "quiz", "review_status", "score", "score_out_of", "ai_state", "creation"],
		order_by="creation asc, name asc",
	):
		attempts = history.setdefault(attempt.quiz, [])
		attempts.append({
			"submission": attempt.name, "number": len(attempts) + 1,
			"pending": attempt.review_status == "pending_review", "ai_state": display_state(attempt),
			"score": attempt.score, "maximum": attempt.score_out_of,
		})
	for row in rows:
		attempts = history.get(row["quiz"], [])
		row["reviews"] = [a for a in reversed(attempts) if a["pending"] or a is attempts[-1]
			or a["submission"] == row["proof_name"]]


def _student_cannot_view_course_reason(course: str, student: str) -> str | None:
	"""Why the assignment's student cannot reach the course's pages right now
	(task #41, D07's stance for the folder gallery): the gallery is outline
	content -- a draft course the student is no longer enrolled in does not
	open, while a published course stays public exactly as the outline itself
	is."""
	if not student or not frappe.db.exists("User", student):
		return None
	if frappe.db.get_value("LMS Course", course, "published"):
		return None
	if get_membership(course, student):
		return None
	return _("This material is not available to the student right now.")


def _stamped_quiz_attempt_states(doc, formatted_rows: list) -> None:
	"""Send one review target per test, including completed and unlimited tests."""
	from lms.lms.quiz_history import best_attempt, history

	rows = [r for r in formatted_rows if r.get("requirement_type") == "Pass Quiz" and r.get("quiz")]
	if not rows:
		return
	quizzes = list({r["quiz"] for r in rows})
	limits = {
		q.name: cint(q.max_attempts)
		for q in frappe.get_all("LMS Quiz", filters={"name": ("in", quizzes)}, fields=["name", "max_attempts"])
	}
	by_quiz = history(doc.student, quizzes)
	for row in rows:
		attempts = by_quiz.get(row["quiz"], [])
		limit = limits.get(row["quiz"], 0)
		row["attempts_max"] = limit
		row["attempts_used"] = len(attempts)
		if attempts:
			best = best_attempt(attempts)
			row["latest_submission"] = attempts[0].name
			row["review_submission"] = (best or attempts[0]).name
			if best:
				row["best_percentage"] = best.percentage
		if limit > 0 and len(attempts) >= limit and row.get("status") not in ("Completed", "Completed Earlier"):
			row["attempts_exhausted"] = True


def format_requirement(row, frozen: bool = False) -> dict:
	"""One checklist row for the client: identity, path, state with a text label
	(color never the only carrier, spec 5.3), and the proof link when one exists.

	A source deleted after issuing (spec 8.2) reads as Unavailable right here,
	without rewriting the frozen snapshot: the row stays, the work does not
	silently count, and the teacher sees what to fix or recall. A RECALLED
	assignment (``frozen=True``, D04) skips even that live re-derivation: its
	rows are history exactly as they were recalled, whatever happened to the
	course afterwards."""
	state_labels = {
		"Pending": _("Not done"),
		"Awaiting Grading": _("Awaiting grading"),
		"Completed": _("Done"),
		"Completed Earlier": _("Done earlier"),
		"Unavailable": _("Unavailable"),
	}
	status = row.status if (frozen or source_alive(row)) else "Unavailable"
	formatted = {
		"id": row.name,
		"requirement_type": row.requirement_type,
		"course": row.course,
		"chapter_title": row.chapter_title,
		"lesson": row.lesson,
		"quiz": row.quiz,
		"flashcards": row.get("flashcards"),
		"reference_assignment": row.reference_assignment,
		"folder": row.folder,
		"label": row.label,
		"path": row.path,
		"status": status,
		"state_label": state_labels.get(status, status),
		"completed_at": row.completed_at,
		"proof_type": row.proof_type,
		"proof_name": row.proof_name,
	}
	if row.requirement_type == "Open Folder" and row.folder:
		# Task #41: the folder group's own data -- one sub-row per CURRENT image
		# with its done flag (Sergey #1521), the fraction and the muted
		# empty-folder note. The denominator follows the folder as it is now,
		# never a frozen image list.
		formatted.update(_folder_progress_payload(row, status))
	return formatted


def _folder_progress_payload(row, status: str) -> dict:
	"""The per-image expansion of one Open Folder row (task #41): the folder's
	CURRENT images with opened flags, the fraction counts and the
	folder_empty marker. Later uploads appear as unchecked sub-rows, deletions
	leave the list, and an empty folder carries the muted note instead of a
	fraction."""
	from lms.lms.utils import get_folder_images

	images = get_folder_images([row.folder]).get(row.folder, [])
	opened = set(
		frappe.get_all(
			"LMS Homework Folder Image",
			filters={"parent": row.parent, "requirement": row.name},
			pluck="image",
		)
	)
	items = [
		{"name": image.name, "file_name": image.file_name, "opened": image.name in opened}
		for image in images
	]
	payload = {
		"images": items,
		"image_count": len(items),
		"opened_count": sum(1 for item in items if item["opened"]),
		"folder_empty": not items,
	}
	# D2: an emptied folder is neutral no matter what the row completed
	# earlier -- the muted note IS its current state (spec 6), so it wins
	# over any stored completion label. Only a dead source keeps
	# "Unavailable": a deleted folder is gone, not empty, and must not read
	# as a mere note.
	if payload["folder_empty"] and status != "Unavailable":
		payload["state_label"] = _("The folder has no images")
	return payload


def continue_target(doc) -> dict | None:
	"""The first unfinished material: a lesson link with homework context, falling
	back to a standalone quiz. The lesson link resolves through the lesson's
	CURRENT placement (D07), the same lookup every checklist row uses."""
	routes = _lesson_route_lookup({row.lesson for row in doc.requirements if row.lesson})
	for row in doc.requirements:
		if row.status in {"Completed", "Completed Earlier", "Unavailable"}:
			continue
		placement = routes.get(row.lesson) if row.lesson else None
		if row.requirement_type == "Open Lesson" and placement:
			return {
				"type": "lesson",
				"lesson": row.lesson,
				"course": placement["course"],
				"number": placement["number"],
			}
		if row.requirement_type == "Practice Flashcards" and row.flashcards:
			return {"type": "flashcards", "deck": row.flashcards}
		if row.requirement_type == "Pass Quiz" and row.quiz:
			if placement:
				return {
					"type": "lesson",
					"lesson": row.lesson,
					"course": placement["course"],
					"number": placement["number"],
				}
			return {"type": "quiz", "quiz": row.quiz, "course": row.course}
		if row.requirement_type == "Open Assignment" and row.reference_assignment:
			return {
				"type": "assignment",
				"assignment": row.reference_assignment,
				"course": row.course,
			}
		if row.requirement_type == "Open Folder" and row.folder:
			# Task #41: the folder's real gallery page, at its current course.
			return {
				"type": "folder",
				"folder": row.folder,
				"course": frappe.db.get_value("Course Folder", row.folder, "course") or row.course,
			}
	return None


# --- Events and actions (spec 7) ------------------------------------------------


@frappe.whitelist()
def open_homework(assignment: str) -> dict:
	"""The student opened their card: the one event that starts execution."""
	return homework_service.mark_started(assignment)


@frappe.whitelist()
def record_material_opened(lesson: str) -> dict:
	"""Called from a successfully loaded lesson page: a confirmed opening."""
	return homework_service.record_lesson_opened(lesson)


@frappe.whitelist()
def record_assignment_material_opened(assignment: str) -> dict:
	"""Called from the assignment's own page once the student has it open (R10):
	a confirmed opening of a standalone written assignment."""
	return homework_service.record_assignment_opened(assignment)


@frappe.whitelist()
def record_folder_image_opened(folder: str, image: str) -> dict:
	"""Called from the folder gallery lightbox once the student has the image
	open -- deep-linked from the checklist or browsed (task #41): a confirmed
	per-image opening (Sergey #1521), idempotent, and quietly inert for anyone
	without a matching active homework or without course reach."""
	return homework_service.record_folder_image_opened(folder, image)


@frappe.whitelist()
def get_folder_homework_state(folder: str) -> dict:
	"""The gallery's badge state for the SESSION student (task #41): whether an
	active homework of this student carries this folder, and which of the
	folder's CURRENT images are already opened across those cards. Teachers and
	students without a matching assignment get an inert {"active": False} --
	their gallery stays exactly as task #39 released it."""
	from lms.lms.utils import get_folder_images

	user = frappe.session.user
	if user == "Guest" or not isinstance(folder, str) or not folder:
		return {"active": False, "opened": []}
	if not frappe.db.exists("Course Folder", folder):
		return {"active": False, "opened": []}
	active = frappe.get_all(
		"LMS Homework Assignment",
		filters={
			"student": user,
			"cancelled": 0,
			"status": ("in", [STATUS_TO_DO, STATUS_IN_PROGRESS]),
		},
		pluck="name",
	)
	if not active:
		return {"active": False, "opened": []}
	cards = {
		row
		for row in frappe.get_all(
			"LMS Homework Requirement",
			filters={
				"parenttype": "LMS Homework Assignment",
				"parent": ("in", active),
				"requirement_type": "Open Folder",
				"folder": folder,
			},
			pluck="parent",
		)
	}
	if not cards:
		return {"active": False, "opened": []}
	current = {image.name for image in get_folder_images([folder]).get(folder, [])}
	if not current:
		return {"active": True, "opened": []}
	opened = {
		row.image
		for row in frappe.get_all(
			"LMS Homework Folder Image",
			filters={"parent": ("in", sorted(cards)), "image": ("in", sorted(current))},
			fields=["image"],
		)
	}
	return {"active": True, "opened": sorted(opened)}


@frappe.whitelist()
def accept_homework(assignment: str, comment: str | None = None, accept_anyway: int = 0) -> dict:
	return homework_service.accept(assignment, comment, accept_anyway=accept_anyway == 1)


@frappe.whitelist()
def return_homework(assignment: str, comment: str) -> dict:
	return homework_service.return_for_revision(assignment, comment)


@frappe.whitelist()
def reopen_homework(assignment: str, comment: str) -> dict:
	return homework_service.reopen(assignment, comment)


@frappe.whitelist()
def resubmit_homework(assignment: str, comment: str | None = None) -> dict:
	return homework_service.resubmit(assignment, comment)


@frappe.whitelist()
def submit_homework_solution(assignment: str) -> dict:
	"""Send the student’s current work for review."""
	return homework_service.submit_solution(assignment)


@frappe.whitelist()
def change_homework_deadline(assignment: str, days: int = 7) -> dict:
	return homework_service.change_deadline(assignment, days)


@frappe.whitelist()
def revoke_homework(assignment: str, reason: str) -> dict:
	return homework_service.revoke(assignment, reason)


def _is_privileged() -> bool:
	from lms.lms.utils import has_moderator_role

	user = frappe.session.user
	return (
		user == "Administrator"
		or "System Manager" in frappe.get_roles(user)
		or bool(has_moderator_role(user))
	)


def _is_teacher_scoped() -> bool:
	"""Whether the library list narrows to the owner: everyone but staff."""
	return not _is_privileged()


# --- Teacher overview (E08) ------------------------------------------------------


@frappe.whitelist()
def get_homework_overview(
	search: str = "",
	status: str | None = None,
	overdue: bool = False,
	student: str | None = None,
	course: str | None = None,
	cancelled_only: bool = False,
	limit: int = 25,
	offset: int = 0,
	by_student: bool = False,
) -> dict:
	"""E08: the teacher's own issued assignments across ALL their students --
	one table instead of walking every board hunting for Review. Scoped to the
	session teacher (staff see everything); full server-side counts and
	paging, never the sum of the loaded page. A plain student has no overview
	(E08.3: their world is their own board) -- refused, not answered empty."""
	teacher_roles = {"Course Creator", "Batch Evaluator"}
	if _is_teacher_scoped() and not (teacher_roles & set(frappe.get_roles())):
		frappe.throw(
			_("The homework overview is available to teachers only."), frappe.PermissionError
		)
	common_filters: dict = {"cancelled": 1 if cancelled_only else 0}
	if _is_teacher_scoped():
		common_filters["teacher"] = frappe.session.user
	if student:
		common_filters["student"] = student
	if search:
		common_filters["title"] = ("like", f"%{search}%")
	if course:
		course_assignments = frappe.get_all(
			"LMS Homework Requirement",
			filters={
				"parenttype": "LMS Homework Assignment",
				"course": course,
			},
			pluck="parent",
		)
		common_filters["name"] = ("in", course_assignments or ["__no_matching_homework__"])
	filters = dict(common_filters)
	if status:
		filters["status"] = status
	if overdue:
		filters["due_at"] = ("<", now_datetime())
		if status and status not in (STATUS_TO_DO, STATUS_IN_PROGRESS):
			filters["name"] = "__no_matching_homework__"
		else:
			filters["status"] = ("in", [STATUS_TO_DO, STATUS_IN_PROGRESS])

	limit = max(1, min(cint(limit), 100))
	offset = max(0, cint(offset))
	if by_student:
		# Group before paging, with the same teacher and course scope as the list.
		base = dict(filters)
		base.pop("title", None)
		people = {}
		now = now_datetime()
		for item in frappe.get_all(
			"LMS Homework Assignment", filters=base,
			fields=["student", "status", "title", "due_at", "needs_revision"],
			order_by="modified desc",
		):
			if item.student not in people:
				people[item.student] = frappe._dict(
					name=item.student, student=item.student, total=0, review=0, active=0, overdue=0,
					student_name=frappe.utils.get_fullname(item.student) or item.student, matched=False,
				)
			row = people[item.student]
			row.matched |= search.casefold() in (row.student_name + " " + item.title).casefold()
			row.total += 1
			row.review += int(item.status == STATUS_REVIEW)
			if item.status in (STATUS_TO_DO, STATUS_IN_PROGRESS):
				row.active += 1
				row.overdue += int(bool(item.due_at and item.due_at < now))
		students = sorted((r for r in people.values() if r.matched),
			key=lambda r: (-r.review, -r.overdue, r.student_name))
		return {"rows": students[offset : offset + limit], "total": len(students), "counts": {}}

	total = frappe.db.count("LMS Homework Assignment", filters)
	rows = frappe.get_all(
		"LMS Homework Assignment",
		filters=filters,
		fields=[
			"name",
			"homework",
			"title",
			"student",
			"teacher",
			"status",
			"due_at",
			"assigned_at",
			"needs_revision",
			"submitted_for_review_at",
			"total_requirements",
			"completed_requirements",
			"quizzes_total",
			"quizzes_completed",
			"cancelled",
			"first_opened_at",
			"require_solution",
			"solution_submitted_at",
			"last_revision_comment",
		],
		order_by="modified desc",
		limit_page_length=limit,
		limit_start=offset,
	)
	now = now_datetime()
	for row in rows:
		row["due_at_iso"] = datetime_to_iso(row.due_at)
		row["student_name"] = frappe.utils.get_fullname(row.student)
		row["overdue"] = bool(
			row.due_at and row.due_at < now and row.status in (STATUS_TO_DO, STATUS_IN_PROGRESS)
		)
		row["cancelled_flag"] = bool(row.cancelled)

	# Explain why work is not yet complete using the same live source checks as
	# the detail page. Fetch requirements only for this page, not every card.
	if rows:
		requirements = frappe.get_all(
			"LMS Homework Requirement",
			filters={
				"parenttype": "LMS Homework Assignment",
				"parent": ("in", [row.name for row in rows]),
			},
			fields=[
				"parent", "status", "requirement_type", "label", "lesson", "quiz",
				"reference_assignment", "course",
			],
			order_by="parent asc, idx asc",
		)
		_mark_solution_files(rows, requirements)
		by_assignment: dict[str, list[str]] = {row.name: [] for row in rows}
		cancelled_by_name = {row.name: bool(row.cancelled) for row in rows}
		waiting = {r.parent for r in requirements if r.status == "Awaiting Grading" and r.quiz}
		for row in rows:
			row["awaiting_quiz_review"] = row.name in waiting and not row.cancelled_flag
		for requirement in requirements:
			formatted = format_requirement(
				requirement, frozen=cancelled_by_name.get(requirement.parent, False)
			)
			if formatted["status"] in {"Completed", "Completed Earlier"}:
				continue
			label = formatted.get("label") or formatted["requirement_type"]
			by_assignment[requirement.parent].append(
				f"{label}: {formatted['state_label']}"
			)
		for row in rows:
			if row.needs_revision and row.last_revision_comment:
				row["blocking_reason"] = f"{_('Needs rework')}: {row.last_revision_comment}"
			elif row.status == STATUS_REVIEW:
				row["blocking_reason"] = _("Waiting for teacher review")
			elif by_assignment[row.name] and row.status != STATUS_DONE:
				row["blocking_reason"] = "; ".join(by_assignment[row.name])
			elif row.require_solution and row.status in (STATUS_TO_DO, STATUS_IN_PROGRESS):
				row["blocking_reason"] = _("Solution file not submitted for review")
			elif row.status == STATUS_TO_DO and not row.first_opened_at:
				row["blocking_reason"] = _("Not opened yet")
			elif row.status == STATUS_IN_PROGRESS:
				row["blocking_reason"] = _("Waiting for student submission")
			else:
				row["blocking_reason"] = ""

	# Full counts for the header chips: every status of THIS teacher's scope,
	# plus the active-overdue count, respecting every non-status filter.
	counts = {}
	for column_status in BOARD_STATUSES:
		count_filters = dict(common_filters)
		if overdue:
			if column_status not in (STATUS_TO_DO, STATUS_IN_PROGRESS):
				counts[column_status] = 0
				continue
			count_filters["due_at"] = ("<", now)
		count_filters["status"] = column_status
		counts[column_status] = frappe.db.count("LMS Homework Assignment", count_filters)
	counts["Overdue"] = frappe.db.count(
		"LMS Homework Assignment",
		{
			**common_filters,
			"due_at": ("<", now),
			"status": ("in", [STATUS_TO_DO, STATUS_IN_PROGRESS]),
		},
	)
	return {"rows": rows, "total": total, "counts": counts}
