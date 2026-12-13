"""Freeze identifiable positions once, before future edits to the quiz."""

import frappe

from lms.lms.quiz_positions import missing_positions


def execute():
	cursor = ""
	while True:
		submissions = frappe.get_all(
			"LMS Quiz Submission",
			filters={"name": (">", cursor)},
			fields=["name", "quiz"],
			order_by="name asc",
			limit_page_length=100,
		)
		if not submissions:
			return
		rows = frappe.get_all(
			"LMS Quiz Result",
			filters={"parenttype": "LMS Quiz Submission", "parent": ("in", [s.name for s in submissions])},
			fields=["parent", "name", "question_name", "quiz_position"],
		)
		positions = missing_positions(submissions, rows)
		if positions:
			frappe.db.bulk_update(
				"LMS Quiz Result",
				{name: {"quiz_position": n} for name, n in positions.items()},
				update_modified=False,
			)
		cursor = submissions[-1].name
