import io
import json
import time
import zipfile
from unittest import TestCase
from unittest.mock import patch

import frappe
from openpyxl import Workbook
from PIL import Image

from lms.lms import study_documents as documents
from lms.lms import study_import as imports
from lms.lms import study_progress as progress
from lms.lms.test_homework_quiz_files import HomeworkQuizFilesBase, _multipart


def _matrix_book(*, transpose=False, count=2):
	book = Workbook()
	book.active.title = "Результаты"
	rows = [
		["№", "Макс.", *[f"Работа {i + 1}" for i in range(count)], "Прогноз", "Пусто"],
		[None, None, *(["10.12.2025"] * count), None, "11.12.2025"],
		[1, 1, 0, 2, *([1] * (count - 2)), 1, "Отмена"],
		[2, 2, None, "?", *([2] * (count - 2)), 2, None],
		[3, 3, 3, 0, *([0] * (count - 2)), 3, None],
		["Итого", 6, 3, 2, *([3] * (count - 2)), 6, None],
		["По шкале", 100, 50, 40, *([50] * (count - 2)), 100, None],
	]
	for row in zip(*rows, strict=True) if transpose else rows:
		book.active.append(row)
	book.create_sheet("План").append(["Не включать в результаты"])
	book.create_sheet("Черновики").sheet_state = "hidden"
	buf = io.BytesIO()
	book.save(buf)
	return buf.getvalue()


def _mapping():
	return {"tables": [{"id": 1, "title": 1, "student": None, "total": 6}]}


class TestDocuments(TestCase):
	def test_word_excel_and_text_keep_table_positions(self):
		out = io.BytesIO()
		book = Workbook()
		book.active.append(["Задание", None, 0, 3])
		book.active["A2"] = 0.875
		book.active["A2"].number_format = "0.0%"
		book.create_sheet("Решения").append(["Не отправлять"])
		book["Решения"].sheet_state = "hidden"
		book.save(out)
		text = documents.read_document(".xlsx", out.getvalue())[0]["text"]
		self.assertIn("Задание\t\t0\t3", text)
		self.assertNotIn("Решения", text)
		self.assertIn("87.5%", text)
		out = io.BytesIO()
		with zipfile.ZipFile(out, "w") as archive:
			archive.writestr(
				"word/document.xml",
				'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
				"<w:body><w:p><w:r><w:t>Химия</w:t></w:r></w:p><w:tbl><w:tr>"
				"<w:tc><w:p><w:r><w:t>Тест</w:t></w:r></w:p></w:tc><w:tc/>"
				"<w:tc><w:p><w:r><w:t>0</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>",
			)
		self.assertEqual(documents.read_document(".docx", out.getvalue())[0]["text"], "Химия\nТест\t\t0\n")
		for ext, encoding in ((".txt", "utf-8-sig"), (".csv", "cp1251")):
			self.assertEqual(
				documents.read_document(ext, "Ученик;0".encode(encoding)), ({"text": "Ученик;0"}, [])
			)
		for raw in (b"", b"\0doc", b"x" * (documents.MAX_TEXT + 1)):
			with self.assertRaises(ValueError):
				documents.read_document(".txt", raw)

	def test_matrix_uses_source_cells_in_both_orientations(self):
		for transpose in (False, True):
			with (
				patch.object(documents.client, "settings", return_value={}),
				patch.object(documents.client, "ask", return_value=_mapping()) as ask,
			):
				result = documents.extract(".xlsx", _matrix_book(transpose=transpose), deadline=100)
			ask.assert_called_once()
			payload = ask.call_args.args[2]
			self.assertEqual(set(payload), {"tables"})
			self.assertNotIn("?", str(payload))
			self.assertNotIn("План", str(payload))
			self.assertIn("План", result["warning"])
			self.assertNotIn("Черновики", result["warning"])
			self.assertIn("B5" if transpose else "E2", result["warning"])
			first, second = imports._preview(result)["works"]
			self.assertEqual((first["date"], first["title"], first["score"]), ("2025-12-10", "Работа 1", 3))
			self.assertEqual([c["marks"] for c in first["cells"]], [0, 3])
			self.assertEqual(first["work_maximum"], 6)
			self.assertEqual([c["marks"] for c in second["cells"]], [2, None, 0])
			self.assertEqual(second["cells"][0]["source"], "C4" if transpose else "D3")

	def test_matrix_requires_complete_bounded_mapping_and_keeps_limits(self):
		raw = _matrix_book()
		with (
			patch.object(documents.client, "settings", return_value={}),
			patch.object(documents.client, "ask") as ask,
		):
			for invalid in ({"id": True}, {"title": 3}, {"student": 1}, {"total": 7}, {"total": 999}):
				bad = _mapping()
				bad["tables"][0].update(invalid)
				ask.return_value = bad
				with self.assertRaises(ValueError):
					documents.extract(".xlsx", raw, deadline=100)
			ask.return_value = _mapping()
			result = documents.extract(".xlsx", _matrix_book(count=51), deadline=100)
			self.assertFalse(result["works"])
			self.assertIn("50", result["warning"])

	def test_small_non_matrix_workbook_keeps_general_prompt(self):
		out = io.BytesIO()
		book = Workbook()
		book.active.append(["Работа", "Результат"])
		book.active.append(["Зачёт", "5/6"])
		book.save(out)
		with (
			patch.object(documents.client, "settings", return_value={}),
			patch.object(documents.client, "ask", return_value={"works": []}) as ask,
		):
			documents.extract(".xlsx", out.getvalue(), deadline=100)
		self.assertEqual(ask.call_args.args[1], documents.PROMPT)
		self.assertIn("Зачёт", ask.call_args.args[2]["text"])

	def test_photos_and_pdf_are_rendered(self):
		for ext, fmt in ((".jpg", "JPEG"), (".png", "PNG"), (".webp", "WEBP"), (".pdf", "PDF")):
			out = io.BytesIO()
			Image.new("RGB", (50, 50), "white").save(out, fmt)
			data, pages = documents.read_document(ext, out.getvalue())
			self.assertFalse(data)
			self.assertTrue(pages[0].startswith("data:image/jpeg;base64,"))


