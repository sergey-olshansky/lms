"""Recalculate only corrected bank questions, with reviewer confirmation."""

import hashlib
import json

import frappe
from frappe.utils import cint

from lms.lms.doctype.lms_quiz.lms_quiz import check_input_answers, verify_answer
from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import _may_grade_submission


def _submission(name, *, lock=False):
	doc = frappe.get_doc("LMS Quiz Submission", name, for_update=lock)
	if frappe.session.user in (None, "Guest", doc.member) or not _may_grade_submission(doc.quiz, name):
		frappe.throw("Нет доступа к пересчёту.", frappe.PermissionError)
	return doc


def _preview(doc, *, lock=False):
	quiz = frappe.db.get_value(
		"LMS Quiz",
		doc.quiz,
		["laboratory_origin", "enable_negative_marking"],
		as_dict=True,
	)
	if not quiz or not quiz.laboratory_origin or quiz.enable_negative_marking:
		return None
	changes = []
	for row in doc.result:
		if (
			row.teacher_override
			or (row.ai_status and row.ai_status not in ("accepted", "rejected"))
			or not row.graded
			or not row.answer
			or row.question_type not in ("Choices", "User Input")
		):
			continue
		ref = frappe.db.get_value(
			"LMS Quiz Reference",
			row.question_name,
			["bank_hash", "bank_corrected", "manual_only", "reference"],
			as_dict=True,
			for_update=lock,
		)
		if not ref or not ref.bank_hash or not ref.bank_corrected or ref.manual_only or not ref.reference:
			continue
		if row.question_type == "Choices":
			values = [s.strip() for s in row.answer.split(",")]
			correct = verify_answer(row.question_name, values)
		else:
			correct = check_input_answers(row.question_name, row.answer)
		points = cint(row.marks_out_of) if correct else 0
		if points != cint(row.marks):
			changes.append(
				dict(row=row.name, number=row.quiz_position or row.idx, before=cint(row.marks), after=points)
			)
	before = cint(doc.score)
	after = before + sum(item["after"] - item["before"] for item in changes)
	version = hashlib.sha256(json.dumps([doc.name, str(doc.modified), before, changes]).encode()).hexdigest()
	return dict(before=before, after=after, changes=changes, version=version)


@frappe.whitelist()
def preview(submission: str):
	return _preview(_submission(submission))


@frappe.whitelist(methods=["POST"])
def apply(submission: str, version: str):
	doc = _submission(submission, lock=True)
	result = _preview(doc, lock=True)
	if not result or not result["changes"] or result["version"] != version:
		frappe.throw("Данные изменились. Обновите предварительный расчёт.")
	rows = {row.name: row for row in doc.result}
	notes = []
	for item in result["changes"]:
		row = rows[item["row"]]
		row.marks = item["after"]
		row.is_correct = int(row.marks == row.marks_out_of)
		if row.ai_status in ("accepted", "rejected"):
			row.ai_status = "accepted" if row.is_correct else "rejected"
		notes.append(f"№ {item['number']} · {item['before']} → {item['after']}")
	doc.flags.server_grading = True
	# nosemgrep: lms-unjustified-ignore-permissions - reviewer checked on the locked submission
	doc.save(ignore_permissions=True)
	if doc.score != result["after"]:
		frappe.throw("Итог изменился. Обновите предварительный расчёт.")
	doc.add_comment("Edit", "Пересчёт по исправленным ключам. " + ", ".join(notes))
	return {"score": doc.score}
