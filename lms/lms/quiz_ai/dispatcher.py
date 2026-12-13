"""RQ bridge. Only the main thread touches Frappe. A stream is acknowledged after SQL commit."""

import hashlib
import io
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Timer

import frappe
from frappe.utils import add_to_date, get_datetime, now_datetime, strip_html
from frappe.utils.background_jobs import get_redis_conn
from PIL import Image
from redis.exceptions import RedisError

from . import agent, client, grading, homework, runs

SLOTS = "lms:grader:slots:v1"
LIMIT = 10
CLAIM = """
local now = tonumber(redis.call('TIME')[1])
redis.call('ZREMRANGEBYSCORE',KEYS[1],'-inf',now)
if redis.call('ZCARD',KEYS[1]) >= tonumber(ARGV[1]) then return 0 end
return redis.call('ZADD',KEYS[1],'NX',now+tonumber(ARGV[2])+2,ARGV[3])
"""


def _key(run):
	return "lms:grader:" + frappe.local.site + ":" + run.batch


def _stream(run):
	return _key(run) + (":" + run.name if run.state == "checking" else ":prepare")


def page_progress(run):
	"""Expose only progress counters. Streams can also contain private answers."""
	if run.state != "reading":
		return None
	try:
		latest = get_redis_conn().xrevrange(_stream(run), count=1)
		if latest:
			entry = json.loads(latest[0][1][b"data"])
			if entry.get("stage") == "reading" and entry.get("total"):
				return {"page": int(entry["page"]), "total": int(entry["total"])}
	except (RedisError, ValueError, KeyError):
		return None
	return None


def _publish(redis, stream, event):
	with redis.pipeline() as pipe:
		pipe.xadd(stream, {"data": json.dumps(event)})
		pipe.expire(stream, 3600)
		pipe.execute()


def invoke(redis, stream, payload):
	"""Private stdin/stdout RPC with a hard process deadline, including blocked model calls."""
	try:
		with subprocess.Popen(
			[sys.executable, "-B", str(Path(__file__).with_name("agent.py"))],
			stdin=subprocess.PIPE,
			stdout=subprocess.PIPE,
			stderr=subprocess.DEVNULL,
			env={"PATH": os.defpath, "PYTHONIOENCODING": "utf-8", "PYTHONNOUSERSITE": "1"},
			cwd="/",
		) as process:
			timer = Timer(max(0, payload["until"] - time.time()), process.kill)
			timer.start()
			try:
				process.stdin.write(json.dumps(payload, ensure_ascii=False).encode())
				process.stdin.close()
				for line in process.stdout:
					if time.time() < payload["until"]:
						_publish(redis, stream, json.loads(line))
				if process.wait():
					raise RuntimeError("agent stopped")
			finally:
				timer.cancel()
				if process.poll() is None:
					process.kill()
		_publish(redis, stream, {"done": True})
	except Exception:
		_publish(redis, stream, {"failed": True})


def _validate(run, doc):
	if run.assignment:
		hw = frappe.db.get_value(runs.HW, run.assignment, ["student", "cancelled"], as_dict=True)
		if not hw or hw.cancelled or hw.student != doc.member:
			raise ValueError("assignment changed")
	if runs.fingerprint(doc, run.assignment, json.loads(run.targets)) != run.fingerprint:
		raise ValueError("inputs changed")


