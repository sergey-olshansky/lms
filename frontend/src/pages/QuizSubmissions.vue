<template>
	<ListPage
		:breadcrumbs="breadcrumbs"
		:title="__('Submissions')"
		layout="list"
		:columns="columns"
		:rows="submissions.data || []"
		:loading="submissions.list.loading"
		:list-resource="submissions"
		:has-next-page="submissions.hasNextPage"
		:list-options="listOptions"
		empty-name="Quiz Submissions"
		empty-icon="lucide-file-check"
		@load-more="submissions.next()"
	>
		<template #filters>
			<Link
				doctype="LMS Quiz"
				v-model="filters.quiz"
				align="end"
				:placeholder="__('Filter by Quiz')"
			/>
			<Link
				doctype="User"
				v-model="filters.member"
				align="end"
				:placeholder="__('Filter by Member')"
			/>
			<Link
				doctype="LMS Course"
				v-model="filters.course"
				align="end"
				:placeholder="__('Filter by Course')"
			/>
			<Button
				:variant="filters.review_status ? 'solid' : 'outline'"
				:aria-pressed="!!filters.review_status"
				@click="filters.review_status = filters.review_status ? '' : 'pending_review'"
			>
				{{ __('Awaiting teacher review') }}
			</Button>
		</template>

		<template #cell="{ column, row, value }">
			<span v-if="column.key === 'score'">
				{{ (row as { score: number }).score }} /
				{{ (row as { score_out_of: number }).score_out_of }}
			</span>
			<span v-else-if="column.key === 'percentage'">{{ value }}%</span>
			<!-- Card #47: the two-part attempt's review state. Empty for
			     attempts that never awaited a teacher (plain auto-checked
			     quizzes keep their row exactly as before). -->
			<span
				v-else-if="column.key === 'review_status' && (value === 'pending_review' || row.reviewed_on || row.ai_state)"
				class="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium"
				:class="
					value === 'final'
						? 'bg-surface-green-6 text-ink-green-1'
						: 'bg-surface-amber-1 text-ink-amber-6'
				"
			>
				<span
					class="me-1 size-3"
					:class="value === 'final' ? 'lucide-check-check' : 'lucide-clock'"
					aria-hidden="true"
				/>
				{{
					row.ai_state === 'manual' ? 'Сдано · проверить вручную' : row.ai_state === 'pending' ? 'Проверяет ИИ' : value === 'final'
						? (row.reviewed_on ? __('Checked by teacher') : 'Проверено')
						: __('Awaiting teacher review')
				}}
			</span>
			<div
				v-else-if="column.key === 'creation'"
				class="text-sm text-ink-gray-5"
			>
				{{ value }}
			</div>
			<span v-else-if="column.key === 'review_status'">—</span>
			<div v-else>{{ value }}</div>
		</template>

		<template #selection-actions="{ unselectAll, selections }">
			<Button
				variant="ghost"
				:label="__('Delete')"
				@click="deleteSubmissions(selections, unselectAll)"
			>
				<template #prefix>
					<span class="lucide-trash-2 size-4" aria-hidden="true" />
				</template>
			</Button>
		</template>
	</ListPage>
</template>

<script setup lang="ts">
import { Button, createListResource, usePageMeta } from 'frappe-ui'
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { sessionStore } from '@/stores/session'
import Link from '@/components/Controls/Link.vue'
import ListPage from '@/components/Layouts/pages/ListPage.vue'
import { useBulkDeleteAction } from '@/utils/bulkDelete'
import type { LMSQuizSubmission } from '@/types/lms/LMSQuizSubmission'
import type {
	Breadcrumb,
	ListColumn,
	ListRow,
	ListViewOptions,
	QuizSubmissionFilters,
	SessionUser,
} from '@/types'

const { brand } = sessionStore()
const dayjs = inject('$dayjs') as (date: string) => {
	format: (fmt: string) => string
}
const user = inject('$user') as SessionUser
const router = useRouter()

const filterFields: Array<keyof QuizSubmissionFilters> = [
	'quiz',
	'member',
	'course',
	'review_status',
]
const filters = ref<QuizSubmissionFilters>({ quiz: '', member: '', course: '' })

