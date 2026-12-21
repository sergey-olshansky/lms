"""Current OGE chemistry format. The pair shares a prompt but not marks."""

import re

SLOTS = (*range(1, 19), 20, 21, 22, 23)
BLOCKS = {18: (18, 19)}
MATCHING = {4, 9, 10, 12, 17}
UNORDERED = {1, 5, 6, 8, 11, 13, 14, 16}


def marks(number):
	if not 1 <= number <= 23:
		raise ValueError("Invalid OGE number")
	if number > 19:
		return 5 if number == 23 else 3
	return 2 if number in MATCHING else 1


def validate(entry, items):
	slot = entry["slot"]
	if slot and slot not in SLOTS:
		raise ValueError("Invalid OGE block")
	expected = BLOCKS.get(slot, (slot,)) if slot else tuple(range(1, 24))
	if tuple(item["label"] for item in items) != tuple(map(str, expected)):
		raise ValueError("Incomplete OGE block")
	if any(item["marks"] != marks(int(item["label"])) for item in items):
		raise ValueError("Invalid OGE marks")


def partial_credit(reference, answer):
	"""A single substituted digit in a three-position matching task."""
	if not re.fullmatch(r"[1-9]{3}", reference or "") or not re.fullmatch(r"[0-9]{3}", answer):
		return False
	return sum(x != y for x, y in zip(reference, answer, strict=True)) == 1
