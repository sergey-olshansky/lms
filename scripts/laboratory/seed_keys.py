"""Join source exports to the private compiled bank; skip ambiguous mappings."""

import argparse
import difflib
import html
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

from keys import initialize, seed

from lms.lms.laboratory.answers import result


def text(s):
	s = html.unescape(re.sub("<[^>]+>", "", s))
	s = unicodedata.normalize("NFKC", s).replace("−", "-").replace("–", "-")
	return re.sub(r"[^\w+-]", "", s.split("Запишите")[0]).replace("Тексткзаданию", "")


def web_match(f, w, label):
	if not w or w.get("fipi_guid") != f["guid"] or str(w["slot"]) != str(label):
		return False
	original = text(f["text"])
	context = text(w["context"])
	mid = len(context) // 2
	if context[:mid] == context[mid:]:
		context = context[:mid]
	rendered = context + text(w["question"])
	if label == 21:
		# The illustration is the common pH scale. The direction is in the instruction.
		if rendered.endswith(original):
			rendered = original
		if not any(d in f["text"] and d in w["question"] for d in ("возрастания", "убывания")):
			return False
	elif f["images"] or "<img" in w["question"]:
		return False
	if len(original) < 30:
		return False
	if original == rendered:
		return True
	# WebEGE lays out the right-hand column heading after the left column.
	# Require exact equality after moving just that heading, including all option digits.
	for suffix in ("АБВГ", "АБВ", "XY", ""):
		if not rendered.endswith(suffix):
			continue
		body = rendered.removesuffix(suffix)
		if body == original:
			return True
		if len(body) != len(original):
			continue
		diff = [
			(original[i:j], body[l:h])
			for op, i, j, l, h in difflib.SequenceMatcher(None, original, body, autojunk=False).get_opcodes()
			if op != "equal"
		]
		if len(diff) == 2:
			heading = diff[0][0]
			if re.fullmatch("[А-ЯЁ]{4,90}", heading) and diff == [(heading, ""), ("", heading)]:
				return True
	return False


def load(path):
	with path.open() as stream:
		return {x["id"]: x for x in map(json.loads, stream)}


def main(root, output):
	reshu = load(root / "chemistry-sources/reshu.jsonl")
	web = load(root / "chemistry-sources/webege.jsonl")
	fipi = load(root / "fipi-chemistry-bank/questions.jsonl")

	def lookup(entry, i, item):
		label = int(item["label"]) if str(item["label"]).isdigit() else 0
		uid = item["uid"]
		key = uid[2:]
		choose = label in (1, 3, 4, 11, 12, 13, 18)
		if uid.startswith("R-"):
			row = reshu[key]
			positions = {int(x) for x in re.findall(r"(?:^|>)\s*([1-9])[.)]", item["html"])}
			count = max(positions, default=0) if choose else 0
			if choose and (count < 2 or positions != set(range(1, count + 1))):
				return None
		elif uid.startswith("F-") and key in fipi and web_match(fipi[key], web.get(key), label):
			row = web[key]
			choose = label in (1, 3) or fipi[key]["answer_type"].startswith("Выбор")
			count = (
				5
				if choose
				and all(str(i) + ")" in fipi[key]["text"] for i in range(1, 6))
				and "6)" not in fipi[key]["text"]
				else 0
			)
		else:
			return None
		answers = row["answer"].removeprefix("Ответ: ").rstrip("|").split("|")
		try:
			return result(answers, count, choose), row["url"]
		except ValueError:
			return None

	if output.exists():
		raise FileExistsError(output)
	db = initialize(output)
	bank = sqlite3.connect("file:" + str(root / "chemistry-private/laboratory.sqlite") + "?mode=ro", uri=True)
	seed(bank, db, lookup)
	checked = root / "chemistry-private/checked.json"
	if checked.exists():
		for digest, record in json.loads(checked.read_text()).items():
			payload = result(**record["payload"])
			if not db.execute("select 1 from parts where hash=?", (digest,)).fetchone():
				raise ValueError("Stale answer")
			db.execute("INSERT INTO keys VALUES (?,?,?)", (digest, payload, record["source"]))
		db.commit()
	print(db.execute("select substr(source,1,16),count(*) from keys group by 1").fetchall())


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("root", type=Path)
	parser.add_argument("output", type=Path)
	args = parser.parse_args()
	main(args.root, args.output)
