import unittest

import frappe
from frappe.tests import IntegrationTestCase

from lms.lms import flashcards
from lms.lms.flashcard_matching import match
from lms.lms.test_helpers import BaseTestUtils


class TestSpelling(unittest.TestCase):
	def test_normalized_variants(self):
		cards = [{"answers": ["формальдегид", "муравьиный альдегид", "Ёж", "о-крезол"]}]
		for reply in ["ФОРМАЛЬДЕГИД", " Муравьиный   альдегид ", "еж", "о – крезол"]:
			self.assertEqual(match(cards, 0, reply), "exact")
		for reply in ["формалдегид", "формалдегит", "муравьиный аледьгид"]:
			self.assertEqual(match(cards, 0, reply), "typo")
		for reply in ["ех", "альдегид", "метанол"]:
			self.assertEqual(match(cards, 0, reply), "wrong")
		self.assertEqual(match(cards, 0, "  "), "skipped")
		self.assertEqual(match(cards, 0, "м-крезол"), "wrong")
		self.assertEqual(match(cards, 0, "o-крезол"), "exact")

	def test_no_guessing_short_answers_positions_or_other_cards(self):
		cards = [{"answers": ["этанол", "бутанол-1", "ПЭТ"]}, {"answers": ["метанол"]}]
		for reply in ["метанол", "бутанол-2", "ПЭ", "бутанол"]:
			self.assertEqual(match(cards, 0, reply), "wrong")
		self.assertEqual(match(cards, 0, "этаонл"), "typo")


class TestFlashcards(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, frappe.session.user)
		frappe.set_user("Administrator")
		token = frappe.generate_hash(length=10)
		self.teacher = BaseTestUtils._create_user(
			f"teacher-{token}@example.com", "Quiz", "Author", ["Course Creator"]
		).name
		self.student = BaseTestUtils._create_user(
			f"student-{token}@example.com", "Quiz", "Student", ["LMS Student"]
		).name

	def test_starters_survive_migration_and_teacher_edits(self):
		flashcards.seed_decks()
		frappe.set_user(self.teacher)
		for name, size in [("organic-names", 47), ("ege-25", 164)]:
			deck = flashcards.load_deck(name, editing=1)
			self.assertEqual(len(deck["cards"]), size)
			for index, card in enumerate(deck["cards"]):
				for variant in card["answers"]:
					self.assertEqual(match(deck["cards"], index, variant), "exact")
		deck.update(title="Изменено", published=0)
		flashcards.save_deck(**deck)
		frappe.set_user("Administrator")
		flashcards.seed_decks()
		self.assertEqual(flashcards.load_deck(deck["name"])["title"], "Изменено")
		frappe.set_user(self.student)
		self.assertRaises(frappe.PermissionError, flashcards.load_deck, deck["name"])

	def test_student_cannot_read_keys_or_write(self):
		frappe.set_user(self.teacher)
		cards = [
			dict(prompt="HCHO", answers=["формальдегид", "муравьиный альдегид", " ФОРМАЛЬДЕГИД "]),
			dict(prompt="CH₃CHO", answers=["ацетальдегид"]),
		]
		name = flashcards.save_deck("Квиз", "", cards, 0)
		draft = flashcards.load_deck(name, editing=1)
		self.assertEqual(len(draft["cards"][0]["answers"]), 2)
		frappe.set_user(self.student)
		self.assertNotIn(name, [row.name for row in flashcards.catalog()["decks"]])
		self.assertRaises(frappe.PermissionError, flashcards.load_deck, name)
		self.assertRaises(frappe.PermissionError, flashcards.answer, name, draft["version"], 0, "")
		self.assertRaises(frappe.PermissionError, flashcards.save_deck, **draft)
		self.assertRaises(frappe.PermissionError, flashcards.save_deck, "Квиз", "", cards, 1)
		frappe.set_user(self.teacher)
		draft["published"] = 1
		flashcards.save_deck(**draft)
		self.assertRaises(frappe.ValidationError, flashcards.save_deck, **draft)
		frappe.set_user(self.student)
		self.assertFalse(frappe.has_permission(flashcards.DECK, "read", name))
		self.assertRaises(frappe.PermissionError, flashcards.load_deck, name, editing=1)
		view = flashcards.load_deck(name)
		self.assertEqual(view["cards"], [dict(prompt="HCHO"), dict(prompt="CH₃CHO")])
		self.assertRaises(frappe.ValidationError, flashcards.answer, name, draft["version"], 0, "тест")
		for value, result in [
			("Муравьиный альдегид", "exact"),
			("формалдегид", "typo"),
			("", "skipped"),
			("вода", "wrong"),
		]:
			reply = flashcards.answer(name, view["version"], 0, value)
			self.assertEqual(reply["result"], result)
			self.assertEqual(reply["answers"], cards[0]["answers"][:2])
		self.assertRaises(frappe.ValidationError, flashcards.answer, name, view["version"], -1, "")
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, flashcards.catalog)
		self.assertRaises(frappe.PermissionError, flashcards.load_deck, name)

	def test_invalid_data(self):
		frappe.set_user(self.teacher)
		for cards in [[], [{}], [dict(prompt=" ", answers=["x"])], [dict(prompt="X", answers=[" "])]]:
			self.assertRaises(frappe.ValidationError, flashcards.save_deck, "Квиз", "", cards, 1)
