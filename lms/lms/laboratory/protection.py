import frappe

WRITER = object()


def guard_quiz(doc, method=None):
	if doc.flags.get("from_laboratory") is WRITER:
		return
	original = doc.get_doc_before_save()
	origin = original.get("laboratory_origin") if original else None
	# Both kinds are editable copies. Only the server can set their origin,
	# which still controls grouping and grading of written work.
	if origin in ("sample", "oge_sample") and doc.laboratory_origin != origin:
		frappe.throw("Нельзя изменить источник теста.", frappe.PermissionError)
	doc.laboratory_origin = origin


def clear_stale_key(doc, method=None):
	"""A teacher's replacement key must not inherit the imported answer or its ordering rule."""
	from lms.lms.doctype.lms_question.lms_question import (
		QUESTION_CORRECTNESS_FIELDS,
		QUESTION_OPTION_FIELDS,
		QUESTION_POSSIBILITY_FIELDS,
	)

	original = doc.get_doc_before_save()
	if not original:
		return
	fields = (
		QUESTION_OPTION_FIELDS + QUESTION_CORRECTNESS_FIELDS
		if doc.type == "Choices"
		else QUESTION_POSSIBILITY_FIELDS
	)
	# The editor normalizes empty options and unchecked boxes to null and zero.
	if (
		doc.question == original.question
		and doc.type == original.type
		and all((doc.get(field) or "") == (original.get(field) or "") for field in fields)
	):
		return
	# A PDF question added from the bank retains its own source and grading rules.
	if frappe.db.sql(
		"""SELECT 1 FROM `tabLMS Quiz Reference` qr
		JOIN `tabLMS Quiz Question` item ON item.question = qr.question
		JOIN `tabLMS Quiz` quiz ON quiz.name = item.parent
		WHERE qr.question = %s AND NOT (COALESCE(qr.source_token, '') != '' AND COALESCE(qr.bank_hash, '') = '')
			AND quiz.laboratory_origin IN ('sample', 'manual', 'oge_sample', 'oge_manual', 'trainer', 'oge_trainer')
			AND COALESCE(qr.source_image, '') = '' AND (COALESCE(qr.source_number, 0) = 0
			OR (quiz.laboratory_origin IN ('oge_sample', 'oge_manual', 'oge_trainer') AND COALESCE(qr.bank_hash, '') != ''))
		LIMIT 1""",
		(doc.name,),
	):
		frappe.db.set_value(
			"LMS Quiz Reference",
			doc.name,
			{"reference": "", "unordered": 0, "bank_corrected": 0, "bank_hash": "", "manual_only": 1},
		)


def manual_questions(names):
	"""These rows cannot be checked by the live checker, a key or a model."""
	if not names:
		return set()
	return set(
		frappe.get_all(
			"LMS Quiz Reference",
			filters={"question": ("in", list(names)), "manual_only": 1},
			pluck="question",
		)
	)
