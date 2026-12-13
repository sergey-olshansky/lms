"""Resume the full bank in the bench environment, using only private public-task exports."""

import argparse
import json
import sqlite3
from pathlib import Path

from lms.lms.laboratory.solving import run

if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("site", type=Path)
	args = parser.parse_args()
	private = args.site / "private"
	config = json.loads((args.site / "site_config.json").read_text())
	db = sqlite3.connect("file:" + str(private / "laboratory-keys.sqlite") + "?mode=rw", uri=True, timeout=30)
	bank = sqlite3.connect("file:" + str(private / "laboratory.sqlite") + "?mode=ro", uri=True)
	entries = bank.execute("""SELECT id,items FROM entries ORDER BY
		CASE WHEN slot=0 THEN 0 ELSE 1 END,row_number() over(partition by source order by rowid),id""").fetchall()
	run(
		bank,
		db,
		dict(api_key=config["zai_api_key"], url="https://api.z.ai/api/coding/paas/v4/chat/completions"),
		entries,
		workers=3,
		passes=5,
	)
