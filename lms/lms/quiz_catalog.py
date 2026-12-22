"""Teacher test library. Only identifiers and metadata are used to classify quizzes."""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from html import escape

import frappe
from frappe import _
from frappe.utils import cint

from lms.lms import homework_api, homework_service
from lms.lms.permissions import can_administer_assessment

GROUP = "LMS Test Group"
PLACEMENT = "LMS Test Placement"
QUIZ = "LMS Quiz"


def normalize(value):
	return re.sub(r"[\W_]+", " ", (value or "").casefold().replace("ё", "е")).strip()


def number(value):
	match = re.search(
		r"(?:задани[а-я]*|вопрос|номер)\s*(\d{1,3})\b|(\d{1,3})\s*задани[а-я]*", normalize(value)
	)
	if match:
		return int(match[1] or match[2])
	match = re.search(r"№\s*(\d{1,3})\b", value or "")
	return int(match[1]) if match else 0


def classify(title, course="", lesson="", chapter=""):
	"""Classify by independent signals. A disagreement requires human resolution."""
	name = normalize(title)
	context = normalize(" ".join(filter(None, (course, lesson, chapter))))
	all_text = f"{name} {context}"
	exams = set(re.findall(r"[ео]гэ", all_text))
	exam = next(iter(exams)).upper() if len(exams) == 1 else ""
	half = re.search(r"полу\s*вариант", name + " " + normalize(lesson) + " " + normalize(chapter))
	fragment = re.search(r"\btasks?\s*\d+|фрагмент|задания\s+(?:от\s*)?\d+\s+(?:до\s*)?\d+\b", name)
	full = not half and (
		"пробник" in all_text or "пробный экзамен" in all_text or re.search(r"\bвариант\b", name)
	)
	own = 0 if half or full else number(title)
	other = number(chapter) or number(lesson)
	slot = own or other
	if len(exams) > 1 or (own and other and own != other):
		return "conflict", "Сверить курс", 0
	if half and exam:
		return "half", f"Полуварианты {exam}", 0
	if full and not fragment and exam:
		return "variant", f"Варианты {exam}", 0
	if exam and slot:
		return "drill", f"{exam} · Тренажёры", slot
	if fragment:
		return "fragment", "Фрагменты вариантов", 0
	if "тренажер" in name and not exam:
		return "other", "Другие тренажёры", 0
	return "review", "На разбор", 0


def _insert(doctype, **fields):
	return frappe.get_doc(dict(doctype=doctype, **fields)).insert(ignore_permissions=True)


def _place(quiz, group, task_number, manual, run=None):
	key = hashlib.sha256(f"{quiz}\0{group}".encode()).hexdigest()
	return _insert(
		PLACEMENT,
		quiz=quiz,
		test_group=group,
		pair_key=key,
		manual=int(manual),
		task_number=task_number,
		rule_version=None if manual else "v1",
		migration_run=run,
	)


def _lookup(doctype, name, field="title"):
	return frappe.db.get_value(doctype, name, field) if name else None


def organize(doc, method=None, *, run=None, dry_run=False):
	"""Idempotent for migration, authoring and imports. Manual edits always win."""
	if not frappe.db.table_exists(PLACEMENT):
		return
	current = frappe.get_all(
		PLACEMENT, filters={"quiz": doc.name}, fields=["name", "test_group", "manual", "task_number"]
	)
	if any(p.manual for p in current):
		return "manual"
	course = _lookup("LMS Course", doc.course)
	lesson = _lookup("Course Lesson", doc.lesson, ["title", "chapter"])
	kind, title, slot = classify(
		doc.title, course, lesson[0] if lesson else "", _lookup("Course Chapter", lesson[1]) if lesson else ""
	)
	if getattr(doc, "laboratory_origin", None):
		exam = "ОГЭ" if doc.laboratory_origin.startswith("oge_") else "ЕГЭ"
		if doc.laboratory_origin in ("trainer", "oge_trainer"):
			kind, title, slot = "drill", f"{exam} · Тренажёры", 0
		else:
			kind, title, slot = "variant", f"Варианты {exam}", 0
	if dry_run:
		return title
	key = normalize(title)
	group = frappe.db.get_value(GROUP, {"rule_key": key}, "name")
	if not group:
		group = _insert(GROUP, title=title, rule_key=key, kind=kind, full_variant=int(kind == "variant")).name
	if len(current) == 1 and current[0].test_group == group and current[0].task_number == slot:
		return "unchanged"
	if current:
		frappe.db.delete(PLACEMENT, {"quiz": doc.name})
	_place(doc.name, group, slot, False, run)
	return "assigned"


