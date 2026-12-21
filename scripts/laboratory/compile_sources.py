"""Build the teacher-only publisher index from private statement records, never grading URLs."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from lms.lms.laboratory import bank, sources


def compile_sources(banks, records, output):
	by_item = {}
	for record in records:
		key = (record["exam"], record["entry"], record["ordinal"])
		if key in by_item or not sources.valid_url(record["url"]) or not record["locator"].strip():
			raise ValueError(f"Invalid source: {key}")
		by_item[key] = record
	output.touch(mode=0o600, exist_ok=False)
	try:
		with closing(sqlite3.connect(output)) as db, db:
			db.execute("""CREATE TABLE links(token TEXT PRIMARY KEY, origin TEXT,
				prompt TEXT, url TEXT, label TEXT) WITHOUT ROWID""")
			for exam, path in banks.items():
				with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as src:
					for entry, slot, provider, raw in src.execute("SELECT id,slot,source,items FROM entries"):
						origin = ("oge_" if exam == "oge" else "") + ("manual" if slot else "sample")
						items = json.loads(raw)
						for i, prompt in enumerate(bank.statements(items)):
							key = exam, entry, i
							record = by_item.pop(key, None)
							digest = bank.identity(items[i])
							if not record or record["hash"] != digest:
								raise ValueError(f"Missing or stale source: {key}")
							db.execute(
								"INSERT INTO links VALUES (?,?,?,?,?)",
								(
									sources.token(entry, i, digest),
									origin,
									sources.prompt_hash(prompt),
									record["url"],
									provider + " · " + record["locator"],
								),
							)
			if by_item:
				raise ValueError("Unexpected source records")
			db.execute("CREATE INDEX saved ON links(origin, prompt)")
	except Exception:
		output.unlink()
		raise


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	for name in ("ege", "oge", "records", "output"):
		parser.add_argument("--" + name, type=Path, required=True)
	args = parser.parse_args()
	with args.records.open(encoding="utf-8") as lines:
		compile_sources({"ege": args.ege, "oge": args.oge}, map(json.loads, lines), args.output)
