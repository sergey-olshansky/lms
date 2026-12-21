import json
import unittest
from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase

from lms.lms import flashcards
from lms.lms.flashcard_matching import match, normalize
from lms.lms.test_helpers import BaseTestUtils


class TestSpelling(unittest.TestCase):
	def test_starter_options_have_no_conflicts_in_either_mode(self):
		for name in flashcards.STARTERS:
			path = Path(__file__).with_name("flashcards") / f"{name}.json"
			cards = json.loads(path.read_text(encoding="utf-8"))["cards"]
			for index, card in enumerate(cards):
				with self.subTest(deck=name, card=index + 1):
					self.assertGreaterEqual(len(card["wrong"]), 3)
					options = card["answers"] + card["wrong"]
					self.assertEqual(len(options), len({normalize(option) for option in options}))
					for option in options:
						expected = "exact" if option in card["answers"] else "wrong"
						self.assertEqual(match(cards, index, " " + option.upper() + " "), expected)
						result = flashcards.evaluate(cards, index, option, "choice")
						self.assertEqual(result["result"], expected)
						self.assertEqual(result["answers"], card["answers"])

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

	def test_assigned_deck_is_private_resumable_and_frozen(self):
		from lms.lms import homework_api as hw

		frappe.set_user(self.teacher)
		cards = [
			dict(prompt="HCHO", answers=["формальдегид", "муравьиный альдегид"]),
			dict(prompt="CH₃CHO", answers=["ацетальдегид"]),
			dict(prompt="CH₃OH", answers=["метиловый спирт"]),
		]
		deck = flashcards.save_deck("Квиз", "", cards, 1)
		item = dict(source_type="Flashcards", name=deck, title="fake")
		template = hw.save_homework(title="Тренировка", items=[item, item])["name"]
		copy = hw.copy_homework(template)["name"]
		self.assertEqual(hw.get_homework(copy)["counts"]["flashcards"], 1)
		assignment = hw.assign_homework(template, self.student)["name"]
		args = dict(name=deck, homework=assignment)
		version = flashcards.load_deck(**args)["version"]
		flashcards.answer(deck, version, 0, "вода", assignment)
		self.assertEqual(hw.get_homework_assignment(assignment)["status"], "To Do")
		draft = flashcards.load_deck(deck, editing=1)
		draft.update(title="Изменено", published=0, cards=cards[:1])
		flashcards.save_deck(**draft)
		self.assertRaises(frappe.ValidationError, hw.save_homework, title="Ещё", items=[item])
		frappe.set_user(self.student)
		self.assertFalse(frappe.has_permission("LMS Homework Flashcards", "read", version))
		self.assertRaises(frappe.PermissionError, flashcards.load_deck, "other", homework=assignment)
		view = flashcards.load_deck(**args, editing=1)
		self.assertEqual(view["cards"], [dict(prompt=c["prompt"]) for c in cards])
		self.assertEqual(view["results"], [])
		self.assertRaises(frappe.ValidationError, flashcards.answer, deck, version, 1, "", assignment)
		reply = flashcards.answer(deck, version, 0, "формалдегид", assignment)
		self.assertEqual(reply["answers"], cards[0]["answers"])
		self.assertEqual(flashcards.load_deck(**args)["results"], ["typo"])
		self.assertRaises(frappe.ValidationError, flashcards.answer, deck, version, 0, "", assignment)
		flashcards.answer(deck, version, 1, "вода", assignment)
		flashcards.answer(deck, version, 2, "", assignment)
		flashcards.answer(deck, version, 1, "ацетальдегид", assignment)
		frappe.set_user(self.teacher)
		detail = hw.get_homework_assignment(assignment)
		self.assertEqual(detail["status"], "In Progress")
		self.assertEqual(detail["completed_requirements"], 1)
		self.assertEqual(detail["total_requirements"], 1)
		self.assertEqual(detail["quizzes_total"], 0)
		row = detail["requirements"][0]
		self.assertEqual(row["label"], "Квиз")
		self.assertEqual(row["flashcard_progress"], dict(answered=3, correct=1, skipped=1, total=3))
		self.assertNotIn("формальдегид", str(detail))

	def test_choice_and_manual_homework(self):
		from lms.lms import homework_api as hw

		frappe.set_user(self.teacher)
		card = dict(prompt="HCHO", answers=["формальдегид", "муравьиный альдегид"])
		with self.assertRaises(frappe.ValidationError):
			flashcards.save_deck("Квиз", "", [card], 1, answer_mode="choice")
		card["wrong"] = ["  ФОРМАЛЬДЕГИД "]
		with self.assertRaises(frappe.ValidationError):
			flashcards.save_deck("Квиз", "", [card], 1)
		card["wrong"] = ["формалдегид", "ацетальдегид"]
		deck = flashcards.save_deck("Квиз", "", [card], 1, answer_mode="choice")
		view = flashcards.load_deck(deck)
		self.assertCountEqual(view["cards"][0]["options"], card["answers"] + card["wrong"])
		self.assertNotIn("answers", view["cards"][0])
		manual = flashcards.load_deck(deck, mode="manual")
		self.assertEqual(manual["cards"], [{"prompt": "HCHO"}])
		for reply in card["answers"]:
			self.assertEqual(flashcards.answer(deck, view["version"], 0, reply)["result"], "exact")
		for mode in ("manual", "choice"):
			self.assertEqual(flashcards.answer(deck, view["version"], 0, "формалдегид", mode=mode)["result"], "wrong")
		item = dict(name=deck, source_type="Flashcards", answer_mode="manual")
		t = hw.save_homework(title="Ввод", items=[item])["name"]
		manual_hw = hw.assign_homework(t, self.student)["name"]
		item.update(answer_mode="choice")
		hw.save_homework(name=t, title="Выбор", items=[item])
		other = hw.copy_homework(t)["name"]
		from lms.lms import homework_pdf

		payload = homework_pdf._template_payload(frappe.get_doc("LMS Homework", other))
		links = "".join(homework_pdf._material_lines(payload["requirements"]))
		self.assertIn(f"flashcards/{deck}?mode=choice", links)
		choice_hw = hw.assign_homework(other, self.student)["name"]
		frappe.set_user(self.student)
		self.assertNotIn("options", flashcards.load_deck(deck, homework=manual_hw, mode="choice")["cards"][0])
		view = flashcards.load_deck(deck, homework=choice_hw, mode="manual")
		self.assertIn("options", view["cards"][0])
		with self.assertRaises(frappe.ValidationError):
			flashcards.answer(deck, view["version"], 0, "не из списка", choice_hw, mode="manual")
		self.assertEqual(flashcards.answer(deck, view["version"], 0, card["answers"][1], choice_hw)["result"], "exact")
		self.assertEqual(hw.get_homework_assignment(manual_hw)["completed_requirements"], 0)
		self.assertEqual(hw.get_homework_assignment(choice_hw)["completed_requirements"], 1)

	def test_assigned_progress_is_scoped_to_student_and_active_work(self):
		from lms.lms import homework_api as hw

		other = BaseTestUtils._create_user(
			f"other-{frappe.generate_hash(length=10)}@example.com", "Other", "Student", ["LMS Student"]
		).name
		frappe.set_user(self.teacher)
		card = dict(prompt="HCHO", answers=["формальдегид"])
		deck = flashcards.save_deck("Квиз", "", [card, card], 1)
		item = dict(name=deck, source_type="Flashcards")
		with self.assertRaises(frappe.ValidationError):
			hw.save_homework(title="Нет вариантов", items=[dict(item, answer_mode="choice")])
		template = hw.save_homework(title="Химия", items=[item])["name"]
		assignment = hw.assign_homework(template, self.student)["name"]
		frappe.set_user(self.student)
		view = flashcards.load_deck(deck, homework=assignment)
		version = view["version"]
		frappe.set_user(other)
		self.assertRaises(frappe.PermissionError, flashcards.load_deck, deck, homework=assignment)
		self.assertRaises(frappe.PermissionError, flashcards.answer, deck, version, 0, "", assignment)
		frappe.set_user(self.student)
		free = flashcards.load_deck(deck)
		flashcards.answer(deck, free["version"], 0, "формальдегид")
		self.assertEqual(flashcards.load_deck(deck, homework=assignment)["results"], [])
		hw.open_homework(assignment)
		flashcards.answer(deck, version, 0, "", assignment)
		hw.submit_homework_solution(assignment)
		self.assertTrue(flashcards.load_deck(deck, homework=assignment)["preview"])
		flashcards.answer(deck, version, 1, "формальдегид", assignment)
		detail = hw.get_homework_assignment(assignment)
		self.assertEqual(detail["status"], "Review")
		self.assertEqual(detail["requirements"][0]["flashcard_progress"]["answered"], 1)
		frappe.set_user(self.teacher)
		hw.return_homework(assignment, "Продолжите")
		frappe.set_user(self.student)
		self.assertEqual(flashcards.load_deck(deck, homework=assignment)["results"], ["skipped"])
		flashcards.answer(deck, version, 1, "формальдегид", assignment)
		hw.resubmit_homework(assignment)
		frappe.set_user(self.teacher)
		hw.accept_homework(assignment)
		self.assertEqual(hw.get_homework_assignment(assignment)["status"], "Done")
