<template>
	<div class="flex h-full min-w-0 flex-col overflow-y-auto">
		<PageHeader :breadcrumbs="breadcrumbs">
			<template #actions>
				<router-link :to="{ name: 'StudySchedule', query: student ? { student } : {} }" aria-label="Расписание занятий" title="Расписание занятий" class="inline-flex items-center gap-1 p-2 text-sm text-ink-gray-7">
					<span class="lucide-calendar-days size-4"/><span class="hidden md:inline">Расписание</span>
				</router-link>
				<Button
					v-if="canCreateHomework"
					variant="solid"
					@click="
						router.push({
							name: 'HomeworkNew',
							query: { student: student || undefined },
						})
					"
					>{{ __('Create homework') }}</Button
				>
			</template>
		</PageHeader>
		<HomeworkWorkspaceTabs
			v-if="canCreateHomework"
			active="HomeworkExecution"
			:student="student"
		/>
		<div class="flex flex-wrap items-center gap-3 px-4 py-3 md:px-6">
			<div class="flex w-full flex-wrap items-center justify-between gap-2">
				<h1 class="text-xl font-semibold text-ink-gray-9">
					{{
						overviewOpen
							? __('Students')
							: canPickStudent
								? __('Student board')
								: __('My homework')
					}}
				</h1>
				<div class="flex gap-1">
					<Button
						v-if="canPickStudent && student"
						@click="openStudentBoard('')"
						>{{ __('All students') }}</Button
					>
					<Button v-if="overviewOpen" @click="byStudent = !byStudent">{{
						byStudent ? __('All assignments') : __('Students')
					}}</Button>
					<div v-else class="flex rounded-5 bg-surface-gray-2 p-1" role="group" :aria-label="__('Homework')">
						<button
							v-for="mode in [false, true]"
							:key="String(mode)"
							type="button"
							:aria-pressed="listMode === mode"
							class="inline-flex items-center gap-1.5 rounded-4 px-3 py-1.5 text-sm"
							:class="listMode === mode ? 'bg-surface-base font-medium text-ink-gray-9 shadow-sm' : 'text-ink-gray-6'"
							@click="listMode = mode"
						>
							<span class="size-4" :class="mode ? 'lucide-list' : 'lucide-columns-3'" aria-hidden="true" />
							{{ mode ? __('List') : __('Board') }}
						</button>
					</div>
				</div>
			</div>
			<HomeworkStudentPicker
				v-if="canPickStudent && !overviewOpen"
				v-model="student"
				empty-label="All students"
				class="w-full sm:w-96"
				data-testid="board-student-select"
			/>
		</div>
		<HomeworkWeek
			v-if="!canPickStudent && !cancelledOnly && week"
			:week="week"
			v-model:offset="weekOffset"
			@open="openCard"
		/>
		<div class="flex flex-wrap items-center gap-2 px-4 pb-2 md:px-6">
			<FormControl
				type="text"
				v-model="search"
				class="w-full sm:w-64"
				:placeholder="
					overviewOpen && byStudent ? __('Student or assignment') : __('Search')
				"
				:aria-label="__('Search')"
			>
				<template #prefix>
					<span class="lucide-search size-4 text-ink-gray-5" />
				</template>
			</FormControl>
			<Select
				v-model="statusFilter"
				:options="statusOptions"
				:placeholder="__('Status')"
				class="w-full sm:w-48"
			/>
			<details class="relative text-sm text-ink-gray-6">
				<summary class="cursor-pointer px-2 py-2">
					{{ __('Homework filters') }}
				</summary>
				<div
					class="absolute start-0 top-full z-20 w-64 space-y-3 rounded-5 border border-outline-gray-2 bg-surface-base p-3 shadow-md"
				>
					<Select
						v-if="canPickStudent"
						v-model="courseFilter"
						:options="courseOptions"
						:placeholder="__('Course')"
					/>
					<BooleanSwitch
						v-model="overdueOnly"
						size="sm"
						:label="__('Overdue')"
					/>
					<BooleanSwitch
						v-if="!overviewOpen"
						v-model="cancelledOnly"
						size="sm"
						:label="__('Recalled')"
						data-testid="board-cancelled-switch"
					/>
				</div>
			</details>
		</div>
		<!-- E08: the overview table -- one row per issued assignment, full
		     server-side counts and paging, a jump to the card or the board. -->
		<div v-if="overviewOpen && canPickStudent" class="px-4 pb-2 md:px-6">
			<div class="mb-2 flex flex-wrap items-center gap-2 text-xs">
				<span
					v-for="(count, label) in overviewCounts"
					:key="label"
					class="rounded-4 bg-surface-gray-2 px-2 py-1 text-ink-gray-7"
					:data-testid="`overview-count-${label}`"
				>
					{{ statusLabel(label) }}: {{ count }}
				</span>
			</div>
			<div v-if="byStudent" class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
				<button
					v-for="person in overviewRows"
					:key="person.student"
					type="button"
					class="student-card"
					@click="openStudentBoard(person.student)"
				>
					<span class="flex items-center gap-3">
						<span class="person-initial">{{ person.student_name?.[0] }}</span>
						<strong class="min-w-0 flex-1 truncate">{{
							person.student_name
						}}</strong>
						<span class="lucide-chevron-right size-4" />
					</span>
					<span class="mt-4 flex flex-wrap gap-2 text-sm">
						<span>{{ __('Homework') }} · {{ person.total }}</span>
						<span class="text-ink-blue-6"
							>{{ __('In progress') }} · {{ person.active }}</span
						>
						<b v-if="person.review" class="text-ink-orange-6"
							>{{ statusLabel('Review') }} · {{ person.review }}</b
						>
						<span v-if="person.overdue" class="text-ink-red-5"
							>{{ __('Overdue') }} · {{ person.overdue }}</span
						>
					</span>
				</button>
				<p v-if="!overviewRows.length" class="py-6 text-sm text-ink-gray-6">
					{{ overview.loading ? __('Loading…') : __('No homework found') }}
				</p>
			</div>
			<div
				v-else
				class="overflow-x-auto rounded-6 border border-outline-gray-2"
			>
				<table
					class="w-full min-w-[580px] text-sm"
					data-testid="homework-overview"
				>
					<thead class="bg-surface-gray-1 text-left text-xs text-ink-gray-5">
						<tr>
							<th class="px-3 py-2">{{ __('Student') }}</th>
							<th class="px-3 py-2">{{ __('Homework') }}</th>
							<th class="px-3 py-2">{{ __('Status') }}</th>
							<th class="px-3 py-2">{{ __('Due') }}</th>
							<th class="px-3 py-2"></th>
						</tr>
					</thead>
					<tbody class="divide-y divide-outline-gray-1">
						<tr
							v-for="row in overviewRows"
							:key="row.name"
							:data-testid="`overview-row-${row.name}`"
						>
							<td class="px-3 py-2">{{ row.student_name }}</td>
							<td class="px-3 py-2">
								<router-link
									:to="{
										name: 'HomeworkDetail',
										params: { assignmentID: row.name },
									}"
									class="text-ink-gray-9 underline"
								>
									{{ row.title }}
								</router-link>
								<p v-if="row.require_solution && !row.total_requirements" class="mt-1 text-xs text-ink-gray-6">
									{{ __('Submit a solution file') }}
								</p>
								<p v-else class="mt-1 text-xs text-ink-gray-5">
									{{
										__('{0} of {1} items completed').format(
											String(row.completed_requirements),
											String(row.total_requirements)
										)
									}}
									·
									{{
										__('Tests: {0}/{1}').format(
											String(row.quizzes_completed),
											String(row.quizzes_total)
										)
									}}
								</p>
							</td>
							<td class="px-3 py-2">
								{{ statusLabel(row.status) }}
								<router-link
									v-if="row.awaiting_quiz_review"
									:to="{ name: 'HomeworkDetail', params: { assignmentID: row.name } }"
									class="mt-1 block text-sm font-medium text-ink-blue-6 underline"
								>
									{{ __('Review quiz answers') }}
								</router-link>
								<span
									v-if="row.needs_revision"
									class="ml-1 rounded-4 bg-surface-orange-1 px-1.5 py-0.5 text-xs text-ink-orange-5"
								>
									{{ __('Needs rework') }}
								</span>
								<p
									v-if="row.blocking_reason"
									class="mt-1 max-w-56 text-xs text-ink-gray-5"
								>
									{{ row.blocking_reason }}
								</p>
							</td>
							<td class="px-3 py-2">
								<span :class="row.overdue ? 'text-ink-red-5' : ''">
									{{ siteWallClockShort(row.due_at_iso) }}
								</span>
							</td>
							<td class="px-3 py-2">
								<Button
									variant="ghost"
									size="sm"
									@click="openStudentBoard(row.student)"
								>
									{{ __('Student board') }}
								</Button>
							</td>
						</tr>
						<tr v-if="!overviewRows.length">
							<td colspan="5" class="px-3 py-4 text-sm text-ink-gray-5">
								{{
									overview.loading ? __('Loading…') : __('No homework found')
								}}
							</td>
						</tr>
					</tbody>
				</table>
			</div>
			<div class="mt-2 flex items-center gap-2">
				<Button
					v-if="overviewTotal > overviewRows.length"
					variant="subtle"
					size="sm"
					:disabled="overview.loading"
					@click="loadMoreOverview"
				>
					{{ __('Load more') }}
				</Button>
				<span class="text-xs text-ink-gray-5">
					{{
						__('{0} of {1}').format(
							String(overviewRows.length),
							String(overviewTotal)
						)
					}}
				</span>
			</div>
		</div>

		<p
			v-if="cancelledOnly && !overviewOpen"
			class="px-4 pb-2 text-sm text-ink-gray-5 md:px-6"
			data-testid="board-cancelled-note"
		>
			{{ __('Recalled assignments: history only, no updates.') }}
		</p>

		<p
			v-if="!overviewOpen && !boardLoaded"
			class="px-4 py-6 text-sm text-ink-gray-5 md:px-6"
		>
			{{ __('Loading…') }}
		</p>
		<div
			v-else-if="!overviewOpen && !columns.some((column) => column.count)"
			class="mx-4 rounded-6 border border-outline-gray-2 p-6 text-sm md:mx-6"
			data-testid="homework-board-empty"
		>
			<p class="text-ink-gray-7">
				{{
					search || statusFilter || courseFilter || overdueOnly || cancelledOnly
						? __('No homework matches these filters.')
						: canPickStudent
							? __(
									'No homework has been assigned to this student yet. Choose a template and assign it to them.'
								)
							: __(
									'Your homework will appear here when your teacher assigns it.'
								)
				}}
			</p>
			<Button
				v-if="canCreateHomework"
				class="mt-3"
				variant="solid"
				@click="
					router.push({
						name: 'HomeworkLibrary',
						query: { student: student || undefined },
					})
				"
				>{{ __('Choose homework template') }}</Button
			>
		</div>
		<div
			v-else-if="!overviewOpen"
			class="board-scroll px-4 pb-4 md:px-6"
			data-testid="homework-board"
		>
			<div
				class="board-grid"
				:class="{ 'list-mode': listMode || statusFilter }"
			>
				<section
					v-for="column in columns"
					:key="column.status"
					v-show="!statusFilter || column.status === statusFilter"
					class="board-column min-w-0 rounded-7"
					:data-status="column.status"
					:aria-label="statusLabel(column.status)"
					:data-testid="`board-column-${column.status}`"
				>
					<header class="flex items-center justify-between px-3 pt-3">
						<span class="text-sm font-medium text-ink-gray-7">
							{{ statusLabel(column.status) }}
						</span>
						<span
							class="rounded-4 bg-surface-gray-4 px-1.5 py-0.5 text-xs text-ink-gray-6"
							:data-testid="`board-count-${column.status}`"
						>
							{{ column.count }}
						</span>
					</header>
					<p class="px-3 pt-1 text-xs text-ink-gray-5">
						{{ columnHint(column.status) }}
					</p>

					<div class="flex flex-col gap-3 p-2">
						<p
							v-if="!column.cards.length"
							class="px-1 py-3 text-center text-xs text-ink-gray-5"
						>
							{{ __('Nothing here') }}
						</p>

						<article
							v-for="card in column.cards"
							:key="card.name"
							class="cursor-pointer rounded-6 border border-outline-gray-2 bg-surface-base p-3 shadow-sm transition-shadow hover:shadow-md"
							:data-testid="`board-card-${card.name}`"
							tabindex="0"
							role="button"
							:aria-label="card.title"
							@click="openCard(card)"
							@keydown.enter.self="openCard(card)"
							@keydown.space.self.prevent="openCard(card)"
						>
							<h4
								class="break-words text-base font-semibold leading-5 text-ink-gray-9"
								:title="card.title"
							>
								{{ card.title }}
							</h4>
							<p v-if="!canPickStudent" class="mt-1 text-xs text-ink-gray-5">
								{{ card.teacher_name }}
							</p>

							<div class="mt-2 flex flex-wrap items-center gap-1">
								<span
									class="rounded-4 px-1.5 py-0.5 text-xs"
									:class="
										card.overdue
											? 'bg-surface-red-2 text-ink-red-5'
											: 'bg-surface-gray-3 text-ink-gray-7'
									"
								>
									<span
										:class="
											card.overdue ? 'lucide-alarm-clock' : 'lucide-calendar'
										"
										class="mr-1 inline-block size-3 align-[-2px]"
										aria-hidden="true"
									/>
									{{ dueLabel(card) }}
									{{ card.overdue ? ' · ' + __('Overdue') : '' }}
								</span>
								<span
									v-if="card.submitted_late"
									class="rounded-4 bg-surface-orange-1 px-1.5 py-0.5 text-xs text-ink-orange-5"
								>
									{{ __('Submitted after the deadline') }}
								</span>
								<span
									v-if="card.needs_revision"
									class="rounded-4 bg-surface-orange-1 px-1.5 py-0.5 text-xs text-ink-orange-6"
								>
									{{ __('Needs rework') }}
								</span>
							</div>

							<div v-if="card.total_requirements" class="mt-2">
								<div
									class="h-1.5 w-full overflow-hidden rounded-full bg-surface-gray-3"
								>
									<div
										class="card-progress h-full rounded-full"
										:style="{ width: progressPercent(card) + '%' }"
									/>
								</div>
								<p class="mt-1 text-xs text-ink-gray-6">
									{{ progressLine(card) }}
									<template v-if="card.quizzes_total">
										· {{ __('quizzes') }}
									</template>
								</p>
							</div>

							<div v-if="card.require_solution" class="mt-2 flex items-center gap-1 text-xs text-ink-gray-7">
								<span class="lucide-file-up size-4 shrink-0" aria-hidden="true" />
								{{ __('Submit a solution file') }}
							</div>
							<div v-if="card.needs_revision && card.last_revision_comment"
								class="mt-2 line-clamp-3 break-words rounded-4 bg-surface-orange-1 p-2 text-sm text-ink-orange-7">
								{{ card.last_revision_comment }}
							</div>
							<Button
								v-if="
									!canPickStudent && !cancelledOnly &&
									(card.continue_target || card.manual_submission || card.require_solution || card.needs_revision) &&
									['To Do', 'In Progress'].includes(column.status)
								"
								variant="outline"
								size="sm"
								class="mt-2 w-full"
								@click.stop="continueCard(card)"
							>
								{{
									column.status === 'To Do'
										? __('Start homework')
										: card.continue_target && !card.needs_revision ? __('Continue homework') : __('Open homework')
								}}
							</Button>
							<Button
								v-if="canPickStudent"
								class="mt-3 w-full"
								:variant="column.status === 'Review' ? 'solid' : 'outline'"
								@click.stop="openCard(card)"
								>{{
									column.status === 'Review'
										? __('Review homework')
										: __('Progress and tests')
								}}</Button
							>
						</article>

						<Button
							v-if="column.has_more"
							variant="subtle"
							size="sm"
							class="w-full"
							@click="loadMore(column.status)"
						>
							{{ __('Load more') }}
						</Button>
					</div>
				</section>
			</div>
		</div>
	</div>
