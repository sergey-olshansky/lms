"""Content-bound answer records for the bank and the server-side trainer."""

import hashlib
import json
import re


def identity(item):
	return hashlib.sha256((str(item["label"]) + "\0" + item["html"]).encode()).hexdigest()


def written(entry, label):
	label = str(label)
	if entry.startswith("oge:"):
		if not label.isdigit() or not 1 <= int(label) <= 23:
			raise ValueError(label)
		return int(label) > 19
	if not label.isdigit():
		if not re.fullmatch("[ABC][0-9]+", label):
			raise ValueError(label)
		return label.startswith("C")
	year = re.match(r"(?:demo|early|open)(\d{4})", entry)
	year = int(year[1]) if year else 2027
	return int(label) > (35 if year <= 2016 else 29 if year <= 2021 else 28)


def result(answers, count=0, unordered=False):
	if not 1 <= len(answers) <= 10 or not all(
		re.fullmatch(r"-?\d{1,12}(?:[.,]\d{1,8})?", a) for a in answers
	):
		raise ValueError("invalid answer")
	if unordered:
		if any(not re.fullmatch("[1-9]+", a) or len(set(a)) != len(a) for a in answers):
			raise ValueError("invalid selection")
		answers = sorted({"".join(sorted(a)) for a in answers})
	if count:
		if not unordered or not 2 <= count <= 9 or any(int(d) > count for a in answers for d in a):
			raise ValueError("invalid option")
		if len(answers) > 1:
			count = 0
	return json.dumps(dict(answers=answers, count=count, unordered=unordered), sort_keys=True)