def remove_placements(doc, method=None):
	if frappe.db.table_exists(PLACEMENT):
		frappe.db.delete(PLACEMENT, {"quiz": doc.name})


def backfill(dry_run=False):
	"""Use with bench execute to preview distribution before migration."""
	cursor = ""
	run = frappe.generate_hash(length=16)
	report = Counter()
	while True:
		rows = frappe.get_all(
			QUIZ,
			filters={"name": (">", cursor)},
			fields=["name", "title", "course", "lesson"],
			order_by="name asc",
			limit_page_length=200,
		)
		if not rows:
			return {"run": run, "counts": dict(report)}
		for row in rows:
			report[organize(row, run=run, dry_run=dry_run)] += 1
		cursor = rows[-1].name


def _teacher():
	homework_api._require_homework_teacher()


def _edit(quiz):
	if not quiz or not can_administer_assessment(QUIZ, quiz):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _valid_names(names):
	if (
		not isinstance(names, list)
		or not names
		or not all(isinstance(s, str) and 0 < len(s) <= 140 for s in names)
	):
		frappe.throw(_("Invalid selection"))
	return sorted(set(names))


def _groups():
	return {
		r.name: r for r in frappe.get_all(GROUP, fields=["name", "title", "kind", "owner", "full_variant"])
	}


@frappe.whitelist()
def library():
	_teacher()
	groups = _groups()
	rows = frappe.get_list(
		QUIZ,
		fields=["name", "title", "modified", "course", "lesson", "total_marks"],
		order_by="modified desc",
		limit_page_length=0,
	)
	ids = [r.name for r in rows]
	courses = (
		{
			r.name: r.title
			for r in frappe.get_all(
				"LMS Course",
				filters={"name": ("in", list({r.course for r in rows if r.course}))},
				fields=["name", "title"],
			)
		}
		if any(r.course for r in rows)
		else {}
	)
	lessons = (
		{
			r.name: r.title
			for r in frappe.get_all(
				"Course Lesson",
				filters={"name": ("in", list({r.lesson for r in rows if r.lesson}))},
				fields=["name", "title"],
			)
		}
		if any(r.lesson for r in rows)
		else {}
	)
	links = defaultdict(list)
	sizes = {}
	if ids:
		for link in frappe.get_all(
			PLACEMENT, filters={"quiz": ("in", ids)}, fields=["quiz", "test_group", "task_number"]
		):
			links[link.quiz].append(link)
		sizes = dict(
			frappe.db.sql(
				"""SELECT parent, COUNT(*) FROM `tabLMS Quiz Question`
			WHERE parenttype='LMS Quiz' AND parent IN %s GROUP BY parent""",
				(tuple(ids),),
			)
		)
	counts = Counter()
	for r in rows:
		r.groups = [link.test_group for link in links[r.name] if link.test_group in groups]
		r.task_number = next((link.task_number for link in links[r.name] if link.task_number), 0)
		r.size = sizes.get(r.name, 0)
		r.course_title = courses.get(r.course)
		r.lesson_title = lessons.get(r.lesson)
		counts.update(r.groups)
	output = []
	for g in groups.values():
		g.count = counts[g.name]
		g.editable = g.pop("owner") == frappe.session.user or homework_api._is_privileged()
		if g.count or g.kind == "custom":
			output.append(g)
	return {"groups": output, "quizzes": rows, "today": frappe.utils.today()}


@frappe.whitelist(methods=["POST"])
def save_group(title: str, name: str = "", full_variant: int = 0):
	_teacher()
	title = title.strip()
	if not title or len(title) > 80:
		frappe.throw(_("Enter a group name of up to 80 characters."))
	groups = _groups()
	if any(g.title.casefold() == title.casefold() and g.name != name for g in groups.values()):
		frappe.throw(_("This group already exists."))
	if not name:
		name = _insert(GROUP, title=title, kind="custom", full_variant=cint(bool(full_variant))).name
	else:
		if name not in groups or (
			groups[name].owner != frappe.session.user and not homework_api._is_privileged()
		):
			frappe.throw(_("Not permitted"), frappe.PermissionError)
		frappe.db.set_value(GROUP, name, {"title": title, "full_variant": int(bool(full_variant))})
	return name


