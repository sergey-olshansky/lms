"""Recover missing test positions without trusting answer order or the offered subset."""

from collections import Counter

import frappe


def missing_positions(submissions, results):
	"""Resolve only unambiguous (quiz, question) pairs. Never renumber an existing result."""
	by_attempt = {s.name: s.quiz for s in submissions}
	legacy = [r for r in results if not r.quiz_position and r.question_name]
	if not legacy:
		return {}

	# A retake can offer just question 17. Its answer index and question_pool
	# index are both 1, but the comparison and recommendations must still say 17.
	quizzes = {by_attempt[r.parent] for r in legacy if by_attempt.get(r.parent)}
	if not quizzes:
		return {}
	# Match the ordered, resolvable quiz list used by submit_quiz. A raw
	# child idx is a sort key, not the ordinal printed on the sheet.
	ordered = frappe.get_all(
		"LMS Quiz Question",
		filters={"parenttype": "LMS Quiz", "parent": ("in", sorted(quizzes))},
		fields=["parent", "question", "idx"],
		order_by="parent asc, idx asc",
	)
	if not ordered:
		return {}
	existing = set(
		frappe.get_all(
			"LMS Question",
			filters={"name": ("in", list({r.question for r in ordered if r.question}))},
			pluck="name",
		)
	)
	positions = {}
	ordinal = Counter()
	for q in ordered:
		if q.question not in existing:
			continue
		key = (q.parent, q.question)
		ordinal[q.parent] += 1
		positions[key] = None if key in positions else ordinal[q.parent]

	candidates = {}
	counts = Counter((r.parent, r.quiz_position) for r in results if r.quiz_position)
	for r in legacy:
		number = positions.get((by_attempt.get(r.parent), r.question_name))
		if number and number > 0:
			candidates[r.name] = (r.parent, number)
			counts[r.parent, number] += 1
	# Keep the raw points but omit ambiguous/deleted items from numbered cells.
	return {name: pair[1] for name, pair in candidates.items() if counts[pair] == 1}
