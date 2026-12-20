# Copyright (c) 2026, tutor LMS contributors
# For license information, please see license.txt

"""The server rendering of one quiz attempt's report (#33, #34).

The report's content contract is the one the learner-facing per-attempt report
(#27, ``QuizAttemptReportModal``) established: every answered question with its
full body (the live question text first, the submission's stored snapshot as
fallback), the learner's own answer, the strict verdict of the attempt's
grading, the marks, and — for viewers the server authorises — the correct
answers. The verdicts here mirror ``attemptRowStatus`` in
``frontend/src/utils/quizSummary.ts``; the two must not drift, and the unit
tests pin the shared cases.

Rendering happens server-side because a PDF cannot reuse the SPA component:
``render_attempt_report_html`` produces the same rows as HTML, and
``frappe.utils.pdf.get_pdf`` turns it into the PDF both the teacher's download
(#33) and the completion email (#34) reuse.
"""

import re

import frappe
from frappe import _

# Matches the modal's numbering: the position within the whole attempt,
# skipped questions included, so a filtered report still names rows as the
# learner saw them.
_RELATIVE_SRC = re.compile(r"""(src|href)=["'](?!https?://|data:|#)(/[^"']+)["']""")

_STATUS_LABELS = {
	"correct": "Correct",
	"incorrect": "Incorrect",
	"skipped": "Skipped",
	"pending": "Pending review",
}


def attempt_row_status(row) -> str:
	"""The strict verdict of one graded row, mirroring the report's statuses.

	Same order of questions as the frontend's ``attemptRowStatus``:

	- An open-ended task is answered by the submission's file bundle (owner
	  clarification #1902), so its row may carry an empty answer and still be
	  awaiting the teacher: without a recorded verdict it reads as pending
	  review, never as incorrect and never as skipped.
	- A RECORDED verdict (``graded``, task #35 D03) is final whatever the
	  marks: full marks read correct, a deliberate zero or a partial grade read
	  incorrect — a finished judgement is never "awaiting review".
	- A pre-flag record already sitting at full marks is the "credited" reading
	  (#32): no manual grade is invented for it, the marks themselves speak.
	- An empty answer on any other type is a skipped question.
	- Only then does the stored binary verdict decide correct vs incorrect.
	"""
	from frappe.utils import cint

	answer = row.get("answer") if hasattr(row, "get") else None
	answered = bool((answer or "").strip())
	if row.get("question_type") == "Open Ended" or row.get("ai_status"):
		marks_out_of = cint(row.get("marks_out_of"))
		if cint(row.get("graded")):
			return "correct" if cint(row.get("marks")) >= marks_out_of else "incorrect"
		if marks_out_of > 0 and cint(row.get("marks")) >= marks_out_of:
			return "correct"
		return "pending"
	if not answered:
		return "skipped"
	return "correct" if cint(row.get("is_correct")) else "incorrect"


def _question_live_texts(question_names: list[str]) -> dict[str, str]:
	"""The live question bodies, sanitized, for the report's live-first resolver."""
	from lms.lms.html_sanitizer import sanitize_rich_text

	if not question_names:
		return {}
	# The caller has cleared the audience for this report (a reviewing teacher,
	# or the job that emails one); the question rows carry no permission surface
	# of their own.
	# nosemgrep: lms-unjustified-ignore-permissions - read behind the report's own authorization
	rows = frappe.get_all(
		"LMS Question", filters={"name": ("in", question_names)}, fields=["name", "question"]
	)
	return {row.name: sanitize_rich_text(row.question or "") for row in rows}


def _absolute_asset_urls(html: str) -> str:
	"""Rewrite root-relative asset URLs to absolute ones for the PDF renderer.

	wkhtmltopdf fetches images over HTTP with no page origin to inherit, so a
	``/files/...`` answer image would render as a blank box without this.
	"""
	site = frappe.utils.get_url()
	if not site:
		return html
	return _RELATIVE_SRC.sub(lambda match: f'{match.group(1)}="{site}{match.group(2)}"', html)


