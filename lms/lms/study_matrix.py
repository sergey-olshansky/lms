"""Read dated Excel matrices locally. GLM labels header lines, never supplies results."""

import re
from datetime import datetime
from itertools import zip_longest

from openpyxl.utils import get_column_letter

from lms.lms.quiz_ai import client

PROMPT = """Определи структуру каждой таблицы результатов. Оси уже приведены к виду
«по одной работе в столбце», включая таблицы с работами по строкам.
В headers даны номера строк и примеры значений в нескольких столбцах работ.
В footers — номера строк под заданиями и подписи в колонках номера и максимума.
Верни только {"tables":[{"id":1,"title":1,"student":null,"total":38}]}.
id возьми из входных данных. title — номер строки headers с названиями работ,
student — номер строки headers с именами учеников, total — номер строки footers
с первичной суммой баллов за всю работу. Не выбирай перевод в другую шкалу,
часть работы, проценты или порог. Для отсутствующих полей используй null.
Распознай каждую таблицу ровно один раз. Не переписывай оценки или текст ячеек."""


def _number(text):
	if re.fullmatch(r"[0-9]{1,6}(?:[.,][0-9]{1,2})?", text):
		return float(text.replace(",", "."))
	return None


def _day(text):
	if len(text) < 8 or len(text) > 19 or not text[0].isdigit():
		return None
	for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d.%m.%Y", "%d/%m/%Y"):
		try:
			return datetime.strptime(text, fmt).date().isoformat()
		except ValueError:
			pass
	return None


def _at(row, index):
	return row[index].strip() if index < len(row) else ""


def _find(rows):
	# A run of numbered tasks and a second column of maxima below dated headers.
	for date_index, row in enumerate(rows[:20]):
		dates = {i: day for i, v in enumerate(row) if v and (day := _day(v.strip()))}
		if len(dates) < 2:
			continue
		for start in range(date_index + 1, min(len(rows), date_index + 6)):
			for col in range(min(min(dates) - 1, 10)):
				tasks = []
				for index in range(start, len(rows)):
					n = _number(_at(rows[index], col))
					maximum = _number(_at(rows[index], col + 1))
					if not n or not n.is_integer() or not maximum or (tasks and n <= tasks[-1][1]):
						break
					tasks.append((index, int(n), maximum))
				if len(tasks) >= 3:
					# Avoid silently reading just the first part of a broken or split task block.
					if any(
						_number(_at(rows[i], col)) is not None
						for i in range(date_index + 1, len(rows))
						if not start <= i < start + len(tasks)
					):
						continue
					return date_index, dates, col, tasks
	return None


class Matrix:
	def __init__(self, sheet, rows, transposed, layout):
		self.sheet = sheet
		self.rows = rows
		self.transposed = transposed
		self.date_index, self.dates, self.col, self.tasks = layout
		self.maximum = round(sum(task[2] for task in self.tasks), 2)
		self.headers = {}
		self.footers = {}
		sample = list(self.dates)[:3]
		for index, row in enumerate(rows[: self.tasks[0][0]]):
			values = [_at(row, j)[:100] for j in sample]
			if index != self.date_index and any(values):
				self.headers[index + 1] = values
		end = self.tasks[-1][0] + 1
		for index in range(end, min(len(rows), end + 12)):
			row = rows[index]
			label = _at(row, self.col)
			if label or _at(row, self.col + 1):
				self.footers[index + 1] = [label[:100], _at(row, self.col + 1)[:50]]

	def address(self, row, column):
		if self.transposed:
			row, column = column, row
		return f"{get_column_letter(column + 1)}{row + 1}"

	def _field(self, result, name, options):
		number = result[name]
		if number is None:
			return None
		if type(number) is not int or number not in options:
			raise ValueError("Invalid table mapping")
		return self.rows[number - 1]

	def read(self, mapping):
		title = self._field(mapping, "title", self.headers)
		student = self._field(mapping, "student", self.headers)
		total = self._field(mapping, "total", self.footers)
		if student is not None and student is title:
			raise ValueError("Ambiguous table headers")
		if total is not None:
			declared = _number(_at(total, self.col + 1))
			if declared is not None and declared != self.maximum:
				raise ValueError("Inconsistent matrix maximum")
		works = []
		skipped = []
		for j in range(self.col + 2, max(map(len, self.rows))):
			cells = []
			for i, n, maximum in self.tasks:
				value = _at(self.rows[i], j)
				if value:
					cells.append(
						{"n": n, "marks": _number(value), "maximum": maximum, "source": self.address(i, j)}
					)
			score = _number(_at(total, j)) if total else None
			if score is None and not any(c["marks"] is not None for c in cells):
				continue
			if j not in self.dates:
				skipped.append(self.address(self.date_index, j))
				continue
			works.append(
				{
					"source": f"{self.sheet} · {self.address(self.date_index, j)}",
					"date": self.dates[j],
					"title": _at(title, j) if title else "",
					"student": _at(student, j) if student else "",
					"score": score,
					"maximum": self.maximum,
					"work_maximum": self.maximum,
					"cells": cells,
				}
			)
		return works, skipped


def extract(sheets, *, deadline, max_works, max_cells):
	tables = []
	other = []
	for name, rows in sheets:
		if not any(rows):
			continue
		layout = _find(rows)
		if layout:
			tables.append(Matrix(name, rows, False, layout))
		else:
			columns = list(zip_longest(*rows, fillvalue=""))
			if layout := _find(columns):
				tables.append(Matrix(name, columns, True, layout))
			else:
				other.append(name)
	if not tables:
		return None
	if len(tables) > max_works or any(len(m.tasks) > max_cells for m in tables):
		raise ValueError("Matrix too large")
	plans = [
		{"id": i, "headers": m.headers, "footers": m.footers, "maximum": m.maximum}
		for i, m in enumerate(tables, 1)
	]
	result = client.ask(client.settings(), PROMPT, {"tables": plans}, deadline=deadline)
	mappings = result["tables"]
	if (
		not isinstance(mappings, list)
		or len(mappings) != len(tables)
		or any(type(item["id"]) is not int for item in mappings)
		or {item["id"] for item in mappings} != set(range(1, len(tables) + 1))
	):
		raise ValueError("Incomplete matrix mapping")
	works = []
	warnings = []
	for mapping in sorted(mappings, key=lambda x: x["id"]):
		table = tables[mapping["id"] - 1]
		rows, skipped = table.read(mapping)
		works.extend(rows)
		if skipped:
			warnings.append(
				f"Пропущены результаты без даты на листе «{table.sheet}» ({', '.join(skipped[:5])})."
			)
	if other:
		warnings.append(f"Без подходящей таблицы · {', '.join(other)}.")
	if len(works) > max_works:
		return {"works": [], "warning": f"В таблице больше {max_works} работ. Разделите файл."}
	return {"works": works, "warning": " ".join(warnings)}
