"""Withhold legacy laboratory keys until their exact copies have been reconciled."""

from pathlib import Path

import frappe


def execute():
	from lms.lms.laboratory.reconcile import reconcile

	private = Path(frappe.get_site_path("private"))
	if all((private / name).is_file() for name in ("laboratory.sqlite", "laboratory-verified.sqlite")):
		reconcile(apply=True)
		return

	# A site without the separate audit file must not keep scoring legacy predictions.
	frappe.db.sql(
		"""UPDATE `tabLMS Quiz Reference` qr SET manual_only=1 WHERE
		COALESCE(qr.source_image,'')='' AND COALESCE(qr.source_number,0)=0
		AND EXISTS (SELECT 1 FROM `tabLMS Quiz Question` item
			JOIN `tabLMS Quiz` quiz ON quiz.name=item.parent
			WHERE item.question=qr.question AND quiz.laboratory_origin IN ('sample','manual'))"""
	)
