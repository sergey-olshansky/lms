"""Allow feedback without granting access to keys on existing imported trainers."""

import frappe


def execute():
	# Match the importer signature, never titles or a frozen list of quiz names.
	row = frappe.qb.DocType("LMS Quiz Question")
	question = frappe.qb.DocType("LMS Question")
	imported = (
		frappe.qb.from_(row)
		.join(question)
		.on(question.name == row.question)
		.select(row.parent)
		.distinct()
		.where((row.parenttype == "LMS Quiz") & question.question.like("%/chemedge-task-%"))
		.run(pluck=True)
	)
	if imported:
		frappe.db.set_value(
			"LMS Quiz",
			{"name": ("in", imported), "enable_proctoring": 0, "enable_scheduling": 0},
			"allow_self_check",
			1,
			update_modified=False,
		)
