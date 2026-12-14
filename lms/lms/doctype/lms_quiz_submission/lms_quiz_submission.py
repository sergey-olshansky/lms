# Copyright (c) 2021, FOSS United and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.model.document import Document
from frappe.utils import cint

from lms.lms.html_sanitizer import sanitize_rich_text


class LMSQuizSubmission(Document):
	def validate(self):
		self.validate_if_max_attempts_exceeded()
		self.sanitize_result_html()
		self.validate_marks()
		if not self.flags.get("server_grading"):
			self.validate_grading_flags()
		self.set_review_status()
		states = {row.ai_status for row in self.result if row.ai_status}
		self.ai_state = "pending" if "pending" in states else "manual" if "manual" in states else "done" if states else ""
		# Historical summary-only attempts have no answer rows to recompute.
		if self.result:
			self.set_percentage()

	def sanitize_result_html(self):
		"""A child doctype fires no doc_events, so the parent cleans its rows. Both fields
		render outside the SPA (reports, exports, the jinja portal)."""
		for row in self.result:
			row.answer = sanitize_rich_text(row.answer)
			row.question = sanitize_rich_text(row.question)

	def validate_grading_flags(self):
		"""The explicit per-row grading state (task #35, C01).

		``marks`` is an Int field: Frappe's serialization turns a missing value
		into a stored 0, so an answer nobody judged and a final zero are
		NUMERICALLY IDENTICAL in the database. The ``graded`` check is the only
		signal that separates them, so it is normalized server-side on every
		save: objective rows always carry a machine verdict; the member's own
		saves can never finalize an open answer -- except an answer the SERVER
		itself carried in from an earlier graded attempt (D02), which is named
		in doc flags a client can never write, not in the payload; and only a
		user who may review this quiz may record a manual verdict. A grader
		clearing their input un-finalizes the row again (the grading page writes
		graded=1 for every value typed, including 0, and 0 for a cleared one)."""
		actor = frappe.session.user
		grader_save = bool(actor) and actor not in ("Guest",) and actor != self.member
		server_carried = self.flags.get("carried_graded_questions") or frozenset()
		requested_manual_verdict = False
		for row in self.result:
			if row.ai_status in ("manual", "pending"):
				if grader_save and cint(row.graded):
					requested_manual_verdict = True
					row.ai_status = "reviewed"
				else:
					row.graded = 0
				continue
			if row.question_type != "Open Ended":
				row.graded = 1
				continue
			if not grader_save:
				# Only a server-side carry keeps its recorded verdict through the
				# member's own save; a client-sent graded=1 is rewritten to 0.
				row.graded = 1 if row.question_name in server_carried else 0
			elif cint(row.graded):
				requested_manual_verdict = True
		if requested_manual_verdict and not _may_grade_submission(self.quiz, self.name):
			frappe.throw(
				_("You are not authorized to grade this submission."),
				frappe.PermissionError,
			)

	def set_review_status(self):
		"""Block progress until every deferred question has a confirmed grade.

		The worker can finish a fully checked attempt. Any uncertain answer
		keeps it preliminary until a teacher explicitly completes the review.
		"""
		if not self.is_new() and self.review_status == "final":
			return
		if self.is_new() or not self.review_status:
			self.review_status = (
				"pending_review"
				if any(row.ai_status in ("pending", "manual") or (row.question_type == "Open Ended" and not row.graded) for row in self.result)
				else "final"
			)

	def on_update(self):
		if self.review_status != "pending_review" and not self.has_value_changed("reviewed_on"):
			self.notify_member()
		self.save_lesson_progress_after_grading()

	def save_lesson_progress_after_grading(self):
		"""Card #47: a two-part attempt can only clear the passing threshold after
		the teacher's marks land, so a grading save must retry the lesson write
		the submit path already made. Skipped for the member's own create (the
		submit path just made the same call on the same numbers) and for saves
		that changed no score. The helper re-checks the threshold, the course and
		the locked lesson itself."""
		if not self.get_doc_before_save() or self.review_status == "pending_review":
			return
		if not any(self.has_value_changed(field) for field in ("reviewed_on", "score", "review_status")):
			return
		if not self.quiz:
			return
		from lms.lms.doctype.lms_quiz.lms_quiz import save_progress_after_quiz

		quiz_details = frappe.db.get_value(
			"LMS Quiz",
			self.quiz,
			["name", "title", "total_marks", "passing_percentage", "lesson", "course"],
			as_dict=True,
		)
		if not quiz_details:
			return
		if not quiz_details.lesson or not self.member:
			return
		actor = frappe.session.user
		try:
			# Course progress is scoped to the current session, even on a teacher save.
			frappe.session.user = self.member
			save_progress_after_quiz(quiz_details, self.percentage or 0)
		finally:
			frappe.session.user = actor

	def validate_if_max_attempts_exceeded(self):
		# Attempt limits price NEW submissions (D01b): grading an already saved
		# attempt -- the teacher's verdict, an admin correction -- consumes
		# nothing, while a member's next try is always a fresh document, so the
		# count below still gates every extra submission.
		if not self.is_new():
			return
		max_attempts = frappe.db.get_value("LMS Quiz", self.quiz, ["max_attempts"])
		if max_attempts == 0:
			return

		current_user_submission_count = frappe.db.count(
			self.doctype, filters={"quiz": self.quiz, "member": self.member}
		)
		if current_user_submission_count >= max_attempts:
			frappe.throw(
				_("You have exceeded the maximum number of attempts ({0}) for this quiz").format(
					max_attempts
				),
				MaximumAttemptsExceededError,
			)

	def validate_marks(self):
		self.score = 0
		for row in self.result:
			if cint(row.marks) > cint(row.marks_out_of):
				frappe.throw(
					_(
						"Marks for question number {0} cannot be greater than the marks allotted for that question."
					).format(row.quiz_position or row.idx)
				)
			else:
				self.score += cint(row.marks)

	def set_percentage(self):
		self.percentage = 0
		if self.score_out_of:
			# Floored at zero, or negative marking throws the whole submission away.
			self.percentage = max(0, (self.score / self.score_out_of) * 100)

	def notify_member(self):
		if self.score != 0 and self.has_value_changed("score"):
			notification = frappe._dict(
				{
					"subject": _("You have got a score of {0} for the quiz {1}").format(
						(frappe.bold(self.score)), frappe.bold(self.quiz_title)
					),
					"email_content": _(
						"There has been an update on your submission. You have got a score of {0} for the quiz {1}"
					).format(frappe.bold(self.score), frappe.bold(self.quiz_title)),
					"document_type": self.doctype,
					"document_name": self.name,
					"for_user": self.member,
					"from_user": frappe.session.user,
					"type": "Alert",
					"link": "",
				}
			)

			make_notification_logs(notification, [self.member])

	def notify_member_review_finalized(self):
		"""Card #47: the learner's explicit "your teacher has checked this" signal.

		Fires once, from finalize_submission_review -- unlike the score-change
		note above, which fires on every grading keystroke batch that moved the
		score -- so "the review is finished" never reads as just another mark
		update. The final figures are quoted from the doc the controller just
		recomputed."""
		notification = frappe._dict(
			{
				"subject": _("Your teacher has finished reviewing the quiz {0}").format(
					frappe.bold(self.quiz_title)
				),
				"email_content": _(
					"The review of your submission for the quiz {0} is complete. Your final score is {1} out of {2} ({3}%)."
				).format(
					frappe.bold(self.quiz_title),
					frappe.bold(self.score),
					self.score_out_of,
					self.percentage,
				),
				"document_type": self.doctype,
				"document_name": self.name,
				"for_user": self.member,
				"from_user": frappe.session.user,
				"type": "Alert",
				"link": "",
			}
		)
		make_notification_logs(notification, [self.member])