</template>

<script setup>
// The execution board (spec 5.1): four columns, full counts, per-column paging,
// filters in the query string. A student always sees their own board -- the
// `student` URL parameter is never the authority, the server re-checks it. A
// teacher picks a student and the whole board state is re-fetched with the new
// target, so no card of the previous student survives the switch (A33).
import {
	Button,
	FormControl,
	call,
	createResource,
	toast,
	usePageMeta,
} from 'frappe-ui'
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import HomeworkWeek from '@/components/HomeworkWeek.vue'
import HomeworkWorkspaceTabs from '@/components/HomeworkWorkspaceTabs.vue'
import HomeworkStudentPicker from '@/components/HomeworkStudentPicker.vue'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import Select from '@/components/Controls/Select.vue'
import BooleanSwitch from '@/components/Controls/BooleanSwitch.vue'
import { lessonRouteParams, progressLine } from '@/utils/homeworkSelection'
import { resourceErrorMessage } from '@/utils/resource'
import { siteWallClockShort } from '@/utils/dueDate'

const route = useRoute()
const router = useRouter()
const user = inject('$user')

const BOARD_STATUSES = ['To Do', 'In Progress', 'Review', 'Done']
const STATUS_LABELS = {
	'To Do': 'To Do',
	'In Progress': 'In Progress',
	Review: 'Awaiting teacher review',
	Done: 'Homework accepted',
}
const statusLabel = (status) => __(STATUS_LABELS[status] || status)
const columnHint = (status) => {
	const hints = canPickStudent.value
		? {
				'To Do': 'The student has not started yet.',
				'In Progress': 'The student is completing the homework.',
				Review: 'Open the work to accept it or return it with a comment.',
				Done: 'Accepted by the teacher.',
			}
		: {
				'To Do': 'Open the card to start.',
				'In Progress': 'Finish the checklist and required tests.',
				Review: 'Waiting for the teacher to check.',
				Done: 'Accepted by the teacher.',
			}
	return __(hints[status] || '')
}

