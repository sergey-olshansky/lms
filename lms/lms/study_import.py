"""Private, expiring GLM previews. Only the teacher's explicit confirmation writes results."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from datetime import date
from pathlib import Path

import frappe
import requests
from frappe.rate_limiter import rate_limit

from lms.lms import study_documents as documents
from lms.lms import study_progress as progress
from lms.lms.homework_api import _require_homework_teacher
from lms.lms.homework_attachments import _verify_bytes
from lms.lms.quiz_ai import client

RESULT = "LMS Study Result"
EXPIRED = "Черновик недоступен. Загрузите файл заново."
DUPLICATE = "Такая работа у ученика за эту дату уже есть. Исключите повтор или уточните название."


def _key(token):
	if not re.fullmatch("[a-f0-9]{32}", token):
		frappe.throw(EXPIRED)
	return f"study-import:{frappe.session.user}:{token}"


def _state(token):
	state = frappe.cache.get_value(_key(token), expires=True, use_local_cache=False)
	if not state:
		frappe.throw(EXPIRED)
	return state


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=15, seconds=3600, ip_based=False, user_based=True)
def upload():
	_require_homework_teacher()
	file = frappe.request.files.get("file")
	ext = Path(file.filename or "").suffix.lower() if file else ""
	if ext not in documents.EXTENSIONS:
		frappe.throw("Выберите XLSX, DOCX, PDF, CSV, TXT, JPG, PNG или WebP.")
	raw = file.stream.read(documents.MAX_BYTES + 1)
	if not raw or len(raw) > documents.MAX_BYTES:
		frappe.throw("Выберите непустой файл до 10 МБ.")
	_verify_bytes(ext, raw)
	if not client.settings().get("api_key"):
		frappe.throw("На сервере не настроен доступ к GLM.")
	token = secrets.token_hex(16)
	key = _key(token)
	# Keep file bytes out of File, job arguments, result logs and client responses.
	frappe.cache.set_value(key, {"status": "pending"}, expires_in_sec=720)
	frappe.cache.set_value(key + ":file", (ext, raw), expires_in_sec=720)
	try:
		frappe.enqueue(
			"lms.lms.study_import.parse", token=token, deadline=time.time() + 600, queue="long", timeout=720
		)
	except Exception:
		frappe.cache.delete_value([key, key + ":file"])
		raise
	return {"token": token}


def _text(value, size):
	return " ".join(value.split())[:size] if isinstance(value, str) else ""


def _number(value):
	return (
		value if type(value) in (float, int) and 0 <= value <= 100000 and round(value, 2) == value else None
	)


def _preview(result):
	rows = result.get("works")
	if not isinstance(rows, list) or not rows:
		return {
			"status": "error",
			"error": _text(result.get("warning"), 300) or "В файле не найдены результаты работ.",
		}
	if len(rows) > documents.MAX_WORKS:
		raise ValueError
	works = []
	for row in rows:
		cells = row.get("cells") or []
		if not isinstance(cells, list) or len(cells) > documents.MAX_CELLS:
			raise ValueError
		works.append(
			{
				"source": _text(row.get("source"), 80),
				"work_maximum": _number(row.get("work_maximum")),
				"student": _text(row.get("student"), 140),
				"title": _text(row.get("title"), 140),
				"date": _text(row.get("date"), 10),
				"warning": _text(row.get("warning"), 300),
				"score": _number(row.get("score")),
				"maximum": _number(row.get("maximum")),
				"cells": [
					{
						"source": _text(c.get("source"), 12),
						"n": _number(c.get("n")),
						"marks": _number(c.get("marks")),
						"maximum": _number(c.get("maximum")),
					}
					for c in cells
				],
			}
		)
	return {"status": "ready", "works": works, "warning": _text(result.get("warning"), 300)}


def parse(token, deadline):
	key = _key(token)
	source = frappe.cache.get_value(key + ":file", expires=True)
	if not source:
		return
	frappe.cache.delete_value(key + ":file")
	try:
		_require_homework_teacher()
		result = documents.extract(*source, deadline=deadline)
		state = _preview(result)
	except (requests.RequestException, TimeoutError, client.ProviderStopped, client.StreamInterrupted):
		state = {"status": "error", "error": "GLM не завершила разбор. Попробуйте ещё раз."}
	except Exception:
		state = {
			"status": "error",
			"error": "Не удалось разобрать файл. Проверьте формат или разделите документ на части.",
		}
	frappe.cache.set_value(key, state, expires_in_sec=3600)


def _students():
	# Same scope as Statistics, including inactive learners. No roster goes to GLM.
	return frappe.db.sql(
		"SELECT name,full_name FROM ("
		+ progress._ELIGIBLE.format(scope="")
		+ ") eligible ORDER BY full_name,name",
		{"staff": tuple(progress.STAFF)},
		as_dict=True,
	)


@frappe.whitelist(methods=["POST"])
def preview(token: str):
	_require_homework_teacher()
	state = _state(token)
	if state["status"] == "ready":
		return {**state, "students": _students(), "groups": progress._groups(), "today": frappe.utils.today()}
	return state


def _points(score, maximum):
	if _number(score) is None or _number(maximum) is None or not 0 <= score <= maximum or maximum <= 0:
		frappe.throw("Проверьте баллы и максимум. Допустимо до двух знаков после запятой.")


def _checked(row, students):
	if not isinstance(row, dict) or not isinstance(row.get("member"), str) or row["member"] not in students:
		frappe.throw("Выберите активного ученика из списка.")
	member = row["member"]
	title = _text(row.get("title"), 141)
	if not title or len(title) > 140 or re.search(r"[<>\x00-\x1f]", title):
		frappe.throw("Укажите название работы до 140 символов без разметки.")
	try:
		taken = date.fromisoformat(row["date"])
		if taken.isoformat() != row["date"] or taken.year < 1000 or taken.isoformat() > frappe.utils.today():
			raise ValueError
	except (KeyError, TypeError, ValueError):
		frappe.throw("Проверьте дату работы. Она не может быть в будущем.")
	data = row.get("cells")
	if not isinstance(data, list) or len(data) > documents.MAX_CELLS:
		frappe.throw("В одной работе допустимо до 100 заданий.")
	cells = {}
	for cell in data:
		n = cell.get("n") if isinstance(cell, dict) else None
		if type(n) is not int or not 1 <= n <= 500 or n in cells:
			frappe.throw("Укажите разные номера заданий от 1 до 500.")
		_points(cell.get("marks"), cell.get("maximum"))
		cells[n] = {"n": n, "marks": cell["marks"], "maximum": cell["maximum"]}
	items = [cells[n] for n in sorted(cells)]
	if items:
		score = round(sum(c["marks"] for c in items), 2)
		graded_maximum = round(sum(c["maximum"] for c in items), 2)
		# A partially graded exam can still have a fixed full-paper maximum.
		maximum = row.get("work_maximum", graded_maximum)
		_points(graded_maximum, maximum)
	else:
		score, maximum = row.get("score"), row.get("maximum")
		_points(score, maximum)
	identity = json.dumps([member, taken.isoformat(), title.casefold()])
	return {
		"result_key": hashlib.sha256(identity.encode()).hexdigest(),
		"member": member,
		"title": title,
		"taken_on": taken,
		"score": score,
		"maximum": maximum,
		"checked": len(items),
		"correct": sum(c["marks"] == c["maximum"] for c in items),
		"cells": json.dumps(items),
	}


@frappe.whitelist(methods=["POST"])
def confirm(token: str, works: list, group: str = ""):
	from lms.lms.study_insights import _notify

	_require_homework_teacher()
	state = _state(token)
	if state["status"] != "ready" or not 1 <= len(works) <= len(state["works"]):
		frappe.throw("Сначала проверьте распознанные работы.")
	if group and group not in {g.name for g in progress._groups()}:
		frappe.throw("Выберите доступную группу тестов.")
	students = {s.name for s in _students()}
	rows = [_checked(row, students) for row in works]
	keys = [row["result_key"] for row in rows]
	seen = set(frappe.get_all(RESULT, filters={"result_key": ("in", keys)}, pluck="result_key"))
	for index, key in enumerate(keys, 1):
		if key in seen:
			frappe.throw(f"Повтор среди выбранных работ, № {index}. {DUPLICATE}")
		seen.add(key)
	# Frappe commits the POST as a unit. The unique index also guards simultaneous requests.
	for row in rows:
		try:
			# nosemgrep: lms-unjustified-ignore-permissions - teacher-only, roster and all marks validated above
			frappe.get_doc({"doctype": RESULT, **row, "test_group": group or None}).insert(
				ignore_permissions=True
			)
		except (frappe.UniqueValidationError, frappe.DuplicateEntryError):
			frappe.throw(DUPLICATE)
	for student in {row["member"] for row in rows}:
		_notify(student)
	key = _key(token)
	frappe.db.after_commit.add(lambda: frappe.cache.delete_value(key))
	return {"imported": len(rows)}
