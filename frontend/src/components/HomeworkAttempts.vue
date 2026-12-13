<template>
	<section v-if="items.length" class="space-y-3">
		<h3 class="text-lg font-semibold">{{ __('Student tests') }}</h3>
		<div
			v-for="test in items"
			:key="test.quiz"
			class="space-y-3 rounded-7 border border-outline-gray-2 p-4"
		>
			<div class="flex flex-wrap items-center justify-between gap-2">
				<strong class="text-base">{{ test.title }}</strong>
				<span v-if="test.limit" class="text-sm text-ink-gray-6">
					{{
						__('Attempts left for the student: {0}').format(
							String(Math.max(0, test.limit - test.attempts.length)),
						)
					}}
				</span>
			</div>
			<div
				v-for="a in test.attempts"
				:key="a.name"
				class="space-y-3 border-t border-outline-gray-2 pt-3"
			>
				<div class="flex flex-wrap items-center gap-x-3 gap-y-2">
					<router-link
						:to="{
							name: 'QuizSubmission',
							params: { submission: a.name },
							query: { hw: assignment },
						}"
						class="inline-flex items-center gap-1 text-sm font-medium text-ink-teal-7 hover:underline"
						:aria-label="
							test.title +
							' · ' +
							__('Attempt {0}').format(String(a.attempt_number))
						"
					>
						{{ __('Attempt {0}').format(String(a.attempt_number)) }}
						<span class="lucide-chevron-right size-4" aria-hidden="true" />
					</router-link>
					<span
						v-if="
							!a.pending ||
							a.score ||
							reviews?.[a.name]?.items.some((r) => r.marks != null)
						"
						class="text-sm font-semibold"
					>
						{{ a.score }} / {{ a.score_out_of ?? a.total }}
					</span>
					<span
						v-if="a.pending"
						class="rounded-4 bg-surface-orange-1 px-2 py-1 text-xs font-medium text-ink-orange-7"
						role="status"
					>
						{{
							a.ai_pending
								? 'Тест проверяется'
								: reviews?.[a.name]?.can_finish
									? 'Осталось подтвердить баллы'
									: 'Нужна проверка'
						}}
					</span>
					<span
						v-else-if="a.best && test.attempts.length > 1"
						class="best-result rounded-4 px-2 py-1 text-xs"
						>{{ __('Best attempt') }}</span
					>
					<ReviewNotes
						v-if="reviews?.[a.name]?.typed.length"
						:items="reviews[a.name].typed"
						label="Разбор ответов"
						@saved="$emit('saved')"
					/>
					<button
						v-if="reviews?.[a.name]?.can_finish"
						class="text-sm font-medium text-ink-teal-7 hover:underline"
						type="button"
						:disabled="saving"
						@click="finish(a.name)"
					>
						Завершить проверку
					</button>
				</div>
				<HomeworkPhotos
					v-if="reviews?.[a.name]?.sheets.length"
					compact
					include-documents
					:scope="'quiz-' + a.name"
					:rows="reviews[a.name].sheets"
					:reviews="fileReviews"
					@saved="$emit('saved')"
				/>
			</div>
			<span
				v-if="!test.attempts.length && !test.draft.length"
				class="text-sm text-ink-gray-6"
				>{{ __('Not started') }}</span
			>
			<details
				v-if="test.draft.length"
				class="rounded-6 bg-surface-orange-1 p-3 text-sm"
			>
				<summary class="cursor-pointer font-medium">
					{{
						__('Draft · {0} of {1} answered').format(
							String(test.draft.filter((r) => r.answer).length),
							String(test.draft.length),
						)
					}}
					· {{ test.updated.slice(0, 16) }}
				</summary>
				<p class="my-3">
					{{
						__(
							'The student has not submitted this attempt. It does not count towards the score.',
						)
					}}
				</p>
				<ol class="space-y-2">
					<li
						v-for="(row, i) in test.draft"
						:key="i"
						class="space-y-2 break-words rounded-5 bg-surface-base p-3"
					>
						<b
							>№ {{ i + 1 }}
							{{ row.current ? ' · ' + __('Stopped here') : '' }}</b
						>
						<div v-safe-html:rich="row.text || ''"></div>
						<div
							v-if="row.answer"
							class="whitespace-pre-line text-ink-gray-8"
							v-safe-html:rich="row.answer"
						></div>
						<span v-else class="text-ink-gray-5">{{ __('No answer') }}</span>
					</li>
				</ol>
			</details>
		</div>
	</section>
</template>
<script setup>
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { call, toast } from 'frappe-ui'
import HomeworkPhotos from './HomeworkPhotos.vue'
import ReviewNotes from './Assessment/ReviewNotes.vue'
const props = defineProps({
	assignment: { type: String, required: true },
	live: Boolean,
	reviews: Object,
	fileReviews: Object,
	tests: Array,
})
const emit = defineEmits(['saved', 'changed'])
const saving = ref(false)
async function finish(submission) {
	if (
		saving.value ||
		!window.confirm(
			'Завершить проверку? Ученик увидит итоговый балл. Изменить его после этого нельзя.',
		)
	)
		return
	saving.value = true
	try {
		await call(
			'lms.lms.doctype.lms_quiz_submission.lms_quiz_submission.finalize_submission_review',
			{ submission },
		)
		emit('saved')
		toast.success('Проверка завершена')
	} catch {
		toast.error('Не удалось завершить проверку.')
	} finally {
		saving.value = false
	}
}
const history = ref([])
const items = computed(() => {
	const tests = new Map(history.value.map((test) => [test.quiz, test]))
	for (const test of props.tests || []) {
		if (!tests.has(test.quiz)) tests.set(test.quiz, { ...test, draft: [] })
	}
	return [...tests.values()]
})
let busy = false
let timer
async function refresh() {
	if (busy || document.hidden) return
	busy = true
	try {
		const next = await call('lms.lms.quiz_history.homework_attempts', {
			assignment: props.assignment,
		})
		const attempts = (tests) =>
			tests
				.flatMap((t) =>
					t.attempts.map((a) => [a.name, a.score, a.pending, a.ai_state]),
				)
				.join()
		if (history.value.length && attempts(next) !== attempts(history.value))
			emit('changed')
		history.value = next
	} catch {
		// Keep the last snapshot and the review gallery available between polls.
	} finally {
		busy = false
	}
}
defineExpose({ refresh })
onMounted(() => {
	refresh()
	if (props.live) timer = setInterval(refresh, 15000)
	document.addEventListener('visibilitychange', refresh)
})
onUnmounted(() => {
	clearInterval(timer)
	document.removeEventListener('visibilitychange', refresh)
})
</script>
<style scoped>
.best-result {
	background: var(--surface-green-2);
	color: var(--ink-green-7);
	border-color: var(--outline-green-3);
}
</style>
