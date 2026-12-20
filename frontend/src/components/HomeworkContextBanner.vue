<template>
	<section v-if="result && summary?.viewer_is_student"
		class="hw-ui hw-split flex-wrap rounded-6 border border-outline-gray-2 p-4"
		data-testid="quiz-homework-result">
		<div class="min-w-0 space-y-1">
			<div class="flex flex-wrap items-center gap-2">
				<strong>Домашняя работа</strong>
				<HomeworkStatus :work="summary" />
			</div>
			<p v-if="canSubmit" class="hw-muted">
				Тест завершён. Чтобы сдать ДЗ, нажмите «Передать на проверку» в карточке работы.
			</p>
		</div>
		<!-- Embedded EditorJS quizzes have no router plugin. -->
		<a :href="safeUrl(getLmsRoute('homework/assignment/' + encodeURIComponent(assignmentId)))"
			:class="canSubmit ? 'hw-primary' : 'hw-link'" data-testid="quiz-return-homework">
			{{ canSubmit ? 'Перейти к сдаче ДЗ' : __('Back to homework') }}
			<span class="lucide-arrow-right size-4" aria-hidden="true" />
		</a>
	</section>
	<div
		v-else-if="!result && summary"
		class="hw-ui hw-row flex-wrap border-b bg-surface-gray-1 px-4 py-2"
		data-testid="homework-context-banner"
	>
		<router-link
			:to="{
				name: 'HomeworkDetail',
				params: { assignmentID: props.assignmentId },
			}"
			class="flex items-center gap-2 text-ink-gray-7 transition-colors hover:text-ink-gray-9"
		>
			<span class="lucide-clipboard-list size-4" aria-hidden="true" />
			{{ canSubmit ? __('Return to submit homework') : __('Back to homework') }}
		</router-link>
		<span class="ml-auto flex items-center gap-2 text-xs text-ink-gray-5">
			<progress v-if="progress.total" :value="progress.completed" :max="progress.total" :aria-label="__('Tasks')" />
			<span v-if="progress.total">{{ __('{0} of {1}').format(String(progress.completed), String(progress.total)) }}</span>
			<HomeworkStatus :work="summary" />
		</span>
	</div>
</template>

<script setup>
// The homework context strip (spec 5.3.6, R10/R18): carried by ?hw= on a lesson,
// a standalone quiz or a written assignment, it keeps the way back one click
// away and shows live progress.
//
// The prop is deliberately `assignmentId` (not `assignmentID`): Vue's
// kebab-case -> camelCase conversion of `assignment-id` yields exactly this
// spelling, and the taller `assignmentID` variant silently never receives the
// attribute -- a real browser session caught the banner mounting with an empty
// id while every isolated harness passed.
import '@/styles/homework.css'
import { safeUrl } from '@/utils/safeUrl'
import { getLmsRoute } from '@/utils/basePath'
import { workProgress } from '@/utils/homeworkUI'
import HomeworkStatus from '@/components/HomeworkStatus.vue'
import { call, createResource } from 'frappe-ui'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

const props = defineProps({
	assignmentId: { type: String, required: true },
	start: { type: Boolean, default: false },
	result: Boolean,
})
const emit = defineEmits(['summary'])

const summary = ref(null)
let generation = 0
const startApplied = ref(false)

const detail = createResource({
	url: 'lms.lms.homework_api.get_homework_assignment',
	makeParams: () => ({ name: props.assignmentId }),
})

const refresh = async () => {
	const run = ++generation
	let data
	try {
		data = await detail.submit()
	} catch {
		// Not this viewer's homework (stale link, other user): no banner.
		if (run === generation) summary.value = null
		return
	}
	if (run !== generation) return
	summary.value = data
	emit('summary', data)

	if (!props.start || !data?.viewer_is_student || startApplied.value) return
	// Standalone material: this page IS the student's first touch of the card.
	startApplied.value = true
	try {
		await call('lms.lms.homework_api.open_homework', {
			assignment: props.assignmentId,
		})
		const fresh = await detail.submit()
		if (run !== generation) return
		summary.value = fresh
		emit('summary', fresh)
	} catch {
		// Already started elsewhere, or the card moved on: the summary shown
		// stays whatever the server last said.
	}
}

watch(
	() => props.assignmentId,
	() => {
		startApplied.value = false
		summary.value = null
		refresh()
	},
	{ immediate: true }
)

const refetchIfVisible = () => {
	if (document.visibilityState === 'visible') refresh()
}
onMounted(() => {
	window.addEventListener('lms:homework-progress', refresh)
	window.addEventListener('focus', refetchIfVisible)
	document.addEventListener('visibilitychange', refetchIfVisible)
})
onUnmounted(() => {
	window.removeEventListener('lms:homework-progress', refresh)
	window.removeEventListener('focus', refetchIfVisible)
	document.removeEventListener('visibilitychange', refetchIfVisible)
})

defineExpose({ refresh })

const canSubmit = computed(() => {
	const data = summary.value
	return data?.viewer_is_student && data.status === 'In Progress' && !data.cancelled
})

const progress = computed(() => workProgress(summary.value || {}))
</script>
