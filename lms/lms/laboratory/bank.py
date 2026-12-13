"""Private, read-only statement catalogue. A block is always selected as one unit."""

import json
import random
import sqlite3

SLOTS = (1, *range(4, 30), *range(31, 35))
BLOCKS = {1: (1, 2, 3), 29: (29, 30)}


def connect(path):
	db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
	db.row_factory = sqlite3.Row
	return db


def catalog(db):
	slots = db.execute(
		"SELECT slot,source,title,count(*) AS total FROM entries WHERE slot>0 GROUP BY slot,source,title ORDER BY slot"
	)
	samples = db.execute("SELECT id,source,title,size FROM entries WHERE slot=0 ORDER BY rowid")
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


def find(db, slot, source, query, offset, selected):
	if slot not in SLOTS or offset < 0:
		raise ValueError
	if selected and read(db, selected)["slot"] != slot:
		raise ValueError
	matches = db.execute(
		"""SELECT id FROM entries WHERE slot=? AND (?='' OR source=?)
        AND instr(searchable,?) AND id!=? ORDER BY id LIMIT 6 OFFSET ?""",
		(slot, source, source, query.strip().casefold(), selected, offset),
	).fetchall()
	ids = [row["id"] for row in matches[:5]]
	if selected and offset == 0:
		ids.insert(0, selected)
	return {"rows": [read(db, key) for key in ids], "more": len(matches) > 5}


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
				"SELECT id FROM entries WHERE slot=? AND (?='' OR source=?)", (slot, source, source)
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