// Read here, not in onMounted. The filters watcher is a pre-flush job, so a
// mutation in the mounted hook runs after it: the list would fetch twice and
// the unfiltered response could land last.
setFiltersFromRoute()

onMounted(() => {
	if (
		!user.data?.is_instructor &&
		!user.data?.is_moderator &&
		!user.data?.is_system_manager
	) {
		router.push({ name: 'Courses' })
		return
	}
	submissions.reload()
})

function setFiltersFromRoute(): void {
	filterFields.forEach((field) => {
		const value = router.currentRoute.value.query[field]
		if (typeof value === 'string') filters.value[field] = value
	})
}

const submissions = createListResource<LMSQuizSubmission>({
	doctype: 'LMS Quiz Submission',
	fields: [
		'name',
		'quiz',
		'quiz_title',
		'member',
		'member_name',
		'score',
		'score_out_of',
		'percentage',
		'review_status',
		'reviewed_on',
		'ai_state',
		'course',
		'creation',
	],
	orderBy: 'creation desc',
	pageLength: 24,
	filters: activeFilters(),
		auto: false,
		transform(data: LMSQuizSubmission[]) {
			return data.map((row) => ({
				...row,
				// The submission moment, not just its day (#30): grading and
				// retakes are same-day questions, so the time of submission is
				// what tells two attempts of one learner apart.
				creation: dayjs(row.creation).format('DD MMM YYYY HH:mm'),
			}))
		},
	})

function activeFilters(): Record<string, string> {
	const active: Record<string, string> = {}
	filterFields.forEach((field) => {
		if (filters.value[field]) active[field] = filters.value[field]
	})
	return active
}

watch(
	filters,
	() => {
		const query = { ...router.currentRoute.value.query }
		filterFields.forEach((field) => {
			if (filters.value[field]) query[field] = filters.value[field]
			else delete query[field]
		})
		router.push({ query })

		submissions.update({ filters: activeFilters(), start: 0 })
		submissions.reload()
	},
	{ deep: true }
)

const { run: deleteSubmissions } = useBulkDeleteAction('LMS Quiz Submission', {
	onDeleted: () => {
		submissions.reload()
	},
	success: () => __('Submissions deleted successfully'),
	partial: ({ failed, total, error }) =>
		__('{0} of {1} submissions could not be deleted: {2}').format(
			failed,
			total,
			error
		),
})

const listOptions: ListViewOptions = {
	selectable: true,
	showTooltip: false,
	getRowRoute: (row: ListRow) => ({
		name: 'QuizSubmission',
		params: { submission: String(row.name) },
	}),
}

const columns = computed<ListColumn[]>(() => [
	{
		label: __('Member'),
		key: 'member_name',
		// Compact (#30): the member and the quiz identify the row, the numeric
		// columns beside them only qualify it, so the identifiers take the
		// width the numbers give up.
		width: 1.5,
		icon: 'lucide-user',
	},
	{
		label: __('Quiz'),
		key: 'quiz_title',
		width: 2,
		icon: 'lucide-help-circle',
		// A quiz name is the row's second identity (#30): wraps on the desk row
		// and the phone card alike rather than ellipsizing away.
		wrap: true,
	},
	{
		label: __('Score'),
		key: 'score',
		width: 0.75,
		align: 'center',
		icon: 'lucide-hash',
	},
	{
		label: __('Percentage'),
		key: 'percentage',
		width: 0.5,
		align: 'center',
		icon: 'lucide-percent',
	},
	{
		label: __('Review'),
		key: 'review_status',
		width: 1,
		align: 'center',
		icon: 'lucide-clipboard-check',
	},
	{
		label: __('Submitted On'),
		key: 'creation',
		width: 1.25,
		align: 'right',
		icon: 'lucide-clock',
	},
])

// A filter is not a place, so the trail never names the quiz in scope. The quiz
// is already named by the filter control and by every row's Quiz column.
const breadcrumbs = computed<Breadcrumb[]>(() => [
	{ label: __('Quizzes'), route: { name: 'Quizzes' } },
	{ label: __('Submissions') },
])

usePageMeta(() => ({
	title: __('Quiz Submissions'),
	icon: brand.favicon,
}))
</script>
