"""A separate frozen exercise for each issued homework requirement."""

import json

import frappe
from frappe.utils import now_datetime

from lms.lms import homework_service as service
from lms.lms.flashcards import DECK, evaluate, fronts, resolve_mode
from lms.lms.homework_sources import REQUIREMENT_FLASHCARDS

STATE = "LMS Homework Flashcards"


def freeze(assignment, items):
	modes = {item.flashcards: item.answer_mode for item in items if item.source_type == "Flashcards"}
	for row in assignment.requirements:
		if row.requirement_type != REQUIREMENT_FLASHCARDS:
			continue
		deck = frappe.db.get_value(
			DECK,
			{"name": row.flashcards, "published": 1},
			["title", "instruction", "card_count", "cards", "answer_mode", "has_choices"],
			as_dict=True,
		)
		if not deck:
			frappe.throw("Квиз не опубликован. Проверьте состав домашней работы.")
		row.label = deck.title
		row.path = f"Квизы / {deck.title}"
		state = frappe.new_doc(STATE)
		state.instruction = deck.instruction
		state.answer_mode = resolve_mode(deck, modes[row.flashcards])
		state.card_count = deck.card_count
		state.cards = deck.cards
		state.results = "[]"
		state.insert(set_name=row.name, ignore_permissions=True)


def attach_progress(rows):
	by_id = {row["id"]: row for row in rows if row.get("flashcards")}
	if not by_id:
		return
	for state in frappe.get_all(
		STATE, filters={"name": ("in", list(by_id))}, fields=["name", "card_count", "results", "answer_mode"]
	):
		results = json.loads(state.results)
		by_id[state.name]["answer_mode"] = state.answer_mode
		by_id[state.name]["flashcard_progress"] = dict(
			total=state.card_count,
			answered=len(results),
			correct=sum(result in ("exact", "typo") for result in results),
			skipped=results.count("skipped"),
		)


def _exercise(homework, name, *, lock=False):
	doc = frappe.get_doc("LMS Homework Assignment", homework, for_update=lock)
	user = frappe.session.user
	if user == "Guest" or (user not in (doc.student, doc.teacher) and not service._is_privileged()):
		frappe.throw("Нет доступа к этой работе.", frappe.PermissionError)
	service._refuse_cancelled(doc)
	for row in doc.requirements:
		if row.requirement_type == REQUIREMENT_FLASHCARDS and row.flashcards == name:
			return doc, row, frappe.get_doc(STATE, row.name, for_update=lock)
	frappe.throw("В этой работе нет такого квиза.", frappe.PermissionError)


def load(homework, name):
	doc, row, state = _exercise(homework, name)
	preview = doc.student != frappe.session.user or doc.status in (service.STATUS_REVIEW, service.STATUS_DONE)
	return dict(
		name=name,
		homework=doc.name,
		title=row.label,
		instruction=state.instruction or "",
		published=1,
		version=state.name,
		answer_mode=state.answer_mode,
		cards=fronts(json.loads(state.cards), state.answer_mode),
		results=[] if preview else json.loads(state.results),
		preview=preview,
	)


def answer(homework, name, version, index, reply):
	# Lock in the same order as assignment updates. Two tabs cannot advance the same card twice.
	doc, row, state = _exercise(homework, name, lock=True)
	if state.name != version:
		frappe.throw("Откройте квиз заново из домашней работы.")
	feedback = evaluate(json.loads(state.cards), index, reply, state.answer_mode)
	if doc.student != frappe.session.user or row.status in service.COMPLETED_STATUSES:
		return feedback
	if doc.status not in (service.STATUS_TO_DO, service.STATUS_IN_PROGRESS):
		return feedback
	results = json.loads(state.results)
	if index != len(results):
		frappe.throw("Прогресс изменился. Откройте квиз заново, чтобы продолжить.")
	results.append(feedback["result"])
	frappe.db.set_value(STATE, state.name, "results", json.dumps(results))
	if not doc.first_opened_at:
		service._start(doc)
	if len(results) == state.card_count:
		row.status = "Completed"
		row.completed_at = now_datetime()
		row.proof_type = STATE
		row.proof_name = state.name
		service._refresh_counts(doc)
		doc.flags.homework_service = True
		doc.save(ignore_permissions=True)
	return feedback