@frappe.whitelist(methods=["POST"])
def regroup(quizzes: list, groups: list, replace: int = 0, task_number: int | None = None):
	_teacher()
	quizzes, groups = _valid_names(quizzes), _valid_names(groups)
	known = _groups()
	if any(g not in known or known[g].kind in ("conflict", "review") for g in groups):
		frappe.throw(_("Select a destination group."))
	if task_number is not None and (len(quizzes) != 1 or not 0 <= task_number <= 999):
		frappe.throw(_("Invalid question number"))
	for q in quizzes:
		_edit(q)
	for q in quizzes:
		rows = frappe.db.sql(
			"SELECT test_group, task_number FROM `tabLMS Test Placement` WHERE quiz=%s FOR UPDATE",
			(q,),
			as_dict=True,
		)
		targets = set(groups)
		if not replace:
			targets.update(
				r.test_group
				for r in rows
				if r.test_group in known and known[r.test_group].kind not in ("review", "conflict")
			)
		slot = (
			task_number
			if task_number is not None
			else next((r.task_number for r in rows if r.task_number), 0)
		)
		frappe.db.delete(PLACEMENT, {"quiz": q})
		for g in sorted(targets):
			_place(q, g, slot, True)
	return len(quizzes)


@frappe.whitelist(methods=["POST"])
def assign(quiz: str, student: str, due: str, request_id: str, note: str = "", require_solution: int = 0):
	_teacher()
	_edit(quiz)
	homework_service.validate_assignment_student(student)
	if (
		not re.fullmatch(r"[a-zA-Z0-9-]{12,64}", request_id)
		or len(note) > 500
		or not re.fullmatch(r"\d{4}-\d\d-\d\d", due)
	):
		frappe.throw(_("Invalid assignment details."))
	days = homework_service.validate_days_raw(frappe.utils.date_diff(due, frappe.utils.today()))
	groups = _groups()
	if not any(
		groups[g].kind not in ("review", "conflict")
		for g in frappe.get_all(PLACEMENT, filters={"quiz": quiz}, pluck="test_group")
		if g in groups
	):
		frappe.throw(_("Confirm the test group before assigning it."))
	key = hashlib.sha256(f"{frappe.session.user}\0{student}\0{quiz}\0{request_id}".encode()).hexdigest()
	# Serialize issuing a quiz for this student. A second tab must observe
	# the committed assignment even under REPEATABLE READ.
	frappe.db.get_value("User", student, "name", for_update=True)
	existing = frappe.db.get_value(
		"LMS Homework Assignment", {"assignment_key": key}, "name", for_update=True
	)
	if existing:
		return {"name": existing, "created": False}
	active = frappe.db.sql(
		"""SELECT a.name FROM `tabLMS Homework Assignment` a
		JOIN `tabLMS Homework Requirement` r ON r.parent=a.name
		WHERE a.student=%s AND a.teacher=%s AND r.quiz=%s AND a.cancelled=0 AND a.status!='Done'
		LIMIT 1 FOR UPDATE""",
		(student, frappe.session.user, quiz),
	)
	if active:
		return {"name": active[0][0], "already_active": True}
	title = frappe.db.get_value(QUIZ, quiz, "title")
	# Keep draft creation and the issue in one transaction. The rich template
	# editor commits its image budget separately and is inappropriate here.
	from lms.lms.homework_sources import canonicalize_selection

	items = canonicalize_selection([{"source_type": "Quiz", "name": quiz}])
	hw = frappe.new_doc("LMS Homework")
	hw.update(
		{
			"title": title,
			"days": days,
			"details": escape(note.strip()),
			# Keep the old API parameter for cached clients. A quiz submits on pass.
			"require_solution": 0,
		}
	)
	hw.append("items", items[0])
	hw.insert()
	result = homework_service.create_assignment(hw.name, student, days, idempotency_key=key)
	frappe.db.set_value("LMS Homework", hw.name, "archived", 1)
	return result
