"""Private, read-only statement catalogue. A block is always selected as one unit."""

import json
import random
import re
import sqlite3

from .answers import identity

SLOTS = (1, *range(4, 30), *range(31, 35))
BLOCKS = {1: (1, 2, 3), 29: (29, 30)}


def connect(path):
	db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
	db.row_factory = sqlite3.Row
	try:
		keys = path.with_name("laboratory-keys.sqlite").resolve().as_uri() + "?mode=ro"
		db.execute("ATTACH DATABASE ? AS grading", (keys,))
	except Exception:
		db.close()
		raise
	return db


def catalog(db):
	slots = db.execute(
		"SELECT slot,source,title,count(*) AS total,count(entry) AS ready FROM entries LEFT JOIN grading.ready ON entry=id WHERE slot>0 GROUP BY slot,source,title ORDER BY slot"
	)
	samples = db.execute(
		"SELECT id,source,title,size,entry IS NOT NULL AS ready FROM entries LEFT JOIN grading.ready ON entry=id WHERE slot=0 ORDER BY ready DESC,entries.rowid"
	)
	return {"slots": list(map(dict, slots)), "samples": list(map(dict, samples))}


def read(db, key):
	if not isinstance(key, str):
		raise ValueError
	row = db.execute("SELECT * FROM entries WHERE id=?", (key,)).fetchone()
	if not row:
		raise ValueError
	return {
		"id": key,
		"source": row["source"],
		"slot": row["slot"],
		"title": row["title"],
		"items": json.loads(row["items"]),
	}


def grading(db, entry, ordinal, item):
	row = db.execute(
		"""SELECT hash,payload FROM grading.parts LEFT JOIN grading.keys USING(hash)
		WHERE entry=? AND ordinal=?""",
		(entry, ordinal),
	).fetchone()
	digest = identity(item)
	if not row or row["hash"] != digest or not row["payload"]:
		return None
	return json.loads(row["payload"])


def trainer_task(key, number):
	if key is None:
		raise ValueError("Missing answer")
	if key == {}:
		return {"number": number, "written_solution": True}
	answers = key["answers"]
	if not 1 <= len(answers) <= 10 or not all(re.fullmatch(r"-?\d+(?:[.,]\d+)?", a) for a in answers):
		raise ValueError("Invalid answer")
	task = dict(number=number, answer=answers[0], unordered=key["unordered"])
	if count := key["count"]:
		if (
			not 2 <= count <= 9
			or not task["unordered"]
			or len(answers) != 1
			or not re.fullmatch(f"[1-{count}]+", answers[0])
		):
			raise ValueError("Invalid option")
		task["options"] = [str(n) for n in range(1, count + 1)]
		task["correct_options"] = list(map(int, answers[0]))
	return task


def numbered(html):
	# Remove the empty answer box at the end of FIPI prompts. The quiz renders
	# its own input. Leave tables with any content or attributes intact.
	html = re.sub(
		r"<div><br\s*/?><div><table><tr><td></td></tr></table></div><br\s*/?></div>\s*$", "", html
	)

	# A visible ordinal survives the rich text sanitizer and list-style resets.
	def number_list(match):
		body = match[1]
		if re.search(r"<li>\s*(?:<[^>]+>\s*)*1[.)]", body):
			return match[0]
		numbers = iter(range(1, body.count("<li>") + 1))
		body = re.sub(r"<li>\s*<div>(.*?)</div>\s*</li>", r"<li>\1</li>", body, flags=re.S)
		return re.sub("<li>", lambda _: f"<div><b>{next(numbers)})</b> ", body).replace("</li>", "</div>")

	return re.sub(r"<(?:ol|ul)>(.*?)</(?:ol|ul)>", number_list, html, flags=re.S)


def find(db, slot, source, query, offset, selected):
	if slot not in SLOTS or offset < 0:
		raise ValueError
	if selected and read(db, selected)["slot"] != slot:
		raise ValueError
	# Count matches before pinning the current selection, even if it is outside the filter.
	matches = db.execute(
		"""SELECT id FROM entries WHERE slot=? AND (?='' OR source=?)
		AND instr(searchable,?) ORDER BY id""",
		(slot, source, source, query.strip().casefold()),
	).fetchall()
	candidates = [row["id"] for row in matches if row["id"] != selected]
	ids = candidates[offset : offset + 5]
	if selected and offset == 0:
		ids.insert(0, selected)
	return {
		"rows": [read(db, key) for key in ids],
		"more": len(candidates) > offset + 5,
		"total": len(matches),
	}


def identities(entry):
	return {(k, item[k]) for item in entry["items"] for k in ("sig", "uid") if item[k]}


def assemble(db, keys, source=None):
	"""None validates a complete selection. A source (including all) fills missing slots."""
	if not isinstance(keys, list) or len(keys) > len(SLOTS):
		raise ValueError
	chosen = {}
	used = set()
	for key in keys:
		entry = read(db, key)
		slot = entry["slot"]
		if slot not in SLOTS or slot in chosen or used & identities(entry):
			raise ValueError
		used.update(identities(entry))
		chosen[slot] = entry
	for slot in SLOTS:
		if slot in chosen:
			continue
		if source is None:
			raise ValueError
		candidates = [
			r[0]
			for r in db.execute(
				"SELECT id FROM entries WHERE slot=? AND (?='' OR source=?)",
				(slot, source, source),
			)
		]
		random.shuffle(candidates)
		for key in candidates:
			entry = read(db, key)
			if not used & identities(entry):
				chosen[slot] = entry
				used.update(identities(entry))
				break
		else:
			raise ValueError
	result = [chosen[n] for n in SLOTS]
	for entry in result:
		slot = entry["slot"]
		if tuple(int(x["label"]) for x in entry["items"]) != BLOCKS.get(slot, (slot,)):
			raise ValueError
	return result
