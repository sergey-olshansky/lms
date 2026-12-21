"""Private keys for practice cards. No LMS Quiz submissions, grades or external calls."""

import json
from pathlib import Path

import frappe

from lms.lms.flashcard_matching import match

DECK = "LMS Flashcard Deck"
STARTERS = ("ege-25", "organic-names")


def seed_decks():
	"""Use stable IDs so migrations never overwrite a teacher's changes, including unpublishing."""
	for name in STARTERS:
		if frappe.db.exists(DECK, name):
			continue
		path = Path(__file__).with_name("flashcards") / f"{name}.json"
		data = json.loads(path.read_text(encoding="utf-8"))
		doc = frappe.new_doc(DECK)
		doc.title = data["title"]
		doc.instruction = data["instruction"]
		doc.cards = json.dumps(data["cards"], ensure_ascii=False)
		doc.published = 1
		doc.insert(set_name=name, ignore_permissions=True)


def _roles():
	if frappe.session.user == "Guest":
		frappe.throw("Войдите, чтобы открыть квизы.", frappe.PermissionError)
	return set(frappe.get_roles())


def _can_create(roles):
	return bool(roles & {"Course Creator", "Moderator", "System Manager"})


def _editable(deck, roles):
	return bool(roles & {"Moderator", "System Manager"}) or (
		"Course Creator" in roles and (deck.owner == frappe.session.user or deck.name in STARTERS)
	)


def _open(name, *, editing=False, version=None):
	roles = _roles()
	doc = frappe.get_doc(DECK, name)
	if (editing or not doc.published) and not _editable(doc, roles):
		frappe.throw("Нет доступа к этому квизу.", frappe.PermissionError)
	if version is not None and str(doc.modified) != version:
		frappe.throw("Квиз изменился. Откройте его заново, чтобы увидеть новую версию.")
	return doc


@frappe.whitelist()
def catalog():
	roles = _roles()
	decks = frappe.get_all(
		DECK,
		fields=["name", "title", "instruction", "owner", "card_count", "published"],
		filters={} if _can_create(roles) else {"published": 1},
		order_by="modified desc",
	)
	rows = []
	for deck in decks:
		deck.editable = _editable(deck, roles)
		deck.pop("owner")
		if deck.published or deck.editable:
			rows.append(deck)
	return dict(can_create=_can_create(roles), decks=rows)


@frappe.whitelist()
def load_deck(name: str, editing: int = 0):
	doc = _open(name, editing=editing)
	cards = json.loads(doc.cards)
	return dict(
		name=doc.name,
		title=doc.title,
		instruction=doc.instruction or "",
		published=doc.published,
		version=str(doc.modified),
		cards=cards if editing else [dict(prompt=c["prompt"]) for c in cards],
	)


@frappe.whitelist(methods=["POST"])
def answer(name: str, version: str, index: int, reply: str):
	doc = _open(name, version=version)
	cards = json.loads(doc.cards)
	if not 0 <= index < len(cards) or len(reply) > 250:
		frappe.throw("Проверьте номер карточки и длину ответа.")
	return dict(result=match(cards, index, reply), answers=cards[index]["answers"])


@frappe.whitelist(methods=["POST"])
def save_deck(title: str, instruction: str, cards: list, published: int, name: str = "", version: str = ""):
	if not _can_create(_roles()):
		frappe.throw("Только преподаватели могут создавать квизы.", frappe.PermissionError)
	doc = _open(name, editing=True, version=version) if name else frappe.new_doc(DECK)
	doc.title = title
	doc.instruction = instruction
	doc.published = int(bool(published))
	doc.cards = json.dumps(cards, ensure_ascii=False)
	# The DocType is deliberately private. Only the owner, starter editors and moderators
	# pass the checks above, and clients cannot set ownership or arbitrary fields.
	doc.save(ignore_permissions=True)
	return doc.name
