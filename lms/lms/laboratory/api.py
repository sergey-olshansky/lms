"""Only the server can turn a catalogue ID into quiz content or marks."""

import base64
import re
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
	if not path.is_file():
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


def _preview(db, rows):
	for entry in rows:
		for item in entry["items"]:
			item["html"] = ASSET.sub(
				lambda m: "data:image/png;base64," + base64.b64encode(_image(db, m[1])).decode(), item["html"]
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
		return _preview(db, rows)


@frappe.whitelist()
def synthesize(keys: list, source: str = ""):
	with _catalog() as db:
		return [dict(id=e["id"], slot=e["slot"], source=e["source"]) for e in bank.assemble(db, keys, source)]


@frappe.whitelist(methods=["POST"])
def create(keys: list, sample: str = "", title: str = ""):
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
		base = title
		index = 2
		while frappe.db.exists("LMS Quiz", {"title": title, "owner": frappe.session.user}):
			suffix = f" ({index})"
			title = base[: 140 - len(suffix)] + suffix
			index += 1
		return _insert(db, entries, title, origin)


def _insert(db, entries, title, origin):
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
		for item in entry["items"]:
			html = sanitize_html(ASSET.sub(attach, item["html"]))
			if not html.strip() or len(html.encode()) > 65535:
				frappe.throw("Не удалось сохранить условие задания целиком.")
			# The bank does not guarantee a verified answer for this exact ordering.
			question = frappe.get_doc(
				dict(doctype="LMS Question", type="Open Ended", question=html, marks=item["marks"])
			)
			question.insert()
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
