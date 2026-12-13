"""Post-commit study advice. A model may rank verified evidence, never author UI text."""

from __future__ import annotations

import hashlib
import json
from collections import Counter

import frappe

from lms.lms.study_progress import _attempts

INSIGHT = "LMS Study Insight"


def _hash(value):
	return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def evidence(attempts):
	# Deliberately omit titles, identities, prose, submitted values, uploads,
	# URLs, question text, teacher comments and even user-controlled timestamps.
	return [
		[
			[r["n"], r["marks"], r["maximum"]]
			for r in a.cells
			if r["n"] is not None and r["marks"] is not None and r["maximum"] > 0
		]
		for a in attempts[:5]
	]


def _weak(facts):
	return Counter(n for row in facts for n, marks, maximum in row if marks < maximum)


def _validated(raw, facts):
	if type(raw) is not str or len(raw) > 256:
		raise ValueError("invalid response size")

	def pairs(p):
		if len(p) != len(dict(p)):
			raise ValueError("duplicate key")
		return dict(p)

	v = json.loads(raw, object_pairs_hook=pairs)
	if type(v) is not dict or set(v) != {"focus", "summary"} or v["summary"] not in ("last", "overall"):
		raise ValueError("invalid output")
	focus = v["focus"]
	weak = _weak(facts)
	if type(focus) is not list or len(focus) > 3 or any(type(n) is not int or n not in weak for n in focus):
		raise ValueError("invalid evidence")
	if len(set(focus)) != len(focus) or bool(focus) != bool(weak):
		raise ValueError("invalid focus")
	return v


def _rank(facts, chat):
	# At most two calls. A rejected completion is never reflected into the
	# next prompt and no tools are exposed to the model.
	prompt = (
		"Return JSON only with exactly summary (last or overall) and focus "
		"(up to 3 distinct integer task positions to practise, empty only if all perfect). "
		"Use only positions with points below maximum. Prefer recent repeated misses. "
		"Input: newest first, [position,points,maximum]."
	)
	for i in range(2):
		try:
			return _validated(
				chat(prompt + (" Check all constraints before replying." if i else ""), facts), facts
			)
		except (ValueError, TypeError, RecursionError):
			continue
	return None


def describe(member, group, attempts):
	facts = evidence(attempts)
	if not any(facts):
		return None
	scope = _hash([member, group])
	saved = frappe.db.get_value(INSIGHT, {"scope_key": scope, "fingerprint": _hash(facts)}, "selection")
	plan = None
	if saved:
		try:
			plan = _validated(saved, facts)
		except (ValueError, TypeError, RecursionError):
			pass
	assisted = bool(plan)
	if not plan:
		plan = {"summary": "overall", "focus": [n for n, _ in _weak(facts).most_common(3)]}
	rows = facts[:1] if plan["summary"] == "last" else facts
	return {
		"assisted": assisted,
		"attempts": len(facts),
		"scope": plan["summary"],
		"focus": plan["focus"],
		"full": sum(points == maximum for row in rows for _, points, maximum in row),
		"checked": sum(map(len, rows)),
	}


def on_review(doc, method=None):
	if doc.doctype == "LMS Quiz Submission":
		before = doc.get_doc_before_save()

		def scores(attempt):
			return [(r.name, r.marks, r.marks_out_of, r.graded) for r in attempt.result]

		# Updating an annotation or opening a file does not create new evidence.
		if (
			method == "on_update"
			and before
			and scores(before) == scores(doc)
			and before.review_status == doc.review_status
		):
			return
		member = doc.member
		quizzes = [doc.quiz]
	else:
		if doc.status != "Done" or not doc.has_value_changed("status"):
			return
		member = doc.student
		quizzes = [r.quiz for r in doc.requirements if r.quiz]
	if not member or frappe.flags.in_migrate or frappe.flags.in_install:
		return
	# Frappe checks the queue limit immediately, even when enqueue_after_commit
	# is true. Defer the entire call so advice can never abort the learner's save.
	frappe.db.after_commit.add(lambda: _dispatch(member, quizzes))


def _dispatch(member, quizzes):
	previous_mute = frappe.flags.mute_messages
	try:
		from lms.lms.chemedge_pdf_import import _ai_settings

		# Suppress only optional queue notices, never errors from grading itself.
		frappe.flags.mute_messages = True
		if not _ai_settings().get("api_key"):
			return
		frappe.enqueue(
			"lms.lms.study_insights.refresh", member=member, quizzes=quizzes, timeout=300, queue="long"
		)
	except Exception:
		# Never include a student's details or provider configuration in logs.
		# describe() falls back to fresh evidence on every read.
		frappe.logger("lms").warning("Study advice could not be queued. Using checked scores.")
	finally:
		frappe.flags.mute_messages = previous_mute


def refresh(member, quizzes):
	from lms.lms.chemedge_pdf_import import _ai_settings
	from lms.lms.quiz_catalog import PLACEMENT

	settings = _ai_settings()
	if not settings.get("api_key"):
		return
	groups = (
		set(frappe.get_all(PLACEMENT, filters={"quiz": ("in", quizzes)}, pluck="test_group"))
		if quizzes
		else set()
	)
	for group in sorted({"", *groups}):
		_refresh_group(member, group, settings)


def _refresh_group(member, group, settings):
	import requests

	scope = _hash([member, group])
	facts = evidence(_attempts(member, group, limit=5))
	if not any(facts):
		return
	fingerprint = _hash(facts)
	if frappe.db.exists(INSIGHT, {"scope_key": scope, "fingerprint": fingerprint}):
		return

	def chat(prompt, payload):
		response = requests.post(
			settings["url"],
			headers={"Authorization": "Bearer " + settings["api_key"]},
			json={
				"model": settings["model"],
				"temperature": 0,
				"max_tokens": 160,
				"thinking": {"type": "disabled"},
				"response_format": {"type": "json_object"},
				"messages": [
					{"role": "system", "content": prompt},
					{"role": "user", "content": json.dumps(payload)},
				],
			},
			timeout=(4, 20),
			allow_redirects=False,
		)
		response.raise_for_status()
		return response.json()["choices"][0]["message"]["content"]

	try:
		plan = _rank(facts, chat)
	except (requests.RequestException, KeyError, IndexError):
		return
	if not plan:
		return
	# No write until validation. An obsolete worker cannot publish for new facts.
	frappe.db.rollback()
	if evidence(_attempts(member, group, limit=5)) != facts:
		return
	name = frappe.db.get_value(INSIGHT, {"scope_key": scope}, "name", for_update=True)
	data = {
		"scope_key": scope,
		"fingerprint": fingerprint,
		"selection": json.dumps(plan),
		"member": member,
		"test_group": group,
	}
	if name:
		frappe.db.set_value(INSIGHT, name, data)
	else:
		frappe.get_doc({"doctype": INSIGHT, **data}).insert(ignore_permissions=True)
	frappe.db.commit()
