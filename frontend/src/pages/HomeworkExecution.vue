<template>
	<div class="hw-ui hw-desk flex h-full min-w-0 flex-col overflow-y-auto">
		<PageHeader :breadcrumbs="breadcrumbs">
			<template #actions>
				<router-link :to="{ name: 'StudySchedule', query: student ? { student } : {} }" aria-label="Расписание занятий" title="Расписание занятий" class="inline-flex items-center gap-1 p-2 text-sm text-ink-gray-7">
					<span class="lucide-calendar-days size-4"/><span class="hidden md:inline">Расписание</span>
				</router-link>
				<button
					v-if="canCreateHomework"
					class="hw-primary"
					@click="
						router.push({
							name: 'HomeworkNew',
							query: { student: student || undefined },
						})
					"
					><span class="lucide-plus size-4" aria-hidden="true" />{{ __('New homework task') }}</button
				>
			</template>
		</PageHeader>
		<HomeworkWorkspaceTabs
			v-if="canCreateHomework"
			active="HomeworkExecution"
			:review="isReviewQueue"
			@queue="openQueue"
			@assigned="openAssignments"
			:student="student"
		/>
		<div class="flex flex-wrap items-center gap-3 px-4 py-3 md:px-6">
			<div class="flex w-full flex-wrap items-center justify-between gap-2">
				<h1 class="text-xl font-semibold text-ink-gray-9">
					{{
						isReviewQueue ? statusLabel('Review') : overviewOpen
							? byStudent ? __('Students') : __('All assignments')
							: canPickStudent
								? __('Student board')
								: __('My homework')
					}}
					<span v-if="isReviewQueue && !overview.loading" class="hw-muted">{{ overviewTotal }}</span>
				</h1>
				<div class="flex flex-wrap gap-1">
					<Button
						v-if="canPickStudent && student"
						@click="openStudentBoard('')"
						>{{ __('All students') }}</Button
					>
					<Button v-if="overviewOpen && !isReviewQueue" @click="byStudent = !byStudent">{{
						byStudent ? __('All assignments') : __('Students')
					}}</Button>
					<div v-else-if="!overviewOpen" class="flex rounded-5 bg-surface-gray-2 p-1" role="group" :aria-label="__('Homework')">
						<button
							v-for="mode in [false, true]"
							:key="String(mode)"
							type="button"
							:aria-pressed="listMode === mode"
							class="inline-flex items-center gap-2 rounded-4 px-3 py-2 text-sm"
							:class="listMode === mode ? 'bg-surface-base font-medium text-ink-gray-9' : 'text-ink-gray-6'"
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
				v-if="!isReviewQueue"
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
					class="hw-filters absolute top-full z-20 w-64 space-y-3 bg-surface-base p-4"
				>
					<Select
						v-if="canPickStudent"
						v-model="courseFilter"
						:options="courseOptions"
						:placeholder="__('Course')"
					/>
					<BooleanSwitch
						v-if="!isReviewQueue"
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
			<div v-if="!byStudent && !isReviewQueue" class="mb-2 flex flex-wrap items-center gap-2 text-xs">
				<span
					v-for="(count, label) in overviewCounts"
					:key="label"
					class="rounded-4 bg-surface-gray-2 px-2 py-1 text-ink-gray-7"
					:data-testid="`overview-count-${label}`"
				>
					{{ statusLabel(label) }}: {{ count }}
				</span>
			</div>
			<div v-if="byStudent" class="grid gap-2">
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
					<span class="flex flex-wrap gap-4 text-sm">
						<span>{{ __('Homework') }} · {{ person.total }}</span>
						<span class="hw-muted"
							>{{ statusLabel('In Progress') }} · {{ person.active }}</span
						>
						<b v-if="person.review" class="hw-muted"
							>{{ statusLabel('Review') }} · {{ person.review }}</b
						>
						<span v-if="person.overdue" class="hw-muted"
							>{{ __('Overdue') }} · {{ person.overdue }}</span
						>
					</span>
				</button>
				<p v-if="!overviewRows.length" class="py-6 text-sm text-ink-gray-6">
					{{ overview.loading ? __('Loading…') : __('No homework found') }}
				</p>
			</div>
			<div v-else-if="isReviewQueue" class="grid gap-2" data-testid="homework-overview">
				<div v-for="row in overviewRows" :key="row.name" class="hw-row review-item"
					:data-testid="'overview-row-' + row.name">
					<router-link class="hw-split flex-1 p-4" :to="{ name: 'HomeworkDetail', params: { assignmentID: row.name } }">
						<span class="min-w-0">
							<strong class="block">{{ row.title }}</strong>
							<span class="hw-muted">{{ row.student_name }}</span>
						</span>
						<span class="hw-row hw-muted shrink-0">
							{{ row.last_revision_comment ? __('Resubmission') : __('Check') }}
							<span aria-hidden="true" class="lucide-chevron-right size-4" />
						</span>
					</router-link>
					<button v-if="mayAccept(row)" type="button" class="quick-accept" :disabled="!!opening"
						:data-testid="'overview-accept-' + row.name" @click="openAcceptance(row)">{{ __('Accept this work') }}</button>
				</div>
				<p v-if="!overviewRows.length" class="py-6 hw-muted">
					{{ overview.loading ? __('Loading…') : __('No homework found') }}
				</p>
			</div>
			<div v-else class="hw-overview">
				<table
					class="w-full text-sm"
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
								<p v-if="workProgress(row).total" class="mt-1 hw-small">
									{{ __('{0} of {1} items completed').format(
										String(workProgress(row).completed), String(workProgress(row).total)
									) }}
									<span v-if="row.quizzes_total">
										· {{ __('Tests: {0}/{1}').format(String(row.quizzes_completed), String(row.quizzes_total)) }}
									</span>
								</p>
							</td>
							<td class="px-3 py-2">
								{{ statusLabel(row.status, row.needs_revision) }}
								<router-link
									v-if="row.awaiting_quiz_review"
									:to="{ name: 'HomeworkDetail', params: { assignmentID: row.name } }"
									class="mt-1 block text-sm font-medium hw-muted underline"
								>
									{{ __('Review quiz answers') }}
								</router-link>
								<p
									v-if="row.blocking_reason"
									class="mt-1 max-w-56 text-xs text-ink-gray-5"
								>
									{{ row.blocking_reason }}
								</p>
							</td>
							<td class="px-3 py-2">
								<span :class="row.overdue ? 'hw-muted' : ''">
									{{ siteWallClockShort(row.due_at_iso) }}
								</span>
							</td>
							<td class="px-3 py-2">
								<button v-if="mayAccept(row)" type="button" class="quick-accept" :disabled="!!opening"
									:data-testid="'overview-accept-' + row.name" @click="openAcceptance(row)">{{ __('Accept this work') }}</button>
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
					class="board-column min-w-0"
					:data-status="column.status"
					:aria-label="statusLabel(column.status)"
					:data-testid="`board-column-${column.status}`"
				>
					<header class="hw-split">
						<strong>{{ statusLabel(column.status) }}</strong>
						<span class="hw-muted" :data-testid="'board-count-' + column.status">{{ column.count }}</span>
					</header>
					<p v-if="!column.cards.length" class="p-2 hw-small">{{ __('Nothing here') }}</p>
					<article v-for="card in visibleCards(column)" :key="card.name"
						class="hw-tile" :data-testid="'board-card-' + card.name">
						<button class="tile-details" type="button" @click="openCard(card)">
							<span v-if="card.course_titles?.length || !canPickStudent" class="hw-small" :title="card.course_titles?.join(' · ')">
								{{ card.course_titles?.[0] || card.teacher_name }}
								<template v-if="card.course_titles?.length > 1"> +{{ card.course_titles.length - 1 }}</template>
							</span>
							<strong>{{ card.title }}</strong>
							<span v-if="listMode || card.needs_revision" class="hw-state">{{ statusLabel(card.status, card.needs_revision) }}</span>
							<span v-if="card.needs_revision && card.last_revision_comment" class="line-clamp-2 hw-small">{{ card.last_revision_comment }}</span>
							<span v-if="card.status === 'Done' && card.reviewed_at" class="hw-small">{{ __('Accepted homework') }} {{ acceptedDate(card.reviewed_at) }}</span>
							<template v-else-if="card.status === 'Review'">
								<span v-if="card.last_revision_comment" class="hw-small">{{ __('Resubmission') }}</span>
								<span v-else-if="!canPickStudent && !listMode" class="hw-small">{{ __('Awaiting teacher review') }}</span>
							</template>
							<span v-else-if="card.due_at_iso" class="hw-small" :title="formatDueAt(card.due_at_iso)">
								{{ card.overdue ? __('Deadline passed') : __('Due by') }} {{ siteWallClock(card.due_at_iso).slice(0,10) }}
							</span>
							<span v-if="fileOnly(card) && !card.has_solution && card.status !== 'Done'" class="hw-small">{{ __('Submit a solution file') }}</span>
						</button>
						<div v-if="card.status !== 'Done' && !cancelledOnly" class="hw-row tile-footer">
							<div v-if="workProgress(card).total" class="flex flex-1 items-center gap-2 min-w-0">
								<progress :value="workProgress(card).completed" :max="workProgress(card).total" :aria-label="__('Tasks')" />
								<span class="hw-small whitespace-nowrap">{{ __('{0} of {1}').format(String(workProgress(card).completed), String(workProgress(card).total)) }}</span>
							</div>
							<button v-if="canPickStudent && mayAccept(card)" class="quick-accept" :disabled="!!opening"
								:data-testid="'board-accept-' + card.name" @click="openAcceptance(card)">{{ __('Accept this work') }}</button>
						</div>
					</article>
					<button v-if="limited(column)" class="hw-link" :aria-expanded="expanded" :disabled="expanding"
						data-testid="show-all-accepted" @click="toggleAccepted(column)">
						{{ expanding ? __('Loading…') : expanded ? __('Collapse') : __('Show all') }}
						<span :class="expanded ? 'lucide-chevron-up' : 'lucide-chevron-down'" class="size-4" aria-hidden="true" />
					</button>
					<button v-if="column.has_more && (!limited(column) || expanded)" class="hw-link" @click="loadMore(column.status)">{{ __('Load more') }}</button>

				</section>
			</div>
		</div>
		<HomeworkWeek v-if="!canPickStudent && !cancelledOnly && week" :week="week"
			v-model:offset="weekOffset" @open="openCard" class="mt-6" />
		<HomeworkAcceptDialog v-if="accepting" :work="accepting" @close="accepting = null" @accepted="afterAccept" />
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
import '@/styles/homework.css'
import HomeworkAcceptDialog from '@/components/HomeworkAcceptDialog.vue'
import { homeworkStatus as statusLabel, fileOnly, workProgress, mayAccept } from '@/utils/homeworkUI'
import { resourceErrorMessage } from '@/utils/resource'
import { siteWallClockShort, siteWallClock, formatDueAt } from '@/utils/dueDate'

