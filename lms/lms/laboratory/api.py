"""Only the server can turn a catalogue ID into quiz content or marks."""

import base64
import re
from contextlib import closing, contextmanager
from pathlib import Path

import frappe
from frappe.utils.html_utils import sanitize_html

from . import bank, oge, sources
from . import trainer as drills
from .protection import WRITER

ASSET = re.compile(r"asset:([0-9a-f]{64})")


@contextmanager
def _catalog(exam="ege"):
	if not sources.teacher():
		frappe.throw("Лаборатория доступна только преподавателям.", frappe.PermissionError)
	if exam not in ("ege", "oge"):
		frappe.throw("Неизвестный экзамен.")
	stem = "laboratory-oge" if exam == "oge" else "laboratory"
	path = Path(frappe.get_site_path("private", stem + ".sqlite"))
	if not path.is_file() or not path.with_name(stem + "-verified.sqlite").is_file():
		frappe.throw("Банк заданий пока не подключён.")
	with closing(bank.connect(path)) as db:
		try:
			yield db
		except drills.InsufficientQuestions as exc:
			frappe.throw(f"Для № {exc} не хватает разных заданий. Уменьшите количество или смените источник.")
		except ValueError:
			frappe.throw("Проверьте номера и повторы заданий. Для дополнения попробуйте все источники.")


@frappe.whitelist()
def catalog(exam: str = "ege"):
	with _catalog(exam) as db:
		return bank.catalog(db)


def _image(db, key):
	return db.execute("SELECT content FROM images WHERE id=?", (key,)).fetchone()[0]


def _trainer_fields(task, html):
	from lms.lms.chemedge_pdf_import import trainer_question_fields

	return trainer_question_fields(task, html, task.get("options"), task.get("written_solution"))


def _preview(db, rows, *, interactive=False):
	sources.enrich(rows)
	for entry in rows:
		prompts = bank.statements(entry["items"])
		for i, item in enumerate(entry["items"]):
			key = bank.grading(db, entry["id"], entry.get("ordinal", i), item)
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
def choices(
	slot: int,
	source: str = "",
	query: str = "",
	offset: int = 0,
	selected: str = "",
	exam: str = "ege",
	trainer: int = 0,
):
	with _catalog(exam) as db:
		result = (
			drills.choices(db, slot, source, query, offset, exam)
			if trainer
			else bank.find(db, slot, source, query, offset, selected, exam=exam)
		)
		_preview(db, result["rows"])
		return result


@frappe.whitelist()
def preview(keys: list, exam: str = "ege", trainer: int = 0):
	with _catalog(exam) as db:
		if trainer:
			return _preview(db, drills.selection(db, keys, exam), interactive=True)
		if not isinstance(keys, list) or not 1 <= len(keys) <= len(bank.layout(exam)[0]):
			raise ValueError
		rows = [bank.read(db, key) for key in keys]
		if len(rows) > 1 and any(not row["slot"] for row in rows):
			raise ValueError
		return _preview(db, rows, interactive=True)


@frappe.whitelist()
def synthesize(
	keys: list,
	source: str = "",
	exam: str = "ege",
	counts: list | None = None,
	selected_sources: list | None = None,
):
	with _catalog(exam) as db:
		if selected_sources is not None:
			if source or not isinstance(selected_sources, list) or not selected_sources:
				raise ValueError
			available = {row[0] for row in db.execute("SELECT DISTINCT source FROM entries WHERE slot>0")}
			if not all(isinstance(s, str) and s in available for s in selected_sources):
				raise ValueError
			source = set(selected_sources)
		entries = (
			drills.synthesize(db, keys, counts, source, exam)
			if counts is not None
			else bank.assemble(db, keys, source, exam=exam)
		)
		return [dict(id=e["id"], slot=e["slot"], source=e["source"]) for e in entries]


@frappe.whitelist(methods=["POST"])
def create(
	keys: list, sample: str = "", title: str = "", allow_manual: int = 0, exam: str = "ege", trainer: int = 0
):
	with _catalog(exam) as db:
		origin = "manual"
		if sample:
			entry = bank.read(db, sample)
			if keys or trainer or entry["slot"]:
				raise ValueError
			entries = [entry]
			origin = "sample"
			if exam == "oge":
				oge.validate(entry, entry["items"])
			label = "ОГЭ" if exam == "oge" else "ЕГЭ"
			title = f"{label} по химии · {entry['source']} · {entry['title']} · {frappe.utils.getdate().strftime('%d.%m.%Y')}"
		elif trainer:
			entries = drills.selection(db, keys, exam)
			origin = "trainer"
		else:
			entries = bank.assemble(db, keys, exam=exam)
		title = title.strip()
		if not title or len(title) > 140 or "<" in title or ">" in title:
			raise ValueError
		if exam == "oge":
			origin = "oge_" + origin
			for entry in entries:
				for i, item in enumerate(entry["items"]):
					key = bank.grading(db, entry["id"], entry.get("ordinal", i), item)
					if (key == {}) != (int(item["label"]) > 19):
						raise ValueError("Invalid OGE written solution")
		pending = _prepare(db, entries, allow_manual)
		if pending:
			return pending
		base = title
		index = 2
		while frappe.db.exists("LMS Quiz", {"title": title, "owner": frappe.session.user}):
			suffix = f" ({index})"
			title = base[: 140 - len(suffix)] + suffix
			index += 1
		return _insert(db, entries, title, origin)


def _prepare(db, entries, allow_manual):
	missing = [
		str(index) if "ordinal" in e else item["label"]
		for index, e in enumerate(entries, 1)
		for i, item in enumerate(e["items"])
		if bank.grading(db, e["id"], e.get("ordinal", i), item) is None
	]
	if missing and not allow_manual:
		return dict(manual=missing)


def prepare_keys(ids):
	"""Drain jobs queued by an older deployment without publishing predictions."""
	return None


def _insert(db, entries, title, origin):
	from lms.lms.quiz_ai.solve import verify_saved_key

	# The request transaction includes every question, its private images and the quiz.
	quiz = frappe.get_doc(
		dict(
			doctype="LMS Quiz",
			title=title,
			passing_percentage=100,
			duration="0" if origin.endswith("trainer") else "180" if origin.startswith("oge_") else "210",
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
			key = bank.grading(db, entry["id"], entry.get("ordinal", i), item)
			task = bank.trainer_task(key, len(quiz.questions) + 1) if key is not None else {}
			html = sanitize_html(ASSET.sub(attach, prompts[i]))
			if not html.strip() or len(html.encode()) > 65535:
				frappe.throw("Не удалось сохранить условие задания целиком.")
			fields = (
				_trainer_fields(task, html)
				if task
				else dict(doctype="LMS Question", question=html, type="User Input")
			)
			fields["marks"] = item["marks"]
			if key and fields["type"] == "User Input":
				for n, alternative in enumerate(key["answers"][1:], 2):
					fields[f"possibility_{n}"] = alternative
			question = frappe.get_doc(fields)
			if key is None:
				question.flags.manual_bank_question = WRITER
			question.insert()
			digest = bank.identity(item)
			ref = frappe.get_doc(
				dict(
					doctype="LMS Quiz Reference",
					question=question.name,
					source_token=sources.token(entry["id"], entry.get("ordinal", i), digest),
				)
			)
			if not task.get("written_solution"):
				ref.update(
					dict(
						reference=task.get("answer", ""),
						source_number=int(item["label"]) if origin.startswith("oge_") else 0,
						bank_hash=digest,
						manual_only=int(key is None),
						unordered=int(task.get("unordered", False)),
					)
				)
			ref.insert(ignore_permissions=True)
			if key:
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
