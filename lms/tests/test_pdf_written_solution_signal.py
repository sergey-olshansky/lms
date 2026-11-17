# Copyright (c) 2026, tutor LMS contributors
# For license information, please see license.txt

"""Owner clarification #1904-C: an extracted answer longer than 40 characters
is the heuristic SIGNAL the PDF import gives the AI/agent classifier — a long
printed answer looks like a full written solution, so the task may belong to
the teacher-checked «written solution» question type instead of the
auto-checked final-answer type.

The contract pinned here:

- The per-task extraction request states the signal and its threshold, and
  carries the deterministic extracted-answer length alongside the answer.
- The agent's ``written_solution`` verdict is normalized (bool, "true"/"false"
  or absent), and such a task leaves the option machinery entirely.
- The verdict is never manufactured server-side: a long answer alone does not
  force the type — only the agent's decision does. The user can change the
  saved type afterwards (the quiz editor offers every type).
"""

import unittest
from pathlib import Path

from frappe.tests import IntegrationTestCase

from lms.lms import chemedge_pdf_import


def _candidate(answer: str) -> dict:
	"""A minimal template candidate: one task with one source region."""
	return {
		"title": "Signal fixture",
		"parsed_ok": True,
		"tasks": [
			{
				"number": 7,
				"source_number": 7,
				"question": "[7] Explain your solution.",
				"answer": answer,
				"options": [],
				"correct_options": [],
				"region_refs": ["r1"],
			}
		],
		"regions": {
			"r1": {
				"page_number": 1,
				"page_width": 100.0,
				"page_height": 100.0,
				"bbox": (0.0, 0.0, 10.0, 10.0),
				"text": "[7] Explain your solution.",
				"kind": "task",
				"embedded_images": 0,
			}
		},
	}


def _entry() -> dict:
	return {
		"number": 7,
		"question_pages": [1],
		"context_pages": [],
		"answer_pages": [2],
	}


class TestWrittenSolutionSignal(IntegrationTestCase):
	def test_prompt_states_the_threshold_signal(self):
		pages = ["--- PDF page 1 ---\n[7] Explain your solution.", "--- PDF page 2 ---\n[7] The answer."]
		prompt, content, _allowed, _cache = chemedge_pdf_import._task_extraction_request(
			_entry(), pages, _candidate("Because of the reasoning, the answer follows from the steps."),
			"",
		)
		self.assertIn("written_solution", prompt)
		self.assertIn("longer than 40 characters", prompt)
		self.assertIn("heuristic signal", prompt)
		# The deterministic half: the model cannot miscount the length.
		self.assertIn("EXTRACTED ANSWER LENGTH: 57 characters (threshold 40).", content)

	def test_short_answers_carry_the_length_too(self):
		pages = ["--- PDF page 1 ---\n[7] Explain.", "--- PDF page 2 ---\n[7] 42."]
		_prompt, content, _allowed, _cache = chemedge_pdf_import._task_extraction_request(
			_entry(), pages, _candidate("42"), ""
		)
		self.assertIn("EXTRACTED ANSWER LENGTH: 2 characters (threshold 40).", content)


class TestWrittenSolutionVerdict(IntegrationTestCase):
	def _validate(self, task_over: dict):
		result = {
			"title": "T",
			"tasks": [
				{
					"number": 7,
					"reviewed": True,
					"question": "[7] Explain your solution.",
					"answer": "Because of the reasoning, the answer follows from the steps.",
					"options": [],
					"correct_options": [],
					"source_regions": [{"ref": "r1"}],
					**task_over,
				}
			],
		}
		title, validated = chemedge_pdf_import._validate_ai_tasks(
			result, Path("fixture.pdf"), _candidate("Because of the reasoning, the answer follows from the steps.")
		)
		return validated[0]

	def test_true_verdict_clears_options_and_is_carried(self):
		task = self._validate({"written_solution": True, "options": ["leftover"], "correct_options": [1]})
		self.assertTrue(task["written_solution"])
		self.assertEqual(task["options"], [])
		self.assertEqual(task["correct_options"], [])

	def test_string_verdict_is_coerced(self):
		self.assertTrue(self._validate({"written_solution": "true"})["written_solution"])
		self.assertFalse(self._validate({"written_solution": "false"})["written_solution"])

	def test_absent_verdict_stays_false(self):
		self.assertFalse(self._validate({})["written_solution"])

	def test_length_alone_never_forces_the_type(self):
		# An 80-character answer WITHOUT the agent's verdict stays a regular
		# auto-checked task: the length is a signal, never a rule.
		long_answer = "Because of the reasoning and every written step, the final answer follows."[:80]
		task = self._validate({"answer": long_answer})
		self.assertFalse(task["written_solution"])


if __name__ == "__main__":
	unittest.main()
