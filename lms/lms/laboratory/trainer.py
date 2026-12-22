"""A trainer selects individual questions, even inside a shared exam block."""

import random
from collections import defaultdict

from . import bank, oge


def position(number, exam):
	slots, blocks = bank.layout(exam)
	if type(number) is not int:
		raise ValueError
	if number in slots:
		return number, 0
	for slot, labels in blocks.items():
		if number in labels:
			return slot, labels.index(number)
	raise ValueError


def question(entry, number, exam):
	slot, ordinal = position(number, exam)
	if entry["slot"] != slot:
		raise ValueError
	items = entry["items"]
	if exam == "oge":
		oge.validate(entry, items)
	if ordinal >= len(items) or int(items[ordinal]["label"]) != number:
		raise ValueError
	# Keep the original label, prompt and ordinal for grading and publisher links.
	return {**entry, "slot": number, "ordinal": ordinal, "items": [items[ordinal]]}


def choices(db, number, source, query, offset, exam):
	slot, _ = position(number, exam)
	result = bank.find(db, slot, source, query, offset, "", exam=exam)
	result["rows"] = [question(row, number, exam) for row in result["rows"]]
	return result


def selection(db, keys, exam, *, used=None):
	if not isinstance(keys, list) or not keys:
		raise ValueError
	entries = []
	if used is None:
		used = set()
	for key in keys:
		if not isinstance(key, dict):
			raise ValueError
		entry = question(bank.read(db, key.get("id")), key.get("slot"), exam)
		if duplicate(entry, used):
			raise ValueError
		entries.append(entry)
	return entries


def duplicate(entry, used):
	tokens = bank.identities(entry) | {(entry["slot"], entry["id"])}
	if tokens & used:
		return True
	used.update(tokens)
	return False


def synthesize(db, keys, counts, source, exam):
	"""Counts are final totals by exam number, including any pinned questions."""
	if not isinstance(counts, list) or not counts or not isinstance(keys, list):
		raise ValueError
	targets = {}
	for row in counts:
		if not isinstance(row, dict):
			raise ValueError
		number, count = row.get("slot"), row.get("count")
		position(number, exam)
		if number in targets or type(count) is not int or count < 1:
			raise ValueError
		targets[number] = count
	chosen = defaultdict(list)
	used = set()
	for entry in selection(db, keys, exam, used=used) if keys else []:
		number = entry["slot"]
		chosen[number].append(entry)
		if len(chosen[number]) > targets.get(number, 0):
			raise ValueError
	for number, count in sorted(targets.items()):
		if len(chosen[number]) == count:
			continue
		slot, _ = position(number, exam)
		candidates = [
			row[0]
			for row in db.execute(
				"SELECT id FROM entries WHERE slot=? AND (?='' OR source=?)",
				(slot, source, source),
			)
		]
		if count > len(candidates) + len(chosen[number]):
			raise InsufficientQuestions(number)
		random.shuffle(candidates)
		for key in candidates:
			entry = question(bank.read(db, key), number, exam)
			if not duplicate(entry, used):
				chosen[number].append(entry)
				if len(chosen[number]) == count:
					break
		else:
			raise InsufficientQuestions(number)
	return [entry for number in sorted(chosen) for entry in chosen[number]]


class InsufficientQuestions(ValueError):
	pass
