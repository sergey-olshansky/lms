"""Only the server can turn a catalogue ID into quiz content or marks."""

import base64
import hashlib
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

import frappe
from frappe.utils.html_utils import sanitize_html

from . import bank
from .protection import WRITER

ASSET = re.compile(r"asset:([0-9a-f]{64})")


@contextmanager
def _catalog():
	if frappe.session.user == "Guest" or "Course Creator" not in frappe.get_roles():
		frappe.throw("Лаборатория доступна только преподавателям.", frappe.PermissionError)
	path = Path(frappe.get_site_path("private", "laboratory.sqlite"))
	if not path.is_file() or not path.with_name("laboratory-keys.sqlite").is_file():
		frappe.throw("Банк заданий пока не подключён.")
	with closing(bank.connect(path)) as db:
		try:
			yield db
		except ValueError:
			frappe.throw("Проверьте номера и повторы заданий. Для дополнения попробуйте все источники.")


@frappe.whitelist()
def catalog():
	with _catalog() as db:
		return bank.catalog(db)


def _image(db, key):
	return db.execute("SELECT content FROM images WHERE id=?", (key,)).fetchone()[0]


def _trainer_fields(task, html):
	from lms.lms.chemedge_pdf_import import trainer_question_fields

	return trainer_question_fields(task, html, task.get("options"), task.get("written_solution"))


def _preview(db, rows, *, interactive=False):
	for entry in rows:
		prompts = bank.statements(entry["items"])
		for i, item in enumerate(entry["items"]):
			key = bank.grading(db, entry["id"], i, item)
			item["mode"] = (
				"pending" if key is None else "written" if not key else "choices" if key["count"] else "input"
			)
			if interactive and key is not None:
				fields = _trainer_fields(bank.trainer_task(key, i + 1), "")
				# Only the public controls. Never return grading fields or reference answers.
				item["controls"] = {
					name: value
					for name, value in fields.items()
					if name in ("type", "multiple") or re.fullmatch(r"option_\d+", name)
				}
			item.pop("picture", None)
			item["html"] = ASSET.sub(
				lambda m: "data:image/png;base64," + base64.b64encode(_image(db, m[1])).decode(), prompts[i]
			)
	return rows


@frappe.whitelist()
def choices(slot: int, source: str = "", query: str = "", offset: int = 0, selected: str = ""):
	with _catalog() as db:
		result = bank.find(db, slot, source, query, offset, selected)
		_preview(db, result["rows"])
		return result


@frappe.whitelist()
def preview(keys: list):
	with _catalog() as db:
		if not isinstance(keys, list) or not 1 <= len(keys) <= len(bank.SLOTS):
			raise ValueError
		rows = [bank.read(db, key) for key in keys]
		if len(rows) > 1 and any(not row["slot"] for row in rows):
			raise ValueError
		return _preview(db, rows, interactive=True)


@frappe.whitelist()
def synthesize(keys: list, source: str = ""):
	with _catalog() as db:
		return [dict(id=e["id"], slot=e["slot"], source=e["source"]) for e in bank.assemble(db, keys, source)]


@frappe.whitelist(methods=["POST"])
def create(keys: list, sample: str = "", title: str = "", waiting: int = 0):
	with _catalog() as db:
		origin = "manual"
		if sample:
			entry = bank.read(db, sample)
			if keys or entry["slot"]:
				raise ValueError
			entries = [entry]
			origin = "sample"
			title = f"ЕГЭ по химии · {entry['source']} · {entry['title']} · {frappe.utils.getdate().strftime('%d.%m.%Y')}"
		else:
			entries = bank.assemble(db, keys)
		title = title.strip()
		if not title or len(title) > 140 or "<" in title or ">" in title:
			raise ValueError
		pending = _prepare(db, entries, waiting)
		if pending:
			return pending
		base = title
		index = 2
		while frappe.db.exists("LMS Quiz", {"title": title, "owner": frappe.session.user}):
			suffix = f" ({index})"
			title = base[: 140 - len(suffix)] + suffix
			index += 1
		return _insert(db, entries, title, origin)


