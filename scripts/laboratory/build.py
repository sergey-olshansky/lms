"""Offline compiler. Read only vetted statements; never distribute the input or DB with the app."""

import argparse
import hashlib
import io
import json
import re
import sqlite3
from pathlib import Path

import resvg_py
from bs4 import BeautifulSoup
from PIL import Image


def compile_bank(manifest, root, output):
	db = sqlite3.connect(output)
	db.executescript("""
    CREATE TABLE entries (id TEXT PRIMARY KEY, source TEXT, title TEXT, slot INTEGER,
        size INTEGER, searchable TEXT, items TEXT);
    CREATE INDEX by_slot ON entries(slot,source);
    CREATE TABLE images (id TEXT PRIMARY KEY, content BLOB);
    """)
	images = {}

	def asset(ref):
		if ref not in images:
			path = (root / ref).resolve()
			if not path.is_relative_to(root.parent) or path.suffix.lower() not in {
				".png",
				".jpg",
				".jpeg",
				".gif",
				".svg",
			}:
				raise ValueError(ref)
			raw = path.read_bytes()
			if path.suffix.lower() == ".svg":
				raw = resvg_py.svg_to_bytes(svg_string=raw.decode(), dpi=96, skip_system_fonts=True)
			with Image.open(io.BytesIO(raw)) as img:
				png = io.BytesIO()
				img.save(png, format="PNG")
			content = png.getvalue()
			key = hashlib.sha256(content).hexdigest()
			db.execute("INSERT OR IGNORE INTO images VALUES (?,?)", (key, content))
			images[ref] = key
		return images[ref]

	def clean(html):
		soup = BeautifulSoup(html, "html.parser")
		for tag in soup.select("select, input, button, textarea, script, style, iframe, object"):
			tag.decompose()
		for tag in list(soup.find_all(True)):
			if tag.name == "img":
				tag.attrs = {"src": "asset:" + asset(tag["src"])}
			elif tag.name in ("msub", "msup", "msubsup", "mover", "munderover"):
				children = tag.find_all(recursive=False)
				for i, child in enumerate(children[1:]):
					child.wrap(
						soup.new_tag(
							"sub" if i == 0 and tag.name in ("msub", "msubsup", "munderover") else "sup"
						)
					)
				tag.unwrap()
			elif tag.name in "p br b strong em i u sub sup table tbody tr th td div span ol ul li".split():
				tag.attrs = {
					k: v for k, v in tag.attrs.items() if k in ("rowspan", "colspan") and str(v).isdigit()
				}
			else:
				tag.unwrap()
		plain = soup.get_text(" ", strip=True)
		if not plain and not soup.img:
			raise ValueError("Empty question")
		return str(soup), plain

	records = json.loads(manifest.read_text())
	for entry in records["blocks"] + records["samples"]:
		parts = []
		words = [entry["id"], entry["title"]]
		for item in entry["items"]:
			html, text = clean(item["html"])
			words.append(text)
			parts.append(
				dict(
					label=item["label"],
					html=html,
					marks=item["marks"],
					sig=item.get("sig", ""),
					uid="-".join(item.get("id", "").split("-")[:2]),
				)
			)
		db.execute(
			"INSERT INTO entries VALUES (?,?,?,?,?,?,?)",
			(
				entry["id"],
				entry["source"],
				entry["title"],
				entry.get("slot", 0),
				len(parts),
				" ".join(words).casefold(),
				json.dumps(parts, ensure_ascii=False),
			),
		)
	db.commit()
	db.close()


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	for key in ("manifest", "root", "output"):
		parser.add_argument(key, type=Path)
	args = parser.parse_args()
	compile_bank(args.manifest, args.root.resolve(), args.output)
