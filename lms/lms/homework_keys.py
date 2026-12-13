"""Teacher-only marking guides. Never attach these to a student-readable document.

Private payloads live in a server-only DocType, outside the File URL and archive
namespaces. Each issued copy points at the immutable original bytes.
"""

import base64
import hashlib
import os

import frappe
from frappe.core.doctype.file.utils import get_safe_file_name

from lms.lms.homework_attachments import _extension_of, _verify_bytes
from lms.lms.quiz_ai import grading, runs

KEY = "LMS Homework Key"
TEMPLATE = "LMS Homework"
LIMIT = 10 * 1024 * 1024
FIELDS = ["name", "file_name", "file_size", "digest", "source_key"]


def _scope(doctype, docname, *, write=False):
	from lms.lms.homework_api import _require_homework_access, _require_homework_teacher

	_require_homework_teacher()
	if not isinstance(docname, str) or not docname:
		frappe.throw("Укажите домашнюю работу")
	if doctype == TEMPLATE:
		_require_homework_access(docname)
		if write:
			frappe.db.get_value(TEMPLATE, docname, "name", for_update=True)
		return {"homework": docname}
	if doctype != runs.HW:
		frappe.throw("Только для домашней работы", frappe.PermissionError)
	runs._homework(docname, lock=write)
	if write and frappe.db.get_value(
		runs.RUN, {"assignment": docname, "state": ("in", runs.ACTIVE)}, "name", for_update=True
	):
		frappe.throw("Дождитесь окончания проверки, чтобы изменить ответы.")
	return {"assignment": docname}


def _rows(scope, *, lock=False):
	return frappe.db.get_values(
		KEY, scope, FIELDS, as_dict=True, order_by="creation asc, name asc", for_update=lock
	)


def assigned(assignment):
	return _rows({"assignment": assignment})


def _insert(**fields):
	# nosemgrep: lms-unjustified-ignore-permissions - authorized teacher upload or server-side assignment snapshot
	return frappe.get_doc(dict(doctype=KEY, **fields)).insert(ignore_permissions=True)


def freeze(homework, assignment):
	for row in _rows({"homework": homework}, lock=True):
		_insert(
			assignment=assignment,
			source_key=row.name,
			file_name=row.file_name,
			file_size=row.file_size,
			digest=row.digest,
		)


def _content(row):
	data = frappe.db.get_value(KEY, row.source_key or row.name, "content")
	if not data:
		raise ValueError("Missing marking guide")
	raw = base64.b64decode(data, validate=True)
	if hashlib.sha256(raw).hexdigest() != row.digest:
		raise ValueError("Marking guide changed")
	return raw


def pages(row):
	return grading.document_pages(row.file_name, _content(row))


def _public(row):
	return dict(name=row.name, file_name=row.file_name, file_size=row.file_size)


@frappe.whitelist()
def list_keys(doctype: str, docname: str):
	return [_public(row) for row in _rows(_scope(doctype, docname))]


@frappe.whitelist(methods=["POST"])
def upload(doctype: str, docname: str):
	scope = _scope(doctype, docname, write=True)
	file = frappe.request.files.get("file")
	if not file:
		frappe.throw("Выберите файл с ответами.")
	name = get_safe_file_name(os.path.basename(file.filename or ""))
	ext = _extension_of(name)
	if (
		len(name) > 140
		or not name.isprintable()
		or ext not in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt")
	):
		frappe.throw("Выберите PDF, JPG, PNG, WebP или TXT с именем до 140 символов.")
	raw = file.stream.read(LIMIT + 1)
	rows = _rows(scope, lock=True)
	if len(raw) + sum(row.file_size for row in rows) > LIMIT:
		frappe.throw("Общий размер ответов не должен превышать 10 МБ.")
	_verify_bytes(ext, raw)
	digest = hashlib.sha256(raw).hexdigest()
	if any(r.digest == digest for r in rows):
		frappe.throw("Этот файл уже прикреплён.")
	try:
		images, texts = grading.document_pages(name, raw)
	except Exception:
		frappe.throw("Не удалось прочитать файл. Проверьте формат и число страниц.")
	if not images and not any(t.strip() for t in texts):
		frappe.throw("В файле нет ответов.")
	if sum(map(len, texts)) > 50000:
		frappe.throw("Текст ответов слишком длинный. Допустимо до 50 000 символов.")
	return _public(
		_insert(
			**scope,
			file_name=name,
			file_size=len(raw),
			digest=digest,
			content=base64.b64encode(raw).decode("ascii"),
		)
	)


def _key(scope, name, *, lock=False):
	row = next((r for r in _rows(scope, lock=lock) if r.name == name), None)
	if not row:
		frappe.throw("Нет доступа к файлу ответов", frappe.PermissionError)
	return row


@frappe.whitelist()
def download(doctype: str, docname: str, key: str):
	row = _key(_scope(doctype, docname), key)
	frappe.local.response.update(
		filename=row.file_name,
		filecontent=_content(row),
		type="download",
		display_content_as="attachment",
		content_type="application/octet-stream",
	)


@frappe.whitelist(methods=["POST"])
def remove(doctype: str, docname: str, key: str):
	row = _key(_scope(doctype, docname, write=True), key, lock=True)
	if row.source_key:
		frappe.db.delete(KEY, {"name": row.name})
		# A removed template key lives only as long as a frozen copy needs it.
		original = frappe.db.get_value(
			KEY, row.source_key, ["name", "homework"], as_dict=True, for_update=True
		)
		if not original or original.homework:
			return
		key = original.name
	if frappe.db.get_value(KEY, {"source_key": key}, "name", for_update=True):
		frappe.db.set_value(KEY, key, "homework", None)
	else:
		frappe.db.delete(KEY, {"name": key})
