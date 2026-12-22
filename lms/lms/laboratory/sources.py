"""Private publisher index. Never embed provenance in the stored question or its controls."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from .answers import identity

PUBLISHERS = frozenset(
	{
		"100points.ru",
		"bank-zadaniy.webium.ru",
		"chem-ege.sdamgia.ru",
		"chem-oge.sdamgia.ru",
		"doc.fipi.ru",
		"drive.google.com",
		"dwln.alleng.me",
		"ege.fipi.ru",
		"reknow.ru",
		"stepenin.ru",
		"ucthat-v-skole.ru",
		"vpr-ege.ru",
		"www.vpr-ege.ru",
	}
)


def valid_url(url):
	if not isinstance(url, str) or re.search(r"[\s\\\x00-\x1f\x7f]", url):
		return False
	try:
		parts = urlsplit(url)
	except ValueError:
		return False
	return parts.scheme == "https" and parts.netloc in PUBLISHERS


def canonical(prompt):
	prompt = re.sub(r"<br */?>", "<br>", prompt)
	# A File rename may append a suffix. Keep the whole content digest and every option.
	prompt = re.sub(r"/private/files/chem-([0-9a-f]{64})(?:_[A-Za-z0-9]+)?[.]png", r"asset:\1", prompt)
	return re.sub(r"(<img [^>]+?)[ ]*/?>", r"\1>", prompt).strip()


def prompt_hash(prompt):
	return hashlib.sha256(canonical(prompt).encode()).hexdigest()


def teacher():
	import frappe

	return frappe.session.user != "Guest" and "Course Creator" in frappe.get_roles()


def token(entry, ordinal, digest):
	"""Opaque occurrence ID, including position for shared tasks and the exact statement version."""
	return hashlib.sha256(json.dumps([entry, ordinal, digest]).encode()).hexdigest()


@contextmanager
def _index():
	import frappe

	path = Path(frappe.get_site_path("private", "laboratory-sources.sqlite"))
	if not path.is_file():
		yield None
		return
	with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
		yield db


def _link(db, target, key, origin=None, prompt=None):
	if key:
		rows = db.execute("SELECT url, label FROM links WHERE token=?", (key,))
	else:
		# Legacy copies have no occurrence ID. Never guess between different publishers.
		rows = db.execute(
			"SELECT DISTINCT url, label FROM links WHERE origin=? AND prompt=?", (origin, prompt_hash(prompt))
		)
	matches = rows.fetchmany(2)
	if len(matches) == 1 and valid_url(matches[0][0]):
		target["source_link"] = {"url": matches[0][0], "label": matches[0][1]}


def enrich(rows):
	"""Called by teacher previews before the statement HTML is transformed."""
	import frappe

	if not rows or not teacher():
		return
	try:
		with _index() as db:
			if db:
				for entry in rows:
					for ordinal, item in enumerate(entry["items"]):
						_link(db, item, token(entry["id"], entry.get("ordinal", ordinal), identity(item)))
	except sqlite3.Error:
		frappe.logger("lms").warning("Cannot read laboratory source index", exc_info=True)


def enrich_saved(meta):
	"""Add links only to teacher metadata, never to the shared quiz or submission response."""
	import frappe

	if not meta or not teacher():
		return
	try:
		with _index() as db:
			if not db:
				return
			rows = frappe.db.sql(
				"""SELECT DISTINCT item.question, quiz.laboratory_origin, qr.source_token,
				IF(COALESCE(qr.source_token, '') = '', q.question, NULL)
				FROM `tabLMS Quiz Question` item
				JOIN `tabLMS Quiz` quiz ON quiz.name = item.parent
				JOIN `tabLMS Question` q ON q.name = item.question
				LEFT JOIN `tabLMS Quiz Reference` qr ON qr.question = item.question
				WHERE item.question IN %s AND item.parenttype = 'LMS Quiz'
				AND quiz.laboratory_origin IN ('sample', 'manual', 'oge_sample', 'oge_manual', 'trainer', 'oge_trainer')""",
				(tuple(meta),),
			)
			for name, origin, key, prompt in rows:
				_link(db, meta[name], key, origin, prompt)
	except sqlite3.Error:
		frappe.logger("lms").warning("Cannot read laboratory source index", exc_info=True)
