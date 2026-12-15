"""Send already completed, opened course work through the normal review gate."""

import frappe

from lms.lms import homework_service


def execute():
	names = frappe.get_all(
		"LMS Homework Assignment",
		filters={
			"status": "In Progress",
			"cancelled": 0,
			"needs_revision": 0,
			"first_opened_at": ["is", "set"],
			"total_requirements": [">", 0],
		},
		pluck="name",
	)
	for name in names:
		doc = frappe.get_doc("LMS Homework Assignment", name)
		# Recheck sources and actual credits, never infer readiness from counters.
		if homework_service._apply_auto_review(doc):
			homework_service._refresh_counts(doc)
			doc.flags.homework_service = True
			doc.save(ignore_permissions=True)
