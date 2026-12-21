"""Deterministic spelling tolerance for self-study, independent of graded LMS quizzes."""

import re
import unicodedata


def normalize(value: str) -> str:
	value = unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")
	value = re.sub(r"\s*[-‐‑–—−]\s*", "-", value)
	value = re.sub(r"^([omp])-(?=[а-я])", lambda m: {"o": "о", "m": "м", "p": "п"}[m[1]] + "-", value)
	return " ".join(value.split())


def _distance(left: str, right: str, limit: int) -> int:
	"""Bounded Levenshtein with adjacent transpositions counted as one typo."""
	if abs(len(left) - len(right)) > limit:
		return limit + 1
	previous = list(range(len(right) + 1))
	before = []
	for i, a in enumerate(left, 1):
		row = [i]
		for j, b in enumerate(right, 1):
			cost = min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (a != b))
			if i > 1 and j > 1 and a == right[j - 2] and b == left[i - 2]:
				cost = min(cost, before[j - 2] + 1)
			row.append(cost)
		if min(row) > limit:
			return limit + 1
		before, previous = previous, row
	return previous[-1]


def _positions(value: str) -> list[str]:
	# A positional prefix is part of the identity, even when only one letter differs.
	return re.findall(r"\d+|^(?:[омпompαβγ]-|орто|мета(?=-)|пара(?=-)|цис-|транс-)", value)


def match(cards: list[dict], index: int, reply: str) -> str:
	value = normalize(reply)
	if not value:
		return "skipped"
	expected = {normalize(a) for a in cards[index]["answers"]}
	if value in expected:
		return "exact"

	if any(value == normalize(a) for a in cards[index].get("wrong", [])):
		return "wrong"

	# Never turn an exact answer to another card into a typo here (этанол / метанол).
	if any(value == normalize(a) for card in cards for a in card["answers"]):
		return "wrong"
	for answer in expected:
		limit = 2 if len(answer) >= 12 else 1 if len(answer) >= 5 else 0
		# Isomer positions and formula indices are meaningful even in long names.
		if not limit or _positions(value) != _positions(answer):
			continue
		if _distance(value, answer, limit) <= limit:
			return "typo"
	return "wrong"
