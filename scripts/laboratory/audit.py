"""Reconcile a closed statement bank against reviewed, version-bound source records.

Run with PYTHONPATH=. and a private output directory. Neither old keys nor solver
attempts are evidence. The proof ledger is a trusted offline editorial input.
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

from lms.lms.laboratory.answers import identity, result, written


def checksum(path):
	digest = hashlib.sha256()
	with path.open("rb") as stream:
		for chunk in iter(lambda: stream.read(1024 * 1024), b""):
			digest.update(chunk)
	return digest.hexdigest()


def read_only(path):
	return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def check_structure(entry, items, original, images):
	expected = [
		(a["label"], a.get("sig", ""), a["marks"], "-".join(a.get("id", "").split("-")[:2]))
		for a in original["items"]
	]
	actual = [(a["label"], a["sig"], a["marks"], a["uid"]) for a in items]
	if not items or expected != actual:
		raise ValueError(f"{entry}: structure differs from source manifest")
	for item in items:
		refs = re.findall(r'src="asset:([^"]+)"', item["html"])
		if item.get("picture"):
			refs.append(item["picture"])
		if not item["html"].strip() or item["marks"] <= 0 or set(refs) - images:
			raise ValueError(f"{entry}/{item['label']}: invalid statement or missing images")


def proof_index(ledger, bank_hash):
	index = defaultdict(list)
	with ledger.open(encoding="utf-8") as stream:
		for line in stream:
			row = json.loads(line)
			if row["bank"] != bank_hash or not re.fullmatch("[0-9a-f]{64}", row["hash"]):
				raise ValueError("Wrong bank or question hash")
			url = urlparse(row["source"])
			if url.scheme != "https" or not url.hostname or not row["method"].strip():
				raise ValueError("Missing publisher or reconciliation method")
			if not re.fullmatch("[0-9a-f]{64}", row["document"]):
				raise ValueError("Missing document digest")
			payload = result(**row["payload"])
			index[row["hash"]].append((payload, row["source"], row["method"]))
	return index


def classify(proofs, previous, is_written):
	if is_written:
		if proofs:
			raise ValueError("Unexpected short answer for a written question")
		return "written", "written", "{}"
	options = {proof[0] for proof in proofs}
	if len(options) != 1:
		return ("conflict" if options else "missing"), " | ".join(p[1] for p in proofs), None
	payload, source, _ = proofs[0]
	changed = previous is not None and json.loads(previous) != json.loads(payload)
	return ("corrected" if changed else "verified"), source, payload


def emit(stream, data):
	stream.write(json.dumps(data, ensure_ascii=False) + "\n")


def audit(bank, baseline, manifest, ledger, output):
	"""Write a new database and sidecars. Never open either input for writes."""
	digests = {
		name: checksum(path)
		for name, path in (("bank", bank), ("old_keys", baseline), ("manifest", manifest), ("ledger", ledger))
	}
	proofs = proof_index(ledger, digests["bank"])
	data = json.loads(manifest.read_text())
	original = {e["id"]: e for e in data["blocks"] + data["samples"]}
	journal_path = output.with_suffix(".jsonl")
	summary_path = output.with_suffix(".summary.json")
	counts = Counter()
	unique = Counter()
	papers = []
	removed = []
	seen = {}
	temp = output.with_suffix(".partial")
	for path in (temp, output, journal_path, summary_path):
		if path.exists():
			raise FileExistsError(path)
	with (
		closing(read_only(bank)) as statements,
		closing(read_only(baseline)) as old,
		closing(sqlite3.connect(temp)) as db,
		journal_path.open("x", encoding="utf-8") as journal,
	):
		references = {(key, i): h for key, i, h in old.execute("SELECT entry,ordinal,hash FROM parts")}
		active = set()
		images = set()
		for digest, content in statements.execute("SELECT id,content FROM images"):
			if not content.startswith(b"\x89PNG\r\n\x1a\n") or hashlib.sha256(content).hexdigest() != digest:
				raise ValueError(f"Corrupt image: {digest}")
			images.add(digest)

		db.executescript("""
		CREATE TABLE parts(entry TEXT, ordinal INTEGER, hash TEXT NOT NULL, PRIMARY KEY(entry,ordinal));
		CREATE INDEX by_hash ON parts(hash);
		CREATE TABLE keys(hash TEXT PRIMARY KEY, payload TEXT NOT NULL, source TEXT NOT NULL);
		CREATE VIEW ready AS SELECT entry FROM parts LEFT JOIN keys USING(hash)
			GROUP BY entry HAVING COUNT(*)=COUNT(payload);
		CREATE TABLE evidence(hash TEXT PRIMARY KEY, status TEXT NOT NULL, source TEXT,
			previous TEXT, payload TEXT);
		CREATE TABLE quarantine(hash TEXT PRIMARY KEY, reason TEXT NOT NULL);
		""")
		for entry, source, title, size, slot, raw in statements.execute(
			"SELECT id,source,title,size,slot,items FROM entries ORDER BY id"
		):
			items = json.loads(raw)
			if len(items) != size or slot != original[entry].get("slot", 0):
				raise ValueError(entry)
			check_structure(entry, items, original[entry], images)
			summary = Counter()
			for i, item in enumerate(items):
				digest = identity(item)
				if references.pop((entry, i), None) != digest:
					raise ValueError(f"Index is stale: {entry}/{i}")
				db.execute("INSERT INTO parts VALUES (?,?,?)", (entry, i, digest))
				row = old.execute("SELECT payload,source FROM keys WHERE hash=?", (digest,)).fetchone()
				previous, previous_source = row or (None, None)
				state, url, payload = classify(
					proofs.get(digest, []), previous, written(entry, item["label"])
				)
				if digest in seen and state != seen[digest]:
					raise ValueError(f"{digest}: conflicting grading types")
				if digest not in seen:
					db.execute(
						"INSERT INTO evidence VALUES (?,?,?,?,?)", (digest, state, url, previous, payload)
					)
					if payload is not None:
						db.execute("INSERT INTO keys VALUES (?,?,?)", (digest, payload, url))
					else:
						db.execute("INSERT INTO quarantine VALUES (?,?)", (digest, state))
					seen[digest] = state
					unique[state] += 1
				active.add(entry)
				counts[state] += 1
				summary[state] += 1
				emit(
					journal,
					dict(
						entry=entry,
						ordinal=i,
						title=title,
						provider=source,
						item=item,
						hash=digest,
						previous=previous,
						previous_source=previous_source,
						status=state,
						payload=payload,
						sources=proofs.get(digest, []),
					),
				)
			if not slot:
				papers.append(
					dict(
						entry=entry,
						title=title,
						count=size,
						marks=sum(t["marks"] for t in items),
						statuses=summary,
					)
				)
		for (entry, i), digest in references.items():
			if entry in active:
				raise ValueError(f"Orphan item in live entry: {entry}/{i}")
			removed.append([entry, i, digest])
		if {e["id"] for e in data["samples"]} - active:
			raise ValueError("Missing complete papers")
		if proofs.keys() - seen.keys():
			raise ValueError("Ledger contains unbound proofs")
		if not seen or not papers or db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
			raise ValueError("Empty or invalid audit")
		db.commit()
	temp.rename(output)
	stats = dict(
		inputs=digests,
		images=len(images),
		positions=counts,
		unique=unique,
		papers=papers,
		removed_index_records=removed,
		sha256=checksum(output),
	)
	summary_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2))
	return stats


if __name__ == "__main__":
	os.umask(0o077)
	parser = argparse.ArgumentParser(description=__doc__)
	for name in ("bank", "baseline", "manifest", "ledger", "output"):
		parser.add_argument(name, type=Path)
	stats = audit(**vars(parser.parse_args()))
	print(stats["positions"], stats["unique"], len(stats["papers"]), stats["sha256"])
