import json

import frappe
from frappe.model.document import Document

from lms.lms.flashcard_matching import normalize


class LMSFlashcardDeck(Document):
	def validate(self):
		self.title = self.title.strip()
		self.instruction = (self.instruction or "").strip()
		if not self.title or max(len(self.title), len(self.instruction)) > 140:
			frappe.throw("Укажите название квиза. Название и инструкция — до 140 символов каждое.")
		cards = json.loads(self.cards)
		if not isinstance(cards, list) or not cards:
			frappe.throw("Добавьте хотя бы одну карточку.")
		clean = []
		for number, card in enumerate(cards, 1):
			if not isinstance(card, dict) or not isinstance(card.get("prompt"), str):
				frappe.throw(f"Проверьте вопрос в карточке № {number}.")
			prompt = card["prompt"].strip()
			variants = card.get("answers")
			if not prompt or len(prompt) > 500 or not isinstance(variants, list) or not variants:
				frappe.throw(f"Карточка № {number}. Нужны вопрос до 500 символов и хотя бы один ответ.")
			answers = {}
			for value in variants:
				if not isinstance(value, str) or not value.strip() or len(value.strip()) > 250:
					frappe.throw(f"Карточка № {number}. Укажите ответ длиной от 1 до 250 символов.")
				answers.setdefault(normalize(value), value.strip())
			clean.append(dict(prompt=prompt, answers=list(answers.values())))
		self.cards = json.dumps(clean, ensure_ascii=False)
		self.card_count = len(clean)