const canPickStudent = computed(() =>
	Boolean(
		user.data?.is_moderator ||
		user.data?.is_instructor ||
		user.data?.is_evaluator
	)
)
const canCreateHomework = computed(() =>
	Boolean(user.data?.is_moderator || user.data?.is_instructor)
)

const student = ref(String(route.query.student || ''))
const search = ref(String(route.query.title || ''))
const statusFilter = ref(String(route.query.status || ''))
const courseFilter = ref(String(route.query.course || ''))
const overdueOnly = ref(Boolean(route.query.overdue))
// The recalled-assignments history (spec 8.1): a separate read-only view, not a
// fifth board column.
const cancelledOnly = ref(Boolean(route.query.recalled))

const emptyColumns = () =>
	BOARD_STATUSES.map((status) => ({
		status,
		count: 0,
		cards: [],
		has_more: false,
	}))

const columns = ref(emptyColumns())
const weekOffset = ref(0)
const week = ref(null)
const boardLoaded = ref(false)
const offsets = ref({})

// R11: every fetch carries a generation number; a late answer of an earlier
// generation is dropped, so fast student switches can never paint the previous
// student's board (the resource contract alone cannot guarantee ordering).
let boardGeneration = 0

// The confirmed depth of a column moves ONLY with a response that was actually
// applied (B08/C03): `offsets` holds the number of cards each column shows after
// the last accepted window. A failed or superseded fetch leaves the boundary
// alone (or restores it from the cards on screen), so a retry asks for the same
// logical page instead of skipping ten cards.
const fetchBoard = ({ merge = false, offsets: requestedOffsets } = {}) => {
	const generation = ++boardGeneration
	const request = call('lms.lms.homework_api.get_homework_board', {
		student: student.value || null,
		search: search.value,
		status: statusFilter.value || null,
		overdue: overdueOnly.value,
		course: courseFilter.value || null,
		offsets: JSON.stringify(requestedOffsets || offsets.value),
		include_cancelled: cancelledOnly.value,
		week_offset: canPickStudent.value ? undefined : weekOffset.value,
	})
	request
		.then((data) => {
			if (generation !== boardGeneration) return
			applyBoard(data, { merge })
			// C03: the confirmed depth follows what was actually applied -- the
			// authoritative window, never the number the request hoped for.
			offsets.value = Object.fromEntries(
				columns.value.map((column) => [column.status, column.cards.length])
			)
		})
		.catch((error) => {
			if (generation !== boardGeneration) return
			restoreOffsetsFromColumns()
			boardLoaded.value = true
			toast.error(resourceErrorMessage(error, __('Error')))
			console.error(error)
		})
	return request
}

