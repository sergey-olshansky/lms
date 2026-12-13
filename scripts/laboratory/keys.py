"""Private grading index for an immutable statement bank."""

import sqlite3

from lms.lms.laboratory.answers import identity, written


def initialize(path):
	db = sqlite3.connect(path)
	db.executescript("""
	CREATE TABLE IF NOT EXISTS keys (hash TEXT PRIMARY KEY, payload TEXT NOT NULL, source TEXT NOT NULL);
	CREATE TABLE IF NOT EXISTS attempts (hash TEXT, pass INTEGER, payload TEXT, PRIMARY KEY(hash,pass));
	CREATE TABLE IF NOT EXISTS parts (entry TEXT, ordinal INTEGER, hash TEXT, PRIMARY KEY(entry,ordinal));
	CREATE INDEX IF NOT EXISTS by_hash ON parts(hash);
	CREATE VIEW IF NOT EXISTS ready AS SELECT entry FROM parts LEFT JOIN keys USING(hash)
	GROUP BY entry HAVING COUNT(*)=COUNT(payload);
	""")
	return db


def seed(bank, db, lookup):
	for entry, raw in bank.execute("select id,items from entries"):
		for i, item in enumerate(json.loads(raw)):
			key = identity(item)
			db.execute("INSERT INTO parts VALUES (?,?,?)", (entry, i, key))
			if written(entry, item["label"]):
				data = ("{}", "written")
			else:
				data = lookup(entry, i, item)
			if data:
				old = db.execute("SELECT payload FROM keys WHERE hash=?", (key,)).fetchone()
				if old and old[0] != data[0]:
					raise ValueError(f"Conflict: {entry}/{i}")
				db.execute("INSERT OR IGNORE INTO keys VALUES (?,?,?)", (key, *data))
	db.commit()