def _inline_private_images(html: str) -> str:
	"""Inline readable private raster images for the server-side PDF renderer.

	wkhtmltopdf does not inherit the logged-in browser session. Making a
	/private/files URL absolute therefore still leaves the renderer unable to
	fetch the image. Resolve only exact File URLs the current report viewer can
	read, then embed their bytes so the shared PDF/email renderer needs no
	separate authenticated HTTP request.
	"""
	image_src = re.compile(
		r'(<img\b[^>]*\bsrc\s*=\s*)(["\'])(/private/files/[^"\']+)\2', re.I
	)
	matches = list(image_src.finditer(html or ""))
	if not matches:
		return html

	from base64 import b64encode
	from pathlib import PurePosixPath

	from lms.lms.utils import get_readable_files

	allowed_extensions = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp"}
	urls = list(dict.fromkeys(match.group(3) for match in matches))
	files = get_readable_files(urls)
	data_urls = {}
	for url in urls:
		file_doc = files.get(url)
		if (
			not file_doc
			or PurePosixPath(file_doc.file_name or "").suffix.lower() not in allowed_extensions
		):
			continue
		content = file_doc.get_content()
		if not isinstance(content, bytes):
			content = bytes(content)
		mime_type = {
			".jpg": "image/jpeg",
			".jpeg": "image/jpeg",
			".png": "image/png",
			".gif": "image/gif",
			".webp": "image/webp",
			".avif": "image/avif",
			".bmp": "image/bmp",
		}[PurePosixPath(file_doc.file_name).suffix.lower()]
		data_urls[url] = f"data:{mime_type};base64,{b64encode(content).decode('ascii')}"

	return image_src.sub(
		lambda match: f"{match.group(1)}{match.group(2)}{data_urls[match.group(3)]}{match.group(2)}"
		if match.group(3) in data_urls
		else match.group(0),
		html,
	)


def _effective_review_status(doc) -> str | None:
	"""Card #47: the attempt's place in the two-pass review, or None when
	nothing about the attempt ever awaits a human (no open-answer question).

	Submissions created after #47 carry the stored ``review_status``; older
	rows derive it honestly from their rows -- an open answer without a
	recorded verdict still awaits one, all-graded reads finished -- so reports
	and emails never show a chip a legacy attempt did not earn."""
	from frappe.utils import cint

	rows = list(doc.result or [])
	if not any(row.get("question_type") == "Open Ended" or row.get("ai_status") for row in rows):
		return None
	if doc.review_status in ("pending_review", "final"):
		return doc.review_status
	open_rows = [row for row in rows if row.get("question_type") == "Open Ended"]
	all_graded = all(cint(row.get("graded")) for row in open_rows)
	return "final" if all_graded else "pending_review"


def review_status_label(status: str) -> str:
	"""The one wording every surface (report HTML, PDF, email) shares (#47)."""
	if status == "final":
		return _("Checked by teacher")
	return _("Preliminary result — awaiting teacher review")