def _prepare(db, entries, waiting):
	from frappe.utils.background_jobs import is_job_enqueued

	missing = [
		item["label"]
		for e in entries
		for i, item in enumerate(e["items"])
		if bank.grading(db, e["id"], i, item) is None
	]
	if not missing:
		return None
	ids = [e["id"] for e in entries]
	job_id = "lab-keys-" + hashlib.sha256(json.dumps(ids).encode()).hexdigest()
	if not is_job_enqueued(job_id):
		if waiting:
			frappe.throw(
				"Не удалось подтвердить ответы для № "
				+ ", ".join(map(str, missing))
				+ ". Состав сохранён на странице. Повторите проверку."
			)
		frappe.enqueue(
			"lms.lms.laboratory.api.prepare_keys",
			queue="long",
			job_id=job_id,
			deduplicate=True,
			timeout=1800,
			ids=ids,
		)
	return dict(pending=len(missing), total=sum(len(e["items"]) for e in entries))


def prepare_keys(ids):
	"""Resolve teacher selections without waiting for the offline sweep."""
	from lms.lms.quiz_ai import client

	from .solving import run

	path = Path(frappe.get_site_path("private", "laboratory-keys.sqlite")).resolve()
	with (
		_catalog() as db,
		closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=30)) as writer,
	):
		entries = [(key, json.dumps(bank.read(db, key)["items"], ensure_ascii=False)) for key in ids]
		config = client.settings()
		run(db, writer, config, entries, workers=2, passes=5)
		# A fresh independent tie-breaker on a retry after the bulk passes.
		for entry, raw in entries:
			for item in json.loads(raw):
				key = bank.identity(item)
				if writer.execute("select 1 from keys where hash=?", (key,)).fetchone():
					continue
				last = (
					writer.execute("select max(pass) from attempts where hash=?", (key,)).fetchone()[0] or 0
				)
				if last >= 5:
					run(
						db,
						writer,
						config,
						[(entry, json.dumps([item]))],
						workers=1,
						start=last + 1,
						passes=last + 1,
					)


def _insert(db, entries, title, origin):
	from lms.lms.quiz_ai.solve import verify_saved_key

	# The request transaction includes every question, its private images and the quiz.
	quiz = frappe.get_doc(
		dict(
			doctype="LMS Quiz",
			title=title,
			passing_percentage=100,
			duration="210",
			show_answers=0,
			shuffle_questions=0,
		)
	)
	quiz.flags.from_laboratory = WRITER
	quiz.laboratory_origin = origin
	quiz.insert()
	urls = {}

	def attach(match):
		key = match[1]
		if key not in urls:
			file = frappe.get_doc(
				dict(
					doctype="File",
					file_name=f"chem-{key}.png",
					content=_image(db, key),
					is_private=1,
					attached_to_doctype="LMS Quiz",
					attached_to_name=quiz.name,
				)
			)
			file.insert(ignore_permissions=True)
			urls[key] = file.file_url
		return urls[key]

	for entry in entries:
		prompts = bank.statements(entry["items"])
		for i, item in enumerate(entry["items"]):
			key = bank.grading(db, entry["id"], i, item)
			if key is None:
				frappe.throw(f"Задание №{item['label']} ещё не прошло проверку ключа.")
			task = bank.trainer_task(key, len(quiz.questions) + 1)
			html = sanitize_html(ASSET.sub(attach, prompts[i]))
			if not html.strip() or len(html.encode()) > 65535:
				frappe.throw("Не удалось сохранить условие задания целиком.")
			fields = _trainer_fields(task, html)
			fields["marks"] = item["marks"]
			if fields["type"] == "User Input":
				for n, alternative in enumerate(key["answers"][1:], 2):
					fields[f"possibility_{n}"] = alternative
			question = frappe.get_doc(fields)
			question.insert()
			if not task.get("written_solution"):
				frappe.get_doc(
					dict(
						doctype="LMS Quiz Reference",
						question=question.name,
						reference=task["answer"],
						unordered=int(task["unordered"]),
					)
				).insert(ignore_permissions=True)
				verify_saved_key(question, task)
			quiz.append(
				"questions",
				dict(
					question=question.name,
					question_detail=question.question,
					type=question.type,
					marks=item["marks"],
				),
			)
	quiz.save()
	group = frappe.db.get_value("LMS Test Placement", {"quiz": quiz.name}, "test_group")
	return {"name": quiz.name, "group": group, "title": quiz.title}
