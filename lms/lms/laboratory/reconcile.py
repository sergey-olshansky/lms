"""Private maintenance command. Link unedited, materialized questions to audited sources."""

import json
import re
from collections import defaultdict
from contextlib import closing
from pathlib import Path

import frappe

from . import bank
from .api import _trainer_fields


def canonical(prompt):
	prompt = re.sub(r"<br */?>", "<br>", prompt)
	# A File rename may append a suffix. Keep the whole content digest and every option.
	prompt = re.sub(r"/private/files/chem-([0-9a-f]{64})(?:_[A-Za-z0-9]+)?[.]png", r"asset:\1", prompt)
	return re.sub(r"(<img [^>]+?)[ ]*/?>", r"\1>", prompt).strip()


def index(db):
	"""Both the current rendering and the pre-#57 HTML were saved as standalone questions."""
	by_prompt = defaultdict(set)
	for row in db.execute("SELECT items FROM entries"):
		items = json.loads(row[0])
		for item, prompt in zip(items, bank.statements(items), strict=True):
			for html in (prompt, bank.numbered(item["html"])):
				by_prompt[canonical(html)].add(bank.identity(item))
	return by_prompt


def fields_for(key):
	fields = _trainer_fields(bank.trainer_task(key, 1), "")
	if fields["type"] == "User Input":
		for i, value in enumerate(key["answers"], 1):
			fields[f"possibility_{i}"] = value
	return fields


def compatible(question, key):
	if not key:
		return False
	values = fields_for(key)
	if question["type"] != values["type"] or bool(question["multiple"]) != bool(values.get("multiple")):
		return False
	for i in range(1, 11):
		for prefix in ("option", "is_correct") if key["count"] else ("possibility",):
			name = f"{prefix}_{i}"
			if (values.get(name) or "") != (question.get(name) or ""):
				return False
	return True


def decision(question, ref, by_prompt, evidence):
	if question["type"] == "Open Ended":
		return "written", None
	candidates = by_prompt.get(canonical(question["question"]), set())
	if len(candidates) != 1:
		return "manual", None
	digest = next(iter(candidates))
	record = evidence.get(digest)
	if not record or record["status"] not in ("verified", "corrected") or not record["source"]:
		return "manual", digest
	key = json.loads(record["payload"])
	old = json.loads(record["previous"] or "null")
	if not key:
		return "manual", digest
	if (
		compatible(question, key)
		and ref["reference"] == key["answers"][0]
		and bool(ref["unordered"]) == key["unordered"]
	):
		return "verified", digest
	if (
		old
		and compatible(question, old)
		and ref["reference"] == old["answers"][0]
		and bool(ref["unordered"]) == old["unordered"]
		and old["count"] == key["count"]
	):
		return "corrected", digest
	return "manual", digest


def reconcile(apply=False):
	"""Bench only. Never change submitted responses, scores or teacher overrides."""
	from lms.lms.quiz_ai.solve import verify_saved_key

	if frappe.session.user != "Administrator":
		frappe.throw("Administrator required", frappe.PermissionError)
	with closing(bank.connect(Path(frappe.get_site_path("private", "laboratory.sqlite")))) as db:
		evidence = {
			r["hash"]: r
			for r in db.execute(
				"""SELECT e.* FROM grading.evidence e JOIN grading.keys k
				ON e.hash=k.hash AND e.payload=k.payload"""
			)
		}
		by_prompt = index(db)
	rows = frappe.db.sql(
		"""SELECT DISTINCT qr.question FROM `tabLMS Quiz Reference` qr
		JOIN `tabLMS Quiz Question` item ON item.question=qr.question
		JOIN `tabLMS Quiz` quiz ON quiz.name=item.parent
		WHERE quiz.laboratory_origin IN ('sample','manual')
		AND COALESCE(qr.source_image,'')='' AND COALESCE(qr.source_number,0)=0
		ORDER BY qr.question"""
	)
	result = {}
	for (name,) in rows:
		q = frappe.get_doc("LMS Question", name, for_update=bool(apply))
		ref = frappe.get_doc("LMS Quiz Reference", name, for_update=bool(apply))
		action, digest = decision(q.as_dict(), ref.as_dict(), by_prompt, evidence)
		# Linking a question during a previous migration does not make an edited question pristine.
		if action == "corrected" and q.modified != q.creation:
			action = "manual"
		result[name] = action
		if not apply or action == "written":
			continue
		updates = dict(manual_only=int(action == "manual"), bank_hash=digest or "")
		if action == "corrected":
			key = json.loads(evidence[digest]["payload"])
			fields = fields_for(key)
			if q.type == "User Input":
				for i in range(1, 11):
					fields.setdefault(f"possibility_{i}", None)
			values = {k: v for k, v in fields.items() if k.startswith(("possibility_", "is_correct_"))}
			frappe.db.set_value("LMS Question", name, values)
			updates.update(reference=key["answers"][0], unordered=int(key["unordered"]), bank_corrected=1)
		if any((ref.get(k) or "") != (v or "") for k, v in updates.items()):
			frappe.db.set_value("LMS Quiz Reference", name, updates)
		if action == "corrected":
			q.reload()
			verify_saved_key(q, bank.trainer_task(key, 1))
	return result