// B08: after anything but a clean apply, the boundary is re-derived from what
// is really on screen -- never left pointing past a page that never arrived.
const restoreOffsetsFromColumns = () => {
	const restored = {}
	for (const column of columns.value) {
		restored[column.status] = column.cards.length
	}
	offsets.value = restored
}

// C02: the server answers with each column's whole requested window FROM THE
// TOP, so every applied response -- load-more and refresh alike -- is
// authoritative for that window. A card missing from the fresh window has
// moved to another column or been recalled; keeping it would leave a stale
// duplicate beside a count that disagrees. `merge` stays in the signature for
// the call sites; with full-depth windows, replacing IS the merge.
const applyBoard = (data, { merge }) => {
	week.value = data.week ?? null
	columns.value = data.columns
	boardLoaded.value = true
}

const reloadBoard = () => {
	// A different board target means no card of the previous one may linger on
	// screen while the fetch is in flight (spec 5.1: the client cache is
	// re-isolated on student change), and paging resets with it.
	columns.value = emptyColumns()
	boardLoaded.value = false
	offsets.value = {}
	fetchBoard()
}

onMounted(() => {
	if (!user.data) router.push({ name: 'Courses' })
	else if (canPickStudent.value && !route.query.student) {
		// The canPickStudent watcher already opened (and loaded) the overview
		// for a teacher without a ?student deep link; refetch only if that
		// never happened (e.g. user.data landed after mount).
		if (!overview.data) loadOverview()
	} else reloadBoard()
})