class MaximumAttemptsExceededError(frappe.DuplicateEntryError):
	pass


def _may_grade_submission(quiz: str, submission=None) -> bool:
	"""Whether the session user may record manual verdicts on this quiz's
	submissions -- the quiz review right, reused from the quiz doctype so the
	grading flag can never be self-awarded or forged by an outsider."""
	from lms.lms.doctype.lms_quiz.lms_quiz import _can_review_submission
	from lms.lms.permissions import homework_reviewer

	return _can_review_submission(quiz) or homework_reviewer(submission)


@frappe.whitelist()
def save_submission_grades(submission: str, grades: list | None = None) -> dict:
	"""The narrow grading action the review page uses (task #35, D01; card #47).

	Plain Course Creators hold no write on this doctype -- the standard
	``frappe.client.set_value`` transport of ``createDocumentResource.save``
	answers them with PermissionError -- so the UI grades through THIS endpoint
	instead. It re-checks the authority itself: the session user must be a
	reviewer of THIS quiz (its author or an instructor of a course/batch that
	places it) and must not be the member. Only ``marks`` and ``graded`` of
	answered rows of THIS submission are writable. Correctness is derived
	server-side, never accepted from the client. The save still runs
	the controller's validate (marks bounds, flag normalization, attempt limit
	exempt for updates) and the homework recompute rides its on_update hook."""
	if not isinstance(submission, str) or not submission:
		frappe.throw(_("Invalid quiz submission."), frappe.ValidationError)
	if not isinstance(grades, list) or not grades:
		frappe.throw(_("Invalid grades payload."), frappe.ValidationError)

	doc = frappe.get_doc("LMS Quiz Submission", submission, for_update=True)
	if frappe.session.user in (None, "Guest") or frappe.session.user == doc.member:
		frappe.throw(
			_("You are not authorized to grade this submission."), frappe.PermissionError
		)
	if not _may_grade_submission(doc.quiz, doc.name):
		frappe.throw(
			_("You are not authorized to grade this submission."), frappe.PermissionError
		)

	has_deferred_rows = any(r.ai_status for r in doc.result)
	has_written_rows = any(r.question_type == "Open Ended" for r in doc.result)
	if doc.review_status == "final" and (
		doc.reviewed_on or (has_written_rows and not has_deferred_rows)
	):
		frappe.throw(_("This review is already final."), frappe.ValidationError)

	rows_by_name = {row.name: row for row in doc.result}
	allowed_fields = {"marks", "graded"}
	for grade in grades:
		if not isinstance(grade, dict) or not isinstance(grade.get("name"), str):
			frappe.throw(_("Invalid grades payload."), frappe.ValidationError)
		row = rows_by_name.get(grade.get("name"))
		if row is None:
			frappe.throw(_("This submission does not have the question being graded."), frappe.ValidationError)
		if not row.ai_status and row.question_type != "Open Ended" and not (row.answer or "").strip():
			frappe.throw(_("Cannot grade an unanswered question."))
		unknown = set(grade) - allowed_fields - {"name"}
		if unknown:
			frappe.throw(
				_("Fields cannot be changed through grading: {0}").format(
					frappe.bold(", ".join(sorted(unknown)))
				),
				frappe.ValidationError,
			)
		marks = grade.get("marks")
		if marks in ("", None) and not cint(grade.get("graded", 1)):
			marks = 0
		if isinstance(marks, str) and len(marks) <= 10 and marks.isascii() and marks.isdigit():
			marks = int(marks)
		if type(marks) is not int or not 0 <= marks <= cint(row.marks_out_of):
			frappe.throw(_("Enter a whole number from 0 to {0}.").format(row.marks_out_of))
		if row.question_type == "Open Ended":
			row.graded = 1 if cint(grade.get("graded", 1)) else 0
			if not row.graded:
				marks = 0
		else:
			row.graded = 1
			row.teacher_override = 1
			row.is_correct = int(marks == cint(row.marks_out_of))
		if row.ai_status:
			row.ai_status = "reviewed" if row.graded else "manual"
			row.teacher_override = 1
			row.is_correct = int(marks == cint(row.marks_out_of))
		row.marks = marks

	# A short answer on a common sheet can require a teacher too. Only
	# ordinary typed, objective-only tests can finalise here without review.
	if doc.review_status == "final" and any(r.ai_status for r in doc.result) and not all(r.graded for r in doc.result):
		doc.review_status = "pending_review"
	elif not has_written_rows and not has_deferred_rows:
		doc.review_status = "final"
		# Keep the existing autosave flow open. Only an explicit final
		# correction locks this paper with reviewed_on.
		doc.reviewed_by = frappe.session.user
	doc.save(ignore_permissions=True)
	return {"saved": True, "score": doc.score, "percentage": doc.percentage}


