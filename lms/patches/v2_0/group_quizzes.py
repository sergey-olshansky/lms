import frappe


def execute():
	from lms.lms.quiz_catalog import backfill

	frappe.logger("lms").info("Quiz group migration %s", backfill())
