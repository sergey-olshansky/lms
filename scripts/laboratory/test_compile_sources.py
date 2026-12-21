import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from lms.lms.laboratory import bank, sources
from scripts.laboratory.compile_sources import compile_sources


class TestSources(unittest.TestCase):
	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		path = Path(tmp.name) / "bank.sqlite"
		self.banks = {"oge": path}
		self.out = path.with_name("links.sqlite")
		self.item = {"html": "<p>Example</p>", "label": "23"}
		self.records = []
		with closing(sqlite3.connect(path)) as db, db:
			db.execute("CREATE TABLE entries(id, slot, source, items)")
			for i in (1, 2):
				entry = f"oge:{i}"
				db.execute(
					"INSERT INTO entries VALUES (?,23,'Publisher',?)", (entry, json.dumps([self.item]))
				)
				self.records.append(
					dict(
						exam="oge",
						entry=entry,
						ordinal=0,
						hash=bank.identity(self.item),
						url=f"https://stepenin.ru/{i}",
						locator="№ 23",
					)
				)

	def test_distinct_occurrences_and_ambiguous_legacy_copy(self):
		compile_sources(self.banks, self.records, self.out)
		with closing(sqlite3.connect(self.out)) as db:
			target = {}
			sources._link(db, target, None, "oge_manual", self.item["html"])
			self.assertEqual(target, {})
			sources._link(db, target, sources.token("oge:2", 0, bank.identity(self.item)))
			self.assertEqual(target["source_link"]["url"], self.records[1]["url"])
			db.execute("DELETE FROM links WHERE url=?", (self.records[1]["url"],))
			target = {}
			sources._link(db, target, None, "oge_manual", self.item["html"])
			self.assertEqual(target["source_link"]["url"], self.records[0]["url"])

	def test_reject_unsafe_stale_and_missing_sources(self):
		for url in (
			"javascript:alert(1)",
			"https://stepenin.ru@evil.org/",
			"http://stepenin.ru",
			"https://stepenin.ru.evil.org",
			"https://stepenin.ru/\\evil",
			"https://stepenin.ru/\n",
		):
			self.assertFalse(sources.valid_url(url))
		for records in (
			self.records[:1],
			self.records * 2,
			[self.records[0], dict(self.records[1], hash="old")],
		):
			with self.assertRaises(ValueError):
				compile_sources(self.banks, records, self.out)
			self.assertFalse(self.out.exists())
