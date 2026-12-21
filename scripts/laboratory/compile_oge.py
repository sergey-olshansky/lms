"""Compile a private, deduplicated OGE manifest and bind its proofs to the rendered statements."""

import argparse
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from lms.lms.laboratory import oge
from lms.lms.laboratory.answers import identity
from scripts.laboratory.audit import audit, checksum, emit, read_only
from scripts.laboratory.build import compile_bank


def compile_oge(manifest, output):
	root = manifest.resolve().parent
	data = json.loads(manifest.read_text())
	entries = {}
	signatures = set()
	for section in ("blocks", "samples"):
		for entry in data[section]:
			key = entry["id"]
			if not key.startswith("oge:") or key in entries or bool(entry["slot"]) != (section == "blocks"):
				raise ValueError("Invalid OGE entry")
			oge.validate(entry, entry["items"])
			if entry["slot"]:
				sig = tuple((item["label"], item["sig"]) for item in entry["items"])
				if sig in signatures:
					raise ValueError("Duplicate OGE block")
				signatures.add(sig)
			entries[key] = entry
	if {e["slot"] for e in data["blocks"]} != set(oge.SLOTS):
		raise ValueError("Missing OGE slots")

	output.mkdir(mode=0o700, parents=True, exist_ok=False)
	bank = output / "laboratory-oge.sqlite"
	keys = output / "laboratory-oge-verified.sqlite"
	ledger = output / "proofs.jsonl"
	baseline = output / "index.sqlite"
	compile_bank(manifest, root, bank)
	digest = checksum(bank)
	documents = {}
	rendered = set()
	with (
		closing(sqlite3.connect(baseline)) as index,
		closing(read_only(bank)) as db,
		ledger.open("x") as stream,
	):
		index.executescript("""
			CREATE TABLE parts(entry TEXT, ordinal INTEGER, hash TEXT);
			CREATE TABLE keys(hash TEXT PRIMARY KEY, payload TEXT, source TEXT);
		""")
		for entry, raw in db.execute("SELECT id,items FROM entries ORDER BY id"):
			items = json.loads(raw)
			if entries[entry]["slot"]:
				block = tuple(map(identity, items))
				if block in rendered:
					raise ValueError("Duplicate rendered OGE block")
				rendered.add(block)
			for i, item in enumerate(items):
				h = identity(item)
				index.execute("INSERT INTO parts VALUES (?,?,?)", (entry, i, h))
				for proof in entries[entry]["items"][i].get("proofs", []):
					path = (root / proof["file"]).resolve()
					if not path.is_relative_to(root):
						raise ValueError("Invalid proof path")
					if path not in documents:
						documents[path] = checksum(path)
					if documents[path] != proof["document"]:
						raise ValueError("Changed source document")
					payload = proof["payload"]
					if payload.get("unordered", False) != (int(item["label"]) in oge.UNORDERED):
						raise ValueError("Wrong grading order")
					emit(
						stream,
						dict(
							bank=digest,
							hash=h,
							source=proof["source"],
							document=documents[path],
							method=proof["method"],
							payload=payload,
						),
					)
		index.commit()
	stats = audit(bank, baseline, manifest, ledger, keys)
	counts = {i: Counter() for i in range(1, 24)}
	with closing(read_only(keys)) as db:
		for key, i, status in db.execute("SELECT entry,ordinal,status FROM parts JOIN evidence USING(hash)"):
			entry = entries[key]
			if entry["slot"]:
				number = int(entry["items"][i]["label"])
				counts[number].update(["total", status])
	report = dict(counts=counts, papers=stats["papers"], bank=digest, grading=stats["sha256"])
	(output / "counts.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
	return report


if __name__ == "__main__":
	os.umask(0o077)
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("manifest", type=Path)
	parser.add_argument("output", type=Path)
	print(compile_oge(**vars(parser.parse_args()))["counts"])