watch(
	[student, search, statusFilter, courseFilter, overdueOnly, cancelledOnly],
	() => {
		router.replace({
			query: {
				student: student.value || undefined,
				title: search.value || undefined,
				status: statusFilter.value || undefined,
				course: courseFilter.value || undefined,
				overdue: overdueOnly.value ? 1 : undefined,
				recalled: cancelledOnly.value ? 1 : undefined,
			},
		})
		if (!(canPickStudent.value && !student.value)) reloadBoard()
	}
)

const courses = createResource({
	url: 'lms.lms.homework_api.get_homework_courses',
})
watch(
	canPickStudent,
	(isTeacher) => {
		if (isTeacher) {
			courses.reload()
		}
	},
	{ immediate: true }
)

const courseOptions = computed(() => [
	{ label: __('All courses'), value: '' },
	...(courses.data || []).map((row) => ({ label: row.title, value: row.name })),
])

const statusOptions = computed(() => [
	{ label: __('All homework statuses'), value: '' },
	...BOARD_STATUSES.map((status) => ({
		label: statusLabel(status),
		value: status,
	})),
])

// U01: the card reads the site-local wall clock straight from the offset-aware
// ISO the server sends -- `dayjs(naive)` would repaint it in the browser's
// zone and disagree with the dialog and the detail page.
// E08: the teacher's cross-student overview -- one table of every issued
// assignment with full server-side counts and paging.
const byStudent = ref(true)
const listMode = ref(false)
const overviewOpen = ref(false)
const overviewOffset = ref(0)
const overviewTotal = ref(0)
const overview = createResource({
	url: 'lms.lms.homework_api.get_homework_overview',
	makeParams: () => ({
		search: search.value,
		status: statusFilter.value || undefined,
		overdue: overdueOnly.value,
		student: student.value || undefined,
		course: courseFilter.value || undefined,
		cancelled_only: cancelledOnly.value,
		limit: 25,
		by_student: byStudent.value,
		offset: overviewOffset.value,
	}),
})
const overviewRows = ref([])
let overviewGeneration = 0
const loadOverview = async (append = false) => {
	if (!overviewOpen.value || (append && overview.loading)) return
	const generation = ++overviewGeneration
	if (!append) {
		overviewOffset.value = 0
		overviewRows.value = []
		overviewTotal.value = 0
	} else {
		overviewOffset.value = overviewRows.value.length
	}
	let data
	try {
		// frappe-ui's reload() REJECTS on a server error; the toast belongs
		// here, not in an unhandled rejection.
		data = await overview.reload()
	} catch (error) {
		if (generation === overviewGeneration) {
			toast.error(resourceErrorMessage(error, __('Error')))
		}
		return
	}
	if (generation !== overviewGeneration) return
	const page = data?.rows || []
	overviewTotal.value = data?.total || 0
	if (append) {
		const combined = [...overviewRows.value, ...page]
		overviewRows.value = [
			...new Map(combined.map((row) => [row.name, row])).values(),
		]
	} else {
		overviewRows.value = page
	}
}
const loadMoreOverview = () => loadOverview(true)
const overviewCounts = computed(() => {
	// Recalled rows are history, not an active status chip.
	return Object.fromEntries(
		Object.entries(overview.data?.counts || {}).filter(
			([status]) => status !== 'Cancelled'
		)
	)
})
watch(
	canPickStudent,
	(isTeacher) => {
		overviewOpen.value = isTeacher && !student.value
	},
	{ immediate: true }
)
watch(
	[
		overviewOpen,
		byStudent,
		search,
		statusFilter,
		overdueOnly,
		courseFilter,
		cancelledOnly,
	],
	() => {
		overviewOffset.value = 0
		if (overviewOpen.value) loadOverview()
	}
)
watch(weekOffset, () => fetchBoard())
watch(student, () => {
	week.value = null
	overviewOpen.value = canPickStudent.value && !student.value
})
const openStudentBoard = (studentName) => {
	search.value = ''
	cancelledOnly.value = false
	student.value = studentName
}
const dueLabel = (card) => siteWallClockShort(card.due_at_iso || '')

