"""Run in the bench environment with two private SQLite paths. Resumable, no student data."""

import argparse
import io
import json
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor

from bs4 import BeautifulSoup
from keys import identity, result, written
from PIL import Image

from lms.lms.quiz_ai import client

PROMPT = """Реши каждое задание ЕГЭ по химии независимо. Учитывай именно данный порядок вариантов,
индексы, условия, картинки и таблицы. В списках li нумерация с 1. Верни JSON {"rows":[{"id":1,
"kind":"set","count":5,"answer":"24"}]}. id — идентификатор из запроса, НЕ номер задания.
set только для выбора одного или нескольких ответов в любом порядке, count — полное число
вариантов, answer — их правильные НОМЕРА цифрами слитно (НЕ символы элементов). Для соответствия,
сортировки, X и Y — kind=order, count=0, answer — цифры строго в порядке нужных позиций, включая
повторы. Для расчёта kind=number, count=0, answer — число с нужной точностью, без единиц.
Проверь решение подстановкой. При неполном условии или сомнении пропусти задание."""


def solve(batch, config, second):
	tasks, images = [], []
	for i, (_, item) in enumerate(batch, 1):
		soup = BeautifulSoup(item["html"], "html.parser")
		for tag in soup.find_all("img"):
			images.append(item["assets"][tag["src"]])
			tag.replace_with(f"[изображение {len(images)}]")
		for tag in soup.select("div,span,em,i,strong,b"):
			tag.unwrap()
		tasks.append(dict(id=i, number=item["label"], question=" ".join(str(soup).split())))
	try:
		data = client.ask(
			config,
			PROMPT + (" Перепроверь все неверные варианты исключением." if second else ""),
			list(reversed(tasks)) if second else tasks,
			images,
			deadline=time.time() + 300,
		)
		rows = data["rows"]
		if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
			raise ValueError
	except Exception as exc:
		print(
			"request failed",
			type(exc).__name__,
			getattr(getattr(exc, "response", None), "status_code", ""),
			flush=True,
		)
		return None
	out = {}
	for i, (key, item) in enumerate(batch, 1):
		hits = [r for r in rows if r.get("id") == i]
		if len(hits) != 1:
			continue
		row = hits[0]
		try:
			answer, kind = str(row["answer"]), row["kind"]
			count = int(row["count"])
			if kind not in ("set", "order", "number") or (count > 0) != (kind == "set"):
				continue
			if item["modern"]:
				n = int(item["label"])
				if n == 17:
					expected = "order" if "соответств" in item["html"].lower() else "set"
					if kind != expected and "<img" not in item["html"]:
						continue
				elif n in (1, 3, 4, 11, 12, 13, 18):
					if kind != "set":
						continue
				elif kind != ("number" if n >= 26 else "order"):
					continue
			if kind == "order" and not re.fullmatch("[1-9]{2,9}", answer):
				continue
			if kind == "set" and item["html"].count("<li>") not in (0, count):
				continue
			out[key] = result([answer.replace(".", ",")], count, kind == "set")
		except (KeyError, ValueError, TypeError):
			continue
	return out


def run(bank, db, config):
	queue = {}
	for entry, raw in bank.execute("""SELECT id,items FROM entries
		ORDER BY CASE WHEN id IN ('open2024','open2023') THEN 0 WHEN source='ФИПИ' AND slot>0 THEN 1
		WHEN slot=0 THEN 2 ELSE 3 END, row_number() over(partition by slot order by id desc), slot, id DESC"""):
		for item in json.loads(raw):
			if written(entry, item["label"]):
				continue
			key = identity(item)
			if not db.execute("select 1 from parts where hash=?", (key,)).fetchone():
				raise ValueError("Grading index does not match the statement bank")
			item["modern"] = not re.match(r"(demo|early|open)(200.|201.|202[01])", entry)
			if not db.execute("select 1 from keys where hash=?", (key,)).fetchone():
				queue[key] = item
	print("missing", len(queue), flush=True)

	def batches():
		for start in range(0, len(queue), 12):
			window = list(queue)[start : start + 12]
			for p in (1, 2):
				batch = []
				for key in window:
					if db.execute("select 1 from attempts where hash=? and pass=?", (key, p)).fetchone():
						continue
					if db.execute("select 1 from keys where hash=?", (key,)).fetchone():
						continue
					item = queue[key].copy()
					item["assets"] = {}
					for asset in re.findall("asset:[0-9a-f]{64}", item["html"]):
						raw = bank.execute("select content from images where id=?", (asset[6:],)).fetchone()[
							0
						]
						item["assets"][asset] = client.jpeg(Image.open(io.BytesIO(raw)))
					batch.append((key, item))
					if len(batch) >= 6 or sum(len(i["assets"]) for _, i in batch) >= 4:
						yield p, batch
						batch = []
				if batch:
					yield p, batch

	failures = 0
	with ThreadPoolExecutor(max_workers=3) as pool:
		import itertools

		jobs = batches()
		while group := list(itertools.islice(jobs, 3)):
			futures = [(p, b, pool.submit(solve, b, config, p == 2)) for p, b in group]
			for p, b, future in futures:
				answers = future.result()
				if answers is None:
					failures += 1
					if failures >= 4:
						raise RuntimeError("AI unavailable")
					time.sleep(10)
					continue
				failures = 0
				for key, _ in b:
					db.execute("insert into attempts values(?,?,?)", (key, p, answers.get(key)))
					db.execute(
						"""insert or ignore into keys select hash,payload,'glm-5.4 x2' from attempts
						where hash=? and payload is not null group by hash,payload having count(*)=2""",
						(key,),
					)
				db.commit()
				print(
					"pass",
					p,
					"valid",
					len(answers),
					"of",
					len(b),
					"accepted",
					db.execute("select count(*) from keys where source='glm-5.4 x2'").fetchone()[0],
					flush=True,
				)


if __name__ == "__main__":
	from pathlib import Path

	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("site", type=Path)
	args = parser.parse_args()
	private = args.site / "private"
	config = json.loads((args.site / "site_config.json").read_text())
	db = sqlite3.connect("file:" + str(private / "laboratory-keys.sqlite") + "?mode=rw", uri=True, timeout=30)
	bank = sqlite3.connect("file:" + str(private / "laboratory.sqlite") + "?mode=ro", uri=True)
	run(
		bank,
		db,
		dict(api_key=config["zai_api_key"], url="https://api.z.ai/api/coding/paas/v4/chat/completions"),
	)
