"""Private grading index for an immutable statement bank. Never serve this file as an asset."""

import hashlib
import json
import re
import sqlite3
from pathlib import Path


def identity(item):
	return hashlib.sha256((str(item["label"]) + "\0" + item["html"]).encode()).hexdigest()


def written(entry, label):
	label = str(label)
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