const progressPercent = (card) =>
	card.total_requirements
		? Math.round((card.completed_requirements / card.total_requirements) * 100)
		: 0

const openCard = (card) => {
	router.push({ name: 'HomeworkDetail', params: { assignmentID: card.name } })
}

const continueCard = async (card) => {
	const target = card.continue_target
	if (!target || card.status === 'To Do' || card.needs_revision) return openCard(card)
	// R10: continuing straight from the card IS the student starting the work
	// -- the card's first open is recorded before the jump, and a teacher's
	// preview open is simply refused by the server.
	try {
		await call('lms.lms.homework_api.open_homework', { assignment: card.name })
	} catch {
		// Teacher preview or already started: either way, the jump proceeds.
	}
	if (target.type === 'assignment' && target.assignment) {
		router.push({
			name: 'AssignmentSubmission',
			params: { assignmentID: target.assignment, submissionName: 'new' },
			query: { hw: card.name },
		})
	} else if (target.type === 'lesson' && target.course && target.number) {
		router.push({
			name: 'Lesson',
			params: {
				courseName: target.course,
				...lessonRouteParams(target.number),
			},
			query: { hw: card.name },
		})
	} else if (target.type === 'quiz' && target.quiz) {
		router.push({
			name: 'QuizPage',
			params: { quizID: target.quiz },
			query: { hw: card.name },
		})
	} else if (target.type === 'folder' && target.folder) {
		// Task #41: continue straight into the folder's real gallery.
		router.push({
			name: 'CourseFolder',
			params: { courseName: target.course, folderName: target.folder },
			query: { hw: card.name },
		})
	} else {
		openCard(card)
	}
}

