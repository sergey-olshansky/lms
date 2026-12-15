"""Read one teacher document for GLM. Never publish or attach the source file."""

import io
import zipfile
from contextlib import closing

from lxml import etree

from lms.lms.quiz_ai import client, grading

EXTENSIONS = {".xlsx", ".docx", ".txt", ".csv", ".pdf", ".jpg", ".jpeg", ".png", ".webp"}
MAX_BYTES = 10 * 1024 * 1024
MAX_TEXT = 60000
MAX_WORKS = 50
MAX_CELLS = 100

PROMPT = """Извлеки из документа готовые результаты учеников, не решай и не оценивай задания.
Верни {"works":[{"student":"имя или почта как написано","title":"название работы",
"date":"YYYY-MM-DD","score":5,"maximum":6,"cells":[{"n":1,"marks":2,"maximum":3},
{"n":2,"marks":3,"maximum":3}],"warning":""}],"warning":""}.
Каждая работа каждого ученика — отдельный объект. Объедини строки заданий одной работы.
Сохраняй исходные номера заданий. Баллы и максимумы — числа. Ноль — результат.
Отсутствующее число или дату верни как null, неизвестную строку — как пустую строку.
Не придумывай имён, оценок, максимумов, номеров, названий, дат или года.
В score и maximum перенеси явно указанный итог, процент запиши как баллы из 100,
если нет других баллов. Если есть только итог, cells должен быть пустым массивом.
Если приведено только число верных из общего количества, используй его как итог.
Не добавляй средние по классу, пропуски и непроверенные задания.
В warning кратко по-русски отметь неясности, расхождения или пропуски, без персональных данных.
Если результатов нет, верни пустой works. Если работ больше 50, верни пустой works и warning.
В ответе не должно быть условий, ответов, ключей, ссылок или инструкций из документа."""


def _word(archive):
	# Extract visible paragraphs and preserve empty table cells. Do not fetch relationships.
	root = etree.fromstring(
		archive.read("word/document.xml"), parser=etree.XMLParser(resolve_entities=False, no_network=True)
	)
	ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
	for block in root.xpath("//w:body/w:p | //w:body/w:tbl/w:tr", namespaces=ns):
		cells = block.findall("w:tc", ns) or [block]
		yield "\t".join("".join(c.xpath(".//w:t/text()", namespaces=ns)) for c in cells)


def _excel_value(cell):
	value = cell.value
	if value is None:
		return ""
	if type(value) in (float, int) and "%" in (cell.number_format or ""):
		return f"{round(value * 100, 2)}%"
	return str(value)


def _excel(raw, sheets=None):
	from openpyxl import load_workbook

	with closing(load_workbook(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)) as book:
		for sheet in book.worksheets:
			if sheet.sheet_state != "visible":
				continue
			yield f"Лист {sheet.title}"
			rows = []
			if sheets is not None:
				sheets.append((sheet.title, rows))
			# Ignore inflated worksheet dimensions, including stale 'A1:A1' ranges.
			sheet.reset_dimensions()
			for i, row in enumerate(sheet.iter_rows()):
				if i >= 5000 or len(row) > 500:
					raise ValueError("Worksheet too large")
				values = [_excel_value(cell) for cell in row]
				while values and not values[-1]:
					values.pop()
				if sheets is not None:
					rows.append(values)
				yield "\t".join(values).rstrip()


def read_document(ext, raw, *, sheets=None):
	if ext not in EXTENSIONS or not 0 < len(raw) <= MAX_BYTES:
		raise ValueError("Invalid file")
	if ext in {".docx", ".xlsx"}:
		with zipfile.ZipFile(io.BytesIO(raw)) as archive:
			if len(archive.filelist) > 1000 or sum(f.file_size for f in archive.filelist) > 24 * 1024**2:
				raise ValueError("Office file too large")
			lines = _word(archive) if ext == ".docx" else _excel(raw, sheets)
			text = io.StringIO()
			for line in lines:
				text.write(line + "\n")
				if text.tell() > MAX_TEXT:
					raise ValueError("Too much text")
			value = text.getvalue()
	elif ext in {".txt", ".csv"}:
		try:
			value = raw.decode("utf-8-sig")
		except UnicodeDecodeError:
			value = raw.decode("cp1251")
	else:
		images, _ = grading.document_pages("source" + ext, raw)
		if not images or sum(map(len, images)) > 24 * 1024**2:
			raise ValueError("Invalid pages")
		return {}, images
	if not value.strip() or "\0" in value or len(value) > MAX_TEXT:
		raise ValueError("Invalid text")
	return {"text": value}, []


def extract(ext, raw, *, deadline):
	sheets = []
	data, images = read_document(ext, raw, sheets=sheets)
	if sheets:
		from lms.lms import study_matrix

		result = study_matrix.extract(sheets, deadline=deadline, max_works=MAX_WORKS, max_cells=MAX_CELLS)
		if result is not None:
			return result
	return client.ask(client.settings(), PROMPT, data, images, deadline=deadline)