class TestStudyImport(HomeworkQuizFilesBase):
	def setUp(self):
		super().setUp()
		frappe.set_user(self.teacher.name)
		self.work = {
			"member": self.student.name,
			"date": frappe.utils.today(),
			"title": "Вариант 2",
			"cells": [{"n": 7, "marks": 0, "maximum": 3}, {"n": 2, "marks": 2, "maximum": 2}],
		}
		self.summary = {**self.work, "title": "Устный зачёт", "cells": [], "score": 6.5, "maximum": 10}

	def _start(self):
		with (
			patch.object(frappe, "enqueue") as enqueue,
			patch.object(imports.client, "settings", return_value={"api_key": "test"}),
			_multipart("test.csv", b"name,0"),
		):
			token = imports.upload()["token"]
		self.assertNotIn(b"name,0", enqueue.call_args.kwargs.values())
		key = imports._key(token)
		self.addCleanup(frappe.cache.delete_value, [key, key + ":file"])
		return token

	def _ready(self):
		token = self._start()
		with patch.object(documents.client, "ask", return_value={"works": [self.work, self.summary]}) as ask:
			imports.parse(token, time.time() + 60)
		self.assertEqual(ask.call_args.args[2], {"text": "name,0"})
		self.assertIsNone(frappe.cache.get_value(imports._key(token) + ":file"))
		return token

	def test_confirm_uses_edits_and_integrates_without_submitting_a_quiz(self):
		from lms.lms.quiz_catalog import save_group

		frappe.set_user("Administrator")
		group = save_group("Импорт " + frappe.generate_hash(length=8))
		frappe.set_user(self.teacher.name)
		token = self._ready()
		draft = imports.preview(token)
		self.assertEqual(draft["works"][0]["cells"][0]["marks"], 0)
		self.assertNotIn("member", draft["works"][0])
		self.assertFalse(progress.progress(self.student.name)["attempts"])
		self.work["cells"][0]["marks"] = 1.5
		self.work.update(score=100, maximum=100, title="Проверено")
		self.assertEqual(imports.confirm(token, [self.work, self.summary], group), {"imported": 2})
		data = progress.progress(self.student.name, group=group)
		self.assertEqual(len(data["attempts"]), 2)
		attempt = next(a for a in data["attempts"] if a.cells)
		self.assertEqual(
			(attempt.method, attempt.title, attempt.score, attempt.maximum), ("imported", "Проверено", 3.5, 5)
		)
		self.assertFalse(attempt.can_review)
		self.assertEqual([c["n"] for c in attempt.cells], [2, 7])
		self.assertEqual(data["summary"]["focus"][0]["n"], 7)
		student = next(s for s in progress.roster(group=group)["students"] if s.name == self.student.name)
		self.assertEqual((student.rating, student.test_count), (50, 1))
		self.assertFalse(frappe.db.exists(progress.SUBMISSION, {"member": self.student.name}))
		with self.assertRaises(frappe.ValidationError):
			imports.confirm(token, [self.work], group)
		frappe.set_user(self.student.name)
		self.assertEqual(len(progress.progress()["attempts"]), 2)
		frappe.set_user(self.outsider.name)
		self.assertFalse(progress.progress()["attempts"])

	def test_excel_review_keeps_whole_maximum_without_grading_blanks(self):
		with (
			patch.object(frappe, "enqueue"),
			patch.object(imports.client, "settings", return_value={"api_key": "test"}),
			_multipart("example.xlsx", _matrix_book()),
		):
			token = imports.upload()["token"]
		with patch.object(documents.client, "ask", return_value=_mapping()):
			imports.parse(token, time.time() + 60)
		first, second = imports.preview(token)["works"]
		first["member"] = second["member"] = self.student.name
		for bad in (None, 0, 3, 6.123, 100001, "6"):
			with self.assertRaises(frappe.ValidationError):
				imports.confirm(token, [{**first, "work_maximum": bad}])
		with self.assertRaises(frappe.ValidationError):
			imports.confirm(token, [first, second])
		self.assertFalse(frappe.db.exists(imports.RESULT, {"member": self.student.name}))
		second["cells"][0]["marks"] = 1
		second["cells"].pop(1)
		self.assertEqual(imports.confirm(token, [first, second]), {"imported": 2})
		rows = sorted(progress._attempts(self.student.name), key=lambda r: r.title)
		self.assertEqual([(r.score, r.maximum, r.checked) for r in rows], [(3, 6, 2), (1, 6, 2)])
		self.assertEqual([c["n"] for c in rows[0].cells], [1, 3])

	def test_many_works_from_two_sheets_only_send_headers_and_save_together(self):
		book = Workbook()
		for offset, count, sheet in [(0, 17, book.active), (17, 20, book.create_sheet())]:
			sheet.append(["№", "Макс.", *[f"Работа {offset + i}" for i in range(count)]])
			sheet.append([None, None, *(["10.12.2025"] * count)])
			for n in range(1, 35):
				sheet.append([n, 2, *([None if n == 4 else 1] * count)])
			sheet.append(["Сумма", 68, *([33] * count)])
		buf = io.BytesIO()
		book.save(buf)
		with (
			patch.object(frappe, "enqueue"),
			patch.object(imports.client, "settings", return_value={"api_key": "test"}),
			_multipart("example.xlsx", buf.getvalue()),
		):
			token = imports.upload()["token"]
		plans = [{"id": i, "title": 1, "student": None, "total": 37} for i in (2, 1)]
		with patch.object(documents.client, "ask", return_value={"tables": plans}) as ask:
			imports.parse(token, time.time() + 60)
		ask.assert_called_once()
		self.assertLess(len(json.dumps(ask.call_args.args[2])), 1000)
		draft = imports.preview(token)
		works = draft["works"]
		self.assertEqual(len(works), 37)
		self.assertEqual(works[0]["title"], "Работа 0")
		for work in works:
			work["member"] = self.student.name
		self.assertEqual(imports.confirm(token, works), {"imported": 37})
		rows = progress._attempts(self.student.name, limit=50)
		self.assertEqual(len(rows), 37)
		self.assertTrue(all((r.score, r.maximum, r.checked) == (33, 68, 33) for r in rows))

	def test_preview_and_write_permissions_expiry_and_failure(self):
		token = self._start()
		self.assertEqual(imports.preview(token), {"status": "pending"})
		with self.assertRaises(frappe.ValidationError):
			imports.confirm(token, [self.work])
		frappe.set_user(self.student.name)
		for fn, args in (
			(imports.upload, ()),
			(imports.preview, (token,)),
			(imports.confirm, (token, [self.work])),
		):
			with self.assertRaises(frappe.PermissionError):
				fn(*args)
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.ValidationError):
			imports.preview(token)
		frappe.set_user(self.teacher.name)
		with patch.object(documents, "extract", side_effect=TimeoutError("secret")):
			imports.parse(token, time.time() + 1)
		self.assertNotIn("secret", json.dumps(imports.preview(token)))
		self.assertEqual(imports.preview(token)["status"], "error")
		with self.assertRaises(frappe.ValidationError):
			imports.confirm(token, [self.work])
		frappe.cache.delete_value(imports._key(token))
		with self.assertRaises(frappe.ValidationError):
			imports.preview(token)

	def test_bad_file_and_bad_batch_never_partially_save(self):
		for name, content in (("x.pdf", b"no"), ("x.txt", b""), ("x.exe", b"abc")):
			with _multipart(name, content), self.assertRaises(frappe.ValidationError):
				imports.upload()
		token = self._ready()
		for bad in (
			{"member": self.teacher.name},
			{"member": ["!=", ""]},
			{"title": ""},
			{"date": "2025-02-29"},
			{"date": "2999-01-01"},
			{"cells": []},
			{"cells": self.work["cells"] * 2},
			{"cells": [{"n": True, "marks": 0, "maximum": 1}]},
			{"cells": [{"n": 1, "marks": 1.1, "maximum": 1}]},
			{"cells": [{"n": 1, "marks": -1, "maximum": 1}]},
			{"cells": [{"n": 1, "marks": None, "maximum": 1}]},
			{"cells": [{"n": 1, "marks": 0, "maximum": 0}]},
			{"title": self.summary["title"]},
		):
			with self.subTest(bad=bad), self.assertRaises(frappe.ValidationError):
				imports.confirm(token, [self.summary, {**self.work, **bad}])
		with self.assertRaises(frappe.ValidationError):
			imports.confirm(token, [self.work], "unknown")
		self.assertFalse(frappe.db.exists(imports.RESULT, {"member": self.student.name}))

	def test_imported_history_and_native_attempts_paginate_together(self):
		self._sit_quiz_with_bundle()
		frappe.set_user(self.teacher.name)
		token = self._ready()
		self.work["date"] = frappe.utils.add_days(frappe.utils.today(), -35)
		imports.confirm(token, [self.work])
		first = progress._attempts(self.student.name, limit=1)
		second = progress._attempts(self.student.name, limit=1, offset=1)
		self.assertEqual(first[0].method, "pending")
		self.assertEqual(second[0].method, "imported")
		self.assertEqual(progress._attempts(self.student.name, oldest=True)[0].name, second[0].name)
		self.assertEqual(second[0].cells[1]["marks"], 0)