const loadMore = (status) => {
	// C03: the first page is always on screen before this button exists, so the
	// confirmed depth starts at the page size; each accepted load-more raises
	// the requested window by one page. The requested depth moves first and
	// rolls back on rejection, so an error retries the same logical page; the
	// confirmed depth itself is re-derived from the applied columns.
	const previous = offsets.value[status] || 10
	const requested = previous + 10
	offsets.value = { ...offsets.value, [status]: requested }
	fetchBoard({ merge: true }).catch(() => {
		offsets.value = { ...offsets.value, [status]: previous }
	})
}

// R18/B08: a board left open goes stale while the student works elsewhere; a
// controlled refetch on tab visibility and window focus keeps it current. The
// refresh re-requests each column's whole loaded DEPTH (merge keeps every
// loaded card and updates its content in place), so switching tabs can never
// trade the board for one stale-offset page of itself.
const refetchIfIdle = () => {
	if (document.visibilityState !== 'visible') return
	if (overviewOpen.value) loadOverview()
	else fetchBoard({ merge: true })
}
onMounted(() => {
	window.addEventListener('focus', refetchIfIdle)
	document.addEventListener('visibilitychange', refetchIfIdle)
})
onUnmounted(() => {
	window.removeEventListener('focus', refetchIfIdle)
	document.removeEventListener('visibilitychange', refetchIfIdle)
})

