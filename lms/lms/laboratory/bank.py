"""Private, read-only statement catalogue. A block is always selected as one unit."""

import json
import random
import re
import sqlite3

from . import oge
from .answers import identity

SLOTS = (1, *range(4, 30), *range(31, 35))
BLOCKS = {1: (1, 2, 3), 29: (29, 30)}


def layout(exam):
	if exam == "oge":
		return oge.SLOTS, oge.BLOCKS
	if exam == "ege":
		return SLOTS, BLOCKS
	raise ValueError("Unknown exam")


def connect(path):
	db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
	db.row_factory = sqlite3.Row
	try:
		keys = (
			path.with_name(
				"laboratory-oge-verified.sqlite"
				if path.name == "laboratory-oge.sqlite"
				else "laboratory-verified.sqlite"
			)
			.resolve()
			.as_uri()
			+ "?mode=ro"
		)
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
		"""SELECT p.hash,k.payload FROM grading.parts p
		JOIN grading.keys k ON p.hash=k.hash
		JOIN grading.evidence e ON e.hash=k.hash AND e.payload=k.payload
		WHERE p.entry=? AND p.ordinal=? AND (
			(e.status IN ('verified','corrected') AND length(trim(e.source))>0 AND k.payload!='{}')
			OR (e.status='written' AND k.payload='{}')
		)""",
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
	html = re.sub(r"<div><br\s*/?><div><table><tr><td></td></tr></table></div><br\s*/?></div>\s*$", "", html)

	# A visible ordinal survives the rich text sanitizer and list-style resets.
	def number_list(match):
		body = match[1]
		if re.search(r"<li>\s*(?:<[^>]+>\s*)*1[.)]", body):
			return match[0]
		numbers = iter(range(1, body.count("<li>") + 1))
		body = re.sub(r"<li>\s*<div>(.*?)</div>\s*</li>", r"<li>\1</li>", body, flags=re.S)
		return re.sub("<li>", lambda _: f"<div><b>{next(numbers)})</b> ", body).replace("</li>", "</div>")

	return re.sub(r"<(?:ol|ul)>(.*?)</(?:ol|ul)>", number_list, html, flags=re.S)


def _substances(html):
	"""Recover a premise moved behind the question by a list-based source."""
	from bs4 import BeautifulSoup

	if not re.search(r"из (?:предложенного )?перечня", html, re.I):
		return None

	# Some papers use line breaks and literal ordinals instead of list tags.
	def lines(match):
		names = re.split(r"<br\s*/?>\s*\d+[.)]\s*", match[0])[1:]
		return "<ol>" + "".join(f"<li>{name}</li>" for name in names) + "</ol>"

	html = re.sub(r"(?:<br\s*/?>\s*\d+[.)]\s*[^<]+){2,}", lines, html)
	soup = BeautifulSoup(html, "html.parser")
	listing = soup.find(["ol", "ul"])
	if listing:
		names = []
		for li in listing.find_all("li", recursive=False):
			name = li.decode_contents().strip()
			name = re.sub(r"^\d+[.)]\s+", "", name).rstrip(".,; ")
			# Keep element symbols, formulae and Roman oxidation states intact.
			names.append(re.sub(r"^[А-ЯЁ](?=[а-яё])", lambda m: m[0].lower(), name))
		if len(names) < 2 or not all(names):
			return None
		content = ", ".join(names) + "."
	else:
		listing = soup.find("em", string=re.compile(r"^Перечень веществ:?$", re.I))
		if not listing or listing.parent.name != "p":
			return None
		paragraph = listing.parent
		listing.decompose()
		listing = paragraph
		content = re.sub(r"<br\s*/?>", " ", listing.decode_contents()).lstrip(": ").strip()
	# Move the source's exact qualification with the substances. A different
	# qualification or a different order must keep the two prompts separate.
	note = listing.find_next_sibling(string=re.compile(r"^\s*Допустимо"))
	if not note:
		note = listing.find_next_sibling("p")
	if note and note.get_text(strip=True).startswith("Допустимо"):
		content += " " + (note.decode_contents() if note.name else str(note)).strip()
		note.extract()
	listing.decompose()
	return content, str(soup)


def picture_html(picture):
	if not re.fullmatch("[0-9a-f]{64}", picture):
		raise ValueError("Invalid statement image")
	return f'<img src="asset:{picture}"/>'


def statements(items):
	"""Display only. Keep the original question bytes for answer lookup."""
	prompts = []
	premises = {}
	for i, item in enumerate(items):
		html = item["html"]
		if item.get("picture"):
			html = picture_html(item["picture"])
		elif str(item.get("label")) in ("29", "30") and (parts := _substances(html)):
			premises[i], html = parts
		prompts.append(numbered(html))
	for i, text in premises.items():
		first = i if str(items[i]["label"]) == "29" else i - 1
		shared = premises.get(first) == premises.get(first + 1) == text and [
			str(row["label"]) for row in items[first : first + 2]
		] == ["29", "30"]
		intro = (
			"Для выполнения заданий 29 и 30 используйте следующий перечень веществ"
			if shared
			else "Дан следующий перечень веществ"
		)
		prompts[i] = f"<p>{intro}: {text}</p>" + prompts[i]
	return prompts


def find(db, slot, source, query, offset, selected, *, exam="ege"):
	if slot not in layout(exam)[0] or offset < 0:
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


def candidate_ids(db, slot, source):
	"""Support the original single-source API and an explicit set of publishers."""
	if isinstance(source, str):
		source = [source] if source else []
	return [
		key
		for key, publisher in db.execute("SELECT id,source FROM entries WHERE slot=?", (slot,))
		if not source or publisher in source
	]


def assemble(db, keys, source=None, *, exam="ege"):
	"""None validates a complete selection. A source (including all) fills missing slots."""
	slots, blocks = layout(exam)
	if not isinstance(keys, list) or len(keys) > len(slots):
		raise ValueError
	chosen = {}
	used = set()
	for key in keys:
		entry = read(db, key)
		slot = entry["slot"]
		if slot not in slots or slot in chosen or used & identities(entry):
			raise ValueError
		used.update(identities(entry))
		chosen[slot] = entry
	for slot in slots:
		if slot in chosen:
			continue
		if source is None:
			raise ValueError
		candidates = candidate_ids(db, slot, source)
		random.shuffle(candidates)
		for key in candidates:
			entry = read(db, key)
			if not used & identities(entry):
				chosen[slot] = entry
				used.update(identities(entry))
				break
		else:
			raise ValueError
	result = [chosen[n] for n in slots]
	for entry in result:
		slot = entry["slot"]
		if exam == "oge":
			oge.validate(entry, entry["items"])
		if tuple(int(x["label"]) for x in entry["items"]) != blocks.get(slot, (slot,)):
			raise ValueError
	return result
