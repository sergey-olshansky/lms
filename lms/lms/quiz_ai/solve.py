"""Solve only missing keys. References are kept out of the student-facing HTML."""

import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image

from . import client

PROMPT = """Ты эксперт ЕГЭ. Проверь границы фрагмента по изображению: одно задание с его номером и общими условиями, без соседних задач. Учитывай схемы, индексы и таблицы с изображения, в тексте они могут распасться. Не бери ответ из примера оформления или пустого поля. Реши задачу самостоятельно. Для записи значения, формулы, последовательности символов или номеров вариантов дай короткий ключ без пояснения. Сохраняй повторения, порядок в соответствиях и сортировках. Для выбора нескольких номеров в произвольном порядке укажи unordered=true. Если требуется сам ход решения, уравнения, обоснование или рисунок, дай эталонное решение с критериями в reference. Учти формат из инструкции к разделу, если он задан. Если есть явный список вариантов и надо выбрать один или несколько, верни kind="choices", options (от 2 до 10 точных текстов без нумерации, в исходном порядке), correct_options (номера верных с 1), answer (цифры). Для сопоставления и последовательности оставь short, цифры подряд без названий столбцов, например 412. Проверь собственное решение обратной подстановкой и сверкой с изображением перед выдачей ключа. Верни {"number":1,"complete":true,"kind":"short" или "choices" или "written","answer":"краткий ключ или пусто для written","unordered":false,"reference":"решение и критерии проверки"}. Если часть задания обрезана, не угадывай, complete=false."""


RASTER_PROMPT = """Первое изображение — условие, второе — фрагмент страницы с печатным ответом именно к этому заданию. Перепиши ключ со второго изображения, не решай и не исправляй его. Для краткого ответа верни kind="short" и answer (только итоговая строка символов). Для выбора вариантов верни kind="choices", список options (точные тексты из условия без нумерации) и correct_options (номера выбранных вариантов с единицы). Сохраняй порядок в сопоставлениях. Для развёрнутого решения верни kind="written" и reference с печатным решением. Если ключ не читается или номер не совпадает, верни complete=false. Формат JSON: {"number":1,"complete":true,"kind":"short","answer":"123","unordered":false}."""


def solve_one(task, path, config, deadline, guidance="", answer_path=None):
	with Image.open(path) as image:
		images = [client.jpeg(image)]
	if answer_path:
		with Image.open(answer_path) as image:
			images.append(client.jpeg(image))
	number = task.get("source_number", task["number"])
	payload = {"number": number, "task": task["question"], "guidance": guidance[:1000]}
	if task.get("exam") or task.get("format_hint"):
		payload["format"] = task.get("format_hint") or ("written" if task["written_solution"] else "short")
	result = client.ask(config, RASTER_PROMPT if answer_path else PROMPT, payload, images, deadline=deadline)
	if (
		result.get("number") != number
		or result.get("complete") is not True
		or result.get("kind") not in ("short", "written", "choices")
		or (task.get("exam") and (payload["format"] == "written") != (result["kind"] == "written"))
	):
		raise ValueError("Unconfirmed task boundaries or answer type")
	if result["kind"] == "choices":
		options, indices = result.get("options"), result.get("correct_options")
		if (
			not isinstance(options, list)
			or not 2 <= len(options) <= 10
			or any(not isinstance(o, str) or not o.strip() or len(o) > 2000 or "<" in o for o in options)
			or len(set(options)) != len(options)
			or not isinstance(indices, list)
			or not indices
			or any(type(i) is not int or not 1 <= i <= len(options) for i in indices)
			or len(set(indices)) != len(indices)
		):
			raise ValueError("Invalid answer choices")
		key = ",".join(map(str, indices))
		return dict(
			answer=key,
			reference=key,
			written_solution=False,
			unordered=False,
			options=options,
			correct_options=indices,
			solved=not answer_path,
		)
	written = result["kind"] == "written"
	field = "reference" if written else "answer"
	key = result.get(field)
	if not isinstance(key, str) or not key.strip() or len(key) > (8000 if written else 140):
		raise ValueError("Missing or invalid key")
	unordered = result.get("unordered") is True
	if task.get("exam") and not written:
		if re.fullmatch(r"(?:[А-ЯA-Z]\s*[=—–:-]\s*\d[;, ]*)+", key.strip()):
			key = "".join(re.findall(r"\d", key))
		if re.search(r"Запишите номера выбранных (?:элементов|ответов|веществ)\s*\.", task["question"]):
			unordered = True
	return {
		"answer": "" if written else key.strip(),
		"reference": key.strip(),
		"written_solution": written,
		"unordered": not written and unordered,
		"options": [],
		"correct_options": [],
		"solved": not answer_path,
	}


def solve_missing(tasks, crops, guidance="", answer_crops=None):
	import frappe

	from lms.lms.pdf_trainer_jobs import report_progress

	answer_crops = answer_crops or {}
	missing = [
		t for t in tasks
		if (t.get("needs_solution") or t["number"] in answer_crops)
		and not (t.get("answer") or t.get("correct_options") or t.get("reference"))
	]
	if not missing:
		return
	config = client.settings()
	deadline = time.time() + 1050
	pool = ThreadPoolExecutor(max_workers=4)
	pending = {}
	try:
		for task in missing:
			path = crops[task["number"]]
			answer_path = answer_crops.get(task["number"])
			identity = json.dumps(
				[client.MODEL, RASTER_PROMPT if answer_path else PROMPT, guidance, task, frappe.session.user],
				sort_keys=True, default=str
			)
			source = path.read_bytes() + (answer_path.read_bytes() if answer_path else b"")
			cache_key = "quiz-solve:" + hashlib.sha256(identity.encode() + source).hexdigest()
			cached = frappe.cache.get_value(cache_key)
			if cached:
				task.update(cached)
			else:
				job = pool.submit(solve_one, task, path, config, deadline, guidance, answer_path)
				pending[job] = (task, cache_key)
		done = len(missing) - len(pending)
		stage = "ИИ распознаёт ключи и решает задания без ответа" if answer_crops else "ИИ решает задания без ключа"
		report_progress(stage, done, len(missing))
		failures = []
		for future in as_completed(pending, timeout=max(1, deadline - time.time())):
			task, key = pending[future]
			try:
				result = future.result()
			except Exception:
				failures.append(task["number"])
				continue
			task.update(result)
			frappe.cache.set_value(key, result, expires_in_sec=86400)
			done += 1
			report_progress(stage, done, len(missing))
		if failures:
			frappe.throw(
				"Не удалось подтвердить условие или ответ заданий "
				+ ", ".join(map(str, sorted(failures)))
				+ ". Повторите импорт. Остальные ответы сохранены."
			)
	finally:
		pool.shutdown(wait=False, cancel_futures=True)


def verify_saved_key(question, task):
	"""Replay a generated answer through the same marker the student will use."""
	import frappe

	from lms.lms.doctype.lms_quiz.lms_quiz import check_input_answers, verify_answer

	if question.type == "Open Ended":
		valid = bool(frappe.db.get_value("LMS Quiz Reference", question.name, "reference"))
	elif question.type == "Choices":
		answers = [question.get(f"option_{i}") for i in task["correct_options"]]
		valid = verify_answer(question.name, answers)
	else:
		valid = check_input_answers(question.name, task["answer"])
	if not valid:
		frappe.throw(f"Задание №{task['number']} не прошло контрольную проверку ключа. Повторите импорт.")