def _payload(group, redis, prepare):
	config = client.settings()
	config["model"] = frappe.conf.get("lms_quiz_grader_model") or client.MODEL
	tasks, sheets, sources, criteria = [], {}, [], {}
	seen = set()
	for run in group:
		doc = frappe.get_doc(runs.SUB, run.submission)
		_validate(run, doc)
		targets = json.loads(run.targets)
		keyed = grading.usable_keys(
			{r.question_name: r.question_type for r in doc.result if r.question_type != "Open Ended"}
		)
		for r in doc.result:
			if r.name not in targets and r.question_type != "Open Ended":
				continue
			ref = frappe.db.get_value(
				"LMS Quiz Reference", r.question_name, ["reference", "source_image"], as_dict=True
			)
			image = None
			if ref and ref.source_image:
				with Image.open(io.BytesIO(frappe.get_doc("File", ref.source_image).get_content())) as im:
					sources.append(client.jpeg(im))
					image = len(sources)
			elif "<img" in (r.question or "").lower():
				continue
			criteria[r.name] = ref.reference if ref else ""
			options = {}
			if r.question_type == "Choices":
				from lms.lms.doctype.lms_quiz.lms_quiz import get_question_details

				source = get_question_details(r.question_name)
				options = {
					i: strip_html(source[f"option_{i}"]) for i in range(1, 11) if source.get(f"option_{i}")
				}

			tasks.append(
				dict(
					id=r.name,
					scope=doc.name,
					title=doc.quiz_title,
					kind=r.question_type,
					options=options,
					needs_judgment=r.question_name not in keyed or bool((r.answer or "").strip()),
					number=r.source_number or r.idx,
					position=r.quiz_position or r.idx,
					text=strip_html(r.question or ""),
					image=image,
					typed=strip_html(r.answer or "") if r.name in targets else "",
				)
			)
		for doctype, scope, row in runs.attachments(doc, run.assignment):
			if (doctype, row.name) in seen:
				continue
			seen.add((doctype, row.name))
			pages, texts = grading._pages([row], doctype)
			for number, value in enumerate(pages + texts, 1):
				key = hashlib.sha256(value.encode()).hexdigest()
				if key in sheets:
					if scope != sheets[key]["scope"] and "shared" in (scope, sheets[key]["scope"]):
						sheets[key]["scope"] = "shared"
					continue
				sheets[key] = dict(
					scope=scope,
					text=value if texts else "",
					image=value if pages else "",
					file=row.file_name,
					attachment=row.name,
					page=number,
				)
				if len(sheets) > 40 or sum(len(s["text"]) for s in sheets.values()) > 100000:
					raise ValueError("oversized batch")
	data = dict(config=config, tasks=tasks, sources=sources, sheets=sheets, operation="prepare")
	if not prepare:
		mapped = json.loads(redis.get(_key(group[0])))
		selected = {}
		for task in tasks:
			key = task["id"]
			if key in mapped and key in targets:
				entry = mapped[key]
				entry["task"]["image"] = task["image"]
				selected[key] = entry
		required = {part["page"] for item in selected.values() for part in item["parts"]}
		data.update(
			operation="check", mapped=selected, criteria=criteria, sheets={p: sheets[p] for p in required}
		)
	return data


def _apply(run, events, failed):
	doc = frappe.get_doc(runs.SUB, run.submission, for_update=True)
	results, report = {}, {}
	try:
		_validate(run, doc)
	except ValueError:
		events = []
		failed = True
	by_id = {r.name: r for r in doc.result if r.name in json.loads(run.targets) and r.ai_status == "pending"}
	keyed = grading.usable_keys(
		{r.question_name: r.question_type for r in by_id.values() if r.question_type != "Open Ended"}
	)
	for event in events:
		row = by_id.get(event.get("row"))
		item = event.get("result")
		if not row or not isinstance(item, dict):
			continue
		report[row.name] = dict(
			number=row.source_number or row.idx,
			evidence=event.get("evidence", []),
			reason=str(item.get("reason") or "")[:1500],
			reference=str(item.get("reference_answer") or "")[:2000],
		)
		if row.question_type == "Open Ended":
			count = agent.subpart_count(strip_html(row.question or ""))
			if not agent.consistent_parts(item, count):
				continue
		answer = item.get("answer")
		if not isinstance(answer, str) or not answer.strip() or len(answer) > 2000 or "<" in answer:
			continue
		if row.question_type == "Open Ended" or row.question_name not in keyed or (row.answer or "").strip():
			if item.get("status") == "checked" and type(item.get("correct")) is bool:
				results[row.name] = (answer, item["correct"])
		elif item.get("status") == "read":
			results.update(
				grading._verdicts(
					[row], {"results": [dict(number=row.source_number, answer=answer, verdict="read")]}
				)
			)
	for key, row in by_id.items():
		entry = report.setdefault(
			key,
			dict(
				number=row.source_number or row.idx,
				reason="Не удалось однозначно определить решение. Проверьте вручную.",
				evidence=[],
			),
		)
		entry["verdict"] = (
			("Зачтено" if results[key][1] else "Не зачтено") if key in results else "Нужна проверка"
		)
	expired = runs.remaining(run) <= 0
	# Only the pipe reader can publish results, and it drops events past the hard deadline.
	grading._finish(doc.name, results, final=True, run_id=run.name, timely=True)
	state = "timeout" if expired else "failed" if failed else "done"
	frappe.db.set_value(runs.RUN, run.name, {"state": state, "report": json.dumps(report)})