@frappe.whitelist()
def finalize_submission_review(submission: str) -> dict:
	"""Finish the teacher's second pass (card #47): the attempt becomes ``final``.

	Only a reviewer of THIS quiz (never the member who sat it) may finish the
	review. Every open-answer row must already carry an explicit verdict -- a
	recorded 0 included -- because a finalized attempt promises the learner that
	nothing is still waiting for a human. Objective rows are not required to be
	touched: the owner's rule is that untouched automation keeps its preliminary
	marks. Idempotent for an already-final attempt. The score/percentage the
	controller recomputes on save already include the open part's marks in both
	numerator and denominator, which is the aggregation the owner chose.
	"""
	if not isinstance(submission, str) or not submission:
		frappe.throw(_("Invalid quiz submission."), frappe.ValidationError)

	doc = frappe.get_doc("LMS Quiz Submission", submission, for_update=True)
	if frappe.session.user in (None, "Guest") or frappe.session.user == doc.member:
		frappe.throw(
			_("You are not authorized to review this submission."), frappe.PermissionError
		)
	if not _may_grade_submission(doc.quiz, doc.name):
		frappe.throw(
			_("You are not authorized to review this submission."), frappe.PermissionError
		)

	if doc.review_status == "final":
		return {"finalized": True, "review_status": "final"}

	ungraded = [
		row.quiz_position or row.idx
		for row in doc.result
		if (row.question_type == "Open Ended" or row.ai_status) and not cint(row.graded)
	]
	if ungraded:
		frappe.throw(
			_("Grade every written-solution question before finishing the review (question numbers: {0}). A recorded zero is allowed.").format(
				frappe.bold(", ".join(str(idx) for idx in ungraded))
			),
			frappe.ValidationError,
		)

	doc.review_status = "final"
	doc.reviewed_by = frappe.session.user
	doc.reviewed_on = frappe.utils.now_datetime()
	doc.save(ignore_permissions=True)
	doc.notify_member_review_finalized()
	return {"finalized": True, "review_status": "final"}