def render_attempt_report_html(doc, correct_answers: dict[str, list[str]] | None = None) -> str:
	"""The attempt report as one standalone HTML document.

	``doc`` is the LMS Quiz Submission; ``correct_answers`` — the key rows from
	``_correct_answers_for_questions`` — is rendered only when the caller passes
	it, which is the caller asserting the viewer may see keys (#1088).
	"""
	from frappe.utils import cint, format_datetime

	rows = list(doc.result or [])
	live_texts = _question_live_texts(
		[row.get("question_name") for row in rows if row.get("question_name")]
	)

	parts = []
	skipped = 0
	for index, row in enumerate(rows, start=1):
		status = attempt_row_status(row)
		if status == "skipped":
			skipped += 1
		question = (live_texts.get(row.get("question_name")) or "").strip() or (
			row.get("question") or ""
		).strip()

		number = cint(row.get("quiz_position")) or index
		parts.append(f'<div class="qrow {status}">')
		parts.append(
			f'<div class="q"><span class="qnum">Q{number}:</span>'
			+ (_absolute_asset_urls(_inline_private_images(question)) if question else _("Question text is not available"))
			+ "</div>"
		)
		parts.append(
			'<div class="a"><span class="alabel">' + _("Your answer:") + "</span>"
			+ _absolute_asset_urls(_inline_private_images(row.get("answer") or "")) + "</div>"
		)
		marks = f'<span class="marks">{cint(row.get("marks"))} / {cint(row.get("marks_out_of"))}</span>'
		parts.append(
			f'<div class="verdict"><span class="chip {status}">'
			+ _(_STATUS_LABELS[status])
			+ f"</span>{marks}</div>"
		)
		if correct_answers is not None and not row.get("teacher_override"):
			keys = correct_answers.get(row.get("question_name")) or []
			parts.append(
				'<div class="keys"><span class="klabel">'
				+ _("Correct Answer:")
				+ "</span>"
				# A raster-only key is an image tag (task 40): inline it like the
				# question/answer bodies so the emailed PDF shows the printed key.
				+ (_absolute_asset_urls(_inline_private_images(", ".join(keys))) if keys else "—")
				+ "</div>"
			)
		parts.append("</div>")

	meta = [
		_("Member"),
		f"{doc.member_name} ({doc.member})",
		"&middot;",
		_("Submitted On"),
		format_datetime(doc.creation, "dd MMM yyyy HH:mm"),
		"&middot;",
		_("Score"),
		f"{doc.score} / {doc.score_out_of}",
		"&middot;",
		_("Percentage"),
		f"{doc.percentage}%",
	]
	if cint(doc.violation_count):
		meta += ["&middot;", _("Violations"), str(doc.violation_count)]

	# Card #47: the two-part attempt's review state rides the header of every
	# report surface (#27 modal reads the same field, #33 PDF, #34 email), so a
	# learner can never mistake the preliminary auto score for the final one
	# nor miss that the teacher has finished checking.
	status = _effective_review_status(doc)
	if status:
		label = review_status_label(status)
		if getattr(doc, "ai_state", "") == "pending":
			label = "Проверяет ИИ"
		elif getattr(doc, "ai_state", "") == "manual":
			label = "Работа сдана. Учитель должен завершить проверку."
		elif getattr(doc, "ai_state", "") == "done" and not getattr(doc, "reviewed_on", None):
			label = "Проверено" if status == "final" else "Ожидает подтверждения учителя"
		meta += ["&middot;", _("Status"), label]

	if skipped:
		parts.append(
			"<p class='skipped'>"
			+ _("{0} skipped questions are not included in this report.").format(skipped)
			+ "</p>"
		)

	return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
	body {{ font-family: sans-serif; font-size: 12px; color: #202124; margin: 24px; }}
	h1 {{ font-size: 18px; margin: 0 0 6px; }}
	.meta {{ color: #5f6368; font-size: 11px; margin-bottom: 18px; }}
	.qrow {{ border: 1px solid #dadce0; border-radius: 6px; padding: 10px; margin-bottom: 10px; }}
	.qrow.incorrect {{ border-color: #f6c5c1; background: #fdf0ef; }}
	.qrow.pending {{ border-color: #f5d4b3; background: #fdf6ec; }}
	.q {{ font-size: 12px; }}
	.qnum {{ font-weight: 600; margin-right: 6px; }}
	.a {{ margin-top: 6px; color: #3c4043; }}
	.alabel {{ color: #5f6368; font-size: 10px; text-transform: uppercase; margin-right: 6px; }}
	.verdict {{ margin-top: 8px; }}
	.chip {{ border-radius: 10px; font-size: 10px; padding: 2px 8px; }}
	.chip.correct {{ background: #34a853; color: #ffffff; }}
	.chip.incorrect {{ background: #ea4335; color: #ffffff; }}
	.chip.pending {{ background: #fbbc04; color: #202124; }}
	.chip.skipped {{ background: #f1f3f4; color: #5f6368; }}
	.marks {{ float: right; color: #5f6368; }}
	.keys {{ margin-top: 6px; border-left: 2px solid #dadce0; padding-left: 8px; color: #3c4043; }}
	.klabel {{ color: #5f6368; font-size: 10px; text-transform: uppercase; margin-right: 6px; }}
	.skipped {{ color: #5f6368; font-size: 11px; }}
	img {{ display: block; max-width: 100%; max-height: 240mm; height: auto; page-break-inside: avoid; }}
</style></head>
<body>
<h1>{doc.quiz_title}</h1>
<div class="meta">{" ".join(str(part) for part in meta)}</div>
{''.join(parts) or '<p>' + _("No questions were answered in this attempt.") + '</p>'}
</body></html>"""


def _report_pdf(doc, with_correct_answers: bool) -> bytes:
	"""The attempt report as PDF bytes, from the one renderer (#33)."""
	from frappe.utils.pdf import get_pdf

	from lms.lms.doctype.lms_quiz.lms_quiz import _correct_answers_for_questions

	correct_answers = None
	if with_correct_answers:
		question_names = [row.get("question_name") for row in doc.result or [] if row.get("question_name")]
		correct_answers = _correct_answers_for_questions(question_names) if question_names else {}

	return get_pdf(render_attempt_report_html(doc, correct_answers=correct_answers))


def _attempt_report_filename(doc) -> str:
	from frappe.utils import cint

	# Submission names are ours (hash-style), but a defensive scrub keeps the
	# Content-Disposition header free of anything a filename must not carry.
	scrubbed = re.sub(r"[^A-Za-z0-9._-]+", "-", str(doc.name)).strip("-") or "attempt"
	percentage = cint(doc.percentage)
	return f"attempt-report-{scrubbed}-{percentage}.pdf"


@frappe.whitelist()
def download_attempt_report_pdf(submission: str) -> None:
	"""The teacher's PDF of one attempt's report (#33).

	The same renderer the completion email (#34) attaches; staff review rights
	(``_can_review_submission``) gate both the document and its answer keys.
	"""
	from lms.lms.doctype.lms_quiz_submission.lms_quiz_submission import _may_grade_submission

	if not isinstance(submission, str) or not submission:
		frappe.throw(_("Invalid quiz submission."), frappe.ValidationError)

	doc = frappe.get_doc("LMS Quiz Submission", submission)
	if not _may_grade_submission(doc.quiz, doc.name):
		frappe.throw(
			_("You are not authorized to view this attempt report."), frappe.PermissionError
		)
	doc.check_permission("read")

	frappe.local.response["filename"] = _attempt_report_filename(doc)
	frappe.local.response["filecontent"] = _report_pdf(doc, with_correct_answers=True)
	frappe.local.response["type"] = "download"


def _email_transport_configured() -> bool:
	"""The same gate every other outgoing LMS email already answers to.

	Certification mail and mention notifications only go out when an enabled
	default outgoing Email Account exists (or the site carries mail_login
	credentials), so a site without mail never queues bounces. The attempt
	report email answers the same question rather than inventing its own switch.
	"""
	outgoing_email_account = frappe.get_cached_value(
		"Email Account", {"default_outgoing": 1, "enable_outgoing": 1}, "name"
	)
	return bool(outgoing_email_account or frappe.conf.get("mail_login"))


def enqueue_attempt_report_email(submission_name: str) -> None:
	"""Queue the teacher's copy of a finished attempt (#34).

	After commit, on a worker: the learner's submit request pays neither the PDF
	render nor the mail queue, and a job that finds no submission (a rolled-back
	request) simply does nothing.
	"""
	frappe.enqueue(
		send_attempt_report_email,
		queue="default",
		submission=submission_name,
		enqueue_after_commit=True,
	)


def _quiz_teacher_recipients(quiz: str, exclude: str | None = None) -> list[str]:
	"""The emails of the teachers a quiz's review rules already recognise (#34).

	Owner alone answers "who teaches this" only for a standalone quiz. A quiz
	reaches learners three ways — on its own, through a lesson of a course, on a
	batch's assessment plan — and the review rules (``_can_review_submission``,
	``can_modify_course``/``can_modify_batch``) name the same teachers for all
	three: the quiz's author, plus the users the Course Instructor rows assign
	to the placing courses and batches. Those assignments are the real,
	enumerable source of a teacher's address; moderators are a role, not an
	assignment, so they are not mailed here.

	Only enabled users with an email resolve; ``exclude`` drops the attempt's
	own member (their attempt is a preview, not a submission to review).
	"""
	if not quiz:
		return []

	users = set()
	owner = frappe.db.get_value("LMS Quiz", quiz, "owner")
	if owner:
		users.add(owner)

	# The same placements _can_review_submission walks: lessons naming the
	# quiz, and batch assessment plans running it.
	courses = frappe.get_all("Course Lesson", filters={"quiz_id": quiz}, pluck="course")
	batches = frappe.get_all(
		"LMS Assessment",
		filters={"assessment_type": "LMS Quiz", "assessment_name": quiz},
		pluck="parent",
	)
	parents = [course for course in courses if course] + [batch for batch in batches if batch]
	if parents:
		users.update(
			frappe.get_all(
				"Course Instructor",
				filters={"parent": ("in", parents)},
				pluck="instructor",
			)
		)

	users.discard(exclude)
	if not users:
		return []

	rows = frappe.get_all(
		"User", filters={"name": ("in", list(users)), "enabled": 1}, pluck="email"
	)
	recipients = {email for email in rows if email}
	return sorted(recipients)


def send_attempt_report_email(submission_name: str) -> None:
	"""Email the quiz's teachers the PDF report of a finished attempt (#34).

	Recipients resolve from the quiz's own placements — the author and the
	assigned Course Instructors of the courses and batches that run it, the
	same reading the review rules hold — never from a configured address. Best
	effort throughout: the submission is already saved and graded when this
	runs, so nothing here may raise back into the submit path; failures are
	logged and the attempt stands.
	"""
	from frappe.utils import get_url

	from lms.lms.utils import get_lms_route

	try:
		if not _email_transport_configured():
			return

		doc = frappe.get_doc("LMS Quiz Submission", submission_name)
		recipients = _quiz_teacher_recipients(doc.quiz, exclude=doc.member)
		if not recipients:
			# Nobody is left to review: no assignments, or the only teacher is
			# the member who sat the attempt.
			return

		pdf = _report_pdf(doc, with_correct_answers=True)
	except Exception:
		frappe.log_error(title=f"Could not build the attempt report email for {submission_name}")
		return

	subject = _("New attempt report: {0} — {1}").format(doc.quiz_title, doc.member_name)
	# The SPA page the teacher grades on, absolute so it survives any mail client.
	link = get_url() + get_lms_route(f"quiz-submission/{doc.name}")
	# Card #47: a two-part attempt's automatic score is preliminary by design;
	# the email says so in words, so the teacher reading only the mail knows the
	# open part still needs their second pass.
	status_sentence = ""
	review_status = _effective_review_status(doc)
	if review_status == "pending_review":
		status_sentence = (
			f"<p><em>{_('The result is preliminary: the written-solution part awaits your review.')}</em></p>"
		)
	content = (
		f"<p>{_('A quiz attempt has been submitted.')}</p>"
		f"<p>{_('Quiz')}: {frappe.bold(doc.quiz_title)}<br>"
		f"{_('Member')}: {frappe.bold(doc.member_name)}<br>"
		f"{_('Score')}: {doc.score} / {doc.score_out_of} ({doc.percentage}%)</p>"
		+ status_sentence
		+ f"<p><a href='{link}'>{_('Open the attempt report')}</a></p>"
	)
	try:
		frappe.sendmail(
			recipients=recipients,
			subject=subject,
			content=content,
			attachments=[
				{
					"fname": _attempt_report_filename(doc),
					"fcontent": pdf,
					"content-type": "application/pdf",
				}
			],
			header=[subject, "green"],
			retry=3,
		)
	except Exception:
		frappe.log_error(title=f"Could not send the attempt report email for {submission_name}")
