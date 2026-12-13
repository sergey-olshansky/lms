import type {
	QuizAttemptRowStatus,
	QuizQuestionType,
	QuizReviewStatus,
	QuizResultRow,
} from '@/types/quiz'

// Card #47: the attempt's place in the two-pass review, resolved the way the
// server's report renderer resolves it. A stored status wins; attempts sat
// before the field existed derive it honestly from their rows (an open
// answer without a recorded verdict still awaits one); an attempt with no
// open-answer question never awaited anyone, so it has no chip to show.
export const submissionReviewStatus = (
	doc: { review_status?: string | null; result?: QuizResultRow[] } | null | undefined
): QuizReviewStatus | null => {
	if (!doc) return null
	const rows = doc.result || []
	const openRows = rows.filter((row) => row.question_type == 'Open Ended' || row.ai_status)
	if (!openRows.length) return null
	if (doc.review_status === 'pending_review' || doc.review_status === 'final') {
		return doc.review_status
	}
	return openRows.every((row) => row.graded) ? 'final' : 'pending_review'
}

// The chip label carries the state in words, so the colour is never the only
// cue — the same wording the PDF/email header line uses (#33/#34).
export const reviewStatusLabel = (status: QuizReviewStatus): string =>
	status === 'final'
		? __('Checked by teacher')
		: __('Awaiting teacher review')

// The one-line banner under the chip on the learner's result screen: the
// preliminary figure is explicitly preliminary, and the teacher's pass is
// what makes it final.
export const reviewStatusBanner = (status: QuizReviewStatus): string =>
	status === 'final'
		? __('Your teacher has checked this submission. The result is final.')
		: __('Preliminary result — the written-solution part awaits your teacher\u2019s review.')

// The quiz card's header line, shared by the learner card and the lesson
// editor's preview so the two always agree.
export const formatQuizSubtitle = (
	types: (QuizQuestionType | undefined)[],
	passingPercentage?: number
): string => {
	const parts: string[] = []
	if (types.length && types.every((type) => type == 'Choices')) {
		parts.push(__('Multiple choice'))
	} else if (types.length && types.every((type) => type != 'Choices')) {
		parts.push(__('Written solution'))
	}
	const count = types.length
	const noun = count === 1 ? __('question') : __('questions')
	if (noun === 'вопросы' || noun === 'вопрос') {
		const form = new Intl.PluralRules('ru').select(count)
		parts.push(`${count} ${form === 'one' ? 'задание' : form === 'few' ? 'задания' : 'заданий'}`)
	} else {
		parts.push(`${count} ${noun}`)
	}
	if (passingPercentage) {
		parts.push(__('pass at {0}%').format(passingPercentage))
	}
	return parts.join(' · ')
}

export const attemptsLeftLabel = (attemptsLeft: number): string =>
	__('{0} {1} left').format(
		attemptsLeft,
		attemptsLeft == 1 ? __('attempt') : __('attempts')
	)

export const attemptsAllowedLabel = (maxAttempts: number): string =>
	__('{0} {1} allowed').format(
		maxAttempts,
		maxAttempts == 1 ? __('attempt') : __('attempts')
	)

// The verdict of one graded row of a submission's result table, as the
// post-submit attempt summary shows it (#27). The order matters:
//
// - An open-ended task is answered by the submission's file bundle (#1902),
// so its row may carry an empty answer and still await the teacher —
// without a recorded verdict it reads as pending review, never as skipped.
// - A RECORDED verdict (`graded`, task #35 D03) is final whatever the marks:
// full marks read correct, a deliberate zero or partial grade read incorrect
// — a finished judgement is never "awaiting review".
// - A pre-flag record already sitting at full marks is the "credited" reading
// once a full-mark answer is carried into a retake (#32): the marks speak.
// - An empty answer on any other type is a skipped question — the server
// normalises skipped answers to "".
// - Only then does the stored binary verdict decide correct vs incorrect.
//
// The answer is the learner's own response; nothing here can see the key.
export const attemptRowStatus = (row: {
	ai_status?: string
	question_type?: QuizQuestionType | string | null
	answer?: string | null
	is_correct?: 0 | 1 | boolean | null
	marks?: number | null
	marks_out_of?: number | null
	graded?: 0 | 1 | boolean | null
}): QuizAttemptRowStatus => {
	const answered = !!(row.answer ?? '').trim()
	if (row.question_type == 'Open Ended' || row.ai_status) {
		const marks = row.marks ?? 0
		const marksOutOf = row.marks_out_of ?? 0
		if (row.graded) {
			return marks >= marksOutOf ? 'correct' : 'incorrect'
		}
		return marksOutOf > 0 && marks >= marksOutOf ? 'correct' : 'pending'
	}
	if (!answered) return 'skipped'
	return row.is_correct ? 'correct' : 'incorrect'
}

// The chip label carries the verdict in words, so the colour is never the only
// cue. Correct/Incorrect reuse the keys the live verdicts already translate;
// Skipped and Pending review are new #27 keys.
export const attemptRowStatusLabel = (status: QuizAttemptRowStatus): string =>
	({
		correct: __('Correct'),
		incorrect: __('Incorrect'),
		skipped: __('Skipped'),
		pending: __('Pending review'),
	})[status]

// The resolved question body of one graded row, shared by the per-attempt
// report modal (#27). The LIVE question text from questions_by_name comes
// first — it is the very field the in-quiz body renders
// (v-safe-html:rich="questions_by_name[name].question"), so it is the only
// copy guaranteed complete: rich markup and embedded task images included,
// and current with the question the learner can still read in the quiz. The
// submission's stored copy (LMS Quiz Result.question, filled from the quiz
// question row's question_detail fetch_from snapshot at grading time) is the
// fallback for questions the live map no longer carries — a quiz edited
// after the attempt — because that snapshot can be empty (quizzes authored
// or migrated outside the form never fill it) or stale (authored before the
// question gained its image or wording), which is exactly how the report
// lost the question body and its task imagery (#27 owner report). Both empty
// resolves to "", which the callers must render as the explicit unavailable
// state, never as a silently blank line. Other fields of questionsByName
// (options, keys, explanations) are never read here.
export const resolveAttemptQuestionText = (
	row: { question?: string | null; question_name?: string | null },
	questionsByName: Record<string, { question?: string | null }>
): string =>
	(questionsByName[row.question_name ?? '']?.question ?? '').trim() ||
	(row.question ?? '').trim() ||
	''