def _review_target(submission, row_name):
	doc = frappe.get_doc("LMS Quiz Submission", submission, for_update=True)
	if frappe.session.user in (None, "Guest", doc.member) or not _may_grade_submission(doc.quiz, doc.name):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	row = next((r for r in doc.result if r.name == row_name), None)
	if row is None:
		frappe.throw(_("Invalid question."))
	return doc, row


@frappe.whitelist(methods=["POST"])
def save_fragment(submission: str, row_name: str, attachment: str, box: list, note: str = ""):
	"""Keep a reference to the original private file, never a new public copy."""
	import json

	doc, row = _review_target(submission, row_name)
	if (row.question_type != "Open Ended" and not row.ai_status) or len(note) > 500:
		frappe.throw(_("Invalid question or feedback."))
	fragment = ""
	if attachment or box:
		filename = frappe.db.get_value(
			"LMS Quiz Submission Attachment", {"name": attachment, "submission": doc.name}, "file_name"
		)
		if not filename or not filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
			frappe.throw(_("Invalid attachment."))
		if (
			len(box) != 4
			or any(type(n) is not int or not 0 <= n <= 10000 for n in box)
			or min(box[2:]) < 50
			or box[0] + box[2] > 10000
			or box[1] + box[3] > 10000
		):
			frappe.throw(_("Invalid selection."))
		fragment = json.dumps({"attachment": attachment, "box": box})
	row.solution_fragment = fragment
	row.teacher_note = note.strip()
	doc.save(ignore_permissions=True)
	return {"solution_fragment": row.solution_fragment, "teacher_note": row.teacher_note}


@frappe.whitelist(methods=["POST"])
def correct_grade(submission: str, row_name: str, points: int, previous: int, note: str):
	"""Explicit correction of one published mark, with an audit trail."""
	doc, row = _review_target(submission, row_name)
	if (
		doc.review_status != "final"
		or ((row.question_type == "Open Ended" or row.ai_status) and not row.graded)
		or type(points) is not int
		or not 0 <= points <= cint(row.marks_out_of)
		or previous != cint(row.marks)
		or previous == points
		or not note.strip()
		or len(note) > 500
	):
		frappe.throw(_("Check the current marks and give a reason for the change."))
	row.marks = points
	if row.ai_status:
		row.ai_status = "reviewed"
	row.teacher_override = 1
	row.graded = 1
	row.is_correct = int(points == cint(row.marks_out_of))
	row.teacher_note = note.strip()
	doc.reviewed_by = frappe.session.user
	doc.reviewed_on = frappe.utils.now_datetime()
	doc.save(ignore_permissions=True)
	doc.add_comment(
		"Edit", _("Question {0} · {1} → {2}").format(row.quiz_position or row.idx, previous, points)
	)
	doc.notify_member_review_finalized()
	return {"score": doc.score}
