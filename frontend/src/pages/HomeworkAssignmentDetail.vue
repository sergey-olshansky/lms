<template>
	<div class="hw-ui flex h-full flex-col">
		<div class="hw-split hw-top">
			<button class="hw-link" @click="backToBoard">
				<span class="lucide-arrow-left" aria-hidden="true" />{{ __('Homework workspace') }}
			</button>
			<div v-if="detail.data && !detail.data.cancelled" class="hw-row">
				<button class="hw-link" :aria-label="__('Download PDF')" @click="downloadAssignmentPdf">
					<span class="lucide-download" aria-hidden="true" />
					<span class="hidden sm:inline">{{ __('Download PDF') }}</span><span class="sm:hidden">PDF</span>
				</button>
				<Dropdown v-if="detail.data.viewer_can_teach" :options="teacherMenu">
					<Button variant="ghost" aria-label="Действия с домашней работой">
						<template #icon><span class="lucide-more-horizontal size-4" aria-hidden="true" /></template>
					</Button>
				</Dropdown>
			</div>
		</div>
		<div class="min-h-0 flex-1 overflow-y-auto">
			<div v-if="detail.loading && !detail.data" class="p-8 hw-muted">{{ __('Loading…') }}</div>
			<div v-else-if="!detail.data" class="p-8 hw-muted">{{ __('Not found') }}</div>
			<article v-else class="hw-paper" data-testid="homework-detail">
				<header>
					<div class="hw-heading">
						<div class="min-w-0">
							<div class="hw-row flex-wrap gap-3">
								<h1>{{ detail.data.title }}</h1>
								<HomeworkStatus :work="detail.data" />
							</div>
							<div class="hw-meta hw-muted">
								<span :title="__('Assigned by {0} on {1}').format(detail.data.teacher_name, siteWallClock(detail.data.assigned_at_iso))">
									{{ detail.data.viewer_can_teach ? detail.data.student_name : detail.data.teacher_name }}
								</span>
								<span v-if="active && detail.data.due_at_iso" class="hw-row">
									<span :class="detail.data.overdue ? 'lucide-clock-alert' : 'lucide-calendar-days'" class="size-4 shrink-0" aria-hidden="true" />
									<span>{{ detail.data.overdue ? __('Deadline passed') : __('Due by') }} {{ formatDueAt(detail.data.due_at_iso) }}</span>
								</span>
								<span v-if="detail.data.submitted_late">{{ __('Submitted after the deadline') }}</span>
								<button v-if="detail.data.viewer_can_teach && !detail.data.cancelled" class="hw-link" data-testid="copy-student-link" @click="copyStudentLink">
									<span :class="copied ? 'lucide-check' : 'lucide-link'" aria-hidden="true" />
									<span aria-live="polite">{{ copied ? __('Link copied') : __('Copy link for student') }}</span>
								</button>
							</div>
						</div>
						<div v-if="detail.data.viewer_can_teach && !detail.data.cancelled" class="hw-row hw-grade">
							<button v-if="detail.data.status === 'Review'" class="hw-outline" data-testid="return-button" @click="commentDialog = 'return'">{{ __('Send back to student') }}</button>
							<button v-if="mayAccept(detail.data)" class="hw-primary" data-testid="accept-button" @click="confirmAcceptance = true">
								<span class="lucide-check size-4" aria-hidden="true" />{{ __('Accept this work') }}
							</button>
							<button v-if="detail.data.status === 'Done'" class="hw-outline" data-testid="reopen-button" @click="commentDialog = 'reopen'">{{ __('Reopen') }}</button>
						</div>
					</div>
					<div v-if="detail.data.needs_revision" data-testid="revision-banner">
						<HomeworkComment :title="__('What to correct')" :text="detail.data.last_revision_comment" />
					</div>
					<HomeworkComment v-if="detail.data.status === 'Done'" :title="__('Review comment')" :text="latestComment('accepted')" />
					<HomeworkComment v-if="detail.data.status === 'Review'" :title="__('Student reply')" :text="latestComment('resubmitted')" />
					<HomeworkComment :title="detail.data.needs_revision ? __('Original teacher comment') : detail.data.viewer_can_teach ? __('Comment for the student') : ''" :text="detail.data.details" formatted />
				</header>

				<!-- E05: the teacher's materials frozen into THIS assignment
				     (or the template's current set, before any issue). -->
				<div
					v-if="materialRows.length"
					class="hw-files"
					data-testid="homework-teacher-materials-view"
				>
					<div
						class="hw-split text-base font-semibold"
					>
						{{ __('Teacher materials') }}
						<a
							v-if="!detail.data.cancelled"
							:href="safeUrl('/api/method/lms.lms.homework_attachments.download_material_archive?assignment=' + encodeURIComponent(detail.data.name))"
							class="file-download"
							data-testid="material-archive-download"
							download
						>
							{{ __('Download all (ZIP)') }}
						</a>
					</div>
					<HomeworkPhotos :rows="materialRows" scope="material" />
					<div class="divide-y divide-outline-gray-1">
						<div
							v-for="row in materialRows"
							:key="row.name"
							class="hw-row min-h-10"
						>
							<span
								class="lucide-file size-4 shrink-0 text-ink-gray-5"
								aria-hidden="true"
							/>
							<span
								class="min-w-0 flex-1 truncate text-sm text-ink-gray-8"
								:title="row.file_name"
							>
								{{ row.file_name }}
							</span>
							<a
								v-if="row.file_url"
								:href="safeUrl(row.file_url)"
								:download="row.file_name || undefined"
								class="file-download"
								:data-testid="`assignment-material-download-${row.name}`"
							>
								{{ __('Download') }}
							</a>
						</div>
					</div>
				</div>

				<div
					v-if="detail.data.cancelled"
					class="rounded-6 border border-outline-gray-2 bg-surface-gray-1 p-3 text-sm text-ink-gray-6"
				>
					{{ __('This homework was recalled by the teacher.') }}
					{{ detail.data.cancellation_reason }}
				</div>

				<HomeworkKeys v-if="reviewAssignment" :key="reviewAssignment"
					doctype="LMS Homework Assignment" :docname="reviewAssignment"
					@busy="keysBusy = $event" @changed="loadReview" />
				<GraderPanel :disabled="keysBusy" :stale="review?.stale" v-if="reviewAssignment" ref="grader" :key="'grader-' + reviewAssignment"
					:assignment="reviewAssignment" :results="reviewRows" @updated="refreshGrading(false)">
					<Button v-if="review?.has_report" variant="outline" size="sm" @click="downloadReview">
						<template #prefix><span class="lucide-download size-4" /></template>
						Скачать проверку
					</Button>
				</GraderPanel>
				<HomeworkAttempts ref="quizAttempts" v-if="reviewAssignment && detail.data.quizzes_total"
					:key="detail.data.name" :assignment="detail.data.name" :reviews="attemptReviews"
					:tests="review?.tests" :file-reviews="fileReviews"
					:live="['To Do','In Progress'].includes(detail.data.status)" @saved="refreshGrading" @changed="loadReview" />
				<section v-if="looseFiles.length || reviewedWithoutFiles" class="space-y-3" data-testid="homework-solution-files">
					<h3>{{ detail.data.status === 'Review' && detail.data.last_revision_comment ? __('Resubmission') : __('Student solution') }}</h3>
					<p v-if="reviewedWithoutFiles" class="hw-muted">{{ __('No files were attached to this submission.') }}</p>
					<HomeworkPhotos v-else compact include-documents :rows="looseFiles" scope="solution" :reviews="fileReviews" @saved="refreshGrading" />
				</section>
				<section v-if="taskRows.length || detail.data.require_solution" class="hw-tasks" data-testid="homework-next-step">
					<div class="hw-split min-h-8">
						<h3>{{ __('Tasks') }}</h3>
						<span v-if="progress.total" class="hw-row font-medium">
							<progress :value="progress.completed" :max="progress.total" :aria-label="__('Tasks')" />
							{{ __('{0} of {1}').format(String(progress.completed), String(progress.total)) }}
						</span>
					</div>
					<p v-if="detail.data.status === 'Done' && progress.completed < progress.total" class="hw-muted mt-2">
						{{ __('The teacher accepted your work. The remaining tasks are optional.') }}
					</p>
					<div v-for="row in taskRows" :key="rowKey(row)">
						<div v-if="row === nextTask" class="hw-split hw-surface hw-next" data-testid="homework-next-task">
							<div class="min-w-0">
								<h3 :title="row.path">{{ taskTitle(row) }}</h3>
								<p v-if="autoHint" class="hw-muted mt-1">{{ autoHint }}</p>
								<p v-else-if="row.course" class="hw-muted mt-1">{{ courseTitle(row.course) }}</p>
							</div>
							<router-link class="hw-primary" :to="taskRoute(row)" :data-testid="linkID(row)">
								{{ taskAction(row) }}<span class="lucide-arrow-right size-4" aria-hidden="true" />
							</router-link>
						</div>
						<component v-else :is="taskRoute(row) ? 'router-link' : 'div'"
							:to="taskRoute(row) || undefined" :data-testid="taskRoute(row) ? linkID(row) : undefined"
							class="hw-task" :class="{ 'hw-muted': isDone(row) }" :title="row.path">
							<span class="size-4 shrink-0" :aria-label="row.state_label" role="img"
								:class="row.folder_empty || row.status === 'Unavailable' ? 'lucide-circle-minus' : isDone(row) ? 'lucide-check hw-check' : row.status === 'Awaiting Grading' ? 'lucide-clock' : 'lucide-circle'" />
							<span class="min-w-0 flex-1">{{ taskTitle(row) }}</span>
							<span v-if="row.quiz && detail.data.viewer_can_teach && row.review_submission && taskRoute(row)" class="hw-small">{{ attemptLinkLabel(row) }}</span>
							<span v-else-if="row.folder_empty || ['Unavailable','Awaiting Grading'].includes(row.status)" class="hw-small">{{ row.state_label }}</span>
							<span v-if="taskRoute(row)" class="lucide-chevron-right size-4 shrink-0" aria-hidden="true" />
						</component>
						<p v-if="row.blocked_reason" class="hw-small">{{ row.blocked_reason }}</p>
						<p v-if="row.attempts_exhausted && !isDone(row)" class="hw-small" :data-testid="'attempts-exhausted-' + row.quiz">
							{{ __('Attempts exhausted') }} · {{ row.attempts_used || 0 }}/{{ row.attempts_max || 0 }}
						</p>
						<HomeworkQuizReviews v-if="detail.data.viewer_can_teach && row.reviews?.length" :reviews="row.reviews" :assignment="props.assignmentID" />
						<div v-if="row.requirement_type === 'Open Folder' && row.images?.length" class="ms-6" :data-testid="'folder-images-' + row.folder">
							<span class="hw-small" :data-testid="'folder-progress-' + row.folder">{{ row.opened_count }} / {{ row.image_count }}</span>
							<router-link v-for="image in row.images" :key="image.name" :to="folderImageRoute(row,image)" :title="image.file_name"
								:data-testid="'folder-image-' + image.name" class="hw-task">
								<span class="size-4 shrink-0" :class="image.opened ? 'lucide-check hw-check' : 'lucide-circle'" :aria-label="image.opened ? __('Done') : __('Not done')" />
								{{ image.file_name }}
							</router-link>
						</div>
					</div>
				</section>

				<HomeworkSolutionFiles
					v-if="!reviewAssignment || reviewFailed"
					:detail="detail"
					ref="solutionFiles"
					:primary-upload="canSubmit && allConfirmed && missingFile"
					@state="onSolutionState"
					@uploading="solutionUploading = $event"
				/>

				<LearnerCheck
					v-if="detail.data.viewer_is_student && !detail.data.cancelled && detail.data.status !== 'Done'"
					:key="detail.data.name"
					:assignment="detail.data.name"
					:revision="solutionRows.map(row => row.name).join(',')"
					:disabled="solutionUploading"
					@updated="detail.reload()"
				/>

				<div
					v-if="canSubmit"
					class="space-y-4"
					v-show="detail.data.needs_revision || (allConfirmed && !missingFile)"
					data-testid="solution-submit-panel"
				>
					<FormControl
						v-if="detail.data.needs_revision"
						v-model="reply"
						type="textarea"
						rows="2"
						:label="__('Reply to the teacher (optional)')"
						:placeholder="__('What did you correct?')"
					/>
					<div class="hw-actions" v-show="allConfirmed && !missingFile">
						<button class="hw-primary"
							:data-testid="detail.data.needs_revision ? 'resubmit-button' : 'solution-submit-button'"
							:disabled="!allConfirmed || missingFile || solutionUploading || acting"
							:loading="acting"
							@click="detail.data.needs_revision ? resubmit() : submitSolution()"
						>
							{{ detail.data.needs_revision ? __('Send for review again') : __('Send for review') }}
							<span class="lucide-arrow-right size-4" aria-hidden="true" />
						</button>
					</div>
				</div>

				<details v-if="detail.data.history?.length && (detail.data.viewer_can_teach || detail.data.history.some(event => event.comment))" class="space-y-2 hw-muted">
					<summary class="cursor-pointer text-sm font-medium text-ink-gray-7">
						{{ __('History') }}
					</summary>
					<ol class="space-y-2">
						<li
							v-for="event in detail.data.history"
							:key="event.name"
							class="rounded-4 border border-outline-gray-2 px-3 py-2 text-sm"
						>
							<p class="text-ink-gray-8">
								<span class="font-medium">{{ event.actor_name }}</span>
								· {{ eventLabel(event.event) }}
								<template v-if="event.from_status || event.to_status">
									({{ statusLabel(event.from_status) }} →
									{{ statusLabel(event.to_status) }})
								</template>
							</p>
							<p class="text-xs text-ink-gray-5">
								{{ dayjs(event.creation).format('DD.MM.YYYY HH:mm') }}
							</p>
							<p
								v-if="event.comment"
								class="mt-1 whitespace-pre-line text-ink-gray-7"
							>
								{{ event.comment }}
							</p>
						</li>
					</ol>
				</details>
			</article>
		</div>

		<HomeworkAcceptDialog v-if="confirmAcceptance && detail.data?.viewer_can_teach && mayAccept(detail.data)"
			:work="detail.data" @close="confirmAcceptance = false" @accepted="confirmAcceptance = false; refreshGrading()" />
		<Dialog
			v-if="commentDialog"
			:open="true"
			:title="
				commentDialog === 'return'
					? __('Return for rework')
					: commentDialog === 'reopen'
						? __('Reopen homework')
						: __('Change deadline')
			"
			size="md"
			@update:open="(value) => (value ? null : (commentDialog = ''))"
		>
			<template #default>
				<div class="space-y-3">
					<FormControl
						v-if="commentDialog !== 'deadline'"
						type="textarea"
						v-model="actionComment"
						rows="4"
						:label="commentDialog === 'return' ? __('What to correct') : __('Comment')"
						:required="true"
					/>
					<FormControl
						v-if="commentDialog === 'deadline'"
						type="number"
						v-model="actionDays"
						:min="1"
						:label="__('For how many days')"
					/>
				</div>
			</template>
			<template #actions>
				<Button variant="subtle" @click="commentDialog = ''">{{
					__('Cancel')
				}}</Button>
				<Button variant="solid" :loading="acting" @click="runCommentAction">
					{{ __('Confirm') }}
				</Button>
			</template>
		</Dialog>

		<Dialog
			v-if="revokeOpen"
			:open="true"
			:title="__('Recall homework')"
			size="md"
			@update:open="(value) => (value ? null : (revokeOpen = false))"
		>
			<template #default>
				<FormControl
					type="textarea"
					v-model="revokeReason"
					rows="3"
					:label="__('Reason')"
					:required="true"
				/>
			</template>
			<template #actions>
				<Button variant="subtle" @click="revokeOpen = false">{{
					__('Cancel')
				}}</Button>
				<Button variant="solid" theme="red" :loading="acting" @click="revoke">
					{{ __('Recall') }}
				</Button>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import {
	Button,
	Dialog,
	Dropdown,
	FormControl,
	call,
	createResource,
	toast,
} from 'frappe-ui'
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { reviewsByFile, solutionFiles as collectFiles } from '@/utils/solutionReview'
import HomeworkKeys from '@/components/HomeworkKeys.vue'
import LearnerCheck from '@/components/Assessment/LearnerCheck.vue'
import GraderPanel from '@/components/Assessment/GraderPanel.vue'
import HomeworkQuizReviews from '@/components/HomeworkQuizReviews.vue'
import { useRouter } from 'vue-router'
import HomeworkAcceptDialog from '@/components/HomeworkAcceptDialog.vue'
import HomeworkStatus from '@/components/HomeworkStatus.vue'
import { homeworkStatus as statusLabel, mayAccept, requirementDone as isDone, pendingRequirement, workProgress } from '@/utils/homeworkUI'
import { usePageMeta } from 'frappe-ui'
import HomeworkAttempts from '@/components/HomeworkAttempts.vue'
import HomeworkPhotos from '@/components/HomeworkPhotos.vue'
import HomeworkComment from '@/components/HomeworkComment.vue'
import HomeworkSolutionFiles from '@/components/HomeworkSolutionFiles.vue'
import { lessonRouteParams } from '@/utils/homeworkSelection'
import { resourceErrorMessage } from '@/utils/resource'
import { formatDueAt, siteWallClock } from '@/utils/dueDate'
import { downloadViaAnchor } from '@/utils/download'
import { copyText } from '@/utils/clipboard'
import { safeUrl } from '@/utils/safeUrl'

import { redirectToLogin } from '@/utils/loginReturn'
const router = useRouter()
const dayjs = inject('$dayjs')
// E01: the guest-vs-signed distinction the login return needs (a guest has
// no user data at all).
const user = inject('$user')

const quizAttempts = ref()
const grader = ref()
const keysBusy = ref(false)
const review = ref()
const reviewFailed = ref(false)
const looseFiles = computed(() => collectFiles(review.value?.loose || []))
const reviewAssignment = computed(() => detail.data?.viewer_can_teach && !detail.data.viewer_is_student && !detail.data.cancelled ? detail.data.name : null)
const attemptReviews = computed(() => {
	const map = {}
	for (const test of review.value?.tests || []) {
		for (const attempt of test.attempts) {
			const items = attempt.items.map(row => ({ ...row, submission: attempt.name }))
			map[attempt.name] = {
				...attempt,
				sheets: collectFiles(attempt.items, attempt.files),
				typed: items.filter(row => row.reason && !row.files.length),
				items,
			}
		}
	}
	return map
})
const reviewedWithoutFiles = computed(() =>
	reviewAssignment.value && detail.data.status === 'Review' && review.value && !reviewFailed.value &&
	!looseFiles.value.length && !Object.values(attemptReviews.value).some(attempt => attempt.sheets.length)
)
const reviewRows = computed(() => [
	...(review.value?.loose || []),
	...Object.values(attemptReviews.value).flatMap(a => a.items),
])
const fileReviews = computed(() => {
	const attempts = Object.values(attemptReviews.value)
	return reviewsByFile(
		reviewRows.value,
		attempts.filter(a => a.items.some(row => row.ai_decision)).flatMap(a => a.files)
	)
})
let revision = 0
async function loadReview() {
	const assignment = reviewAssignment.value
	const request = ++revision
	if (!assignment) return
	try {
		const next = await call('lms.lms.quiz_ai.homework.review', { assignment })
		if (request !== revision) return
		review.value = next
		reviewFailed.value = false
	} catch {
		if (request !== revision) return
		reviewFailed.value = !review.value
		toast.error('Не удалось получить результаты проверки')
	}
}
function downloadReview() {
	downloadViaAnchor('/api/method/lms.lms.quiz_ai.homework.download?assignment=' + encodeURIComponent(reviewAssignment.value))
}
function refreshGrading(refreshQueue = true) {
	detail.reload()
	quizAttempts.value?.refresh()
	solutionFiles.value?.reload()
	loadReview()
	if (refreshQueue) grader.value?.load()
}

const props = defineProps({ assignmentID: { type: String, required: true } })

const active = computed(() => !detail.data?.cancelled && ['To Do', 'In Progress'].includes(detail.data?.status))
const progress = computed(() => workProgress(detail.data, detail.data.viewer_can_teach ? detail.data.has_solution : solutionRows.value.length > 0))
const latestComment = (event) =>
	detail.data?.history?.find((row) => row.event === event)?.comment || ''

const EVENT_LABELS = {
	assigned: 'Assigned',
	started: 'Started',
	submitted_for_review: 'Sent for review',
	solution_submitted: 'Sent for review',
	accepted: 'Accepted',
	returned_for_revision: 'Returned for rework',
	resubmitted: 'Sent again',
	reopened: 'Reopened',
	deadline_changed: 'Deadline changed',
	revoked: 'Recalled',
	requirement_invalidated: 'Result invalidated',
}
const eventLabel = (event) => __(EVENT_LABELS[event] || event)

const detail = createResource({
	url: 'lms.lms.homework_api.get_homework_assignment',
	makeParams: () => ({ name: props.assignmentID }),
})

// E03: the solution-files panel reloads with the card so a status change
// (review submitted, accepted, returned) flips its editability at once.
const solutionFiles = ref(null)
watch(reviewAssignment, () => {
	review.value = undefined
	reviewFailed.value = false
	loadReview()
})

watch(
	() => detail.data?.status,
	() => {
		if (detail.data?.name) solutionFiles.value?.reload?.()
	}
)

onMounted(async () => {
	// B11: read the card FIRST -- the payload's viewer_is_student is the
	// structured role signal. Only the student's own open starts execution, so a
	// teacher's preview fires no student-only action at all and no suppressed
	// error toast is needed (the old locale-string sniffing is gone). The state
	// the opening produced is read back with a second reload -- a fully
	// pre-credited card arrives already in Review. frappe-ui's `call` returns a
	// real promise; wiring resolve/reject through resource.update() never
	// settles (R01).
	try {
		const payload = await detail.reload()
		if (!payload?.viewer_is_student) return
		await call('lms.lms.homework_api.open_homework', {
			assignment: props.assignmentID,
		})
	} catch (error) {
		// E01: on a guest-access site the router lets a Guest through, but the
		// card itself is never public -- the API refuses. A guest here is
		// offered the login that returns them to exactly this page; a signed-in
		// viewer who merely lacks this card keeps the plain refusal (no data
		// leak, no redirect loop).
		if (!user.data?.name) {
			redirectToLogin()
			return
		}
		toast.error(resourceErrorMessage(error, __('Error')))
		return
	}
	detail.reload()
})

// A quiz can be the only pending requirement of an already opened lesson.
const visibleTasks = computed(() => (detail.data?.requirements || []).filter(row =>
	!(row.requirement_type === 'Pass Quiz' && review.value?.tests?.some(test => test.quiz === row.quiz))
))
const actionable = row => pendingRequirement(row) && row.status !== 'Awaiting Grading' &&
	!row.attempts_exhausted && !row.blocked_reason && taskRoute(row)
const nextTask = computed(() => active.value && detail.data.viewer_is_student
	? visibleTasks.value.find(actionable) : null)
const taskRows = computed(() => {
	const rows = visibleTasks.value.filter(row => row !== nextTask.value)
	return [
		...(nextTask.value ? [nextTask.value] : []),
		...rows.filter(pendingRequirement),
		...rows.filter(row => !pendingRequirement(row)),
	]
})
const autoHint = computed(() => {
	if (!nextTask.value || canSubmit.value || visibleTasks.value.filter(pendingRequirement).length !== 1) return ''
	return nextTask.value.quiz ? __('After this quiz the homework will be sent for review automatically.') :
		__('After this task the homework will be sent for review automatically.')
})
const taskAction = row => {
	if (row.quiz) return __('Take quiz')
	if (row.requirement_type === 'Open Lesson') return __('Open lesson')
	return __('Open')
}
const taskTitle = row => {
	if (row.requirement_type === 'Open Lesson' && visibleTasks.value.some(other =>
		other.quiz && other.lesson === row.lesson && other.label === row.label))
		return __('Lesson material') + (row.chapter_title ? ' · ' + row.chapter_title : '')
	return row.label
}
const taskRoute = row => {
	if (detail.data.cancelled || row.status === 'Unavailable' || row.blocked_reason) return null
	if (row.quiz) {
		if (detail.data.viewer_can_teach && (!row.review_submission || row.reviews?.length)) return null
		if (!detail.data.viewer_can_teach && !isDone(row) && (!active.value || row.attempts_exhausted)) return null
		return attemptRoute(row)
	}
	return rowRoute(row.route)
}
const linkID = row => row.quiz ? 'attempt-' + row.quiz : 'open-material-' + (row.lesson || row.folder || row.reference_assignment)

// R18: the course titles ship with the assignment payload itself -- the
// student's checklist must not depend on the teacher's course list.
const courseTitles = computed(() => detail.data?.course_titles || {})
const courseTitle = (name) => courseTitles.value[name] || name

// E05: the frozen teacher materials of this assignment -- every row carries
// its private download URL.
const materialRows = computed(() => {
	const rows = detail.data?.materials || []
	return rows.filter(
		(row) => row.role === 'Material' || row.role === 'Detail Image'
	)
})

const reply = ref('')
const canSubmit = computed(() => {
	const data = detail.data
	return data?.viewer_is_student && data.status === 'In Progress' && !data.cancelled &&
		(data.manual_submission || data.require_solution || data.needs_revision)
})
const solutionRows = ref([])
const solutionUploading = ref(false)
const missingFile = computed(() => detail.data?.require_solution && !solutionRows.value.length)
const onSolutionState = (payload) => {
	solutionRows.value = payload?.rows || []
}

const allConfirmed = computed(() => {
	const data = detail.data
	if (!data) return false
	if (!data.requirements?.length) return Boolean(data.require_solution)
	return !data.requirements.some(pendingRequirement)
})
const rowKey = (row) =>
	row.id ||
	[row.requirement_type, row.lesson, row.quiz, row.reference_assignment, row.folder]
		.filter(Boolean)
		.join(':')

// R18: a detail left open goes stale while the other side works; a controlled
// refetch on visibility/focus keeps it current, with listeners cleaned up.
const refetchIfVisible = () => {
	if (document.visibilityState === 'visible' && detail.data) {
		detail.reload()
		if (reviewAssignment.value) {
			loadReview()
			grader.value?.load()
			solutionFiles.value?.reload()
		}
	}
}
onMounted(() => {
	window.addEventListener('focus', refetchIfVisible)
	document.addEventListener('visibilitychange', refetchIfVisible)
})
onUnmounted(() => {
	window.removeEventListener('focus', refetchIfVisible)
	document.removeEventListener('visibilitychange', refetchIfVisible)
})

const backToBoard = () => {
	const back = router.options.history.state?.back
	if (typeof back === 'string' && back.includes('/homework/execution')) return router.back()
	router.push({ name: 'HomeworkExecution', query: detail.data?.viewer_can_teach ? { student: detail.data.student } : {} })
}

// A checklist row's own link into the real course page (spec 5.3.3), carrying
// the homework context so the way back is right there after opening. Numbers
// are the outline's multi-segment route numbers (task #28: "2-1-3").
const rowRoute = (route) => {
	if (!route) return null
	if (route.type === 'lesson' && route.number) {
		return {
			name: 'Lesson',
			params: {
				courseName: route.course,
				...lessonRouteParams(route.number),
			},
			query: { hw: props.assignmentID },
		}
	}
	if (route.type === 'quiz') {
		return {
			name: 'QuizPage',
			params: { quizID: route.quiz },
			query: { hw: props.assignmentID },
		}
	}
	if (route.type === 'assignment') {
		return {
			name: 'AssignmentSubmission',
			params: { assignmentID: route.assignment, submissionName: 'new' },
			query: { hw: props.assignmentID },
		}
	}
	if (route.type === 'folder' && route.folder) {
		// Task #41: the folder group links into the REAL gallery page (never a
		// copy of the images), carrying the homework context for the way back.
		return {
			name: 'CourseFolder',
			params: { courseName: route.course, folderName: route.folder },
			query: { hw: props.assignmentID },
		}
	}
	return null
}

// Task #41: one image sub-row's deep link into the gallery -- the lightbox
// opens on exactly that image, which records its own completion (#1521).
const folderImageRoute = (row, image) => ({
	name: 'CourseFolder',
	params: {
		courseName: row.route?.course || row.course,
		folderName: row.folder,
	},
	query: { hw: props.assignmentID, image: image.name },
})

// A teacher reviews the best graded attempt or the latest pending attempt.
// Students keep the direct report link for the attempt that earned credit.
const attemptRoute = (row) => {
	if (detail.data.viewer_can_teach) {
		return {
			name: 'QuizSubmission',
			params: { submission: row.review_submission },
			query: { hw: props.assignmentID },
		}
	}
	return {
		name: 'QuizPage',
		params: { quizID: row.quiz },
		query: {
			hw: props.assignmentID,
			...(isDone(row) && row.proof_name ? { submission: row.proof_name } : {}),
		},
	}
}

const attemptLinkLabel = (row) => {
	if (!detail.data.viewer_can_teach) {
		return isDone(row) && row.proof_name ? __('Report') : __('Attempt')
	}
	const label = __('Attempts ({0})').format(String(row.attempts_used))
	return row.best_percentage == null ? label : label + ' · ' + row.best_percentage + '%'
}

const acting = ref(false)
const commentDialog = ref('')
const actionComment = ref('')
const actionDays = ref(7)
const revokeOpen = ref(false)
const revokeReason = ref('')

const teacherMenu = computed(() => [
	...(looseFiles.value.length || Object.values(attemptReviews.value).some(a => a.sheets.length)
		? [{
			label: 'Скачать все решения (ZIP)',
			icon: 'lucide-file-archive',
			onClick: () => downloadViaAnchor('/api/method/lms.lms.homework_attachments.download_assignment_archive?assignment=' + encodeURIComponent(reviewAssignment.value)),
		}]
		: []),
	{
		label: __('Change deadline'),
		icon: 'lucide-calendar-clock',
		onClick: () => {
			actionDays.value = detail.data?.days || 7
			commentDialog.value = 'deadline'
		},
	},
	{
		label: __('Recall'),
		icon: 'lucide-undo-2',
		onClick: () => {
			revokeReason.value = ''
			revokeOpen.value = true
		},
	},
])

function downloadAssignmentPdf() {
	// F04: a real download through a programmatic anchor -- the server sets
	// Content-Disposition, no popup involved.
	downloadViaAnchor(
		`/api/method/lms.lms.homework_pdf.download_homework_assignment_pdf?name=${encodeURIComponent(
			props.assignmentID
		)}`
	)
}

// E01: the full origin + SPA path of THIS card, so the link works from mail,
// chat and external readers alike.
const studentLink = computed(() => {
	if (!detail.data?.name) return ''
	const basePath = window.lms_path ? `/${window.lms_path}` : '/lms'
	return `${window.location.origin}${basePath}/homework/assignment/${detail.data.name}`
})

const copied = ref(false)

async function copyStudentLink() {
	try {
		await copyText(studentLink.value)
		copied.value = true
		setTimeout(() => (copied.value = false), 2000)
	} catch {
		toast.error(__('Could not copy the link'))
	}
}

const callAction = (url, params) =>
	new Promise((resolve, reject) => {
		createResource({
			url,
			params,
			auto: true,
			onSuccess: resolve,
			onError: reject,
		})
	})

const runAction = async (promise, successMessage) => {
	acting.value = true
	try {
		await promise
		toast.success(__(successMessage))
		detail.reload()
	} catch (err) {
		toast.error(resourceErrorMessage(err, __('Error')))
		console.error(err)
	}
	acting.value = false
}

const confirmAcceptance = ref(false)
watch(() => props.assignmentID, () => {
	confirmAcceptance.value = false
	solutionRows.value = []
	reply.value = ''
	actionComment.value = ''
	commentDialog.value = ''
})
watch(commentDialog, () => { actionComment.value = '' })
watch(() => detail.data?.needs_revision, (value) => { if (!value) reply.value = '' })

const submitSolution = () =>
	runAction(
		callAction('lms.lms.homework_api.submit_homework_solution', {
			assignment: props.assignmentID,
		}),
		'Sent for review'
	)

const resubmit = () =>
	runAction(
		callAction('lms.lms.homework_api.resubmit_homework', {
			assignment: props.assignmentID,
			comment: reply.value.trim(),
		}),
		'Sent for review'
	)

const runCommentAction = () => {
	const comment = actionComment.value.trim()
	if (commentDialog.value === 'deadline') {
		const days = Number(actionDays.value)
		if (!Number.isInteger(days) || days < 1) {
			toast.error(__('Number of days must be a whole number of at least 1'))
			return
		}
		commentDialog.value = ''
		return runAction(
			callAction('lms.lms.homework_api.change_homework_deadline', {
				assignment: props.assignmentID,
				days,
			}),
			'Deadline changed'
		)
	}
	if (!comment) {
		toast.error(__('A comment is required'))
		return
	}
	const kind = commentDialog.value
	commentDialog.value = ''
	const url =
		kind === 'return'
			? 'lms.lms.homework_api.return_homework'
			: 'lms.lms.homework_api.reopen_homework'
	return runAction(
		callAction(url, { assignment: props.assignmentID, comment }),
		'Saved'
	)
}

const revoke = async () => {
	const reason = revokeReason.value.trim()
	if (!reason) {
		toast.error(__('A reason is required'))
		return
	}
	revokeOpen.value = false
	await runAction(
		callAction('lms.lms.homework_api.revoke_homework', {
			assignment: props.assignmentID,
			reason,
		}),
		'Recalled'
	)
	router.push({ name: 'HomeworkExecution' })
}
usePageMeta(() => ({ title: __('Homework workspace') }))
</script>

<style scoped>
.hw-top { min-height: 56px; padding: 0 32px; border-bottom: var(--hw-line) }
.hw-paper { max-width: 848px; margin-inline: auto; padding: 40px 32px 64px; display: flex; flex-direction: column; gap: 32px }
.hw-paper > header { display: grid; gap: 24px }
.hw-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px }
.hw-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 24px; margin-top: 8px }
.hw-grade { flex-shrink: 0 }
.hw-next.hw-surface { padding: 24px; margin: 12px 0 8px }
.hw-task { display: flex; align-items: center; gap: 12px; min-height: 40px; padding: 8px 12px; border-radius: var(--hw-control); font-weight: 500 }
.hw-task.hw-muted { font-weight: 400 }
a.hw-task:hover { background: var(--hw-soft); color: var(--hw-ink) }
.hw-check { color: var(--hw-accent) }
@media (max-width: 760px) {
	.hw-top { min-height: 48px; padding: 0 16px }
	.hw-paper { padding: 24px 16px 48px; gap: 24px }
	.hw-paper > header { gap: 16px }
	.hw-heading, .hw-next { flex-direction: column; align-items: stretch }
	.hw-meta { gap: 8px 16px; font-size: 12px; line-height: 16px }
	.hw-grade { flex-wrap: wrap }
	.hw-grade > button, .hw-actions > button { flex: 1 }
	.hw-next.hw-surface { padding: 16px }
	.hw-task { padding: 8px 0; gap: 8px; min-height: 48px }
}
</style>