const breadcrumbs = computed(() => [
	{ label: __('Homework workspace'), route: { name: 'HomeworkExecution' } },
])
usePageMeta(() => ({ title: __('Homework workspace') }))
</script>

<style scoped>
.student-card {
	padding: 18px;
	border: 1px solid var(--outline-gray-2);
	border-radius: 14px;
	text-align: start;
	color: var(--ink-gray-8);
	transition:
		border-color 0.15s,
		box-shadow 0.15s;
}
.student-card:hover {
	border-color: var(--outline-teal-5);
	box-shadow: 0 3px 12px var(--surface-alpha-gray-2);
}
.person-initial {
	display: grid;
	place-items: center;
	width: 38px;
	height: 38px;
	background: var(--surface-teal-2);
	color: var(--ink-teal-7);
	font-weight: 600;
	border-radius: 50%;
}
.board-grid {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(min(100%, 224px), 1fr));
	gap: 14px;
	align-items: start;
}
.board-column {
	--tone: var(--ink-gray-5);
	border-top: 3px solid var(--tone);
	background: color-mix(in srgb, var(--tone) 7%, var(--surface-base));
}
.board-column[data-status='In Progress'] {
	--tone: var(--surface-blue-7);
}
.board-column[data-status='Review'] {
	--tone: var(--surface-orange-7);
}
.board-column[data-status='Done'] {
	--tone: var(--surface-teal-7);
}
.card-progress {
	background: var(--tone);
}
.list-mode {
	grid-template-columns: 1fr;
}
.list-mode article {
	display: grid;
	grid-template-columns: minmax(0, 2fr) 1fr 1fr auto;
	align-items: center;
	gap: 12px;
}
.list-mode article .line-clamp-3 {
	grid-column: 1 / -1;
}
.list-mode article p,
.list-mode article div,
.list-mode article button {
	margin-top: 0;
}
.list-mode article > p {
	display: none;
}
@media (max-width: 720px) {
	.board-grid {
		grid-template-columns: 1fr;
	}
	.list-mode article {
		display: block;
	}
	.list-mode article div,
	.list-mode article button {
		margin-top: 8px;
	}
	.board-column:has(article) {
		order: -1;
	}
}
</style>
