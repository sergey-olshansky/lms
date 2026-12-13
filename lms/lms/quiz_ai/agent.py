"""Private JSON-lines worker. Only inherited pipes, no HTTP listener or Frappe session."""

import json
import sys
import time
from collections import Counter

if __package__:
	from . import client
else:
	import client

EXTRACT = """Извлеки полное условие каждой задачи из текста и указанных изображений.
Сохрани формулы, данные, номера, единицы, рисунки опиши. Не решай.
Верни {"tasks":[{"id":"исходный id","text":"условие","complete":true}]}.
При нехватке данных complete=false."""
READ = """Перепиши рукописный лист ученика, сохраняя заголовки тестов, номера задач,
формулы, зачёркивания, рисунки и единицы. Не исправляй ошибки и не решай.
Раздели на непересекающиеся фрагменты по задачам. Для нечитаемого readable=false.
Верни {"parts":[{"text":"...","readable":true}]}."""
MATCH = """Сопоставь фрагменты и задачи по названию теста, варианту, номеру,
условию и данным. Не решай. Номер сам по себе недостаточен при совпадениях.
Фрагмент scope=shared может относиться к любому тесту, иначе scope обязан совпадать с задачей. Один фрагмент относится максимум к одной задаче, продолжения могут иметь общий id задачи.
Для чужого, неоднозначного, противоречивого или дублированного ответа укажи
certain=false для всех затронутых задач. Если напечатанный ответ противоречит
рукописи, укажи conflict=true. Верни {"matches":[{"task":"id задачи",
"parts":["id фрагмента"],"certain":true,"conflict":false}]}."""
CHECK = """Ты проверяющий преподаватель. Самостоятельно реши задачу, проверь рассуждение
и ответ ученика по критериям. Учитывай равносильные решения. Оцени только указанные
фрагменты, остальные области листа игнорируй. Напечатанный ответ приоритетен.
При конфликте, неполной видимости или сомнении в привязке верни unchecked.
Для Open Ended верни checked и correct=true/false только при уверенной проверке.
Для Choices перепиши номера выбранных вариантов через запятую, для User Input только
итоговый ответ. Для этих типов верни read, их проверяет LMS.
Формат {"status":"checked|unchecked|read","correct":null,"answer":"дословный ответ ученика",
"reference_answer":"правильный ответ","reason":"краткое обоснование для учителя"}."""


def index_unique(items, key):
	valid = [x for x in items if isinstance(x, dict) and isinstance(x.get(key), str)]
	counts = Counter(x[key] for x in valid)
	return {x[key]: x for x in valid if counts[x[key]] == 1}


def distribute(tasks, parts, matches):
	"""A duplicate claim invalidates every claimant, even across quizzes."""
	claims = Counter(
		p
		for m in matches
		if isinstance(m, dict) and isinstance(m.get("parts"), list)
		for p in m["parts"]
		if isinstance(p, str)
	)
	by_task = index_unique(matches, "task")
	mentioned = {m["task"] for m in matches if isinstance(m, dict) and isinstance(m.get("task"), str)}
	out = {}
	for task in tasks:
		key = task["id"]
		if key in mentioned and key not in by_task:
			continue
		match = by_task.get(key, {})
		ids = match.get("parts", [])
		if match.get("conflict") is True or (match and match.get("certain") is not True):
			continue
		if not isinstance(ids, list) or not all(
			isinstance(i, str)
			and claims[i] == 1
			and i in parts
			and parts[i]["scope"] in ("shared", task["scope"])
			for i in ids
		):
			continue
		if task["typed"] or ids:
			out[key] = dict(task=task, parts=[parts[i] for i in ids])
	return out


def prepare(data, ask, emit):
	tasks = data["tasks"]
	images = data["sources"]
	conditions = index_unique(ask(EXTRACT, {"tasks": tasks}, images).get("tasks", []), "id")
	for task in tasks:
		condition = conditions.get(task["id"], {})
		task["condition"] = condition.get("text") if condition.get("complete") is True else None
	emit({"stage": "reading"})
	parts = {}
	for page, sheet in data["sheets"].items():
		raw = ask(READ, {"text": sheet["text"]}, [sheet["image"]] if sheet["image"] else [])
		for part in raw.get("parts", []):
			if part.get("readable") is True and isinstance(part.get("text"), str) and part["text"].strip():
				parts[f"f{len(parts) + 1}"] = dict(page=page, scope=sheet["scope"], text=part["text"])
	emit({"stage": "matching"})
	outline = {k: {"text": v["text"], "scope": v["scope"]} for k, v in parts.items()}
	matches = ask(MATCH, {"tasks": tasks, "parts": outline}, []).get("matches", []) if parts else []
	mapped = distribute(tasks, parts, matches)
	return {k: v for k, v in mapped.items() if v["task"]["condition"]}


def run(data, emit):
	def ask(prompt, body, images):
		return client.ask(data["config"], prompt, body, images, deadline=data["until"])

	if data["operation"] == "prepare":
		emit({"stage": "extracting"})
		emit({"mapped": prepare(data, ask, emit)})
		return
	emit({"stage": "checking"})
	for key, item in data["mapped"].items():
		if time.time() >= data["until"]:
			raise TimeoutError
		task = item["task"]
		pages = list(dict.fromkeys(p["page"] for p in item["parts"]))
		images = [data["sheets"][p]["image"] for p in pages if data["sheets"][p]["image"]]
		if task["image"]:
			images.append(data["sources"][task["image"] - 1])
		try:
			# Source image numbers refer to the extraction batch. Remap them for this call.
			body = dict(**item, criteria=data["criteria"].get(key))
			body["task"] = dict(task, image=len(images) if task["image"] else None)
			answer = ask(CHECK, body, images)
		except (ValueError, OSError):
			continue
		emit(
			dict(
				row=key,
				result=answer,
				evidence=[
					dict(file=data["sheets"][p]["file"], page=data["sheets"][p]["page"]) for p in pages
				],
			)
		)


if __name__ == "__main__":
	try:
		run(json.load(sys.stdin), lambda event: print(json.dumps(event, ensure_ascii=False), flush=True))
	except Exception:
		sys.exit(1)