const route = useRoute()
const router = useRouter()
const user = inject('$user')

const BOARD_STATUSES = ['To Do', 'In Progress', 'Review', 'Done']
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
const expanded = ref(false)
const expanding = ref(false)
const acceptedLimit = 3
const limited = column => column.status === 'Done' && !listMode.value && !cancelledOnly.value && column.count > acceptedLimit
const visibleCards = column => limited(column) && !expanded.value ? column.cards.slice(0, acceptedLimit) : column.cards
const acceptedDate = value => String(value).slice(0,10).split('-').reverse().join('.')
async function toggleAccepted(column) {
	if (expanded.value) {
		expanded.value = false
		return
	}
	if (!column.has_more) {
		expanded.value = true
		return
	}
	expanding.value = true
	const generation = boardGeneration + 1
	try {
		await fetchBoard({ offsets: { ...offsets.value, Done: column.count } })
		if (generation === boardGeneration) expanded.value = true
	} catch {
		// fetchBoard already reports the failure and restores the loaded depth.
	} finally {
		expanding.value = false
	}
}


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
	expanded.value = false
	expanding.value = false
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
		if (canPickStudent.value && !student.value) {
			++boardGeneration
			expanded.value = false
		} else reloadBoard()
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
const byStudent = ref(route.query.status !== 'Review')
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
	if (isReviewQueue.value && studentName) statusFilter.value = ''
	student.value = studentName
}
const isReviewQueue = computed(() => overviewOpen.value && !byStudent.value && statusFilter.value === 'Review')
function openQueue() {
	openStudentBoard('')
	byStudent.value = false
	overdueOnly.value = false
	statusFilter.value = 'Review'
}
function openAssignments() {
	openStudentBoard('')
	byStudent.value = true
	statusFilter.value = ''
}