def _collect(redis, group):
	run = group[0]
	stream = _stream(run)
	events = [json.loads(fields[b"data"]) for _, fields in redis.xrange(stream)]
	for event in events:
		if event.get("error_type"):
			frappe.logger("lms").warning("Agent failed (%s): %s", run.name, event["error_type"])
	failed = not grading.enabled() or runs.remaining(run) <= 0 or any(e.get("failed") for e in events)
	preparing = run.state != "checking"
	if not failed and not any(e.get("done") for e in events):
		stages = [e["stage"] for e in events if e.get("stage") in ("reading", "matching")]
		if preparing and stages and stages[-1] != run.state:
			for r in group:
				frappe.db.set_value(runs.RUN, r.name, "state", stages[-1])
		return
	if not run.submission:
		homework.finish(run, events, failed)
	elif preparing and not failed:
		mapped = next(e["mapped"] for e in events if "mapped" in e)
		redis.setex(_key(run), 86400, json.dumps(mapped))
		spent = math.ceil((now_datetime() - get_datetime(run.started)).total_seconds())
		for r in group:
			frappe.db.set_value(runs.RUN, r.name, dict(state="ready", deadline=None, spent=spent))
	else:
		for r in group:
			_apply(r, events, failed)
	frappe.db.commit()
	redis.delete(stream)
	redis.zrem(SLOTS, stream)
	if not frappe.db.exists(runs.RUN, {"batch": run.batch, "state": ("in", runs.ACTIVE)}):
		redis.delete(_key(run))


def _launch(redis, pool, group):
	prepare = bool(group[0].submission) and group[0].state == "queued"
	now = now_datetime()
	budget = client.TIMEOUT - group[0].spent
	for r in group:
		r.state = "extracting" if prepare else "checking"
		r.started = now
		r.deadline = add_to_date(now, seconds=budget)
	stream = _stream(group[0])
	if not redis.eval(CLAIM, 1, SLOTS, LIMIT, max(0, budget), stream):
		return False
	for r in group:
		frappe.db.set_value(runs.RUN, r.name, dict(state=r.state, started=now, deadline=r.deadline))
	frappe.db.commit()
	try:
		if not grading.enabled() or budget <= 0:
			raise TimeoutError
		data = _payload(group, redis, prepare) if group[0].submission else homework.payload(group[0])
		data["until"] = time.time() + runs.remaining(group[0])
		pool.submit(invoke, redis, stream, data)
	except Exception as exc:
		frappe.logger("lms").warning("Agent input rejected (%s): %s", group[0].name, type(exc).__name__)
		_publish(redis, stream, {"failed": True})
	return True


def pump():
	"""Bound the RQ job lifetime. A later pump can consume any orphaned streams."""
	# A student may have woken the dispatcher. Never attribute other students’ grades to them.
	frappe.set_user("Administrator")
	redis = get_redis_conn()
	lock = redis.lock("lms:grader:pump:" + frappe.local.site, timeout=1325)
	if not lock.acquire(blocking=False):
		return
	try:
		stop = time.monotonic() + 600
		with ThreadPoolExecutor(max_workers=LIMIT) as pool:
			while True:
				frappe.db.commit()
				rows = frappe.get_all(
					runs.RUN,
					filters={"state": ("in", runs.ACTIVE)},
					fields=[
						"name",
						"state",
						"batch",
						"assignment",
						"submission",
						"spent",
						"targets",
						"started",
						"deadline",
						"fingerprint",
					],
					order_by="creation asc, name asc",
				)
				if not rows:
					break
				groups = {}
				for r in rows:
					key = r.name if r.state in ("ready", "checking") else r.batch
					groups.setdefault(key, []).append(r)
				active_ids = {r.name for r in rows}
				running = False
				for group in groups.values():
					if group[0].deadline:
						_collect(redis, group)
						running = True
				for group in groups.values():
					run = group[0]
					if run.deadline:
						continue
					if not run.submission and active_ids.intersection(json.loads(run.targets)):
						continue
					# After intake closes, finish prepared attempts if their remaining
					# budget still fits within the RQ job's drain window.
					overtime = time.monotonic() - stop
					if overtime >= 0 and (run.state != "ready" or overtime > run.spent + 5):
						continue
					if not _launch(redis, pool, group):
						break
					running = True
				if not running or time.monotonic() > stop + 620:
					break
				time.sleep(1)
	finally:
		lock.release()