const opening = ref('')
const accepting = ref(null)
watch([student, search, statusFilter, courseFilter, overdueOnly, cancelledOnly, byStudent], () => {
	accepting.value = null
	opening.value = ''
})
async function openAcceptance(card) {
	if (opening.value || !canPickStudent.value || cancelledOnly.value || !mayAccept(card)) return
	opening.value = card.name
	try {
		const work = await call('lms.lms.homework_api.get_homework_assignment', { name: card.name })
		if (opening.value !== card.name) return
		if (!work.viewer_can_teach || !mayAccept(work)) return afterAccept()
		accepting.value = work
	} catch (error) {
		toast.error(resourceErrorMessage(error, __('Error')))
	} finally {
		if (opening.value === card.name) opening.value = ''
	}
}
function afterAccept() {
	accepting.value = null
	if (overviewOpen.value) loadOverview()
	else fetchBoard().catch(() => {})
}

const openCard = (card) => {
	router.push({ name: 'HomeworkDetail', params: { assignmentID: card.name } })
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
	if (document.visibilityState !== 'visible' || accepting.value || expanding.value) return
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
.hw-desk { gap: 8px }
.review-item { border-radius: var(--hw-card); padding-inline-end: 8px }
.review-item:hover { background: var(--hw-soft) }
@media (max-width: 640px) {
	.review-item { padding-inline-end: 0 }
	.review-item > a.hw-split { padding-inline: 0; gap: 8px }
	.review-item .hw-muted { font-size: 12px; line-height: 16px }
}
.hw-filters, .hw-overview { border: var(--hw-line); border-radius: var(--hw-card) }
.hw-filters { inset-inline-end: 0 }
.hw-overview { overflow: hidden }
.hw-overview td:last-child { text-align: end }
@media (max-width: 880px) {
	.hw-overview, .hw-overview :is(table,tbody) { display: block; border: 0 }
	.hw-overview thead { position: absolute; clip-path: inset(50%); height: 1px; overflow: hidden }
	.hw-overview tr { display: flex; flex-wrap: wrap; gap: 8px 16px; padding-block: 16px }
	.hw-overview td { padding: 0; min-width: 0 }
	.hw-overview td:is(:first-child,:nth-child(2),:last-child) { width: 100%; text-align: start }
	.hw-overview td:first-child { font-weight: 600 }
	.hw-overview td:last-child { display: flex; align-items: center; justify-content: space-between }
}
@media (max-width: 640px) { .hw-filters { inset-inline: 0 auto } }
.student-card, .tile-details { display: flex; gap: 8px; text-align: start; min-width: 0 }
.student-card { flex-wrap: wrap; align-items: center; justify-content: space-between; padding: 16px; border-radius: var(--hw-card) }
.student-card:hover { background: var(--hw-soft) }
.person-initial { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 50%; background: var(--hw-edge) }
.board-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; align-items: start; margin-top: 8px }
.board-column { display: grid; grid-template-columns: minmax(0,1fr); gap: 12px; padding: 12px; background: var(--hw-soft); border-radius: var(--hw-card) }
.board-column > header { padding: 4px }
.hw-tile { position: relative; display: grid; grid-template-columns: minmax(0,1fr); gap: 12px; border: var(--hw-line); border-radius: var(--hw-card); background: var(--hw-paper); padding: 16px }
.hw-tile:hover { border-color: var(--hw-muted) }
.tile-details { align-items: stretch; flex-direction: column; font-size: 14px; line-height: 20px; font-weight: 400 }
.tile-details::after { content: ''; position: absolute; inset: 0; border-radius: var(--hw-card) }
.tile-details .hw-state { width: fit-content; font-size: 12px; line-height: 16px; min-height: 24px; padding: 4px 8px; border-radius: var(--hw-control) }
.hw-ui .tile-footer { gap: 16px }
.hw-ui .tile-footer progress { flex: 1; min-width: 0; height: 4px }
.quick-accept { position: relative; font-size: 12px; line-height: 16px; font-weight: 400; color: var(--hw-muted); padding: 0 8px; min-height: 40px; flex-shrink: 0 }
.tile-footer .quick-accept { margin: -12px -8px -12px auto }
.quick-accept:is(:hover,:focus-visible) { color: var(--hw-active); text-decoration: underline; text-underline-offset: 4px }
.board-column > .hw-link { color: var(--hw-active); min-height: 40px }
@media (max-width: 1280px) {
	.board-grid { gap: 12px }
	.board-column { padding: 8px }
	.hw-tile { padding: 12px }
}
@media (max-width: 1136px) { .board-grid { grid-template-columns: repeat(2, minmax(0,1fr)) } }
.board-grid.list-mode { grid-template-columns: minmax(0,1fr) }
.list-mode .board-column { background: transparent; padding: 0 }
.list-mode .hw-tile { display: flex; align-items: center; flex-wrap: wrap; justify-content: space-between; border: 0; border-bottom: var(--hw-line); border-radius: 0 }
.list-mode .tile-details { flex: 1 1 256px; gap: 4px }
.list-mode .tile-footer { flex: 0 1 224px; width: 100% }
@media (max-width: 640px) {
	.board-grid { grid-template-columns: minmax(0,1fr); gap: 24px }
	.board-column { padding: 12px }
	.hw-tile { padding: 16px }
}
</style>
